# Cursor AI Scaffold Instructions
# Project 6: Regulatory Change Impact Analyzer
# Pattern: Plan-and-Execute Agent (Planner → Executor → Verifier)
# Framework: LangGraph + Claude API + Python
# Architecture: Planner decomposes regulatory change → Executor traces impact
#               across system → Verifier confirms completeness → Report generated

---

## CONTEXT FOR CURSOR

You are scaffolding a production-grade AI agent project for a GitHub portfolio.
The developer has 19+ years in Affordable Housing and Compliance software and is
showcasing AI-native engineering skills for job search purposes.

This project demonstrates the **Plan-and-Execute Agent pattern** using LangGraph.
A regulatory change description (e.g. "HUD updated income calculation rules for
HOME program") is processed by three sequential agents:

1. PLANNER: Reads the regulatory change, generates a structured investigation plan
   with specific steps — which system areas to investigate, what rules changed,
   what workflows are affected
2. EXECUTOR: Runs each investigation step, tracing execution paths end-to-end
   through affected workflows, data models, calculation logic, and integrations
3. VERIFIER: Reviews the executor's findings for completeness — checks that all
   affected areas were investigated, flags gaps, confirms findings are actionable
4. REPORTER: Produces root cause analysis, fix recommendations, impact analysis,
   and test guidance in a review-ready format

This is a SINGLE AGENT project with three internal sequential phases.
Use: Agent.md + INSTRUCTIONS.md + SKILL.md pattern. No AGENTS.md needed.

Do NOT simplify. Do NOT use placeholder logic. Build real, working code.

---

## WHAT THIS SYSTEM DOES AND WHY IT MATTERS

When HUD, IRS, state agencies, or CTCAC publish regulatory changes, affordable
housing software teams must:
1. Understand exactly what changed in the regulation
2. Identify every system area affected (calculations, workflows, forms, reports)
3. Trace execution paths to find all impacted code paths
4. Produce root cause + fix guidance + test cases for engineering
5. Estimate scope and effort

This currently takes senior engineers 4–8 hours of manual investigation per
regulatory change. This agent automates the investigation and produces a
review-ready impact report in minutes.

Real regulatory changes this system is designed for:
- HUD income calculation rule updates (e.g. cryptocurrency, gig economy income)
- LIHTC AMI threshold updates (annual HCD table updates)
- CTCAC compliance manual revisions (student rules, utility allowances)
- HOME program income and rent limit changes
- RD 3560 handbook updates (rural development)
- State-level affordable housing regulation changes

---

## PLAN-AND-EXECUTE PATTERN — WHY IT MATTERS

Most agents just "respond" to a prompt. Plan-and-Execute separates:

PLANNER — strategic thinking:
  "What do I need to investigate to fully understand this change?"
  Produces a structured, ordered list of investigation steps BEFORE executing any

EXECUTOR — tactical investigation:
  Runs each step from the plan, traces system impact, accumulates findings
  Each step builds on prior findings — order matters

VERIFIER — quality control:
  "Did the executor miss anything? Are the findings complete and actionable?"
  Adds gap analysis and flags low-confidence areas for human review

This separation is what makes the output trustworthy enough for an engineer
to act on — the verifier is the equivalent of a code review on the findings.

---

## AGENT DOCUMENTATION TO CREATE

### File: `Agent.md` (repo root)
```markdown
# Agent.md — Regulatory Change Impact Analyzer

## Who I am
I am a Plan-and-Execute agent that analyzes the impact of regulatory changes
on affordable housing software systems. Given a regulatory change description,
I produce a structured investigation plan, execute each step to trace system
impact, verify completeness, and deliver a review-ready impact report.

## My design pattern
Plan-and-Execute: Planner → Executor → Verifier → Reporter
Each phase is a distinct LangGraph node with a specific role.
The planner's output constrains the executor.
The verifier's output constrains the reporter.

## My source of regulatory knowledge
I reason from the regulatory change description provided as input.
I do not have a vector store or external knowledge base in this project.
For deep regulatory Q&A, see Project 2 (CTCAC Compliance RAG Agent).

## My inputs
- change_id: str
- change_title: str
- change_description: str        (plain English description of what changed)
- program_type: str              (HUD | LIHTC | HOME | RD | CTCAC | STATE)
- effective_date: str
- source_url: str | None         (link to official regulation if available)
- system_areas: list[str] | None (optional: constrain investigation to these areas)

## My outputs
ImpactReport:
  - change_id: str
  - investigation_plan: InvestigationPlan
  - execution_findings: list[ExecutionFinding]
  - verification_result: VerificationResult
  - root_cause_analysis: str
  - fix_recommendations: list[FixRecommendation]
  - impact_analysis: ImpactAnalysis
  - test_guidance: list[TestCase]
  - effort_estimate: str           (XS | S | M | L | XL)
  - confidence: float
  - requires_human_review: bool
  - processing_time_seconds: float

## My constraints
- NEVER skip the planning phase — always generate a plan before executing
- NEVER skip the verification phase — always verify before reporting
- NEVER produce fix recommendations without tracing the execution path
- If verifier finds gaps: executor must re-run for those gaps (one retry max)
- Confidence < 0.75 triggers requires_human_review=True
- All findings must cite the specific system area and workflow affected
```

---

### File: `INSTRUCTIONS.md` (repo root)
```markdown
# INSTRUCTIONS.md — Regulatory Impact Analyzer Behavioral Rules

## Core Behavioral Rules
1. ALWAYS generate an investigation plan before any execution step
2. Plan steps must be specific and ordered — not generic ("investigate compliance")
   but precise ("Trace income calculation for HOME program in the certification
   workflow — identify the specific formula and data fields used")
3. NEVER execute a step not in the plan — if new areas emerge, add them to plan
4. Each execution finding must include: system area, affected workflow,
   data fields/models impacted, execution path traced, severity
5. Verifier must check EVERY step in the plan was addressed by executor
6. If a plan step has no executor finding: flag as GAP, add to gaps list
7. Reporter synthesizes ALL findings — never selectively omit low-severity ones
8. Confidence scoring:
   - Start at 1.0
   - Each unresolved gap: -0.15
   - Each low-confidence execution finding: -0.10
   - Each missing test case for HIGH severity finding: -0.10

## Planner Rules
Generate 4–8 investigation steps. Each step must specify:
  - step_number: int
  - area: str            (which system area to investigate)
  - question: str        (what specific question to answer)
  - expected_output: str (what the executor should produce for this step)
  - priority: HIGH | MEDIUM | LOW

System areas to investigate (as relevant to the regulatory change):
  - income_calculation    (income limits, AMI thresholds, asset calculations)
  - rent_calculation      (gross rent, utility allowances, HAP amounts)
  - certification_workflow (TIC processing, form submission, recertification)
  - voucher_processing    (HAP payments, special claims, OARQ)
  - reporting             (HUD reports, IRS forms, state agency submissions)
  - data_models           (database fields, schema changes needed)
  - integrations          (HUD TRACS, state agency APIs, third-party systems)
  - ui_forms              (on-screen fields, labels, validation rules)

## Executor Rules
For each plan step:
  1. State which plan step you are addressing (step_number reference)
  2. Trace the execution path: input → processing → output for that area
  3. Identify specific data fields, formulas, or workflow states affected
  4. Assess severity: HIGH (blocking/incorrect output) | MEDIUM (partial impact)
     | LOW (cosmetic/display only)
  5. Note any dependencies on other system areas
  6. Estimate fix complexity: Simple (config change) | Moderate (code change)
     | Complex (schema + code + migration)

## Verifier Rules
1. Check each plan step has a corresponding execution finding
2. For each gap (missing finding): describe what was missed and why it matters
3. Check that HIGH severity findings have detailed enough fix guidance
4. Check that test cases cover the regulatory change's edge cases
5. Flag: student rule changes always need edge case tests
6. Flag: AMI threshold changes always need boundary value tests
7. If gaps found: return needs_reexecution=True with specific gap descriptions

## Reporter Rules
1. root_cause_analysis: 3–5 sentences. Plain English. What changed in the
   regulation, what system behavior is currently wrong, what needs to change.
2. fix_recommendations: ordered by effort (simple first). Each has:
   - title, description, system_area, fix_type, steps, effort, owner_hint
3. impact_analysis: affected modules, calculation changes, form changes,
   regulatory deadline (if known), tenant impact estimate
4. test_guidance: minimum 5 test cases. Must include:
   - At least 1 boundary value test (edge of income limit)
   - At least 1 regression test (existing behavior still correct)
   - At least 1 negative test (invalid input handled correctly)
5. effort_estimate: based on sum of fix complexities across all findings

## Guard Rails
- NEVER recommend a fix that modifies income limit dollar amounts directly —
  these come from published HUD/HCD tables, not hardcoded values
- NEVER produce test cases without specific expected values
- NEVER estimate "Unknown" effort — always commit to XS/S/M/L/XL with reasoning
- If regulatory change description is fewer than 50 words: flag as insufficient
  context and request more detail before proceeding
```

---

### File: `skills/skill_docs/plan-validator/SKILL.md`
```markdown
# SKILL: Investigation Plan Validator

## What I can do
Validate that a generated investigation plan meets quality standards before
execution begins. Prevents the executor from running against a malformed plan.

## Validation checks
1. Plan has between 4 and 8 steps (not too narrow, not too broad)
2. Each step has: step_number, area, question, expected_output, priority
3. No duplicate areas unless justified (e.g. income_calculation appears
   twice if both rent and certification are affected differently)
4. At least one HIGH priority step exists
5. Steps are logically ordered (data_models before ui_forms, etc.)
6. Questions are specific — not generic

## How to use me
from skills.plan_validator import validate_plan
result: PlanValidationResult = validate_plan(plan: InvestigationPlan) -> PlanValidationResult

PlanValidationResult:
  - is_valid: bool
  - issues: list[str]
  - suggestions: list[str]
  - quality_score: float   (0.0–1.0)

## Failure modes
- Plan with 0 steps: raises EmptyPlanError
- Plan with >10 steps: raises PlanTooLargeError (split into phases)
```

---

### File: `skills/skill_docs/gap-detector/SKILL.md`
```markdown
# SKILL: Execution Gap Detector

## What I can do
Compare a completed execution finding set against the original investigation
plan to identify steps that were not addressed or were addressed insufficiently.

## Gap types
- MISSING: Plan step has no corresponding execution finding
- INSUFFICIENT: Finding exists but does not answer the plan step question
- SHALLOW: Finding traces execution path but does not identify specific
  data fields or formulas (too vague to act on)

## How to use me
from skills.gap_detector import detect_gaps
result: GapReport = detect_gaps(
    plan: InvestigationPlan,
    findings: list[ExecutionFinding]
) -> GapReport

GapReport:
  - gaps: list[Gap]
  - coverage_score: float    (findings / plan_steps)
  - needs_reexecution: bool  (True if any MISSING or INSUFFICIENT gaps)

## Failure modes
- Empty findings list: all steps marked MISSING, needs_reexecution=True
```

---

### File: `skills/skill_docs/report-formatter/SKILL.md`
```markdown
# SKILL: Impact Report Formatter

## What I can do
Format a completed ImpactReport into clean Markdown suitable for
engineering team review. Applies consistent section ordering,
color-coded severity indicators, and structured tables.

## Output sections (always in this order)
1. Executive Summary (change title, program, effective date, overall severity)
2. Investigation Plan (table: step, area, priority, status)
3. Execution Findings (grouped by severity: HIGH → MEDIUM → LOW)
4. Verification Results (gaps found, coverage score)
5. Root Cause Analysis
6. Fix Recommendations (ordered by effort: simple first)
7. Impact Analysis (table)
8. Test Guidance (table: title, precondition, steps, expected result)
9. Effort Estimate with breakdown

## How to use me
from skills.report_formatter import format_report
markdown: str = format_report(report: ImpactReport) -> str
```

---

## PROJECT STRUCTURE TO SCAFFOLD

```
06-regulatory-impact-analyzer/
│
├── Agent.md                           ← Single agent self-description
├── INSTRUCTIONS.md                    ← Behavioral rules (loaded at runtime)
├── LICENSE                            ← Proprietary license (Hiren Doshi)
├── README.md                          ← Mermaid diagrams + usage
├── pyproject.toml
├── .env.example
├── .gitignore
│
├── skills/
│   ├── plan_validator.py
│   ├── gap_detector.py
│   ├── report_formatter.py
│   └── skill_docs/
│       ├── plan-validator/SKILL.md
│       ├── gap-detector/SKILL.md
│       └── report-formatter/SKILL.md
│
├── graph/
│   └── pipeline.py                    ← LangGraph StateGraph: plan→execute→verify→report
│
├── schemas/
│   └── models.py                      ← All Pydantic models
│
├── config/
│   └── settings.py
│
├── sample_changes/
│   ├── change_home_income_limits.json
│   ├── change_lihtc_student_rule.json
│   ├── change_hud_crypto_income.json
│   ├── change_ctcac_utility_allowance.json
│   └── change_rd_asset_calculation.json
│
├── outputs/                           ← Impact reports land here (gitignored)
│   └── .gitkeep
│
├── state/                             ← LangGraph checkpoints (gitignored)
│   └── .gitkeep
│
└── main.py                            ← CLI entry point
```

---

## LICENSE FILE TO CREATE

Create a file named `LICENSE` (no extension) at the repo root with EXACTLY
this content — do not modify or reformat:

```
Proprietary Software License
Copyright (c) 2026 Hiren Doshi. All rights reserved.

1. Grant of Limited Permission
   You may view this repository and run the software locally for personal,
   educational, and portfolio evaluation purposes only.

2. Restrictions
   Without prior written permission from Hiren Doshi, you may not:
   - Use this software or any derivative work for commercial purposes;
   - Sell, sublicense, rent, or lease the software or outputs;
   - Redistribute source or binaries except as required by law;
   - Remove or alter copyright notices.

3. No Warranty
   This software is provided "as is" without warranty of any kind, express or
   implied, including but not limited to warranties of merchantability, fitness
   for a particular purpose, and non-infringement. In no event shall the
   copyright holder be liable for any claim, damages, or other liability arising
   from use of this software.

4. Contact
   For licensing inquiries, contact the repository owner via GitHub:
   https://github.com/HirenDos
```

Add this license header to the top of EVERY .py file:
```python
# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.
```

---

## SCHEMAS — `schemas/models.py`

```python
# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated, TypedDict
import operator
from enum import Enum

class Severity(str, Enum):
    HIGH   = "HIGH"
    MEDIUM = "MEDIUM"
    LOW    = "LOW"

class FixComplexity(str, Enum):
    SIMPLE   = "Simple"    # config change only
    MODERATE = "Moderate"  # code change required
    COMPLEX  = "Complex"   # schema + code + data migration

class Effort(str, Enum):
    XS = "XS"   # < 2 hours
    S  = "S"    # 2–4 hours
    M  = "M"    # 4–8 hours
    L  = "L"    # 1–3 days
    XL = "XL"   # > 3 days

class GapType(str, Enum):
    MISSING      = "MISSING"       # no finding for this plan step
    INSUFFICIENT = "INSUFFICIENT"  # finding too vague
    SHALLOW      = "SHALLOW"       # no specific fields/formulas identified

class RegulatoryChange(BaseModel):
    model_config = ConfigDict(strict=True)
    change_id: str
    change_title: str
    change_description: str
    program_type: str              # HUD | LIHTC | HOME | RD | CTCAC | STATE
    effective_date: str
    source_url: str | None = None
    system_areas: list[str] | None = None   # optional scope constraint

class InvestigationStep(BaseModel):
    step_number: int
    area: str                      # system area to investigate
    question: str                  # specific question to answer
    expected_output: str           # what executor should produce
    priority: Severity
    dependencies: list[int] = []   # step numbers this step depends on

class InvestigationPlan(BaseModel):
    change_id: str
    steps: list[InvestigationStep]
    total_steps: int
    high_priority_count: int
    estimated_complexity: FixComplexity
    plan_rationale: str            # why these steps were chosen

class ExecutionFinding(BaseModel):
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

class Gap(BaseModel):
    plan_step_number: int
    gap_type: GapType
    description: str
    importance: Severity

class GapReport(BaseModel):
    gaps: list[Gap]
    coverage_score: float
    needs_reexecution: bool

class VerificationResult(BaseModel):
    findings_reviewed: int
    gaps_found: list[Gap]
    coverage_score: float
    needs_reexecution: bool
    reexecution_targets: list[int]  # plan step numbers to re-run
    verification_notes: str
    high_severity_complete: bool    # all HIGH findings have sufficient detail

class TestCase(BaseModel):
    title: str
    test_type: str          # boundary | regression | negative | happy_path
    precondition: str
    steps: list[str]
    expected_result: str
    regulatory_reference: str | None  # specific rule this test validates

class FixRecommendation(BaseModel):
    title: str
    description: str
    system_area: str
    fix_type: str           # config | code | schema | migration | documentation
    steps: list[str]
    effort: Effort
    fix_complexity: FixComplexity
    owner_hint: str         # engineering | compliance | config | documentation
    dependencies: list[str] = []

class ImpactAnalysis(BaseModel):
    affected_modules: list[str]
    calculation_changes: list[str]
    form_changes: list[str]
    report_changes: list[str]
    regulatory_deadline: str | None
    estimated_tenants_affected: int | None
    requires_data_migration: bool
    requires_customer_notification: bool

class PlanValidationResult(BaseModel):
    is_valid: bool
    issues: list[str]
    suggestions: list[str]
    quality_score: float

class ImpactReport(BaseModel):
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

# LangGraph State
class ImpactState(TypedDict):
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
```

---

## GRAPH — `graph/pipeline.py`

```python
# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver

graph = StateGraph(ImpactState)

graph.add_node("planner",    planner_node)
graph.add_node("validate_plan", validate_plan_node)
graph.add_node("executor",   executor_node)
graph.add_node("verifier",   verifier_node)
graph.add_node("reporter",   reporter_node)

graph.set_entry_point("planner")
graph.add_edge("planner",      "validate_plan")

# If plan is invalid, regenerate (max 1 retry)
def route_after_validation(state: ImpactState) -> str:
    if state["plan_validation"].is_valid:
        return "executor"
    if state["executor_iterations"] >= 1:
        return "executor"   # proceed even with imperfect plan after 1 retry
    return "planner"        # regenerate plan

graph.add_conditional_edges("validate_plan", route_after_validation)
graph.add_edge("executor", "verifier")

# If verifier finds gaps, re-run executor for gap steps (max 1 re-run)
def route_after_verification(state: ImpactState) -> str:
    if state["verification_result"].needs_reexecution and \
       state["executor_iterations"] < 2:
        return "executor"   # re-run for gap steps only
    return "reporter"       # proceed to report regardless after max iterations

graph.add_conditional_edges("verifier", route_after_verification)
graph.add_edge("reporter", END)

checkpointer = SqliteSaver.from_conn_string("state/impact.db")
app = graph.compile(checkpointer=checkpointer)
```

### Node specifications:

**`planner_node`**
- Load INSTRUCTIONS.md planner section at runtime
- Build prompt:
  ```
  REGULATORY CHANGE:
  Title: {change_title}
  Program: {program_type}
  Effective Date: {effective_date}
  Description: {change_description}
  Source: {source_url or "Not provided"}
  Constrain to areas: {system_areas or "All areas"}

  Generate an investigation plan with 4–8 steps.
  Each step: step_number, area, question, expected_output, priority, dependencies.
  Also provide: estimated_complexity, plan_rationale.
  Respond ONLY in JSON matching InvestigationPlan schema.
  ```
- Parse into InvestigationPlan
- Audit log: "Plan generated: {n} steps, {high} HIGH priority, complexity: {c}"

**`validate_plan_node`**
- Call plan_validator skill
- If not valid: audit log "Plan validation failed: {issues}"
- If valid: audit log "Plan validated. Quality score: {score:.2f}"
- Increment executor_iterations if re-planning

**`executor_node`**
- Load INSTRUCTIONS.md executor section at runtime
- Determine which steps to run:
  - First run: all steps in investigation_plan
  - Re-run: only steps in reexecution_targets
- For each step, call Claude with:
  ```
  REGULATORY CHANGE: {change_description}
  PROGRAM TYPE: {program_type}

  INVESTIGATION STEP {step_number}:
  Area: {area}
  Question: {question}
  Expected output: {expected_output}

  PRIOR FINDINGS (for context):
  {json.dumps(existing_findings, indent=2)}

  Trace the execution path for this specific area.
  Identify affected_fields, affected_formulas, affected_workflows.
  Describe current_behavior vs required_behavior.
  Respond ONLY in JSON matching ExecutionFinding schema.
  ```
- Accumulate findings in state["execution_findings"]
- Audit log: "Executed step {n}: {area}. Severity: {s}, Complexity: {c}"
- NOTE: Run steps sequentially — prior findings provide context for later steps

**`verifier_node`**
- Load INSTRUCTIONS.md verifier section at runtime
- Call gap_detector skill → GapReport
- Build verification prompt:
  ```
  INVESTIGATION PLAN: {json.dumps(plan)}
  EXECUTION FINDINGS: {json.dumps(findings)}
  GAP REPORT: {json.dumps(gap_report)}

  Review the findings for completeness and quality.
  Verify HIGH severity findings have sufficient detail.
  Confirm test cases will cover edge cases for this regulatory change.
  Respond ONLY in JSON matching VerificationResult schema.
  ```
- Parse VerificationResult
- Set reexecution_needed and reexecution_targets in state
- Audit log: "Verification complete. Coverage: {score:.0%}, Gaps: {n}, Re-execute: {bool}"

**`reporter_node`**
- Load INSTRUCTIONS.md reporter section at runtime
- Call Claude to synthesize final report:
  ```
  REGULATORY CHANGE: {change}
  INVESTIGATION PLAN: {plan}
  EXECUTION FINDINGS: {findings}
  VERIFICATION RESULT: {verification}

  Produce a complete ImpactReport JSON with:
  - root_cause_analysis (3-5 sentences)
  - fix_recommendations (ordered simple→complex, each with steps)
  - impact_analysis
  - test_guidance (min 5 test cases including boundary, regression, negative)
  - effort_estimate with reasoning
  - overall_severity
  - confidence score
  Respond ONLY in JSON matching ImpactReport schema.
  ```
- Call report_formatter skill → Markdown string
- Write to outputs/{change_id}_impact.md
- Write raw ImpactReport JSON to outputs/{change_id}_impact.json
- Audit log: "Report complete. Severity: {s}, Effort: {e}, Confidence: {c:.2f}"

---

## SAMPLE REGULATORY CHANGES — `sample_changes/`

### `change_home_income_limits.json`
```json
{
  "change_id": "REG-2026-001",
  "change_title": "HUD HOME Program Income Limits Updated for FY2026",
  "change_description": "HUD has published updated income limits for the HOME Investment Partnerships Program for Fiscal Year 2026. The limits have increased by an average of 4.2% nationally due to updated Area Median Income data from HUD. The new limits are effective June 1, 2026. Properties must use the new limits for all tenant income certifications completed on or after that date. The update affects the 50% and 80% AMI thresholds used for HOME rental units. Properties currently in compliance are not retroactively affected but must apply new limits to new move-ins and annual recertifications after the effective date.",
  "program_type": "HOME",
  "effective_date": "2026-06-01",
  "source_url": "https://www.hudexchange.info/programs/home/home-income-limits/",
  "system_areas": null
}
```

### `change_lihtc_student_rule.json`
```json
{
  "change_id": "REG-2026-002",
  "change_title": "IRS Clarifies Student Rule Exception for LIHTC — Job Training Programs",
  "change_description": "The IRS has issued guidance clarifying that full-time students enrolled in a job training program receiving assistance under the Workforce Innovation and Opportunity Act (WIOA) qualify for an exception to the full-time student household restriction under IRC Section 42(i)(3)(D). Previously, only JTPA-funded programs were explicitly listed. The clarification is retroactive and applies to certifications currently in process. Properties must update their student status verification procedures to document WIOA enrollment. Existing tenants who were previously denied based on WIOA enrollment should be reconsidered.",
  "program_type": "LIHTC",
  "effective_date": "2026-03-15",
  "source_url": null,
  "system_areas": ["income_calculation", "certification_workflow", "ui_forms", "data_models"]
}
```

### `change_hud_crypto_income.json`
```json
{
  "change_id": "REG-2026-003",
  "change_title": "HUD Issues Guidance on Cryptocurrency as Countable Income for Section 8",
  "change_description": "HUD has issued a notice clarifying that cryptocurrency holdings and income must be counted for purposes of income determination under the Section 8 HCV and Project-Based programs. Cryptocurrency held in wallets is treated as an asset and imputed income must be calculated using the passbook rate on the current fair market value. Cryptocurrency received as income (staking rewards, mining income, trading gains) is counted as periodic income and must be annualized based on the prior 12-month history. Properties must update their TIC procedures to include cryptocurrency asset and income verification. A new verification method must be documented for cryptocurrency holdings.",
  "program_type": "HUD",
  "effective_date": "2026-04-01",
  "source_url": null,
  "system_areas": null
}
```

### `change_ctcac_utility_allowance.json`
```json
{
  "change_id": "REG-2026-004",
  "change_title": "CTCAC Updates Utility Allowance Methodology — CUAC Now Required for New Projects",
  "change_description": "The California Tax Credit Allocation Committee has updated Part 3.4 of the Compliance Manual to require that all new LIHTC projects placed in service after January 1, 2026 use the California Utility Allowance Calculator (CUAC) methodology rather than the Public Housing Authority (PHA) utility schedule. Existing projects may continue using their current approved methodology through their next scheduled utility allowance review. The CUAC methodology requires unit-specific data inputs including building type, climate zone, unit size, and utility type. Projects switching to CUAC must submit updated utility allowances to CTCAC within 90 days of their next annual compliance review.",
  "program_type": "CTCAC",
  "effective_date": "2026-01-01",
  "source_url": "https://www.treasurer.ca.gov/ctcac/compliance.asp",
  "system_areas": ["rent_calculation", "ui_forms", "reporting", "data_models"]
}
```

### `change_rd_asset_calculation.json`
```json
{
  "change_id": "REG-2026-005",
  "change_title": "USDA Rural Development Updates Asset Imputed Income Threshold — RD Handbook 3560",
  "change_description": "USDA Rural Development has updated the asset imputed income threshold in HB-1-3560 Chapter 6. Previously, imputed income from assets was only required when total household assets exceeded $5,000. The new threshold is $2,500. This change affects all RD Section 515 and 538 properties. For households with assets between $2,500 and $5,000, owners must now calculate and include asset imputed income using the current passbook rate. The change is effective for all certifications completed on or after July 1, 2026. Properties must update their TIC procedures and recalculate income for any households with assets in this range currently undergoing annual recertification.",
  "program_type": "RD",
  "effective_date": "2026-07-01",
  "source_url": "https://www.rd.usda.gov/resources/directives/handbooks",
  "system_areas": null
}
```

---

## CLI — `main.py`

```
# Analyze a single regulatory change
python main.py analyze --input sample_changes/change_home_income_limits.json

# Analyze with verbose output (shows plan steps + findings as they complete)
python main.py analyze --input sample_changes/change_lihtc_student_rule.json \
                       --verbose

# Run all 5 sample changes
python main.py demo

# Show a past impact report
python main.py show-report --change-id REG-2026-001

# List all past analyses
python main.py history
```

Console output using `rich`:
- Change loaded: panel showing change ID, title, program, effective date
- Planning phase: spinner → then table of plan steps (step, area, priority)
- Plan validation: ✅ or ⚠️ with issues listed
- Execution phase: progress bar showing steps completed (e.g. "Step 3/6: rent_calculation")
- Each finding as it completes: one-line summary (area, severity, complexity)
- Verification phase: coverage score, gaps found, re-execution decision
- If re-executing: "Re-running executor for {n} gap steps..."
- Final report: structured panels:
  - Overall severity badge + effort estimate
  - Root cause summary
  - Fix recommendations numbered list
  - Impact analysis table
  - Test guidance count
  - Confidence score with human review flag if < 0.75
- Report saved: show paths to .md and .json output files

---

## `pyproject.toml`

```toml
[tool.poetry]
name = "regulatory-impact-analyzer"
version = "0.1.0"
description = "Plan-and-Execute agent for regulatory change impact analysis in affordable housing software"
authors = ["Hiren Doshi"]
license = "Proprietary"

[tool.poetry.dependencies]
python = "^3.11"
langgraph = "^0.2.0"
langchain-anthropic = "^0.2.0"
anthropic = "^0.34.0"
pydantic = "^2.0.0"
python-dotenv = "^1.0.0"
rich = "^13.0.0"

[tool.poetry.dev-dependencies]
pytest = "^8.0.0"
pytest-asyncio = "^0.23.0"
```

---

## `README.md` — REQUIRED SECTIONS

1. **Title**: "Regulatory Change Impact Analyzer — Plan-and-Execute Agent Pattern"
2. **Tagline**: "Plan first. Execute deliberately. Verify completely. Turn regulatory
   change descriptions into review-ready engineering impact reports."
3. **Design Pattern**: explain Plan-and-Execute clearly — why separating planning
   from execution from verification produces more trustworthy output than a single
   LLM call
4. **Architecture diagrams** — use THREE Mermaid diagrams (NO ASCII anywhere):

**Diagram 1 — Pipeline Flow** (flowchart TD):
```mermaid
flowchart TD
    A([Regulatory Change\nJSON Input]) --> B[PLANNER\nGenerates structured\ninvestigation plan\n4–8 steps]

    B --> C[Plan Validator\nSkill]
    C --> D{Plan Valid?}
    D -->|No — retry once| B
    D -->|Yes| E[EXECUTOR\nRuns each plan step\nTraces system impact\nSequential with context]

    E --> F[Gap Detector\nSkill]
    F --> G[VERIFIER\nReviews completeness\nFinds gaps\nFlags missing coverage]

    G --> H{Gaps Found\n& First Run?}
    H -->|Yes — re-execute gaps| E
    H -->|No| I[REPORTER\nSynthesizes all findings\nProduces impact report]

    I --> J[Report Formatter\nSkill]
    J --> K([📄 Impact Report\nMarkdown + JSON])

    style B fill:#e3f2fd,stroke:#1565c0
    style E fill:#e8f5e9,stroke:#2e7d32
    style G fill:#fff3e0,stroke:#e65100
    style I fill:#f3e5f5,stroke:#6a1b9a
    style K fill:#c8e6c9,stroke:#2e7d32
```

**Diagram 2 — Plan-and-Execute Sequence** (sequenceDiagram):
```mermaid
sequenceDiagram
    participant CLI as main.py
    participant P as Planner
    participant V as Plan Validator
    participant E as Executor
    participant VR as Verifier
    participant GD as Gap Detector
    participant R as Reporter

    CLI->>P: RegulatoryChange {description, program, date}
    P-->>V: InvestigationPlan {6 steps, rationale}
    V-->>E: ✅ Plan valid (quality: 0.92)

    loop For each plan step (sequential)
        E->>E: Step 1: income_calculation
        Note over E: Traces execution path\nIdentifies affected fields/formulas
        E->>E: Step 2: certification_workflow
        E->>E: Step 3–6...
    end

    E-->>GD: 6 ExecutionFindings
    GD-->>VR: GapReport {1 gap: ui_forms MISSING}
    VR-->>E: Re-execute step 4 (ui_forms)
    E-->>VR: Updated ExecutionFinding {ui_forms}
    VR-->>R: VerificationResult {coverage: 100%, gaps: 0}

    R-->>CLI: ImpactReport {severity, effort, 7 recommendations, 5 tests}
    CLI->>CLI: Write impact_{change_id}.md + .json
```

**Diagram 3 — Investigation Areas and Their Dependencies** (flowchart LR):
```mermaid
flowchart LR
    RC([Regulatory\nChange]) --> IC[income_calculation]
    RC --> DM[data_models]

    IC --> CW[certification_workflow]
    IC --> RC2[rent_calculation]
    DM --> CW
    DM --> UI[ui_forms]

    CW --> VP[voucher_processing]
    CW --> REP[reporting]
    RC2 --> VP
    UI --> REP

    VP --> OUT([Impact\nReport])
    REP --> OUT

    style RC fill:#e3f2fd,stroke:#1565c0
    style IC fill:#e8f5e9,stroke:#2e7d32
    style DM fill:#e8f5e9,stroke:#2e7d32
    style CW fill:#fff9c4,stroke:#f57f17
    style RC2 fill:#fff9c4,stroke:#f57f17
    style UI fill:#fff9c4,stroke:#f57f17
    style VP fill:#ffccbc,stroke:#bf360c
    style REP fill:#ffccbc,stroke:#bf360c
    style OUT fill:#c8e6c9,stroke:#2e7d32
```

5. **Why Plan-and-Execute over single-shot?**: 3 key reasons:
   - Single-shot: one prompt, one response — no way to verify completeness
   - Plan-and-Execute: explicit steps constrain the executor, verifier checks coverage
   - Result: trustworthy enough for an engineer to act on without re-investigation
6. **Why sequential execution (not parallel)?**: executor steps build on each other —
   income_calculation findings inform certification_workflow investigation
7. **Sample regulatory changes**: list all 5 with one-line descriptions
8. **Quick start**:
   ```bash
   git clone ...
   cd 06-regulatory-impact-analyzer
   poetry install
   cp .env.example .env   # add ANTHROPIC_API_KEY
   python main.py demo    # runs all 5 sample changes
   ```
9. **Sample output**: paste realistic root cause + 3 fix recommendations
   from change_hud_crypto_income.json
10. **Adding your own regulatory change**: explain the JSON input format
11. **License**: reference LICENSE file
12. **Tech stack table**: LangGraph, Claude API, Pydantic v2, rich

---

## QUALITY STANDARDS FOR CURSOR

- NO placeholder functions (`pass`, `# TODO`, `raise NotImplementedError`)
- License header on EVERY .py file
- LICENSE file at repo root with exact Hiren Doshi text
- Every function: docstring with Args, Returns, Raises
- INSTRUCTIONS.md loaded from disk at runtime in planner, executor,
  verifier, and reporter nodes — never hardcoded in Python
- Executor runs steps SEQUENTIALLY (not parallel) — prior findings
  are passed as context to each subsequent step
- Re-execution targets only gap steps — not the full plan
- All Claude API calls: model="claude-sonnet-4-20250514", max_tokens=2000
- All 5 sample change JSON files match RegulatoryChange Pydantic schema
- Report written to both .md and .json for every run
- README has THREE Mermaid diagrams — NO ASCII diagrams anywhere

---

## FINAL CHECK FOR CURSOR

Before finishing, verify:
- [ ] `LICENSE` file at repo root with exact Hiren Doshi proprietary license text
- [ ] License header comment on every .py file
- [ ] `Agent.md` at repo root describes Plan-and-Execute pattern clearly
- [ ] `INSTRUCTIONS.md` at repo root loaded at runtime in all 4 nodes
- [ ] Every skill has SKILL.md in skills/skill_docs/
- [ ] `graph/pipeline.py` has planner → validate → executor → verifier → reporter
- [ ] Conditional edge after verifier: re-execute OR report (max 1 re-run)
- [ ] Executor runs steps sequentially with prior findings as context
- [ ] Re-execution runs only gap steps, not full plan
- [ ] All 5 sample change JSON files exist and match RegulatoryChange schema
- [ ] `main.py demo` runs all 5 sample changes in sequence
- [ ] Report written to outputs/ as both .md and .json for every run
- [ ] README has THREE Mermaid diagrams — no ASCII diagrams anywhere
- [ ] `outputs/` and `state/` in .gitignore
- [ ] No hardcoded API keys — .env.example only
