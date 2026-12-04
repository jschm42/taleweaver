"""Character helpers of the manifest applier: starting items, stats and portraits.

The characters themselves are stored by ``roster_apply.persist_roster``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from backend.core.config import settings
from backend.engine.audio.elevenlabs_voices import (
    custom_voice_id,
    load_voice_catalog,
    resolve_voice_reference,
)
from backend.engine.manifest_apply.assets import needs_image
from backend.engine.manifest_apply.context import ApplyContext
from backend.engine.manifest_apply.visuals import (
    generate_image,
    pick_existing_image,
    placeholder_image,
    t2i_config,
    uses_advanced_model,
)
from backend.engine.media.image_prompt_context import (
    build_protagonist_image_prompt,
)

EQUIPMENT_SLOTS = (
    "Head", "Chest", "Arms", "Legs", "Hands", "Feet", "Ring_1", "Ring_2", "Neck", "MainHand", "OffHand",
)  # fmt: skip


@dataclass
class StartingItems:
    """Protagonist items declared in the manifest."""

    equipped_ids: dict[str, str] = field(default_factory=dict)  # item_id -> slot
    inventory_ids: set[str] = field(default_factory=set)
    item_defs: dict[str, dict[str, Any]] = field(default_factory=dict)


def empty_equipment() -> dict[str, None]:
    return dict.fromkeys(EQUIPMENT_SLOTS)


def collect_starting_items(prot: dict[str, Any]) -> StartingItems:
    items = StartingItems()
    for slot, val in (prot.get("starting_equipment") or {}).items():
        item_id = val.get("id") if isinstance(val, dict) else val
        if not item_id:
            continue
        items.equipped_ids[item_id] = slot
        if isinstance(val, dict):
            items.item_defs[item_id] = val
    for item in prot.get("starting_inventory") or []:
        item_id = item.get("id") if isinstance(item, dict) else item
        if not item_id:
            continue
        items.inventory_ids.add(item_id)
        if isinstance(item, dict):
            items.item_defs[item_id] = item
    return items


def starting_stats(prot: dict[str, Any]) -> dict[str, Any]:
    stats = dict(prot.get("stats") or {})
    # Generated manifests carry special actions at top level, exported ones inside `stats`.
    specials = prot.get("special_actions") or stats.get("special_actions") or []
    stats["special_actions"] = specials
    stats["unlocked_actions"] = [
        act.get("id") for act in specials if isinstance(act, dict) and not act.get("is_locked")
    ]
    talents = prot.get("talents") or stats.get("talents") or []
    stats["talents"] = talents
    stats["unlocked_talents"] = [
        t.get("id") for t in talents if isinstance(t, dict) and not t.get("is_locked")
    ]
    stats["talent_uses"] = {}
    return stats


async def _generate_portrait(ctx: ApplyContext, avatar: Any, image_key: str) -> Optional[str]:
    from backend.engine.media.media_engine import MediaEngine

    prompt = build_protagonist_image_prompt(
        avatar.name,
        avatar.role,
        avatar.description,
        plot=ctx.manifest.get("plot"),
        appearance=avatar.appearance,
    )
    user_config, api_keys = t2i_config(ctx)
    return await generate_image(
        ctx,
        status=f"Envisioning Portrait for {avatar.name}...",
        prompt=prompt,
        factory=lambda: MediaEngine.generate_entity_image(
            prompt,
            ctx.template_id,
            image_key,
            "NPC",
            user_config,
            api_keys,
            style_instruction=ctx.style_instruction,
            use_advanced_model=uses_advanced_model(ctx, "protagonist_model_quality", "advanced"),
        ),  # fmt: skip
        timeout=float(settings.VISUAL_TIMEOUT),
        failure_label=f"Protagonist image generation for {ctx.template_id}",
    )


async def resolve_portrait(
    ctx: ApplyContext, avatar: Any, prot: dict[str, Any], image_key: str = "PROTAGONIST"
) -> Optional[str]:
    """A character's portrait: existing or reused image, a generated one, the stored one, or a
    placeholder. ``avatar.profile_image`` is the stored portrait, ``prot`` the incoming data."""
    image_url = await pick_existing_image(
        ctx,
        kind="protagonist",
        label=f"Protagonist ({avatar.name})",
        source_asset_id=prot.get("source_asset_id"),
        before=[ctx.existing_images.get(image_key)],
        after=[prot.get("profile_image")],
    )
    if not needs_image(image_url):
        return image_url
    if ctx.user and ctx.gen_protagonist_image:
        image_url = await _generate_portrait(ctx, avatar, image_key)
    if not needs_image(image_url):
        return image_url
    current = avatar.profile_image
    if current and current.startswith("/data/"):
        return current
    return await placeholder_image(ctx, image_key, category="SCENE")


def stored_voice(voice: Optional[str]) -> Optional[str]:
    """Custom voices stay; a voice name the world builder wrote becomes its list id."""
    if not voice or custom_voice_id(voice):
        return voice
    return resolve_voice_reference(voice, load_voice_catalog()) or voice
