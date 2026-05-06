"""Unit tests for LocalDeterministicScoringProvider (Phase 2)."""

from __future__ import annotations

import math

from translation_orchestrator.core.providers import RInputs
from translation_orchestrator.core.scorer import (
    LocalDeterministicScoringProvider,
    is_accept,
)

PROVIDER = LocalDeterministicScoringProvider()


def _score(
    reviews: dict | None = None,
    qe_debiased: float | None = 0.9,
    qe_raw: float = 0.85,
    hc_violations: list[str] | None = None,
    weights: dict | None = None,
    lambda_hc: float = 0.2,
    lambda_qe: float = 0.1,
) -> dict:
    inputs = RInputs(
        section_id="sec-1",
        reviews=reviews if reviews is not None else {"r1": {"verdict": "accept"}},
        qe_debiased=qe_debiased,
        qe_raw=qe_raw,
        hc_violations=hc_violations or [],
        weights=weights or {},
        lambda_hc=lambda_hc,
        lambda_qe=lambda_qe,
    )
    return PROVIDER.score(inputs)


class TestCapability:
    def test_available(self) -> None:
        cap = PROVIDER.capability()
        assert cap.status == "available"


class TestFailClosed:
    def test_empty_reviews_fail_closed(self) -> None:
        result = _score(reviews={})
        assert result["fail_closed"] is True
        assert result["R"] == "inf"

    def test_escalate_verdict_fail_closed(self) -> None:
        result = _score(reviews={"r1": {"verdict": "escalate"}})
        assert result["fail_closed"] is True

    def test_fail_closed_has_fail_reason(self) -> None:
        result = _score(reviews={})
        assert result["fail_reason"] is not None


class TestNormalScoring:
    def test_all_accept_low_r(self) -> None:
        """All 'accept' verdicts → high reviewer contribution → low R."""
        result = _score(
            reviews={"r1": {"verdict": "accept"}, "r2": {"verdict": "accept"}},
            hc_violations=[],
            qe_debiased=0.95,
            lambda_hc=0.2,
            lambda_qe=0.1,
        )
        assert result["fail_closed"] is False
        assert isinstance(result["R"], float)
        assert result["R"] < 0.3  # reviewer contribution near 1.0

    def test_revise_no_hc_reduces_r(self) -> None:
        result_accept = _score(reviews={"r1": {"verdict": "accept"}}, qe_debiased=0.9)
        result_revise = _score(reviews={"r1": {"verdict": "revise"}}, qe_debiased=0.9)
        assert result_accept["R"] < result_revise["R"]

    def test_hc_violation_increases_r(self) -> None:
        result_no_hc = _score(hc_violations=[])
        result_hc = _score(hc_violations=["HC1"])
        assert result_hc["R"] > result_no_hc["R"]

    def test_r_is_finite_float(self) -> None:
        result = _score()
        assert isinstance(result["R"], float)
        assert math.isfinite(result["R"])

    def test_breakdown_present(self) -> None:
        result = _score()
        assert "breakdown" in result
        bd = result["breakdown"]
        assert "reviewer_contribution" in bd
        assert "hc_penalty" in bd
        assert "qe_penalty" in bd

    def test_qe_penalty_uses_debiased(self) -> None:
        result = _score(qe_debiased=0.5, lambda_qe=0.1)
        # qe_penalty = 0.1 * (1 - 0.5) = 0.05
        assert abs(result["breakdown"]["qe_penalty"] - 0.05) < 1e-9

    def test_qe_debiased_missing_uses_raw_fallback(self) -> None:
        result = _score(qe_debiased=None, qe_raw=0.8, lambda_qe=0.1)
        assert result["fail_closed"] is False
        assert result["breakdown"].get("qe_source") == "raw_fallback"

    def test_weights_respected(self) -> None:
        """Custom weights change the reviewer contribution."""
        result_even = _score(
            reviews={"r1": {"verdict": "accept"}, "r2": {"verdict": "revise"}},
            weights={"r1": 0.5, "r2": 0.5},
            hc_violations=[],
        )
        result_heavy_accept = _score(
            reviews={"r1": {"verdict": "accept"}, "r2": {"verdict": "revise"}},
            weights={"r1": 0.9, "r2": 0.1},
            hc_violations=[],
        )
        # Heavy weighting on accept → lower R
        assert result_heavy_accept["R"] < result_even["R"]


class TestIsAccept:
    def test_low_r_no_hc_accepted(self) -> None:
        assert is_accept(0.1, tau_R=0.3, hc_violations=[]) is True

    def test_r_above_tau_rejected(self) -> None:
        assert is_accept(0.5, tau_R=0.3, hc_violations=[]) is False

    def test_hc_violation_rejected(self) -> None:
        assert is_accept(0.1, tau_R=0.3, hc_violations=["HC1"]) is False

    def test_r_equal_tau_accepted(self) -> None:
        assert is_accept(0.3, tau_R=0.3, hc_violations=[]) is True

    def test_inf_r_rejected(self) -> None:
        assert is_accept(math.inf, tau_R=0.3, hc_violations=[]) is False
