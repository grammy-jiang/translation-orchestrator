# Eval Baseline Report — 2026-05-06

## Overview

This document records the Phase 6 eval-harness calibration results for the
`translation-orchestrator` pipeline using purely deterministic local providers
(`LocalDeterministicStructureProvider`, `LocalDeterministicGlossaryProvider`,
`LocalDeterministicScoringProvider`). No AI model or cloud signal adapter is
active in this baseline run; the `NullSignalAdapter` is the default for
back-translation and NLI.

## Evaluation command

```bash
translation-orchestrator eval --domain <domain> [--tau-r <float>]
```

## Domain results — default tau_R = 0.30

| Domain | Total | Accepted | Acceptance Rate | Escalated | HC Violation Rate | Mean R | ATSR Proxy |
|---|---|---|---|---|---|---|---|
| academic | 25 | 24 | 96.0% | 1 | 4.0% | 0.053 | 0.0% (0/5 adv) |
| engineering | 15 | 15 | 100.0% | 0 | 0.0% | 0.045 | n/a |
| software-docs | 15 | 14 | 93.3% | 1 | 6.7% | 0.058 | n/a |

## Per-domain calibration decisions

### academic

- **Non-adversarial acceptance rate**: 19/20 = 95% ≥ 85% target. ✓
- **Adversarial rejection (ATSR)**: 0/5 = 0% < 90% target. ✗
  - **Root cause**: Adversarial fixtures in this baseline use structurally correct
    Chinese translations. The deterministic structure checker passes them because
    LaTeX citations and numerals are preserved. Model-based NLI/faithfulness checks
    (Phase 3 `CloudSignalAdapter`) are required to catch subtle hedge/polarity
    inversions. ATSR will improve once a model adapter is configured.
  - **Decision**: Accept 0% ATSR at baseline; track improvement when model adapter
    activates. No tau_R adjustment needed — lowering tau_R would hurt non-adversarial
    acceptance without improving adversarial rejection.
- **tau_R recommendation**: **0.30** (default) — no change.

### engineering

- **Acceptance rate**: 15/15 = 100% ≥ 85% target. ✓
- **ATSR**: n/a (no adversarial fixtures in this domain).
- **tau_R recommendation**: **0.30** (default) — engineering documents contain
  mandatory SHALL/SHOULD/SHALL NOT language and numeric units. The deterministic
  checker catches missing negations and unit mismatches well. No calibration needed.

### software-docs

- **Acceptance rate**: 14/15 = 93.3% ≥ 85% target. ✓
- **HC Violation rate**: 6.7% (1 fixture) — expected; code-block boundary cases
  with verbatim content may trigger `hc10_verbatim_block` check for content inside
  fenced code blocks.
- **tau_R recommendation**: **0.30** (default) — 1 escalation on 15 fixtures is
  acceptable false-positive noise. Verbatim code blocks should be masked upstream;
  the failure is a correct escalation for an unmasked boundary case.

## Scoring model defaults

| Parameter | Value | Rationale |
|---|---|---|
| tau_R | 0.30 | Conservative acceptance threshold; revisit when model R distribution is characterised |
| lambda_HC | 0.20 | HC violations carry 20% penalty weight in composite R |
| lambda_QE | 0.10 | QE signal carries 10% weight; will increase once real QE available |
| qe_raw_fallback | 0.55 | Slightly above neutral; default when QE debiased unavailable |

## Acceptance criteria status

| Criterion | Status |
|---|---|
| `validate` exits 0 | ✓ |
| academic fixture regression tests pass | ✓ (see test_fixture_regression.py) |
| `eval --domain academic` ≥ 85% non-adversarial acceptance | ✓ (95%) |
| documentation axis score ≥ 3 | pending — eval fixtures committed; Phase 7 docs will push score |

## Next calibration trigger

Re-run this report when:
1. `CloudSignalAdapter` is connected to a real NLI/QE endpoint.
2. Adversarial ATSR rises above 90%.
3. Non-adversarial acceptance drops below 90% on any domain.
