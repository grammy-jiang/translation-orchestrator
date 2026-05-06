"""Artifact consistency checks for completed translation runs.

After a job finishes (Finalize step), every run directory should contain
a minimum set of files.  :func:`check_run_artifacts` validates this contract
against ``references/storage-layout.md`` and returns a structured report.

The required-file list is intentionally conservative: it covers files that the
pipeline itself writes, not optional artifacts such as ``comparison-vs-prior-zh.md``
(only present when ``prior_target_path`` is set in ``job.json``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Required artifacts
# ---------------------------------------------------------------------------

# Paths are relative to ``runs/<job-id>/``.
_REQUIRED_PATHS: tuple[str, ...] = (
    "job.json",
    "plugin/plugin.json",
    "prepare/skim.json",
    "prepare/prepare.json",
    "prepare/structure.json",
    "prepare/preserve_english.json",
    "prepare/blocks.json",
    "prepare/glossary.json",
    "prepare/entity_graph.json",
    "prepare/sections.json",
    "document/target.md",
    "document/audit.md",
    "document/glossary_diff.json",
    "document/coherence_global.json",
    "logs/pipeline.jsonl",
    "logs/audit.jsonl",
)

# ---------------------------------------------------------------------------
# ArtifactReport
# ---------------------------------------------------------------------------


@dataclass
class ArtifactReport:
    """Result of :func:`check_run_artifacts`.

    Attributes:
        ok: True only when all required artifacts are present.
        missing: List of paths (relative to run_dir) that are absent.
        present: List of paths that were found.
        run_dir: The run directory that was checked.
    """

    ok: bool
    missing: list[str] = field(default_factory=list)
    present: list[str] = field(default_factory=list)
    run_dir: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "missing": self.missing,
            "present": self.present,
            "run_dir": self.run_dir,
        }


# ---------------------------------------------------------------------------
# check_run_artifacts
# ---------------------------------------------------------------------------


def check_run_artifacts(run_dir: Path) -> ArtifactReport:
    """Verify that all required artifacts exist under *run_dir*.

    Args:
        run_dir: Absolute or relative path to a ``runs/<job-id>/`` directory.

    Returns:
        An :class:`ArtifactReport` with ``ok=True`` when no artifacts are
        missing.
    """
    missing: list[str] = []
    present: list[str] = []

    for rel_path in _REQUIRED_PATHS:
        candidate = run_dir / rel_path
        if candidate.exists():
            present.append(rel_path)
        else:
            missing.append(rel_path)

    ok = len(missing) == 0
    report = ArtifactReport(
        ok=ok,
        missing=missing,
        present=present,
        run_dir=str(run_dir),
    )
    logger.info(
        "Artifact check %s: ok=%s missing=%d present=%d",
        run_dir,
        ok,
        len(missing),
        len(present),
    )
    return report
