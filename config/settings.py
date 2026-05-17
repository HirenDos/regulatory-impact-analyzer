# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""Application configuration for the Regulatory Change Impact Analyzer.

Loads environment variables and defines all static configuration constants
including system areas, model settings, confidence thresholds, and pipeline
control parameters.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

ROOT_DIR = Path(__file__).parent.parent
INSTRUCTIONS_PATH = ROOT_DIR / "INSTRUCTIONS.md"
OUTPUTS_DIR = ROOT_DIR / os.getenv("OUTPUT_DIR", "outputs")
STATE_DB_PATH = ROOT_DIR / os.getenv("STATE_DB_PATH", "state/impact.db")

# ---------------------------------------------------------------------------
# Claude API configuration
# ---------------------------------------------------------------------------

ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")

# LITE_MODE=true uses Haiku + minimal output for fast, cheap test runs.
# Set in .env or pass LITE_MODE=true on the command line.
LITE_MODE: bool = os.getenv("LITE_MODE", "false").lower() == "true"

ANTHROPIC_MODEL: str = os.getenv(
    "ANTHROPIC_MODEL",
    "claude-haiku-4-5-20251001" if LITE_MODE else "claude-sonnet-4-6",
)
ANTHROPIC_MAX_TOKENS: int = int(os.getenv("ANTHROPIC_MAX_TOKENS", "1024" if LITE_MODE else "4096"))
ANTHROPIC_MAX_TOKENS_REPORTER: int = int(
    os.getenv("ANTHROPIC_MAX_TOKENS_REPORTER", "2048" if LITE_MODE else "16000")
)

# ---------------------------------------------------------------------------
# System areas — all valid values for InvestigationStep.area
# ---------------------------------------------------------------------------

SYSTEM_AREAS: list[str] = [
    "income_calculation",       # income limits, AMI thresholds, asset calculations
    "rent_calculation",         # gross rent, utility allowances, HAP amounts
    "certification_workflow",   # TIC processing, form submission, recertification
    "voucher_processing",       # HAP payments, special claims, OARQ
    "reporting",                # HUD reports, IRS forms, state agency submissions
    "data_models",              # database fields, schema changes needed
    "integrations",             # HUD TRACS, state agency APIs, third-party systems
    "ui_forms",                 # on-screen fields, labels, validation rules
]

# Logical ordering for sequential investigation
# (foundational areas first — downstream areas depend on them)
SYSTEM_AREA_ORDERING: dict[str, int] = {
    "data_models": 1,
    "income_calculation": 2,
    "rent_calculation": 3,
    "certification_workflow": 4,
    "voucher_processing": 5,
    "reporting": 6,
    "integrations": 7,
    "ui_forms": 8,
}

# ---------------------------------------------------------------------------
# Valid program types
# ---------------------------------------------------------------------------

PROGRAM_TYPES: list[str] = ["HUD", "LIHTC", "HOME", "RD", "CTCAC", "STATE"]

# ---------------------------------------------------------------------------
# Pipeline control thresholds
# ---------------------------------------------------------------------------

# Minimum word count in change_description before proceeding
MIN_DESCRIPTION_WORDS: int = 50

# Confidence below this threshold triggers requires_human_review=True
HUMAN_REVIEW_CONFIDENCE_THRESHOLD: float = 0.75

# Confidence penalty per unresolved gap
CONFIDENCE_PENALTY_PER_GAP: float = 0.15

# Confidence penalty per low-confidence execution finding
CONFIDENCE_PENALTY_LOW_CONFIDENCE_FINDING: float = 0.10

# Confidence penalty per HIGH finding missing a test case
CONFIDENCE_PENALTY_MISSING_TEST: float = 0.10

# Maximum executor re-runs allowed before proceeding regardless
MAX_EXECUTOR_ITERATIONS: int = 2

# Maximum plan re-generations allowed before proceeding regardless
MAX_PLAN_ITERATIONS: int = 1

# ---------------------------------------------------------------------------
# Plan quality thresholds
# ---------------------------------------------------------------------------

PLAN_MIN_STEPS: int = 2 if LITE_MODE else 4
PLAN_MAX_STEPS: int = 3 if LITE_MODE else 8
PLAN_ABSOLUTE_MAX_STEPS: int = 5 if LITE_MODE else 10  # hard limit — raises PlanTooLargeError above this

# Minimum quality score for plan to be considered valid
PLAN_MIN_QUALITY_SCORE: float = 0.7

# ---------------------------------------------------------------------------
# Effort estimation thresholds
# Based on count of COMPLEX + MODERATE + SIMPLE fixes
# ---------------------------------------------------------------------------

EFFORT_THRESHOLDS: dict[str, dict[str, int]] = {
    # keyed by effort label, values are max counts of that complexity type
    "XS": {"complex": 0, "moderate": 0, "simple": 1},
    "S":  {"complex": 0, "moderate": 1, "simple": 3},
    "M":  {"complex": 0, "moderate": 3, "simple": 5},
    "L":  {"complex": 1, "moderate": 5, "simple": 10},
    "XL": {"complex": 99, "moderate": 99, "simple": 99},
}

# ---------------------------------------------------------------------------
# Report formatting
# ---------------------------------------------------------------------------

REPORT_SECTION_ORDER: list[str] = [
    "executive_summary",
    "investigation_plan",
    "execution_findings",
    "verification_results",
    "root_cause_analysis",
    "fix_recommendations",
    "impact_analysis",
    "test_guidance",
    "effort_estimate",
]

# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def validate_api_key() -> None:
    """Raise RuntimeError if the Anthropic API key is not configured.

    Raises:
        RuntimeError: When ANTHROPIC_API_KEY is empty or not set in environment.
    """
    if not ANTHROPIC_API_KEY:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. "
            "Copy .env.example to .env and add your API key."
        )


def probe_anthropic_api() -> None:
    """Verify the API key works and the account has available credits.

    Raises:
        RuntimeError: When the API key is missing.
        AnthropicCreditsError: When the account has no remaining credits.
        anthropic.APIError: On other API failures.
    """
    import anthropic

    from config.errors import AnthropicCreditsError

    validate_api_key()
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    try:
        client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=16,
            messages=[{"role": "user", "content": "Reply with OK only."}],
        )
    except anthropic.BadRequestError as exc:
        message = str(exc).lower()
        if "credit balance" in message or "billing" in message:
            raise AnthropicCreditsError() from exc
        raise


def ensure_output_dirs() -> None:
    """Create outputs/ and state/ directories if they do not exist.

    Returns:
        None
    """
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    STATE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
