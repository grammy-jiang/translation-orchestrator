"""Unit tests for LocalDeterministicStructureProvider (Phase 2)."""

from __future__ import annotations

from translation_orchestrator.core.providers import StructureCheckResult
from translation_orchestrator.core.structure_checker import (
    LocalDeterministicStructureProvider,
)

PROVIDER = LocalDeterministicStructureProvider()


def _check(source: str, target: str, controlled: list[str] | None = None, blocks=None):
    return PROVIDER.check(source, target, {}, controlled or [], blocks)


class TestCapability:
    def test_available(self) -> None:
        cap = PROVIDER.capability()
        assert cap.status == "available"
        assert "local" in cap.reason.lower()


class TestHC1Citation:
    def test_no_citations_in_source_passes(self) -> None:
        result = _check("Plain text with no refs.", "同样的文本。")
        assert result.hc1_citation == "pass"

    def test_latex_cite_present_in_target_passes(self) -> None:
        result = _check(r"See \cite{Smith2020}.", r"参见 \cite{Smith2020}.")
        assert result.hc1_citation == "pass"

    def test_latex_cite_missing_from_target_fails(self) -> None:
        result = _check(r"See \cite{Smith2020}.", "没有引用。")
        assert result.hc1_citation == "fail"
        assert any("Smith2020" in str(f) for f in result.findings)

    def test_pandoc_citekey_present(self) -> None:
        result = _check("As shown in [@Jones2021].", "如 [@Jones2021] 所示。")
        assert result.hc1_citation == "pass"

    def test_numeric_citation_present(self) -> None:
        result = _check("Prior work [1] shows this.", "之前的工作 [1] 表明了这一点。")
        assert result.hc1_citation == "pass"


class TestHC1Wikilink:
    def test_no_wikilinks_passes(self) -> None:
        result = _check("Normal text.", "普通文本。")
        assert result.hc1_wikilink == "pass"

    def test_wikilink_preserved_passes(self) -> None:
        result = _check(
            "See [[Architecture#Overview]].", "见 [[Architecture#Overview]]。"
        )
        assert result.hc1_wikilink == "pass"

    def test_wikilink_missing_fails(self) -> None:
        result = _check("See [[Architecture]].", "见系统设计。")
        assert result.hc1_wikilink == "fail"
        assert any("Architecture" in str(f) for f in result.findings)


class TestHC2EquationFigure:
    def test_no_refs_passes(self) -> None:
        result = _check("No equations.", "没有方程。")
        assert result.hc2_equation_figure == "pass"

    def test_ref_preserved_passes(self) -> None:
        result = _check(r"See \ref{eq:main}.", r"见 \ref{eq:main}。")
        assert result.hc2_equation_figure == "pass"

    def test_label_preserved_passes(self) -> None:
        result = _check(r"\label{fig:arch}", r"\label{fig:arch}")
        assert result.hc2_equation_figure == "pass"

    def test_ref_missing_fails(self) -> None:
        result = _check(r"See \ref{eq:main}.", "见方程。")
        assert result.hc2_equation_figure == "fail"


class TestHC5Controlled:
    def test_no_controlled_terms_passes(self) -> None:
        result = _check("Use RAG here.", "这里使用了检索增强生成。", controlled=[])
        assert result.hc5_controlled == "pass"

    def test_controlled_term_present_passes(self) -> None:
        result = _check("Use RAG here.", "这里使用了 RAG。", controlled=["RAG"])
        assert result.hc5_controlled == "pass"

    def test_controlled_term_absent_fails(self) -> None:
        result = _check("Use RAG here.", "这里使用了检索增强生成。", controlled=["RAG"])
        assert result.hc5_controlled == "fail"
        assert any("RAG" in str(f) for f in result.findings)

    def test_multiple_terms_one_missing_fails(self) -> None:
        result = _check(
            "Use RAG and TACTIC.",
            "使用了 RAG 但翻译了后者。",
            controlled=["RAG", "TACTIC"],
        )
        assert result.hc5_controlled == "fail"


class TestHC6Polarity:
    def test_no_negation_passes(self) -> None:
        result = _check("The model works well.", "该模型表现良好。")
        assert result.hc6_polarity == "pass"

    def test_negation_preserved_passes(self) -> None:
        result = _check("The model does not work.", "该模型不起作用。")
        assert result.hc6_polarity == "pass"

    def test_negation_dropped_fails(self) -> None:
        result = _check("The model does not work.", "该模型起作用。")
        assert result.hc6_polarity == "fail"

    def test_contrastive_dropped_fails(self) -> None:
        result = _check("However, the results differ.", "结果有所不同。")
        assert result.hc6_polarity == "fail"


class TestHC10VerbatimBlocks:
    def test_none_blocks_returns_missing(self) -> None:
        result = _check("code block", "code block", blocks=None)
        assert result.hc10_verbatim_block == "missing"

    def test_empty_blocks_passes(self) -> None:
        result = _check("no verbatim blocks", "无逐字块", blocks=[])
        assert result.hc10_verbatim_block == "pass"

    def test_verbatim_block_no_hash_returns_missing(self) -> None:
        blocks = [{"id": "b1", "policy": "verbatim"}]
        result = _check("content", "内容", blocks=blocks)
        assert result.hc10_verbatim_block == "missing"

    def test_prose_block_ignored(self) -> None:
        blocks = [{"id": "b1", "policy": "prose"}]
        result = _check("content", "内容", blocks=blocks)
        assert result.hc10_verbatim_block == "pass"


class TestNumeralIntegrity:
    def test_no_numerals_passes(self) -> None:
        result = _check("Some text.", "一些文本。")
        assert result.numeral_integrity == "pass"

    def test_numeral_preserved_passes(self) -> None:
        result = _check("Section 42 covers this.", "第 42 节涵盖了这一点。")
        assert result.numeral_integrity == "pass"

    def test_numeral_missing_fails(self) -> None:
        result = _check("Section 42 is important.", "这一节很重要。")
        assert result.numeral_integrity == "fail"


class TestMaskLeakage:
    def test_no_mask_passes(self) -> None:
        result = _check("Text.", "文本。")
        assert result.mask_leakage == "pass"

    def test_mask_placeholder_in_target_fails(self) -> None:
        result = _check("Text.", "文本 {{MASK_CITE_c001}} 结束。")
        assert result.mask_leakage == "fail"
        assert any("MASK_CITE_c001" in str(f) for f in result.findings)


class TestAllPassResult:
    def test_returns_structure_check_result_type(self) -> None:
        result = _check("Hello.", "你好。")
        assert isinstance(result, StructureCheckResult)

    def test_findings_is_list(self) -> None:
        result = _check("Hello.", "你好。")
        assert isinstance(result.findings, list)
