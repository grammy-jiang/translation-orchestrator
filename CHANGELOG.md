# Changelog

## [Unreleased]

## 0.2.0

### Added

- **Phase 1**: `core/providers.py` — Abstract base classes for `BackTranslationProvider`, `NLIProvider`, `StructureProvider`, `GlossaryProvider`; `core/errors.py` with `ProviderError`.
- **Phase 2**: Deterministic implementations replacing `NotImplementedError` stubs — `core/structure_checker.py`, `core/glossary_differ.py`, `core/scorer.py`.
- **Phase 3**: `core/signal_adapters.py` — `NullSignalAdapter` (secure default, fail-closed), `CloudSignalAdapter` (stub), `LocalSignalAdapter` (stub); runtime adapter selection via `job.json::signal_config`.
- **Phase 4**: `core/preflight.py` — capability gate checking all required tools (markdownlint-cli2, python3, uv, pandoc, wkhtmltopdf); `translation-orchestrator preflight` CLI command.
- **Phase 5**: `core/pipeline.py` — `run_section_gate()` and `run_finalize_gate()` wiring preflight → structure check → R-score → HC gate → accept/escalate; `core/artifacts.py` — `check_run_artifacts()` drift detection; `gate_section` MCP tool.
- **Phase 6**: Eval fixtures (academic 25, engineering 15, software-docs 15 entries in `plugin_data/`); `translation-orchestrator eval` CLI command; calibration baseline `docs/eval-baseline-2026-05-06.md`; 60 fixture regression tests.
- **Phase 7**: `run`, `resume`, `audit` CLI commands; `docs/local-setup.md`; `.agent/policies/commands.allowlist`.
- **Phase 8**: `verify.yml` split into `test` and `security` jobs; `pip-audit` dependency scan; semgrep SAST; `--cov-fail-under=90` coverage gate.

### Changed

- `cli/app.py`: added `run`, `resume`, `audit` commands; `--diagnostic/--no-diagnostic` flag for warn-and-continue mode.
- `verify.yml`: `pytest` → `pytest --cov ... --cov-fail-under=90`; new `security` job with pip-audit and semgrep.

## 0.1.0

- Initial package for the translation-orchestrator skill and translation subagents.
- Adds setup, validation, domain listing, MCP config, and Copilot-style plugin bundle commands.
