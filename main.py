# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""CLI entry point for the Regulatory Change Impact Analyzer.

Commands:
  analyze    Analyze a single regulatory change from a JSON input file
  demo       Run all 5 sample regulatory changes in sequence
  show-report  Display a previously generated impact report
  history    List all past analyses stored in the outputs directory

All console output uses rich — no raw print() calls.
"""

import json
import sys
import time
import uuid
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table
from rich.text import Text
from rich.markdown import Markdown

from config.errors import AnthropicCreditsError
from config.settings import (
    validate_api_key,
    probe_anthropic_api,
    ensure_output_dirs,
    OUTPUTS_DIR,
)
from schemas.models import RegulatoryChange

app = typer.Typer(
    name="regulatory-impact-analyzer",
    help="Plan-and-Execute agent for regulatory change impact analysis.",
    add_completion=False,
)

console = Console()

SAMPLE_CHANGES_DIR = Path(__file__).parent / "sample_changes"
SAMPLE_CHANGE_FILES = [
    "change_home_income_limits.json",
    "change_lihtc_student_rule.json",
    "change_hud_crypto_income.json",
    "change_ctcac_utility_allowance.json",
    "change_rd_asset_calculation.json",
]

_SEVERITY_COLOR: dict[str, str] = {
    "HIGH": "bold red",
    "MEDIUM": "bold yellow",
    "LOW": "bold green",
}

_EFFORT_DESCRIPTION: dict[str, str] = {
    "XS": "Under 2 hours",
    "S": "2–4 hours",
    "M": "4–8 hours (half day)",
    "L": "1–3 days",
    "XL": "More than 3 days",
}


def _load_change_file(input_path: Path) -> RegulatoryChange:
    """Load and validate a regulatory change JSON file.

    Args:
        input_path: Path to the JSON file containing the regulatory change.

    Returns:
        A validated RegulatoryChange instance.

    Raises:
        typer.Exit: On file not found, invalid JSON, or schema validation failure.
    """
    if not input_path.exists():
        console.print(f"[bold red]Error:[/] File not found: {input_path}")
        raise typer.Exit(1)

    try:
        data = json.loads(input_path.read_text(encoding="utf-8"))
        return RegulatoryChange.model_validate(data)
    except json.JSONDecodeError as exc:
        console.print(f"[bold red]Error:[/] Invalid JSON in {input_path}: {exc}")
        raise typer.Exit(1)
    except Exception as exc:
        console.print(f"[bold red]Error:[/] Schema validation failed: {exc}")
        raise typer.Exit(1)


def _display_change_panel(change: RegulatoryChange) -> None:
    """Display a rich panel with the loaded regulatory change details.

    Args:
        change: The RegulatoryChange to display.
    """
    info = Table.grid(padding=(0, 2))
    info.add_column(style="bold cyan", min_width=18)
    info.add_column()
    info.add_row("Change ID", change.change_id)
    info.add_row("Program", change.program_type)
    info.add_row("Effective Date", change.effective_date)
    info.add_row("Source URL", change.source_url or "Not provided")
    if change.system_areas:
        info.add_row("Scoped to areas", ", ".join(change.system_areas))

    console.print(
        Panel(
            info,
            title=f"[bold white]{change.change_title}[/]",
            border_style="blue",
            subtitle="[dim]Regulatory Change Loaded[/]",
        )
    )


def _display_plan_table(plan_data: dict) -> None:
    """Display the investigation plan as a rich table.

    Args:
        plan_data: Dictionary representation of InvestigationPlan.
    """
    table = Table(title="Investigation Plan", border_style="blue", show_lines=True)
    table.add_column("#", style="dim", width=4)
    table.add_column("Area", style="cyan", min_width=22)
    table.add_column("Priority", width=10)
    table.add_column("Question", min_width=50)

    for step in plan_data.get("steps", []):
        priority = step.get("priority", "LOW")
        priority_text = Text(priority, style=_SEVERITY_COLOR.get(priority, ""))
        question = step.get("question", "")
        truncated_q = question[:90] + "..." if len(question) > 90 else question
        table.add_row(str(step.get("step_number")), step.get("area"), priority_text, truncated_q)

    console.print(table)
    console.print(
        f"[dim]Rationale:[/] {plan_data.get('plan_rationale', '')[:120]}..."
        if len(plan_data.get("plan_rationale", "")) > 120
        else f"[dim]Rationale:[/] {plan_data.get('plan_rationale', '')}"
    )


def _display_finding_summary(finding_data: dict) -> None:
    """Print a one-line summary of a completed execution finding.

    Args:
        finding_data: Dictionary representation of an ExecutionFinding.
    """
    area = finding_data.get("area", "unknown")
    severity = finding_data.get("severity", "LOW")
    complexity = finding_data.get("fix_complexity", "Simple")
    confidence = finding_data.get("confidence", 0.0)
    step_ref = finding_data.get("step_number_ref", "?")
    severity_style = _SEVERITY_COLOR.get(severity, "white")

    console.print(
        f"  ✓ Step {step_ref}: [cyan]{area}[/] | "
        f"Severity: [{severity_style}]{severity}[/] | "
        f"Complexity: {complexity} | "
        f"Confidence: {confidence:.0%}"
    )


def _display_verification_summary(verification_data: dict) -> None:
    """Display a summary panel for the verification phase.

    Args:
        verification_data: Dictionary representation of VerificationResult.
    """
    coverage = verification_data.get("coverage_score", 0.0)
    gaps = verification_data.get("gaps_found", [])
    needs_reexec = verification_data.get("needs_reexecution", False)
    notes = verification_data.get("verification_notes", "")

    coverage_pct = f"{coverage:.0%}"
    gaps_str = str(len(gaps))
    reexec_str = "[bold yellow]Yes — re-running gap steps[/]" if needs_reexec else "[green]No[/]"

    info = Table.grid(padding=(0, 2))
    info.add_column(style="bold cyan", min_width=22)
    info.add_column()
    info.add_row("Coverage Score", coverage_pct)
    info.add_row("Gaps Found", gaps_str)
    info.add_row("Re-execution Required", reexec_str)
    info.add_row("Notes", notes[:120] + "..." if len(notes) > 120 else notes)

    console.print(Panel(info, title="[bold]Verification Phase[/]", border_style="yellow"))

    if needs_reexec and gaps:
        gap_steps = [str(g.get("plan_step_number")) for g in gaps]
        console.print(
            f"[yellow]Re-running executor for gap steps: {', '.join(gap_steps)}...[/]"
        )


def _display_final_report(report_data: dict, change_id: str) -> None:
    """Display the final impact report summary in rich panels.

    Args:
        report_data: Dictionary representation of ImpactReport.
        change_id: Change ID used to locate output files.
    """
    severity = report_data.get("overall_severity", "LOW")
    effort = report_data.get("effort_estimate", "M")
    confidence = report_data.get("confidence", 0.0)
    requires_review = report_data.get("requires_human_review", False)
    rca = report_data.get("root_cause_analysis", "")
    recs = report_data.get("fix_recommendations", [])
    ia = report_data.get("impact_analysis", {})
    tests = report_data.get("test_guidance", [])
    effort_reasoning = report_data.get("effort_reasoning", "")
    iterations = report_data.get("iterations", 1)
    processing_time = report_data.get("processing_time_seconds", 0.0)

    severity_style = _SEVERITY_COLOR.get(severity, "white")
    effort_desc = _EFFORT_DESCRIPTION.get(effort, effort)

    # Summary header panel
    summary = Table.grid(padding=(0, 2))
    summary.add_column(style="bold cyan", min_width=22)
    summary.add_column()
    summary.add_row("Overall Severity", Text(severity, style=severity_style))
    summary.add_row("Effort Estimate", f"{effort} — {effort_desc}")
    summary.add_row("Confidence", f"{confidence:.0%}")
    summary.add_row("Human Review Required", "Yes ⚠️" if requires_review else "No ✅")
    summary.add_row("Executor Iterations", str(iterations))
    summary.add_row("Processing Time", f"{processing_time:.1f}s")

    console.print(Panel(summary, title="[bold green]Impact Report — Summary[/]", border_style="green"))

    if requires_review:
        console.print(
            Panel(
                "[bold yellow]⚠️  Confidence below 0.75 — human review recommended "
                "before acting on these recommendations.[/]",
                border_style="yellow",
            )
        )

    # Root cause
    console.print(Panel(rca, title="[bold]Root Cause Analysis[/]", border_style="blue"))

    # Fix recommendations
    recs_text = ""
    for i, rec in enumerate(recs, start=1):
        complexity = rec.get("fix_complexity", "")
        owner = rec.get("owner_hint", "")
        recs_text += f"{i}. **{rec.get('title', '')}** [{complexity} / {owner}]\n"
        recs_text += f"   {rec.get('description', '')[:100]}...\n\n" if len(rec.get("description","")) > 100 else f"   {rec.get('description', '')}\n\n"

    console.print(Panel(Markdown(recs_text.strip()), title="[bold]Fix Recommendations[/]", border_style="blue"))

    # Impact analysis summary
    ia_table = Table.grid(padding=(0, 2))
    ia_table.add_column(style="bold cyan", min_width=26)
    ia_table.add_column()
    ia_table.add_row("Affected Modules", str(len(ia.get("affected_modules", []))))
    ia_table.add_row("Calculation Changes", str(len(ia.get("calculation_changes", []))))
    ia_table.add_row("Form Changes", str(len(ia.get("form_changes", []))))
    ia_table.add_row("Regulatory Deadline", ia.get("regulatory_deadline") or "Not specified")
    ia_table.add_row("Requires Data Migration", "Yes" if ia.get("requires_data_migration") else "No")
    ia_table.add_row("Estimated Tenants Affected", str(ia.get("estimated_tenants_affected") or "Unknown"))
    console.print(Panel(ia_table, title="[bold]Impact Analysis[/]", border_style="blue"))

    # Test guidance count
    console.print(f"[dim]Test Guidance:[/] {len(tests)} test cases generated (see .md report for details)")

    # Output file paths
    md_path = OUTPUTS_DIR / f"{change_id}_impact.md"
    json_path = OUTPUTS_DIR / f"{change_id}_impact.json"
    console.print(
        Panel(
            f"[green]Markdown:[/] {md_path}\n[green]JSON:[/] {json_path}",
            title="[bold]Reports Saved[/]",
            border_style="green",
        )
    )


def _run_pipeline(change: RegulatoryChange, verbose: bool = False) -> dict:
    """Execute the full LangGraph pipeline for a regulatory change.

    Imports and runs the compiled LangGraph app, displaying rich progress
    output during each phase. Returns the final impact report as a dict.

    Args:
        change: The validated RegulatoryChange to analyze.
        verbose: Whether to display verbose per-step output during execution.

    Returns:
        The ImpactReport as a dictionary (from state["impact_report"].model_dump()).

    Raises:
        typer.Exit: On pipeline error.
    """
    from graph.pipeline import app as pipeline_app

    start_time = time.time()
    initial_state = {
        "regulatory_change": change,
        "investigation_plan": None,
        "plan_validation": None,
        "execution_findings": [],
        "verification_result": None,
        "reexecution_needed": False,
        "reexecution_targets": [],
        "executor_iterations": 0,
        "impact_report": None,
        "audit_log": [],
        "processing_start_time": start_time,
    }

    # Fresh thread per run so a failed/partial checkpoint is not resumed on retry.
    config = {
        "configurable": {
            "thread_id": f"{change.change_id}:{uuid.uuid4().hex[:12]}",
        }
    }

    console.print()

    final_state = None
    current_node = None

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
        transient=False,
    ) as progress:
        phase_task = progress.add_task("[cyan]Initializing pipeline...", total=5)

        for event in pipeline_app.stream(initial_state, config=config):
            node_name = list(event.keys())[0]
            node_output = event[node_name]

            if node_name == "planner":
                progress.update(phase_task, description="[cyan]Planning: Generating investigation plan...", advance=1)
                if verbose and "investigation_plan" in node_output:
                    plan = node_output["investigation_plan"]
                    console.print()
                    _display_plan_table(plan.model_dump())

            elif node_name == "validate_plan":
                pv = node_output.get("plan_validation")
                if pv:
                    if pv.is_valid:
                        progress.update(
                            phase_task,
                            description=f"[green]Plan validated ✅ (quality: {pv.quality_score:.2f})",
                            advance=1,
                        )
                    else:
                        progress.update(
                            phase_task,
                            description=f"[yellow]Plan issues ⚠️  — retrying or proceeding...",
                            advance=1,
                        )
                        if verbose:
                            for issue in pv.issues:
                                console.print(f"  [yellow]⚠[/] {issue}")

            elif node_name == "executor":
                findings = node_output.get("execution_findings", [])
                iterations_done = node_output.get("executor_iterations", 1)
                label = "Re-executing gap steps" if iterations_done > 1 else "Executing investigation steps"
                progress.update(
                    phase_task,
                    description=f"[green]{label}: {len(findings)} step(s) completed",
                    advance=1,
                )
                if verbose:
                    for f in findings:
                        _display_finding_summary(f.model_dump())

            elif node_name == "verifier":
                vr = node_output.get("verification_result")
                if vr:
                    progress.update(
                        phase_task,
                        description=f"[yellow]Verifying: coverage {vr.coverage_score:.0%}, {len(vr.gaps_found)} gap(s)",
                        advance=1,
                    )
                    if verbose:
                        console.print()
                        _display_verification_summary(vr.model_dump())

            elif node_name == "reporter":
                progress.update(
                    phase_task,
                    description="[magenta]Generating final impact report...",
                    advance=1,
                )

            final_state = node_output
            current_node = node_name

        progress.update(phase_task, description="[bold green]Pipeline complete ✅", completed=5)

    # Retrieve the final report from state by re-invoking to get the full state
    # (stream only returns individual node outputs; collect the report from the last reporter output)
    # The reporter_node writes the report to outputs/ and returns it in state
    # We need to fetch it from the pipeline's final state snapshot
    final_snapshot = pipeline_app.get_state(config)
    if final_snapshot and final_snapshot.values.get("impact_report"):
        return final_snapshot.values["impact_report"].model_dump()

    # Fallback: read from the output JSON file
    json_path = OUTPUTS_DIR / f"{change.change_id}_impact.json"
    if json_path.exists():
        return json.loads(json_path.read_text(encoding="utf-8"))

    console.print("[bold red]Error:[/] Pipeline completed but no impact report was produced.")
    raise typer.Exit(1)


# ---------------------------------------------------------------------------
# CLI Commands
# ---------------------------------------------------------------------------

@app.command()
def analyze(
    input: Path = typer.Option(
        ...,
        "--input",
        "-i",
        help="Path to a regulatory change JSON file.",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Show plan steps and findings as they complete.",
    ),
) -> None:
    """Analyze a single regulatory change and generate an impact report.

    Loads the regulatory change from the specified JSON file, runs the full
    Plan-and-Execute pipeline, and displays the result in the console.
    Reports are written to outputs/ as both .md and .json files.

    Args:
        input: Path to the JSON file containing the regulatory change.
        verbose: Whether to show detailed per-step output during analysis.
    """
    try:
        validate_api_key()
        probe_anthropic_api()
        ensure_output_dirs()
    except AnthropicCreditsError as exc:
        console.print(Panel(str(exc), title="[bold red]Anthropic Billing[/]", border_style="red"))
        raise typer.Exit(1)
    except RuntimeError as exc:
        console.print(f"[bold red]Configuration error:[/] {exc}")
        raise typer.Exit(1)

    change = _load_change_file(input)
    _display_change_panel(change)

    # Warn if description is too short
    word_count = len(change.change_description.split())
    if word_count < 50:
        console.print(
            Panel(
                f"[bold yellow]⚠️  Change description has only {word_count} words "
                "(minimum 50 recommended). Consider adding more detail for accurate analysis.[/]",
                border_style="yellow",
            )
        )
        if not typer.confirm("Proceed anyway?"):
            raise typer.Exit(0)

    console.print(f"\n[bold]Starting analysis for[/] [cyan]{change.change_id}[/]...\n")
    report_data = _run_pipeline(change, verbose=verbose)
    console.print()
    _display_final_report(report_data, change.change_id)


@app.command()
def demo() -> None:
    """Run all 5 sample regulatory changes in sequence.

    Executes the full pipeline for each of the five included sample change
    scenarios and writes all impact reports to outputs/. Displays a summary
    table when all runs complete.
    """
    try:
        validate_api_key()
        probe_anthropic_api()
        ensure_output_dirs()
    except AnthropicCreditsError as exc:
        console.print(Panel(str(exc), title="[bold red]Anthropic Billing[/]", border_style="red"))
        raise typer.Exit(1)
    except RuntimeError as exc:
        console.print(f"[bold red]Configuration error:[/] {exc}")
        raise typer.Exit(1)

    console.print(
        Panel(
            "[bold]Running all 5 sample regulatory changes...[/]\n"
            "Reports will be written to the [cyan]outputs/[/] directory.",
            title="[bold green]Demo Mode[/]",
            border_style="green",
        )
    )

    results: list[dict] = []
    billing_failed = False

    for i, filename in enumerate(SAMPLE_CHANGE_FILES, start=1):
        file_path = SAMPLE_CHANGES_DIR / filename
        if not file_path.exists():
            console.print(f"[yellow]Skipping {filename} — file not found[/]")
            continue

        console.rule(f"[bold cyan]Sample {i}/{len(SAMPLE_CHANGE_FILES)}: {filename}[/]")
        change = _load_change_file(file_path)
        _display_change_panel(change)

        if billing_failed:
            results.append({
                "change_id": change.change_id,
                "title": change.change_title,
                "severity": "?",
                "effort": "?",
                "confidence": 0.0,
                "status": "⏭ Skipped (no API credits)",
            })
            continue

        try:
            report_data = _run_pipeline(change, verbose=False)
            results.append({
                "change_id": change.change_id,
                "title": change.change_title,
                "severity": report_data.get("overall_severity", "?"),
                "effort": report_data.get("effort_estimate", "?"),
                "confidence": report_data.get("confidence", 0.0),
                "status": "✅ Complete",
            })
        except AnthropicCreditsError as exc:
            billing_failed = True
            console.print(f"[bold red]Error processing {filename}:[/] {exc}")
            results.append({
                "change_id": change.change_id,
                "title": change.change_title,
                "severity": "?",
                "effort": "?",
                "confidence": 0.0,
                "status": "❌ No API credits",
            })
        except json.JSONDecodeError as exc:
            console.print(
                f"[bold red]Error processing {filename}:[/] "
                f"Claude returned invalid/truncated JSON ({exc}). "
                "Try increasing ANTHROPIC_MAX_TOKENS_REPORTER in .env."
            )
            results.append({
                "change_id": change.change_id,
                "title": change.change_title,
                "severity": "?",
                "effort": "?",
                "confidence": 0.0,
                "status": "❌ Truncated JSON",
            })
        except Exception as exc:
            console.print(f"[bold red]Error processing {filename}:[/] {exc}")
            results.append({
                "change_id": change.change_id,
                "title": change.change_title,
                "severity": "?",
                "effort": "?",
                "confidence": 0.0,
                "status": f"❌ {str(exc)[:50]}",
            })

    # Summary table
    console.rule("[bold green]Demo Complete[/]")
    table = Table(title="Demo Results Summary", border_style="green", show_lines=True)
    table.add_column("Change ID", style="cyan")
    table.add_column("Title", max_width=40)
    table.add_column("Severity", width=10)
    table.add_column("Effort", width=8)
    table.add_column("Confidence", width=12)
    table.add_column("Status", width=14)

    for r in results:
        severity_style = _SEVERITY_COLOR.get(r["severity"], "white")
        table.add_row(
            r["change_id"],
            r["title"][:40],
            Text(r["severity"], style=severity_style),
            r["effort"],
            f"{r['confidence']:.0%}" if isinstance(r["confidence"], float) else r["confidence"],
            r["status"],
        )

    console.print(table)
    console.print(f"\n[green]All reports saved to:[/] [cyan]{OUTPUTS_DIR}[/]")


@app.command(name="show-report")
def show_report(
    change_id: str = typer.Option(
        ...,
        "--change-id",
        "-c",
        help="Change ID of a previously analyzed regulatory change (e.g. REG-2026-001).",
    ),
) -> None:
    """Display a previously generated impact report in the console.

    Reads the .md report from outputs/ and renders it using rich Markdown.

    Args:
        change_id: The change ID to look up (e.g. REG-2026-001).
    """
    ensure_output_dirs()
    md_path = OUTPUTS_DIR / f"{change_id}_impact.md"
    json_path = OUTPUTS_DIR / f"{change_id}_impact.json"

    if not md_path.exists():
        console.print(f"[bold red]No report found for change ID:[/] {change_id}")
        console.print(f"[dim]Expected path:[/] {md_path}")
        console.print("\n[dim]Run 'python main.py history' to see all available reports.[/]")
        raise typer.Exit(1)

    console.print(Panel(
        f"[cyan]{md_path}[/]",
        title=f"[bold]Impact Report — {change_id}[/]",
        border_style="blue",
    ))

    # Show the structured summary from JSON if available
    if json_path.exists():
        report_data = json.loads(json_path.read_text(encoding="utf-8"))
        _display_final_report(report_data, change_id)
    else:
        # Fall back to rendering raw Markdown
        content = md_path.read_text(encoding="utf-8")
        console.print(Markdown(content))


@app.command()
def history() -> None:
    """List all past analyses stored in the outputs directory.

    Scans the outputs/ directory for .json report files and displays
    a summary table of all past runs.
    """
    ensure_output_dirs()
    json_files = sorted(OUTPUTS_DIR.glob("*_impact.json"))

    if not json_files:
        console.print(
            Panel(
                "[dim]No past analyses found.[/]\n"
                "Run [cyan]python main.py analyze --input <file>[/] to create a report.",
                title="[bold]Analysis History[/]",
                border_style="dim",
            )
        )
        return

    table = Table(title="Analysis History", border_style="blue", show_lines=True)
    table.add_column("Change ID", style="cyan", min_width=14)
    table.add_column("Title", min_width=40)
    table.add_column("Program", width=10)
    table.add_column("Severity", width=10)
    table.add_column("Effort", width=8)
    table.add_column("Confidence", width=12)
    table.add_column("Iterations", width=12)
    table.add_column("Files")

    for json_file in json_files:
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            change_id = data.get("change_id", json_file.stem.replace("_impact", ""))
            title = data.get("change_title", "Unknown")[:40]
            program = data.get("program_type", "?")
            severity = data.get("overall_severity", "?")
            effort = data.get("effort_estimate", "?")
            confidence = data.get("confidence", 0.0)
            iterations = data.get("iterations", "?")

            md_exists = (OUTPUTS_DIR / f"{change_id}_impact.md").exists()
            files_str = "md + json" if md_exists else "json only"

            severity_style = _SEVERITY_COLOR.get(severity, "white")
            table.add_row(
                change_id,
                title,
                program,
                Text(severity, style=severity_style),
                effort,
                f"{confidence:.0%}" if isinstance(confidence, float) else str(confidence),
                str(iterations),
                files_str,
            )
        except Exception:
            table.add_row(
                json_file.stem,
                "[dim](parse error)[/]",
                "?", "?", "?", "?", "?", "json",
            )

    console.print(table)
    console.print(
        f"\n[dim]{len(json_files)} report(s) in[/] [cyan]{OUTPUTS_DIR}[/]"
    )
    console.print(
        "[dim]Use [cyan]python main.py show-report --change-id <ID>[/] to view a report.[/]"
    )


if __name__ == "__main__":
    app()
