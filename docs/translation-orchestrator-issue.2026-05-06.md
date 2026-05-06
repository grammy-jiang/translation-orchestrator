# Translation-Orchestrator Issue Note

| Field | Value |
|---|---|
| Date | 2026-05-06 |
| Workspace | aimem |
| Source document | `docs/design.md` |
| Translation run | `runs/design-zh-20260506/` |
| Investigated repo | `/home/grammy-jiang/projects/translation-orchestrator` |
| Status | Investigated; root cause identified |

## 1. Why This Note Exists

This note records the issue encountered while trying to run the translation-orchestrator workflow on `docs/design.md`, along with the follow-up investigation into whether the required verifier scripts were absent or simply not implemented.

## 2. Starting Point

A translation run was started for the engineering design document:

- Source: `docs/design.md`
- Requested workflow: translation-orchestrator skill
- Requested output language: `zh-CN`
- Resolved primary domain: `engineering`
- Secondary domain: `software-docs`
- Run directory: `runs/design-zh-20260506/`

The run executed the expected fail-closed harness flow and produced the required artifact tree under `runs/design-zh-20260506/`.

## 3. What Happened During the Run

The run completed artifact generation but did not accept any section for publication.

Observed result:

- Accepted sections: `0`
- Escalated sections: `15`
- Publication outcome: blocked

The translation audit for the run is recorded in `runs/design-zh-20260506/document/audit.md`.

## 4. Immediate Blockers Reported by the Run

The audit recorded the following missing or unavailable verification signals:

1. Back-translation signal unavailable.
2. Hedge-aware NLI signal unavailable.
3. Structure round-trip verification unavailable.
4. Glossary lint verification unavailable.
5. QE-debiased `R(x)` verification unavailable.
6. HC invariant check unavailable.

Because the translation harness is fail-closed, missing mandatory verification signals are treated as blockers rather than soft warnings.

## 5. Initial Hypothesis

At first glance, it looked possible that three Python verification scripts were missing:

- `structure_check.py`
- `glossary_diff.py`
- `score_R.py`

That hypothesis came from the run behavior and the audit text, which indicated that deterministic and scoring checks could not execute.

## 6. Follow-Up Investigation

A separate repository was inspected to verify whether those files actually existed:

- Investigated repository: `/home/grammy-jiang/projects/translation-orchestrator`

The repository does not contain a top-level `scripts/` directory, but the relevant files do exist inside the packaged skill data:

- `src/translation_orchestrator/plugin_data/skills/translation-orchestrator/scripts/structure_check.py`
- `src/translation_orchestrator/plugin_data/skills/translation-orchestrator/scripts/glossary_diff.py`
- `src/translation_orchestrator/plugin_data/skills/translation-orchestrator/scripts/score_R.py`

## 7. What the Investigation Found

All three files are present, but each one is currently a specification stub rather than a working implementation.

### 7.1 `structure_check.py`

This file defines the expected HC verification contract, data structures, and function signatures, but the main function ends with:

- `raise NotImplementedError("Bind to host parser at install time.")`

### 7.2 `glossary_diff.py`

This file defines the glossary-diff contract and expected output schema, but the main function ends with:

- `raise NotImplementedError("Bind to tokenizer/aligner at install time.")`

### 7.3 `score_R.py`

This file defines the scoring contract for `R(x)` and includes `is_accept(...)`, but the main scoring function ends with:

- `raise NotImplementedError("Bind to numeric backend at install time.")`

## 8. Root Cause Summary

The problem is not that the three Python files are absent.

The problem is that the translation-orchestrator repository currently ships these verifier/scoring files as contract stubs, and the host session did not provide bound implementations for the required runtime checks.

In practice, that means:

- The translation harness can assemble a run directory and metadata.
- The harness can lint markdown output.
- The harness cannot complete verify-before-accept for deterministic structure checks, glossary checks, or `R(x)` scoring through those packaged script entry points.
- The run therefore fails closed and escalates sections instead of publishing them.

## 9. Secondary Contributing Factors

The run audit also identified additional missing runtime capabilities beyond the three stubbed scripts:

1. No separate back-translation signal was available.
2. No hedge-aware NLI signal was available.
3. Child specialist subagent invocation was not exposed in the host session.

So even if the three stubbed Python files were implemented, a fully compliant run would still need the missing model-backed verification signals to clear the whole gate.

## 10. What Was Successfully Produced

Even though publication was blocked, the run produced the expected local artifact structure, including:

- `runs/design-zh-20260506/job.json`
- `runs/design-zh-20260506/plugin/plugin.json`
- `runs/design-zh-20260506/prepare/skim.json`
- `runs/design-zh-20260506/prepare/preserve_english.json`
- `runs/design-zh-20260506/prepare/blocks.json`
- `runs/design-zh-20260506/document/target.md`
- `runs/design-zh-20260506/document/audit.md`
- `runs/design-zh-20260506/document/glossary_diff.json`
- `runs/design-zh-20260506/document/coherence_global.json`
- `runs/design-zh-20260506/logs/lint.report`

This confirms that the issue is in the verification and acceptance path, not in basic run-directory creation.

## 11. Final Conclusion

The translation-orchestrator issue found here is:

- not a missing-file problem,
- but an unimplemented verifier/scoring-runtime problem,
- combined with missing external verification signals required by the fail-closed harness.

Most precise summary:

> `structure_check.py`, `glossary_diff.py`, and `score_R.py` exist in the translation-orchestrator repository, but they are intentionally shipped as stubs that raise `NotImplementedError`. Because the required runtime checks and additional verification signals were not available, the translation run for `docs/design.md` escalated all sections and did not publish an accepted translation.

## 12. Recommended Next Steps

1. Implement runnable versions of:
   - `structure_check.py`
   - `glossary_diff.py`
   - `score_R.py`
2. Bind or configure the missing verification services for:
   - back-translation
   - hedge-aware NLI
   - QE / debias path as required by the profile
3. Re-run the translation job after those capabilities are available.
4. Treat the current run as a diagnostic artifact set, not a publishable translation.
