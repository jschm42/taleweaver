"""Suggested OpenRouter models: three ready-made sets for people who do not know model names.

Every role lists candidates in order of preference. The live catalog decides: the first
candidate OpenRouter still offers is suggested, with its current price, so a retired model does
not break the setup. All first choices passed the capability test of their pass
(``backend/core/model_capability_probe.py``). Keep ``docs/model-selection.md`` in sync.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Literal, Optional

import httpx

CATALOG_URL = "https://openrouter.ai/api/v1/models"
_CACHE_TTL_SECONDS = 600
_TIMEOUT = 15.0

SetId = Literal["budget", "balanced", "premium"]

# LLM passes of a set; the Play-Agent and the memory use the fast model.
LLM_ROLES: dict[str, tuple[str, ...]] = {
    "fast": ("small", "play_agent", "compression"),
    "story": ("complex",),
    "builder": ("generator",),
}
IMAGE_ROLES: dict[str, str] = {"image_quick": "simple", "image_detailed": "advanced"}

_DEEPSEEK = ("deepseek/deepseek-v4.1-flash-1214", "deepseek/deepseek-v4.1-flash")
_HAIKU = ("anthropic/claude-haiku-5.5", "~anthropic/claude-haiku-latest")
_SONNET = ("anthropic/claude-sonnet-5.6", "anthropic/claude-sonnet-5.5")
_OPUS = ("anthropic/claude-opus-5.6", "anthropic/claude-opus-5.5")
_FLUX_KLEIN = ("black-forest-labs/flux-3-image-klein", "black-forest-labs/flux.2-klein-4b")
_FLUX = ("black-forest-labs/flux-3-1-image", "black-forest-labs/flux-3-image")
_NANO_BANANA = ("google/gemini-nano-banana-3", "google/gemini-nano-banana-2.1")

# Typical tokens of one narrated turn: (input, output). See docs/token-cost-guide.md.
_TURN_TOKENS = {"fast": (8000, 400), "story": (9000, 500)}
_TURNS_PER_ESTIMATE = 100


@dataclass(frozen=True)
class ModelSetSpec:
    id: SetId
    title: str
    description: str
    candidates: dict[str, tuple[str, ...]]


MODEL_SETS: tuple[ModelSetSpec, ...] = (
    ModelSetSpec(
        id="budget",
        title="Low cost",
        description="One fast, inexpensive model for everything. Good for trying things out.",
        candidates={
            "fast": _DEEPSEEK,
            "story": _DEEPSEEK,
            "builder": _DEEPSEEK,
            "image_quick": _FLUX_KLEIN,
            "image_detailed": _FLUX_KLEIN,
        },
    ),
    ModelSetSpec(
        id="balanced",
        title="Balanced",
        description="Better prose and adventures, with a fast model for the rules.",
        candidates={
            "fast": _HAIKU,
            "story": _SONNET,
            "builder": _SONNET,
            "image_quick": _FLUX_KLEIN,
            "image_detailed": _FLUX,
        },
    ),
    ModelSetSpec(
        id="premium",
        title="Best quality",
        description="The strongest storyteller and world builder, and the most detailed images.",
        candidates={
            "fast": _HAIKU,
            "story": _OPUS,
            "builder": _OPUS,
            "image_quick": _FLUX,
            "image_detailed": _NANO_BANANA,
        },
    ),
)
RECOMMENDED_SET: SetId = "balanced"


@dataclass(frozen=True)
class CatalogModel:
    id: str
    name: str
    input_price: float
    output_price: float


Catalog = dict[str, CatalogModel]
_cache: dict[str, tuple[float, Catalog]] = {}


def clear_cache() -> None:
    _cache.clear()


def _price(pricing: Any, key: str) -> float:
    try:
        return float(pricing.get(key) or 0)
    except (AttributeError, TypeError, ValueError):
        return 0.0


def _parse_catalog(payload: Any) -> Catalog:
    items = payload.get("data") if isinstance(payload, dict) else None
    catalog: Catalog = {}
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            continue
        pricing = item.get("pricing")
        catalog[item["id"]] = CatalogModel(
            id=item["id"],
            name=str(item.get("name") or item["id"]),
            input_price=_price(pricing, "prompt"),
            output_price=_price(pricing, "completion"),
        )
    return catalog


async def _load_catalog(client: Optional[httpx.AsyncClient]) -> Catalog:
    """The live catalog; empty when OpenRouter cannot be reached."""
    cached = _cache.get(CATALOG_URL)
    if cached and time.monotonic() - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]
    params = {"output_modalities": "all"}
    try:
        if client is not None:
            response = await client.get(CATALOG_URL, params=params)
        else:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as own_client:
                response = await own_client.get(CATALOG_URL, params=params)
        response.raise_for_status()
        catalog = _parse_catalog(response.json())
    except (httpx.HTTPError, ValueError):
        return {}
    if catalog:
        _cache[CATALOG_URL] = (time.monotonic(), catalog)
    return catalog


def _pick(candidates: tuple[str, ...], catalog: Catalog) -> CatalogModel:
    """The first available candidate; the first one when the catalog is unknown or has none."""
    for model_id in candidates:
        if model_id in catalog:
            return catalog[model_id]
    return CatalogModel(candidates[0], candidates[0], 0.0, 0.0)


def _turn_estimate(models: dict[str, CatalogModel]) -> Optional[float]:
    """Dollars for 100 narrated turns without prompt caching; ``None`` without prices."""
    total = 0.0
    for role, (tokens_in, tokens_out) in _TURN_TOKENS.items():
        model = models[role]
        if model.input_price <= 0:
            return None
        total += tokens_in * model.input_price + tokens_out * model.output_price
    return round(total * _TURNS_PER_ESTIMATE, 2)


@dataclass(frozen=True)
class ModelSet:
    spec: ModelSetSpec
    models: dict[str, CatalogModel]
    estimate: Optional[float]


async def resolve_model_sets(client: Optional[httpx.AsyncClient] = None) -> list[ModelSet]:
    """All sets with the models OpenRouter offers today."""
    catalog = await _load_catalog(client)
    resolved = []
    for spec in MODEL_SETS:
        models = {role: _pick(ids, catalog) for role, ids in spec.candidates.items()}
        resolved.append(ModelSet(spec, models, _turn_estimate(models)))
    return resolved


def llm_changes(model_set: ModelSet) -> dict[str, Any]:
    """LLM settings of a set. Pinned OpenRouter providers are cleared: they rarely host it."""
    changes: dict[str, Any] = {"preferred_provider": "openrouter", "openrouter_provider": ""}
    for role, passes in LLM_ROLES.items():
        for prefix in passes:
            changes[f"{prefix}_model"] = model_set.models[role].id
            changes[f"{prefix}_model_provider"] = "openrouter"
            changes[f"{prefix}_openrouter_provider"] = ""
    return changes


def image_changes(model_set: ModelSet) -> dict[str, Any]:
    changes: dict[str, Any] = {"provider": "openrouter"}
    for role, prefix in IMAGE_ROLES.items():
        changes[f"{prefix}_model"] = model_set.models[role].id
        changes[f"{prefix}_model_provider"] = "openrouter"
    return changes
