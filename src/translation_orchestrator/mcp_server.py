"""Small MCP server exposing deterministic package metadata tools."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from translation_orchestrator import __version__
from translation_orchestrator.core.assets import list_domains, validate_assets
from translation_orchestrator.core.glossary_differ import (
    LocalDeterministicGlossaryProvider,
)
from translation_orchestrator.core.pipeline import SectionGateResult, run_section_gate
from translation_orchestrator.core.providers import ProviderRegistry
from translation_orchestrator.core.scorer import LocalDeterministicScoringProvider
from translation_orchestrator.core.structure_checker import (
    LocalDeterministicStructureProvider,
)

mcp = FastMCP("translation-orchestrator")


def _default_registry() -> ProviderRegistry:
    """Build a registry populated with all default deterministic providers."""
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


@mcp.tool()
def package_version() -> str:
    """Return the installed translation-orchestrator package version."""

    return __version__


@mcp.tool()
def domains() -> list[str]:
    """Return bundled translation domain plugin names."""

    return list_domains()


@mcp.tool()
def validate_package_assets() -> dict[str, object]:
    """Validate bundled skill, schema, registry, and config assets."""

    result = validate_assets()
    return {"ok": True, "checked_files": list(result.checked_files)}


@mcp.tool()
def gate_section(
    section_id: str,
    source_md: str,
    target_md: str,
    blocks: dict[str, object],
    glossaries: dict[str, object],
    profile: str,
    reviews: dict[str, object] | None = None,
    qe_raw: float | None = None,
    qe_debiased: float | None = None,
    tau_R: float = 0.3,
) -> dict[str, object]:
    """Run the verify-before-accept gate for one translated section.

    This MCP tool calls the deterministic structure check, glossary diff, and
    R(x) scorer in sequence.  The ``accepted`` field in the returned dict
    indicates whether the section may be committed; if False the caller should
    revise and re-submit (up to the iteration cap).

    Args:
        section_id: Identifier of the section being gated.
        source_md: Original source Markdown text.
        target_md: Translated Markdown candidate.
        blocks: Parsed blocks.json mapping block-id to policy.
        glossaries: Combined glossary (global + paper-local merged by caller).
        profile: Domain profile name (e.g. ``"academic"``).
        reviews: Optional mapping of reviewer-id to review dict.
        qe_raw: Raw QE score in [0, 1] or None.
        qe_debiased: Debiased QE score in [0, 1] or None.
        tau_R: Acceptance threshold; section accepted when R ≤ tau_R.

    Returns:
        Serialised :class:`SectionGateResult` as a plain dict.
    """
    registry = _default_registry()
    result: SectionGateResult = run_section_gate(
        section_id=section_id,
        source_md=source_md,
        target_md=target_md,
        providers=registry,
        blocks=blocks,
        glossaries=glossaries,
        profile=profile,
        reviews=reviews,
        qe_raw=qe_raw,
        qe_debiased=qe_debiased,
        tau_R=tau_R,
    )
    return result.to_dict()


def run_mcp_server() -> None:
    """Run the MCP server over stdio."""

    mcp.run()
