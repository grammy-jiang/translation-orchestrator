"""Unit tests for LocalDeterministicGlossaryProvider (Phase 2)."""

from __future__ import annotations

from translation_orchestrator.core.glossary_differ import (
    LocalDeterministicGlossaryProvider,
)
from translation_orchestrator.core.providers import GlossaryDiffInputs

PROVIDER = LocalDeterministicGlossaryProvider()


def _diff(
    target_md: str,
    paper_local: dict | None = None,
    corpus_global: dict | None = None,
    controlled: list[str] | None = None,
    preserve: list[str] | None = None,
) -> dict:
    inputs = GlossaryDiffInputs(
        target_md=target_md,
        paper_local_glossary=paper_local or {},
        corpus_global_glossary=corpus_global or {},
        controlled_non_translation=controlled or [],
        preserve_english_terms=preserve,
    )
    return PROVIDER.diff(inputs)


class TestCapability:
    def test_available(self) -> None:
        cap = PROVIDER.capability()
        assert cap.status == "available"


class TestApplied:
    def test_term_applied_when_zh_chosen_present(self) -> None:
        result = _diff(
            target_md="这是 Transformer 模型 的应用。",
            paper_local={"transformer": {"zh_chosen": "Transformer 模型"}},
        )
        applied_terms = [a["term"] for a in result["applied"]]
        assert "transformer" in applied_terms

    def test_term_skipped_when_zh_chosen_absent(self) -> None:
        result = _diff(
            target_md="这是 transformer 的应用。",
            paper_local={"transformer": {"zh_chosen": "Transformer 模型"}},
        )
        skipped_terms = [s["term"] for s in result["skipped"]]
        assert "transformer" in skipped_terms

    def test_empty_glossary_no_applied(self) -> None:
        result = _diff(target_md="Some text.")
        assert result["applied"] == []
        assert result["skipped"] == []

    def test_corpus_global_entry_applied(self) -> None:
        result = _diff(
            target_md="使用了 嵌入向量 方法。",
            corpus_global={"embedding": {"zh_chosen": "嵌入向量"}},
        )
        applied_terms = [a["term"] for a in result["applied"]]
        assert "embedding" in applied_terms

    def test_paper_local_overrides_corpus_global(self) -> None:
        """Paper-local source takes precedence."""
        result = _diff(
            target_md="使用了 嵌入层 方法。",
            paper_local={"embedding": {"zh_chosen": "嵌入层", "source": "paper_local"}},
            corpus_global={
                "embedding": {"zh_chosen": "嵌入向量", "source": "corpus_global"}
            },
        )
        applied_sources = {a["term"]: a["source"] for a in result["applied"]}
        assert applied_sources.get("embedding") == "paper_local"


class TestPreserveEnglish:
    def test_preserved_term_not_in_applied_or_skipped(self) -> None:
        result = _diff(
            target_md="We use RAG in this paper.",
            paper_local={"RAG": {"zh_chosen": "检索增强生成"}},
            preserve=["RAG"],
        )
        applied_terms = [a["term"] for a in result["applied"]]
        skipped_terms = [s["term"] for s in result["skipped"]]
        assert "RAG" not in applied_terms
        assert "RAG" not in skipped_terms

    def test_preserved_term_in_target_recorded(self) -> None:
        result = _diff(
            target_md="We use RAG in this paper.",
            paper_local={"RAG": {"zh_chosen": "检索增强生成"}},
            preserve=["RAG"],
        )
        preserved = [p["term"] for p in result["preserved_english"]]
        assert "RAG" in preserved


class TestHC5Violations:
    def test_controlled_present_no_violation(self) -> None:
        result = _diff(target_md="Use Anthropic API.", controlled=["Anthropic"])
        hc5 = [v for v in result["hc_violations"] if v["hc"] == "HC5"]
        assert hc5 == []

    def test_controlled_absent_raises_hc5(self) -> None:
        result = _diff(target_md="使用了人类学API。", controlled=["Anthropic"])
        hc5 = [v for v in result["hc_violations"] if v["hc"] == "HC5"]
        assert len(hc5) == 1
        assert hc5[0]["term"] == "Anthropic"

    def test_multiple_controlled_one_missing(self) -> None:
        result = _diff(
            target_md="这里有 RAG 但没有后者。",
            controlled=["RAG", "TACTIC"],
        )
        missing = {v["term"] for v in result["hc_violations"] if v["hc"] == "HC5"}
        assert "TACTIC" in missing
        assert "RAG" not in missing


class TestOutputSchema:
    def test_result_has_required_keys(self) -> None:
        result = _diff("text")
        for key in (
            "applied",
            "skipped",
            "preserved_english",
            "hc_violations",
            "cp4_violations",
        ):
            assert key in result

    def test_applied_entries_have_term_field(self) -> None:
        result = _diff(
            "嵌入向量",
            corpus_global={"embedding": {"zh_chosen": "嵌入向量"}},
        )
        for entry in result["applied"]:
            assert "term" in entry
            assert "zh_chosen" in entry
