# Implementation Plan — Make `translation-orchestrator` Work as Expected

| Field | Value |
|---|---|
| Date | 2026-05-06 |
| Author | Grammy Jiang |
| Repo | `translation-orchestrator` |
| Stage at writing | S3 (score 15/25 — security 1, documentation 1 need uplift) |
| Harness baseline | `.agent/eval/readiness.md` (machine block must be regenerated; see Phase 0) |
| Research grounding | `ai-agent-translation-system-plan.md` · `academic-paper-translation-guide.md` |
| Plan template | `.agent/plan.md.tmpl` |

## Why this plan exists

The three verifier scripts (`structure_check.py`, `glossary_diff.py`, `score_R.py`) are
intentionally shipped as contract stubs because each requires host-specific infrastructure
(parser binding, tokenizer/aligner, numeric backend). The translation skill is fail-closed
by design: a missing verification signal is a blocker, not a warning. This is correct for a
faithfulness-first pipeline. The problem is that no runtime implementations have been
provided, so every run escalates all sections.

This plan closes that gap in eight phases. Each phase begins with a harness entry gate and
ends with a harness exit gate to enforce monotonic quality.

---

## Harness Entry and Exit Gate Template

Every phase below follows this governance wrapper. Commands are run from the repo root.

### Entry gate (start of every phase)

```bash
# 1. Verify no drift was introduced since the previous phase.
local-agent-harness check --repo .
# Exit code 1 → fix drift before touching any code.
# Exit code 2 → relaxed constraint detected; stop, ask.

# 2. Confirm the readiness score did not regress.
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
# Exit code 2 → score dropped on an axis; investigate before proceeding.
```

### Exit gate (end of every phase)

```bash
# 1. Manifest regression + redaction smoke.
local-agent-harness validate --repo .

# 2. Update the readiness baseline for the next phase.
local-agent-harness report --repo . --out .agent/eval/readiness.md

# 3. Monotonicity guard for the next phase entry.
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

---

## Phase 0 — Governance Baseline (1 day)

**Goal.** Lock the harness baseline, resolve AGENTS.md placeholders, and produce a
readiness.md with a machine block. This is the foundation every subsequent phase
relies on.

### 0.1 — Install and confirm CLI

```bash
# If not already installed:
pipx install local-agent-harness

# Confirm version and availability:
local-agent-harness --version
```

### 0.2 — Assess current state

```bash
local-agent-harness assess --repo . --json
# Current known output: stage=S3, total=15/25
# Low axes: security=1, documentation=1
# Note: existing .agent/eval/readiness.md has no machine block → must regenerate.
```

### 0.3 — Check for drift

```bash
local-agent-harness check --repo .
# Expected: "no drift detected" (verified 2026-05-06).
# If drift is found, run refresh before any code work:
local-agent-harness refresh --repo .          # plan only — shows what would change
local-agent-harness refresh --repo . --apply  # apply after reviewing diff
```

### 0.4 — Fill AGENTS.md placeholders

AGENTS.md currently has unfilled template slots in the **Runtime** and **Cost and Context
Policy** tables. Fill them with the actual values for this project (Copilot CLI, S3,
accept-edits mode, etc.).

After editing:

```bash
local-agent-harness check --repo .      # must still exit 0
local-agent-harness validate --repo .   # manifest regression must pass
```

### 0.5 — Regenerate readiness baseline with machine block

```bash
local-agent-harness report --repo . --out .agent/eval/readiness.md
```

Commit `.agent/eval/readiness.md`. All subsequent phases gate on this file.

### 0.6 — Create a session plan for this implementation effort

Copy `.agent/plan.md.tmpl` to `.agent/plan.md` and fill it in:

```bash
cp .agent/plan.md.tmpl .agent/plan.md
# Edit: task-slug = translation-runtime-implementation
#        stage = S3, linked issue = n/a (or GitHub issue number)
#        proposed steps = Phases 1–8 from this document
```

### 0.7 — Write one baseline ADR in `docs/`

Document three decisions that all subsequent phases must inherit:

1. Fail-closed is the production default; a `--diagnostic` flag may relax it locally.
2. Verifier scripts receive implementations via provider interfaces, not direct patching.
3. Runtime provider configuration lives in `job.json` / plugin profile, not in code.

### Phase 0 acceptance

- `local-agent-harness check --repo .` exits 0.
- `local-agent-harness validate --repo .` passes.
- `.agent/eval/readiness.md` has a parseable machine block.
- `local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md` exits 0.
- AGENTS.md has no unfilled `<placeholder>` values.
- `.agent/plan.md` exists and is populated.

---

## Phase 1 — Provider Interfaces (2–3 days)

**Goal.** Introduce an explicit provider layer so the three stub scripts receive their
backends through typed interfaces rather than hard-coded logic. This makes each backend
independently testable and swappable.

### Entry gate

```bash
local-agent-harness check --repo .
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### 1.1 — Add `src/translation_orchestrator/core/providers.py`

Define abstract base classes and a registry:

- `StructureProvider` — `check(source_md, target_md, structure_map, controlled_non_translation, blocks) -> StructureCheckResult`
- `GlossaryProvider` — `diff(inputs: GlossaryDiffInputs) -> dict`
- `ScoringProvider` — `score(inputs: RInputs) -> dict`
- `SignalProvider` — `back_translate(text, source_lang, target_lang) -> str` and `nli_score(premise, hypothesis) -> float`
- `ProviderRegistry` — resolution by name; raises `ProviderUnavailableError` with capability reason if not bound.
- `CapabilityReport` — `available | unavailable | degraded` per provider, with reason string.

### 1.2 — Add `ProviderUnavailableError` to `src/translation_orchestrator/core/errors.py`

This replaces `NotImplementedError` as the signal for missing runtime bindings. It carries:
a provider name, a capability status, and an actionable `remediation` string.

### 1.3 — Update `__init__.py` exports

Export `ProviderRegistry`, `CapabilityReport`, `ProviderUnavailableError`.

### 1.4 — Write unit tests

`tests/unit/test_providers.py`:

- Provider registration and lookup by name.
- `ProviderUnavailableError` raised with correct fields when provider not bound.
- `CapabilityReport` serializes to dict with status and reason.
- Registry resolution is deterministic (same name → same instance).

### 1.5 — Run linter and type checker after implementation

```bash
uv run isort . && uv run black . && uv run ruff check . --fix
uv run mypy src/
uv run pytest tests/unit/test_providers.py -xvs
```

### Exit gate

```bash
local-agent-harness validate --repo .
local-agent-harness report --repo . --out .agent/eval/readiness.md
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

Update `.agent/plan.md` decisions log with provider design rationale.

### Phase 1 acceptance

- `local-agent-harness check --repo .` exits 0.
- All provider unit tests pass.
- `mypy src/` reports 0 errors.
- Readiness score does not regress.

---

## Phase 2 — Deterministic Script Implementations (4–6 days)

**Goal.** Replace the three `NotImplementedError` stubs with real, self-contained,
local-only implementations. No cloud model required. These become the default backends
registered in `ProviderRegistry`.

### Entry gate

```bash
local-agent-harness check --repo .
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### 2.1 — Implement `structure_check.py`

Replace `raise NotImplementedError(...)` with deterministic logic for:

- HC1 citation round-trip: regex/AST scan for `[Key]`, `\cite{...}`, author-year tokens.
- HC1 wiki-link round-trip: scan `[[doc]]`, `[[doc#anchor]]`, `[[doc|alias]]` — byte-identical.
- HC2 equation/figure integrity: LaTeX environments, `\ref{...}`, `\eqref{...}`.
- HC5 controlled-non-translation lint: scan target for any term in `controlled_non_translation`.
- HC6 polarity lint: negation-word count delta and contrastive-marker check.
- HC10 verbatim-block round-trip: SHA-256 comparison per policy from `blocks.json`.
- Numeral integrity: Arabic numeral equality inside masked spans.
- Mask leakage: regex scan for `{{MASK_*}}` in unmasked target.

Return `StructureCheckResult` with `"missing"` status when any required input is `None`,
never raise.

Register as `StructureProvider` with name `"local-deterministic"`.

### 2.2 — Implement `glossary_diff.py`

Replace `raise NotImplementedError(...)` with:

- Term scan over target: applied / skipped / preserved-english / conflicts-resolved.
- HC5 violation detection: controlled-non-translation items appearing translated in target.
- HC9 fragmentation: locked terms appearing with multiple distinct CN forms across sections.
- CP4 first-mention state machine: per-section / per-document scope tracking.
- Output conforms to the documented JSON schema in the file docstring.

Register as `GlossaryProvider` with name `"local-deterministic"`.

### 2.3 — Implement `score_R.py`

Replace `raise NotImplementedError(...)` with:

- Deterministic aggregation formula:
  `R(x) = 1 - Σ(w_i * accept_score_i) + λ_hc * I[any_HC] + λ_qe * (1 - QE_debiased)`
- `accept_score_i` mapping for `accept / revise / revise+HC / escalate`.
- Fail-closed rules: missing reviewer JSON → R = +inf. Missing verify stage → R = +inf.
- QE fallback: QE_debiased missing → use QE_raw + 0.05 degradation penalty.
- `is_accept(R, tau_R, hc_violations)` unchanged (already correct).

Register as `ScoringProvider` with name `"local-deterministic"`.

### 2.4 — Add `pyproject.toml` lint and type coverage for these files

Remove the `extend-exclude` entries that exempt the scripts from `ruff` and `mypy`. Fix
all lint and type errors that surface.

### 2.5 — Write script-level unit tests

`tests/unit/test_structure_check.py`, `test_glossary_diff.py`, `test_score_R.py`:

- Pass / fail / missing status for each HC check.
- Golden JSON outputs for representative academic and engineering segments (≥ 5 fixtures each).
- Fail-closed: missing required input always returns `"missing"`, never raises.
- `score_R`: R = +inf for missing reviewer JSON; degradation penalty applied on QE fallback.

```bash
uv run pytest tests/unit/test_structure_check.py tests/unit/test_glossary_diff.py \
    tests/unit/test_score_R.py -xvs
```

### 2.6 — Format and type-check

```bash
uv run isort . && uv run black . && uv run ruff check . --fix
uv run mypy src/
```

### Exit gate

```bash
local-agent-harness validate --repo .
local-agent-harness report --repo . --out .agent/eval/readiness.md
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### Phase 2 acceptance

- `local-agent-harness check --repo .` exits 0.
- All three scripts importable without error; `NotImplementedError` paths removed.
- `mypy src/` 0 errors (scripts no longer excluded).
- ≥ 20 unit tests pass across the three scripts.
- Readiness score does not regress; `documentation` axis should increase as golden
  fixtures are added.

---

## Phase 3 — Model-backed Signal Adapters (3–5 days)

**Goal.** Provide adapters for back-translation, hedge-aware NLI, and optional QE debias
so runs using a frontier model can activate the full verify-before-accept gate. These
adapters must respect data classification and the network policy default (deny).

### Entry gate

```bash
local-agent-harness check --repo .
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### 3.1 — Add `src/translation_orchestrator/core/signal_adapters.py`

Implement `SignalProvider` backends:

- `NullSignalAdapter` — returns `unavailable` for all signals; this is the default when
  no endpoint is configured.
- `LocalModelAdapter` — subprocess call to a configured local model binary or API at
  `localhost`. No external egress; safe for Green and Amber classification.
- `CloudSignalAdapter` — HTTP POST to configured endpoint; only activated when
  `classification=green` and network policy permits; requires explicit `endpoint_url`
  in job config.

### 3.2 — Adapter selection rules

Loaded from `job.json` → `signal_config` → `provider`:

- `"none"` → `NullSignalAdapter` (default; fail-closed behavior as today).
- `"local"` → `LocalModelAdapter` with configured binary/port.
- `"cloud"` → `CloudSignalAdapter`; blocked at adapter init if `classification != green`.

Classification gate in `CloudSignalAdapter.__init__` raises `ProviderUnavailableError`
with `remediation = "Use local provider for non-green data"` when rule violated.

### 3.3 — Add `schemas/signal_config.json` schema

Document the `signal_config` block accepted in `job.json`.

### 3.4 — Write integration tests with mock adapters

`tests/integration/test_signal_adapters.py`:

- `NullSignalAdapter` returns `"unavailable"` capability; downstream code treats section
  as escalated, not errored.
- `CloudSignalAdapter` raises `ProviderUnavailableError` for Amber/Red classification.
- Adapter selection from `job.json` config is deterministic.

```bash
uv run pytest tests/integration/test_signal_adapters.py -xvs
```

### 3.5 — Format and type-check

```bash
uv run isort . && uv run black . && uv run ruff check . --fix
uv run mypy src/
```

### Exit gate

```bash
local-agent-harness validate --repo .
local-agent-harness report --repo . --out .agent/eval/readiness.md
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### Phase 3 acceptance

- `local-agent-harness check --repo .` exits 0.
- Classification gate enforced: `CloudSignalAdapter` refuses Amber/Red without exception bypass.
- `NullSignalAdapter` path produces the same escalation behavior observed in the current run.
- `mypy src/` 0 errors.
- Readiness score does not regress.

---

## Phase 4 — Preflight Capability Gate (2 days)

**Goal.** Stop a run before section processing if required capabilities are missing. Replace
"all sections escalated at the end" with "job refused at start with a fix list".

### Entry gate

```bash
local-agent-harness check --repo .
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### 4.1 — Add `src/translation_orchestrator/core/preflight.py`

Implement `run_preflight(job: dict, registry: ProviderRegistry) -> PreflightReport`:

- Check deterministic providers present and importable.
- Check required signal providers match the job's `classification` and `signal_config`.
- Check `markdownlint-cli2` on PATH (required for Finalize).
- Check profile / plugin registry resolvable for the requested domain.
- Emit `PreflightReport` with `ok: bool`, `blockers: list[str]`, `warnings: list[str]`,
  and `remediation: dict[str, str]` (one suggestion per blocker).

Fail-closed rule: any blocker → `ok=False`; calling code must refuse to start the run.

### 4.2 — Add `translation-orchestrator preflight` CLI command

```
translation-orchestrator preflight --job runs/<job-id>/job.json
```

Exits 0 if `PreflightReport.ok` is True. Exits 1 and prints the blockers + remediation
map if not. Accepts `--json` for machine-readable output.

### 4.3 — Integrate into `translation-orchestrator run` (or orchestrator entry)

If the orchestrator entry point exists, call `run_preflight` before any section loop.
If the job has no orchestrator CLI yet (Phase 7 adds it), ensure `run_preflight` is
exported and documented so it can be called from the SKILL.md workflow description.

### 4.4 — Write unit and integration tests

`tests/unit/test_preflight.py`:

- All providers available → `ok=True`, empty blockers.
- Missing `markdownlint-cli2` → blocker with remediation `"npm install -g markdownlint-cli2"`.
- Missing scoring provider → blocker with remediation pointing to provider config docs.
- `--json` flag produces parseable output.

```bash
uv run pytest tests/unit/test_preflight.py -xvs
```

### 4.5 — Update SKILL.md workflow description

Add a "Preflight" step at the top of the default workflow section in
`src/translation_orchestrator/plugin_data/skills/translation-orchestrator/SKILL.md`:

> Before invoking Prepare or any section loop, run `translation-orchestrator preflight
> --job runs/{job_id}/job.json`. If the preflight exits non-zero, surface the blockers
> and remediation map to the user and stop.

After editing SKILL.md, re-validate:

```bash
local-agent-harness validate --repo .
# validate checks SKILL.md frontmatter; must still pass.
```

### Exit gate

```bash
local-agent-harness validate --repo .
local-agent-harness report --repo . --out .agent/eval/readiness.md
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### Phase 4 acceptance

- `local-agent-harness check --repo .` exits 0.
- `translation-orchestrator preflight` exits 1 with a fix list for the baseline test case.
- `local-agent-harness validate --repo .` passes (SKILL.md update did not break frontmatter).
- No regressions on earlier unit tests (`pytest tests/unit/ -x`).

---

## Phase 5 — Runtime Pipeline Wiring (3–4 days)

**Goal.** Wire providers into the orchestrator flow: Prepare → per-section verify-before-accept
→ Finalize re-check. Implement the drift-guard: lint changes cannot violate structure or
glossary checks post-lint.

### Entry gate

```bash
local-agent-harness check --repo .
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### 5.1 — Add `src/translation_orchestrator/core/pipeline.py`

Implement the pipeline coordinator:

- `run_section_gate(section_id, source_md, target_md, providers, blocks, glossaries, profile)`
  → calls structure_check, glossary_diff, score_R in sequence; returns `SectionGateResult`.
- `run_finalize_gate(target_md, providers, blocks, glossaries, profile)`
  → re-runs structure_check and glossary_diff post-lint; returns drift dict.
- Drift guard: if finalize gate result differs from pre-lint result on any previously
  passing check, return `drift=True`; caller must revert the lint diff.

### 5.2 — Add `SectionGateResult` dataclass

Fields: `section_id`, `accepted: bool`, `R: float`, `hc_violations: list[str]`,
`escalation_reason: str | None`, `provider_capabilities: dict`.

### 5.3 — Integrate with MCP server

The `run_mcp_server` in `mcp_server.py` should expose a `gate_section` tool that calls
`run_section_gate` via the MCP protocol. This allows SKILL.md to invoke the gate from
any host CLI without subprocess hacks.

### 5.4 — Add artifact consistency checks

`src/translation_orchestrator/core/artifacts.py` (new module):

- `check_run_artifacts(run_dir: Path) -> ArtifactReport` verifying all required files
  from `references/storage-layout.md` are present after a job.
- Used in Finalize and in integration tests.

### 5.5 — Write integration tests

`tests/integration/test_pipeline.py`:

- Full gate pass: well-formed source + target + glossary → `accepted=True`, `R ≤ tau`.
- HC violation → `accepted=False`, `hc_violations` non-empty.
- Finalize drift guard: inject a lint change that breaks a citation → `drift=True`.
- Artifact consistency check on a known run fixture directory.

```bash
uv run pytest tests/integration/test_pipeline.py -xvs
```

### 5.6 — Format and type-check

```bash
uv run isort . && uv run black . && uv run ruff check . --fix
uv run mypy src/
```

### Exit gate

```bash
local-agent-harness validate --repo .
local-agent-harness report --repo . --out .agent/eval/readiness.md
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### Phase 5 acceptance

- `local-agent-harness check --repo .` exits 0.
- Pipeline integration tests pass including drift-guard case.
- `mypy src/` 0 errors.
- Readiness score does not regress.

---

## Phase 6 — Evaluation Harness and Domain Calibration (4–7 days)

**Goal.** Create per-domain fixture sets, measure acceptance/escalation/HC-violation rates,
and calibrate `tau_R` and weights per domain rather than globally.

### Entry gate

```bash
local-agent-harness check --repo .
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### 6.1 — Create `eval-fixtures.jsonl` for academic, engineering, software-docs

Under `src/translation_orchestrator/plugin_data/skills/translation-orchestrator/references/`:

- `academic/eval-fixtures.jsonl`: ≥ 20 segments; must include abstract, method, result,
  limitation, equation narrative, table caption, citation-dense paragraph, conclusion,
  and ≥ 5 adversarial hedge/citation/polarity cases.
- `engineering/eval-fixtures.jsonl`: ≥ 15 segments; requirements, safety notes, units,
  SHALL/SHOULD modal cases.
- `software-docs/eval-fixtures.jsonl`: ≥ 15 segments; CLI commands, API refs, config keys,
  code-block boundary cases.

Each fixture: `{"section_id", "source_md", "reference_zh", "expected_gate": "accept|escalate",
"hc_expected": []}`.

### 6.2 — Add `translation-orchestrator eval` CLI command

```
translation-orchestrator eval --domain academic --fixtures <path>
```

Runs each fixture through `run_section_gate` and reports:
acceptance rate, escalation rate, HC-violation rate, mean R, and ATSR proxy.

### 6.3 — Calibrate `tau_R` and weights per domain

Run `eval` on the fixtures with default weights. Adjust per-domain profile TOML until
acceptance rate on non-adversarial fixtures is ≥ 85% and adversarial rejection rate is
≥ 90%.

Document threshold decisions and rationale in a baseline report at
`docs/eval-baseline-<date>.md`.

### 6.4 — Write fixture regression tests

`tests/integration/test_fixture_regression.py`:

- All fixtures in `academic/eval-fixtures.jsonl` produce the expected `gate` outcome.
- Run as part of the manifest regression suite.

### 6.5 — Add fixtures to `validate_assets`

Extend `core/assets.py` to verify each domain's `eval-fixtures.jsonl` is parseable JSONL
and contains the minimum required segment count.

After the change:

```bash
local-agent-harness validate --repo .
# validate internally calls validate_assets; must still pass.
```

### 6.6 — Update readiness baseline

After calibration and fixtures are committed:

```bash
local-agent-harness report --repo . --out .agent/eval/readiness.md
# documentation axis should now score higher due to eval fixtures + baseline report.
```

### Exit gate

```bash
local-agent-harness validate --repo .
local-agent-harness report --repo . --out .agent/eval/readiness.md
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### Phase 6 acceptance

- `local-agent-harness check --repo .` exits 0.
- Fixture regression tests pass for academic, engineering, software-docs.
- `translate-orchestrator eval --domain academic` reports ≥ 85% acceptance on
  non-adversarial fixtures.
- `documentation` axis in readiness score improves from 1 to ≥ 3.

---

## Phase 7 — CLI and Developer Experience (2–3 days)

**Goal.** Provide the commands needed to run, resume, and audit a translation job from the
CLI so the SKILL.md workflow is executable without hand-assembly.

### Entry gate

```bash
local-agent-harness check --repo .
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### 7.1 — Add `translation-orchestrator run` command

```
translation-orchestrator run --source <path> --domain <domain> \
    --target-lang zh-CN --job-id <id> [--diagnostic]
```

Flow: `preflight` → `prepare` (stub or real) → section loop via `run_section_gate` →
`finalize_gate`. The `--diagnostic` flag relaxes fail-closed to warn-and-continue, for
local debugging only. Diagnostic mode is never exposed in production profiles.

### 7.2 — Add `translation-orchestrator resume` command

```
translation-orchestrator resume --run-dir runs/<job-id>/
```

Reads `job.json` and `logs/pipeline.jsonl`; skips already-accepted sections.

### 7.3 — Add `translation-orchestrator audit` command

```
translation-orchestrator audit --run-dir runs/<job-id>/
```

Reads `document/audit.md` + `logs/pipeline.jsonl`; summarises acceptance/escalation
counts, first HC violation per section, and R scores.

### 7.4 — Update AGENTS.md runtime table and scope boundary

The CLI commands added in 7.1–7.3 must be listed in AGENTS.md's **Scope Boundary** →
Execute row (allowlisted commands). After editing:

```bash
local-agent-harness check --repo .
# If AGENTS.md changes trigger stale detection in a future harness version,
# run refresh to re-render and re-check.
local-agent-harness validate --repo .
```

### 7.5 — Add developer smoke-test

`tests/integration/test_cli_full.py` (extend existing or add):

- `translation-orchestrator preflight --job <fixture-job.json>` exits 0 with
  all-local providers available.
- `translation-orchestrator eval --domain academic` exits 0 for the bundled fixtures.

```bash
uv run pytest tests/integration/test_cli_full.py -xvs
```

### 7.6 — Add setup docs

`docs/local-setup.md`:
1. Install: `pipx install translation-orchestrator`.
2. Install harness: `pipx install local-agent-harness`.
3. Preflight: `translation-orchestrator preflight --job <job.json>`.
4. Run: `translation-orchestrator run --source <path> --domain academic`.
5. Resume: `translation-orchestrator resume --run-dir runs/<job-id>/`.

### Exit gate

```bash
local-agent-harness validate --repo .
local-agent-harness report --repo . --out .agent/eval/readiness.md
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### Phase 7 acceptance

- `local-agent-harness check --repo .` exits 0.
- `local-agent-harness validate --repo .` passes after AGENTS.md update.
- Smoke tests pass.
- `translation-orchestrator run` on a known fixture produces artifact structure matching
  `references/storage-layout.md`.

---

## Phase 8 — CI, Governance, and Release (2–3 days)

**Goal.** Extend CI to cover the new runtime path, close the two low-scoring readiness
axes (security, documentation), and tag the first milestone release.

### Entry gate

```bash
local-agent-harness check --repo .
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### 8.1 — Extend `verify.yml`

Add CI jobs:

- `provider-contract-tests`: `pytest tests/unit/test_providers.py tests/unit/test_preflight.py`
- `script-unit-tests`: `pytest tests/unit/test_structure_check.py tests/unit/test_glossary_diff.py tests/unit/test_score_R.py`
- `fixture-regression`: `pytest tests/integration/test_fixture_regression.py`
- `pipeline-integration`: `pytest tests/integration/test_pipeline.py`

### 8.2 — Uplift security axis

Install and configure in `.pre-commit-config.yaml` and `verify.yml`:

- `pip-audit` or `osv-scanner` for dependency vulnerability scanning.
- `semgrep` with the default Python ruleset for SAST.

After configuration, re-assess:

```bash
local-agent-harness assess --repo . --json
# security axis should move from 1 toward 4-5.
```

### 8.3 — Uplift documentation axis

The documentation axis scored 1 because no live e2e fixture jobs exist and the readiness
file lacked a machine block. After Phase 6 fixtures and Phase 7 docs:

```bash
local-agent-harness assess --repo . --json
# documentation axis should score ≥ 3.
```

### 8.4 — Run full harness refresh if stage advanced

If `assess` now reports S3+ with a total ≥ 20:

```bash
local-agent-harness refresh --repo .          # plan only; review diff
local-agent-harness refresh --repo . --apply  # apply after confirmation
local-agent-harness validate --repo .
```

### 8.5 — Update CHANGELOG.md

Document Phase 1–8 changes under an `[Unreleased]` section following Keep a Changelog
format.

### 8.6 — Tag the release

```bash
# Review full diff one more time:
local-agent-harness check --repo .
local-agent-harness validate --repo .
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md

# Bump version in pyproject.toml and __init__.py, update CHANGELOG.md,
# then tag:
git tag -a v0.2.0 -m "Phase 1-8: implement runtime verifiers and signal adapters"
```

### 8.7 — Final readiness baseline commit

```bash
local-agent-harness report --repo . --out .agent/eval/readiness.md
git add .agent/eval/readiness.md
git commit -m "chore: update readiness baseline after Phase 8"
```

### Exit gate

```bash
local-agent-harness validate --repo .
local-agent-harness report --repo . --out .agent/eval/readiness.md
local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md
```

### Phase 8 acceptance

- `local-agent-harness check --repo .` exits 0.
- `local-agent-harness validate --repo .` passes.
- All CI workflows green: `verify.yml`, `governance.yml`, manifest regression, fixture
  regression.
- `local-agent-harness assess --repo . --json` shows `security ≥ 3`, `documentation ≥ 3`,
  `total ≥ 20`.
- `local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md`
  exits 0 — no axis regressed from Phase 7 baseline.
- `CHANGELOG.md` updated; release tag exists.

---

## Execution Priority Summary

| Priority | Phases | Removes |
|---|---|---|
| Critical (do first) | 0 + 1 + 2 + 4 | Runtime `NotImplementedError`; "all sections escalated" surprise; governance baseline missing machine block |
| Important (do next) | 3 + 5 | Full verify-before-accept gate; pipeline wiring |
| Quality (then) | 6 | Threshold calibration; prevents wrong tau_R silently skipping adversarial cases |
| Release-ready | 7 + 8 | CLI usability; CI coverage; security uplift; milestone tag |

---

## Harness-Governance Summary (all phases)

| When | Command | Meaning |
|---|---|---|
| Start of every phase | `local-agent-harness check --repo .` | No governance drift since last phase |
| Start of every phase | `local-agent-harness report --repo . --check-no-regression .agent/eval/readiness.md` | Readiness has not regressed |
| After AGENTS.md / GROUNDING.md / overlay edits | `local-agent-harness validate --repo .` | Manifest regression + redaction smoke pass |
| After SKILL.md edits | `local-agent-harness validate --repo .` | SKILL.md frontmatter still valid |
| End of every phase | `local-agent-harness validate --repo .` | All checks pass before moving on |
| End of every phase | `local-agent-harness report --repo . --out .agent/eval/readiness.md` | Baseline updated for next phase entry |
| If drift detected | `local-agent-harness refresh --repo . [--apply]` | Repair stale artifacts; review diff first |
| Before release tag | Full sequence above | Monotonic quality gate before shipping |
