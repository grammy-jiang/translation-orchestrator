from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from translation_orchestrator.cli.app import app

runner = CliRunner()


def test_cli_validate() -> None:
    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0
    assert "Validated" in result.stdout


def test_cli_domains_json() -> None:
    result = runner.invoke(app, ["domains", "--json"])
    assert result.exit_code == 0
    assert '"news"' in result.stdout
    assert '"finance"' in result.stdout


def test_setup_project_root(tmp_path: Path) -> None:
    result = runner.invoke(app, ["setup", "--project-root", str(tmp_path)])
    assert result.exit_code == 0
    assert (
        tmp_path / ".github" / "skills" / "translation-orchestrator" / "SKILL.md"
    ).exists()
    assert (tmp_path / ".github" / "agents" / "translation-master.agent.md").exists()


def test_build_plugin_bundle(tmp_path: Path) -> None:
    output = tmp_path / "copilot-plugin-translation-orchestrator"
    result = runner.invoke(app, ["build-plugin", "--output", str(output)])
    assert result.exit_code == 0
    assert (output / "plugin.json").exists()
    assert (output / ".mcp.json").exists()
    assert (output / "start-mcp.sh").exists()
    assert (output / "skills" / "translation-orchestrator" / "SKILL.md").exists()
    assert (output / "agents" / "translation-master.agent.md").exists()
