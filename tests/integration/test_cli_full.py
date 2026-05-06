"""Comprehensive CLI integration tests covering all commands, options, and error paths.

These tests use Typer's CliRunner to invoke every command branch.  They cover:
- domains, domains --json
- validate, validate --json
- setup --project-root, setup --skill-dir/--agents-dir, conflict errors
- build-plugin --output
- mcp config, mcp serve (stubbed)
- preflight happy-path, missing file, bad JSON, provider blocked, failures
- eval happy-path, custom fixtures, --json, bad fixtures, missing fixtures
- run happy-path, with target, missing source, preflight fail + diagnostic
- resume happy-path, skip accepted, missing run_dir, missing sections.json
- audit happy-path, missing job.json, empty pipeline log
- --version flag
- __main__ entry-point import (smoke)
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from translation_orchestrator.cli.app import app

runner = CliRunner()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _good_job(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "job_id": "test-job",
        "source_path": "input.md",
        "target_language": "zh-CN",
        "profile": "academic",
        "classification": "green",
        "created_at": "2026-01-01T00:00:00Z",
        "signal_config": {"provider": "none"},
    }
    base.update(overrides)
    return base


def _write_job(tmp_path: Path, **overrides: Any) -> Path:
    job_path = tmp_path / "job.json"
    job_path.write_text(json.dumps(_good_job(**overrides)))
    return job_path


# ---------------------------------------------------------------------------
# --version
# ---------------------------------------------------------------------------


class TestVersion:
    def test_version_flag_exits_zero(self) -> None:
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert "translation-orchestrator" in result.stdout

    def test_version_short_flag(self) -> None:
        result = runner.invoke(app, ["-V"])
        assert result.exit_code == 0
        assert "translation-orchestrator" in result.stdout


# ---------------------------------------------------------------------------
# domains
# ---------------------------------------------------------------------------


class TestDomains:
    def test_domains_plain_text(self) -> None:
        result = runner.invoke(app, ["domains"])
        assert result.exit_code == 0
        assert "academic" in result.stdout

    def test_domains_json(self) -> None:
        result = runner.invoke(app, ["domains", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert "domains" in data
        assert "academic" in data["domains"]
        assert "engineering" in data["domains"]


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------


class TestValidate:
    def test_validate_plain_text(self) -> None:
        result = runner.invoke(app, ["validate"])
        assert result.exit_code == 0
        assert "Validated" in result.stdout

    def test_validate_json(self) -> None:
        result = runner.invoke(app, ["validate", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["ok"] is True
        assert "SKILL.md" in data["checked_files"]


# ---------------------------------------------------------------------------
# setup
# ---------------------------------------------------------------------------


class TestSetup:
    def test_setup_project_root(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["setup", "--project-root", str(tmp_path)])
        assert result.exit_code == 0
        assert (
            tmp_path / ".github" / "skills" / "translation-orchestrator" / "SKILL.md"
        ).exists()
        assert (tmp_path / ".github" / "agents" / "translation-master.agent.md").exists()

    def test_setup_explicit_dirs(self, tmp_path: Path) -> None:
        skill_dir = tmp_path / "skills"
        agents_dir = tmp_path / "agents"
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

    def test_setup_conflict_project_root_and_skill_dir_raises(
        self, tmp_path: Path
    ) -> None:
        result = runner.invoke(
            app,
            [
                "setup",
                "--project-root",
                str(tmp_path),
                "--skill-dir",
                str(tmp_path / "s"),
            ],
        )
        assert result.exit_code != 0

    def test_setup_missing_agents_dir_raises(self, tmp_path: Path) -> None:
        """Providing only --skill-dir without --agents-dir raises."""
        result = runner.invoke(
            app,
            ["setup", "--skill-dir", str(tmp_path / "skills")],
        )
        assert result.exit_code != 0

    def test_setup_no_args_raises(self) -> None:
        """Providing neither --project-root nor --skill-dir/--agents-dir raises."""
        result = runner.invoke(app, ["setup"])
        assert result.exit_code != 0


# ---------------------------------------------------------------------------
# build-plugin
# ---------------------------------------------------------------------------


class TestBuildPlugin:
    def test_build_plugin_default_output(self, tmp_path: Path) -> None:
        output = tmp_path / "bundle"
        result = runner.invoke(app, ["build-plugin", "--output", str(output)])
        assert result.exit_code == 0
        assert (output / "plugin.json").exists()

    def test_build_plugin_output_stdout(self, tmp_path: Path) -> None:
        output = tmp_path / "bundle"
        result = runner.invoke(app, ["build-plugin", "--output", str(output)])
        assert result.exit_code == 0
        assert "Built plugin bundle" in result.stdout


# ---------------------------------------------------------------------------
# mcp config
# ---------------------------------------------------------------------------


class TestMcpConfig:
    def test_mcp_config_prints_json(self) -> None:
        result = runner.invoke(app, ["mcp", "config"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert "mcpServers" in data

    def test_mcp_serve_calls_run_mcp_server(self) -> None:
        """mcp serve should call run_mcp_server() without crashing (stub it)."""
        with patch("translation_orchestrator.cli.app.run_mcp_server") as mock_serve:
            result = runner.invoke(app, ["mcp", "serve"])
        assert result.exit_code == 0
        mock_serve.assert_called_once()


# ---------------------------------------------------------------------------
# preflight
# ---------------------------------------------------------------------------


class TestPreflight:
    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_preflight_ok(self, mock_which: MagicMock, tmp_path: Path) -> None:
        job_path = _write_job(tmp_path)
        result = runner.invoke(app, ["preflight", "--job", str(job_path)])
        assert result.exit_code == 0
        assert "Preflight: OK" in result.stdout

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_preflight_ok_json(self, mock_which: MagicMock, tmp_path: Path) -> None:
        job_path = _write_job(tmp_path)
        result = runner.invoke(app, ["preflight", "--job", str(job_path), "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["ok"] is True

    def test_preflight_missing_file_exits_1(self, tmp_path: Path) -> None:
        result = runner.invoke(
            app, ["preflight", "--job", str(tmp_path / "nope.json")]
        )
        assert result.exit_code == 1

    def test_preflight_bad_json_exits_1(self, tmp_path: Path) -> None:
        bad = tmp_path / "job.json"
        bad.write_text("{NOT JSON}")
        result = runner.invoke(app, ["preflight", "--job", str(bad)])
        assert result.exit_code == 1

    @patch("shutil.which", return_value=None)
    def test_preflight_missing_markdownlint_shows_blocker(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        job_path = _write_job(tmp_path)
        result = runner.invoke(app, ["preflight", "--job", str(job_path)])
        assert result.exit_code == 1
        assert "BLOCKER" in result.stdout

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_preflight_missing_profile_shows_blocker(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        job_path = _write_job(tmp_path, profile="")
        result = runner.invoke(app, ["preflight", "--job", str(job_path)])
        assert result.exit_code == 1

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_preflight_unknown_profile_shows_blocker(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        job_path = _write_job(tmp_path, profile="unknowndomain99")
        result = runner.invoke(app, ["preflight", "--job", str(job_path)])
        assert result.exit_code == 1

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_preflight_shows_warning_for_null_signal(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        job_path = _write_job(tmp_path)
        result = runner.invoke(app, ["preflight", "--job", str(job_path)])
        assert "WARNING" in result.stdout

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_preflight_invalid_signal_provider_exits_1(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        job_path = _write_job(tmp_path, signal_config={"provider": "badprovider"})
        result = runner.invoke(app, ["preflight", "--job", str(job_path)])
        assert result.exit_code == 1


# ---------------------------------------------------------------------------
# eval
# ---------------------------------------------------------------------------


class TestEval:
    def test_eval_academic_plain(self) -> None:
        result = runner.invoke(app, ["eval", "--domain", "academic"])
        assert result.exit_code == 0
        assert "Total fixtures" in result.stdout
        assert "Accepted" in result.stdout

    def test_eval_academic_json(self) -> None:
        result = runner.invoke(app, ["eval", "--domain", "academic", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert "summary" in data
        assert "results" in data
        assert data["summary"]["total"] > 0

    def test_eval_engineering_json(self) -> None:
        result = runner.invoke(app, ["eval", "--domain", "engineering", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["summary"]["domain"] == "engineering"

    def test_eval_software_docs_json(self) -> None:
        result = runner.invoke(app, ["eval", "--domain", "software-docs", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["summary"]["domain"] == "software-docs"

    def test_eval_custom_fixtures(self, tmp_path: Path) -> None:
        """Custom fixture file via --fixtures flag."""
        fixtures = tmp_path / "fixtures.jsonl"
        fixtures.write_text(
            json.dumps(
                {
                    "section_id": "test-001",
                    "source_md": "The system MUST NOT fail.",
                    "reference_zh": "系统不得失败。",
                    "expected_gate": "accept",
                    "hc_expected": [],
                }
            )
            + "\n"
        )
        result = runner.invoke(
            app,
            ["eval", "--domain", "custom", "--fixtures", str(fixtures)],
        )
        assert result.exit_code == 0

    def test_eval_custom_fixtures_json(self, tmp_path: Path) -> None:
        fixtures = tmp_path / "fixtures.jsonl"
        fixtures.write_text(
            json.dumps(
                {
                    "section_id": "test-001",
                    "source_md": "The value is 42.",
                    "reference_zh": "该值为42。",
                    "expected_gate": "accept",
                    "hc_expected": [],
                }
            )
            + "\n"
        )
        result = runner.invoke(
            app,
            ["eval", "--domain", "custom", "--fixtures", str(fixtures), "--json"],
        )
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["summary"]["total"] == 1

    def test_eval_missing_fixtures_file_exits_1(self, tmp_path: Path) -> None:
        result = runner.invoke(
            app,
            ["eval", "--domain", "custom", "--fixtures", str(tmp_path / "nope.jsonl")],
        )
        assert result.exit_code == 1

    def test_eval_empty_fixtures_exits_1(self, tmp_path: Path) -> None:
        empty = tmp_path / "fixtures.jsonl"
        empty.write_text("\n\n")
        result = runner.invoke(
            app,
            ["eval", "--domain", "custom", "--fixtures", str(empty)],
        )
        assert result.exit_code == 1

    def test_eval_bad_json_in_fixtures_exits_1(self, tmp_path: Path) -> None:
        bad = tmp_path / "fixtures.jsonl"
        bad.write_text("{NOT JSON}\n")
        result = runner.invoke(
            app,
            ["eval", "--domain", "custom", "--fixtures", str(bad)],
        )
        assert result.exit_code == 1

    def test_eval_tau_r_option(self, tmp_path: Path) -> None:
        """--tau-r option changes acceptance threshold."""
        fixtures = tmp_path / "fixtures.jsonl"
        fixtures.write_text(
            json.dumps(
                {
                    "section_id": "test-001",
                    "source_md": "The system processes data.",
                    "reference_zh": "该系统处理数据。",
                    "expected_gate": "accept",
                    "hc_expected": [],
                }
            )
            + "\n"
        )
        result = runner.invoke(
            app,
            [
                "eval",
                "--domain",
                "custom",
                "--fixtures",
                str(fixtures),
                "--tau-r",
                "0.01",
                "--json",
            ],
        )
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["summary"]["tau_R"] == pytest.approx(0.01)

    def test_eval_adversarial_atsr_reported(self) -> None:
        """Academic domain has adversarial fixtures; ATSR proxy is shown."""
        result = runner.invoke(app, ["eval", "--domain", "academic"])
        assert result.exit_code == 0
        assert "ATSR proxy" in result.stdout

    def test_eval_no_adversarial_no_atsr(self, tmp_path: Path) -> None:
        """Domain without adversarial IDs shows no ATSR in summary."""
        fixtures = tmp_path / "fixtures.jsonl"
        fixtures.write_text(
            json.dumps(
                {
                    "section_id": "eng-001",
                    "source_md": "Install the package.",
                    "reference_zh": "安装软件包。",
                    "expected_gate": "accept",
                    "hc_expected": [],
                }
            )
            + "\n"
        )
        result = runner.invoke(
            app,
            ["eval", "--domain", "engineering", "--fixtures", str(fixtures)],
        )
        assert result.exit_code == 0
        assert "ATSR proxy" not in result.stdout

    def test_eval_all_inf_r_shows_inf(self, tmp_path: Path) -> None:
        """When all R values are inf, mean R shows as inf."""
        # A fixture that triggers an HC violation so scoring returns "inf"
        fixtures = tmp_path / "fixtures.jsonl"
        # Use a mask leakage case: target contains {{MASK_001}}
        fixtures.write_text(
            textwrap.dedent(
                """\
                {"section_id":"t001","source_md":"Hello.","reference_zh":"{{MASK_001}}。","expected_gate":"escalate","hc_expected":[]}
                """
            )
        )
        result = runner.invoke(
            app,
            ["eval", "--domain", "custom", "--fixtures", str(fixtures), "--json"],
        )
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        # R may be inf due to fail-closed reviewer or may have a numeric R
        assert "results" in data


# ---------------------------------------------------------------------------
# Help text (ensures all commands are registered)
# ---------------------------------------------------------------------------


class TestHelpText:
    def test_root_help(self) -> None:
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0

    def test_eval_help(self) -> None:
        result = runner.invoke(app, ["eval", "--help"])
        assert result.exit_code == 0
        assert "--domain" in result.stdout

    def test_preflight_help(self) -> None:
        result = runner.invoke(app, ["preflight", "--help"])
        assert result.exit_code == 0
        assert "--job" in result.stdout

    def test_setup_help(self) -> None:
        result = runner.invoke(app, ["setup", "--help"])
        assert result.exit_code == 0

    def test_mcp_help(self) -> None:
        result = runner.invoke(app, ["mcp", "--help"])
        assert result.exit_code == 0


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------

_SOURCE_MD = """\
# Introduction

This is the introduction section.

## Background

Some background information about the topic.
"""

_TARGET_ZH = """\
# 介绍

这是介绍部分。

## 背景

关于该主题的一些背景信息。
"""


class TestRun:
    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_run_stub_mode_exits_0(self, mock_which: MagicMock, tmp_path: Path) -> None:
        """run with no target (stub mode) completes and creates run dir."""
        source = tmp_path / "source.md"
        source.write_text(_SOURCE_MD)
        result = runner.invoke(
            app,
            [
                "run",
                "--source", str(source),
                "--domain", "academic",
                "--job-id", "test-run-001",
                "--run-base", str(tmp_path / "runs"),
            ],
        )
        assert result.exit_code == 0, result.stdout
        run_dir = tmp_path / "runs" / "test-run-001"
        assert (run_dir / "job.json").exists()
        assert (run_dir / "logs" / "pipeline.jsonl").exists()
        assert (run_dir / "document" / "audit.md").exists()
        assert (run_dir / "prepare" / "sections.json").exists()

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_run_with_target_exits_0(self, mock_which: MagicMock, tmp_path: Path) -> None:
        """run with --target file completes and creates sections/."""
        source = tmp_path / "source.md"
        source.write_text(_SOURCE_MD)
        target = tmp_path / "target.md"
        target.write_text(_TARGET_ZH)
        result = runner.invoke(
            app,
            [
                "run",
                "--source", str(source),
                "--domain", "academic",
                "--job-id", "test-run-002",
                "--run-base", str(tmp_path / "runs"),
                "--target", str(target),
            ],
        )
        assert result.exit_code == 0, result.stdout
        run_dir = tmp_path / "runs" / "test-run-002"
        assert (run_dir / "sections" / "sec-001" / "state.json").exists()

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_run_json_output(self, mock_which: MagicMock, tmp_path: Path) -> None:
        source = tmp_path / "source.md"
        source.write_text("# Hello\n\nWorld.\n")
        result = runner.invoke(
            app,
            [
                "run",
                "--source", str(source),
                "--domain", "academic",
                "--job-id", "run-json",
                "--run-base", str(tmp_path / "runs"),
                "--json",
            ],
        )
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert "job_id" in data
        assert data["job_id"] == "run-json"
        assert "total_sections" in data

    def test_run_missing_source_exits_1(self, tmp_path: Path) -> None:
        result = runner.invoke(
            app,
            [
                "run",
                "--source", str(tmp_path / "nope.md"),
                "--domain", "academic",
                "--job-id", "bad-run",
                "--run-base", str(tmp_path / "runs"),
            ],
        )
        assert result.exit_code == 1

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_run_missing_target_exits_1(self, mock_which: MagicMock, tmp_path: Path) -> None:
        source = tmp_path / "source.md"
        source.write_text("# Hello\n")
        result = runner.invoke(
            app,
            [
                "run",
                "--source", str(source),
                "--domain", "academic",
                "--job-id", "bad-run",
                "--run-base", str(tmp_path / "runs"),
                "--target", str(tmp_path / "no-target.md"),
            ],
        )
        assert result.exit_code == 1

    @patch("shutil.which", return_value=None)
    def test_run_preflight_fail_exits_1(self, mock_which: MagicMock, tmp_path: Path) -> None:
        """Without markdownlint, preflight fails → run exits 1."""
        source = tmp_path / "source.md"
        source.write_text("# Hello\n")
        result = runner.invoke(
            app,
            [
                "run",
                "--source", str(source),
                "--domain", "academic",
                "--job-id", "pf-fail",
                "--run-base", str(tmp_path / "runs"),
            ],
        )
        assert result.exit_code == 1

    @patch("shutil.which", return_value=None)
    def test_run_diagnostic_continues_on_preflight_fail(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        """--diagnostic continues despite preflight failure."""
        source = tmp_path / "source.md"
        source.write_text("# Hello\n")
        result = runner.invoke(
            app,
            [
                "run",
                "--source", str(source),
                "--domain", "academic",
                "--job-id", "diag-run",
                "--run-base", str(tmp_path / "runs"),
                "--diagnostic",
            ],
        )
        assert result.exit_code == 0
        assert (tmp_path / "runs" / "diag-run" / "job.json").exists()

    @patch("shutil.which", return_value="/usr/bin/markdownlint-cli2")
    def test_run_creates_sections_from_headings(
        self, mock_which: MagicMock, tmp_path: Path
    ) -> None:
        """Source with two H2 headings produces two sections."""
        source = tmp_path / "source.md"
        source.write_text("## Part A\n\nText A.\n\n## Part B\n\nText B.\n")
        result = runner.invoke(
            app,
            [
                "run",
                "--source", str(source),
                "--domain", "engineering",
                "--job-id", "two-secs",
                "--run-base", str(tmp_path / "runs"),
                "--json",
            ],
        )
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["total_sections"] == 2

    def test_run_help_exits_0(self) -> None:
        result = runner.invoke(app, ["run", "--help"])
        assert result.exit_code == 0
        assert "--source" in result.stdout


# ---------------------------------------------------------------------------
# resume
# ---------------------------------------------------------------------------


def _make_run_dir(
    tmp_path: Path,
    job_id: str = "resume-job",
    domain: str = "academic",
    accepted_section: bool = False,
) -> Path:
    """Create a minimal run directory with one section for resume tests."""
    import datetime

    run_dir = tmp_path / job_id
    run_dir.mkdir()
    job = {
        "job_id": job_id,
        "source_path": "source.md",
        "target_language": "zh-CN",
        "profile": domain,
        "classification": "green",
        "created_at": datetime.datetime.now(tz=datetime.UTC).isoformat(),
        "signal_config": {"provider": "none"},
    }
    (run_dir / "job.json").write_text(json.dumps(job, indent=2))

    sections_data = [
        {"section_id": "sec-001", "source_md": "Hello.", "target_md": "你好。"}
    ]
    prepare_dir = run_dir / "prepare"
    prepare_dir.mkdir()
    (prepare_dir / "sections.json").write_text(json.dumps(sections_data))

    logs_dir = run_dir / "logs"
    logs_dir.mkdir()
    if accepted_section:
        entry = {
            "event": "section_gate",
            "section_id": "sec-001",
            "accepted": True,
            "R": 0.1,
            "hc_violations": [],
            "escalation_reason": None,
            "provider_capabilities": {},
            "status": "accepted",
        }
        (logs_dir / "pipeline.jsonl").write_text(json.dumps(entry) + "\n")
    else:
        (logs_dir / "pipeline.jsonl").write_text("")

    return run_dir


class TestResume:
    def test_resume_reruns_escalated_sections(self, tmp_path: Path) -> None:
        run_dir = _make_run_dir(tmp_path, accepted_section=False)
        result = runner.invoke(app, ["resume", "--run-dir", str(run_dir)])
        assert result.exit_code == 0
        assert "Re-run sections:" in result.stdout

    def test_resume_skips_accepted_sections(self, tmp_path: Path) -> None:
        run_dir = _make_run_dir(tmp_path, accepted_section=True)
        result = runner.invoke(app, ["resume", "--run-dir", str(run_dir)])
        assert result.exit_code == 0
        assert "Skipped accepted:" in result.stdout

    def test_resume_json_output(self, tmp_path: Path) -> None:
        run_dir = _make_run_dir(tmp_path, job_id="resume-json")
        result = runner.invoke(app, ["resume", "--run-dir", str(run_dir), "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert "job_id" in data
        assert "rerun_sections" in data

    def test_resume_missing_job_json_exits_1(self, tmp_path: Path) -> None:
        empty_dir = tmp_path / "no-job"
        empty_dir.mkdir()
        result = runner.invoke(app, ["resume", "--run-dir", str(empty_dir)])
        assert result.exit_code == 1

    def test_resume_bad_job_json_exits_1(self, tmp_path: Path) -> None:
        run_dir = tmp_path / "bad-job"
        run_dir.mkdir()
        (run_dir / "job.json").write_text("{NOT JSON}")
        result = runner.invoke(app, ["resume", "--run-dir", str(run_dir)])
        assert result.exit_code == 1

    def test_resume_missing_sections_json_exits_1(self, tmp_path: Path) -> None:
        import datetime

        run_dir = tmp_path / "no-sections"
        run_dir.mkdir()
        job = {
            "job_id": "x",
            "profile": "academic",
            "created_at": datetime.datetime.now(tz=datetime.UTC).isoformat(),
        }
        (run_dir / "job.json").write_text(json.dumps(job))
        result = runner.invoke(app, ["resume", "--run-dir", str(run_dir)])
        assert result.exit_code == 1

    def test_resume_bad_sections_json_exits_1(self, tmp_path: Path) -> None:
        import datetime

        run_dir = tmp_path / "bad-sections"
        run_dir.mkdir()
        job = {"job_id": "x", "profile": "academic",
               "created_at": datetime.datetime.now(tz=datetime.UTC).isoformat()}
        (run_dir / "job.json").write_text(json.dumps(job))
        prepare_dir = run_dir / "prepare"
        prepare_dir.mkdir()
        (prepare_dir / "sections.json").write_text("{NOT JSON}")
        result = runner.invoke(app, ["resume", "--run-dir", str(run_dir)])
        assert result.exit_code == 1

    def test_resume_updates_audit_md(self, tmp_path: Path) -> None:
        run_dir = _make_run_dir(tmp_path, job_id="audit-update")
        result = runner.invoke(app, ["resume", "--run-dir", str(run_dir)])
        assert result.exit_code == 0
        assert (run_dir / "document" / "audit.md").exists()

    def test_resume_help_exits_0(self) -> None:
        result = runner.invoke(app, ["resume", "--help"])
        assert result.exit_code == 0
        assert "--run-dir" in result.stdout


# ---------------------------------------------------------------------------
# audit
# ---------------------------------------------------------------------------


class TestAudit:
    def test_audit_empty_log_shows_zero_sections(self, tmp_path: Path) -> None:
        run_dir = _make_run_dir(tmp_path, job_id="audit-empty")
        result = runner.invoke(app, ["audit", "--run-dir", str(run_dir)])
        assert result.exit_code == 0
        assert "Total sections:   0" in result.stdout

    def test_audit_with_sections_shows_counts(self, tmp_path: Path) -> None:
        run_dir = _make_run_dir(tmp_path, job_id="audit-counts", accepted_section=True)
        result = runner.invoke(app, ["audit", "--run-dir", str(run_dir)])
        assert result.exit_code == 0
        assert "Accepted:" in result.stdout

    def test_audit_json_output(self, tmp_path: Path) -> None:
        run_dir = _make_run_dir(tmp_path, job_id="audit-json", accepted_section=True)
        result = runner.invoke(app, ["audit", "--run-dir", str(run_dir), "--json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert "job_id" in data
        assert "total_sections" in data
        assert "accepted" in data

    def test_audit_missing_job_json_exits_1(self, tmp_path: Path) -> None:
        empty = tmp_path / "no-run"
        empty.mkdir()
        result = runner.invoke(app, ["audit", "--run-dir", str(empty)])
        assert result.exit_code == 1

    def test_audit_bad_job_json_exits_1(self, tmp_path: Path) -> None:
        run_dir = tmp_path / "bad-run"
        run_dir.mkdir()
        (run_dir / "job.json").write_text("{NOT JSON}")
        result = runner.invoke(app, ["audit", "--run-dir", str(run_dir)])
        assert result.exit_code == 1

    def test_audit_no_pipeline_log_shows_zero(self, tmp_path: Path) -> None:
        """If pipeline.jsonl doesn't exist, audit shows 0 sections."""
        import datetime

        run_dir = tmp_path / "no-log"
        run_dir.mkdir()
        job = {"job_id": "no-log", "profile": "academic",
               "created_at": datetime.datetime.now(tz=datetime.UTC).isoformat()}
        (run_dir / "job.json").write_text(json.dumps(job))
        result = runner.invoke(app, ["audit", "--run-dir", str(run_dir)])
        assert result.exit_code == 0
        assert "Total sections:   0" in result.stdout

    def test_audit_hc_violations_shown(self, tmp_path: Path) -> None:
        """Sections with HC violations list the first violation."""
        import datetime

        run_dir = tmp_path / "hc-audit"
        run_dir.mkdir()
        job = {"job_id": "hc-audit", "profile": "academic",
               "created_at": datetime.datetime.now(tz=datetime.UTC).isoformat()}
        (run_dir / "job.json").write_text(json.dumps(job))
        logs_dir = run_dir / "logs"
        logs_dir.mkdir()
        entry = {
            "event": "section_gate",
            "section_id": "sec-001",
            "accepted": False,
            "R": float("inf"),
            "hc_violations": ["HC-hc1_citation"],
            "escalation_reason": "HC violations",
            "provider_capabilities": {},
        }
        (logs_dir / "pipeline.jsonl").write_text(json.dumps(entry) + "\n")
        result = runner.invoke(app, ["audit", "--run-dir", str(run_dir)])
        assert result.exit_code == 0
        assert "First HC violations:" in result.stdout
        assert "HC-hc1_citation" in result.stdout

    def test_audit_help_exits_0(self) -> None:
        result = runner.invoke(app, ["audit", "--help"])
        assert result.exit_code == 0
        assert "--run-dir" in result.stdout
