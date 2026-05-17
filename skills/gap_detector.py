# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""Execution Gap Detector skill.

Compares a completed execution finding set against the original investigation
plan to identify steps that were not addressed or were addressed insufficiently.

See skills/skill_docs/gap-detector/SKILL.md for full documentation.
"""

from schemas.models import (
    ExecutionFinding,
    Gap,
    GapReport,
    GapType,
    InvestigationPlan,
    Severity,
)


def _assess_finding_depth(
    finding: ExecutionFinding,
    step_question: str,
) -> GapType | None:
    """Assess whether a finding adequately answers the plan step question.

    Returns None if the finding is sufficient, or the gap type if insufficient.

    Args:
        finding: The ExecutionFinding to evaluate.
        step_question: The question from the plan step this finding addresses.

    Returns:
        None if finding is sufficient. GapType.SHALLOW if it lacks specific fields
        or formulas. GapType.INSUFFICIENT if it fails to address the question.
    """
    # SHALLOW: finding exists but has no specific fields or formulas
    has_fields = len(finding.affected_fields) > 0
    has_formulas = len(finding.affected_formulas) > 0

    if not has_fields and not has_formulas:
        return GapType.SHALLOW

    # INSUFFICIENT: finding does not describe current vs required behavior
    if not finding.current_behavior.strip() or not finding.required_behavior.strip():
        return GapType.INSUFFICIENT

    # INSUFFICIENT: execution path is too vague (fewer than 15 words)
    path_words = len(finding.execution_path.split())
    if path_words < 15:
        return GapType.INSUFFICIENT

    return None


def detect_gaps(
    plan: InvestigationPlan,
    findings: list[ExecutionFinding],
) -> GapReport:
    """Detect gaps between an investigation plan and executor findings.

    Compares every plan step against the accumulated findings. Classifies each
    gap as MISSING (no finding), INSUFFICIENT (finding too vague to act on),
    or SHALLOW (finding lacks specific fields/formulas).

    Args:
        plan: The InvestigationPlan that was executed.
        findings: List of ExecutionFindings produced by the executor.

    Returns:
        GapReport containing all gaps, a coverage score, and reexecution flag.
    """
    if not findings:
        gaps = [
            Gap(
                plan_step_number=step.step_number,
                gap_type=GapType.MISSING,
                description=(
                    f"Step {step.step_number} ({step.area}): No execution finding "
                    "was produced. The executor produced no output."
                ),
                importance=step.priority,
            )
            for step in plan.steps
        ]
        return GapReport(
            gaps=gaps,
            coverage_score=0.0,
            needs_reexecution=True,
        )

    # Build a lookup: step_number → list of findings
    findings_by_step: dict[int, list[ExecutionFinding]] = {}
    for finding in findings:
        findings_by_step.setdefault(finding.step_number_ref, []).append(finding)

    gaps: list[Gap] = []
    steps_with_adequate_coverage: int = 0

    for step in plan.steps:
        step_findings = findings_by_step.get(step.step_number, [])

        if not step_findings:
            gaps.append(
                Gap(
                    plan_step_number=step.step_number,
                    gap_type=GapType.MISSING,
                    description=(
                        f"Step {step.step_number} ({step.area}): No execution finding "
                        f"found. Question was: '{step.question}' — "
                        f"Expected: {step.expected_output}"
                    ),
                    importance=step.priority,
                )
            )
            continue

        # Check the best finding for this step
        best_finding = max(step_findings, key=lambda f: f.confidence)
        gap_type = _assess_finding_depth(best_finding, step.question)

        if gap_type is not None:
            gaps.append(
                Gap(
                    plan_step_number=step.step_number,
                    gap_type=gap_type,
                    description=_describe_gap(gap_type, step, best_finding),
                    importance=step.priority,
                )
            )
        else:
            steps_with_adequate_coverage += 1

    total_steps = len(plan.steps)
    coverage_score = round(steps_with_adequate_coverage / total_steps, 2) if total_steps > 0 else 0.0

    # Needs re-execution if any MISSING or INSUFFICIENT gaps exist
    actionable_gap_types = {GapType.MISSING, GapType.INSUFFICIENT}
    needs_reexecution = any(g.gap_type in actionable_gap_types for g in gaps)

    return GapReport(
        gaps=gaps,
        coverage_score=coverage_score,
        needs_reexecution=needs_reexecution,
    )


def _describe_gap(
    gap_type: GapType,
    step: object,
    finding: ExecutionFinding,
) -> str:
    """Produce a human-readable gap description for reporting.

    Args:
        gap_type: The classified gap type.
        step: The InvestigationStep that was not adequately covered.
        finding: The best ExecutionFinding found for this step.

    Returns:
        A descriptive string explaining why this gap matters.
    """
    area = getattr(step, "area", "unknown")
    step_number = getattr(step, "step_number", "?")
    question = getattr(step, "question", "")

    if gap_type == GapType.SHALLOW:
        fields_count = len(finding.affected_fields)
        formulas_count = len(finding.affected_formulas)
        return (
            f"Step {step_number} ({area}): Finding is SHALLOW — "
            f"only {fields_count} field(s) and {formulas_count} formula(s) identified. "
            "An actionable finding must name specific database fields and calculation "
            f"formulas. Question was: '{question}'"
        )

    if gap_type == GapType.INSUFFICIENT:
        return (
            f"Step {step_number} ({area}): Finding is INSUFFICIENT — "
            "current_behavior or required_behavior is missing, or execution_path "
            "is too brief to trace the impact. "
            f"Question was: '{question}'"
        )

    return (
        f"Step {step_number} ({area}): Gap of type {gap_type.value}. "
        f"Question was: '{question}'"
    )
