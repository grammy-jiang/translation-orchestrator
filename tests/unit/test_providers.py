"""Unit tests for core.providers and core.errors (Phase 1)."""

from __future__ import annotations

from typing import Any

import pytest

from translation_orchestrator.core.errors import ProviderUnavailableError
from translation_orchestrator.core.providers import (
    CapabilityReport,
    GlossaryDiffInputs,
    GlossaryProvider,
    ProviderRegistry,
    RInputs,
    ScoringProvider,
    SignalProvider,
    StructureCheckResult,
    StructureProvider,
)

# ---------------------------------------------------------------------------
# Minimal concrete implementations for testing
# ---------------------------------------------------------------------------


class _FakeStructureProvider(StructureProvider):
    def check(
        self,
        source_md: str,
        target_md: str,
        structure_map: dict[str, Any],
        controlled_non_translation: list[str],
        blocks: list[dict[str, Any]] | None = None,
    ) -> StructureCheckResult:
        return StructureCheckResult(
            hc1_citation="pass",
            hc1_wikilink="pass",
            hc2_equation_figure="pass",
            hc5_controlled="pass",
            hc6_polarity="pass",
            hc10_verbatim_block="pass",
            numeral_integrity="pass",
            mask_leakage="pass",
        )

    def capability(self) -> CapabilityReport:
        return CapabilityReport(status="available", reason="fake structure provider")


class _FakeGlossaryProvider(GlossaryProvider):
    def diff(self, inputs: GlossaryDiffInputs) -> dict[str, Any]:
        return {"applied": [], "skipped": [], "hc_violations": []}

    def capability(self) -> CapabilityReport:
        return CapabilityReport(status="available", reason="fake glossary provider")


class _FakeScoringProvider(ScoringProvider):
    def score(self, inputs: RInputs) -> dict[str, Any]:
        return {"R": 0.1, "breakdown": {}, "fail_closed": False}

    def capability(self) -> CapabilityReport:
        return CapabilityReport(status="available", reason="fake scoring provider")


class _FakeSignalProvider(SignalProvider):
    def back_translate(self, text: str, source_lang: str, target_lang: str) -> str:
        return text

    def nli_score(self, premise: str, hypothesis: str) -> float:
        return 1.0

    def capability(self) -> CapabilityReport:
        return CapabilityReport(
            status="degraded", reason="fake signal provider (no model)"
        )


# ---------------------------------------------------------------------------
# ProviderUnavailableError
# ---------------------------------------------------------------------------


class TestProviderUnavailableError:
    def test_attributes_stored(self) -> None:
        exc = ProviderUnavailableError(
            "local-deterministic",
            "structure",
            "Call register_structure() first.",
        )
        assert exc.provider_name == "local-deterministic"
        assert exc.capability == "structure"
        assert exc.remediation == "Call register_structure() first."

    def test_is_exception(self) -> None:
        exc = ProviderUnavailableError("x", "y", "z")
        assert isinstance(exc, Exception)

    def test_str_contains_provider_name(self) -> None:
        exc = ProviderUnavailableError("my-provider", "scoring", "fix this")
        assert "my-provider" in str(exc)

    def test_str_contains_capability(self) -> None:
        exc = ProviderUnavailableError("p", "glossary", "remedy")
        assert "glossary" in str(exc)

    def test_str_contains_remediation(self) -> None:
        exc = ProviderUnavailableError("p", "c", "install the backend first")
        assert "install the backend first" in str(exc)


# ---------------------------------------------------------------------------
# CapabilityReport
# ---------------------------------------------------------------------------


class TestCapabilityReport:
    def test_to_dict_available(self) -> None:
        report = CapabilityReport(status="available", reason="ok")
        d = report.to_dict()
        assert d["status"] == "available"
        assert d["reason"] == "ok"

    def test_to_dict_unavailable(self) -> None:
        report = CapabilityReport(status="unavailable", reason="no backend")
        d = report.to_dict()
        assert d["status"] == "unavailable"

    def test_to_dict_degraded(self) -> None:
        report = CapabilityReport(status="degraded", reason="using fallback")
        d = report.to_dict()
        assert d["status"] == "degraded"

    def test_to_dict_empty_reason(self) -> None:
        report = CapabilityReport(status="available")
        d = report.to_dict()
        assert d["reason"] == ""


# ---------------------------------------------------------------------------
# ProviderRegistry — registration and lookup
# ---------------------------------------------------------------------------


class TestProviderRegistryRegistration:
    def test_register_and_get_structure(self) -> None:
        registry = ProviderRegistry()
        provider = _FakeStructureProvider()
        registry.register_structure("local-deterministic", provider)
        assert registry.get_structure("local-deterministic") is provider

    def test_register_and_get_glossary(self) -> None:
        registry = ProviderRegistry()
        provider = _FakeGlossaryProvider()
        registry.register_glossary("local-deterministic", provider)
        assert registry.get_glossary("local-deterministic") is provider

    def test_register_and_get_scoring(self) -> None:
        registry = ProviderRegistry()
        provider = _FakeScoringProvider()
        registry.register_scoring("local-deterministic", provider)
        assert registry.get_scoring("local-deterministic") is provider

    def test_register_and_get_signal(self) -> None:
        registry = ProviderRegistry()
        provider = _FakeSignalProvider()
        registry.register_signal("null", provider)
        assert registry.get_signal("null") is provider

    def test_lookup_returns_same_instance(self) -> None:
        """Registry resolution is deterministic: same name → same instance."""
        registry = ProviderRegistry()
        provider = _FakeStructureProvider()
        registry.register_structure("local-deterministic", provider)
        a = registry.get_structure("local-deterministic")
        b = registry.get_structure("local-deterministic")
        assert a is b

    def test_overwrite_registration(self) -> None:
        registry = ProviderRegistry()
        p1 = _FakeStructureProvider()
        p2 = _FakeStructureProvider()
        registry.register_structure("local-deterministic", p1)
        registry.register_structure("local-deterministic", p2)
        assert registry.get_structure("local-deterministic") is p2

    def test_independent_registries(self) -> None:
        r1 = ProviderRegistry()
        r2 = ProviderRegistry()
        provider = _FakeStructureProvider()
        r1.register_structure("local-deterministic", provider)
        with pytest.raises(ProviderUnavailableError):
            r2.get_structure("local-deterministic")


# ---------------------------------------------------------------------------
# ProviderRegistry — missing provider raises ProviderUnavailableError
# ---------------------------------------------------------------------------


class TestProviderRegistryMissing:
    def test_missing_structure_raises(self) -> None:
        registry = ProviderRegistry()
        with pytest.raises(ProviderUnavailableError) as exc_info:
            registry.get_structure("local-deterministic")
        assert exc_info.value.provider_name == "local-deterministic"
        assert exc_info.value.capability == "structure"

    def test_missing_glossary_raises(self) -> None:
        registry = ProviderRegistry()
        with pytest.raises(ProviderUnavailableError) as exc_info:
            registry.get_glossary("local-deterministic")
        assert exc_info.value.capability == "glossary"

    def test_missing_scoring_raises(self) -> None:
        registry = ProviderRegistry()
        with pytest.raises(ProviderUnavailableError) as exc_info:
            registry.get_scoring("local-deterministic")
        assert exc_info.value.capability == "scoring"

    def test_missing_signal_raises(self) -> None:
        registry = ProviderRegistry()
        with pytest.raises(ProviderUnavailableError) as exc_info:
            registry.get_signal("null")
        assert exc_info.value.capability == "signal"

    def test_error_remediation_not_empty(self) -> None:
        registry = ProviderRegistry()
        with pytest.raises(ProviderUnavailableError) as exc_info:
            registry.get_structure("missing")
        assert exc_info.value.remediation  # non-empty


# ---------------------------------------------------------------------------
# ProviderRegistry — capability_report
# ---------------------------------------------------------------------------


class TestProviderRegistryCapabilityReport:
    def test_empty_registry_empty_report(self) -> None:
        registry = ProviderRegistry()
        assert registry.capability_report() == {}

    def test_report_includes_all_registered(self) -> None:
        registry = ProviderRegistry()
        registry.register_structure("local-deterministic", _FakeStructureProvider())
        registry.register_glossary("local-deterministic", _FakeGlossaryProvider())
        registry.register_scoring("local-deterministic", _FakeScoringProvider())
        registry.register_signal("null", _FakeSignalProvider())
        report = registry.capability_report()
        assert "structure/local-deterministic" in report
        assert "glossary/local-deterministic" in report
        assert "scoring/local-deterministic" in report
        assert "signal/null" in report

    def test_report_values_are_dicts(self) -> None:
        registry = ProviderRegistry()
        registry.register_structure("local-deterministic", _FakeStructureProvider())
        report = registry.capability_report()
        value = report["structure/local-deterministic"]
        assert isinstance(value, dict)
        assert "status" in value
        assert "reason" in value

    def test_report_degraded_status_propagated(self) -> None:
        registry = ProviderRegistry()
        registry.register_signal("null", _FakeSignalProvider())
        report = registry.capability_report()
        assert report["signal/null"]["status"] == "degraded"


# ---------------------------------------------------------------------------
# Shared data types (smoke: instantiation and field access)
# ---------------------------------------------------------------------------


class TestSharedDataTypes:
    def test_structure_check_result_all_pass(self) -> None:
        result = StructureCheckResult(
            hc1_citation="pass",
            hc1_wikilink="pass",
            hc2_equation_figure="pass",
            hc5_controlled="pass",
            hc6_polarity="pass",
            hc10_verbatim_block="pass",
            numeral_integrity="pass",
            mask_leakage="pass",
        )
        assert result.hc1_citation == "pass"
        assert result.findings == []

    def test_structure_check_result_findings_default_empty(self) -> None:
        r1 = StructureCheckResult(
            hc1_citation="fail",
            hc1_wikilink="pass",
            hc2_equation_figure="missing",
            hc5_controlled="pass",
            hc6_polarity="pass",
            hc10_verbatim_block="pass",
            numeral_integrity="pass",
            mask_leakage="pass",
        )
        r2 = StructureCheckResult(
            hc1_citation="pass",
            hc1_wikilink="pass",
            hc2_equation_figure="pass",
            hc5_controlled="pass",
            hc6_polarity="pass",
            hc10_verbatim_block="pass",
            numeral_integrity="pass",
            mask_leakage="pass",
        )
        assert r1.findings is not r2.findings  # mutable default not shared

    def test_glossary_diff_inputs_defaults(self) -> None:
        inputs = GlossaryDiffInputs(
            target_md="test",
            paper_local_glossary={},
            corpus_global_glossary={},
            controlled_non_translation=[],
        )
        assert inputs.preserve_english_terms is None
        assert inputs.skim_glossary is None
        assert inputs.profile_first_mention_scope == "section"

    def test_r_inputs_none_qe_debiased(self) -> None:
        inputs = RInputs(
            section_id="sec-1",
            reviews={},
            qe_debiased=None,
            qe_raw=0.8,
            hc_violations=[],
            weights={},
            lambda_hc=0.5,
            lambda_qe=0.2,
        )
        assert inputs.qe_debiased is None
        assert inputs.qe_raw == 0.8
