"""Feature module switches: stored values, auto resolution, content detection and the warning."""

from __future__ import annotations

from backend.core.world_validation.context import ValidationContext
from backend.core.world_validation.features import check_feature_switches
from backend.engine.features.catalog import FEATURE_IDS
from backend.engine.features.content import content_flags
from backend.engine.features.settings import (
    feature_enabled,
    feature_state,
    normalize_features,
    resolve_features,
)


def test_normalize_keeps_only_explicit_on_and_off_for_known_features() -> None:
    raw = {"fast_travel": "OFF", "audio": "auto", "unknown": "on", "npc_memory": "maybe"}

    assert normalize_features(raw) == {"fast_travel": "off"}


def test_normalize_returns_none_when_nothing_is_switched() -> None:
    assert normalize_features({}) is None
    assert normalize_features(None) is None
    assert normalize_features("on") is None


def test_auto_follows_content_and_explicit_switches_win() -> None:
    assert feature_enabled(None, "audio", has_content=True) is True
    assert feature_enabled(None, "audio", has_content=False) is False
    assert feature_enabled({"audio": "off"}, "audio", has_content=True) is False
    assert feature_enabled({"audio": "on"}, "audio", has_content=False) is True


def test_missing_feature_reads_as_auto() -> None:
    assert feature_state({"audio": "on"}, "cutscenes") == "auto"


def test_resolve_covers_every_catalog_feature() -> None:
    resolved = resolve_features(None, {"audio": True})

    assert set(resolved) == FEATURE_IDS
    assert resolved["audio"] is True
    assert resolved["cutscenes"] is False


def test_content_is_detected_from_plain_adventure_data() -> None:
    adventure = {
        "audio_tracks": [{"id": "theme"}],
        "cutscenes": [{"id": "intro", "slides": [{"passages": ["Hello."]}]}],
    }
    scenes = [{"id": "DOCK", "is_fast_travel_point": True}]
    npcs = [{"id": "BAKER", "metadata_json": {"memory_slots": 2}}]

    flags = content_flags(adventure, scenes, npcs)

    assert flags["audio"] and flags["cutscenes"] and flags["fast_travel"] and flags["npc_memory"]
    assert flags["npc_conversations"] is False


def test_npc_conversations_count_relations_or_topics() -> None:
    npcs = [{"id": "BAKER", "relations": [{"npc_id": "SMITH", "kind": "friend"}]}]

    assert content_flags({}, [], npcs)["npc_conversations"] is True


def _payload(adventure_extra: dict, scenes: list, npcs: list) -> ValidationContext:
    payload = {
        "adventure": {"rule_enforcement_mode": "rpg", "age_rating": 0, **adventure_extra},
        "scenes": scenes,
        "npcs": npcs,
    }
    return ValidationContext.from_payload(payload)


def test_warns_when_a_switched_off_feature_still_has_content() -> None:
    ctx = _payload(
        {"features": {"fast_travel": "off"}},
        [{"id": "DOCK", "label": "Dock", "is_fast_travel_point": True}],
        [],
    )

    codes = [f.code for f in check_feature_switches(ctx)]

    assert codes == ["feature_off_has_content"]


def test_no_warning_when_the_switch_is_on_or_auto_or_content_is_missing() -> None:
    ctx = _payload(
        {"features": {"fast_travel": "on"}},
        [{"id": "DOCK", "label": "Dock", "is_fast_travel_point": True}],
        [],
    )
    off_without_content = _payload({"features": {"audio": "off"}}, [], [])

    assert check_feature_switches(ctx) == []
    assert check_feature_switches(off_without_content) == []


def test_manifest_applier_reads_the_features_switch() -> None:
    from backend.engine.manifest_apply.adventure_meta import _RUNTIME_SETTINGS

    entries = {key: converter for key, converter, _ in _RUNTIME_SETTINGS}

    assert entries["features"]({"audio": "off", "bogus": "on"}) == {"audio": "off"}
