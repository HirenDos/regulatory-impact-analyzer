# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""Impact Report Formatter skill.

Formats a completed ImpactReport into clean Markdown suitable for engineering
team review. Applies consistent section ordering, color-coded severity indicators,
and structured tables.

See skills/skill_docs/report-formatter/SKILL.md for full documentation.
"""

from schemas.models import (
    ExecutionFinding,
    FixRecommendation,
    ImpactReport,
    Severity,
    TestCase,
)


# Severity badge labels for Markdown (using emoji for visual scanning)
_SEVERITY_BADGE: dict[str, str] = {
    Severity.HIGH: "🔴 HIGH",
    Severity.MEDIUM: "🟡 MEDIUM",
    Severity.LOW: "🟢 LOW",
}

_EFFORT_LABEL: dict[str, str] = {
    "XS": "XS — Under 2 hours",
    "S": "S — 2–4 hours",
    "M": "M — 4–8 hours (half day)",
    "L": "L — 1–3 days",
    "XL": "XL — More than 3 days",
}


def _severity_badge(severity: Severity) -> str:
    """Return a Markdown badge string for the given severity level.

    Args:
        severity: The Severity enum value to render.

    Returns:
        A string like '🔴 HIGH' for use in Markdown tables and headings.
    """
    return _SEVERITY_BADGE.get(severity, str(severity))


def _format_executive_summary(report: ImpactReport) -> str:
    """Render the Executive Summary section.

    Args:
        report: The full ImpactReport to summarize.

    Returns:
        Markdown string for the Executive Summary section.
    """
    human_review_flag = (
        "\n> ⚠️ **Human Review Required** — confidence below 0.75 threshold."
        if report.requires_human_review
        else ""
    )

    return f"""## Executive Summary

| Field | Value |
|-------|-------|
| **Change ID** | `{report.change_id}` |
| **Title** | {report.change_title} |
| **Program** | {report.program_type} |
| **Overall Severity** | {_severity_badge(report.overall_severity)} |
| **Effort Estimate** | {_EFFORT_LABEL.get(report.effort_estimate.value, report.effort_estimate.value)} |
| **Confidence** | {report.confidence:.0%} |
| **Requires Human Review** | {'Yes ⚠️' if report.requires_human_review else 'No ✅'} |
| **Execution Iterations** | {report.iterations} |
| **Processing Time** | {report.processing_time_seconds:.1f}s |
{human_review_flag}
"""


def _format_investigation_plan(report: ImpactReport) -> str:
    """Render the Investigation Plan section as a table.

    Args:
        report: The full ImpactReport containing the plan.

    Returns:
        Markdown string for the Investigation Plan section.
    """
    plan = report.investigation_plan
    rows = []
    finding_step_refs = {f.step_number_ref for f in report.execution_findings}

    for step in plan.steps:
        status = "✅ Addressed" if step.step_number in finding_step_refs else "❌ Not Addressed"
        rows.append(
            f"| {step.step_number} | `{step.area}` | {_severity_badge(step.priority)} "
            f"| {step.question[:80]}{'...' if len(step.question) > 80 else ''} | {status} |"
        )

    table_rows = "\n".join(rows)

    return f"""## Investigation Plan

**Rationale:** {plan.plan_rationale}

| Step | Area | Priority | Question | Status |
|------|------|----------|----------|--------|
{table_rows}

> **Estimated Complexity:** {plan.estimated_complexity.value}
"""


def _format_execution_findings(report: ImpactReport) -> str:
    """Render Execution Findings grouped by severity (HIGH → MEDIUM → LOW).

    Args:
        report: The full ImpactReport containing execution findings.

    Returns:
        Markdown string for the Execution Findings section.
    """
    sections: list[str] = ["## Execution Findings\n"]

    for severity in [Severity.HIGH, Severity.MEDIUM, Severity.LOW]:
        group = [f for f in report.execution_findings if f.severity == severity]
        if not group:
            continue

        sections.append(f"### {_severity_badge(severity)} Findings\n")

        for finding in group:
            fields_list = "\n".join(f"  - `{field}`" for field in finding.affected_fields)
            formulas_list = "\n".join(f"  - `{formula}`" for formula in finding.affected_formulas)
            workflows_list = "\n".join(f"  - {wf}" for wf in finding.affected_workflows)
            deps_list = ", ".join(f"`{d}`" for d in finding.dependencies) or "None"

            sections.append(f"""#### Step {finding.step_number_ref}: `{finding.area}`

**Execution Path:**
> {finding.execution_path}

**Affected Fields:**
{fields_list or "  - (none identified)"}

**Affected Formulas:**
{formulas_list or "  - (none identified)"}

**Affected Workflows:**
{workflows_list or "  - (none identified)"}

| Attribute | Value |
|-----------|-------|
| **Current Behavior** | {finding.current_behavior} |
| **Required Behavior** | {finding.required_behavior} |
| **Fix Complexity** | {finding.fix_complexity.value} |
| **Confidence** | {finding.confidence:.0%} |
| **Dependencies** | {deps_list} |

""")

    return "\n".join(sections)


def _format_verification_results(report: ImpactReport) -> str:
    """Render the Verification Results section.

    Args:
        report: The full ImpactReport containing verification results.

    Returns:
        Markdown string for the Verification Results section.
    """
    vr = report.verification_result
    reexec_label = "Yes — re-execution was triggered" if vr.needs_reexecution else "No"
    high_complete_label = "✅ Yes" if vr.high_severity_complete else "⚠️ No — review HIGH findings"

    gaps_section = ""
    if vr.gaps_found:
        gap_rows = "\n".join(
            f"| {g.plan_step_number} | `{g.gap_type.value}` | "
            f"{_severity_badge(g.importance)} | {g.description[:100]}... |"
            if len(g.description) > 100
            else f"| {g.plan_step_number} | `{g.gap_type.value}` | "
            f"{_severity_badge(g.importance)} | {g.description} |"
            for g in vr.gaps_found
        )
        gaps_section = f"""
**Gaps Found:**

| Step | Gap Type | Importance | Description |
|------|----------|------------|-------------|
{gap_rows}
"""
    else:
        gaps_section = "\n✅ **No gaps found** — all plan steps have adequate findings.\n"

    return f"""## Verification Results

| Metric | Value |
|--------|-------|
| **Findings Reviewed** | {vr.findings_reviewed} |
| **Coverage Score** | {vr.coverage_score:.0%} |
| **Re-execution Required** | {reexec_label} |
| **HIGH Severity Complete** | {high_complete_label} |

**Verification Notes:** {vr.verification_notes}
{gaps_section}
"""


def _format_root_cause(report: ImpactReport) -> str:
    """Render the Root Cause Analysis section.

    Args:
        report: The full ImpactReport.

    Returns:
        Markdown string for the Root Cause Analysis section.
    """
    return f"""## Root Cause Analysis

{report.root_cause_analysis}
"""


def _format_fix_recommendations(report: ImpactReport) -> str:
    """Render Fix Recommendations ordered by effort (simple first).

    Args:
        report: The full ImpactReport containing fix recommendations.

    Returns:
        Markdown string for the Fix Recommendations section.
    """
    sections: list[str] = ["## Fix Recommendations\n"]

    complexity_order = {"Simple": 0, "Moderate": 1, "Complex": 2}
    sorted_recs: list[FixRecommendation] = sorted(
        report.fix_recommendations,
        key=lambda r: complexity_order.get(r.fix_complexity.value, 9),
    )

    for i, rec in enumerate(sorted_recs, start=1):
        steps_list = "\n".join(f"  {j}. {step}" for j, step in enumerate(rec.steps, start=1))
        deps_list = ", ".join(rec.dependencies) if rec.dependencies else "None"

        sections.append(f"""### {i}. {rec.title}

| Attribute | Value |
|-----------|-------|
| **System Area** | `{rec.system_area}` |
| **Fix Type** | `{rec.fix_type}` |
| **Complexity** | {rec.fix_complexity.value} |
| **Effort** | {_EFFORT_LABEL.get(rec.effort.value, rec.effort.value)} |
| **Owner** | {rec.owner_hint} |
| **Dependencies** | {deps_list} |

**Description:** {rec.description}

**Implementation Steps:**
{steps_list}

""")

    return "\n".join(sections)


def _format_impact_analysis(report: ImpactReport) -> str:
    """Render the Impact Analysis section as structured tables.

    Args:
        report: The full ImpactReport containing the impact analysis.

    Returns:
        Markdown string for the Impact Analysis section.
    """
    ia = report.impact_analysis
    modules_list = "\n".join(f"- `{m}`" for m in ia.affected_modules)
    calc_list = "\n".join(f"- {c}" for c in ia.calculation_changes)
    form_list = "\n".join(f"- {f}" for f in ia.form_changes)
    report_list = "\n".join(f"- {r}" for r in ia.report_changes)

    tenants = (
        f"{ia.estimated_tenants_affected:,}" if ia.estimated_tenants_affected else "Unknown"
    )
    deadline = ia.regulatory_deadline or "Not specified"
    migration = "Yes ⚠️" if ia.requires_data_migration else "No ✅"
    notify = "Yes ⚠️" if ia.requires_customer_notification else "No ✅"

    return f"""## Impact Analysis

| Metric | Value |
|--------|-------|
| **Regulatory Deadline** | {deadline} |
| **Estimated Tenants Affected** | {tenants} |
| **Requires Data Migration** | {migration} |
| **Requires Customer Notification** | {notify} |

**Affected Modules:**
{modules_list or "- (none identified)"}

**Calculation Changes Required:**
{calc_list or "- (none identified)"}

**Form Changes Required:**
{form_list or "- (none identified)"}

**Report Changes Required:**
{report_list or "- (none identified)"}
"""


def _format_test_guidance(report: ImpactReport) -> str:
    """Render Test Guidance as a structured table.

    Args:
        report: The full ImpactReport containing test cases.

    Returns:
        Markdown string for the Test Guidance section.
    """
    sections: list[str] = [
        "## Test Guidance\n",
        f"> **{len(report.test_guidance)} test cases** covering the regulatory change.\n",
    ]

    type_order = {"boundary": 0, "negative": 1, "regression": 2, "happy_path": 3}
    sorted_tests: list[TestCase] = sorted(
        report.test_guidance,
        key=lambda t: type_order.get(t.test_type, 9),
    )

    for i, test in enumerate(sorted_tests, start=1):
        steps_list = "\n".join(f"  {j}. {step}" for j, step in enumerate(test.steps, start=1))
        ref = test.regulatory_reference or "N/A"

        sections.append(f"""### Test {i}: {test.title}

| Attribute | Value |
|-----------|-------|
| **Type** | `{test.test_type}` |
| **Regulatory Reference** | {ref} |

**Precondition:** {test.precondition}

**Steps:**
{steps_list}

**Expected Result:** {test.expected_result}

""")

    return "\n".join(sections)


def _format_effort_estimate(report: ImpactReport) -> str:
    """Render the Effort Estimate section with breakdown.

    Args:
        report: The full ImpactReport.

    Returns:
        Markdown string for the Effort Estimate section.
    """
    complexity_counts: dict[str, int] = {"Simple": 0, "Moderate": 0, "Complex": 0}
    for rec in report.fix_recommendations:
        key = rec.fix_complexity.value
        complexity_counts[key] = complexity_counts.get(key, 0) + 1

    return f"""## Effort Estimate

**Overall Estimate: {report.effort_estimate.value}** — {_EFFORT_LABEL.get(report.effort_estimate.value, "")}

**Reasoning:** {report.effort_reasoning}

| Complexity | Count |
|------------|-------|
| Simple (config change) | {complexity_counts['Simple']} |
| Moderate (code change) | {complexity_counts['Moderate']} |
| Complex (schema + code + migration) | {complexity_counts['Complex']} |
"""


def _format_audit_log(report: ImpactReport) -> str:
    """Render the Audit Log section.

    Args:
        report: The full ImpactReport containing the audit log.

    Returns:
        Markdown string for the Audit Log section.
    """
    log_lines = "\n".join(f"- {entry}" for entry in report.audit_log)
    return f"""## Audit Log

<details>
<summary>Pipeline execution events ({len(report.audit_log)} entries)</summary>

{log_lines}

</details>
"""


def format_report(report: ImpactReport) -> str:
    """Format a completed ImpactReport into review-ready Markdown.

    Applies consistent section ordering as defined in SKILL.md:
      1. Executive Summary
      2. Investigation Plan
      3. Execution Findings (HIGH → MEDIUM → LOW)
      4. Verification Results
      5. Root Cause Analysis
      6. Fix Recommendations (simple → complex)
      7. Impact Analysis
      8. Test Guidance
      9. Effort Estimate
      10. Audit Log

    Args:
        report: A fully populated ImpactReport instance.

    Returns:
        A Markdown string ready for writing to outputs/{change_id}_impact.md.
    """
    header = (
        f"# Impact Report: {report.change_title}\n\n"
        f"**Program:** {report.program_type} | "
        f"**Change ID:** `{report.change_id}` | "
        f"**Severity:** {_severity_badge(report.overall_severity)}\n\n"
        f"---\n"
    )

    sections = [
        header,
        _format_executive_summary(report),
        _format_investigation_plan(report),
        _format_execution_findings(report),
        _format_verification_results(report),
        _format_root_cause(report),
        _format_fix_recommendations(report),
        _format_impact_analysis(report),
        _format_test_guidance(report),
        _format_effort_estimate(report),
        _format_audit_log(report),
    ]

    return "\n---\n".join(sections)
