"""Runtime pipeline coordinator.

This module wires the deterministic providers (structure, glossary, scoring)
into the two pipeline gates:

* ``run_section_gate`` -- verify-before-accept gate run after each translated
  section.  Calls structure check, glossary diff, and R(x) scoring in order;
  returns a :class:`SectionGateResult`.
* ``run_finalize_gate`` -- drift guard run after ``markdownlint-cli2 --fix`` in
  the Finalize step.  If the lint tool introduces changes that violate a
  previously-passing structure or glossary check, the job must revert the lint
  diff rather than accept the drift.

Both gates are fail-closed: a missing provider registration is treated the same
as a hard-constraint violation (``accepted=False``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from translation_orchestrator.core.errors import ProviderUnavailableError
from translation_orchestrator.core.providers import (
    GlossaryDiffInputs,
    ProviderRegistry,
    RInputs,
    StructureCheckResult,
)
from translation_orchestrator.core.scorer import is_accept

logger = logging.getLogger(__name__)

_DEFAULT_TAU_R: float = 0.3
_DEFAULT_LAMBDA_HC: float = 0.2
_DEFAULT_LAMBDA_QE: float = 0.1
_DEFAULT_QE_RAW: float = 0.5

_STRUCT_FIELDS: tuple[str, ...] = (
    "hc1_citation",
    "hc1_wikilink",
    "hc2_equation_figure",
    "hc5_controlled",
    "hc6_polarity",
    "hc10_verbatim_block",
    "numeral_integrity",
    "mask_leakage",
)


@dataclass
class SectionGateResult:
    """Result returned by :func:`run_section_gate`."""

    section_id: str
    accepted: bool
    R: float
    hc_violations: list[str] = field(default_factory=list)
    escalation_reason: str | None = None
    provider_capabilities: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_id": self.section_id,
            "accepted": self.accepted,
            "R": self.R,
            "hc_violations": self.hc_violations,
            "escalation_reason": self.escalation_reason,
            "provider_capabilities": self.provider_capabilities,
        }


def _collect_capabilities(registry: ProviderRegistry) -> dict[str, str]:
    caps: dict[str, str] = {}
    for kind, providers in registry.capability_report().items():
        for _name, status in providers.items():
            caps[kind] = status
    return caps


def _hc_violations_from_struct(struct_result: StructureCheckResult) -> list[str]:
    violations: list[str] = []
    for field_name in _STRUCT_FIELDS:
        if getattr(struct_result, field_name) == "fail":
            violations.append(f"HC-{field_name}")
    return violations


def run_section_gate(
    section_id: str,
    source_md: str,
    target_md: str,
    providers: ProviderRegistry,
    blocks: dict[str, Any],
    glossaries: dict[str, Any],
    profile: str,
    reviews: dict[str, Any] | None = None,
    qe_raw: float | None = None,
    qe_debiased: float | None = None,
    tau_R: float = _DEFAULT_TAU_R,
    controlled_non_translation: list[str] | None = None,
) -> SectionGateResult:
    """Run the verify-before-accept gate for one translated section."""
    hc_violations: list[str] = []
    escalation_reason: str | None = None
    provider_caps = _collect_capabilities(providers)
    cnt = controlled_non_translation or []

    try:
        structure_provider = providers.get_structure("local-deterministic")
    except ProviderUnavailableError as exc:
        logger.error("Section %s: structure provider unavailable: %s", section_id, exc)
        return SectionGateResult(
            section_id=section_id,
            accepted=False,
            R=float("inf"),
            hc_violations=["HC-structure-provider-unavailable"],
            escalation_reason=str(exc),
            provider_capabilities=provider_caps,
        )

    struct_result: StructureCheckResult = structure_provider.check(
        source_md, target_md, blocks, cnt
    )
    hc_violations.extend(_hc_violations_from_struct(struct_result))

    try:
        glossary_provider = providers.get_glossary("local-deterministic")
    except ProviderUnavailableError as exc:
        logger.error("Section %s: glossary provider unavailable: %s", section_id, exc)
        return SectionGateResult(
            section_id=section_id,
            accepted=False,
            R=float("inf"),
            hc_violations=[*hc_violations, "HC-glossary-provider-unavailable"],
            escalation_reason=str(exc),
            provider_capabilities=provider_caps,
        )

    gloss_inputs = GlossaryDiffInputs(
        target_md=target_md,
        paper_local_glossary={},
        corpus_global_glossary=glossaries,
        controlled_non_translation=cnt,
    )
    gloss_diff = glossary_provider.diff(gloss_inputs)
    for violation in gloss_diff.get("hc_violations", []):
        hc_violations.append(f"HC-GLOSSARY-{violation}")

    try:
        scoring_provider = providers.get_scoring("local-deterministic")
    except ProviderUnavailableError as exc:
        logger.error("Section %s: scoring provider unavailable: %s", section_id, exc)
        return SectionGateResult(
            section_id=section_id,
            accepted=False,
            R=float("inf"),
            hc_violations=[*hc_violations, "HC-scoring-provider-unavailable"],
            escalation_reason=str(exc),
            provider_capabilities=provider_caps,
        )

    if reviews is None:
        reviews = {"r1": {"verdict": "accept", "severity": 0.0}}

    r_inputs = RInputs(
        section_id=section_id,
        reviews=reviews,
        qe_debiased=qe_debiased,
        qe_raw=qe_raw if qe_raw is not None else _DEFAULT_QE_RAW,
        hc_violations=hc_violations,
        weights={},
        lambda_hc=_DEFAULT_LAMBDA_HC,
        lambda_qe=_DEFAULT_LAMBDA_QE,
    )
    r_result = scoring_provider.score(r_inputs)
    r_value_raw = r_result.get("R", "inf")
    try:
        r_float = float(r_value_raw)
    except (ValueError, TypeError):
        r_float = float("inf")

    accepted = is_accept(
        R=r_float,
        tau_R=tau_R,
        hc_violations=hc_violations,
    )

    if not accepted and escalation_reason is None:
        parts: list[str] = []
        if hc_violations:
            parts.append(f"HC violations: {', '.join(hc_violations)}")
        else:
            parts.append(f"R={r_float:.4f} > tau_R={tau_R}")
        escalation_reason = "; ".join(parts)

    final = SectionGateResult(
        section_id=section_id,
        accepted=accepted,
        R=r_float,
        hc_violations=hc_violations,
        escalation_reason=escalation_reason,
        provider_capabilities=provider_caps,
    )
    logger.info(
        "Section %s gate: accepted=%s R=%.4f hc_violations=%d",
        section_id,
        accepted,
        r_float,
        len(hc_violations),
    )
    return final


def run_finalize_gate(
    target_md: str,
    providers: ProviderRegistry,
    blocks: dict[str, Any],
    glossaries: dict[str, Any],
    profile: str,
    pre_lint_struct: StructureCheckResult | None = None,
    pre_lint_gloss: dict[str, Any] | None = None,
    controlled_non_translation: list[str] | None = None,
) -> dict[str, Any]:
    """Run the drift guard after ``markdownlint-cli2 --fix`` in Finalize."""
    cnt = controlled_non_translation or []

    try:
        structure_provider = providers.get_structure("local-deterministic")
    except ProviderUnavailableError as exc:
        logger.error("Finalize drift guard: structure provider unavailable: %s", exc)
        return {"drift": True, "error": str(exc)}

    try:
        glossary_provider = providers.get_glossary("local-deterministic")
    except ProviderUnavailableError as exc:
        logger.error("Finalize drift guard: glossary provider unavailable: %s", exc)
        return {"drift": True, "error": str(exc)}

    post_struct = structure_provider.check("", target_md, blocks, cnt)
    gloss_inputs = GlossaryDiffInputs(
        target_md=target_md,
        paper_local_glossary={},
        corpus_global_glossary=glossaries,
        controlled_non_translation=cnt,
    )
    post_gloss = glossary_provider.diff(gloss_inputs)

    new_structure_failures: list[str] = []
    new_glossary_hc_violations: list[str] = []
    drift = False

    if pre_lint_struct is not None:
        for cf in _STRUCT_FIELDS:
            before = getattr(pre_lint_struct, cf)
            after = getattr(post_struct, cf)
            if before == "pass" and after == "fail":
                new_structure_failures.append(cf)
                drift = True

    if pre_lint_gloss is not None:
        pre_hc = {
            (v.get("hc", ""), v.get("term", "")) if isinstance(v, dict) else str(v)
            for v in pre_lint_gloss.get("hc_violations", [])
        }
        post_hc = {
            (v.get("hc", ""), v.get("term", "")) if isinstance(v, dict) else str(v)
            for v in post_gloss.get("hc_violations", [])
        }
        newly_introduced = post_hc - pre_hc
        if newly_introduced:
            new_glossary_hc_violations = sorted(str(v) for v in newly_introduced)
            drift = True

    post_struct_dict: dict[str, Any] = {
        cf: getattr(post_struct, cf) for cf in _STRUCT_FIELDS
    }
    post_struct_dict["findings"] = post_struct.findings

    result: dict[str, Any] = {
        "drift": drift,
        "new_structure_failures": new_structure_failures,
        "new_glossary_hc_violations": new_glossary_hc_violations,
        "post_lint_struct": post_struct_dict,
        "post_lint_gloss": post_gloss,
    }
    logger.info(
        "Finalize drift guard: drift=%s new_struct=%d new_gloss=%d",
        drift,
        len(new_structure_failures),
        len(new_glossary_hc_violations),
    )
    return result
