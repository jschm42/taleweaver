"""Pass 2 names at most a few background details per scene; Pass 1 keeps the full list."""

from __future__ import annotations

from types import SimpleNamespace

from backend.engine.interaction.location_context import (
    NARRATION_DECOR_LIMIT,
    build_location_context,
)


def _scene(decor: list[str]) -> SimpleNamespace:
    return SimpleNamespace(
        id="VAULT",
        label="Vault",
        description="Steel walls.",
        decorative_objects=decor,
        section_id=None,
    )


def test_narration_context_caps_decorative_details() -> None:
    # Arrange
    decor = [f"prop {i}" for i in range(9)]

    # Act
    block = build_location_context(_scene(decor), [], [], detail_level="full")

    # Assert
    listed = block.split("(STATIC, NON-INTERACTABLE): ")[1].splitlines()[0].split(", ")
    assert listed == decor[:NARRATION_DECOR_LIMIT]


def test_mechanics_context_keeps_every_decorative_detail() -> None:
    # Arrange
    decor = [f"prop {i}" for i in range(9)]

    # Act
    block = build_location_context(_scene(decor), [], [], detail_level="concise")

    # Assert
    assert "prop 8" in block


def test_short_decorative_list_is_unchanged() -> None:
    # Act
    block = build_location_context(_scene(["brick oven"]), [], [], detail_level="full")

    # Assert
    assert "DECORATIVE BACKGROUND DETAILS (STATIC, NON-INTERACTABLE): brick oven\n" in block
