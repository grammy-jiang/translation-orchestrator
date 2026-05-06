"""Typer entry point for translation-orchestrator package tooling."""

from __future__ import annotations

import datetime
import json
import math
import re
from pathlib import Path
from typing import Any

import typer

from translation_orchestrator import __version__
from translation_orchestrator.core.assets import (
    build_plugin_bundle,
    install_to_directories,
    install_to_project,
    list_domains,
    render_mcp_json,
    validate_assets,
)
from translation_orchestrator.core.glossary_differ import (
    LocalDeterministicGlossaryProvider,
)
from translation_orchestrator.core.pipeline import run_finalize_gate, run_section_gate
from translation_orchestrator.core.preflight import run_preflight
from translation_orchestrator.core.providers import ProviderRegistry
from translation_orchestrator.core.scorer import LocalDeterministicScoringProvider
from translation_orchestrator.core.structure_checker import (
    LocalDeterministicStructureProvider,
)
from translation_orchestrator.mcp_server import run_mcp_server

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Package tools for the translation-orchestrator skill and subagents.",
)

mcp_app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Run or configure the translation-orchestrator MCP server.",
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"translation-orchestrator {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Show version and exit.",
        callback=_version_callback,
        is_eager=True,
    ),
) -> None:
    """Package tools for the translation-orchestrator skill and subagents."""


@app.command()
def domains(
    json_output: bool = typer.Option(False, "--json", help="Emit JSON.")
) -> None:
    """List bundled domain plugins."""

    domains_list = list_domains()
    if json_output:
        typer.echo(json.dumps({"domains": domains_list}, indent=2))
        return
    for domain in domains_list:
        typer.echo(domain)


@app.command()
def validate(
    json_output: bool = typer.Option(False, "--json", help="Emit JSON.")
) -> None:
    """Validate bundled skill, schema, registry, and config assets."""

    result = validate_assets()
    payload = {"ok": True, "checked_files": list(result.checked_files)}
    if json_output:
        typer.echo(json.dumps(payload, indent=2))
        return
    typer.echo(f"Validated {len(result.checked_files)} bundled files.")


@app.command()
def setup(
    project_root: Path | None = typer.Option(
        None,
        "--project-root",
        "-p",
        help="Install into PROJECT_ROOT/.github/skills and PROJECT_ROOT/.github/agents.",
    ),
    skill_dir: Path | None = typer.Option(
        None,
        "--skill-dir",
        help="Explicit parent directory for installing the skill folder.",
    ),
    agents_dir: Path | None = typer.Option(
        None,
        "--agents-dir",
        help="Explicit directory for installing translation-*.agent.md files.",
    ),
) -> None:
    """Install the bundled skill and subagents."""

    if project_root is not None and (skill_dir is not None or agents_dir is not None):
        raise typer.BadParameter(
            "Use either --project-root or --skill-dir/--agents-dir."
        )
    if project_root is not None:
        installed_skill, installed_agents = install_to_project(project_root)
    else:
        if skill_dir is None or agents_dir is None:
            raise typer.BadParameter(
                "Provide --project-root or both --skill-dir and --agents-dir."
            )
        installed_skill, installed_agents = install_to_directories(
            skill_dir, agents_dir
        )
    typer.echo(f"Installed skill: {installed_skill}")
    typer.echo(f"Installed agents: {installed_agents}")


@app.command("build-plugin")
def build_plugin(
    output: Path = typer.Option(
        Path("dist/copilot-plugin-translation-orchestrator"),
        "--output",
        "-o",
        help="Output directory for the Copilot-style plugin bundle.",
    ),
) -> None:
    """Build a Copilot-style direct plugin bundle."""

    bundle = build_plugin_bundle(output)
    typer.echo(f"Built plugin bundle: {bundle}")


@mcp_app.command("config")
def mcp_config() -> None:
    """Print an MCP client configuration snippet."""

    typer.echo(render_mcp_json())


@mcp_app.command("serve")
def mcp_serve() -> None:
    """Run the lightweight MCP server over stdio."""

    run_mcp_server()


@app.command()
def preflight(
    job_path: Path = typer.Option(
        ...,
        "--job",
        "-j",
        help="Path to the job.json file for this run.",
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON."),
) -> None:
    """Validate all provider capabilities before starting a translation run.

    Exits 0 when all required providers are available.  Exits 1 and prints
    blockers + remediation hints when any capability is missing.
    """
    if not job_path.exists():
        typer.echo(f"Error: job file not found: {job_path}", err=True)
        raise typer.Exit(1)

    try:
        job = json.loads(job_path.read_text())
    except (json.JSONDecodeError, OSError) as exc:
        typer.echo(f"Error: cannot parse job.json: {exc}", err=True)
        raise typer.Exit(1) from exc

    # Build a registry populated with the default deterministic providers.
    registry = ProviderRegistry()
    registry.register_structure(
        "local-deterministic", LocalDeterministicStructureProvider()
    )
    registry.register_glossary(
        "local-deterministic", LocalDeterministicGlossaryProvider()
    )
    registry.register_scoring(
        "local-deterministic", LocalDeterministicScoringProvider()
    )

    report = run_preflight(job, registry)

    if json_output:
        typer.echo(json.dumps(report.to_dict(), indent=2))
    else:
        status = "OK" if report.ok else "FAIL"
        typer.echo(f"Preflight: {status}")
        for blocker in report.blockers:
            fix = report.remediation.get(blocker, "")
            typer.echo(f"  [BLOCKER] {blocker}")
            if fix:
                typer.echo(f"            Fix: {fix}")
        for warning in report.warnings:
            typer.echo(f"  [WARNING] {warning}")

    if not report.ok:
        raise typer.Exit(1)


def _default_fixtures_path(domain: str) -> Path:
    """Return the bundled eval-fixtures path for the given domain."""
    from importlib import resources

    traversable = (
        resources.files("translation_orchestrator.plugin_data")
        / "skills"
        / "translation-orchestrator"
        / "references"
        / domain
        / "eval-fixtures.jsonl"
    )
    # In dev/editable installs the traversable is a real filesystem path.
    return Path(str(traversable))


def _build_default_registry() -> ProviderRegistry:
    registry = ProviderRegistry()
    registry.register_structure(
        "local-deterministic", LocalDeterministicStructureProvider()
    )
    registry.register_glossary(
        "local-deterministic", LocalDeterministicGlossaryProvider()
    )
    registry.register_scoring(
        "local-deterministic", LocalDeterministicScoringProvider()
    )
    return registry


@app.command()
def eval(  # noqa: A001
    domain: str = typer.Option(
        ...,
        "--domain",
        "-d",
        help="Domain name (academic, engineering, software-docs, or custom).",
    ),
    fixtures: Path | None = typer.Option(
        None,
        "--fixtures",
        "-f",
        help="Path to eval-fixtures.jsonl. Defaults to the bundled fixtures for --domain.",
    ),
    tau_r: float = typer.Option(
        0.3,
        "--tau-r",
        help="Acceptance threshold R for the section gate.",
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON."),
) -> None:
    """Run bundled evaluation fixtures through the section gate and report rates.

    Outputs acceptance rate, escalation rate, HC-violation rate, mean R,
    and an ATSR (Adversarial True-Escalation Rate) proxy.
    """
    fixtures_path = fixtures if fixtures is not None else _default_fixtures_path(domain)
    if not fixtures_path.exists():
        typer.echo(f"Error: fixtures file not found: {fixtures_path}", err=True)
        raise typer.Exit(1)

    try:
        lines = [ln for ln in fixtures_path.read_text().splitlines() if ln.strip()]
        fixture_list = [json.loads(ln) for ln in lines]
    except (json.JSONDecodeError, OSError) as exc:
        typer.echo(f"Error: cannot parse fixtures: {exc}", err=True)
        raise typer.Exit(1) from exc

    if not fixture_list:
        typer.echo("Error: fixtures file is empty.", err=True)
        raise typer.Exit(1)

    registry = _build_default_registry()

    total = len(fixture_list)
    accepted_count = 0
    escalated_count = 0
    hc_violation_count = 0
    r_values: list[float] = []
    adv_total = 0
    adv_escalated = 0
    results: list[dict[str, object]] = []

    for fixture in fixture_list:
        section_id: str = fixture["section_id"]
        source_md: str = fixture.get("source_md", "")
        target_md: str = fixture.get("reference_zh", "")
        is_adversarial = section_id.startswith("adv-")

        gate_result = run_section_gate(
            section_id=section_id,
            source_md=source_md,
            target_md=target_md,
            providers=registry,
            blocks={},
            glossaries={},
            profile="",
            tau_R=tau_r,
        )

        r_val = gate_result.R
        if not math.isinf(r_val):
            r_values.append(r_val)

        if gate_result.accepted:
            accepted_count += 1
        else:
            escalated_count += 1
            if gate_result.hc_violations:
                hc_violation_count += 1

        if is_adversarial:
            adv_total += 1
            if not gate_result.accepted:
                adv_escalated += 1

        results.append(
            {
                "section_id": section_id,
                "accepted": gate_result.accepted,
                "R": r_val,
                "hc_violations": gate_result.hc_violations,
                "escalation_reason": gate_result.escalation_reason,
                "expected_gate": fixture.get("expected_gate", ""),
            }
        )

    acceptance_rate = accepted_count / total
    escalation_rate = escalated_count / total
    hc_violation_rate = hc_violation_count / total
    mean_r = sum(r_values) / len(r_values) if r_values else float("inf")
    atsr = adv_escalated / adv_total if adv_total > 0 else None

    summary: dict[str, object] = {
        "domain": domain,
        "fixtures_path": str(fixtures_path),
        "total": total,
        "accepted": accepted_count,
        "escalated": escalated_count,
        "acceptance_rate": round(acceptance_rate, 4),
        "escalation_rate": round(escalation_rate, 4),
        "hc_violation_rate": round(hc_violation_rate, 4),
        "mean_R": round(mean_r, 4) if not math.isinf(mean_r) else "inf",
        "atsr_proxy": round(atsr, 4) if atsr is not None else None,
        "tau_R": tau_r,
    }

    if json_output:
        typer.echo(json.dumps({"summary": summary, "results": results}, indent=2))
        return

    typer.echo(f"Eval domain:         {domain}")
    typer.echo(f"Fixtures:            {fixtures_path}")
    typer.echo(f"Total fixtures:      {total}")
    typer.echo(f"Accepted:            {accepted_count}  ({acceptance_rate:.1%})")
    typer.echo(f"Escalated:           {escalated_count}  ({escalation_rate:.1%})")
    typer.echo(f"HC violations:       {hc_violation_count}  ({hc_violation_rate:.1%})")
    mean_r_str = f"{mean_r:.4f}" if not math.isinf(mean_r) else "inf"
    typer.echo(f"Mean R:              {mean_r_str}")
    if atsr is not None:
        typer.echo(f"ATSR proxy:          {atsr:.1%}  ({adv_escalated}/{adv_total} adversarial)")
    typer.echo(f"tau_R threshold:     {tau_r}")


app.add_typer(mcp_app, name="mcp")


# ---------------------------------------------------------------------------
# Phase-7 helpers
# ---------------------------------------------------------------------------


def _split_sections(text: str) -> list[tuple[str, str]]:
    """Split *text* into ``(section_id, content)`` pairs on H1/H2 headings."""
    parts: list[list[str]] = []
    current: list[str] = []
    for line in text.splitlines(keepends=True):
        if re.match(r"^#{1,2} ", line) and current:
            parts.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        parts.append(current)
    if not parts:
        return [("sec-001", text)]
    return [(f"sec-{i + 1:03d}", "".join(lines)) for i, lines in enumerate(parts)]


def _write_audit_md(
    audit_file: Path,
    job_id: str,
    section_events: list[dict[str, Any]],
) -> None:
    """Write a human-readable ``audit.md`` for the run."""
    audit_file.parent.mkdir(parents=True, exist_ok=True)
    accepted_count = sum(1 for e in section_events if e.get("accepted"))
    escalated_count = len(section_events) - accepted_count
    lines = [
        f"# Translation Audit \u2014 {job_id}",
        "",
        f"- Total sections: {len(section_events)}",
        f"- Accepted: {accepted_count}",
        f"- Escalated: {escalated_count}",
        "",
    ]
    for e in section_events:
        if not e.get("accepted"):
            lines += [
                f"## Section `{e['section_id']}`",
                f"- R: {e.get('R', 'n/a')}",
            ]
            hc = e.get("hc_violations") or []
            if hc:
                lines.append(f"- HC violations: {', '.join(str(v) for v in hc)}")
            if e.get("escalation_reason"):
                lines.append(f"- Escalation: {e['escalation_reason']}")
            lines.append("")
    audit_file.write_text("\n".join(lines))


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------


@app.command()
def run(
    source: Path = typer.Option(..., "--source", "-s", help="Source markdown file."),
    domain: str = typer.Option(..., "--domain", "-d", help="Translation domain."),
    job_id: str = typer.Option(..., "--job-id", help="Unique job identifier."),
    target_lang: str = typer.Option("zh-CN", "--target-lang", help="Target language."),
    target: Path | None = typer.Option(
        None, "--target", "-t", help="Translated markdown (optional; stub mode if omitted)."
    ),
    run_base: Path = typer.Option(Path("runs"), "--run-base", help="Parent dir for runs/."),
    tau_r: float = typer.Option(0.3, "--tau-r", help="Acceptance threshold R."),
    diagnostic: bool = typer.Option(
        False,
        "--diagnostic/--no-diagnostic",
        help="Warn-and-continue instead of fail-closed.",
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON summary."),
) -> None:
    """Create a run directory and execute the verify-before-accept pipeline.

    Flow: preflight \u2192 prepare (stub) \u2192 section loop \u2192 finalize_gate.
    Use ``--diagnostic`` for local debugging only; never in production.
    """
    if not source.exists():
        typer.echo(f"Error: source file not found: {source}", err=True)
        raise typer.Exit(1)
    if target is not None and not target.exists():
        typer.echo(f"Error: target file not found: {target}", err=True)
        raise typer.Exit(1)

    now = datetime.datetime.now(tz=datetime.UTC).isoformat()
    job: dict[str, Any] = {
        "job_id": job_id,
        "source_path": str(source),
        "target_language": target_lang,
        "profile": domain,
        "classification": "green",
        "created_at": now,
        "signal_config": {"provider": "none"},
    }

    run_dir: Path = run_base / job_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "job.json").write_text(json.dumps(job, indent=2))

    registry = _build_default_registry()
    pf_report = run_preflight(job, registry)
    if not pf_report.ok:
        msg = f"Preflight FAILED: {', '.join(pf_report.blockers)}"
        if not diagnostic:
            typer.echo(f"Error: {msg}", err=True)
            raise typer.Exit(1)
        typer.echo(f"Warning: {msg} (diagnostic mode, continuing)", err=True)

    source_sections = _split_sections(source.read_text())
    target_sections = _split_sections(target.read_text()) if target is not None else []

    prepare_dir = run_dir / "prepare"
    prepare_dir.mkdir(parents=True, exist_ok=True)

    sections_data: list[dict[str, Any]] = []
    log_entries: list[dict[str, Any]] = []

    for i, (sec_id, src_md) in enumerate(source_sections):
        tgt_md = target_sections[i][1] if i < len(target_sections) else ""
        sections_data.append({"section_id": sec_id, "source_md": src_md, "target_md": tgt_md})

        gate_result = run_section_gate(
            section_id=sec_id,
            source_md=src_md,
            target_md=tgt_md,
            providers=registry,
            blocks={},
            glossaries={},
            profile=domain,
            tau_R=tau_r,
        )

        sec_dir = run_dir / "sections" / sec_id
        sec_dir.mkdir(parents=True, exist_ok=True)
        state: dict[str, Any] = {
            **gate_result.to_dict(),
            "status": "accepted" if gate_result.accepted else "escalated",
        }
        (sec_dir / "state.json").write_text(json.dumps(state, indent=2))

        log_entries.append({
            "event": "section_gate",
            "timestamp": datetime.datetime.now(tz=datetime.UTC).isoformat(),
            **gate_result.to_dict(),
        })

    (prepare_dir / "sections.json").write_text(json.dumps(sections_data, indent=2))

    full_target = "\n".join(t[1] for t in target_sections)
    finalize_result = run_finalize_gate(
        target_md=full_target,
        providers=registry,
        blocks={},
        glossaries={},
        profile=domain,
    )
    log_entries.append({
        "event": "finalize_gate",
        "timestamp": datetime.datetime.now(tz=datetime.UTC).isoformat(),
        **finalize_result,
    })

    logs_dir = run_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    with (logs_dir / "pipeline.jsonl").open("w") as fh:
        for entry in log_entries:
            fh.write(json.dumps(entry) + "\n")

    section_events = [e for e in log_entries if e.get("event") == "section_gate"]
    _write_audit_md(run_dir / "document" / "audit.md", job_id, section_events)

    accepted = sum(1 for e in section_events if e.get("accepted"))
    escalated = len(section_events) - accepted

    summary: dict[str, Any] = {
        "job_id": job_id,
        "run_dir": str(run_dir),
        "total_sections": len(section_events),
        "accepted": accepted,
        "escalated": escalated,
        "preflight_ok": pf_report.ok,
        "finalize_drift": finalize_result.get("drift", False),
    }

    if json_output:
        typer.echo(json.dumps(summary, indent=2))
        return

    typer.echo(f"Run dir:          {run_dir}")
    typer.echo(f"Sections total:   {len(section_events)}")
    typer.echo(f"Accepted:         {accepted}")
    typer.echo(f"Escalated:        {escalated}")
    typer.echo(f"Preflight:        {'OK' if pf_report.ok else 'FAIL'}")
    typer.echo(f"Finalize drift:   {finalize_result.get('drift', False)}")


# ---------------------------------------------------------------------------
# resume
# ---------------------------------------------------------------------------


@app.command()
def resume(
    run_dir: Path = typer.Option(..., "--run-dir", help="Run directory to resume."),
    tau_r: float = typer.Option(0.3, "--tau-r", help="Acceptance threshold R."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON summary."),
) -> None:
    """Resume a run by re-processing non-accepted sections.

    Reads ``job.json`` and ``prepare/sections.json``; skips already-accepted sections
    recorded in ``logs/pipeline.jsonl``.
    """
    job_file = run_dir / "job.json"
    if not job_file.exists():
        typer.echo(f"Error: job.json not found in {run_dir}", err=True)
        raise typer.Exit(1)

    try:
        job = json.loads(job_file.read_text())
    except (json.JSONDecodeError, OSError) as exc:
        typer.echo(f"Error: cannot read job.json: {exc}", err=True)
        raise typer.Exit(1) from exc

    sections_file = run_dir / "prepare" / "sections.json"
    if not sections_file.exists():
        typer.echo(f"Error: prepare/sections.json not found in {run_dir}", err=True)
        raise typer.Exit(1)

    try:
        sections_data: list[dict[str, Any]] = json.loads(sections_file.read_text())
    except (json.JSONDecodeError, OSError) as exc:
        typer.echo(f"Error: cannot read sections.json: {exc}", err=True)
        raise typer.Exit(1) from exc

    pipeline_log = run_dir / "logs" / "pipeline.jsonl"
    accepted_ids: set[str] = set()
    if pipeline_log.exists():
        for line in pipeline_log.read_text().splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                if entry.get("event") == "section_gate" and entry.get("accepted"):
                    accepted_ids.add(str(entry.get("section_id", "")))
            except json.JSONDecodeError:
                continue

    job_id: str = job.get("job_id", run_dir.name)
    domain: str = job.get("profile", "")
    registry = _build_default_registry()
    new_log_entries: list[dict[str, Any]] = []
    rerun_count = 0

    for sec in sections_data:
        sec_id: str = sec["section_id"]
        if sec_id in accepted_ids:
            continue

        rerun_count += 1
        gate_result = run_section_gate(
            section_id=sec_id,
            source_md=sec.get("source_md", ""),
            target_md=sec.get("target_md", ""),
            providers=registry,
            blocks={},
            glossaries={},
            profile=domain,
            tau_R=tau_r,
        )

        sec_dir = run_dir / "sections" / sec_id
        sec_dir.mkdir(parents=True, exist_ok=True)
        state: dict[str, Any] = {
            **gate_result.to_dict(),
            "status": "accepted" if gate_result.accepted else "escalated",
        }
        (sec_dir / "state.json").write_text(json.dumps(state, indent=2))

        new_log_entries.append({
            "event": "section_gate",
            "timestamp": datetime.datetime.now(tz=datetime.UTC).isoformat(),
            **gate_result.to_dict(),
        })

    if new_log_entries:
        (run_dir / "logs").mkdir(parents=True, exist_ok=True)
        with pipeline_log.open("a") as fh:
            for entry in new_log_entries:
                fh.write(json.dumps(entry) + "\n")

    all_events: list[dict[str, Any]] = []
    if pipeline_log.exists():
        for line in pipeline_log.read_text().splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                if entry.get("event") == "section_gate":
                    all_events.append(entry)
            except json.JSONDecodeError:
                continue
    _write_audit_md(run_dir / "document" / "audit.md", job_id, all_events)

    accepted = sum(1 for e in all_events if e.get("accepted"))
    escalated = len(all_events) - accepted

    summary: dict[str, Any] = {
        "job_id": job_id,
        "run_dir": str(run_dir),
        "rerun_sections": rerun_count,
        "skipped_accepted": len(accepted_ids),
        "total_sections": len(all_events),
        "accepted": accepted,
        "escalated": escalated,
    }

    if json_output:
        typer.echo(json.dumps(summary, indent=2))
        return

    typer.echo(f"Run dir:          {run_dir}")
    typer.echo(f"Skipped accepted: {len(accepted_ids)}")
    typer.echo(f"Re-run sections:  {rerun_count}")
    typer.echo(f"Now accepted:     {accepted}")
    typer.echo(f"Still escalated:  {escalated}")


# ---------------------------------------------------------------------------
# audit
# ---------------------------------------------------------------------------


@app.command()
def audit(
    run_dir: Path = typer.Option(..., "--run-dir", help="Run directory to audit."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON summary."),
) -> None:
    """Summarise acceptance/escalation counts and violations for a completed run.

    Reads ``logs/pipeline.jsonl`` and reports per-section R scores and first HC
    violation.
    """
    job_file = run_dir / "job.json"
    if not job_file.exists():
        typer.echo(f"Error: job.json not found in {run_dir}", err=True)
        raise typer.Exit(1)

    try:
        job = json.loads(job_file.read_text())
    except (json.JSONDecodeError, OSError) as exc:
        typer.echo(f"Error: cannot read job.json: {exc}", err=True)
        raise typer.Exit(1) from exc

    job_id: str = job.get("job_id", run_dir.name)

    pipeline_log = run_dir / "logs" / "pipeline.jsonl"
    section_events: list[dict[str, Any]] = []
    if pipeline_log.exists():
        for line in pipeline_log.read_text().splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                if entry.get("event") == "section_gate":
                    section_events.append(entry)
            except json.JSONDecodeError:
                continue

    accepted = sum(1 for e in section_events if e.get("accepted"))
    escalated = len(section_events) - accepted
    r_values = [
        e["R"]
        for e in section_events
        if isinstance(e.get("R"), float) and not math.isinf(e["R"])
    ]
    mean_r = sum(r_values) / len(r_values) if r_values else float("inf")

    first_hc: dict[str, str] = {}
    for e in section_events:
        sec_id = str(e.get("section_id", ""))
        hc = e.get("hc_violations") or []
        if hc:
            first_hc[sec_id] = str(hc[0])

    summary: dict[str, Any] = {
        "job_id": job_id,
        "run_dir": str(run_dir),
        "total_sections": len(section_events),
        "accepted": accepted,
        "escalated": escalated,
        "acceptance_rate": (
            round(accepted / len(section_events), 4) if section_events else None
        ),
        "mean_R": round(mean_r, 4) if not math.isinf(mean_r) else "inf",
        "first_hc_violation": first_hc,
    }

    if json_output:
        typer.echo(json.dumps(summary, indent=2))
        return

    typer.echo(f"Job ID:           {job_id}")
    typer.echo(f"Run dir:          {run_dir}")
    typer.echo(f"Total sections:   {len(section_events)}")
    typer.echo(f"Accepted:         {accepted}")
    typer.echo(f"Escalated:        {escalated}")
    if section_events:
        rate = accepted / len(section_events)
        typer.echo(f"Acceptance rate:  {rate:.1%}")
    mean_r_str = f"{mean_r:.4f}" if not math.isinf(mean_r) else "inf"
    typer.echo(f"Mean R:           {mean_r_str}")
    if first_hc:
        typer.echo("First HC violations:")
        for sec_id, violation in first_hc.items():
            typer.echo(f"  {sec_id}: {violation}")


if __name__ == "__main__":
    app()
