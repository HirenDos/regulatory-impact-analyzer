# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""Application-specific exceptions."""


class AnthropicCreditsError(RuntimeError):
    """Raised when the Anthropic account has insufficient API credits."""

    def __init__(self) -> None:
        super().__init__(
            "Anthropic API credits are exhausted. "
            "Add credits at https://console.anthropic.com/settings/billing "
            "and ensure ANTHROPIC_API_KEY in .env is valid."
        )
