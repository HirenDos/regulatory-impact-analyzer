# Regulatory Change Impact Analyzer — Plan-and-Execute Agent Pattern

> **Plan first. Execute deliberately. Verify completely. Turn regulatory change descriptions into review-ready engineering impact reports.**

When HUD, IRS, CTCAC, or USDA Rural Development publish regulatory changes, affordable housing software teams face a costly, error-prone manual investigation: which system areas are affected, what calculations are wrong, what workflows break, what needs to be fixed, and what tests need to be written. This agent automates that investigation using the **Plan-and-Execute pattern** — producing a complete, structured impact report in minutes instead of the 4–8 hours a senior engineer would spend.

---

## Design Pattern: Plan-and-Execute

Most LLM agents work in a single shot: one prompt, one response. That works for simple tasks. For regulatory impact analysis — where an incomplete finding could lead an engineering team to ship a broken fix — a single-shot approach is not trustworthy enough.

**Plan-and-Execute separates three distinct concerns:**

| Phase | Role | Why it matters |
|-------|------|----------------|
| **Planner** | Strategic decomposition | Defines exactly what to investigate *before* any investigation begins. Constrains the executor. |
| **Executor** | Tactical investigation | Traces each planned step with prior findings as context. Order matters — sequential, not parallel. |
| **Verifier** | Quality control | Reviews completeness. Flags gaps. Triggers re-execution for missing coverage. Acts as a code review on the findings. |
| **Reporter** | Synthesis | Only runs after verification. Produces root cause, recommendations, and test guidance from verified findings. |

**The result:** a structured investigation where every finding is traceable to a plan step, every gap is identified before reporting, and every recommendation has a verified execution path behind it.

---

## Architecture

### Diagram 1 — Pipeline Flow

```mermaid
flowchart TD
    A([Regulatory Change\nJSON Input]) --> B[PLANNER\nGenerates structured\ninvestigation plan\n2–3 steps lite / 4–8 steps full]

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

### Diagram 2 — Plan-and-Execute Sequence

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

### Diagram 3 — Investigation Areas and Their Dependencies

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

---

## Why Plan-and-Execute Over Single-Shot?

**Single-shot** sends one prompt and gets one response. There is no way to:
- Verify that every system area was investigated
- Pass earlier findings as context to later steps
- Catch gaps before they reach the final report

**Plan-and-Execute** solves all three:

1. **Explicit steps constrain the executor** — the planner defines exactly what to investigate. The executor cannot wander off-topic.
2. **Sequential execution builds context** — `income_calculation` findings inform the `certification_workflow` investigation. Running steps in parallel would miss these dependencies.
3. **The verifier is a code review on findings** — it checks coverage before the reporter runs. If the executor missed `ui_forms`, the verifier sends it back. The report only includes verified findings.

The output is trustworthy enough for an engineer to act on without reinvestigating from scratch.

---

## Why Sequential Execution (Not Parallel)?

Investigation steps in affordable housing compliance are inherently sequential:

- `data_models` must be understood before `income_calculation` can identify the right fields
- `income_calculation` findings determine which formulas in `certification_workflow` are wrong
- `certification_workflow` gaps expose which `voucher_processing` payment paths break
- Only after tracing all of the above can `reporting` and `ui_forms` changes be accurately scoped

Running steps in parallel would cut this dependency chain and produce shallow findings. Each step receives all prior findings as context — this is what makes the executor's output deep enough to act on.

---

## Sample Regulatory Changes

All five sample changes ship in `sample_changes/` and match the `RegulatoryChange` schema:

| File | Change ID | Program | Description |
|------|-----------|---------|-------------|
| `change_home_income_limits.json` | REG-2026-001 | HOME | HUD HOME income limits updated +4.2% for FY2026 |
| `change_lihtc_student_rule.json` | REG-2026-002 | LIHTC | IRS clarifies WIOA job training qualifies for student rule exception |
| `change_hud_crypto_income.json` | REG-2026-003 | HUD | HUD requires cryptocurrency counted as Section 8 income/asset |
| `change_ctcac_utility_allowance.json` | REG-2026-004 | CTCAC | CTCAC requires CUAC methodology for new projects placed in service 2026+ |
| `change_rd_asset_calculation.json` | REG-2026-005 | RD | USDA RD lowers asset imputed income threshold from $5,000 to $2,500 |

---

## Quick Start

```bash
git clone https://github.com/HirenDos/06-regulatory-impact-analyzer
cd 06-regulatory-impact-analyzer
poetry install
cp .env.example .env   # add ANTHROPIC_API_KEY
python main.py demo    # runs all 5 sample changes (LITE_MODE=true by default)
```

> **Lite mode vs production mode**
>
> The `.env` ships with `LITE_MODE=true`, which uses `claude-haiku-4-5-20251001`, generates 2–3 investigation steps per change, and produces a minimal report. This keeps test runs fast and cheap.
>
> For full production-quality reports (Sonnet, 4–8 investigation steps, detailed findings), remove or set `LITE_MODE=false` in `.env`.

**Analyze a single change:**

```bash
python main.py analyze --input sample_changes/change_home_income_limits.json
```

**Analyze with verbose output (shows plan steps + findings as they complete):**

```bash
python main.py analyze --input sample_changes/change_lihtc_student_rule.json --verbose
```

**View a past report:**

```bash
python main.py show-report --change-id REG-2026-001
```

**List all past analyses:**

```bash
python main.py history
```

---

## Sample Output

The following is a representative excerpt from the impact report for `change_hud_crypto_income.json` (REG-2026-003):

---

**Root Cause Analysis**

HUD's new guidance requires that cryptocurrency holdings be treated as assets subject to imputed income calculation using the passbook rate, and that cryptocurrency income (staking rewards, mining, trading gains) be annualized and counted as periodic income. The current system has no data fields to capture cryptocurrency asset type, wallet value, or income source — the TIC form only supports traditional asset categories. As a result, any household with cryptocurrency holdings will produce an incorrect total annual income figure, and certifications completed without this data will be out of compliance effective April 1, 2026. Three separate system areas require changes: the data model (new fields), the income calculation engine (new asset and income pathways), and the TIC form (new entry screens and validation rules).

---

**Fix Recommendations (excerpt)**

1. **Add cryptocurrency income type to income source dropdown** [Simple / config]
   Update the income source lookup table to include: `CRYPTO_STAKING`, `CRYPTO_MINING`, `CRYPTO_TRADING_GAINS`. No code change required — config table update only. Effort: XS.

2. **Add cryptocurrency asset fields to TIC data model** [Moderate / engineering]
   Add `crypto_asset_type`, `crypto_wallet_fmv`, `crypto_imputed_income` columns to the household assets table. Add migration script. Update ORM model and serializer. Effort: S.

3. **Update income calculation engine for crypto imputed income** [Moderate / engineering]
   Implement passbook rate imputation branch for `crypto_asset_type` in the asset income calculation path. Annualize staking/mining/trading income using 12-month trailing history. Add validation to reject certifications where crypto assets are present but `crypto_wallet_fmv` is null. Effort: M.

---

## Adding Your Own Regulatory Change

Create a JSON file with the following structure:

```json
{
  "change_id": "REG-2026-XXX",
  "change_title": "Short descriptive title of the change",
  "change_description": "Plain English description — minimum 50 words explaining what changed, what program it affects, the effective date, and what properties must do differently.",
  "program_type": "HUD",
  "effective_date": "2026-XX-XX",
  "source_url": "https://...",
  "system_areas": null
}
```

Valid values for `program_type`: `HUD`, `LIHTC`, `HOME`, `RD`, `CTCAC`, `STATE`

Valid values for `system_areas` (optional — leave `null` to investigate all areas):
`income_calculation`, `rent_calculation`, `certification_workflow`, `voucher_processing`, `reporting`, `data_models`, `integrations`, `ui_forms`

Then run:

```bash
python main.py analyze --input path/to/your_change.json
```

---

## Project Structure

**Root**
- `Agent.md` — Agent self-description and design pattern
- `INSTRUCTIONS.md` — Behavioral rules loaded at runtime in all 4 nodes
- `LICENSE` — Proprietary license (Hiren Doshi)
- `main.py` — CLI entry point (`analyze`, `demo`, `show-report`, `history`)
- `pyproject.toml`, `.env.example`, `.gitignore`

**skills/**
- `plan_validator.py` — Validates plan quality before execution begins
- `gap_detector.py` — Detects missing/insufficient execution findings
- `report_formatter.py` — Formats ImpactReport into review-ready Markdown
- `skill_docs/plan-validator/SKILL.md` — Skill documentation
- `skill_docs/gap-detector/SKILL.md` — Skill documentation
- `skill_docs/report-formatter/SKILL.md` — Skill documentation

**graph/**
- `pipeline.py` — LangGraph StateGraph: 5 nodes, 2 conditional edges

**schemas/**
- `models.py` — All Pydantic models, enums, ImpactState TypedDict

**config/**
- `settings.py` — System areas list, model config, thresholds

**sample_changes/**
- `change_home_income_limits.json` — REG-2026-001 (HOME)
- `change_lihtc_student_rule.json` — REG-2026-002 (LIHTC)
- `change_hud_crypto_income.json` — REG-2026-003 (HUD)
- `change_ctcac_utility_allowance.json` — REG-2026-004 (CTCAC)
- `change_rd_asset_calculation.json` — REG-2026-005 (RD)

**outputs/** — Impact reports written here (gitignored, .gitkeep committed)

**state/** — LangGraph SQLite checkpoints (gitignored, .gitkeep committed)

---

## Tech Stack

| Component | Library | Version | Purpose |
|-----------|---------|---------|---------|
| Agent framework | LangGraph | ^0.2.0 | StateGraph with conditional edges, SQLite checkpointing |
| LLM | Claude API (Anthropic) | ^0.34.0 | `claude-haiku-4-5-20251001` (LITE_MODE) / `claude-sonnet-4-6` (production) |
| Schema validation | Pydantic v2 | ^2.0.0 | Strict input/output validation for all agent I/O |
| Console output | rich | ^13.0.0 | All terminal output — panels, tables, progress bars |
| Configuration | python-dotenv | ^1.0.0 | Environment variable loading |
| CLI | typer | included | Command-line interface |
| Python | — | ^3.11 | Required for TypedDict Annotated syntax |

---

## License

Copyright (c) 2026 Hiren Doshi. All rights reserved.

This project is licensed under a proprietary license — see the [LICENSE](LICENSE) file for terms.
You may view and run this code locally for personal, educational, and portfolio evaluation purposes.
Commercial use, redistribution, and sublicensing are not permitted without prior written permission.
