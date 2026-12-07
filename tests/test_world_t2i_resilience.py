"""Regression tests for world-generation T2I credential checks and failure resilience."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from backend.core.api_keys import SOURCE_MISSING, EffectiveKeys, PersonalKeyRequiredError
from backend.core.config import Settings
from backend.core.llm_router import GameMasterLLM
from backend.engine.world.world_generator import WorldGenerator, _validate_t2i_prerequisites
from backend.engine.world.world_manifest_applier import apply_manifest
from backend.models.adventure_template import AdventureTemplate
from backend.models.user import User
from backend.models.world_entity import WorldScene
from tests.conftest import TestSessionLocal

_REAL_GENERATE_WORLD = WorldGenerator.generate_world


@pytest.mark.parametrize("provider", ("comfyui", "ollama", "stable_diffusion"))
def test_keyless_image_providers_do_not_require_api_keys(provider: str) -> None:
    # Arrange
    user = SimpleNamespace(
        t2i_settings={
            "provider": provider,
            "advanced_model": "sdxl.safetensors",
            "simple_model": "sdxl.safetensors",
        },
        encrypted_api_keys={},
    )

    # Act / Assert
    _validate_t2i_prerequisites(
        user,
        need_scene_images=True,
        need_npc_images=True,
        need_item_images=True,
        need_protagonist_image=True,
    )


def test_cloud_image_provider_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(Settings, "get_env_api_key", lambda _self, _provider: None)
    user = SimpleNamespace(
        t2i_settings={"provider": "openai", "advanced_model": "gpt-image-1"},
        encrypted_api_keys={},
    )

    # Act / Assert: missing server/personal key raises ValueError
    with pytest.raises(ValueError, match="API key missing for advanced image provider 'openai'"):
        _validate_t2i_prerequisites(
            user,
            need_scene_images=True,
            need_npc_images=False,
            need_item_images=False,
            need_protagonist_image=False,
        )

    # Arrange: blocked by personal key policy raises PersonalKeyRequiredError
    user.encrypted_api_keys = EffectiveKeys({"google": "enc"}, {"openai": SOURCE_MISSING})

    # Act / Assert
    with pytest.raises(PersonalKeyRequiredError):
        _validate_t2i_prerequisites(
            user,
            need_scene_images=True,
            need_npc_images=False,
            need_item_images=False,
            need_protagonist_image=False,
        )


async def test_generate_world_fails_fast_before_llm_on_missing_t2i_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setattr(Settings, "get_env_api_key", lambda _self, _provider: None)
    monkeypatch.setattr(WorldGenerator, "generate_world", _REAL_GENERATE_WORLD)
    mock_llm = AsyncMock()
    monkeypatch.setattr(GameMasterLLM, "aexecute_complex_task", mock_llm)
    user = SimpleNamespace(
        llm_settings={"generator_model_provider": "openai", "generator_model": "gpt-4o"},
        t2i_settings={"provider": "openai", "advanced_model": "gpt-image-1"},
        encrypted_api_keys={},
    )

    # Act / Assert
    with pytest.raises(ValueError, match="API key missing for advanced image provider 'openai'"):
        await WorldGenerator.generate_world(
            db=AsyncMock(),
            user=user,
            template_id="tpl-fail-fast",
            title="Fail Fast",
            original_prompt="A short test.",
            generate_scene_images=True,
        )
    mock_llm.assert_not_awaited()


async def test_apply_manifest_falls_back_to_placeholders_when_t2i_prerequisites_fail(
    auth_client, setup_test_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    monkeypatch.setattr(Settings, "get_env_api_key", lambda _self, _provider: None)
    monkeypatch.setattr(
        "backend.engine.media.media_engine.MediaEngine.generate_placeholder",
        AsyncMock(return_value="/data/placeholder.svg"),
    )
    template_id = "t2i-fallback-tpl"
    async with TestSessionLocal() as db:
        owner = (await db.execute(select(User).limit(1))).scalars().first()
        db.add(
            AdventureTemplate(
                id=template_id,
                title="Fallback Test",
                owner_id=owner.id,
                rule_enforcement_mode="rpg",
            )
        )
        await db.commit()

        user = SimpleNamespace(
            id=owner.id,
            t2i_settings={"provider": "openai", "advanced_model": "gpt-image-1"},
            encrypted_api_keys={},
            image_styles_catalog=None,
        )
        manifest = {
            "protagonist": {"name": "Hero"},
            "scenes": [{"id": "START", "label": "Start", "description": "A quiet room."}],
        }

        # Act
        await apply_manifest(
            db,
            template_id,
            manifest,
            user=user,
            gen_scenes=True,
            gen_protagonist_image=True,
        )

    # Assert
    async with TestSessionLocal() as db:
        scenes = (
            (await db.execute(select(WorldScene).where(WorldScene.template_id == template_id)))
            .scalars()
            .all()
        )
        adventure = await db.get(AdventureTemplate, template_id)
        assert [scene.id for scene in scenes] == ["START"]
        assert adventure is not None
        assert adventure.creation_error is not None
        assert "Images were skipped and placeholders were used" in adventure.creation_error
        assert "API key missing for advanced image provider 'openai'" in adventure.creation_error
