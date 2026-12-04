"""The ``FieldSpec`` type shared by the blueprint key tables (``field_specs.py`` and friends)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from backend.engine.blueprint.converters import text

FieldRole = Literal["text", "script", "expr", "ref", "refs", "transition", "outcome", "kit"]


@dataclass(frozen=True)
class FieldSpec:
    target: str
    convert: Callable[[str], Any] = text
    role: FieldRole = "text"
    repeat: bool = False
