"""Unit tests for translation_orchestrator.mcp_server module.

Tests all MCP tool functions directly (without starting the stdio server).
"""

from __future__ import annotations

from translation_orchestrator import __version__
from translation_orchestrator.core.providers import ProviderRegistry
from translation_orchestrator.mcp_server import (
    _default_registry,
    domains,
    gate_section,
    package_version,
    validate_package_assets,
)

# ---------------------------------------------------------------------------
# _default_registry
# ---------------------------------------------------------------------------


class TestDefaultRegistry:
    def test_returns_provider_registry(self) -> None:
        reg = _default_registry()
        assert isinstance(reg, ProviderRegistry)

    def test_has_structure_provider(self) -> None:
        reg = _default_registry()
        # Should not raise; local-deterministic is registered
        provider = reg.get_structure("local-deterministic")
        assert provider is not None

    def test_has_glossary_provider(self) -> None:
        reg = _default_registry()
        provider = reg.get_glossary("local-deterministic")
        assert provider is not None

    def test_has_scoring_provider(self) -> None:
        reg = _default_registry()
        provider = reg.get_scoring("local-deterministic")
        assert provider is not None


# ---------------------------------------------------------------------------
# package_version
# ---------------------------------------------------------------------------


class TestPackageVersion:
    def test_returns_version_string(self) -> None:
        result = package_version()
        assert result == __version__

    def test_version_non_empty(self) -> None:
        assert package_version() != ""


# ---------------------------------------------------------------------------
# domains
# ---------------------------------------------------------------------------


class TestDomains:
    def test_returns_list(self) -> None:
        result = domains()
        assert isinstance(result, list)
        assert len(result) > 0

    def test_contains_academic(self) -> None:
        result = domains()
        assert "academic" in result

    def test_contains_all_starters(self) -> None:
        result = domains()
        for d in ("academic", "news", "finance", "engineering", "legal", "marketing"):
            assert d in result, f"Missing domain: {d}"


# ---------------------------------------------------------------------------
# validate_package_assets
# ---------------------------------------------------------------------------


class TestValidatePackageAssets:
    def test_ok_is_true(self) -> None:
        result = validate_package_assets()
        assert result["ok"] is True

    def test_checked_files_contains_skill(self) -> None:
        result = validate_package_assets()
        assert any("SKILL.md" in f for f in result["checked_files"])


# ---------------------------------------------------------------------------
# gate_section
# ---------------------------------------------------------------------------


class TestGateSection:
    def test_clean_translation_accepted(self) -> None:
        result = gate_section(
            section_id="sec-001",
            source_md="The model performance is 0.95.",
            target_md="模型性能为0.95。",
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result["section_id"] == "sec-001"
        assert "accepted" in result

    def test_mask_leakage_escalated(self) -> None:
        result = gate_section(
            section_id="sec-002",
            source_md="Hello world.",
            target_md="你好{{MASK_001}}。",
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result["accepted"] is False

    def test_citation_mismatch_escalated(self) -> None:
        result = gate_section(
            section_id="sec-003",
            source_md="This was shown in [@smith2020].",
            target_md="这在文献中显示。",  # Missing citation
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result["accepted"] is False

    def test_result_has_required_keys(self) -> None:
        result = gate_section(
            section_id="sec-004",
            source_md="Temperature is 37°C.",
            target_md="温度为37°C。",
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert "section_id" in result
        assert "accepted" in result
        assert "R" in result
        assert "hc_violations" in result
        assert "escalation_reason" in result

    def test_numeral_mismatch_escalated(self) -> None:
        result = gate_section(
            section_id="sec-005",
            source_md="The accuracy is 98.7%.",
            target_md="准确率很高。",  # Missing numeral
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result["accepted"] is False

    def test_custom_tau_r(self) -> None:
        result = gate_section(
            section_id="sec-006",
            source_md="Results are satisfactory.",
            target_md="结果令人满意。",
            blocks={},
            glossaries={},
            profile="academic",
            tau_R=0.0,
        )
        # tau_R=0 means threshold is very strict → always escalates
        assert result["accepted"] is False

    def test_with_glossaries(self) -> None:
        result = gate_section(
            section_id="sec-007",
            source_md="The embedding dimension is 768.",
            target_md="嵌入向量维度为768。",
            blocks={},
            glossaries={"embedding": {"zh_chosen": "嵌入向量"}},
            profile="academic",
        )
        assert "section_id" in result

    def test_negation_mismatch_escalated(self) -> None:
        result = gate_section(
            section_id="sec-008",
            source_md="The model does not fail under any conditions.",
            target_md="该模型在任何条件下都会失败。",
            blocks={},
            glossaries={},
            profile="academic",
        )
        # HC6 polarity violation
        assert result["accepted"] is False
