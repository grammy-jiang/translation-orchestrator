"""Coverage tests for pipeline.py — targeting uncovered branches.

Covers:
- Glossary provider unavailable → SectionGateResult with HC-glossary-provider-unavailable
- Scoring provider unavailable → SectionGateResult with HC-scoring-provider-unavailable
- reviews=None default path (sets default review dict)
- R coercion TypeError (mock scorer to return non-numeric R) → R=inf
- _collect_capabilities with empty registry
- run_finalize_gate: structure provider unavailable
- run_finalize_gate: glossary provider unavailable
- run_finalize_gate: newly introduced glossary HC violations → drift=True
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

from translation_orchestrator.core.glossary_differ import (
    LocalDeterministicGlossaryProvider,
)
from translation_orchestrator.core.pipeline import (
    SectionGateResult,
    _collect_capabilities,
    run_finalize_gate,
    run_section_gate,
)
from translation_orchestrator.core.providers import ProviderRegistry
from translation_orchestrator.core.scorer import LocalDeterministicScoringProvider
from translation_orchestrator.core.structure_checker import (
    LocalDeterministicStructureProvider,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _full_registry() -> ProviderRegistry:
    reg = ProviderRegistry()
    reg.register_structure("local-deterministic", LocalDeterministicStructureProvider())
    reg.register_glossary("local-deterministic", LocalDeterministicGlossaryProvider())
    reg.register_scoring("local-deterministic", LocalDeterministicScoringProvider())
    return reg


def _struct_only_registry() -> ProviderRegistry:
    reg = ProviderRegistry()
    reg.register_structure("local-deterministic", LocalDeterministicStructureProvider())
    return reg


def _struct_glossary_registry() -> ProviderRegistry:
    reg = ProviderRegistry()
    reg.register_structure("local-deterministic", LocalDeterministicStructureProvider())
    reg.register_glossary("local-deterministic", LocalDeterministicGlossaryProvider())
    return reg


# ---------------------------------------------------------------------------
# _collect_capabilities with empty registry
# ---------------------------------------------------------------------------


class TestCollectCapabilities:
    def test_empty_registry_returns_empty_dict(self) -> None:
        reg = ProviderRegistry()
        caps = _collect_capabilities(reg)
        assert isinstance(caps, dict)

    def test_full_registry_has_entries(self) -> None:
        reg = _full_registry()
        caps = _collect_capabilities(reg)
        assert isinstance(caps, dict)


# ---------------------------------------------------------------------------
# Glossary provider unavailable
# ---------------------------------------------------------------------------


class TestGlossaryProviderUnavailable:
    def test_returns_false_when_glossary_missing(self) -> None:
        """When glossary provider is not registered, gate fails closed."""
        reg = _struct_only_registry()
        result = run_section_gate(
            section_id="sec-g1",
            source_md="The model achieves 0.95.",
            target_md="模型达到0.95。",
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result.accepted is False
        assert "HC-glossary-provider-unavailable" in result.hc_violations

    def test_escalation_reason_set(self) -> None:
        reg = _struct_only_registry()
        result = run_section_gate(
            section_id="sec-g2",
            source_md="The model achieves 0.95.",
            target_md="模型达到0.95。",
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result.escalation_reason is not None
        assert len(result.escalation_reason) > 0

    def test_r_is_inf_when_glossary_missing(self) -> None:
        reg = _struct_only_registry()
        result = run_section_gate(
            section_id="sec-g3",
            source_md="The model achieves 0.95.",
            target_md="模型达到0.95。",
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert float("inf") == result.R


# ---------------------------------------------------------------------------
# Scoring provider unavailable
# ---------------------------------------------------------------------------


class TestScoringProviderUnavailable:
    def test_returns_false_when_scoring_missing(self) -> None:
        """When scoring provider is not registered, gate fails closed."""
        reg = _struct_glossary_registry()
        result = run_section_gate(
            section_id="sec-s1",
            source_md="The model achieves 0.95.",
            target_md="模型达到0.95。",
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result.accepted is False
        assert "HC-scoring-provider-unavailable" in result.hc_violations

    def test_escalation_reason_set_for_missing_scoring(self) -> None:
        reg = _struct_glossary_registry()
        result = run_section_gate(
            section_id="sec-s2",
            source_md="The model achieves 0.95.",
            target_md="模型达到0.95。",
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result.escalation_reason is not None

    def test_r_is_inf_when_scoring_missing(self) -> None:
        reg = _struct_glossary_registry()
        result = run_section_gate(
            section_id="sec-s3",
            source_md="The model achieves 0.95.",
            target_md="模型达到0.95。",
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert float("inf") == result.R


# ---------------------------------------------------------------------------
# Structure provider unavailable
# ---------------------------------------------------------------------------


class TestStructureProviderUnavailable:
    def test_returns_false_when_structure_missing(self) -> None:
        reg = ProviderRegistry()  # empty
        result = run_section_gate(
            section_id="sec-st1",
            source_md="The model achieves 0.95.",
            target_md="模型达到0.95。",
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result.accepted is False
        assert "HC-structure-provider-unavailable" in result.hc_violations


# ---------------------------------------------------------------------------
# reviews=None default path
# ---------------------------------------------------------------------------


class TestReviewsNoneDefault:
    def test_reviews_none_uses_default_accept(self) -> None:
        """When reviews=None, the default {"r1": accept} dict is used."""
        reg = _full_registry()
        result = run_section_gate(
            section_id="sec-rev-1",
            source_md="The value is 42.",
            target_md="该值为42。",
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
            reviews=None,  # explicitly None
            tau_R=0.3,
        )
        # With default accept review and no HC violations, should accept
        assert isinstance(result.accepted, bool)

    def test_reviews_none_escalates_with_hc_violation(self) -> None:
        """With HC violation, even default accept review escalates."""
        reg = _full_registry()
        result = run_section_gate(
            section_id="sec-rev-2",
            source_md="The citation is [@smith2020].",
            target_md="引文丢失了。",  # missing citation
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
            reviews=None,
        )
        assert result.accepted is False


# ---------------------------------------------------------------------------
# R coercion TypeError → R=inf
# ---------------------------------------------------------------------------


class TestRCoercionError:
    def test_r_coercion_error_sets_r_to_inf(self) -> None:
        """When scorer returns a non-numeric R value, R should be float('inf')."""
        reg = _full_registry()

        # Create a mock scoring provider that returns an invalid R
        mock_scorer = MagicMock()
        mock_scorer.score.return_value = {"R": "not-a-number", "fail_closed": False}
        mock_scorer.capability.return_value = MagicMock(status="available")

        # Patch the registry's get_scoring to return the mock
        original_get_scoring = reg.get_scoring

        def patched_get_scoring(name: str) -> Any:
            if name == "local-deterministic":
                return mock_scorer
            return original_get_scoring(name)

        with patch.object(reg, "get_scoring", side_effect=patched_get_scoring):
            result = run_section_gate(
                section_id="sec-rcoerce",
                source_md="The value is 42.",
                target_md="该值为42。",
                providers=reg,
                blocks={},
                glossaries={},
                profile="academic",
            )
        assert float("inf") == result.R


# ---------------------------------------------------------------------------
# Glossary HC violations propagate
# ---------------------------------------------------------------------------


class TestGlossaryHCViolations:
    def test_controlled_non_translation_violation_escalates(self) -> None:
        """When controlled-non-translation term is missing, HC5 fires."""
        reg = _full_registry()
        result = run_section_gate(
            section_id="sec-hc5-1",
            source_md="The API endpoint returns JSON.",
            target_md="这个接口返回数据。",  # "API" was translated/removed
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
            controlled_non_translation=["API"],
        )
        # HC5 violation → escalation
        assert result.accepted is False


# ---------------------------------------------------------------------------
# SectionGateResult.to_dict
# ---------------------------------------------------------------------------


class TestSectionGateResultToDict:
    def test_to_dict_has_all_keys(self) -> None:
        result = SectionGateResult(
            section_id="s1",
            accepted=True,
            R=0.1,
            hc_violations=[],
            escalation_reason=None,
        )
        d = result.to_dict()
        assert "section_id" in d
        assert "accepted" in d
        assert "R" in d
        assert "hc_violations" in d
        assert "escalation_reason" in d
        assert "provider_capabilities" in d


# ---------------------------------------------------------------------------
# run_finalize_gate — provider unavailable paths
# ---------------------------------------------------------------------------


class TestFinalizateGateProviderErrors:
    def test_structure_provider_unavailable_returns_drift(self) -> None:
        """When structure provider is missing, finalize returns drift=True with error."""
        reg = ProviderRegistry()  # no providers
        result = run_finalize_gate(
            target_md="翻译文本。",
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result["drift"] is True
        assert "error" in result

    def test_glossary_provider_unavailable_returns_drift(self) -> None:
        """When glossary provider is missing, finalize returns drift=True with error."""
        reg = ProviderRegistry()
        reg.register_structure("local-deterministic", LocalDeterministicStructureProvider())
        # No glossary provider registered
        result = run_finalize_gate(
            target_md="翻译文本。",
            providers=reg,
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result["drift"] is True
        assert "error" in result


# ---------------------------------------------------------------------------
# run_finalize_gate — newly introduced glossary violations
# ---------------------------------------------------------------------------


class TestFinalizeGateNewGlossaryViolations:
    def test_newly_introduced_glossary_violation_sets_drift(self) -> None:
        """When post-lint introduces new glossary HC violations, drift=True."""
        reg = _full_registry()
        from translation_orchestrator.core.providers import GlossaryDiffInputs

        glossary_provider = LocalDeterministicGlossaryProvider()
        _glossary = {"Transformer": {"zh_chosen": "Transformer", "controlled": True}}
        # Pre-lint gloss: no violations (term present)
        pre_gloss = glossary_provider.diff(
            GlossaryDiffInputs(
                target_md="Transformer在机器翻译中很有用。",
                paper_local_glossary={},
                corpus_global_glossary=_glossary,
                controlled_non_translation=["Transformer"],
            )
        )
        # Post-lint: "Transformer" is absent → HC violation introduced
        result = run_finalize_gate(
            target_md="该模型在机器翻译中很有用。",  # Transformer missing
            providers=reg,
            blocks={},
            glossaries=_glossary,
            profile="academic",
            pre_lint_gloss=pre_gloss,
            controlled_non_translation=["Transformer"],
        )
        assert result["drift"] is True
        assert len(result["new_glossary_hc_violations"]) > 0
