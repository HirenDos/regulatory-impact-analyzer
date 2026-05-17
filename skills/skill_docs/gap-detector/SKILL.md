# SKILL: Execution Gap Detector

## What I can do
Compare a completed execution finding set against the original investigation
plan to identify steps that were not addressed or were addressed insufficiently.

## Gap types
| Type | Meaning |
|------|---------|
| `MISSING` | Plan step has no corresponding execution finding at all |
| `INSUFFICIENT` | Finding exists but does not answer the plan step question — missing current/required behavior or execution path too brief |
| `SHALLOW` | Finding traces execution path but does not identify specific data fields or formulas (too vague to act on) |

## How to use me
```python
from skills.gap_detector import detect_gaps
result: GapReport = detect_gaps(plan, findings)
```

`detect_gaps(plan: InvestigationPlan, findings: list[ExecutionFinding]) -> GapReport`

### GapReport fields
| Field | Type | Description |
|-------|------|-------------|
| `gaps` | `list[Gap]` | All identified gaps |
| `coverage_score` | `float` | Ratio of adequately-addressed plan steps (0.0–1.0) |
| `needs_reexecution` | `bool` | True if any MISSING or INSUFFICIENT gaps exist |

### Gap fields
| Field | Type | Description |
|-------|------|-------------|
| `plan_step_number` | `int` | Which plan step has the gap |
| `gap_type` | `GapType` | MISSING / INSUFFICIENT / SHALLOW |
| `description` | `str` | Human-readable explanation of what is missing |
| `importance` | `Severity` | Priority of fixing this gap |

## Decision logic
- `needs_reexecution = True` if any gap is MISSING or INSUFFICIENT
- SHALLOW gaps are reported but do **not** trigger re-execution
- When `findings` is empty: all steps are marked MISSING, `needs_reexecution = True`

## Failure modes
- **Empty findings list**: All steps marked MISSING, `needs_reexecution=True` — expected behavior, not an error
