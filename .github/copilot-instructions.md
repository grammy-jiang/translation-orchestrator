# Copilot Instructions — translation-orchestrator

## Build, Test, and Lint

This project uses `uv` as the package manager. All commands should be prefixed with `uv run`.

```bash
# Install dependencies (dev)
uv sync

# Run all tests
uv run pytest tests/

# Run a single test file
uv run pytest tests/unit/test_pipeline_coverage.py

# Run a single test by name
uv run pytest tests/unit/test_scorer.py::test_name -v

# Run with coverage
uv run pytest tests/ --cov=src/translation_orchestrator --cov-report=term-missing

# Lint (auto-fix)
uv run ruff check . --fix

# Format
uv run isort . && uv run black .

# Type-check
uv run mypy src/

# Build package
uv run python -m build && uv run twine check dist/*
```

CI uses `verify.yml` (tests + lint + types) and `governance.yml` (security/policy). Both must be green before merging.

Pre-commit hooks run `ruff`, `gitleaks`, and standard file hygiene checks. Install with `pre-commit install`.

## Architecture

The package implements a **verify-before-accept gate** for a faithfulness-first English→Chinese translation pipeline. It operates on per-section granularity.

### Package layout

```
src/translation_orchestrator/
  cli/app.py          — Typer CLI (entry point: translation-orchestrator)
  core/
    providers.py      — Abstract interfaces + ProviderRegistry (authoritative types)
    pipeline.py       — run_section_gate() and run_finalize_gate()
    preflight.py      — PreflightReport: validates tools before the run starts
    scorer.py         — LocalDeterministicScoringProvider, R(x) formula, is_accept()
    structure_checker.py — LocalDeterministicStructureProvider (HC checks)
    glossary_differ.py   — LocalDeterministicGlossaryProvider
    signal_adapters.py   — NullSignalAdapter / LocalModelAdapter / CloudSignalAdapter
    artifacts.py      — Run directory layout (job.json, sections/, logs/)
    assets.py         — Plugin bundle / skill asset installation helpers
    errors.py         — ProviderUnavailableError (replaces NotImplementedError)
  plugin_data/        — Bundled skill/subagent Markdown + TOML profiles
  mcp_server.py       — MCP tool server (exposes pipeline as agent tool)
```

### Gate flow

1. **Preflight** — `run_preflight()` validates registered providers + system tools; refuses to start if any blocker is found.
2. **Section gate** — `run_section_gate()` calls structure check → glossary diff → R(x) scoring in order. Any `ProviderUnavailableError` triggers immediate fail-closed (`accepted=False`, `R=inf`).
3. **Finalize gate** — `run_finalize_gate()` detects drift introduced by `markdownlint-cli2 --fix`; reverts the lint change if a previously-passing check now fails.

### Provider pattern

All backend logic is injected via `ProviderRegistry`. Providers are abstract classes (`StructureProvider`, `GlossaryProvider`, `ScoringProvider`, `SignalProvider`). Concrete implementations register themselves by name before the pipeline runs:

```python
registry = ProviderRegistry()
registry.register_structure("local-deterministic", LocalDeterministicStructureProvider())
registry.register_glossary("local-deterministic", LocalDeterministicGlossaryProvider())
registry.register_scoring("local-deterministic", LocalDeterministicScoringProvider())
```

The pipeline always fetches by the name `"local-deterministic"`. Adding a new backend means registering it under the same name or extending the lookup key.

### R(x) scoring formula

```
R(x) = 1 − Σ(w_i × accept_score_i) + λ_hc × I[any_HC_violation] + λ_qe × (1 − QE_debiased)
```

- `accept_score_i`: `1.0` = accept, `0.5` = revise (no HC), `0.0` = revise (HC), `None` = escalate (fail-closed → R = +inf)
- Default `tau_R = 0.3`; a section is accepted iff `R ≤ tau_R AND hc_violations == []`

### Signal adapters

`NullSignalAdapter` is the production default — it is not a bug. It preserves fail-closed behaviour when no model endpoint is configured. `CloudSignalAdapter` is gated by `classification == "green"` (HC6 enforcement).

### Domain profiles

Domain-specific thresholds (`tau_R`, weights) and glossary rules are stored in TOML profiles under `src/translation_orchestrator/plugin_data/skills/translation-orchestrator/`. The profile is read from `job.json`'s `signal_config` block at runtime (not from code constants or environment variables).

## Key Conventions

- **Fail-closed everywhere.** Missing signal or an unregistered provider → `accepted=False`, never silent acceptance. The `--diagnostic` flag relaxes this for local debugging only; it must never appear in production or CI configs.
- **`ProviderUnavailableError` instead of `NotImplementedError`.** This is the sentinel for missing runtime bindings.
- **Shared types live in `providers.py`.** `StructureCheckResult`, `RInputs`, `GlossaryDiffInputs` are defined there. Scripts under `plugin_data/…/scripts/` import from this module — do not duplicate type definitions.
- **Ruff line length is 100**, not the default 88. `mypy` runs in `strict` mode.
- **Branch naming:** `agent/<task-slug>`. Conventional Commits message style.
- **Edit scope:** agents (including Copilot) may only edit `src/`, `tests/`, `docs/`, and `.agent/plan.md`. Deletions require explicit human approval.
- **`runs/*/document/`** is Amber-classified translated output. Never include its contents in prompts or logs. `runs/*/.env` and API key files are Red.
- **PR evidence required:** every agent-authored PR must link the session log under `.agent/logs/`, the `plan.md` at submit time, and `verify.yml` output.
