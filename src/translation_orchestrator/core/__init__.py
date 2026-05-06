"""Core helpers for translation-orchestrator package assets."""

from translation_orchestrator.core.artifacts import ArtifactReport, check_run_artifacts
from translation_orchestrator.core.errors import ProviderUnavailableError
from translation_orchestrator.core.glossary_differ import (
    LocalDeterministicGlossaryProvider,
)
from translation_orchestrator.core.pipeline import (
    SectionGateResult,
    run_finalize_gate,
    run_section_gate,
)
from translation_orchestrator.core.preflight import PreflightReport, run_preflight
from translation_orchestrator.core.providers import (
    CapabilityReport,
    GlossaryDiffInputs,
    GlossaryProvider,
    ProviderRegistry,
    RInputs,
    ScoringProvider,
    SignalProvider,
    StructureCheckResult,
    StructureProvider,
)
from translation_orchestrator.core.scorer import LocalDeterministicScoringProvider
from translation_orchestrator.core.signal_adapters import (
    CloudSignalAdapter,
    LocalModelAdapter,
    NullSignalAdapter,
    create_signal_adapter,
)
from translation_orchestrator.core.structure_checker import (
    LocalDeterministicStructureProvider,
)

__all__ = [
    "ArtifactReport",
    "CapabilityReport",
    "CloudSignalAdapter",
    "GlossaryDiffInputs",
    "GlossaryProvider",
    "LocalDeterministicGlossaryProvider",
    "LocalDeterministicScoringProvider",
    "LocalDeterministicStructureProvider",
    "LocalModelAdapter",
    "NullSignalAdapter",
    "PreflightReport",
    "ProviderRegistry",
    "ProviderUnavailableError",
    "RInputs",
    "ScoringProvider",
    "SectionGateResult",
    "SignalProvider",
    "StructureCheckResult",
    "StructureProvider",
    "check_run_artifacts",
    "create_signal_adapter",
    "run_finalize_gate",
    "run_preflight",
    "run_section_gate",
]
