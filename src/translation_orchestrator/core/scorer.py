"""LocalDeterministicScoringProvider — R(x) formula implementation.

Implements the scoring formula::

    R(x) = 1 - Σ(w_i * accept_score_i)
          + λ_hc  * I[any_HC_violation]
          + λ_qe  * (1 - QE_debiased)

Where:
    - w_i: weight for reviewer *i* (from inputs.weights, default 1/N)
    - accept_score_i: 1.0 = accept, 0.5 = revise (no HC), 0.0 = revise (HC),
                      None = escalate (fail-closed → R = +inf)
    - λ_hc, λ_qe: regularisation coefficients from inputs
    - QE_debiased: from inputs.qe_debiased; if None, uses qe_raw + 0.05 cap 1.0

Fail-closed rules:
    - Any reviewer with verdict "escalate" → R = +inf (not acceptable)
    - Missing QE_debiased → use qe_raw + 0.05 (degraded but not fatal)
    - Missing reviewer data entirely → R = +inf

``is_accept(R, tau_R, hc_violations)`` mirrors the standalone function in
score_R.py: ``R ≤ tau_R AND len(hc_violations) == 0``.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from translation_orchestrator.core.providers import (
    CapabilityReport,
    RInputs,
    ScoringProvider,
)

logger = logging.getLogger(__name__)

# Sentinel for fail-closed (not-acceptable) score
_INF = math.inf


class LocalDeterministicScoringProvider(ScoringProvider):
    """Pure-Python R(x) scorer; no model or cloud access required."""

    def capability(self) -> CapabilityReport:
        return CapabilityReport(
            status="available",
            reason="local-deterministic R(x) scorer (no model required)",
        )

    def score(self, inputs: RInputs) -> dict[str, Any]:
        """Compute R(x) and return a breakdown dict.

        Return schema::

            {
              "R": float | "inf",
              "breakdown": {
                "reviewer_contribution": float | "inf",
                "hc_penalty": float,
                "qe_penalty": float,
                "qe_source": "debiased" | "raw_fallback",
              },
              "fail_closed": bool,
              "fail_reason": str | None,
            }
        """
        reviews: dict[str, Any] = inputs.reviews or {}
        if not reviews:
            logger.warning(
                "section=%s: no reviewer data → fail-closed (R=inf)", inputs.section_id
            )
            return {
                "R": "inf",
                "breakdown": {},
                "fail_closed": True,
                "fail_reason": "no reviewer data",
            }

        # Compute reviewer contribution
        n = len(reviews)
        reviewer_contribution, fail_closed, fail_reason = _reviewer_contribution(
            reviews, n, inputs.weights, inputs.hc_violations
        )
        if fail_closed:
            return {
                "R": "inf",
                "breakdown": {"reviewer_contribution": "inf"},
                "fail_closed": True,
                "fail_reason": fail_reason,
            }

        # HC penalty
        any_hc = len(inputs.hc_violations) > 0
        hc_penalty = inputs.lambda_hc * (1.0 if any_hc else 0.0)

        # QE penalty
        qe_source: str
        if inputs.qe_debiased is not None:
            qe_val = float(inputs.qe_debiased)
            qe_source = "debiased"
        else:
            qe_val = min(float(inputs.qe_raw) + 0.05, 1.0)
            qe_source = "raw_fallback"
            logger.info(
                "section=%s: QE debiased missing; using raw_fallback=%.4f",
                inputs.section_id,
                qe_val,
            )
        qe_penalty = inputs.lambda_qe * (1.0 - qe_val)

        r_val = (1.0 - reviewer_contribution) + hc_penalty + qe_penalty

        return {
            "R": r_val,
            "breakdown": {
                "reviewer_contribution": reviewer_contribution,
                "hc_penalty": hc_penalty,
                "qe_penalty": qe_penalty,
                "qe_source": qe_source,
            },
            "fail_closed": False,
            "fail_reason": None,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _accept_score(verdict: str, has_hc: bool) -> float | None:
    """Map verdict string to accept_score_i.

    Returns None to signal fail-closed (escalate).
    """
    verdict = verdict.lower().strip()
    if verdict == "accept":
        return 1.0
    if verdict in ("revise", "revise_minor", "revise_major", "reject"):
        return 0.0 if has_hc else 0.5
    # escalate or any unknown verdict → fail-closed
    return None


def _reviewer_contribution(
    reviews: dict[str, Any],
    n: int,
    weights: dict[str, float],
    hc_violations: list[str],
) -> tuple[float, bool, str | None]:
    """Return (reviewer_contribution, fail_closed, fail_reason)."""
    has_hc = len(hc_violations) > 0
    total_weight = sum(weights.get(name, 1.0 / n) for name in reviews)
    if total_weight == 0:
        return 0.0, True, "total reviewer weight is zero"

    weighted_sum = 0.0
    for name, review in reviews.items():
        w = weights.get(name, 1.0 / n)
        verdict = str(review.get("verdict", "escalate"))
        score = _accept_score(verdict, has_hc)
        if score is None:
            return (
                _INF,
                True,
                f"reviewer '{name}' verdict='{verdict}' → fail-closed",
            )
        weighted_sum += w * score

    return weighted_sum / total_weight, False, None


def is_accept(R: float, tau_R: float, hc_violations: list[str]) -> bool:
    """Return True iff this section should be accepted.

    Mirrors the function in the score_R.py script.
    """
    return tau_R >= R and len(hc_violations) == 0
