"""Preflight capability gate for translation runs.

``run_preflight`` validates that all required providers and system tools are
available before the per-section pipeline starts.  A job that fails preflight
is refused immediately with an actionable fix list instead of silently
escalating every section at the end.

Fail-closed rule: any blocker → ``PreflightReport.ok = False``.  Calling code
must refuse to start the run and surface ``blockers`` + ``remediation`` to the
operator.
"""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass, field
from typing import Any

from translation_orchestrator.core.errors import ProviderUnavailableError
from translation_orchestrator.core.providers import ProviderRegistry
from translation_orchestrator.core.signal_adapters import (
    NullSignalAdapter,
    create_signal_adapter,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Known domain profiles (must match schemas/job.json enum)
# ---------------------------------------------------------------------------

_KNOWN_PROFILES: frozenset[str] = frozenset(
    {
        "academic",
        "news",
        "finance",
        "engineering",
        "legal",
        "marketing",
        "software-docs",
    }
)

# ---------------------------------------------------------------------------
# PreflightReport
# ---------------------------------------------------------------------------


@dataclass
class PreflightReport:
    """Result of a preflight capability check.

    Attributes:
        ok: True only when ``blockers`` is empty.
        blockers: Human-readable description of each blocking issue.
        warnings: Non-blocking issues that may degrade quality.
        remediation: Mapping from blocker text to a short fix command or hint.
    """

    ok: bool
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    remediation: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "blockers": self.blockers,
            "warnings": self.warnings,
            "remediation": self.remediation,
        }


# ---------------------------------------------------------------------------
# Preflight runner
# ---------------------------------------------------------------------------


def run_preflight(job: dict[str, Any], registry: ProviderRegistry) -> PreflightReport:
    """Run all preflight checks for *job* against the given *registry*.

    Checks performed (in order):
    1. Deterministic structure provider registered.
    2. Deterministic glossary provider registered.
    3. Deterministic scoring provider registered.
    4. Signal provider compatible with the job's classification.
    5. ``markdownlint-cli2`` executable on PATH.
    6. Job ``profile`` is a recognised domain.

    Args:
        job: Parsed contents of ``runs/<job-id>/job.json``.
        registry: Populated ``ProviderRegistry`` to check against.

    Returns:
        A ``PreflightReport`` with ``ok=True`` when no blockers were found.
    """
    blockers: list[str] = []
    warnings: list[str] = []
    remediation: dict[str, str] = {}

    # 1-3: Deterministic providers ----------------------------------------
    for name, kind, getter in (
        ("local-deterministic", "structure", registry.get_structure),
        ("local-deterministic", "glossary", registry.get_glossary),
        ("local-deterministic", "scoring", registry.get_scoring),
    ):
        try:
            getter(name)
        except ProviderUnavailableError as exc:
            msg = f"Deterministic {kind} provider '{name}' is not registered."
            blockers.append(msg)
            remediation[msg] = str(exc.remediation)
            logger.warning("Preflight: %s", msg)

    # 4: Signal provider compatibility ------------------------------------
    classification: str = job.get("classification", "green")
    signal_config: dict[str, Any] = job.get("signal_config", {"provider": "none"})
    provider_name: str = signal_config.get("provider", "none")

    try:
        signal_adapter = create_signal_adapter(signal_config, classification)
        cap = signal_adapter.capability()
        if isinstance(signal_adapter, NullSignalAdapter):
            msg = (
                "Signal provider is 'none': back-translation and NLI scoring are "
                "disabled. All sections will be escalated."
            )
            warnings.append(msg)
            logger.warning("Preflight: %s", msg)
        elif cap.status == "degraded":
            msg = f"Signal provider '{provider_name}' reports degraded capability: {cap.reason}"
            warnings.append(msg)
        elif cap.status == "unavailable":
            msg = f"Signal provider '{provider_name}' is unreachable: {cap.reason}"
            blockers.append(msg)
            remediation[msg] = (
                f"Ensure the {provider_name} signal service is running and "
                "the endpoint_url in signal_config is correct."
            )
    except ProviderUnavailableError as exc:
        msg = f"Signal provider '{provider_name}' blocked by classification gate: {exc}"
        blockers.append(msg)
        remediation[msg] = str(exc.remediation)
        logger.error("Preflight: %s", msg)
    except ValueError as exc:
        msg = f"Invalid signal_config: {exc}"
        blockers.append(msg)
        remediation[msg] = (
            "Set signal_config.provider to one of: none, local, cloud "
            "in runs/<job-id>/job.json."
        )
        logger.error("Preflight: %s", msg)

    # 5: markdownlint-cli2 on PATH ----------------------------------------
    if shutil.which("markdownlint-cli2") is None:
        msg = "markdownlint-cli2 is not on PATH (required for the Finalize step)."
        blockers.append(msg)
        remediation[msg] = "npm install -g markdownlint-cli2"
        logger.warning("Preflight: %s", msg)

    # 6: Profile / domain validity ----------------------------------------
    profile: str = job.get("profile", "")
    if not profile:
        msg = "job.json is missing required field 'profile'."
        blockers.append(msg)
        remediation[msg] = (
            'Add "profile": "<domain>" to job.json. '
            f"Known domains: {', '.join(sorted(_KNOWN_PROFILES))}."
        )
    elif profile not in _KNOWN_PROFILES:
        msg = f"job.json profile '{profile}' is not a recognised domain."
        blockers.append(msg)
        remediation[msg] = (
            f"Set profile to one of: {', '.join(sorted(_KNOWN_PROFILES))}."
        )

    ok = len(blockers) == 0
    report = PreflightReport(
        ok=ok, blockers=blockers, warnings=warnings, remediation=remediation
    )
    logger.info(
        "Preflight: ok=%s, blockers=%d, warnings=%d",
        ok,
        len(blockers),
        len(warnings),
    )
    return report
