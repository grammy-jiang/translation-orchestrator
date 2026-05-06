# ADR-001 — Three Core Design Decisions for the Translation Runtime

| Field | Value |
|---|---|
| Date | 2026-05-06 |
| Status | Accepted |
| Deciders | Grammy Jiang |

## Context

The `translation-orchestrator` package ships three Python scripts that implement the
verify-before-accept gate for the faithfulness-first translation pipeline:

- `structure_check.py` — deterministic HC enforcement (HC1-HC10)
- `glossary_diff.py` — applied/skipped/HC5/HC9 glossary analysis
- `score_R.py` — per-section R(x) aggregation score

All three were intentionally shipped as `NotImplementedError` contract stubs because they
require host-specific infrastructure. The package reached `v0.1.0` without runtime
implementations, meaning every translation run escalates all sections.

This ADR records three decisions that govern how the runtime implementations must be built
and constrained.

---

## Decision 1 — Fail-closed is the production default

### Decision

Missing verification signal is a hard blocker. A section without a valid R score is
escalated, not silently accepted.

### Rationale

The pipeline targets academic, technical, and legal documents where translation errors
have real consequences (misrepresented findings, altered safety claims, incorrect legal
terms). Silently accepting a section when a reviewer JSON is absent would bypass quality
assurance entirely.

The research grounding (`ai-agent-translation-system-plan.md`) documents this as an
explicit design choice: "fail-closed by default; any missing signal blocks acceptance".

### Consequences

- A `--diagnostic` flag may relax fail-closed behaviour **for local debugging only**.
  Diagnostic mode must never appear in production profiles or CI runs.
- The preflight gate (Phase 4) surfaces capability blockers **before** the section loop
  so users see a fix list up front rather than 15 escalated sections at the end.
- `NullSignalAdapter` is the default for back-translation and NLI. This preserves the
  current fail-closed escalation behaviour; it is not a bug.

---

## Decision 2 — Verifier scripts receive implementations via provider interfaces, not direct patching

### Decision

The three stub scripts (`structure_check.py`, `glossary_diff.py`, `score_R.py`) will
call registered `StructureProvider`, `GlossaryProvider`, and `ScoringProvider`
implementations from `ProviderRegistry` rather than containing backend logic inline.

### Rationale

- Each backend is host-specific (parser, tokenizer/aligner, numeric weights). Coupling
  backend choice to the script file prevents per-deployment customisation.
- Abstract interfaces make each backend independently unit-testable without importing the
  full pipeline.
- The local-deterministic backend (Phase 2) is the default registered provider. Future
  backends (cloud NLI, local model) are registered via the same interface without
  touching the scripts.

### Consequences

- Phase 1 must deliver stable provider interface signatures before Phase 2 implements
  the scripts.
- The `ProviderUnavailableError` (raised when no provider is registered) replaces
  `NotImplementedError` as the signal for missing runtime bindings.
- Provider registration happens at import time via `ProviderRegistry.register(name, provider)`.

---

## Decision 3 — Runtime provider configuration lives in `job.json` / plugin profile, not in code

### Decision

Which provider backend to use for a given job is determined by the `signal_config` block
in `job.json` (or the domain plugin TOML profile), not by code constants or environment
variables baked into the source.

### Rationale

- Different jobs may target different classification levels (Green academic papers vs
  Amber internal reports). The data-classification gate in `CloudSignalAdapter` must
  read the job's `classification` field to enforce HC6.
- Operator-configurable thresholds (`tau_R`, per-reviewer weights) belong in the
  domain plugin profile TOML, not hard-coded. This allows per-domain calibration
  (Phase 6) without code changes.
- Following the principle of least privilege: a job that only needs local deterministic
  scoring must never accidentally activate cloud egress.

### Consequences

- `schemas/signal_config.json` (Phase 3) documents the accepted `signal_config` block
  schema.
- The preflight gate (Phase 4) must validate that the `signal_config` block in `job.json`
  is consistent with the `classification` field before any section processing begins.
- `tau_R` and reviewer weights are read from the domain plugin profile; they have
  per-domain defaults in the profile TOML files under `plugin_data/`.
