"""Scene images by time of day: phases, choice, scripts, copies, transfer and the editor."""

import copy
import io
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, UploadFile
from PIL import Image
from sqlalchemy import select
from starlette.datastructures import Headers

from backend.api.routes.adventures.chat_snapshot import build_session_map
from backend.api.routes.adventures.editing import scene_variant_routes as routes
from backend.api.routes.adventures.template_reset import rebuild_template_world
from backend.core.world_validator import validate_adventure
from backend.engine.adventures.adventure_cloner import _clone_scenes, clone_manifest_data
from backend.engine.adventures.adventure_exporter import (
    AdventureExporter,
    _localize_manifest_images,
)
from backend.engine.adventures.adventure_import_support import resolve_scene_variants
from backend.engine.features.content import content_flags
from backend.engine.manifest_apply.apply import _collect_existing_variants
from backend.engine.manifest_apply.context import ApplyContext
from backend.engine.manifest_apply.scenes import _scene_variants
from backend.engine.media.media_engine import MediaEngine
from backend.engine.rules.day_phase import phase_at
from backend.engine.rules.npc_routines import parse_clock
from backend.engine.rules.scene_image_variants import (
    SCENE_IMAGES_KEY,
    apply_scene_image_ops,
    normalize_variants,
)
from backend.engine.scripting import GameContext
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.memory_manager import MemoryManager
from backend.engine.sessions.scene_images import load_scene_image_picker
from backend.engine.sessions.session_cloning import clone_scene
from backend.engine.sessions.session_day_phase import session_day_phase
from backend.engine.time.day_clock import day_moment
from backend.engine.world.dynamic_scene_media import inherited_scene_variants
from backend.models.adventure_template import AdventureTemplate
from backend.models.avatar import Avatar
from backend.models.world_entity import WorldScene
from tests.conftest import TestSessionLocal
from tests.test_combat_encounters import SESSION_ID
from tests.test_fast_travel import _seed_world, _state

DAY, NIGHT, DUSK = "https://img/day.webp", "https://img/night.webp", "https://img/dusk.webp"
VARIANTS = {"night": NIGHT, "dusk": DUSK}


# --- Phases --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("clock", "phase"),
    [
        ("04:59", "night"),
        ("05:00", "dawn"),
        ("07:00", "day"),
        ("17:59", "day"),
        ("18:00", "dusk"),
        ("20:00", "night"),
        ("00:00", "night"),
    ],
)
def test_default_phases(clock, phase):
    assert phase_at(parse_clock(clock)) == phase


def test_own_phase_borders_may_pass_midnight_and_must_stay_in_order():
    # Arrange
    summer = {"day_phases": {"dawn": "03:30", "dusk": "22:00", "night": "00:30"}}
    broken = {"day_phases": {"dawn": "10:00", "day": "09:00"}}

    # Act / Assert
    assert phase_at(parse_clock("23:59"), summer) == "dusk"
    assert phase_at(parse_clock("00:30"), summer) == "night"
    assert phase_at(parse_clock("03:30"), summer) == "dawn"
    assert phase_at(parse_clock("09:30"), broken) == "day"


def test_the_editors_day_clock_has_a_time_of_day():
    # Act: the editor stores the day-and-time clock as "relative"
    moment = day_moment(60, "relative", {"start_time": "21:00"})
    dated = day_moment(0, "relative", {"start_time": "21:00", "start_date": "2026-12-25"})

    # Assert: 2026-12-25 is a Friday
    assert (moment.minute, moment.weekday) == (22 * 60, None)
    assert (dated.minute, dated.weekday) == (21 * 60, 4)


@pytest.mark.parametrize(
    ("fields", "phase"),
    [
        ({}, "night"),
        ({"clock_enabled": False}, None),
        ({"features": {"clock": "off"}}, None),
        ({"time_system": "units"}, None),
    ],
)
def test_session_phase_needs_a_running_day_clock(fields, phase):
    # Arrange
    config = {"start_time": "21:00"}
    values = {"clock_enabled": True, "features": None, "time_system": "relative", **fields}
    adventure = SimpleNamespace(time_config=config, **values)
    state = SimpleNamespace(in_game_time=0, time_config=config, time_system=values["time_system"])

    # Act / Assert
    assert session_day_phase(state, adventure) == phase


def test_the_prompt_names_the_phase_only_when_known():
    # Arrange
    avatar = SimpleNamespace(
        name="Hero", role="", hp=1, max_hp=1, stamina=1, max_stamina=1, mana=1, max_mana=1,
        stats={}, inventory=[], equipment={}, status_effects=[], description="",
        strength=1, dexterity=1, intelligence=1, wisdom=1, charisma=1, armor_class=1,
    )  # fmt: skip

    # Act
    known = MemoryManager.build_state_block(avatar, in_game_time=0, day_phase="night")
    unknown = MemoryManager.build_state_block(avatar, in_game_time=0)

    # Assert
    assert "CURRENT GAME TIME: Day 1, 08:00 (night)\n" in known
    assert "CURRENT GAME TIME: Day 1, 08:00\n" in unknown


# --- Session -------------------------------------------------------------------------------


async def _seed(db, *, now=0, clock=True, features=None, states=None, variants=VARIANTS):
    """The start scene has a night and a dusk image; the adventure starts at 08:00."""
    user = await _seed_world(db, states=states)
    adventure = await db.get(AdventureTemplate, "adv-enc")
    adventure.clock_enabled = clock
    adventure.features = features
    state = await _state(db)
    state.in_game_time = now
    query = select(WorldScene).where(WorldScene.session_id == SESSION_ID, WorldScene.id == "START")
    scene = (await db.execute(query)).scalars().one()
    scene.image_url, scene.image_variants = DAY, variants
    await db.commit()
    return user, state


@pytest.mark.parametrize(
    ("setup", "shown"),
    [
        ({}, DAY),
        ({"now": 11 * 60}, DUSK),
        ({"now": 14 * 60}, NIGHT),
        ({"now": 22 * 60}, DAY),  # dawn has no image of its own
        ({"now": 14 * 60, "variants": None}, DAY),
        ({"now": 14 * 60, "clock": False}, DAY),
        ({"now": 14 * 60, "features": {"scene_variants": "off"}}, DAY),
        ({"clock": False, "states": {SCENE_IMAGES_KEY: {"START": "night"}}}, NIGHT),
        ({"now": 14 * 60, "states": {SCENE_IMAGES_KEY: {"START": "day"}}}, DAY),
        (
            {"features": {"scene_variants": "off"}, "states": {SCENE_IMAGES_KEY: {"START": "night"}}},
            DAY,
        ),
    ],
)  # fmt: skip
async def test_every_view_shows_the_same_image(setup_test_db, setup, shown):
    async with TestSessionLocal() as db:
        # Arrange
        _, state = await _seed(db, **setup)

        # Act
        scene = await AdventureLogic.resolve_scene_image(db, state, "START")
        picker = await load_scene_image_picker(db, state)
        nodes = await AdventureLogic.get_all_scene_metadata(
            db, None, session_id=SESSION_ID, images=picker
        )
        world_map = await build_session_map(db, state)

    # Assert
    assert scene == shown
    assert nodes["START"]["image_url"] == shown
    assert world_map["nodes"]["START"]["image_url"] == shown


async def test_the_sheet_carries_the_phase(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        _, state = await _seed(db, now=14 * 60)
        avatar = await db.get(Avatar, "av-enc")

        # Act
        sheet = await AdventureLogic.build_sheet_snapshot(avatar, state, db)

    # Assert
    assert sheet["day_phase"] == "night"


# --- Scripts -------------------------------------------------------------------------------


def test_script_sets_and_releases_a_variant():
    # Arrange
    ctx = GameContext(avatar_data={}, current_scene_id="START")
    states: dict = {}

    # Act
    ctx.scene.set_image_variant("Night")
    ctx.scene.set_image_variant("dusk", "ROAD")
    apply_scene_image_ops(states, ctx.changeset.scene_image_ops)
    fixed = copy.deepcopy(states)
    apply_scene_image_ops(states, [{"scene_id": "start", "variant": "auto"}])

    # Assert
    assert ctx.changeset.has_changes
    assert fixed == {SCENE_IMAGES_KEY: {"START": "night", "ROAD": "dusk"}}
    assert states == {SCENE_IMAGES_KEY: {"ROAD": "dusk"}}
    with pytest.raises(ValueError, match="dawn, day, dusk, night"):
        ctx.scene.set_image_variant("noon")


# --- Copies and transfer -------------------------------------------------------------------


def _scene(**fields) -> WorldScene:
    values = {"id": "S1", "label": "Inn", "description": "An inn.", "image_url": DAY}
    return WorldScene(**{**values, "image_variants": dict(VARIANTS), **fields})


def test_normalize_keeps_known_phases_with_a_url():
    raw = {"night": f" {NIGHT} ", "day": DAY, "dawn": "", "dusk": 3, "noon": "x"}
    assert normalize_variants(raw) == {"night": NIGHT}
    assert normalize_variants({"dawn": None}) is None
    assert normalize_variants("night") is None


def test_session_copy_keeps_the_variants(monkeypatch):
    # Arrange
    monkeypatch.setattr(
        "backend.engine.sessions.session_assets._copy_into_session",
        lambda session_id, bucket, url: f"/data/s/{session_id}/{bucket}/{url.rsplit('/', 1)[1]}",
    )
    scene = _scene(image_variants={"night": "/data/lib/n.webp", "dusk": DUSK})

    # Act
    copied = clone_scene(scene, "sess", {})

    # Assert
    assert copied.image_variants == {"night": "/data/s/sess/scenes/n.webp", "dusk": DUSK}


def test_a_room_that_inherits_the_image_inherits_the_variants():
    origin = _scene()
    assert inherited_scene_variants(DAY, origin) == VARIANTS
    assert inherited_scene_variants("https://img/own.webp", origin) is None
    assert inherited_scene_variants(None, origin) is None


async def test_export_and_import_carry_the_files(setup_test_db, tmp_path, monkeypatch):
    # Arrange
    library = "/data/adventures/library/t1/scenes"
    async with TestSessionLocal() as db:
        db.add(AdventureTemplate(id="t1", title="T", original_prompt="p"))
        db.add(_scene(template_id="t1", image_variants={"night": f"{library}/n.webp"}))
        await db.commit()
        manifest = await AdventureExporter.build_full_manifest(db, "t1")
    monkeypatch.setattr(
        "backend.engine.adventures.adventure_exporter._localize_asset_path",
        lambda url, _dir, files: (
            files.setdefault(url, f"assets/{url.rsplit('/', 1)[1]}") if url else url
        ),
    )

    # Act
    files: dict[str, str] = {}
    _localize_manifest_images(manifest, str(tmp_path), files)
    exported = copy.deepcopy(manifest["scenes"][0]["image_variants"])
    resolve_scene_variants(manifest["scenes"], {"assets/n.webp": "/data/new/n.webp"})

    # Assert
    assert exported == {"night": "assets/n.webp"}
    assert f"{library}/n.webp" in files
    assert manifest["scenes"][0]["image_variants"] == {"night": "/data/new/n.webp"}


async def test_applying_a_manifest_keeps_the_stored_variants(setup_test_db):
    async with TestSessionLocal() as db:
        # Arrange
        db.add(_scene(template_id="t1"))
        await db.commit()
        ctx = ApplyContext.__new__(ApplyContext)
        ctx.existing_variants = await _collect_existing_variants(db, "t1")

    # Act / Assert: the manifest's own win, files missing from the archive do not count
    assert _scene_variants(ctx, {"id": "S1"}) == VARIANTS
    assert _scene_variants(ctx, {"id": "S1", "image_variants": {"dawn": DAY}}) == {"dawn": DAY}
    assert _scene_variants(ctx, {"id": "S1", "image_variants": {"dawn": "assets/x"}}) == VARIANTS
    assert _scene_variants(ctx, {"id": "S2"}) is None


async def test_clone_and_reset_keep_the_variants(setup_test_db):
    url = "/data/adventures/library/t1/scenes/n.webp"
    moved = {"night": url.replace("/t1/", "/t2/")}
    async with TestSessionLocal() as db:
        # Arrange
        adventure = AdventureTemplate(
            id="t1", title="T", original_prompt="p",
            original_manifest={"scenes": [{"id": "S1", "label": "Inn"}]},
        )  # fmt: skip
        db.add_all([adventure, _scene(template_id="t1", image_variants={"night": url})])
        await db.commit()

        # Act
        await _clone_scenes(db, "t1", "t2")
        await rebuild_template_world(db, adventure)
        await db.commit()
        rows = (await db.execute(select(WorldScene))).scalars().all()

    # Assert
    assert {row.template_id: row.image_variants for row in rows} == {
        "t1": {"night": url},
        "t2": moved,
    }
    manifest = clone_manifest_data(
        {"scenes": [{"image_variants": {"night": url}}]}, "C", "t1", "t2"
    )
    assert manifest["scenes"][0]["image_variants"] == moved


# --- Editor --------------------------------------------------------------------------------


def _user(user_id: str = "owner") -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id, t2i_settings={}, encrypted_api_keys={}, image_styles_catalog=[], tone_catalog=[]
    )


async def _seed_editor(db) -> None:
    db.add(AdventureTemplate(id="t1", title="T", original_prompt="p", owner_id="owner"))
    db.add(_scene(template_id="t1", image_variants={"dusk": DUSK}))
    await db.commit()


async def test_generate_adds_the_time_of_day_to_the_scene_prompt(setup_test_db, monkeypatch):
    # Arrange
    seen: dict = {}

    async def _draw(**kwargs):
        seen.update(kwargs)
        return NIGHT

    monkeypatch.setattr(MediaEngine, "generate_scene_image", _draw)
    async with TestSessionLocal() as db:
        await _seed_editor(db)

        # Act
        result = await routes.generate_scene_variant(
            "t1", "S1", "night", routes.VariantRequest(), db, _user()
        )
        removed = await routes.delete_scene_variant("t1", "S1", "dusk", db, _user())

    # Assert
    assert "An inn" in seen["prompt"]
    assert "Time of day: night." in seen["prompt"]
    assert result["image_variants"] == VARIANTS
    assert removed["image_variants"] == {"night": NIGHT}


async def test_a_failed_drawing_changes_nothing(setup_test_db, monkeypatch):
    # Arrange
    async def _nothing(**_kwargs):
        return None

    monkeypatch.setattr(MediaEngine, "generate_scene_image", _nothing)
    async with TestSessionLocal() as db:
        await _seed_editor(db)

        # Act
        with pytest.raises(HTTPException) as error:
            await routes.generate_scene_variant(
                "t1", "S1", "night", routes.VariantRequest(), db, _user()
            )
        scene = (await db.execute(select(WorldScene))).scalars().one()

        # Assert
        assert error.value.status_code == 502
        assert scene.image_variants == {"dusk": DUSK}


async def test_upload_and_foreign_adventures(setup_test_db, monkeypatch, tmp_path):
    # Arrange
    monkeypatch.setattr(routes, "_store_uploaded_visual", lambda *args: f"/data/up/{args[3]}.png")
    picture = io.BytesIO()
    Image.new("RGB", (30, 20)).save(picture, "PNG")

    def _file(content: bytes) -> UploadFile:
        return UploadFile(io.BytesIO(content), headers=Headers({"content-type": "image/png"}))

    async with TestSessionLocal() as db:
        await _seed_editor(db)

        # Act
        stored = await routes.upload_scene_variant(
            "t1", "S1", "dawn", _file(picture.getvalue()), db, _user()
        )
        failures = []
        for call in (
            routes.upload_scene_variant("t1", "S1", "dawn", _file(b"text"), db, _user()),
            routes.upload_scene_variant("t1", "S1", "dawn", _file(b""), db, _user("other")),
            routes.generate_scene_variant(
                "t1", "S1", "dawn", routes.VariantRequest(), db, _user("other")
            ),
            routes.delete_scene_variant("t1", "S1", "dawn", db, _user("other")),
            routes.delete_scene_variant("t1", "NOPE", "dawn", db, _user()),
        ):
            with pytest.raises(HTTPException) as error:
                await call
            failures.append(error.value.status_code)

    # Assert
    assert stored["image_variants"] == {"dawn": "/data/up/S1_dawn.png", "dusk": DUSK}
    assert failures == [400, 404, 404, 404, 404]


@pytest.mark.parametrize(
    ("adventure", "warned"),
    [
        ({"clock_enabled": True, "time_system": "relative"}, False),
        ({"clock_enabled": True, "time_system": "units"}, True),
        ({"clock_enabled": False}, True),
    ],
)
def test_validator_and_feature_module(adventure, warned):
    # Arrange
    scenes = [{"id": "S1", "label": "Inn", "description": "d", "image_variants": VARIANTS}]
    manifest = {"adventure": adventure, "scenes": scenes}

    # Act
    codes = {finding.code for finding in validate_adventure(manifest)}

    # Assert
    assert ("scene_variants_without_clock" in codes) is warned
    assert content_flags({}, scenes, [])["scene_variants"] is True
    assert content_flags({}, [{"id": "S1"}], [])["scene_variants"] is False
