"""Coverage tests for glossary_differ — targeting uncovered branches.

Covers:
- CP4 first-mention violation (English term in target, zh_chosen not found)
- _find_alternative_zh_forms() with explicit zh_alternatives in entry
- _find_alternative_zh_forms() with heuristic CJK match adjacent to English term
- Deduplication in _find_alternative_zh_forms
- HC9 locked term with multiple Chinese forms (alternative detected)
"""

from __future__ import annotations

from translation_orchestrator.core.glossary_differ import (
    LocalDeterministicGlossaryProvider,
    _find_alternative_zh_forms,
)
from translation_orchestrator.core.providers import GlossaryDiffInputs

PROVIDER = LocalDeterministicGlossaryProvider()


def _diff(
    target_md: str,
    paper_local: dict | None = None,
    corpus_global: dict | None = None,
    controlled: list[str] | None = None,
    preserve: list[str] | None = None,
    profile_first_mention: str = "section",
) -> dict:
    inputs = GlossaryDiffInputs(
        target_md=target_md,
        paper_local_glossary=paper_local or {},
        corpus_global_glossary=corpus_global or {},
        controlled_non_translation=controlled or [],
        preserve_english_terms=preserve,
        profile_first_mention_scope=profile_first_mention,
    )
    return PROVIDER.diff(inputs)


# ---------------------------------------------------------------------------
# CP4 first-mention violation
# ---------------------------------------------------------------------------


class TestCP4FirstMention:
    def test_cp4_fires_when_english_only_in_target(self) -> None:
        """English term appears in target, zh_chosen does not → cp4_violation."""
        result = _diff(
            target_md="We use Transformer in this work.",
            paper_local={"Transformer": {"zh_chosen": "变换器"}},
            profile_first_mention="section",
        )
        cp4_terms = [v["term"] for v in result["cp4_violations"]]
        assert "Transformer" in cp4_terms

    def test_cp4_entry_contains_expected_zh(self) -> None:
        result = _diff(
            target_md="Embedding is used here.",
            paper_local={"Embedding": {"zh_chosen": "嵌入"}},
            profile_first_mention="section",
        )
        if result["cp4_violations"]:
            assert result["cp4_violations"][0]["expected"] == "嵌入"

    def test_cp4_no_violation_when_zh_present(self) -> None:
        """When zh_chosen IS in the target, no CP4 violation."""
        result = _diff(
            target_md="嵌入 (Embedding) is used.",
            paper_local={"Embedding": {"zh_chosen": "嵌入"}},
            profile_first_mention="section",
        )
        assert result["cp4_violations"] == []

    def test_cp4_no_violation_when_english_absent(self) -> None:
        """When neither term nor zh_chosen is in the target, no CP4 violation."""
        result = _diff(
            target_md="The system processes data.",
            paper_local={"Embedding": {"zh_chosen": "嵌入"}},
            profile_first_mention="section",
        )
        assert result["cp4_violations"] == []

    def test_cp4_skipped_when_profile_is_none(self) -> None:
        """profile_first_mention_scope='none' skips CP4 check entirely."""
        result = _diff(
            target_md="We use Transformer in this work.",
            paper_local={"Transformer": {"zh_chosen": "变换器"}},
            profile_first_mention="none",
        )
        assert result["cp4_violations"] == []

    def test_cp4_fires_with_document_scope(self) -> None:
        result = _diff(
            target_md="We use Transformer in this work.",
            paper_local={"Transformer": {"zh_chosen": "变换器"}},
            profile_first_mention="document",
        )
        cp4_terms = [v["term"] for v in result["cp4_violations"]]
        assert "Transformer" in cp4_terms


# ---------------------------------------------------------------------------
# _find_alternative_zh_forms
# ---------------------------------------------------------------------------


class TestFindAlternativeZhForms:
    def test_explicit_zh_alternatives_found(self) -> None:
        """Entry has zh_alternatives list; one is in target → returned."""
        entry = {
            "zh_chosen": "变换器",
            "zh_alternatives": ["转换器", "转化器"],
        }
        target = "使用了变换器和转换器。"
        result = _find_alternative_zh_forms(target, "Transformer", "变换器", entry)
        assert "转换器" in result

    def test_explicit_zh_alternatives_not_in_target_excluded(self) -> None:
        entry = {
            "zh_chosen": "变换器",
            "zh_alternatives": ["转换器"],
        }
        target = "使用了变换器。"  # alternative not present
        result = _find_alternative_zh_forms(target, "Transformer", "变换器", entry)
        assert "转换器" not in result

    def test_canonical_not_returned_as_alternative(self) -> None:
        entry = {
            "zh_chosen": "变换器",
            "zh_alternatives": ["变换器"],  # same as canonical
        }
        target = "使用了变换器。"
        result = _find_alternative_zh_forms(target, "Transformer", "变换器", entry)
        assert "变换器" not in result

    def test_heuristic_cjk_after_english_term(self) -> None:
        """Heuristic: English term followed by adjacent CJK chars (not canonical)."""
        entry: dict = {"zh_chosen": "变换器"}
        # English term directly followed by Chinese in target
        target = "这是Transformer转化器的应用。"
        result = _find_alternative_zh_forms(target, "Transformer", "变换器", entry)
        # The heuristic extracts the CJK span following the English term
        assert any("转化器" in r for r in result)

    def test_deduplication_preserved(self) -> None:
        entry = {
            "zh_chosen": "变换器",
            "zh_alternatives": ["转换器"],
        }
        target = "使用了变换器和转换器。"
        result = _find_alternative_zh_forms(target, "Transformer", "变换器", entry)
        # Result should not contain duplicates
        assert len(result) == len(set(result))

    def test_empty_when_no_alternatives_found(self) -> None:
        entry: dict = {"zh_chosen": "变换器"}
        target = "使用了变换器。"
        result = _find_alternative_zh_forms(target, "Transformer", "变换器", entry)
        assert result == []


# ---------------------------------------------------------------------------
# HC9 locked term with multiple Chinese forms
# ---------------------------------------------------------------------------


class TestHC9LockedTermAlternative:
    def test_hc9_fires_when_alternative_found_for_locked_term(self) -> None:
        """A locked term that appears in multiple Chinese forms triggers HC9."""
        result = _diff(
            target_md="使用了变换器和转换器 (Transformer)。",
            paper_local={
                "Transformer": {
                    "zh_chosen": "变换器",
                    "locked": True,
                    "zh_alternatives": ["转换器"],
                }
            },
        )
        hc9 = [v for v in result["hc_violations"] if v.get("hc") == "HC9"]
        assert len(hc9) >= 1
        assert hc9[0]["term"] == "Transformer"

    def test_hc9_does_not_fire_for_non_locked_term(self) -> None:
        result = _diff(
            target_md="使用了变换器和转换器。",
            paper_local={
                "Transformer": {
                    "zh_chosen": "变换器",
                    "locked": False,
                }
            },
        )
        hc9 = [v for v in result["hc_violations"] if v.get("hc") == "HC9"]
        assert hc9 == []
