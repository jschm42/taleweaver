"""The error every Talewyrd rule check raises."""

from __future__ import annotations


class RuleViolationError(ValueError):
    """Raised when an attempted action breaks Talewyrd game rules."""
