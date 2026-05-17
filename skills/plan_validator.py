# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""Investigation Plan Validator skill.

Validates that a generated investigation plan meets quality standards before
execution begins. Prevents the executor from running against a malformed plan.

See skills/skill_docs/plan-validator/SKILL.md for full documentation.
"""

from schemas.models import (
    InvestigationPlan,
    PlanValidationResult,
    Severity,
)
from config.settings import (
    PLAN_MIN_STEPS,
    PLAN_MAX_STEPS,
    PLAN_ABSOLUTE_MAX_STEPS,
    SYSTEM_AREAS,
    SYSTEM_AREA_ORDERING,
    PLAN_MIN_QUALITY_SCORE,
)


class EmptyPlanError(ValueError):
    """Raised when an investigation plan has zero steps."""


class PlanTooLargeError(ValueError):
    """Raised when an investigation plan exceeds the absolute maximum step count."""


def _score_question_specificity(question: str) -> float:
    """Score how specific a question is on a 0.0–1.0 scale.

    Detects generic, low-value questions that do not constrain the executor.

    Args:
        question: The question text from an InvestigationStep.

    Returns:
        A float between 0.0 (completely generic) and 1.0 (highly specific).
    """
    generic_phrases = [
        "investigate compliance",
        "check for issues",
        "look at",
        "review the",
        "examine the",
        "investigate the",
        "check the",
        "analyze the",
    ]
    lower = question.lower()
    for phrase in generic_phrases:
        if lower.startswith(phrase) or lower == phrase:
            return 0.3

    # Reward questions that name specific fields, formulas, or workflows
    specificity_markers = [
        "threshold", "formula", "field", "column", "calculation",
        "workflow state", "form field", "validation rule", "endpoint",
        "api", "table", "model", "certification", "recertification",
        "trace", "identify the specific", "which specific",
    ]
    score = 0.6
    for marker in specificity_markers:
        if marker in lower:
            score = min(score + 0.1, 1.0)
    return score


def _check_logical_ordering(plan: InvestigationPlan) -> list[str]:
    """Check that steps are ordered following the canonical area dependency chain.

    Args:
        plan: The InvestigationPlan to evaluate.

    Returns:
        A list of ordering issue descriptions (empty if ordering is acceptable).
    """
    issues: list[str] = []
    seen_order_indices: list[int] = []

    for step in plan.steps:
        canonical_order = SYSTEM_AREA_ORDERING.get(step.area)
        if canonical_order is not None:
            seen_order_indices.append(canonical_order)

    if seen_order_indices != sorted(seen_order_indices):
        issues.append(
            "Steps are not in dependency order — data_models and income_calculation "
            "should precede certification_workflow, ui_forms should come last."
        )
    return issues


def validate_plan(plan: InvestigationPlan) -> PlanValidationResult:
    """Validate an investigation plan against all quality standards.

    Performs six checks:
      1. Step count is between PLAN_MIN_STEPS and PLAN_MAX_STEPS
      2. Every step has all required fields populated
      3. No unjustified duplicate areas
      4. At least one HIGH priority step exists
      5. Steps are logically ordered by dependency chain
      6. Questions are specific (not generic filler text)

    Args:
        plan: The InvestigationPlan to validate.

    Returns:
        PlanValidationResult with is_valid, issues, suggestions, and quality_score.

    Raises:
        EmptyPlanError: When plan.steps is empty (0 steps).
        PlanTooLargeError: When plan.steps has more than PLAN_ABSOLUTE_MAX_STEPS.
    """
    if len(plan.steps) == 0:
        raise EmptyPlanError(
            f"Investigation plan for change_id='{plan.change_id}' has 0 steps. "
            "The planner must produce at least 1 step."
        )

    if len(plan.steps) > PLAN_ABSOLUTE_MAX_STEPS:
        raise PlanTooLargeError(
            f"Plan has {len(plan.steps)} steps which exceeds the absolute maximum "
            f"of {PLAN_ABSOLUTE_MAX_STEPS}. Split the investigation into phases."
        )

    issues: list[str] = []
    suggestions: list[str] = []
    penalty: float = 0.0

    # --- Check 1: Step count range ---
    if len(plan.steps) < PLAN_MIN_STEPS:
        issues.append(
            f"Plan has only {len(plan.steps)} step(s); minimum is {PLAN_MIN_STEPS}. "
            "Narrow plans miss system areas and produce incomplete impact analysis."
        )
        penalty += 0.20
    elif len(plan.steps) > PLAN_MAX_STEPS:
        issues.append(
            f"Plan has {len(plan.steps)} steps; recommended maximum is {PLAN_MAX_STEPS}. "
            "Consider merging related steps to keep execution focused."
        )
        penalty += 0.10

    # --- Check 2: Required fields on every step ---
    for step in plan.steps:
        if not step.question.strip():
            issues.append(f"Step {step.step_number}: question field is empty.")
            penalty += 0.15
        if not step.expected_output.strip():
            issues.append(f"Step {step.step_number}: expected_output field is empty.")
            penalty += 0.10
        if step.area not in SYSTEM_AREAS:
            suggestions.append(
                f"Step {step.step_number}: area='{step.area}' is not a canonical "
                f"system area. Recognized areas: {', '.join(SYSTEM_AREAS)}"
            )

    # --- Check 3: Duplicate areas ---
    area_counts: dict[str, int] = {}
    for step in plan.steps:
        area_counts[step.area] = area_counts.get(step.area, 0) + 1

    for area, count in area_counts.items():
        if count > 2:
            issues.append(
                f"Area '{area}' appears {count} times — at most 2 occurrences "
                "are justified (e.g. rent and certification both touching income_calculation)."
            )
            penalty += 0.05 * (count - 2)

    # --- Check 4: At least one HIGH priority step ---
    high_steps = [s for s in plan.steps if s.priority == Severity.HIGH]
    if not high_steps:
        issues.append(
            "No HIGH priority steps found. Every regulatory change should have "
            "at least one HIGH priority investigation step."
        )
        penalty += 0.20
        suggestions.append(
            "Set the primary impacted area (e.g. income_calculation or "
            "certification_workflow) to HIGH priority."
        )

    # --- Check 5: Logical ordering ---
    ordering_issues = _check_logical_ordering(plan)
    for oi in ordering_issues:
        suggestions.append(oi)
        penalty += 0.05

    # --- Check 6: Question specificity ---
    low_specificity_steps: list[int] = []
    for step in plan.steps:
        score = _score_question_specificity(step.question)
        if score < 0.5:
            low_specificity_steps.append(step.step_number)
            penalty += 0.08

    if low_specificity_steps:
        issues.append(
            f"Steps {low_specificity_steps} have generic questions. Questions must "
            "be specific — name the formula, field, or workflow state to investigate."
        )
        suggestions.append(
            "Example of specific question: 'Trace the income calculation for HOME "
            "program in the certification workflow — identify the specific formula "
            "and AMI threshold fields used in the TIC form.'"
        )

    # --- Compute quality score ---
    quality_score = max(0.0, round(1.0 - penalty, 2))
    is_valid = quality_score >= PLAN_MIN_QUALITY_SCORE and len(issues) == 0

    return PlanValidationResult(
        is_valid=is_valid,
        issues=issues,
        suggestions=suggestions,
        quality_score=quality_score,
    )
