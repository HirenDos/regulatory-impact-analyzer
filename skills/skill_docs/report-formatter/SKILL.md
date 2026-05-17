# SKILL: Impact Report Formatter

## What I can do
Format a completed ImpactReport into clean Markdown suitable for
engineering team review. Applies consistent section ordering,
color-coded severity indicators, and structured tables.

## How to use me
```python
from skills.report_formatter import format_report
markdown: str = format_report(report)
```

`format_report(report: ImpactReport) -> str`

Returns a Markdown string. The caller is responsible for writing it to disk.

## Output sections (always in this order)

| # | Section | Content |
|---|---------|---------|
| 1 | Executive Summary | Change ID, title, program, overall severity, effort, confidence, human review flag |
| 2 | Investigation Plan | Table: step, area, priority, question (truncated), address status |
| 3 | Execution Findings | Grouped HIGH → MEDIUM → LOW. Each with path, fields, formulas, current vs required behavior |
| 4 | Verification Results | Coverage score, gaps table, re-execution flag, HIGH severity completeness |
| 5 | Root Cause Analysis | 3–5 sentence plain English summary from reporter |
| 6 | Fix Recommendations | Ordered simple → complex. Each with steps, effort, owner hint |
| 7 | Impact Analysis | Affected modules, calculation/form/report changes, deadline, tenant impact |
| 8 | Test Guidance | Sorted boundary → negative → regression → happy_path. Full test details |
| 9 | Effort Estimate | T-shirt size, reasoning, breakdown by complexity type |
| 10 | Audit Log | Collapsible pipeline event log |

## Severity indicators
- 🔴 HIGH — blocking or producing incorrect output
- 🟡 MEDIUM — partial impact, degraded behavior
- 🟢 LOW — cosmetic or display-only issues

## Design notes
- All sections are separated by `---` horizontal rules
- Tables use standard GitHub Markdown format (pipe syntax)
- Long text fields are truncated at 80–100 characters in table cells
- The Audit Log section is wrapped in a `<details>` collapse for readability
- No ASCII diagrams — all structured output is tables or lists
