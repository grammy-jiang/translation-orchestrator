# Local Setup Guide

## Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) package manager
- [markdownlint-cli2](https://github.com/DavidAnson/markdownlint-cli2) (for preflight checks)

## Installation

Install the translation orchestrator:

```bash
pipx install translation-orchestrator
```

Install the local-agent harness (for repository health checks):

```bash
pipx install local-agent-harness
```

## Verify Installation

```bash
translation-orchestrator --version
translation-orchestrator domains
```

## Run Preflight Checks

Preflight validates that all required tools are available before starting a
translation run:

```bash
translation-orchestrator preflight --job runs/<job-id>/job.json
```

If any tool is missing the command exits 1 and lists remediation steps.

## Running a Translation

### Full run (source + translation pair)

Provide a source Markdown document and its translation to run the
verify-before-accept pipeline:

```bash
translation-orchestrator run \
  --source docs/paper.md \
  --target docs/paper_zh.md \
  --domain academic \
  --job-id my-run-001
```

The run directory is created under `runs/my-run-001/` with the following layout:

```
runs/my-run-001/
├── job.json                   # job metadata
├── prepare/
│   └── sections.json          # section list
├── sections/
│   ├── sec-001/state.json     # per-section gate result
│   └── ...
├── logs/
│   └── pipeline.jsonl         # event log (one JSON line per event)
└── document/
    └── audit.md               # human-readable audit report
```

### Stub mode (source only)

Omit `--target` to run in stub mode (useful for infrastructure testing):

```bash
translation-orchestrator run \
  --source docs/paper.md \
  --domain academic \
  --job-id stub-run
```

### Diagnostic mode

Use `--diagnostic` to warn-and-continue instead of failing on preflight errors
(useful for local debugging; never use in production):

```bash
translation-orchestrator run \
  --source docs/paper.md \
  --domain academic \
  --job-id debug-run \
  --diagnostic
```

### Custom acceptance threshold

Change the R-score acceptance threshold with `--tau-r` (default `0.3`):

```bash
translation-orchestrator run \
  --source docs/paper.md \
  --domain academic \
  --job-id strict-run \
  --tau-r 0.1
```

### JSON output

Add `--json` to get machine-readable output:

```bash
translation-orchestrator run \
  --source docs/paper.md \
  --domain academic \
  --job-id json-run \
  --json
```

## Resuming a Run

Re-run gate checks for sections that were escalated (not accepted) in a
previous run:

```bash
translation-orchestrator resume --run-dir runs/my-run-001/
```

Accepted sections are skipped automatically.

## Auditing a Run

View acceptance statistics and escalation details for a completed run:

```bash
translation-orchestrator audit --run-dir runs/my-run-001/
```

Example output:

```
Job ID:           my-run-001
Total sections:   4
Accepted:         3
Escalated:        1
Acceptance rate:  75.0 %
Mean R:           0.18
First HC violations:
  sec-003: HC-hc1_citation
```

## Evaluating Domains

List available translation domain plugins:

```bash
translation-orchestrator domains
```

Validate a domain plugin configuration:

```bash
translation-orchestrator validate --domain academic
```

## MCP Server

Expose the orchestrator as an MCP tool server for agent sessions:

```bash
translation-orchestrator mcp config
```

## Development

Clone the repository and install dependencies:

```bash
git clone https://github.com/<org>/translation-orchestrator.git
cd translation-orchestrator
uv sync
```

Run tests:

```bash
uv run pytest tests/ --cov=src/translation_orchestrator --cov-report=term-missing
```

Run linter and formatter:

```bash
uv run isort . && uv run black .
uv run ruff check . --fix
```

Run type checker:

```bash
uv run mypy src/
```
