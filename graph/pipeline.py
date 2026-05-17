# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""LangGraph pipeline for the Regulatory Change Impact Analyzer.

Implements the Plan-and-Execute pattern as a StateGraph:

  planner → validate_plan → executor → verifier → reporter

The planner generates an investigation plan; the plan validator checks quality
before execution begins; the executor runs each plan step sequentially, passing
prior findings as context to each subsequent step; the verifier checks coverage
and triggers a single re-execution pass for gap steps if needed; the reporter
synthesizes all findings into a final ImpactReport.

INSTRUCTIONS.md is loaded from disk at runtime in all four agent nodes.
"""

import json
import sqlite3
import time
from enum import Enum
from pathlib import Path

import anthropic
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from pydantic import BaseModel

import schemas.models as _schema_models

from schemas.models import (
    ExecutionFinding,
    ImpactReport,
    ImpactState,
    InvestigationPlan,
    ReporterSynthesis,
    VerificationResult,
)
from skills.plan_validator import validate_plan, EmptyPlanError, PlanTooLargeError
from skills.gap_detector import detect_gaps
from skills.report_formatter import format_report
from config.errors import AnthropicCreditsError
from config.settings import (
    ANTHROPIC_API_KEY,
    ANTHROPIC_MODEL,
    ANTHROPIC_MAX_TOKENS,
    ANTHROPIC_MAX_TOKENS_REPORTER,
    INSTRUCTIONS_PATH,
    LITE_MODE,
    OUTPUTS_DIR,
    STATE_DB_PATH,
    MAX_EXECUTOR_ITERATIONS,
    HUMAN_REVIEW_CONFIDENCE_THRESHOLD,
    CONFIDENCE_PENALTY_PER_GAP,
    CONFIDENCE_PENALTY_LOW_CONFIDENCE_FINDING,
    CONFIDENCE_PENALTY_MISSING_TEST,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_instructions() -> str:
    """Load INSTRUCTIONS.md from disk.

    Always reads from the filesystem — never uses a hardcoded string.

    Returns:
        Full text content of INSTRUCTIONS.md.

    Raises:
        FileNotFoundError: When INSTRUCTIONS.md cannot be found at INSTRUCTIONS_PATH.
    """
    path = Path(INSTRUCTIONS_PATH)
    if not path.exists():
        raise FileNotFoundError(
            f"INSTRUCTIONS.md not found at {INSTRUCTIONS_PATH}. "
            "This file must exist at the repository root."
        )
    return path.read_text(encoding="utf-8")


def _extract_section(instructions: str, section_header: str) -> str:
    """Extract a named section from INSTRUCTIONS.md.

    Extracts text between the given section header and the next ## heading.

    Args:
        instructions: Full text of INSTRUCTIONS.md.
        section_header: The ## heading to extract (e.g. '## Planner Rules').

    Returns:
        The section text, or the full instructions string if section not found.
    """
    lines = instructions.split("\n")
    in_section = False
    section_lines: list[str] = []

    for line in lines:
        if line.strip() == section_header.strip():
            in_section = True
            continue
        if in_section and line.startswith("## ") and line.strip() != section_header.strip():
            break
        if in_section:
            section_lines.append(line)

    return "\n".join(section_lines).strip() if section_lines else instructions


def _call_claude(prompt: str, *, max_tokens: int | None = None) -> tuple[str, str]:
    """Make a single Claude API call and return the text response.

    Args:
        prompt: The user message to send to Claude.
        max_tokens: Optional output token cap (defaults to ANTHROPIC_MAX_TOKENS).

    Returns:
        Tuple of (assistant text, stop_reason).

    Raises:
        AnthropicCreditsError: When the account has no API credits.
        anthropic.APIError: On other API-level errors from the Anthropic client.
    """
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    try:
        message = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=max_tokens or ANTHROPIC_MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.BadRequestError as exc:
        if "credit balance" in str(exc).lower():
            raise AnthropicCreditsError() from exc
        raise

    stop_reason = message.stop_reason or "end_turn"
    return message.content[0].text, stop_reason


def _strip_code_fences(text: str) -> str:
    """Remove markdown code fences from a string."""
    text = text.strip()
    if not text.startswith("```"):
        return text
    lines = text.split("\n")
    lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _parse_json_response(response_text: str, schema_class: type) -> object:
    """Parse a JSON response from Claude into a Pydantic model.

    Strips markdown code fences if Claude wrapped the JSON in them.

    Args:
        response_text: Raw text from Claude — may contain ```json ... ``` fences.
        schema_class: Pydantic model class to validate and parse into.

    Returns:
        A validated Pydantic model instance.

    Raises:
        json.JSONDecodeError: When the response cannot be parsed as valid JSON.
        pydantic.ValidationError: When JSON fields do not match the schema.
    """
    text = _strip_code_fences(response_text).strip()
    # Locate the first { so any preamble ("Here is the JSON:") is skipped.
    start = text.find("{")
    if start == -1:
        raise json.JSONDecodeError("No JSON object found in response", text, 0)
    text = text[start:]
    # raw_decode ignores trailing text after the JSON object closes,
    # handling cases where Claude appends explanatory prose after the JSON.
    decoder = json.JSONDecoder()
    data, _ = decoder.raw_decode(text)
    return schema_class.model_validate(data)


def _call_claude_for_json(
    prompt: str,
    schema_class: type,
    *,
    max_tokens: int | None = None,
    max_attempts: int = 2,
) -> object:
    """Call Claude and parse JSON, retrying once if output was truncated."""
    current_prompt = prompt
    last_text = ""
    last_error: json.JSONDecodeError | None = None

    for attempt in range(max_attempts):
        last_text, stop_reason = _call_claude(current_prompt, max_tokens=max_tokens)
        try:
            return _parse_json_response(last_text, schema_class)
        except json.JSONDecodeError as exc:
            last_error = exc
            can_retry = attempt < max_attempts - 1
            if can_retry and stop_reason == "max_tokens":
                tail = last_text[-800:] if len(last_text) > 800 else last_text
                current_prompt = (
                    f"{prompt}\n\n"
                    "Your previous response was truncated mid-JSON. "
                    "Continue from exactly where you left off and complete the JSON object. "
                    "Do not repeat earlier content. Output only the remaining JSON fragment "
                    "needed to close all open strings, arrays, and objects.\n\n"
                    f"Truncated ending:\n{tail}"
                )
                continue
            if can_retry and not last_text.strip():
                # Empty response (e.g. Claude returned an empty code fence) — retry fresh.
                current_prompt = prompt
                continue
            raise

    if last_error is not None:
        raise last_error
    raise RuntimeError("Claude JSON call failed without a parseable response")


def _compute_confidence(
    findings: list[ExecutionFinding],
    verification: VerificationResult,
    test_count: int,
    high_finding_count: int,
) -> float:
    """Compute overall confidence score based on gap penalties.

    Starts at 1.0 and applies penalties per the INSTRUCTIONS.md confidence rules:
    - Each unresolved gap: -0.15
    - Each low-confidence finding (< 0.7): -0.10
    - Each HIGH severity finding missing a test case: -0.10

    Args:
        findings: All execution findings from the pipeline.
        verification: The verification result with gap list.
        test_count: Number of test cases produced by the reporter.
        high_finding_count: Number of HIGH severity findings.

    Returns:
        Confidence score clamped to [0.0, 1.0].
    """
    confidence = 1.0

    # Penalize unresolved gaps
    confidence -= len(verification.gaps_found) * CONFIDENCE_PENALTY_PER_GAP

    # Penalize low-confidence findings
    low_conf = [f for f in findings if f.confidence < 0.7]
    confidence -= len(low_conf) * CONFIDENCE_PENALTY_LOW_CONFIDENCE_FINDING

    # Penalize missing test coverage for HIGH findings
    # Expect at least 1 test per HIGH finding; shortage is penalized
    expected_tests_for_high = high_finding_count
    test_deficit = max(0, expected_tests_for_high - test_count)
    confidence -= test_deficit * CONFIDENCE_PENALTY_MISSING_TEST

    return round(max(0.0, min(1.0, confidence)), 2)


# ---------------------------------------------------------------------------
# Pipeline nodes
# ---------------------------------------------------------------------------

def planner_node(state: ImpactState) -> dict:
    """Generate a structured investigation plan for the regulatory change.

    Loads INSTRUCTIONS.md planner section at runtime, builds a prompt that
    includes the full regulatory change details, calls Claude, and parses the
    response into an InvestigationPlan.

    Args:
        state: Current ImpactState. Reads regulatory_change and executor_iterations.

    Returns:
        Partial state update with investigation_plan and audit_log entries.
    """
    change = state["regulatory_change"]
    areas_constraint = (
        ", ".join(change.system_areas)
        if change.system_areas
        else "All areas"
    )

    if LITE_MODE:
        _areas = change.system_areas or []
        first_area = _areas[0] if _areas else "income_calculation"
        second_area = _areas[1] if len(_areas) > 1 else "data_models"
        prompt = f"""Generate a 2-step investigation plan for this regulatory change. Output ONLY JSON.

Change: {change.change_title} ({change.program_type}, effective {change.effective_date})
Areas: {areas_constraint}

{{
  "change_id": "{change.change_id}",
  "steps": [
    {{
      "step_number": 1,
      "area": "{first_area}",
      "question": "Which specific fields, thresholds, or formulas in {first_area} must change to comply with {change.change_title}?",
      "expected_output": "List of affected fields and required value changes",
      "priority": "HIGH",
      "dependencies": []
    }},
    {{
      "step_number": 2,
      "area": "{second_area}",
      "question": "What {second_area} updates are needed to support the {first_area} changes from step 1?",
      "expected_output": "Required schema or workflow changes",
      "priority": "MEDIUM",
      "dependencies": [1]
    }}
  ],
  "total_steps": 2,
  "high_priority_count": 1,
  "estimated_complexity": "Moderate",
  "plan_rationale": "Two-step plan covering primary impact area and supporting changes."
}}"""
    else:
        instructions = _load_instructions()
        planner_rules = _extract_section(instructions, "## Planner Rules")

        prompt = f"""{planner_rules}

REGULATORY CHANGE:
Title: {change.change_title}
Program: {change.program_type}
Effective Date: {change.effective_date}
Description: {change.change_description}
Source: {change.source_url or "Not provided"}
Constrain to areas: {areas_constraint}

Generate an investigation plan with 4–8 steps.
Each step must have: step_number, area, question, expected_output, priority, dependencies.
Also provide: change_id, total_steps, high_priority_count, estimated_complexity, plan_rationale.
Respond ONLY in JSON matching this schema exactly — no explanation, no markdown prose outside JSON:

{{
  "change_id": "{change.change_id}",
  "steps": [
    {{
      "step_number": 1,
      "area": "income_calculation",
      "question": "...",
      "expected_output": "...",
      "priority": "HIGH",
      "dependencies": []
    }}
  ],
  "total_steps": 5,
  "high_priority_count": 2,
  "estimated_complexity": "Moderate",
  "plan_rationale": "..."
}}"""

    plan: InvestigationPlan = _call_claude_for_json(prompt, InvestigationPlan)

    audit_entry = (
        f"[planner] Plan generated: {plan.total_steps} steps, "
        f"{plan.high_priority_count} HIGH priority, "
        f"complexity: {plan.estimated_complexity.value}"
    )

    return {
        "investigation_plan": plan,
        "audit_log": [audit_entry],
    }


def validate_plan_node(state: ImpactState) -> dict:
    """Validate the generated investigation plan using the plan_validator skill.

    Calls validate_plan() and updates state with the validation result.
    Increments executor_iterations when the plan needs to be regenerated so the
    router knows whether to retry or proceed.

    Args:
        state: Current ImpactState. Reads investigation_plan and executor_iterations.

    Returns:
        Partial state update with plan_validation, executor_iterations, and audit_log.
    """
    plan = state["investigation_plan"]
    current_iterations = state.get("executor_iterations", 0)

    try:
        result = validate_plan(plan)
    except EmptyPlanError as exc:
        result_dict = {
            "is_valid": False,
            "issues": [str(exc)],
            "suggestions": ["Regenerate the plan — empty plans cannot be executed."],
            "quality_score": 0.0,
        }
        from schemas.models import PlanValidationResult
        result = PlanValidationResult(**result_dict)
    except PlanTooLargeError as exc:
        result_dict = {
            "is_valid": False,
            "issues": [str(exc)],
            "suggestions": ["Split investigation into two focused phases."],
            "quality_score": 0.0,
        }
        from schemas.models import PlanValidationResult
        result = PlanValidationResult(**result_dict)

    if result.is_valid:
        audit_entry = f"[validate_plan] Plan validated. Quality score: {result.quality_score:.2f}"
        new_iterations = current_iterations
    else:
        issues_str = "; ".join(result.issues)
        audit_entry = f"[validate_plan] Plan validation failed: {issues_str}"
        # Increment iterations to signal a re-plan attempt to the router
        new_iterations = current_iterations + 1

    return {
        "plan_validation": result,
        "executor_iterations": new_iterations,
        "audit_log": [audit_entry],
    }


def executor_node(state: ImpactState) -> dict:
    """Run investigation steps sequentially, accumulating findings.

    On first run: executes all steps in investigation_plan.
    On re-run: executes only the steps listed in reexecution_targets.

    Each step receives all prior findings as context so that downstream
    areas (e.g. certification_workflow) can build on upstream findings
    (e.g. income_calculation).

    Args:
        state: Current ImpactState. Reads investigation_plan, reexecution_targets,
               execution_findings (existing), and regulatory_change.

    Returns:
        Partial state update with execution_findings (new findings appended via
        operator.add), executor_iterations increment, and audit_log entries.
    """
    if not LITE_MODE:
        instructions = _load_instructions()
        executor_rules = _extract_section(instructions, "## Executor Rules")

    change = state["regulatory_change"]
    plan = state["investigation_plan"]
    reexecution_targets: list[int] = state.get("reexecution_targets", [])
    existing_findings: list[ExecutionFinding] = state.get("execution_findings", [])
    current_iterations = state.get("executor_iterations", 0)

    # Determine which steps to run
    if reexecution_targets:
        steps_to_run = [s for s in plan.steps if s.step_number in reexecution_targets]
        run_label = f"re-execution of {len(steps_to_run)} gap steps"
    else:
        steps_to_run = plan.steps
        run_label = f"full execution of {len(steps_to_run)} steps"

    new_findings: list[ExecutionFinding] = []
    audit_entries: list[str] = [f"[executor] Starting {run_label}"]

    # Run steps SEQUENTIALLY — prior findings passed as context to each next step
    for step in steps_to_run:
        if LITE_MODE:
            prompt = f"""Fill each PLACEHOLDER with 1-8 words. Output ONLY this JSON.

Change: {change.change_title[:100]} ({change.program_type})
Question: {step.question}

{{
  "step_number_ref": {step.step_number},
  "area": "{step.area}",
  "execution_path": "PLACEHOLDER",
  "affected_fields": ["PLACEHOLDER"],
  "affected_formulas": ["PLACEHOLDER"],
  "affected_workflows": ["PLACEHOLDER"],
  "current_behavior": "PLACEHOLDER",
  "required_behavior": "PLACEHOLDER",
  "severity": "HIGH",
  "fix_complexity": "Moderate",
  "dependencies": [],
  "confidence": 0.85
}}"""
        else:
            all_context_findings = existing_findings + new_findings
            prior_findings_json = json.dumps(
                [f.model_dump() for f in all_context_findings],
                indent=2,
                default=str,
            )
            prompt = f"""{executor_rules}

REGULATORY CHANGE: {change.change_description}
PROGRAM TYPE: {change.program_type}
CHANGE ID: {change.change_id}

INVESTIGATION STEP {step.step_number}:
Area: {step.area}
Question: {step.question}
Expected output: {step.expected_output}
Priority: {step.priority.value}

PRIOR FINDINGS (for context — build on these, do not repeat them):
{prior_findings_json}

Trace the execution path for this specific area end-to-end.
Identify specific affected_fields (database columns, form fields), affected_formulas
(calculation expressions), and affected_workflows (workflow states or process steps).
Describe current_behavior (what the system does NOW) versus required_behavior (what
it must do AFTER the regulatory change takes effect).

Respond ONLY in JSON matching this schema exactly:
{{
  "step_number_ref": {step.step_number},
  "area": "{step.area}",
  "execution_path": "input → processing → output description",
  "affected_fields": ["field1", "field2"],
  "affected_formulas": ["formula1"],
  "affected_workflows": ["workflow_state_1", "workflow_state_2"],
  "current_behavior": "what system does now",
  "required_behavior": "what system must do after change",
  "severity": "HIGH",
  "fix_complexity": "Moderate",
  "dependencies": ["other_area"],
  "confidence": 0.9
}}"""

        finding: ExecutionFinding = _call_claude_for_json(prompt, ExecutionFinding)
        new_findings.append(finding)

        audit_entries.append(
            f"[executor] Step {step.step_number} ({step.area}) complete. "
            f"Severity: {finding.severity.value}, Complexity: {finding.fix_complexity.value}, "
            f"Confidence: {finding.confidence:.2f}"
        )

    return {
        "execution_findings": new_findings,
        "executor_iterations": current_iterations + 1,
        "audit_log": audit_entries,
    }


def verifier_node(state: ImpactState) -> dict:
    """Verify executor findings for completeness and quality.

    Calls the gap_detector skill to identify missing or insufficient findings,
    then calls Claude to produce a structured VerificationResult with detailed
    notes on completeness and actionability.

    Args:
        state: Current ImpactState. Reads investigation_plan and execution_findings.

    Returns:
        Partial state update with verification_result, reexecution_needed,
        reexecution_targets, and audit_log.
    """
    plan = state["investigation_plan"]
    findings = state.get("execution_findings", [])

    # Run the gap detector skill first
    gap_report = detect_gaps(plan, findings)

    if LITE_MODE:
        prompt = f"""Verify {len(findings)} findings against a {len(plan.steps)}-step plan. Output ONLY this JSON:
{{
  "findings_reviewed": {len(findings)},
  "gaps_found": [],
  "coverage_score": 0.85,
  "needs_reexecution": false,
  "reexecution_targets": [],
  "verification_notes": "Coverage adequate for lite mode.",
  "high_severity_complete": true
}}"""
    else:
        instructions = _load_instructions()
        verifier_rules = _extract_section(instructions, "## Verifier Rules")

        plan_json = json.dumps(plan.model_dump(), indent=2, default=str)
        findings_json = json.dumps(
            [f.model_dump() for f in findings], indent=2, default=str
        )
        gap_json = json.dumps(gap_report.model_dump(), indent=2, default=str)

        prompt = f"""{verifier_rules}

INVESTIGATION PLAN:
{plan_json}

EXECUTION FINDINGS:
{findings_json}

GAP REPORT (from gap detector skill):
{gap_json}

Review the findings for completeness and quality:
1. Check each plan step has an adequate finding
2. Verify HIGH severity findings have sufficient detail for engineers to act on
3. Confirm the coverage of edge cases for this type of regulatory change
4. Identify any areas that need re-examination

Respond ONLY in JSON matching this schema exactly:
{{
  "findings_reviewed": {len(findings)},
  "gaps_found": [
    {{
      "plan_step_number": 1,
      "gap_type": "MISSING",
      "description": "...",
      "importance": "HIGH"
    }}
  ],
  "coverage_score": 0.85,
  "needs_reexecution": false,
  "reexecution_targets": [],
  "verification_notes": "...",
  "high_severity_complete": true
}}"""

    verification: VerificationResult = _call_claude_for_json(
        prompt, VerificationResult
    )

    audit_entry = (
        f"[verifier] Verification complete. "
        f"Coverage: {verification.coverage_score:.0%}, "
        f"Gaps: {len(verification.gaps_found)}, "
        f"Re-execute: {verification.needs_reexecution}"
    )

    return {
        "verification_result": verification,
        "reexecution_needed": verification.needs_reexecution,
        "reexecution_targets": verification.reexecution_targets,
        "audit_log": [audit_entry],
    }


def reporter_node(state: ImpactState) -> dict:
    """Synthesize all findings into a final ImpactReport.

    Calls Claude to produce root cause analysis, fix recommendations, impact
    analysis, test guidance, and effort estimate. Then calls the report_formatter
    skill to produce Markdown, and writes both .md and .json outputs.

    Args:
        state: Current ImpactState. Reads all prior node outputs.

    Returns:
        Partial state update with impact_report and audit_log.
    """
    change = state["regulatory_change"]
    plan = state["investigation_plan"]
    findings = state.get("execution_findings", [])
    verification = state["verification_result"]
    start_time: float = state.get("processing_start_time", time.time())
    iterations: int = state.get("executor_iterations", 1)
    audit_log: list[str] = state.get("audit_log", [])

    if LITE_MODE:
        primary_area = findings[0].area if findings else "income_calculation"
        primary_severity = findings[0].severity.value if findings else "HIGH"
        prompt = f"""Regulatory change: {change.change_title} ({change.program_type}, effective {change.effective_date}).
{change.change_description[:200]}

Replace every PLACEHOLDER with 1-5 words of relevant content. Output ONLY this JSON:
{{
  "root_cause_analysis": "PLACEHOLDER",
  "fix_recommendations": [{{
    "title": "PLACEHOLDER",
    "description": "PLACEHOLDER",
    "system_area": "{primary_area}",
    "fix_type": "code",
    "steps": ["PLACEHOLDER"],
    "effort": "M",
    "fix_complexity": "Moderate",
    "owner_hint": "engineering",
    "dependencies": []
  }}],
  "impact_analysis": {{
    "affected_modules": ["{primary_area}"],
    "calculation_changes": ["PLACEHOLDER"],
    "form_changes": [],
    "report_changes": [],
    "regulatory_deadline": "{change.effective_date}",
    "estimated_tenants_affected": null,
    "requires_data_migration": false,
    "requires_customer_notification": false
  }},
  "test_guidance": [{{
    "title": "PLACEHOLDER",
    "test_type": "boundary",
    "precondition": "PLACEHOLDER",
    "steps": ["PLACEHOLDER"],
    "expected_result": "PLACEHOLDER",
    "regulatory_reference": "{change.change_id}"
  }}],
  "effort_estimate": "M",
  "effort_reasoning": "PLACEHOLDER",
  "overall_severity": "{primary_severity}"
}}"""
    else:
        instructions = _load_instructions()
        reporter_rules = _extract_section(instructions, "## Reporter Rules")

        findings_summary = json.dumps(
            [
                {
                    "step": f.step_number_ref,
                    "area": f.area,
                    "severity": f.severity.value,
                    "current_behavior": f.current_behavior[:200],
                    "required_behavior": f.required_behavior[:200],
                }
                for f in findings
            ],
            indent=2,
        )

        prompt = f"""{reporter_rules}

REGULATORY CHANGE ({change.change_id} — {change.program_type}):
Title: {change.change_title}
Description: {change.change_description[:1500]}

EXECUTION FINDINGS SUMMARY:
{findings_summary}

VERIFICATION: coverage {verification.coverage_score:.0%}, gaps: {len(verification.gaps_found)}

Synthesize ONLY the report sections below. Do NOT echo the full investigation plan or findings.
Keep fix_recommendations to 3–6 items and test_guidance to exactly 5 concise test cases.

Respond ONLY in JSON:
{{
  "root_cause_analysis": "3-5 sentences",
  "fix_recommendations": [
    {{
      "title": "...",
      "description": "...",
      "system_area": "income_calculation",
      "fix_type": "code",
      "steps": ["step 1"],
      "effort": "M",
      "fix_complexity": "Moderate",
      "owner_hint": "engineering",
      "dependencies": []
    }}
  ],
  "impact_analysis": {{
    "affected_modules": ["..."],
    "calculation_changes": ["..."],
    "form_changes": ["..."],
    "report_changes": ["..."],
    "regulatory_deadline": "{change.effective_date}",
    "estimated_tenants_affected": null,
    "requires_data_migration": false,
    "requires_customer_notification": false
  }},
  "test_guidance": [
    {{
      "title": "...",
      "test_type": "boundary",
      "precondition": "...",
      "steps": ["..."],
      "expected_result": "...",
      "regulatory_reference": "..."
    }}
  ],
  "effort_estimate": "M",
  "effort_reasoning": "...",
  "overall_severity": "HIGH"
}}"""

    synthesis: ReporterSynthesis = _call_claude_for_json(
        prompt,
        ReporterSynthesis,
        max_tokens=ANTHROPIC_MAX_TOKENS_REPORTER,
    )

    processing_time = round(time.time() - start_time, 2)
    high_findings = [f for f in findings if f.severity.value == "HIGH"]
    test_count = len(synthesis.test_guidance)

    confidence = _compute_confidence(
        findings=findings,
        verification=verification,
        test_count=test_count,
        high_finding_count=len(high_findings),
    )

    report = ImpactReport(
        change_id=change.change_id,
        change_title=change.change_title,
        program_type=change.program_type,
        investigation_plan=plan,
        execution_findings=findings,
        verification_result=verification,
        root_cause_analysis=synthesis.root_cause_analysis,
        fix_recommendations=synthesis.fix_recommendations,
        impact_analysis=synthesis.impact_analysis,
        test_guidance=synthesis.test_guidance,
        effort_estimate=synthesis.effort_estimate,
        effort_reasoning=synthesis.effort_reasoning,
        overall_severity=synthesis.overall_severity,
        confidence=confidence,
        requires_human_review=confidence < HUMAN_REVIEW_CONFIDENCE_THRESHOLD,
        processing_time_seconds=processing_time,
        iterations=iterations,
        audit_log=audit_log
        + [
            f"[reporter] Report synthesis complete. "
            f"Severity: {synthesis.overall_severity.value}, "
            f"Effort: {synthesis.effort_estimate.value}, "
            f"Confidence: {confidence:.2f}"
        ],
    )

    # Format and write outputs
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    md_path = OUTPUTS_DIR / f"{change.change_id}_impact.md"
    json_path = OUTPUTS_DIR / f"{change.change_id}_impact.json"

    markdown_content = format_report(report)
    md_path.write_text(markdown_content, encoding="utf-8")
    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    audit_final = (
        f"[reporter] Reports written: {md_path.name}, {json_path.name}"
    )

    return {
        "impact_report": report,
        "audit_log": [audit_final],
    }


# ---------------------------------------------------------------------------
# Routing functions
# ---------------------------------------------------------------------------

def route_after_validation(state: ImpactState) -> str:
    """Route after plan validation — proceed to executor or regenerate plan.

    Args:
        state: Current ImpactState with plan_validation and executor_iterations.

    Returns:
        Node name to route to: 'executor' or 'planner'.
    """
    validation = state.get("plan_validation")
    iterations = state.get("executor_iterations", 0)

    if validation and validation.is_valid:
        return "executor"
    if iterations >= 1:
        # Proceed even with imperfect plan after one retry
        return "executor"
    return "planner"


def route_after_verification(state: ImpactState) -> str:
    """Route after verification — re-run executor for gaps or proceed to reporter.

    Args:
        state: Current ImpactState with verification_result and executor_iterations.

    Returns:
        Node name to route to: 'executor' for gap re-run, 'reporter' to finalize.
    """
    verification = state.get("verification_result")
    iterations = state.get("executor_iterations", 0)

    if (
        verification
        and verification.needs_reexecution
        and iterations < MAX_EXECUTOR_ITERATIONS
    ):
        return "executor"
    return "reporter"


# ---------------------------------------------------------------------------
# Checkpoint serialization (LangGraph msgpack allowlist)
# ---------------------------------------------------------------------------

def _checkpoint_serde_types() -> list[type]:
    """All Pydantic models and enums stored in graph checkpoints."""
    types: list[type] = []
    for obj in vars(_schema_models).values():
        if not isinstance(obj, type):
            continue
        if issubclass(obj, BaseModel) and obj is not BaseModel:
            types.append(obj)
        elif issubclass(obj, Enum) and obj is not Enum:
            types.append(obj)
    return types


_checkpoint_serde = JsonPlusSerializer(
    allowed_msgpack_modules=_checkpoint_serde_types(),
    allowed_json_modules=_checkpoint_serde_types(),
)

# ---------------------------------------------------------------------------
# Graph assembly
# ---------------------------------------------------------------------------

graph = StateGraph(ImpactState)

graph.add_node("planner", planner_node)
graph.add_node("validate_plan", validate_plan_node)
graph.add_node("executor", executor_node)
graph.add_node("verifier", verifier_node)
graph.add_node("reporter", reporter_node)

graph.set_entry_point("planner")
graph.add_edge("planner", "validate_plan")
graph.add_conditional_edges("validate_plan", route_after_validation)
graph.add_edge("executor", "verifier")
graph.add_conditional_edges("verifier", route_after_verification)
graph.add_edge("reporter", END)

STATE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
_sqlite_conn = sqlite3.connect(str(STATE_DB_PATH), check_same_thread=False)
checkpointer = SqliteSaver(_sqlite_conn, serde=_checkpoint_serde)
app = graph.compile(checkpointer=checkpointer)
