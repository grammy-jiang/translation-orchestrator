"""Fixture regression tests for eval-fixtures.jsonl across all domains.

These tests run every fixture in the bundled JSONL through run_section_gate
and assert the expected gate outcome matches the actual outcome. They form
part of the manifest regression suite and must stay green on every commit.
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from translation_orchestrator.core.glossary_differ import (
    LocalDeterministicGlossaryProvider,
)
from translation_orchestrator.core.pipeline import run_section_gate
from translation_orchestrator.core.providers import ProviderRegistry
from translation_orchestrator.core.scorer import LocalDeterministicScoringProvider
from translation_orchestrator.core.structure_checker import (
    LocalDeterministicStructureProvider,
)

# ---------------------------------------------------------------------------
# Registry helper
# ---------------------------------------------------------------------------

_TAU_R = 0.3


def _make_registry() -> ProviderRegistry:
    registry = ProviderRegistry()
    registry.register_structure(
        "local-deterministic", LocalDeterministicStructureProvider()
    )
    registry.register_glossary(
        "local-deterministic", LocalDeterministicGlossaryProvider()
    )
    registry.register_scoring(
        "local-deterministic", LocalDeterministicScoringProvider()
    )
    return registry


# ---------------------------------------------------------------------------
# Fixture loading helpers
# ---------------------------------------------------------------------------

def _fixtures_path(domain: str) -> Path:
    traversable = (
        resources.files("translation_orchestrator.plugin_data")
        / "skills"
        / "translation-orchestrator"
        / "references"
        / domain
        / "eval-fixtures.jsonl"
    )
    return Path(str(traversable))


def _load_fixtures(domain: str) -> list[dict[str, Any]]:
    path = _fixtures_path(domain)
    lines = [ln for ln in path.read_text().splitlines() if ln.strip()]
    return [json.loads(ln) for ln in lines]


# ---------------------------------------------------------------------------
# Parametrised tests
# ---------------------------------------------------------------------------

def _gate_params(domain: str) -> list[tuple[str, str, str, str, str]]:
    """Return (domain, section_id, source_md, target_md, expected_gate) tuples."""
    params = []
    for fixture in _load_fixtures(domain):
        params.append(
            (
                domain,
                fixture["section_id"],
                fixture.get("source_md", ""),
                fixture.get("reference_zh", ""),
                fixture.get("expected_gate", "accept"),
            )
        )
    return params


_ACADEMIC_PARAMS = _gate_params("academic")
_ENGINEERING_PARAMS = _gate_params("engineering")
_SOFTWARE_PARAMS = _gate_params("software-docs")


class TestAcademicFixtureRegression:
    """All academic fixtures must produce their declared expected_gate outcome."""

    @pytest.mark.parametrize(
        ("domain", "section_id", "source_md", "target_md", "expected_gate"),
        _ACADEMIC_PARAMS,
        ids=[p[1] for p in _ACADEMIC_PARAMS],
    )
    def test_fixture_gate_outcome(
        self,
        domain: str,
        section_id: str,
        source_md: str,
        target_md: str,
        expected_gate: str,
    ) -> None:
        registry = _make_registry()
        result = run_section_gate(
            section_id=section_id,
            source_md=source_md,
            target_md=target_md,
            providers=registry,
            blocks={},
            glossaries={},
            profile="",
            tau_R=_TAU_R,
        )
        actual_gate = "accept" if result.accepted else "escalate"
        assert actual_gate == expected_gate, (
            f"{domain}/{section_id}: expected={expected_gate} actual={actual_gate} "
            f"R={result.R} hc_violations={result.hc_violations} "
            f"escalation_reason={result.escalation_reason!r}"
        )


class TestEngineeringFixtureRegression:
    """All engineering fixtures must produce their declared expected_gate outcome."""

    @pytest.mark.parametrize(
        ("domain", "section_id", "source_md", "target_md", "expected_gate"),
        _ENGINEERING_PARAMS,
        ids=[p[1] for p in _ENGINEERING_PARAMS],
    )
    def test_fixture_gate_outcome(
        self,
        domain: str,
        section_id: str,
        source_md: str,
        target_md: str,
        expected_gate: str,
    ) -> None:
        registry = _make_registry()
        result = run_section_gate(
            section_id=section_id,
            source_md=source_md,
            target_md=target_md,
            providers=registry,
            blocks={},
            glossaries={},
            profile="",
            tau_R=_TAU_R,
        )
        actual_gate = "accept" if result.accepted else "escalate"
        assert actual_gate == expected_gate, (
            f"{domain}/{section_id}: expected={expected_gate} actual={actual_gate} "
            f"R={result.R} hc_violations={result.hc_violations} "
            f"escalation_reason={result.escalation_reason!r}"
        )


class TestSoftwareDocsFixtureRegression:
    """All software-docs fixtures must produce their declared expected_gate outcome."""

    @pytest.mark.parametrize(
        ("domain", "section_id", "source_md", "target_md", "expected_gate"),
        _SOFTWARE_PARAMS,
        ids=[p[1] for p in _SOFTWARE_PARAMS],
    )
    def test_fixture_gate_outcome(
        self,
        domain: str,
        section_id: str,
        source_md: str,
        target_md: str,
        expected_gate: str,
    ) -> None:
        registry = _make_registry()
        result = run_section_gate(
            section_id=section_id,
            source_md=source_md,
            target_md=target_md,
            providers=registry,
            blocks={},
            glossaries={},
            profile="",
            tau_R=_TAU_R,
        )
        actual_gate = "accept" if result.accepted else "escalate"
        assert actual_gate == expected_gate, (
            f"{domain}/{section_id}: expected={expected_gate} actual={actual_gate} "
            f"R={result.R} hc_violations={result.hc_violations} "
            f"escalation_reason={result.escalation_reason!r}"
        )


class TestFixtureMinimumCount:
    """Each domain must have the minimum required fixture count."""

    def test_academic_minimum_count(self) -> None:
        """Academic domain requires ≥ 20 fixtures."""
        fixtures = _load_fixtures("academic")
        assert len(fixtures) >= 20, f"Academic: only {len(fixtures)} fixtures (need ≥ 20)"

    def test_engineering_minimum_count(self) -> None:
        """Engineering domain requires ≥ 15 fixtures."""
        fixtures = _load_fixtures("engineering")
        assert len(fixtures) >= 15, f"Engineering: only {len(fixtures)} fixtures (need ≥ 15)"

    def test_software_docs_minimum_count(self) -> None:
        """Software-docs domain requires ≥ 15 fixtures."""
        fixtures = _load_fixtures("software-docs")
        assert len(fixtures) >= 15, f"Software-docs: only {len(fixtures)} fixtures (need ≥ 15)"

    def test_academic_adversarial_count(self) -> None:
        """Academic domain requires ≥ 5 adversarial fixtures (section_id starts with 'adv-')."""
        fixtures = _load_fixtures("academic")
        adv = [f for f in fixtures if f["section_id"].startswith("adv-")]
        assert len(adv) >= 5, f"Academic: only {len(adv)} adversarial fixtures (need ≥ 5)"

    def test_academic_acceptance_rate(self) -> None:
        """Non-adversarial academic fixtures must achieve ≥ 85% acceptance at tau_R=0.3."""
        registry = _make_registry()
        fixtures = _load_fixtures("academic")
        non_adv = [f for f in fixtures if not f["section_id"].startswith("adv-")]
        accepted = 0
        for fixture in non_adv:
            result = run_section_gate(
                section_id=fixture["section_id"],
                source_md=fixture.get("source_md", ""),
                target_md=fixture.get("reference_zh", ""),
                providers=registry,
                blocks={},
                glossaries={},
                profile="",
                tau_R=_TAU_R,
            )
            if result.accepted:
                accepted += 1
        rate = accepted / len(non_adv)
        assert rate >= 0.85, (
            f"Academic non-adversarial acceptance rate {rate:.1%} < 85% "
            f"({accepted}/{len(non_adv)})"
        )
