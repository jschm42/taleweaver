"""Items naming slots by older names (Finger, Wrist, ...) still fit the character's slots (#178)."""

from backend.engine.interaction.command_parser import CommandParser
from backend.engine.party.equipment import choose_slot, normalize_slot
from backend.engine.rules.equipment_slots import (
    EQUIPMENT_SLOTS,
    canonical_slot,
    item_slot_candidates,
)
from backend.engine.rules.item_logic import get_item_slot, normalize_equipment_keys
from backend.models.avatar import Avatar


def _item(item_id: str, slots: list[str]) -> dict:
    return {
        "id": item_id,
        "name": item_id.title(),
        "item_type": "WEARABLE",
        "wearable_slots": slots,
    }


def test_aliases_map_to_character_slots() -> None:
    # Arrange / Act / Assert
    assert canonical_slot("Finger") == "Ring_1"
    assert canonical_slot("wrist") == "Arms"
    assert canonical_slot("Belt") == "Waist"
    assert canonical_slot("cloak") == "Back"
    assert canonical_slot("main_hand") == "MainHand"
    assert canonical_slot("Trinket") is None
    assert item_slot_candidates(["Ring"]) == ["Ring_1", "Ring_2"]


def test_new_avatar_has_back_and_waist_slots() -> None:
    # Arrange
    equipment = Avatar.__table__.c.equipment.default.arg

    # Act
    slots = equipment(None)

    # Assert
    assert set(slots) == set(EQUIPMENT_SLOTS)
    assert {"Back", "Waist", "Arms", "Ring_1", "Ring_2"} <= set(slots)


def test_finger_items_fill_both_ring_slots() -> None:
    # Arrange
    avatar = Avatar(
        name="Tester",
        inventory=[_item("RUBY_RING", ["Finger"]), _item("JADE_RING", ["Finger"])],
        equipment={"Ring_1": None, "Ring_2": None},
    )

    # Act
    first = CommandParser.parse_command(avatar, "/equip RUBY_RING")
    second = CommandParser.parse_command(avatar, "/equip JADE_RING")

    # Assert
    assert "[TRIGGER_EQUIP] RUBY_RING" in first
    assert "[TRIGGER_EQUIP] JADE_RING" in second
    assert avatar.equipment["Ring_1"]["id"] == "RUBY_RING"
    assert avatar.equipment["Ring_2"]["id"] == "JADE_RING"


def test_wrist_back_and_waist_items_equip_on_an_older_avatar() -> None:
    # Arrange: an avatar saved before the Back and Waist slots existed
    avatar = Avatar(
        name="Tester",
        inventory=[_item("BRACER", ["Wrist"]), _item("CLOAK", ["Back"]), _item("BELT", ["Waist"])],
        equipment={"Head": None, "Arms": None},
    )

    # Act
    results = [
        CommandParser.parse_command(avatar, f"/equip {i}") for i in ("BRACER", "CLOAK", "BELT")
    ]

    # Assert
    assert all("[TRIGGER_EQUIP]" in result for result in results)
    assert avatar.equipment["Arms"]["id"] == "BRACER"
    assert avatar.equipment["Back"]["id"] == "CLOAK"
    assert avatar.equipment["Waist"]["id"] == "BELT"


def test_companion_picks_a_free_ring_slot_for_finger_items() -> None:
    # Arrange
    ring = _item("RING", ["Finger"])

    # Act
    slot = choose_slot(ring, None, {"Ring_1": "OTHER_RING"})

    # Assert
    assert slot == "Ring_2"
    assert normalize_slot("Wrist") == "Arms"


def test_normalized_equipment_keeps_back_waist_and_maps_aliases() -> None:
    # Arrange
    stored = {"back": "CLOAK", "Finger": "RING", "wrist": "BRACER"}

    # Act
    equipment = normalize_equipment_keys(stored)

    # Assert
    assert equipment["Back"] == "CLOAK"
    assert equipment["Ring_1"] == "RING"
    assert equipment["Arms"] == "BRACER"
    assert equipment["Waist"] is None


def test_item_names_suggest_the_new_slots() -> None:
    # Arrange / Act / Assert
    assert get_item_slot("Traveller's Cloak", "WEARABLE") == "Back"
    assert get_item_slot("Leather Belt", "WEARABLE") == "Waist"
    assert get_item_slot("Iron Bracers", "WEARABLE") == "Arms"
    assert get_item_slot("Silk Gloves", "WEARABLE") == "Hands"
