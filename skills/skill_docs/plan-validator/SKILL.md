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
```python
from skills.plan_validator import validate_plan
result: PlanValidationResult = validate_plan(plan)
```

`validate_plan(plan: InvestigationPlan) -> PlanValidationResult`

### PlanValidationResult fields
| Field | Type | Description |
|-------|------|-------------|
| `is_valid` | `bool` | Whether the plan passes all checks |
| `issues` | `list[str]` | Specific validation issues found |
| `suggestions` | `list[str]` | Suggestions to improve the plan |
| `quality_score` | `float` | Overall quality from 0.0–1.0 |

## Scoring logic
- Starts at 1.0
- Step count out of range: -0.10 to -0.20
- Missing required field on a step: -0.10 to -0.15
- Generic question detected: -0.08 per step
- No HIGH priority steps: -0.20
- Ordering issues: -0.05

A plan with `quality_score >= 0.7` and no `issues` is considered valid.

## Failure modes
- **EmptyPlanError**: Raised when plan has 0 steps — never proceed with an empty plan
- **PlanTooLargeError**: Raised when plan has >10 steps — split into investigation phases
