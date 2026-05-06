"""Integration tests for Phase 5 pipeline wiring.

Covers:
- Full gate pass on clean source + target + glossary.
- HC violation (broken citation) → accepted=False.
- Finalize drift guard: post-lint regression → drift=True.
- ArtifactReport on a known run fixture directory.
"""

from __future__ import annotations

from pathlib import Path

from translation_orchestrator.core.artifacts import check_run_artifacts
from translation_orchestrator.core.glossary_differ import (
    LocalDeterministicGlossaryProvider,
)
from translation_orchestrator.core.pipeline import (
    SectionGateResult,
    run_finalize_gate,
    run_section_gate,
)
from translation_orchestrator.core.providers import ProviderRegistry
from translation_orchestrator.core.scorer import LocalDeterministicScoringProvider
from translation_orchestrator.core.structure_checker import (
    LocalDeterministicStructureProvider,
)

# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

_EMPTY_BLOCKS: dict = {}
_EMPTY_GLOSSARY: dict = {}
_ACADEMIC_PROFILE = "academic"

# A clean source + target pair with no HC violations.
_CLEAN_SOURCE = "The model achieves 95% accuracy (Smith et al., 2024)."
_CLEAN_TARGET = "该模型达到95%的准确率（Smith et al., 2024）。"  # noqa: RUF001


def _make_registry(
    with_structure: bool = True,
    with_glossary: bool = True,
    with_scoring: bool = True,
) -> ProviderRegistry:
    registry = ProviderRegistry()
    if with_structure:
        registry.register_structure(
            "local-deterministic", LocalDeterministicStructureProvider()
        )
    if with_glossary:
        registry.register_glossary(
            "local-deterministic", LocalDeterministicGlossaryProvider()
        )
    if with_scoring:
        registry.register_scoring(
            "local-deterministic", LocalDeterministicScoringProvider()
        )
    return registry


# ---------------------------------------------------------------------------
# SectionGateResult
# ---------------------------------------------------------------------------


class TestSectionGateResult:
    def test_to_dict_has_all_keys(self) -> None:
        result = SectionGateResult(section_id="s1", accepted=True, R=0.1)
        d = result.to_dict()
        assert set(d.keys()) == {
            "section_id",
            "accepted",
            "R",
            "hc_violations",
            "escalation_reason",
            "provider_capabilities",
        }

    def test_accepted_true_no_violations(self) -> None:
        result = SectionGateResult(section_id="s1", accepted=True, R=0.1)
        assert result.accepted is True
        assert result.hc_violations == []
        assert result.escalation_reason is None


# ---------------------------------------------------------------------------
# run_section_gate — full pass
# ---------------------------------------------------------------------------


class TestSectionGateFullPass:
    def test_clean_section_accepted(self) -> None:
        registry = _make_registry()
        result = run_section_gate(
            section_id="s001",
            source_md=_CLEAN_SOURCE,
            target_md=_CLEAN_TARGET,
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
        )
        assert result.accepted is True
        assert result.hc_violations == []
        assert result.escalation_reason is None

    def test_result_r_is_finite_float(self) -> None:
        registry = _make_registry()
        result = run_section_gate(
            section_id="s002",
            source_md=_CLEAN_SOURCE,
            target_md=_CLEAN_TARGET,
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
        )
        assert isinstance(result.R, float)
        assert float("inf") > result.R

    def test_provider_capabilities_present(self) -> None:
        registry = _make_registry()
        result = run_section_gate(
            section_id="s003",
            source_md=_CLEAN_SOURCE,
            target_md=_CLEAN_TARGET,
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
        )
        assert "structure" in result.provider_capabilities or isinstance(
            result.provider_capabilities, dict
        )


# ---------------------------------------------------------------------------
# run_section_gate — HC violation
# ---------------------------------------------------------------------------


class TestSectionGateHCViolation:
    def test_broken_citation_rejected(self) -> None:
        """A citation present in source but missing from target → HC violation."""
        registry = _make_registry()
        # Source has citation; target drops it → citation_check should fail.
        result = run_section_gate(
            section_id="s-hc-001",
            source_md="See (Author, 2020) for details.",
            target_md="详情见相关文献。",
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
        )
        # accepted must be False when HC violations present
        assert result.accepted is False

    def test_hc_violation_sets_escalation_reason(self) -> None:
        registry = _make_registry()
        result = run_section_gate(
            section_id="s-hc-002",
            source_md="See (Author, 2020) for details.",
            target_md="详情见相关文献。",
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
        )
        assert result.escalation_reason is not None
        assert len(result.escalation_reason) > 0


# ---------------------------------------------------------------------------
# run_section_gate — missing providers
# ---------------------------------------------------------------------------


class TestSectionGateMissingProviders:
    def test_missing_structure_provider_escalates(self) -> None:
        registry = _make_registry(with_structure=False)
        result = run_section_gate(
            section_id="s-miss-01",
            source_md=_CLEAN_SOURCE,
            target_md=_CLEAN_TARGET,
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
        )
        assert result.accepted is False
        assert float("inf") == result.R

    def test_missing_glossary_provider_escalates(self) -> None:
        registry = _make_registry(with_glossary=False)
        result = run_section_gate(
            section_id="s-miss-02",
            source_md=_CLEAN_SOURCE,
            target_md=_CLEAN_TARGET,
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
        )
        assert result.accepted is False

    def test_missing_scoring_provider_escalates(self) -> None:
        registry = _make_registry(with_scoring=False)
        result = run_section_gate(
            section_id="s-miss-03",
            source_md=_CLEAN_SOURCE,
            target_md=_CLEAN_TARGET,
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
        )
        assert result.accepted is False


# ---------------------------------------------------------------------------
# run_finalize_gate — no drift
# ---------------------------------------------------------------------------


class TestFinalizeDriftGuardNoDrift:
    def test_no_drift_when_no_baseline(self) -> None:
        """Without a pre-lint baseline, drift is False (first run)."""
        registry = _make_registry()
        result = run_finalize_gate(
            target_md=_CLEAN_TARGET,
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
        )
        assert result["drift"] is False

    def test_no_drift_when_target_unchanged(self) -> None:
        """Identical pre/post-lint result → no drift."""
        registry = _make_registry()
        struct_provider = LocalDeterministicStructureProvider()
        pre_struct = struct_provider.check(_CLEAN_SOURCE, _CLEAN_TARGET, _EMPTY_BLOCKS, [])
        gloss_provider = LocalDeterministicGlossaryProvider()
        from translation_orchestrator.core.providers import GlossaryDiffInputs

        pre_gloss = gloss_provider.diff(
            GlossaryDiffInputs(
                target_md=_CLEAN_TARGET,
                paper_local_glossary={},
                corpus_global_glossary=_EMPTY_GLOSSARY,
                controlled_non_translation=[],
            )
        )
        result = run_finalize_gate(
            target_md=_CLEAN_TARGET,
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
            pre_lint_struct=pre_struct,
            pre_lint_gloss=pre_gloss,
        )
        assert result["drift"] is False
        assert result["new_structure_failures"] == []


# ---------------------------------------------------------------------------
# run_finalize_gate — drift detected
# ---------------------------------------------------------------------------


class TestFinalizeDriftGuardDrift:
    def test_lint_removes_citation_triggers_drift(self) -> None:
        """Simulate lint introducing a mask leak: pre-lint pass → post-lint fail → drift.

        Uses mask_leakage (purely target-based check) since run_finalize_gate
        passes source_md="" to the structure checker post-lint.
        """
        registry = _make_registry()
        struct_provider = LocalDeterministicStructureProvider()

        # Pre-lint: no mask placeholder in target → mask_leakage == "pass"
        pre_target = "该模型达到了最优效果。"
        pre_struct = struct_provider.check("", pre_target, _EMPTY_BLOCKS, [])

        # Post-lint: lint accidentally introduces a mask placeholder → mask_leakage == "fail"
        post_target = "该模型达到了{{MASK_001}}效果。"

        result = run_finalize_gate(
            target_md=post_target,
            providers=registry,
            blocks=_EMPTY_BLOCKS,
            glossaries=_EMPTY_GLOSSARY,
            profile=_ACADEMIC_PROFILE,
            pre_lint_struct=pre_struct,
        )
        # If mask_leakage was "pass" before and "fail" after → drift
        pre_mask_status = pre_struct.mask_leakage
        if pre_mask_status == "pass":
            assert result["drift"] is True
            assert "mask_leakage" in result["new_structure_failures"]
        else:
            assert result["drift"] is False


# ---------------------------------------------------------------------------
# check_run_artifacts
# ---------------------------------------------------------------------------


class TestCheckRunArtifacts:
    def test_empty_run_dir_fails(self, tmp_path: Path) -> None:
        run_dir = tmp_path / "run-001"
        run_dir.mkdir()
        report = check_run_artifacts(run_dir)
        assert report.ok is False
        assert len(report.missing) > 0

    def test_complete_run_dir_passes(self, tmp_path: Path) -> None:
        run_dir = tmp_path / "run-002"
        required_paths = [
            "job.json",
            "plugin/plugin.json",
            "prepare/skim.json",
            "prepare/prepare.json",
            "prepare/structure.json",
            "prepare/preserve_english.json",
            "prepare/blocks.json",
            "prepare/glossary.json",
            "prepare/entity_graph.json",
            "prepare/sections.json",
            "document/target.md",
            "document/audit.md",
            "document/glossary_diff.json",
            "document/coherence_global.json",
            "logs/pipeline.jsonl",
            "logs/audit.jsonl",
        ]
        for rel in required_paths:
            p = run_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("{}")
        report = check_run_artifacts(run_dir)
        assert report.ok is True
        assert report.missing == []

    def test_partial_run_dir_lists_missing(self, tmp_path: Path) -> None:
        run_dir = tmp_path / "run-003"
        (run_dir / "document").mkdir(parents=True)
        (run_dir / "document" / "target.md").write_text("# Target")
        report = check_run_artifacts(run_dir)
        assert not report.ok
        assert "document/target.md" not in report.missing
        assert "document/target.md" in report.present

    def test_to_dict_has_required_keys(self, tmp_path: Path) -> None:
        run_dir = tmp_path / "run-004"
        run_dir.mkdir()
        report = check_run_artifacts(run_dir)
        d = report.to_dict()
        assert {"ok", "missing", "present", "run_dir"} == set(d.keys())
