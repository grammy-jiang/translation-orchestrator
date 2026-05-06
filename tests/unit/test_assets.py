from __future__ import annotations

import json

from translation_orchestrator.core.assets import (
    list_domains,
    render_mcp_json,
    render_plugin_json,
    validate_assets,
)


def test_list_domains_contains_starter_plugins() -> None:
    domains = list_domains()
    assert domains == sorted(domains)
    for expected in {
        "academic",
        "news",
        "finance",
        "engineering",
        "legal",
        "marketing",
        "software-docs",
    }:
        assert expected in domains


def test_validate_assets_checks_skill_assets() -> None:
    result = validate_assets()
    assert "SKILL.md" in result.checked_files
    assert "config.toml" in result.checked_files
    assert "schemas/job.json" in result.checked_files
    assert "references/domain-plugin-registry.json" in result.checked_files


def test_plugin_metadata_is_research_pipeline_style() -> None:
    plugin = json.loads(render_plugin_json())
    assert plugin["name"] == "translation-orchestrator"
    assert plugin["skills"] == "skills/"
    assert plugin["mcpServers"] == ".mcp.json"

    mcp_config = json.loads(render_mcp_json())
    server = mcp_config["mcpServers"]["translation-orchestrator"]
    assert server["command"] == "./start-mcp.sh"
