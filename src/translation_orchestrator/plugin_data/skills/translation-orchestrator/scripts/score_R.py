"""score_R.py — compute the per-section R(x) score used by the verify-before-accept gate.

Stub / specification. Reads NLI / QE / alignment outputs from runs/<job-id>/sections/<sec>/
and the reviewer review.json files; emits R.json.

Aggregation (see references/qa-rules.md):
    R(x) = 1
         - sum_i w_i * accept_score_i
         + lambda_hc * I[any_HC_violation]
         + lambda_qe * (1 - QE_debiased)

accept_score_i:
    1.0   if reviewer_i.verdict == "accept"
    0.5   if reviewer_i.verdict == "revise" and no HC issues raised
    0.0   if reviewer_i.verdict == "revise" and any HC issue raised
    None  if reviewer_i.verdict == "escalate"   # caller routes to human queue

Fail-closed:
- Any reviewer's review.json missing → R = +inf (forces reject).
- Any verify-before-accept stage with status "missing" → R = +inf.
- QE_debiased missing → use QE_raw and add a 0.05 degradation penalty.
"""

from __future__ import annotations

from translation_orchestrator.core.providers import (
    RInputs as RInputs,
)  # re-export for callers
from translation_orchestrator.core.scorer import LocalDeterministicScoringProvider
from translation_orchestrator.core.scorer import (
    is_accept as is_accept,
)  # re-export for callers

_PROVIDER = LocalDeterministicScoringProvider()


def score_R(inputs: RInputs) -> dict:  # type: ignore[type-arg]
    """Compute R(x). Returns {'R': float, 'breakdown': {...}, 'fail_closed': bool}.

    Delegates to LocalDeterministicScoringProvider.score().
    Implementation is deterministic and side-effect-free apart from logging.
    """
    return _PROVIDER.score(inputs)
