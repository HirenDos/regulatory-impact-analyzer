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
