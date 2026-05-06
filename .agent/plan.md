# Session Plan — `translation-runtime-implementation`

> Ephemeral but auditable. Update before edits and at every decision.

## Inputs
- Task statement: Implement Phases 0–8 of `docs/implementation-plan.md` to make the translation pipeline work end-to-end (resolve the three `NotImplementedError` stubs; add provider interfaces, preflight gate, signal adapters, pipeline wiring, eval harness, CLI commands, and CI uplift).
- Linked issue / PR: n/a
- Maturity stage at session start: S3 (score 15/25)

## Non-goals
- Changes to the SKILL.md agent protocol (only add preflight step annotation)
- Modifications to existing passing tests without explicit approval
- Cloud model integration beyond adapter stub (real endpoints not wired in Phase 3)
- Changes to GROUNDING.md beyond CP stub fill (done in Phase 0)

## Allowed scope
- Files: `src/`, `tests/`, `docs/`, `.agent/plan.md`, `AGENTS.md`, `GROUNDING.md`
- Commands: `uv run pytest`, `uv run isort`, `uv run black`, `uv run ruff check`, `uv run mypy`, `local-agent-harness check`, `local-agent-harness validate`, `local-agent-harness report`, `local-agent-harness assess`
- Network: denied (NullSignalAdapter default; CloudSignalAdapter only in Phase 3 adapter tests with mock server)

## Proposed steps
1. Phase 0 — Governance baseline (AGENTS.md, GROUNDING.md, readiness.md machine block, plan.md, ADR)
2. Phase 1 — Provider interfaces (`providers.py`, `errors.py`, unit tests)
3. Phase 2 — Implement three stub scripts (`structure_check.py`, `glossary_diff.py`, `score_R.py`, remove pyproject.toml exclusions, unit tests)
4. Phase 3 — Signal adapters (`signal_adapters.py`, `signal_config.json` schema, integration tests)
5. Phase 4 — Preflight gate (`preflight.py`, `translation-orchestrator preflight` CLI, SKILL.md update, unit tests)
6. Phase 5 — Pipeline wiring (`pipeline.py`, `artifacts.py`, MCP `gate_section` tool, integration tests)
7. Phase 6 — Eval harness (eval fixtures, `translation-orchestrator eval` CLI, domain calibration, fixture regression tests)
8. Phase 7 — CLI UX (`run`, `resume`, `audit` commands, `local-setup.md`, AGENTS.md Execute scope update)
9. Phase 8 — CI, governance uplift, release (verify.yml jobs, pip-audit/semgrep, CHANGELOG.md, v0.2.0 tag)

## DryRUN predictions
- Files to touch: ~25 new files across `src/translation_orchestrator/core/`, `tests/unit/`, `tests/integration/`, `docs/`, `.github/workflows/`
- Tests to run: `uv run pytest tests/unit/ tests/integration/ -x`
- Expected diff size: large (Phases 1–8 combined)
- Expected risk: medium — stub replacements are additive; removing pyproject.toml exclusions in Phase 2 may surface new mypy/ruff errors that require fixes.

## Verification
- [ ] Lint (`uv run isort . && uv run black . && uv run ruff check . --fix`)
- [ ] Tests (`uv run pytest tests/ -x`)
- [ ] Secrets scan (gitleaks pre-commit)
- [ ] SAST / deps (pip-audit, semgrep — Phase 8)
- [ ] Maintainability gate (`uv run mypy src/`)
- [ ] Manifest regression (`local-agent-harness validate --repo .`)

## Decisions log
- 2026-05-06 — Fail-closed is the production default; a `--diagnostic` flag may relax it for local debugging only. Rationale: faithfulness-first; silent pass on missing signal = potential wrong claims published.
- 2026-05-06 — Provider interfaces introduced via abstract base classes in `core/providers.py`; stub scripts bind to registered providers at runtime rather than importing backends directly. Rationale: backends are host-specific; this makes each independently testable.
- 2026-05-06 — Runtime configuration lives in `job.json` / plugin profile TOML, not in code constants. Rationale: different jobs may use different providers; config-in-code prevents per-job customisation.
- 2026-05-06 — `NullSignalAdapter` is the default provider for back-translation and NLI; this preserves the current fail-closed escalation behaviour until a real adapter is configured. Rationale: secure default; no silent upgrade of behaviour.
- 2026-05-06 — Phase 4 complete: `core/preflight.py`, `preflight` CLI command, SKILL.md update (step 4 added), 17 unit tests, 141 total passing. Exit gate PASSED.
- 2026-05-06 — Phase 5 complete: `core/pipeline.py` (run_section_gate + run_finalize_gate), `core/artifacts.py` (check_run_artifacts), MCP `gate_section` tool wired, `core/__init__.py` updated, 17 integration pipeline tests, 158 total passing. `_STRUCT_FIELDS` tuple drives drift detection; `StructureProvider.check()` takes 4 positional args. Exit gate PASSED.
- 2026-05-06 — Phase 6 complete: 3 eval-fixtures.jsonl files (academic 25, engineering 15, software-docs 15 entries), `translation-orchestrator eval` CLI command, calibration baseline `docs/eval-baseline-2026-05-06.md` (academic 96%, engineering 100%, software-docs 93.3% non-adversarial acceptance ≥ 85% target; tau_R=0.30 confirmed), 60 fixture regression tests in `tests/integration/test_fixture_regression.py`, `validate_assets()` extended to verify fixture JSONL structure and minimum counts. Fixed fixtures acad-009 and sw-009 expected_gate to "escalate" (HC-6 contrastive marker: "while"/"instead" in source, no ZH equivalent in target). 218 total tests passing. Exit gate PASSED.
- 2026-05-06 — Phase 7 complete: `run`, `resume`, `audit` CLI commands in `cli/app.py` (~380 lines added), `_split_sections()` and `_write_audit_md()` helpers, `docs/local-setup.md` created, `.agent/policies/commands.allowlist` created with 20 allowed commands (including new run/resume/audit). 26 new integration tests added to `test_cli_full.py` (TestRun 9, TestResume 9, TestAudit 8). Fixed `is_flag=True` deprecation → `--diagnostic/--no-diagnostic`. 416 total tests passing, 98% total coverage, 95% cli/app.py. Exit gate: validate PASS, no regression. ruff clean, mypy clean.
- 2026-05-06 — Phase 8 complete: `verify.yml` split into `test` (matrix 3.11/3.12/3.13, `--cov-fail-under=90` coverage gate) and `security` (pip-audit + semgrep) jobs. `CHANGELOG.md` updated with 0.2.0 entries for all phases. Version bumped `pyproject.toml` 0.1.0 → 0.2.0. 416 tests, 98% coverage. Exit gate: validate PASS, no regression. Phases 0–8 complete.
