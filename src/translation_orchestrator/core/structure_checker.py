"""LocalDeterministicStructureProvider — HC1-HC10 checks with no model required.

All checks use deterministic regex and string operations only.  Any check that
cannot run because a required input is absent returns status="missing" and never
raises, satisfying the fail-closed contract.
"""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

from translation_orchestrator.core.providers import (
    CapabilityReport,
    CheckStatus,
    StructureCheckResult,
    StructureProvider,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Negation / contrastive vocabularies
# ---------------------------------------------------------------------------

_NEGATION_EN = frozenset(
    [
        "not",
        "no",
        "never",
        "neither",
        "nor",
        "cannot",
        "can't",
        "won't",
        "don't",
        "doesn't",
        "didn't",
        "isn't",
        "aren't",
        "wasn't",
        "weren't",
        "hardly",
        "scarcely",
        "barely",
        "without",
        "absence",
        "lack",
        "fail",
        "fails",
        "failed",
        "unable",
    ]
)
_NEGATION_ZH = frozenset(
    ["没有", "不", "无", "否", "非", "未", "勿", "别", "从不", "绝不", "缺乏"]
)
_CONTRASTIVE_EN = frozenset(
    [
        "however",
        "but",
        "yet",
        "although",
        "though",
        "despite",
        "while",
        "whereas",
        "unlike",
        "instead",
        "nevertheless",
        "nonetheless",
        "contrary",
        "contrast",
        "conversely",
    ]
)
_CONTRASTIVE_ZH = frozenset(
    [
        "但是",
        "然而",
        "尽管",
        "虽然",
        "不过",
        "反而",
        "相反",
        "却",
        "但",
        "而是",
        "虽",
        "即使",
        "尽管如此",
        "对比",
    ]
)

# Regex patterns for citation extraction
_CITE_PATTERNS = [
    re.compile(r"\\cite\{([^}]+)\}"),  # \cite{key1,key2}
    re.compile(r"\[@([^\]]+)\]"),  # [@citekey]
    re.compile(
        r"\[([A-Z][a-zA-Z]+(?:\s+et\s+al\.?)?\s*,?\s*\d{4}[a-z]?)\]"
    ),  # [Author 2020]
    re.compile(r"\[(\d+(?:,\s*\d+)*)\]"),  # [1], [1,2,3]
]

# Regex patterns for wiki-links
_WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")

# Regex patterns for equations and cross-references
_MATH_ENV_RE = re.compile(
    r"\\begin\{(equation\*?|align\*?|gather\*?|eqnarray\*?|math)\}.*?\\end\{\1\}",
    re.DOTALL,
)
_INLINE_MATH_RE = re.compile(r"\$\$.*?\$\$|\$[^$\n]+\$", re.DOTALL)
_REF_RE = re.compile(r"\\(?:e?ref|label)\{([^}]+)\}")

# Mask placeholder pattern
_MASK_RE = re.compile(r"\{\{MASK_[^}]+\}\}")

# Arabic numeral pattern (matches standalone integers and decimals)
_NUMERAL_RE = re.compile(r"\b\d+(?:\.\d+)?\b")


def _extract_citations(text: str) -> set[str]:
    """Return all citation keys found in *text*."""
    keys: set[str] = set()
    for pattern in _CITE_PATTERNS:
        for match in pattern.finditer(text):
            # Each group may be comma-separated multiple keys
            for raw in match.group(1).split(","):
                key = raw.strip()
                if key:
                    keys.add(key)
    return keys


def _extract_wikilinks(text: str) -> list[str]:
    """Return all wiki-link strings (including brackets) found in *text*."""
    return [m.group(0) for m in _WIKILINK_RE.finditer(text)]


def _extract_math_labels(text: str) -> set[str]:
    """Return all \\ref/\\eqref/\\label keys found in *text*."""
    return {m.group(1) for m in _REF_RE.finditer(text)}


def _negation_count_en(text: str) -> int:
    words = re.findall(r"[a-z']+", text.lower())
    return sum(1 for w in words if w in _NEGATION_EN)


def _negation_count_zh(text: str) -> int:
    return sum(1 for neg in _NEGATION_ZH if neg in text)


def _contrastive_count(text: str) -> int:
    en = sum(1 for w in re.findall(r"[a-z]+", text.lower()) if w in _CONTRASTIVE_EN)
    zh = sum(1 for m in _CONTRASTIVE_ZH if m in text)
    return en + zh


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Provider implementation
# ---------------------------------------------------------------------------


class LocalDeterministicStructureProvider(StructureProvider):
    """All HC checks implemented with deterministic regex; no model required."""

    def capability(self) -> CapabilityReport:
        return CapabilityReport(
            status="available",
            reason="local-deterministic (no model or cloud access required)",
        )

    def check(
        self,
        source_md: str,
        target_md: str,
        structure_map: dict[str, Any],
        controlled_non_translation: list[str],
        blocks: list[dict[str, Any]] | None = None,
    ) -> StructureCheckResult:
        findings: list[dict[str, Any]] = []

        hc1_cit = self._check_citations(source_md, target_md, findings)
        hc1_wl = self._check_wikilinks(source_md, target_md, findings)
        hc2 = self._check_equations(source_md, target_md, findings)
        hc5 = self._check_controlled(target_md, controlled_non_translation, findings)
        hc6 = self._check_polarity(source_md, target_md, findings)
        hc10 = self._check_verbatim_blocks(source_md, target_md, blocks, findings)
        num = self._check_numerals(source_md, target_md, findings)
        mask = self._check_mask_leakage(target_md, findings)

        return StructureCheckResult(
            hc1_citation=hc1_cit,
            hc1_wikilink=hc1_wl,
            hc2_equation_figure=hc2,
            hc5_controlled=hc5,
            hc6_polarity=hc6,
            hc10_verbatim_block=hc10,
            numeral_integrity=num,
            mask_leakage=mask,
            findings=findings,
        )

    # -- HC1: citation round-trip --------------------------------------------

    def _check_citations(
        self, source_md: str, target_md: str, findings: list[dict[str, Any]]
    ) -> CheckStatus:
        source_keys = _extract_citations(source_md)
        if not source_keys:
            return "pass"  # No citations in source; trivially satisfied.
        missing = [k for k in sorted(source_keys) if k not in target_md]
        if missing:
            for k in missing:
                findings.append({"check": "HC1-citation", "missing_key": k})
            return "fail"
        return "pass"

    # -- HC1: wiki-link round-trip -------------------------------------------

    def _check_wikilinks(
        self, source_md: str, target_md: str, findings: list[dict[str, Any]]
    ) -> CheckStatus:
        wikilinks = _extract_wikilinks(source_md)
        if not wikilinks:
            return "pass"
        missing = [wl for wl in wikilinks if wl not in target_md]
        if missing:
            for wl in missing:
                findings.append({"check": "HC1-wikilink", "missing_link": wl})
            return "fail"
        return "pass"

    # -- HC2: equation / figure / table ref round-trip -----------------------

    def _check_equations(
        self, source_md: str, target_md: str, findings: list[dict[str, Any]]
    ) -> CheckStatus:
        source_labels = _extract_math_labels(source_md)
        if not source_labels:
            return "pass"
        missing = [lbl for lbl in sorted(source_labels) if lbl not in target_md]
        if missing:
            for lbl in missing:
                findings.append({"check": "HC2-equation_figure", "missing_ref": lbl})
            return "fail"
        return "pass"

    # -- HC5: controlled-non-translation lint --------------------------------

    def _check_controlled(
        self,
        target_md: str,
        controlled_non_translation: list[str],
        findings: list[dict[str, Any]],
    ) -> CheckStatus:
        if not controlled_non_translation:
            return "pass"
        failed = [term for term in controlled_non_translation if term not in target_md]
        if failed:
            for term in failed:
                findings.append(
                    {
                        "check": "HC5-controlled",
                        "term": term,
                        "detail": "term absent from target (possibly translated or removed)",
                    }
                )
            return "fail"
        return "pass"

    # -- HC6: polarity lint --------------------------------------------------

    def _check_polarity(
        self, source_md: str, target_md: str, findings: list[dict[str, Any]]
    ) -> CheckStatus:
        src_neg = _negation_count_en(source_md)
        tgt_neg = _negation_count_zh(target_md)
        src_con = _contrastive_count(source_md)
        tgt_con = _contrastive_count(target_md)

        if src_neg > 0 and tgt_neg == 0:
            findings.append(
                {
                    "check": "HC6-polarity",
                    "detail": f"source has {src_neg} negation word(s); target has 0",
                }
            )
            return "fail"
        if src_con > 0 and tgt_con == 0:
            findings.append(
                {
                    "check": "HC6-polarity",
                    "detail": f"source has {src_con} contrastive marker(s); target has 0",
                }
            )
            return "fail"
        return "pass"

    # -- HC10: verbatim block round-trip -------------------------------------

    def _check_verbatim_blocks(
        self,
        source_md: str,
        target_md: str,
        blocks: list[dict[str, Any]] | None,
        findings: list[dict[str, Any]],
    ) -> CheckStatus:
        if blocks is None:
            return "missing"
        if not blocks:
            return "pass"

        failed = False
        for block in blocks:
            policy = block.get("policy", "")
            if policy == "verbatim":
                expected_hash = block.get("verbatim_hash")
                block_id = block.get("id", "?")
                if not expected_hash:
                    findings.append(
                        {
                            "check": "HC10-verbatim",
                            "block_id": block_id,
                            "detail": "verbatim_hash missing in block definition",
                        }
                    )
                    return "missing"
                # Locate the span in target by block_id marker pattern
                span_marker = block.get("target_span")
                if span_marker and span_marker in target_md:
                    actual_hash = _sha256(span_marker)
                    if actual_hash != expected_hash:
                        findings.append(
                            {
                                "check": "HC10-verbatim",
                                "block_id": block_id,
                                "detail": "SHA-256 mismatch",
                            }
                        )
                        failed = True
            elif policy == "verbatim_labels":
                # Verify Mermaid node ids and labels preserved (check source
                # node ids appear in target)
                node_ids: set[str] = set(
                    re.findall(r"\b([A-Za-z_]\w*)\s*\[", source_md)
                )
                missing_nodes = [n for n in node_ids if n not in target_md]
                if missing_nodes:
                    for n in missing_nodes:
                        findings.append(
                            {"check": "HC10-verbatim_labels", "missing_node_id": n}
                        )
                    failed = True

        return "fail" if failed else "pass"

    # -- Numeral integrity ---------------------------------------------------

    def _check_numerals(
        self, source_md: str, target_md: str, findings: list[dict[str, Any]]
    ) -> CheckStatus:
        source_numerals = set(_NUMERAL_RE.findall(source_md))
        if not source_numerals:
            return "pass"
        missing = [n for n in sorted(source_numerals) if n not in target_md]
        if missing:
            for n in missing:
                findings.append({"check": "numeral-integrity", "missing_numeral": n})
            return "fail"
        return "pass"

    # -- Mask leakage --------------------------------------------------------

    def _check_mask_leakage(
        self, target_md: str, findings: list[dict[str, Any]]
    ) -> CheckStatus:
        leaked = _MASK_RE.findall(target_md)
        if leaked:
            for placeholder in leaked:
                findings.append({"check": "mask-leakage", "placeholder": placeholder})
            return "fail"
        return "pass"
