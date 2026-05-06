"""Abstract provider interfaces and registry for the verify-before-accept gate.

Shared data types (StructureCheckResult, RInputs, GlossaryDiffInputs) are
defined here so that both core modules and the standalone scripts under
plugin_data/skills/translation-orchestrator/scripts/ can import from a single
authoritative location after Phase 2 updates the scripts.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from translation_orchestrator.core.errors import ProviderUnavailableError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Shared types (authoritative definitions; scripts will import from here)
# ---------------------------------------------------------------------------

CapabilityStatus = Literal["available", "unavailable", "degraded"]
CheckStatus = Literal["pass", "fail", "missing"]


@dataclass
class CapabilityReport:
    """Status of a single provider capability."""

    status: CapabilityStatus
    reason: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"status": self.status, "reason": self.reason}


@dataclass
class StructureCheckResult:
    """Per-check status for the deterministic HC enforcement script."""

    hc1_citation: CheckStatus
    hc1_wikilink: CheckStatus
    hc2_equation_figure: CheckStatus
    hc5_controlled: CheckStatus
    hc6_polarity: CheckStatus
    hc10_verbatim_block: CheckStatus
    numeral_integrity: CheckStatus
    mask_leakage: CheckStatus
    findings: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class GlossaryDiffInputs:
    """Inputs for the glossary diff computation."""

    target_md: str
    paper_local_glossary: dict[str, Any]
    corpus_global_glossary: dict[str, Any]
    controlled_non_translation: list[str]
    preserve_english_terms: list[str] | None = None
    skim_glossary: dict[str, Any] | None = None
    profile_first_mention_scope: str = "section"


@dataclass
class RInputs:
    """Inputs for the per-section R(x) score computation."""

    section_id: str
    reviews: dict[str, Any]
    qe_debiased: float | None
    qe_raw: float
    hc_violations: list[str]
    weights: dict[str, float]
    lambda_hc: float
    lambda_qe: float


# ---------------------------------------------------------------------------
# Abstract provider interfaces
# ---------------------------------------------------------------------------


class StructureProvider(ABC):
    """Abstract interface for deterministic HC structure checking."""

    @abstractmethod
    def check(
        self,
        source_md: str,
        target_md: str,
        structure_map: dict[str, Any],
        controlled_non_translation: list[str],
        blocks: list[dict[str, Any]] | None = None,
    ) -> StructureCheckResult:
        """Run all deterministic HC checks; return per-check status and findings."""

    @abstractmethod
    def capability(self) -> CapabilityReport:
        """Report whether this provider is available and operational."""


class GlossaryProvider(ABC):
    """Abstract interface for glossary diff computation."""

    @abstractmethod
    def diff(self, inputs: GlossaryDiffInputs) -> dict[str, Any]:
        """Compute applied/skipped/HC5/HC9/CP4 glossary diff; return JSON-serialisable dict."""

    @abstractmethod
    def capability(self) -> CapabilityReport:
        """Report whether this provider is available and operational."""


class ScoringProvider(ABC):
    """Abstract interface for per-section R(x) score computation."""

    @abstractmethod
    def score(self, inputs: RInputs) -> dict[str, Any]:
        """Compute R(x); return {'R': float, 'breakdown': {...}, 'fail_closed': bool}."""

    @abstractmethod
    def capability(self) -> CapabilityReport:
        """Report whether this provider is available and operational."""


class SignalProvider(ABC):
    """Abstract interface for model-backed verification signals."""

    @abstractmethod
    def back_translate(self, text: str, source_lang: str, target_lang: str) -> str:
        """Produce a back-translation of *text* from *source_lang* to *target_lang*."""

    @abstractmethod
    def nli_score(self, premise: str, hypothesis: str) -> float:
        """Return a hedge-aware NLI entailment score in [0.0, 1.0]."""

    @abstractmethod
    def capability(self) -> CapabilityReport:
        """Report whether this provider is available and operational."""


# ---------------------------------------------------------------------------
# Provider registry
# ---------------------------------------------------------------------------


class ProviderRegistry:
    """Central registry for all provider backends.

    Providers are registered by name before use.  The same registry instance
    should be passed through the pipeline so all stages share one set of
    bindings.  Requesting an unregistered provider raises
    ``ProviderUnavailableError`` with a remediation hint.
    """

    def __init__(self) -> None:
        self._structure: dict[str, StructureProvider] = {}
        self._glossary: dict[str, GlossaryProvider] = {}
        self._scoring: dict[str, ScoringProvider] = {}
        self._signal: dict[str, SignalProvider] = {}

    # -- registration --------------------------------------------------------

    def register_structure(self, name: str, provider: StructureProvider) -> None:
        logger.debug("Registered structure provider '%s'", name)
        self._structure[name] = provider

    def register_glossary(self, name: str, provider: GlossaryProvider) -> None:
        logger.debug("Registered glossary provider '%s'", name)
        self._glossary[name] = provider

    def register_scoring(self, name: str, provider: ScoringProvider) -> None:
        logger.debug("Registered scoring provider '%s'", name)
        self._scoring[name] = provider

    def register_signal(self, name: str, provider: SignalProvider) -> None:
        logger.debug("Registered signal provider '%s'", name)
        self._signal[name] = provider

    # -- lookup --------------------------------------------------------------

    def get_structure(self, name: str) -> StructureProvider:
        if name not in self._structure:
            raise ProviderUnavailableError(
                name,
                "structure",
                f"No structure provider named '{name}' is registered. "
                "Call register_structure() before use.",
            )
        return self._structure[name]

    def get_glossary(self, name: str) -> GlossaryProvider:
        if name not in self._glossary:
            raise ProviderUnavailableError(
                name,
                "glossary",
                f"No glossary provider named '{name}' is registered. "
                "Call register_glossary() before use.",
            )
        return self._glossary[name]

    def get_scoring(self, name: str) -> ScoringProvider:
        if name not in self._scoring:
            raise ProviderUnavailableError(
                name,
                "scoring",
                f"No scoring provider named '{name}' is registered. "
                "Call register_scoring() before use.",
            )
        return self._scoring[name]

    def get_signal(self, name: str) -> SignalProvider:
        if name not in self._signal:
            raise ProviderUnavailableError(
                name,
                "signal",
                f"No signal provider named '{name}' is registered. "
                "Call register_signal() before use.",
            )
        return self._signal[name]

    # -- reporting -----------------------------------------------------------

    def capability_report(self) -> dict[str, dict[str, str]]:
        """Return a flat capability report for all registered providers."""
        report: dict[str, dict[str, str]] = {}
        for name, sp in self._structure.items():
            report[f"structure/{name}"] = sp.capability().to_dict()
        for name, gp in self._glossary.items():
            report[f"glossary/{name}"] = gp.capability().to_dict()
        for name, scp in self._scoring.items():
            report[f"scoring/{name}"] = scp.capability().to_dict()
        for name, sigp in self._signal.items():
            report[f"signal/{name}"] = sigp.capability().to_dict()
        return report
