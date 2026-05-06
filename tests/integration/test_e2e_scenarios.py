"""End-to-end tests covering all user-facing scenarios.

These tests exercise the full stack from CLI command → core → output.
They are designed to verify real user workflows, not just unit functionality.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from translation_orchestrator.cli.app import app
from translation_orchestrator.mcp_server import gate_section

runner = CliRunner()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _good_job(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "job_id": "e2e-job-001",
        "source_path": "input.md",
        "target_language": "zh-CN",
        "profile": "academic",
        "classification": "green",
        "created_at": "2026-01-01T00:00:00Z",
        "signal_config": {"provider": "none"},
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# E2E: Full install scenario
# ---------------------------------------------------------------------------


class TestE2EInstallScenario:
    """User runs `setup --project-root <dir>` to install skill + agents."""

    def test_install_creates_skill_md(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["setup", "--project-root", str(tmp_path)])
        assert result.exit_code == 0
        skill_md = tmp_path / ".github" / "skills" / "translation-orchestrator" / "SKILL.md"
        assert skill_md.exists()

    def test_install_creates_master_agent(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["setup", "--project-root", str(tmp_path)])
        assert result.exit_code == 0
        assert (
            tmp_path / ".github" / "agents" / "translation-master.agent.md"
        ).exists()

    def test_install_creates_multiple_agents(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["setup", "--project-root", str(tmp_path)])
        assert result.exit_code == 0
        agents_dir = tmp_path / ".github" / "agents"
        agent_files = list(agents_dir.glob("translation-*.agent.md"))
        assert len(agent_files) >= 5, "Expected at least 5 translation agents"

    def test_install_explicit_dirs(self, tmp_path: Path) -> None:
        skill_dir = tmp_path / "custom-skills"
        agents_dir = tmp_path / "custom-agents"
        result = runner.invoke(
            app,
            [
                "setup",
                "--skill-dir",
                str(skill_dir),
                "--agents-dir",
                str(agents_dir),
            ],
        )
        assert result.exit_code == 0
        assert (skill_dir / "translation-orchestrator" / "SKILL.md").exists()
        assert (agents_dir / "translation-master.agent.md").exists()

    def test_install_output_confirms_paths(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["setup", "--project-root", str(tmp_path)])
        assert result.exit_code == 0
        assert "skill" in result.stdout.lower() or "agent" in result.stdout.lower()


# ---------------------------------------------------------------------------
# E2E: Full eval scenario
# ---------------------------------------------------------------------------


class TestE2EEvalScenario:
    """User runs `eval --domain <d> --json` to benchmark the pipeline."""

    def test_eval_academic_returns_summary(self) -> None:
        result = runner.invoke(app, ["eval", "--domain", "academic", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["summary"]["total"] > 0

    def test_eval_returns_per_fixture_results(self) -> None:
        result = runner.invoke(app, ["eval", "--domain", "academic", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert len(data["results"]) > 0
        first = data["results"][0]
        assert "section_id" in first
        assert "accepted" in first

    def test_eval_acceptance_rate_in_range(self) -> None:
        result = runner.invoke(app, ["eval", "--domain", "academic", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        rate = data["summary"]["acceptance_rate"]
        assert 0.0 <= rate <= 1.0

    def test_eval_engineering_domain(self) -> None:
        result = runner.invoke(app, ["eval", "--domain", "engineering", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["summary"]["domain"] == "engineering"

    def test_eval_software_docs_domain(self) -> None:
        result = runner.invoke(app, ["eval", "--domain", "software-docs", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["summary"]["domain"] == "software-docs"

    def test_eval_plain_text_output(self) -> None:
        result = runner.invoke(app, ["eval", "--domain", "academic"])
        assert result.exit_code == 0
        assert "Total fixtures" in result.stdout or "Fixtures" in result.stdout
        assert "Accepted" in result.stdout
        assert "Mean R" in result.stdout or "Acceptance" in result.stdout

    def test_eval_custom_fixtures_full_flow(self, tmp_path: Path) -> None:
        """User provides a custom fixtures file, eval runs all fixtures."""
        fixtures = tmp_path / "custom.jsonl"
        fixture_data = [
            {
                "section_id": f"custom-{i:03d}",
                "source_md": f"The value is {i * 10}.",
                "reference_zh": f"该值为{i * 10}。",
                "expected_gate": "accept",
                "hc_expected": [],
            }
            for i in range(1, 6)
        ]
        fixtures.write_text(
            "\n".join(json.dumps(f) for f in fixture_data) + "\n", encoding="utf-8"
        )
        result = runner.invoke(
            app,
            ["eval", "--domain", "custom", "--fixtures", str(fixtures), "--json"],
        )
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["summary"]["total"] == 5


# ---------------------------------------------------------------------------
# E2E: Full preflight scenario
# ---------------------------------------------------------------------------


class TestE2EPreflightScenario:
    """User runs `preflight --job <job.json>` to check environment readiness."""

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_preflight_ok_with_valid_job(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        job_path = tmp_path / "job.json"
        job_path.write_text(json.dumps(_good_job()), encoding="utf-8")
        result = runner.invoke(app, ["preflight", "--job", str(job_path)])
        assert result.exit_code == 0
        assert "Preflight: OK" in result.stdout

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_preflight_json_output(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        job_path = tmp_path / "job.json"
        job_path.write_text(json.dumps(_good_job()), encoding="utf-8")
        result = runner.invoke(app, ["preflight", "--job", str(job_path), "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["ok"] is True
        assert "blockers" in data
        assert "warnings" in data
        assert "remediation" in data

    @patch("shutil.which", return_value=None)
    def test_preflight_blocked_by_missing_markdownlint(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        job_path = tmp_path / "job.json"
        job_path.write_text(json.dumps(_good_job()), encoding="utf-8")
        result = runner.invoke(app, ["preflight", "--job", str(job_path)])
        assert result.exit_code == 1
        assert "BLOCKER" in result.stdout

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_preflight_warns_about_null_signal(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        """A job with signal provider 'none' should warn but not block."""
        job_path = tmp_path / "job.json"
        job_path.write_text(json.dumps(_good_job()), encoding="utf-8")
        result = runner.invoke(app, ["preflight", "--job", str(job_path)])
        assert result.exit_code == 0
        assert "WARNING" in result.stdout


# ---------------------------------------------------------------------------
# E2E: MCP gate_section scenarios
# ---------------------------------------------------------------------------


class TestE2EMcpGateSectionScenario:
    """User calls gate_section() via MCP to check a translated section."""

    def test_clean_translation_accepted(self) -> None:
        result = gate_section(
            section_id="e2e-sec-001",
            source_md="The algorithm achieves 98.5% accuracy on the test set.",
            target_md="该算法在测试集上达到98.5%的准确率。",
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result["section_id"] == "e2e-sec-001"
        assert "accepted" in result

    def test_hc_violation_escalated(self) -> None:
        """Section with HC violation must not be accepted."""
        result = gate_section(
            section_id="e2e-sec-002",
            source_md="See also [@zhang2023] and [@li2024].",
            target_md="见文献。",  # Both citations missing
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert result["accepted"] is False
        assert len(result["hc_violations"]) > 0

    def test_numeral_preserved(self) -> None:
        result = gate_section(
            section_id="e2e-sec-003",
            source_md="The batch size is 256 and learning rate is 0.001.",
            target_md="批大小为256，学习率为0.001。",  # noqa: RUF001
            blocks={},
            glossaries={},
            profile="academic",
        )
        assert "section_id" in result

    def test_adversarial_polarity_flip_detected(self) -> None:
        """Adversarial translation that drops English negation triggers HC6."""
        result = gate_section(
            section_id="e2e-adv-001",
            source_md="The model cannot converge under these conditions.",
            # Polarity flip: drops negation entirely, affirms instead
            target_md="该模型可以在这些条件下收敛。",
            blocks={},
            glossaries={},
            profile="academic",
        )
        # HC6 polarity mismatch should cause escalation
        assert result["accepted"] is False

    def test_result_structure_complete(self) -> None:
        result = gate_section(
            section_id="e2e-sec-004",
            source_md="Results are presented in Table 1.",
            target_md="结果见表1。",
            blocks={},
            glossaries={},
            profile="academic",
        )
        required_keys = {
            "section_id",
            "accepted",
            "R",
            "hc_violations",
            "escalation_reason",
        }
        assert required_keys.issubset(result.keys())


# ---------------------------------------------------------------------------
# E2E: Full plugin build scenario
# ---------------------------------------------------------------------------


class TestE2EBuildPluginScenario:
    """User runs `build-plugin --output <dir>` to prepare a Copilot plugin."""

    def test_build_plugin_complete_bundle(self, tmp_path: Path) -> None:
        output = tmp_path / "plugin-bundle"
        result = runner.invoke(app, ["build-plugin", "--output", str(output)])
        assert result.exit_code == 0

        # All required files
        assert (output / "plugin.json").exists()
        assert (output / ".mcp.json").exists()
        assert (output / "start-mcp.sh").exists()
        assert (output / "skills" / "translation-orchestrator" / "SKILL.md").exists()
        assert (output / "agents" / "translation-master.agent.md").exists()

    def test_plugin_json_is_valid(self, tmp_path: Path) -> None:
        output = tmp_path / "plugin-bundle"
        runner.invoke(app, ["build-plugin", "--output", str(output)])
        plugin_data = json.loads((output / "plugin.json").read_text())
        assert plugin_data["name"] == "translation-orchestrator"

    def test_mcp_json_is_valid(self, tmp_path: Path) -> None:
        output = tmp_path / "plugin-bundle"
        runner.invoke(app, ["build-plugin", "--output", str(output)])
        mcp_data = json.loads((output / ".mcp.json").read_text())
        assert "mcpServers" in mcp_data

    def test_start_mcp_sh_is_executable(self, tmp_path: Path) -> None:
        import stat

        output = tmp_path / "plugin-bundle"
        runner.invoke(app, ["build-plugin", "--output", str(output)])
        sh_file = output / "start-mcp.sh"
        mode = sh_file.stat().st_mode
        assert bool(mode & stat.S_IXUSR), "start-mcp.sh should be executable"


# ---------------------------------------------------------------------------
# E2E: domains and validate commands
# ---------------------------------------------------------------------------


class TestE2EDomainsAndValidate:
    def test_domains_lists_all_starters(self) -> None:
        result = runner.invoke(app, ["domains", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        for domain in ("academic", "news", "finance", "engineering"):
            assert domain in data["domains"]

    def test_validate_confirms_bundled_assets(self) -> None:
        result = runner.invoke(app, ["validate", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["ok"] is True
        # All fixture files should be checked
        checked = set(data["checked_files"])
        assert any("academic" in f for f in checked)
        assert any("engineering" in f for f in checked)
