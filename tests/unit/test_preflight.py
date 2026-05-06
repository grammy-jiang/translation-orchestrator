"""Unit tests for the preflight capability gate (Phase 4)."""

from __future__ import annotations

import unittest.mock

from translation_orchestrator.core.glossary_differ import (
    LocalDeterministicGlossaryProvider,
)
from translation_orchestrator.core.preflight import PreflightReport, run_preflight
from translation_orchestrator.core.providers import ProviderRegistry
from translation_orchestrator.core.scorer import LocalDeterministicScoringProvider
from translation_orchestrator.core.structure_checker import (
    LocalDeterministicStructureProvider,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_GREEN_JOB: dict = {
    "job_id": "test-job",
    "source_path": "input.md",
    "target_language": "zh-CN",
    "profile": "academic",
    "classification": "green",
    "created_at": "2026-01-01T00:00:00Z",
    "signal_config": {"provider": "none"},
}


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
# PreflightReport
# ---------------------------------------------------------------------------


class TestPreflightReport:
    def test_ok_when_no_blockers(self) -> None:
        report = PreflightReport(ok=True)
        assert report.ok is True
        assert report.blockers == []

    def test_not_ok_when_blockers(self) -> None:
        report = PreflightReport(ok=False, blockers=["missing tool"])
        assert report.ok is False

    def test_to_dict_has_required_keys(self) -> None:
        report = PreflightReport(
            ok=False,
            blockers=["b1"],
            warnings=["w1"],
            remediation={"b1": "fix it"},
        )
        d = report.to_dict()
        assert d["ok"] is False
        assert d["blockers"] == ["b1"]
        assert d["warnings"] == ["w1"]
        assert d["remediation"] == {"b1": "fix it"}


# ---------------------------------------------------------------------------
# run_preflight — full pass
# ---------------------------------------------------------------------------


class TestPreflightAllPass:
    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_ok_when_everything_present(self, mock_which) -> None:
        registry = _make_registry()
        report = run_preflight(_GREEN_JOB, registry)
        assert report.ok is True
        assert report.blockers == []


# ---------------------------------------------------------------------------
# run_preflight — missing providers
# ---------------------------------------------------------------------------


class TestMissingProviders:
    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_missing_structure_provider_is_blocker(self, mock_which) -> None:
        registry = _make_registry(with_structure=False)
        report = run_preflight(_GREEN_JOB, registry)
        assert report.ok is False
        assert any("structure" in b.lower() for b in report.blockers)

    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_missing_glossary_provider_is_blocker(self, mock_which) -> None:
        registry = _make_registry(with_glossary=False)
        report = run_preflight(_GREEN_JOB, registry)
        assert report.ok is False
        assert any("glossary" in b.lower() for b in report.blockers)

    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_missing_scoring_provider_is_blocker(self, mock_which) -> None:
        registry = _make_registry(with_scoring=False)
        report = run_preflight(_GREEN_JOB, registry)
        assert report.ok is False
        assert any("scoring" in b.lower() for b in report.blockers)

    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_all_providers_missing_three_blockers(self, mock_which) -> None:
        registry = _make_registry(
            with_structure=False, with_glossary=False, with_scoring=False
        )
        report = run_preflight(_GREEN_JOB, registry)
        structure_blockers = [b for b in report.blockers if "structure" in b.lower()]
        glossary_blockers = [b for b in report.blockers if "glossary" in b.lower()]
        scoring_blockers = [b for b in report.blockers if "scoring" in b.lower()]
        assert len(structure_blockers) == 1
        assert len(glossary_blockers) == 1
        assert len(scoring_blockers) == 1


# ---------------------------------------------------------------------------
# run_preflight — markdownlint-cli2
# ---------------------------------------------------------------------------


class TestMarkdownlintCheck:
    @unittest.mock.patch("shutil.which", return_value=None)
    def test_missing_markdownlint_is_blocker(self, mock_which) -> None:
        registry = _make_registry()
        report = run_preflight(_GREEN_JOB, registry)
        assert report.ok is False
        ml_blockers = [b for b in report.blockers if "markdownlint" in b.lower()]
        assert len(ml_blockers) == 1

    @unittest.mock.patch("shutil.which", return_value=None)
    def test_markdownlint_remediation_contains_npm(self, mock_which) -> None:
        registry = _make_registry()
        report = run_preflight(_GREEN_JOB, registry)
        ml_blockers = [b for b in report.blockers if "markdownlint" in b.lower()]
        fix = report.remediation.get(ml_blockers[0], "")
        assert "npm" in fix


# ---------------------------------------------------------------------------
# run_preflight — profile validation
# ---------------------------------------------------------------------------


class TestProfileValidation:
    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_valid_profile_passes(self, mock_which) -> None:
        registry = _make_registry()
        job = {**_GREEN_JOB, "profile": "finance"}
        report = run_preflight(job, registry)
        assert not any("profile" in b.lower() for b in report.blockers)

    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_unknown_profile_is_blocker(self, mock_which) -> None:
        registry = _make_registry()
        job = {**_GREEN_JOB, "profile": "cooking"}
        report = run_preflight(job, registry)
        assert report.ok is False
        assert any("cooking" in b for b in report.blockers)

    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_missing_profile_is_blocker(self, mock_which) -> None:
        registry = _make_registry()
        job = {k: v for k, v in _GREEN_JOB.items() if k != "profile"}
        report = run_preflight(job, registry)
        assert report.ok is False
        assert any("profile" in b.lower() for b in report.blockers)


# ---------------------------------------------------------------------------
# run_preflight — signal_config checks
# ---------------------------------------------------------------------------


class TestSignalConfig:
    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_none_provider_produces_warning_not_blocker(self, mock_which) -> None:
        registry = _make_registry()
        report = run_preflight(_GREEN_JOB, registry)
        assert not any("signal" in b.lower() for b in report.blockers)
        assert any(
            "none" in w.lower() or "escalated" in w.lower() for w in report.warnings
        )

    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_cloud_amber_classification_is_blocker(self, mock_which) -> None:
        registry = _make_registry()
        job = {
            **_GREEN_JOB,
            "classification": "amber",
            "signal_config": {
                "provider": "cloud",
                "endpoint_url": "https://api.example.com/s",
            },
        }
        report = run_preflight(job, registry)
        assert report.ok is False
        assert any(
            "signal" in b.lower() or "cloud" in b.lower() for b in report.blockers
        )

    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_invalid_provider_name_is_blocker(self, mock_which) -> None:
        registry = _make_registry()
        job = {**_GREEN_JOB, "signal_config": {"provider": "magic"}}
        report = run_preflight(job, registry)
        assert report.ok is False
        assert any(
            "signal_config" in b.lower() or "invalid" in b.lower()
            for b in report.blockers
        )

    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    @unittest.mock.patch("urllib.request.urlopen")
    def test_cloud_unavailable_capability_is_blocker(
        self, mock_urlopen, mock_which
    ) -> None:
        """Cloud provider that reports status=unavailable becomes a blocker."""
        import urllib.error

        mock_urlopen.side_effect = urllib.error.URLError("connection refused")
        registry = _make_registry()
        job = {
            **_GREEN_JOB,
            "classification": "green",
            "signal_config": {
                "provider": "cloud",
                "endpoint_url": "https://unreachable.example.com",
            },
        }
        report = run_preflight(job, registry)
        # The cloud adapter's capability() returned unavailable → blocker
        assert any("unreachable" in b.lower() or "cloud" in b.lower() for b in report.blockers)

    @unittest.mock.patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    @unittest.mock.patch("urllib.request.urlopen")
    def test_cloud_degraded_capability_is_warning(
        self, mock_urlopen, mock_which
    ) -> None:
        """Cloud provider that reports status=degraded (HTTP 503) adds a warning."""
        import json
        from http.client import HTTPResponse

        body = json.dumps({}).encode()
        mock_resp = unittest.mock.MagicMock(spec=HTTPResponse)
        mock_resp.read.return_value = body
        mock_resp.status = 503
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = unittest.mock.MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        registry = _make_registry()
        job = {
            **_GREEN_JOB,
            "classification": "green",
            "signal_config": {
                "provider": "cloud",
                "endpoint_url": "https://degraded.example.com",
            },
        }
        report = run_preflight(job, registry)
        # Degraded → warning, not blocker
        assert any("degraded" in w.lower() or "cloud" in w.lower() for w in report.warnings)


# ---------------------------------------------------------------------------
# Remediation coverage
# ---------------------------------------------------------------------------


class TestRemediationCoverage:
    @unittest.mock.patch("shutil.which", return_value=None)
    def test_every_blocker_has_remediation(self, mock_which) -> None:
        registry = _make_registry(
            with_structure=False, with_glossary=False, with_scoring=False
        )
        job = {**_GREEN_JOB, "profile": "bad-profile"}
        report = run_preflight(job, registry)
        for blocker in report.blockers:
            assert blocker in report.remediation, f"No remediation for: {blocker}"
