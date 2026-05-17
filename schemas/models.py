# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Annotated, TypedDict
import operator
from enum import Enum


def _normalize_fix_complexity(v: object) -> object:
    """Coerce fuzzy LLM complexity strings to a valid FixComplexity value.

    Maps variants like 'Moderate-High', 'High', 'Low' that Claude occasionally
    produces to the nearest valid enum member before Pydantic validates.
    """
    if isinstance(v, Enum):
        return v  # already a valid enum instance — pass through for strict-mode models
    if not isinstance(v, str):
        return v
    normalized = v.strip().lower()
    if normalized in ("simple", "low", "minimal", "trivial", "xs", "easy"):
        return "Simple"
    if normalized in ("complex", "high", "very high", "significant", "xl", "large"):
        return "Complex"
    # Any other variant (moderate, moderate-high, moderate-low, medium, …) → Moderate
    return "Moderate"


def _normalize_severity(v: object) -> object:
    """Coerce fuzzy LLM severity strings to a valid Severity value."""
    if isinstance(v, Enum):
        return v  # already a valid enum instance — pass through for strict-mode models
    if not isinstance(v, str):
        return v
    normalized = v.strip().upper()
    if normalized in ("HIGH", "CRITICAL", "SEVERE", "MAJOR"):
        return "HIGH"
    if normalized in ("LOW", "MINOR", "MINIMAL", "TRIVIAL", "INFORMATIONAL"):
        return "LOW"
    return "MEDIUM"


class Severity(str, Enum):
    """Severity level for findings and gaps."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class FixComplexity(str, Enum):
    """Complexity level of a required fix."""

    SIMPLE = "Simple"    # config change only
    MODERATE = "Moderate"  # code change required
    COMPLEX = "Complex"   # schema + code + data migration


class Effort(str, Enum):
    """T-shirt size effort estimate for a fix or full report."""

    XS = "XS"   # < 2 hours
    S = "S"    # 2–4 hours
    M = "M"    # 4–8 hours
    L = "L"    # 1–3 days
    XL = "XL"   # > 3 days


class GapType(str, Enum):
    """Classification of a gap in execution findings."""

    MISSING = "MISSING"            # no finding for this plan step
    INSUFFICIENT = "INSUFFICIENT"  # finding too vague
    SHALLOW = "SHALLOW"            # no specific fields/formulas identified


class RegulatoryChange(BaseModel):
    """Input model describing a regulatory change to be analyzed.

    Args:
        change_id: Unique identifier for this regulatory change.
        change_title: Short descriptive title.
        change_description: Plain English description of what changed.
        program_type: Regulatory program — HUD | LIHTC | HOME | RD | CTCAC | STATE.
        effective_date: ISO date string when change takes effect.
        source_url: Optional link to the official published regulation.
        system_areas: Optional list of system areas to constrain investigation.
    """

    model_config = ConfigDict(strict=True)
    change_id: str
    change_title: str
    change_description: str
    program_type: str              # HUD | LIHTC | HOME | RD | CTCAC | STATE
    effective_date: str
    source_url: str | None = None
    system_areas: list[str] | None = None   # optional scope constraint


class InvestigationStep(BaseModel):
    """A single ordered step in the investigation plan.

    Args:
        step_number: Ordinal position of this step in the plan.
        area: System area to investigate (e.g. income_calculation).
        question: Specific question the executor must answer for this step.
        expected_output: Description of what the executor should produce.
        priority: Severity-based priority for this step.
        dependencies: Step numbers this step depends on (must complete first).
    """

    step_number: int
    area: str                      # system area to investigate
    question: str                  # specific question to answer
    expected_output: str           # what executor should produce
    priority: Severity
    dependencies: list[int] = []   # step numbers this step depends on

    @field_validator("priority", mode="before")
    @classmethod
    def normalize_priority(cls, v: object) -> object:
        return _normalize_severity(v)


class InvestigationPlan(BaseModel):
    """Structured investigation plan produced by the planner node.

    Args:
        change_id: Reference to the regulatory change being analyzed.
        steps: Ordered list of investigation steps.
        total_steps: Total number of steps in the plan.
        high_priority_count: Count of HIGH priority steps.
        estimated_complexity: Overall estimated fix complexity.
        plan_rationale: Explanation of why these steps were chosen.
    """

    change_id: str
    steps: list[InvestigationStep]
    total_steps: int
    high_priority_count: int
    estimated_complexity: FixComplexity
    plan_rationale: str            # why these steps were chosen

    @field_validator("estimated_complexity", mode="before")
    @classmethod
    def normalize_complexity(cls, v: object) -> object:
        return _normalize_fix_complexity(v)


class ExecutionFinding(BaseModel):
    """A single finding produced by the executor for one plan step.

    Args:
        step_number_ref: Which plan step this finding addresses.
        area: System area that was investigated.
        execution_path: Traced path from input through processing to output.
        affected_fields: Specific data fields or database columns impacted.
        affected_formulas: Specific calculation formulas that need changing.
        affected_workflows: Workflow states or process steps impacted.
        current_behavior: What the system currently does.
        required_behavior: What it must do after the regulatory change.
        severity: Impact severity of this finding.
        fix_complexity: Estimated complexity to implement the fix.
        dependencies: Other system areas this finding depends on.
        confidence: Confidence level in this finding (0.0–1.0).
    """

    step_number_ref: int           # which plan step this addresses
    area: str
    execution_path: str            # traced path: input → processing → output
    affected_fields: list[str]     # specific data fields or DB columns
    affected_formulas: list[str]   # specific calculation formulas
    affected_workflows: list[str]  # workflow states or process steps
    current_behavior: str          # what the system does now
    required_behavior: str         # what it should do after the change
    severity: Severity
    fix_complexity: FixComplexity
    dependencies: list[str]        # other areas this finding depends on
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("severity", mode="before")
    @classmethod
    def normalize_severity(cls, v: object) -> object:
        return _normalize_severity(v)

    @field_validator("fix_complexity", mode="before")
    @classmethod
    def normalize_fix_complexity(cls, v: object) -> object:
        return _normalize_fix_complexity(v)


class Gap(BaseModel):
    """A single gap identified by the verifier or gap detector.

    Args:
        plan_step_number: Step number from the investigation plan.
        gap_type: Classification of the gap (MISSING, INSUFFICIENT, SHALLOW).
        description: Human-readable explanation of what is missing or inadequate.
        importance: Severity/importance of addressing this gap.
    """

    plan_step_number: int
    gap_type: GapType
    description: str
    importance: Severity

    @field_validator("importance", mode="before")
    @classmethod
    def normalize_importance(cls, v: object) -> object:
        return _normalize_severity(v)


class GapReport(BaseModel):
    """Summary of gaps detected by the gap_detector skill.

    Args:
        gaps: List of all gaps found.
        coverage_score: Ratio of plan steps that have findings (0.0–1.0).
        needs_reexecution: True if any MISSING or INSUFFICIENT gaps found.
    """

    gaps: list[Gap]
    coverage_score: float
    needs_reexecution: bool


class VerificationResult(BaseModel):
    """Output of the verifier node reviewing executor completeness.

    Args:
        findings_reviewed: Total number of execution findings reviewed.
        gaps_found: List of gaps identified during verification.
        coverage_score: Fraction of plan steps adequately addressed.
        needs_reexecution: Whether re-execution is required for gap steps.
        reexecution_targets: Plan step numbers the executor must re-run.
        verification_notes: Summary notes from the verifier.
        high_severity_complete: Whether all HIGH findings have sufficient detail.
    """

    findings_reviewed: int
    gaps_found: list[Gap]
    coverage_score: float
    needs_reexecution: bool
    reexecution_targets: list[int]  # plan step numbers to re-run
    verification_notes: str
    high_severity_complete: bool    # all HIGH findings have sufficient detail


class TestCase(BaseModel):
    """A single test case for validating the regulatory change impact.

    Args:
        title: Short descriptive title of the test.
        test_type: Type of test — boundary | regression | negative | happy_path.
        precondition: System state required before executing the test.
        steps: Ordered list of test execution steps.
        expected_result: Specific expected outcome with concrete values.
        regulatory_reference: The specific rule or section this test validates.
    """

    title: str
    test_type: str          # boundary | regression | negative | happy_path
    precondition: str
    steps: list[str]
    expected_result: str
    regulatory_reference: str | None  # specific rule this test validates


class FixRecommendation(BaseModel):
    """A single actionable fix recommendation from the reporter.

    Args:
        title: Short title of the recommendation.
        description: Full description of the fix.
        system_area: Which system area this fix applies to.
        fix_type: Category — config | code | schema | migration | documentation.
        steps: Ordered implementation steps.
        effort: T-shirt size effort estimate.
        fix_complexity: Technical complexity of the fix.
        owner_hint: Which team owns this fix — engineering | compliance | config | documentation.
        dependencies: Other fixes that must be done first.
    """

    title: str
    description: str
    system_area: str
    fix_type: str           # config | code | schema | migration | documentation
    steps: list[str]
    effort: Effort
    fix_complexity: FixComplexity
    owner_hint: str         # engineering | compliance | config | documentation
    dependencies: list[str] = []

    @field_validator("fix_complexity", mode="before")
    @classmethod
    def normalize_fix_complexity(cls, v: object) -> object:
        return _normalize_fix_complexity(v)


class ImpactAnalysis(BaseModel):
    """Structured analysis of the overall impact of the regulatory change.

    Args:
        affected_modules: Software modules affected by this change.
        calculation_changes: Specific calculation logic changes needed.
        form_changes: UI form or document changes required.
        report_changes: Reporting or output changes required.
        regulatory_deadline: Hard deadline to be in compliance.
        estimated_tenants_affected: Estimated count of tenants impacted.
        requires_data_migration: Whether a database migration is needed.
        requires_customer_notification: Whether customers must be notified.
    """

    affected_modules: list[str]
    calculation_changes: list[str]
    form_changes: list[str]
    report_changes: list[str]
    regulatory_deadline: str | None
    estimated_tenants_affected: int | None
    requires_data_migration: bool
    requires_customer_notification: bool


class PlanValidationResult(BaseModel):
    """Result of validating an investigation plan before execution.

    Args:
        is_valid: Whether the plan meets quality standards.
        issues: List of specific validation issues found.
        suggestions: List of suggestions to improve the plan.
        quality_score: Overall quality score from 0.0 to 1.0.
    """

    is_valid: bool
    issues: list[str]
    suggestions: list[str]
    quality_score: float


class ReporterSynthesis(BaseModel):
    """LLM-generated report sections assembled into ImpactReport in the reporter node."""

    root_cause_analysis: str
    fix_recommendations: list[FixRecommendation]
    impact_analysis: ImpactAnalysis
    test_guidance: list[TestCase]
    effort_estimate: Effort
    effort_reasoning: str
    overall_severity: Severity

    @field_validator("overall_severity", mode="before")
    @classmethod
    def normalize_overall_severity(cls, v: object) -> object:
        return _normalize_severity(v)


class ImpactReport(BaseModel):
    """Complete impact report produced at the end of the pipeline.

    Args:
        change_id: Reference to the analyzed regulatory change.
        change_title: Title of the regulatory change.
        program_type: Regulatory program type.
        investigation_plan: The plan that was executed.
        execution_findings: All findings from the executor.
        verification_result: Result of the verifier's review.
        root_cause_analysis: 3–5 sentence plain English root cause summary.
        fix_recommendations: Ordered list of actionable fix recommendations.
        impact_analysis: Structured impact analysis across the system.
        test_guidance: Test cases for validating the fix.
        effort_estimate: T-shirt size overall effort estimate.
        effort_reasoning: Explanation of the effort estimate.
        overall_severity: Highest severity across all findings.
        confidence: Overall confidence score (0.0–1.0).
        requires_human_review: True when confidence < 0.75.
        processing_time_seconds: Total wall-clock time for the pipeline run.
        iterations: Number of executor re-runs performed.
        audit_log: Chronological log of pipeline events.
    """

    model_config = ConfigDict(strict=True)
    change_id: str
    change_title: str
    program_type: str
    investigation_plan: InvestigationPlan
    execution_findings: list[ExecutionFinding]
    verification_result: VerificationResult
    root_cause_analysis: str
    fix_recommendations: list[FixRecommendation]
    impact_analysis: ImpactAnalysis
    test_guidance: list[TestCase]
    effort_estimate: Effort
    effort_reasoning: str
    overall_severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    requires_human_review: bool
    processing_time_seconds: float
    iterations: int                # how many executor re-runs were needed
    audit_log: list[str]

    @field_validator("overall_severity", mode="before")
    @classmethod
    def normalize_overall_severity(cls, v: object) -> object:
        return _normalize_severity(v)


class ImpactState(TypedDict):
    """LangGraph state shared across all pipeline nodes.

    Fields are populated progressively as the pipeline executes.
    execution_findings and audit_log use operator.add to accumulate
    across sequential steps and re-runs without overwriting.
    """

    # Input
    regulatory_change: RegulatoryChange

    # Planning phase output
    investigation_plan: InvestigationPlan | None
    plan_validation: PlanValidationResult | None

    # Execution phase output (accumulated across steps + re-runs)
    execution_findings: Annotated[list[ExecutionFinding], operator.add]

    # Verification phase output
    verification_result: VerificationResult | None
    reexecution_needed: bool
    reexecution_targets: list[int]

    # Iteration tracking
    executor_iterations: int

    # Report phase output
    impact_report: ImpactReport | None

    # Audit
    audit_log: Annotated[list[str], operator.add]
    processing_start_time: float
