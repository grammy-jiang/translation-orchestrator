"""LocalDeterministicGlossaryProvider — HC5/HC9/CP4 state machine.

Implements glossary enforcement via string scanning.  No tokenizer, aligner, or
model is required.  The algorithm is:

1. Scan *target_md* for the ``zh_chosen`` form of every glossary entry.
2. Report entries as "applied" (found), "skipped" (not found, expected), or
   "preserved_english" (English form found because the term is in
   *preserve_english_terms*).
3. HC5 — for each term in *controlled_non_translation*: if the term is absent
   from the target, flag a violation (it may have been translated).
4. HC9 — locked glossary terms must not appear with multiple distinct Chinese
   forms in the target.
5. CP4 — first-mention tracking: verify that the first occurrence of each
   glossary term in the target is the canonical ``zh_chosen`` form (within the
   configured scope — "section" or "document").
"""

from __future__ import annotations

import logging
import re
from typing import Any

from translation_orchestrator.core.providers import (
    CapabilityReport,
    GlossaryDiffInputs,
    GlossaryProvider,
)

logger = logging.getLogger(__name__)


class LocalDeterministicGlossaryProvider(GlossaryProvider):
    """String-scan glossary enforcement; no model or cloud access required."""

    def capability(self) -> CapabilityReport:
        return CapabilityReport(
            status="available",
            reason="local-deterministic glossary scanner (no model required)",
        )

    def diff(self, inputs: GlossaryDiffInputs) -> dict[str, Any]:
        """Return a glossary diff report for *inputs*.

        Return schema::

            {
              "applied": [{"term": str, "zh_chosen": str, "source": str}],
              "skipped": [{"term": str, "zh_chosen": str, "source": str}],
              "preserved_english": [{"term": str}],
              "hc_violations": [{"hc": str, "term": str, "detail": str}],
              "cp4_violations": [{"term": str, "expected": str, "found": str}],
            }
        """
        target = inputs.target_md
        preserve = set(inputs.preserve_english_terms or [])
        controlled = set(inputs.controlled_non_translation)

        applied: list[dict[str, str]] = []
        skipped: list[dict[str, str]] = []
        preserved_english: list[dict[str, str]] = []
        hc_violations: list[dict[str, str]] = []
        cp4_violations: list[dict[str, str]] = []

        # Build merged glossary: paper-local takes precedence over corpus-global
        merged: dict[str, dict[str, Any]] = {}
        for term, entry in inputs.corpus_global_glossary.items():
            merged[term] = {"source": "corpus_global", **entry}
        for term, entry in inputs.paper_local_glossary.items():
            merged[term] = {"source": "paper_local", **entry}

        for term, entry in merged.items():
            zh_chosen: str = entry.get("zh_chosen", "")
            source: str = entry.get("source", "unknown")
            locked: bool = bool(entry.get("locked", False))

            # CP4 first-mention check
            if zh_chosen and inputs.profile_first_mention_scope in (
                "section",
                "document",
            ):
                first_en_pos = _find_position(target, term)
                first_zh_pos = _find_position(target, zh_chosen)
                if first_en_pos is not None and first_zh_pos is None:
                    cp4_violations.append(
                        {
                            "term": term,
                            "expected": zh_chosen,
                            "found": "(english only, no zh_chosen found)",
                        }
                    )

            # Skip if in preserve_english_terms
            if term in preserve:
                if term in target:
                    preserved_english.append({"term": term})
                continue

            # Check if zh_chosen form appears in target
            if zh_chosen and zh_chosen in target:
                applied.append({"term": term, "zh_chosen": zh_chosen, "source": source})
                # HC9: locked terms must not have multiple Chinese forms
                if locked:
                    alternatives = _find_alternative_zh_forms(
                        target, term, zh_chosen, entry
                    )
                    if alternatives:
                        hc_violations.append(
                            {
                                "hc": "HC9",
                                "term": term,
                                "detail": f"locked term appears in multiple forms: "
                                f"{[zh_chosen, *alternatives]}",
                            }
                        )
            else:
                skipped.append({"term": term, "zh_chosen": zh_chosen, "source": source})

        # HC5: controlled-non-translation terms must appear in target in English
        for term in controlled:
            if term not in target:
                hc_violations.append(
                    {
                        "hc": "HC5",
                        "term": term,
                        "detail": "controlled-non-translation term absent from target "
                        "(may have been translated or removed)",
                    }
                )

        return {
            "applied": applied,
            "skipped": skipped,
            "preserved_english": preserved_english,
            "hc_violations": hc_violations,
            "cp4_violations": cp4_violations,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _find_position(text: str, term: str) -> int | None:
    """Return the byte offset of the first occurrence of *term*, or None."""
    idx = text.find(term)
    return idx if idx != -1 else None


def _find_alternative_zh_forms(
    target: str,
    term: str,
    canonical_zh: str,
    entry: dict[str, Any],
) -> list[str]:
    """Return any alternative Chinese renderings of *term* found in *target*.

    Heuristic: look for zh_alternatives listed in the entry, or detect a
    CJK string adjacent to the English term that differs from *canonical_zh*.
    """
    alternatives: list[str] = []

    # Check explicitly listed alternatives
    for alt in entry.get("zh_alternatives", []):
        if alt != canonical_zh and alt in target:
            alternatives.append(alt)

    # Heuristic: find CJK strings after the English term
    pattern = re.compile(
        re.escape(term)
        + r"\s*[（(（][^)）]+[)）]\s*|"  # noqa: RUF001
        + re.escape(term)
        + r"\s*([\u4e00-\u9fff\u3400-\u4dbf]+)"
    )
    for m in pattern.finditer(target):
        candidate = (m.group(1) or "").strip()
        if candidate and candidate != canonical_zh:
            alternatives.append(candidate)

    return list(dict.fromkeys(alternatives))  # deduplicate, preserve order
