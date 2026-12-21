"""
MediaEngine handles AI image generation for scenes and entities.
Integrated with LiteLLM to support OpenAI (DALL-E), OpenRouter, and Google (Imagen), while using the direct BFL API for Black Forest Labs.
"""

import asyncio
import base64
import logging
import os
import re
import shutil
import uuid
from typing import Any, Optional
from urllib.parse import urlsplit, urlunsplit

import litellm
import requests
from PIL import Image

from backend.core import prompts
from backend.core.api_keys import resolve_api_key
from backend.core.config import settings
from backend.engine.media.ai_provenance import thumbnail_save_kwargs
from backend.engine.media.asset_naming import (
    DEFAULT_IMAGE_FORMAT,
    asset_filename,
    encode_image,
    image_extension,
)
from backend.engine.media.bfl_payloads import build_bfl_payload, resolve_bfl_model_alias
from backend.engine.media.comfyui import generate_image as generate_comfyui_image
from backend.engine.media.image_generation_support import (
    build_litellm_image_kwargs,
    build_ollama_request,
    build_openrouter_chat_kwargs,
    build_openrouter_image_payload,
    build_stable_diffusion_payload,
    ensure_local_ollama_model,
    extract_chat_image_payload,
    extract_image_payload,
    extract_openrouter_image,
    inject_style_instruction,
    is_chat_only_model_error,
    is_moderation_error,
    is_static_only_placeholder_category,
    local_image_edge,
    openrouter_headers,
    placeholder_extension,
    poll_bfl_sample_url,
    post_openrouter_images,
    resolve_color_theme,
    resolve_required_api_key,
    retry_openrouter_minimal,
)
from backend.engine.media.image_prompt_context import appearance_context, with_context
from backend.engine.media.lumigen import generate_image as generate_lumigen_image
from backend.utils.image_generator import (
    OrganicGradientStrategy,
    PlaceholderImageGenerator,
)
from backend.utils.path_security import (
    ensure_within_base_dir,
    local_path_to_data_url,
    sanitize_relative_segment,
)
from backend.utils.path_security import (
    ensure_within_data_dir as ensure_within_data_dir_shared,
)
from backend.utils.path_security import (
    sanitize_path_component as sanitize_path_component_shared,
)
from backend.utils.svg_generator import SVGPlaceholderGenerator

logger = logging.getLogger(__name__)

BFL_DEFAULT_MODEL = "black_forest_labs/flux-pro-1.1"
BFL_API_BASE = "https://api.bfl.ai/v1"
COVER_ASPECT_RATIO = "2:3"
# Protagonist and NPC portraits share the 2:3 format of the stage cards and hover cards.
PORTRAIT_ASPECT_RATIO = "2:3"
PORTRAIT_ENTITY_TYPES = ("NPC", "PROTAGONIST", "CHARACTER")

# Use centralized prompts
NO_TEXT_IMAGE_PROMPT_SUFFIX = prompts.NO_TEXT_IMAGE_PROMPT_SUFFIX


_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_SAFE_PATH_COMPONENT_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

_FRONTEND_SVG_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "frontend", "src", "assets", "svg")
)

_ITEM_PLACEHOLDER_ASSET_BY_TYPE = {
    "CONTAINER": "chest.svg",
    "CONSTRUCTABLE": "constructable.svg",
    "CONSUMABLE": "potion.svg",
    "READABLE": "scroll.svg",
    "WEAPON": "sword.svg",
    "KEY": "key.svg",
}


def _sanitize_path_component(value: Optional[str]) -> Optional[str]:
    """Return a safe single path component, or None when invalid."""
    return sanitize_path_component_shared(value)


def _ensure_within_data_dir(path: str) -> str:
    """Validate that a path resolves inside DATA_DIR and return its absolute form."""
    return ensure_within_data_dir_shared(path)


def _safe_data_path(*parts: str) -> str:
    """Build a safe path under DATA_DIR."""
    safe_parts: list[str] = []
    for part in parts:
        safe_part = _sanitize_path_component(part)
        if not safe_part:
            raise ValueError("Invalid path component.")
        safe_parts.append(safe_part)
    return _ensure_within_data_dir(os.path.join(settings.DATA_DIR, *safe_parts))


def _normalize_output_filename(filename: Optional[str], extension: str) -> str:
    """Return a sanitized output filename with a safe image extension."""
    ext = "jpg" if extension.lower() == "jpeg" else extension.lower()
    candidate = (filename or "").strip()
    if not candidate:
        return f"{uuid.uuid4()}.{ext}"

    # Keep only the final segment to prevent directory traversal.
    candidate = os.path.basename(candidate)
    stem, _original_ext = os.path.splitext(candidate)
    stem = _SAFE_FILENAME_RE.sub("_", stem).strip("._")
    if not stem:
        stem = str(uuid.uuid4())

    # Always enforce trusted extension selected by server-side format.
    return f"{stem}.{ext}"


def _normalize_svg_filename(filename: Optional[str], default_stem: str) -> str:
    """Return a sanitized svg filename."""
    candidate = (filename or "").strip()
    if candidate:
        candidate = os.path.basename(candidate)
        stem, _ext = os.path.splitext(candidate)
        stem = _SAFE_FILENAME_RE.sub("_", stem).strip("._")
    else:
        stem = _SAFE_FILENAME_RE.sub("_", default_stem).strip("._")
    if not stem:
        stem = str(uuid.uuid4())
    return f"{stem}.svg"


def _select_static_placeholder_asset(category: str) -> Optional[str]:
    """Resolve static SVG placeholder source path for supported categories."""
    cat = (category or "").upper()
    if cat == "NPC":
        return os.path.join(_FRONTEND_SVG_ROOT, "npcs", "silhouette.svg")

    if cat == "ITEM":
        filename = "pouch.svg"
    elif cat.startswith("ITEM_"):
        item_type = cat.removeprefix("ITEM_").split("_", 1)[0]
        filename = _ITEM_PLACEHOLDER_ASSET_BY_TYPE.get(item_type, "pouch.svg")
    else:
        return None

    return os.path.join(_FRONTEND_SVG_ROOT, "items", filename)


def _resolved_inside_data(candidate: str) -> str:
    """Resolve *candidate* with realpath and enforce containment inside DATA_DIR."""
    data_root = os.path.abspath(os.path.realpath(settings.DATA_DIR))
    real = os.path.abspath(os.path.realpath(_ensure_within_data_dir(candidate)))
    if (
        not real.startswith(data_root + os.sep)
        or os.path.commonpath([real, data_root]) != data_root
    ):
        raise ValueError("Resolved path escapes DATA_DIR.")
    return real


def _is_svg_image_file(file_path: str, ext: str) -> bool:
    if ext.lower() == ".svg":
        return True
    try:
        safe_path = _resolved_inside_data(file_path)
    except ValueError:
        return False
    if not os.path.isfile(safe_path):
        return False
    try:
        with open(safe_path, "rb") as f:
            return b"<svg" in f.read(512).lower()
    except OSError:
        return False


def _resolve_output_dir(target_dir: str) -> str:
    """Resolve an output directory to a validated location inside DATA_DIR."""
    candidate = str(target_dir or "").strip()
    if not candidate:
        raise ValueError("Target directory is required.")
    if ".." in candidate:
        raise ValueError("Directory traversal not allowed")
    if os.path.isabs(candidate):
        return _ensure_within_data_dir(candidate)

    # Check if candidate is relative to repository root but already starts with DATA_DIR
    candidate_abs = os.path.abspath(candidate)
    try:
        return _ensure_within_data_dir(candidate_abs)
    except ValueError:
        # If not, candidate is relative to DATA_DIR, so append it under DATA_DIR.
        safe_parts: list[str] = []
        for part in re.split(r"[\\/]+", candidate):
            if not part:
                continue
            safe_part = _sanitize_path_component(part)
            if not safe_part:
                raise ValueError("Invalid target directory.") from None
            safe_parts.append(safe_part)
        if not safe_parts:
            raise ValueError("Invalid target directory.") from None
        return _safe_data_path(*safe_parts)


def _resolve_image_target_dir(target_dir: Optional[str], adventure_id: Optional[str]) -> str:
    """Default to the adventure library folder; otherwise validate the requested directory."""
    if target_dir is not None:
        return _resolve_output_dir(target_dir)
    if adventure_id:
        return _safe_data_path("adventures", "library", adventure_id)
    return _safe_data_path("adventures", "library")


def _write_binary_file(filepath: str, payload: bytes) -> None:
    """Persist bytes to a validated DATA_DIR file path."""
    if ".." in filepath:
        raise ValueError("Path traversal detected")
    filename = os.path.basename(filepath)
    if not re.match(r"^[A-Za-z0-9._-]+$", filename):
        raise ValueError("Invalid filename pattern")

    safe_filepath = _ensure_within_data_dir(filepath)
    parent_dir = os.path.dirname(safe_filepath)
    if not parent_dir:
        raise ValueError("Invalid filepath: missing parent directory.")
    safe_parent_dir = _ensure_within_data_dir(parent_dir)
    safe_filename = sanitize_relative_segment(os.path.basename(safe_filepath))
    if not safe_filename:
        raise ValueError("Invalid filepath: invalid filename.")
    safe_filepath = ensure_within_base_dir(
        os.path.join(safe_parent_dir, safe_filename), safe_parent_dir
    )
    # Re-verify containment at the sink so the taint analysis trusts the path; the parent
    # folder is derived from the checked file path, never created from an unchecked one.
    data_root = os.path.abspath(os.path.realpath(settings.DATA_DIR))
    safe_filepath = os.path.abspath(os.path.realpath(safe_filepath))
    if not safe_filepath.startswith(data_root + os.sep):
        raise ValueError("Invalid filepath: escapes DATA_DIR.")
    os.makedirs(os.path.dirname(safe_filepath), exist_ok=True)
    with open(safe_filepath, "wb") as file_handle:
        file_handle.write(payload)


def _build_output_filepath(target_dir: str, filename: Optional[str], extension: str) -> str:
    """Build a validated output file path inside DATA_DIR."""
    resolved_dir = _ensure_within_data_dir(target_dir)
    os.makedirs(resolved_dir, exist_ok=True)
    safe_filename = _normalize_output_filename(filename, extension)
    return _ensure_within_data_dir(os.path.join(resolved_dir, safe_filename))


def _redact_url_for_logs(url: str) -> str:
    """Redact URL query/fragment so signed tokens are not logged."""
    try:
        parts = urlsplit(url or "")
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    except ValueError:
        return "<invalid-url>"


def _safe_prompt_summary(prompt: str) -> str:
    """Return a non-sensitive summary of a prompt for logging."""
    return f"len={len(prompt or '')}"


def _sanitize_generation_kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
    """Return generation kwargs safe for logs."""
    sanitized = dict(kwargs)
    if "api_key" in sanitized:
        sanitized["api_key"] = "<redacted>"
    if "prompt" in sanitized:
        sanitized["prompt"] = _safe_prompt_summary(str(sanitized.get("prompt") or ""))
    if "messages" in sanitized:
        sanitized["messages"] = "<redacted>"
    return sanitized


class MediaEngine:
    @staticmethod
    def _resolve_sd_dimensions(target_type: str, min_long_edge: Optional[int]) -> tuple[int, int]:
        edge = min_long_edge or 1024
        if edge <= 0:
            edge = 1024

        t_type = (target_type or "").upper()

        def round_to_8(val: float) -> int:
            return int(round(val / 8.0) * 8)

        if t_type == "COVER":
            return round_to_8(edge * 2.0 / 3.0), round_to_8(edge)
        elif t_type == "SCENE":
            return round_to_8(edge), round_to_8(edge * 9.0 / 16.0)
        elif t_type in PORTRAIT_ENTITY_TYPES:
            return round_to_8(edge * 2.0 / 3.0), round_to_8(edge)
        else:
            # OBJECT, ITEM, etc.
            return round_to_8(edge), round_to_8(edge)

    @staticmethod
    async def _copy_static_svg_placeholder(
        target_dir: str,
        entity_id: str,
        category: str,
        filename: Optional[str] = None,
    ) -> Optional[str]:
        """Copy a curated static SVG placeholder into DATA_DIR and return its /data URL."""
        source_asset = _select_static_placeholder_asset(category)
        if not source_asset:
            return None
        if not os.path.exists(source_asset):
            logger.warning("Static SVG placeholder asset not found: %s", source_asset)
            return None

        safe_target_dir = _resolve_output_dir(target_dir)
        os.makedirs(safe_target_dir, exist_ok=True)

        default_stem = f"placeholder_{entity_id}_{uuid.uuid4().hex[:6]}"
        safe_filename = _normalize_svg_filename(filename, default_stem)
        filepath = _ensure_within_data_dir(os.path.join(safe_target_dir, safe_filename))
        await asyncio.to_thread(shutil.copyfile, source_asset, filepath)

        rel_path = os.path.relpath(filepath, settings.DATA_DIR).replace("\\", "/")
        return f"/data/{rel_path}"

    @staticmethod
    async def cleanup_adventure_assets(adventure_id: str):
        """Removes all generated assets for an adventure from disk."""
        target_dir = _safe_data_path("adventures", "library", adventure_id)
        if os.path.exists(target_dir):
            try:
                # Use a thread pool executor for blocking I/O if needed,
                # but for simplicity we'll just use shutil in this async context.
                shutil.rmtree(target_dir)
                logger.info("Cleaned up assets for adventure %s", adventure_id)
            except OSError as e:
                logger.error("Failed to cleanup assets for adventure %s: %s", adventure_id, e)

    @staticmethod
    async def _generate_thumbnail(filepath: str, max_size: int = 480):
        """Creates a thumbnail for the given image file if it doesn't exist."""
        try:
            if ".." in filepath:
                raise ValueError("Path traversal detected")
            data_root = os.path.abspath(os.path.realpath(settings.DATA_DIR))
            safe_filepath = _resolved_inside_data(filepath)
            source_stem, ext = os.path.splitext(os.path.basename(safe_filepath))
            safe_thumb_name = sanitize_relative_segment(f"{source_stem}_thumb{ext}")
            if not safe_thumb_name:
                raise ValueError("Invalid thumbnail filename.")
            if not re.match(r"^[A-Za-z0-9._-]+$", safe_thumb_name):
                raise ValueError("Invalid thumbnail filename pattern")
            thumb_path = _resolved_inside_data(
                os.path.join(os.path.dirname(safe_filepath), safe_thumb_name)
            )
            # Re-verify containment at the sink so the taint analysis trusts both paths.
            if not safe_filepath.startswith(data_root + os.sep) or not thumb_path.startswith(
                data_root + os.sep
            ):
                raise ValueError("Invalid thumbnail path: escapes DATA_DIR.")
            # Avoid re-generating if it already exists
            if os.path.exists(thumb_path):
                return thumb_path

            if _is_svg_image_file(safe_filepath, ext):
                shutil.copy2(safe_filepath, thumb_path)
                return thumb_path

            # Use to_thread for blocking PIL operations
            def _resize():
                with Image.open(safe_filepath) as img:
                    mark = thumbnail_save_kwargs(img)
                    img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
                    img_to_save = img.convert("RGB") if img.mode in ("RGBA", "P") else img
                    img_to_save.save(thumb_path, optimize=True, quality=80, **mark)
                return thumb_path

            return await asyncio.to_thread(_resize)
        except Exception as e:
            logger.error("Failed to generate thumbnail for %s: %s", filepath, e)
            return None

    @staticmethod
    async def ensure_thumbnails(adventure_id: str):
        """Scans the library for an adventure and ensures all images have thumbnails."""
        target_dir = _safe_data_path("adventures", "library", adventure_id)
        if not os.path.exists(target_dir):
            return

        image_extensions = {".jpg", ".jpeg", ".png", ".webp"}
        tasks = []
        for root, _, files in os.walk(target_dir):
            for file in files:
                base, ext = os.path.splitext(file)
                if ext.lower() in image_extensions and not base.endswith("_thumb"):
                    filepath = os.path.join(root, file)
                    tasks.append(MediaEngine._generate_thumbnail(filepath))

        if tasks:
            logger.info(
                "Generating %d missing thumbnails for adventure %s", len(tasks), adventure_id
            )
            await asyncio.gather(*tasks)

    @classmethod
    def _get_litellm(cls) -> Any:
        return litellm

    @staticmethod
    def _sanitize_prompt(prompt: str) -> str:
        """Corrects common typos that trigger safety filters (e.g. 'raping' -> 'rapping')."""
        # Case-insensitive replacement of 'raping' with 'rapping', but only if preceded by 'rap', 'battle', etc.
        # or as a standalone word that is clearly a typo in this context.
        # Actually, in a TTRPG/Creative context, 'raping' is almost always a typo for 'rapping'.
        return re.sub(r"(\b)raping(\b)", r"\1rapping\2", prompt, flags=re.IGNORECASE)

    @staticmethod
    def _apply_no_text_instruction(prompt: str) -> str:
        """Append a global no-text instruction to image prompts when missing."""
        prompt = prompt.strip()
        # Remove trailing dots to avoid double dots when appending suffix
        while prompt.endswith("."):
            prompt = prompt[:-1].strip()

        normalized = MediaEngine._sanitize_prompt(prompt)
        if prompts.NO_TEXT_IMAGE_PROMPT_SUFFIX.lower() in normalized.lower():
            return normalized
        # Combine instructions for better enforcement
        return f"{normalized}. {prompts.NO_TEXT_IMAGE_PROMPT_SUFFIX}"

    @staticmethod
    def _normalize_black_forest_labs_model(model: str) -> str:
        """Return a BFL model slug suitable for the direct API.

        If the saved model is still an OpenAI-style default, fall back to a valid
        BFL FLUX model so older settings do not silently generate nothing.
        """
        normalized = (model or "").strip()
        if not normalized:
            return BFL_DEFAULT_MODEL

        lowered = normalized.lower()
        if lowered.startswith(("openai/", "dall-e", "openrouter/", "google/", "gemini/")):
            return BFL_DEFAULT_MODEL.removeprefix("black_forest_labs/")

        normalized = normalized.removeprefix("black_forest_labs/")
        return resolve_bfl_model_alias(normalized)

    @staticmethod
    async def _generate_image_black_forest_labs_direct(
        prompt: str,
        model: str,
        api_key: str,
        target_dir: str,
        filename: Optional[str] = None,
        provider_options: Optional[dict[str, Any]] = None,
    ) -> Optional[str]:
        """Generate a BFL image by calling the REST API directly and polling for completion."""
        provider_options = provider_options or {}
        model_slug = MediaEngine._normalize_black_forest_labs_model(model)
        endpoint = f"{BFL_API_BASE}/{model_slug}"

        payload = build_bfl_payload(model_slug, prompt, provider_options)
        logger.info("BFL submission payload prepared (prompt_%s)", _safe_prompt_summary(prompt))

        response = await asyncio.to_thread(
            requests.post,
            endpoint,
            headers={"Content-Type": "application/json", "x-key": api_key},
            json=payload,
            timeout=settings.VISUAL_TIMEOUT,
        )
        if response.status_code != 200:
            logger.error("BFL image generation submit failed. status=%s", response.status_code)
            return None

        body = response.json()
        polling_url = body.get("polling_url")
        if not polling_url:
            logger.error("BFL response did not include polling_url")
            return None

        sample_url = await poll_bfl_sample_url(polling_url, api_key)
        if not sample_url:
            return None
        return await MediaEngine._save_remote_image(sample_url, target_dir, filename)

    @staticmethod
    async def _generate_image_openrouter_direct(
        prompt: str,
        model: str,
        api_key: Optional[str],
        target_dir: str,
        filename: Optional[str] = None,
        provider_options: Optional[dict[str, Any]] = None,
    ) -> Optional[str]:
        """Generates an image via OpenRouter's dedicated /api/v1/images endpoint."""
        provider_options = provider_options or {}
        image_format = provider_options.get("image_format", DEFAULT_IMAGE_FORMAT)
        image_quality = provider_options.get("image_quality", 85)

        clean_model = model.removeprefix("openrouter/")
        headers = openrouter_headers(api_key)
        payload = build_openrouter_image_payload(clean_model, prompt, provider_options)

        logger.info(
            "Calling OpenRouter image endpoint (https://openrouter.ai/api/v1/images) for model %s",
            clean_model,
        )
        response = await post_openrouter_images(headers, payload)

        error_msg = ""
        if response.status_code != 200:
            response, error_msg = await retry_openrouter_minimal(response, headers, payload)

        if response.status_code != 200:
            # If OpenRouter explicitly informs that it's a chat model or cannot be used with /images, try chat fallback
            if not is_chat_only_model_error(error_msg):
                raise RuntimeError(f"OpenRouter image generation failed: {error_msg}")
            logger.info(
                "Falling back to chat/completions with modalities=['image'] for %s", clean_model
            )
            return await MediaEngine._generate_image_openrouter_chat_fallback(
                prompt=prompt,
                model=model,
                api_key=api_key,
                target_dir=target_dir,
                filename=filename,
                provider_options=provider_options,
            )

        image_url, b64_data = extract_openrouter_image(response.json())
        if image_url:
            return await MediaEngine._save_remote_image(
                image_url, target_dir, filename, image_format, image_quality
            )
        return await MediaEngine._save_b64_image(
            b64_data, target_dir, filename, image_format, image_quality
        )

    @staticmethod
    async def _generate_image_openrouter_chat_fallback(
        prompt: str,
        model: str,
        api_key: Optional[str],
        target_dir: str,
        filename: Optional[str] = None,
        provider_options: Optional[dict[str, Any]] = None,
    ) -> Optional[str]:
        """Fallback image generation using OpenRouter /v1/chat/completions with modalities=['image']."""
        provider_options = provider_options or {}
        kwargs = build_openrouter_chat_kwargs(model, prompt, api_key, provider_options)

        response = await asyncio.to_thread(MediaEngine._get_litellm().completion, **kwargs)
        logger.info("OpenRouter completion finished")

        image_url, b64_data = extract_chat_image_payload(response.choices[0].message)

        image_format = provider_options.get("image_format", DEFAULT_IMAGE_FORMAT)
        image_quality = provider_options.get("image_quality", 85)

        if image_url:
            return await MediaEngine._save_remote_image(
                image_url, target_dir, filename, image_format, image_quality
            )
        if b64_data:
            return await MediaEngine._save_b64_image(
                b64_data, target_dir, filename, image_format, image_quality
            )

        raise RuntimeError("OpenRouter generation failed to return an image.")

    @staticmethod
    def _resolve_api_key(provider: str, api_keys_dict: dict) -> Optional[str]:
        """Key for ``provider`` per the key policy (personal, env or stored server key).

        Raises ``PersonalKeyRequiredError`` when the provider is unavailable for this user.
        """
        return resolve_api_key(api_keys_dict, provider)

    @staticmethod
    async def generate_image(
        prompt: str,
        model: str,
        api_key: Optional[str],
        provider: str = "openai",
        adventure_id: Optional[str] = None,
        target_dir: Optional[str] = None,
        filename: Optional[str] = None,
        provider_options: Optional[dict[str, Any]] = None,
        style_instruction: Optional[str] = None,
    ) -> Optional[str]:
        """Generates an image and saves it locally."""
        provider_key = (provider or "openai").lower()
        if not prompt or not model:
            raise ValueError("Missing prompt or model for image generation.")

        # Inject style instruction if provided
        prompt = inject_style_instruction(prompt, style_instruction)

        prompt = MediaEngine._apply_no_text_instruction(prompt)
        logger.info("Image prompt prepared (%s)", _safe_prompt_summary(prompt))

        api_key = resolve_required_api_key(provider_key, api_key)

        if provider_key == "ollama":
            logger.info("Generating image with local Ollama (%s)", _safe_prompt_summary(prompt))
            ensure_local_ollama_model(model)

        # Default target dir if not provided
        target_dir = _resolve_image_target_dir(target_dir, adventure_id)

        logger.info(
            "Generating image with model %s (provider: %s, prompt_%s)",
            model,
            provider_key,
            _safe_prompt_summary(prompt),
        )

        provider_options = provider_options or {}
        direct_generators = {
            "comfyui": generate_comfyui_image,
            "lumigen": generate_lumigen_image,
            "openrouter": MediaEngine._generate_image_openrouter_direct,
            "black_forest_labs": MediaEngine._generate_image_black_forest_labs_direct,
            "stable_diffusion": MediaEngine._generate_image_stable_diffusion_from_options,
        }
        try:
            direct_generator = direct_generators.get(provider_key)
            if direct_generator:
                return await direct_generator(
                    prompt=prompt,
                    model=model,
                    api_key=api_key,
                    target_dir=target_dir,
                    filename=filename,
                    provider_options=provider_options,
                )
            return await MediaEngine._generate_image_litellm(
                prompt, model, api_key, provider_key, target_dir, filename, provider_options
            )
        except Exception as e:
            if provider_key == "ollama":
                logger.warning("LiteLLM ollama path failed; trying direct Ollama API fallback.")
                direct_result = await MediaEngine._generate_image_ollama_from_options(
                    prompt, model, target_dir, filename, provider_options
                )
                if direct_result:
                    return direct_result
                raise RuntimeError(
                    f"Ollama image generation failed for model '{model}'. Original error: {e}"
                ) from e
            if is_moderation_error(str(e)):
                logger.warning("Image generation was moderated (Safety Filter).")
                raise ValueError(
                    "Image generation was blocked by the AI provider's safety filter. "
                    "Please adjust the description to avoid sensitive content."
                ) from e
            logger.error("Image generation failed (%s)", type(e).__name__)
            raise

    @staticmethod
    async def _generate_image_litellm(
        prompt: str,
        model: str,
        api_key: Optional[str],
        provider_key: str,
        target_dir: str,
        filename: Optional[str],
        provider_options: dict[str, Any],
    ) -> Optional[str]:
        """Generate through LiteLLM's image_generation (OpenAI, Google, Ollama, ...)."""
        kwargs = build_litellm_image_kwargs(prompt, model, provider_key, api_key, provider_options)

        logger.info(
            "Final image generation config: provider=%s model=%s prompt=%s controls=%s",
            provider_key,
            model,
            _safe_prompt_summary(prompt),
            {
                "width": "width" in kwargs,
                "height": "height" in kwargs,
                "steps": "steps" in kwargs,
                "seed": "seed" in kwargs,
                "negative_prompt": "negative_prompt" in kwargs,
                "api_base": "api_base" in kwargs,
            },
        )

        # Call LiteLLM first - wrap in to_thread because LiteLLM image_generation is synchronous
        response = await asyncio.to_thread(
            MediaEngine._get_litellm().image_generation,
            **kwargs,
            request_timeout=settings.VISUAL_TIMEOUT,
        )
        image_url, b64_json = MediaEngine._extract_image_payload(response)

        image_format = provider_options.get("image_format", DEFAULT_IMAGE_FORMAT)
        image_quality = provider_options.get("image_quality", 85)

        if image_url:
            return await MediaEngine._save_remote_image(
                image_url, target_dir, filename, image_format, image_quality
            )
        if b64_json:
            return await MediaEngine._save_b64_image(
                b64_json, target_dir, filename, image_format, image_quality
            )
        if provider_key != "ollama":
            logger.error("No image data in provider response")
            return None

        logger.warning(
            "LiteLLM returned no image payload for ollama; trying direct Ollama API fallback."
        )
        direct_result = await MediaEngine._generate_image_ollama_from_options(
            prompt, model, target_dir, filename, provider_options
        )
        if direct_result:
            return direct_result
        raise RuntimeError("Ollama image generation returned no image payload.")

    @staticmethod
    async def _generate_image_ollama_from_options(
        prompt: str,
        model: str,
        target_dir: str,
        filename: Optional[str],
        provider_options: dict[str, Any],
    ) -> Optional[str]:
        return await MediaEngine._generate_image_ollama_direct(
            prompt=prompt,
            model=model,
            ollama_url=provider_options.get("ollama_url") or "http://localhost:11434",
            target_dir=target_dir,
            filename=filename,
            width=provider_options.get("width"),
            height=provider_options.get("height"),
            steps=provider_options.get("steps"),
            seed=provider_options.get("seed"),
            negative_prompt=provider_options.get("negative_prompt"),
        )

    @staticmethod
    async def _generate_image_stable_diffusion_from_options(
        prompt: str,
        model: str,
        api_key: Optional[str],
        target_dir: str,
        filename: Optional[str],
        provider_options: dict[str, Any],
    ) -> Optional[str]:
        _ = api_key  # local provider, no key needed
        return await MediaEngine._generate_image_stable_diffusion_direct(
            prompt=prompt,
            model=model,
            stable_diffusion_url=(
                provider_options.get("stable_diffusion_url") or "http://127.0.0.1:7860"
            ),
            target_dir=target_dir,
            filename=filename,
            width=provider_options.get("width"),
            height=provider_options.get("height"),
            steps=provider_options.get("steps") if provider_options.get("steps") is not None else 4,
            cfg_scale=provider_options.get("cfg_scale")
            if provider_options.get("cfg_scale") is not None
            else 1.0,
            seed=provider_options.get("seed"),
            negative_prompt=provider_options.get("negative_prompt"),
            image_format=provider_options.get("image_format", DEFAULT_IMAGE_FORMAT),
            image_quality=provider_options.get("image_quality", 85),
            sampler_name=provider_options.get("sampler_name") or "Euler",
            scheduler=provider_options.get("scheduler") or "Normal",
        )

    @staticmethod
    def _extract_image_payload(response: Any) -> tuple[Optional[str], Optional[str]]:
        """Extract URL or base64 image payload from provider responses."""
        return extract_image_payload(response)

    @staticmethod
    async def _generate_image_ollama_direct(
        prompt: str,
        model: str,
        ollama_url: str,
        target_dir: str,
        filename: Optional[str] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        steps: Optional[int] = None,
        seed: Optional[int] = None,
        negative_prompt: Optional[str] = None,
    ) -> Optional[str]:
        """Generate an image through Ollama's local HTTP API."""
        try:
            endpoint, payload = build_ollama_request(
                ollama_url,
                model,
                prompt,
                width=width,
                height=height,
                steps=steps,
                seed=seed,
                negative_prompt=negative_prompt,
            )

            response = await asyncio.to_thread(requests.post, endpoint, json=payload, timeout=120)
            if response.status_code != 200:
                logger.error(
                    "Ollama direct image generation failed. status=%s",
                    response.status_code,
                )
                return None

            body = response.json()
            image_url, b64_json = MediaEngine._extract_image_payload(body)

            image_format = DEFAULT_IMAGE_FORMAT
            image_quality = 85

            if image_url:
                return await MediaEngine._save_remote_image(
                    image_url, target_dir, filename, image_format, image_quality
                )
            if b64_json:
                return await MediaEngine._save_b64_image(
                    b64_json, target_dir, filename, image_format, image_quality
                )

            logger.error("Ollama response did not include image payload")
            return None
        except (requests.RequestException, OSError, TypeError, ValueError):
            logger.exception("Error during direct Ollama image generation")
            return None

    @staticmethod
    async def _generate_image_stable_diffusion_direct(
        prompt: str,
        model: str,
        stable_diffusion_url: str,
        target_dir: str,
        filename: Optional[str] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        steps: Optional[int] = None,
        cfg_scale: Optional[float] = None,
        seed: Optional[int] = None,
        negative_prompt: Optional[str] = None,
        image_format: str = DEFAULT_IMAGE_FORMAT,
        image_quality: int = 85,
        sampler_name: Optional[str] = None,
        scheduler: Optional[str] = None,
    ) -> Optional[str]:
        """Generate an image through Stable Diffusion's local HTTP API."""
        try:
            base = stable_diffusion_url.rstrip("/")
            endpoint = f"{base}/sdapi/v1/txt2img"

            payload = build_stable_diffusion_payload(
                prompt,
                model,
                width=width,
                height=height,
                steps=steps,
                cfg_scale=cfg_scale,
                seed=seed,
                negative_prompt=negative_prompt,
                sampler_name=sampler_name,
                scheduler=scheduler,
            )

            response = await asyncio.to_thread(
                requests.post, endpoint, json=payload, timeout=settings.VISUAL_TIMEOUT
            )
            if response.status_code != 200:
                logger.error(
                    "Stable Diffusion direct image generation failed. status=%s",
                    response.status_code,
                )
                return None

            body = response.json()
            images = body.get("images")
            if not images or not isinstance(images, list):
                logger.error("Stable Diffusion response did not include image list")
                return None

            b64_json = images[0]
            return await MediaEngine._save_b64_image(
                b64_json, target_dir, filename, image_format=image_format, quality=image_quality
            )
        except Exception:
            logger.exception("Error during direct Stable Diffusion image generation")
            return None

    @staticmethod
    async def _save_b64_image(
        b64_data: str,
        target_dir: str,
        filename: Optional[str] = None,
        image_format: str = DEFAULT_IMAGE_FORMAT,
        quality: int = 85,
    ) -> Optional[str]:
        """Decodes and saves a base64 image string."""
        try:
            safe_target_dir = _resolve_output_dir(target_dir)
            ext = image_extension(image_format)
            filepath = _build_output_filepath(safe_target_dir, filename, ext)

            if b64_data.startswith("data:image/"):
                if ";base64," in b64_data:
                    b64_data = b64_data.split(";base64,", 1)[1]
                elif "," in b64_data:
                    b64_data = b64_data.split(",", 1)[1]

            b64_data = re.sub(r"[^A-Za-z0-9+/=]", "", b64_data)

            padding_needed = len(b64_data) % 4
            if padding_needed:
                b64_data += "=" * (4 - padding_needed)

            logger.info("Decoding base64 image payload (length=%d)", len(b64_data))
            image_bytes = base64.b64decode(b64_data)

            # Re-encoding is CPU bound, wrap in to_thread
            encoded = await asyncio.to_thread(encode_image, image_bytes, image_format, quality)
            _write_binary_file(filepath, encoded)

            # Generate thumbnail
            await MediaEngine._generate_thumbnail(filepath)

            return local_path_to_data_url(filepath)
        except (ValueError, OSError, TypeError):
            logger.exception("Error saving b64 image")
            return None

    @staticmethod
    async def _save_remote_image(
        url: str,
        target_dir: str,
        filename: Optional[str] = None,
        image_format: str = DEFAULT_IMAGE_FORMAT,
        quality: int = 85,
    ) -> Optional[str]:
        """Downloads a remote image and persists it in the specified directory."""
        try:
            response = await asyncio.to_thread(requests.get, url, timeout=30)
            if response.status_code == 200:
                safe_target_dir = _resolve_output_dir(target_dir)
                ext = image_extension(image_format)
                filepath = _build_output_filepath(safe_target_dir, filename, ext)

                # Re-encoding is CPU bound, wrap in to_thread
                encoded = await asyncio.to_thread(
                    encode_image, response.content, image_format, quality
                )
                _write_binary_file(filepath, encoded)

                # Generate thumbnail
                await MediaEngine._generate_thumbnail(filepath)

                return local_path_to_data_url(filepath)
            else:
                logger.error(
                    "Failed to download image from %s, status: %s",
                    _redact_url_for_logs(url),
                    response.status_code,
                )
                return None
        except (requests.RequestException, OSError, ValueError):
            logger.exception("Error saving remote image")
            return None

    @staticmethod
    async def generate_scene_image(
        prompt: str,
        adventure_id: str,
        user_config: dict,
        api_keys: dict,
        style_instruction: Optional[str] = None,
        use_advanced_model: bool = True,
    ) -> Optional[str]:
        """High-level wrapper for gameplay scene generation (uses Advanced Model by default)."""
        t2i = user_config.get("t2i_settings")
        if not t2i:
            logger.warning("No T2I settings found in user_config")
            return None

        if use_advanced_model:
            provider = (t2i.get("advanced_model_provider") or t2i.get("provider", "openai")).lower()
            model = t2i.get("advanced_model")
        else:
            provider = (t2i.get("simple_model_provider") or t2i.get("provider", "openai")).lower()
            model = t2i.get("simple_model")

        logger.info("Resolving scene generation: provider=%s, model=%s", provider, model)

        if not model:
            raise ValueError("Missing image model configuration for scenes.")

        api_key = MediaEngine._resolve_api_key(provider, api_keys)
        if provider not in ("ollama", "stable_diffusion", "comfyui") and not api_key:
            logger.error(
                "API key resolution failed for provider: %s (Advanced Model/Scenes)", provider
            )
            raise ValueError(
                f"Missing image configuration or API key for {provider} (Advanced Model). Please check your Visual Preferences in Admin settings."
            )

        target_dir = _safe_data_path("adventures", "library", adventure_id, "scenes")
        # The folder already identifies the adventure: short ID prefix + label only.
        filename = asset_filename("scene", t2i.get("image_format"))

        # Resolve steps and cfg_scale for simple or advanced model
        options = dict(t2i)
        if user_config.get("adventure_title"):
            options.setdefault("session_title", user_config["adventure_title"])
        options["comfyui_profile"] = "advanced" if use_advanced_model else "simple"
        if use_advanced_model:
            options["steps"] = t2i.get("advanced_steps")
            options["cfg_scale"] = t2i.get("advanced_cfg_scale")
            options["sampler_name"] = t2i.get("advanced_sampler_name")
            options["scheduler"] = t2i.get("advanced_scheduler")
            options["lumigen_profile"] = t2i.get("advanced_lumigen_profile") or t2i.get(
                "lumigen_profile"
            )
            options["lumigen_categories"] = (
                t2i.get("advanced_lumigen_categories") or t2i.get("lumigen_categories") or []
            )
            min_long_edge = t2i.get("advanced_min_long_edge")
        else:
            options["steps"] = t2i.get("simple_steps")
            options["cfg_scale"] = t2i.get("simple_cfg_scale")
            options["sampler_name"] = t2i.get("simple_sampler_name")
            options["scheduler"] = t2i.get("simple_scheduler")
            options["lumigen_profile"] = t2i.get("simple_lumigen_profile") or t2i.get(
                "lumigen_profile"
            )
            options["lumigen_categories"] = (
                t2i.get("simple_lumigen_categories") or t2i.get("lumigen_categories") or []
            )
            min_long_edge = t2i.get("simple_min_long_edge")

        if provider in ("stable_diffusion", "ollama", "comfyui"):
            min_long_edge = local_image_edge(provider, options, min_long_edge)
            width, height = MediaEngine._resolve_sd_dimensions("SCENE", min_long_edge)
            options["width"] = width
            options["height"] = height

        return await MediaEngine.generate_image(
            prompt=prompt,
            model=model,
            api_key=api_key,
            provider=provider,
            adventure_id=adventure_id,
            target_dir=target_dir,
            filename=filename,
            provider_options=options,
            style_instruction=style_instruction,
        )

    @staticmethod
    async def generate_entity_image(
        prompt: str,
        adventure_id: str,
        entity_id: str,
        entity_type: str,
        user_config: dict,
        api_keys: dict,
        style_instruction: Optional[str] = None,
        use_advanced_model: bool = False,
        target_dir: Optional[str] = None,
    ) -> Optional[str]:
        """High-level wrapper for NPC/Object generation (uses Simple Model by default).

        ``target_dir`` (a validated DATA_DIR folder) replaces the adventure's entity folder,
        e.g. for library character portraits.
        """
        t2i = user_config.get("t2i_settings")
        if not t2i:
            logger.warning("No T2I settings found in user_config")
            return None

        if use_advanced_model:
            provider = (t2i.get("advanced_model_provider") or t2i.get("provider", "openai")).lower()
            model = t2i.get("advanced_model")
        else:
            provider = (t2i.get("simple_model_provider") or t2i.get("provider", "openai")).lower()
            model = t2i.get("simple_model")

        logger.info("Resolving entity generation: provider=%s, model=%s", provider, model)

        if not model:
            raise ValueError("Missing image model configuration for entities.")

        api_key = MediaEngine._resolve_api_key(provider, api_keys)
        if provider not in ("ollama", "stable_diffusion", "comfyui") and not api_key:
            logger.error(
                "API key resolution failed for provider: %s (Simple Model/Entities)", provider
            )
            raise ValueError(
                f"Missing image configuration or API key for {provider} (Simple Model). Please check your Visual Preferences in Admin settings."
            )

        target_dir = target_dir or _safe_data_path(
            "adventures", "library", adventure_id, "entities"
        )
        # The folder already identifies the adventure: short ID prefix + entity label only.
        filename = asset_filename(entity_id, t2i.get("image_format"))

        # Resolve steps and cfg_scale for simple or advanced model
        options = dict(t2i)
        if user_config.get("adventure_title"):
            options.setdefault("session_title", user_config["adventure_title"])
        options["comfyui_profile"] = "advanced" if use_advanced_model else "simple"
        if use_advanced_model:
            options["steps"] = t2i.get("advanced_steps")
            options["cfg_scale"] = t2i.get("advanced_cfg_scale")
            options["sampler_name"] = t2i.get("advanced_sampler_name")
            options["scheduler"] = t2i.get("advanced_scheduler")
            options["lumigen_profile"] = t2i.get("advanced_lumigen_profile") or t2i.get(
                "lumigen_profile"
            )
            options["lumigen_categories"] = (
                t2i.get("advanced_lumigen_categories") or t2i.get("lumigen_categories") or []
            )
            min_long_edge = t2i.get("advanced_min_long_edge")
        else:
            options["steps"] = t2i.get("simple_steps")
            options["cfg_scale"] = t2i.get("simple_cfg_scale")
            options["sampler_name"] = t2i.get("simple_sampler_name")
            options["scheduler"] = t2i.get("simple_scheduler")
            options["lumigen_profile"] = t2i.get("simple_lumigen_profile") or t2i.get(
                "lumigen_profile"
            )
            options["lumigen_categories"] = (
                t2i.get("simple_lumigen_categories") or t2i.get("lumigen_categories") or []
            )
            min_long_edge = t2i.get("simple_min_long_edge")

        if (entity_type or "").upper() in PORTRAIT_ENTITY_TYPES:
            options["aspect_ratio"] = PORTRAIT_ASPECT_RATIO

        if provider in ("stable_diffusion", "ollama", "comfyui"):
            min_long_edge = local_image_edge(provider, options, min_long_edge)
            width, height = MediaEngine._resolve_sd_dimensions(entity_type, min_long_edge)
            options["width"] = width
            options["height"] = height

        return await MediaEngine.generate_image(
            prompt=prompt,
            model=model,
            api_key=api_key,
            provider=provider,
            adventure_id=adventure_id,
            target_dir=target_dir,
            filename=filename,
            provider_options=options,
            style_instruction=style_instruction,
        )

    @staticmethod
    async def generate_adventure_cover(
        title: str,
        original_prompt: str,
        adventure_id: str,
        user_config: dict,
        api_keys: dict,
        style_instruction: Optional[str] = None,
        appearance: Optional[str] = None,
    ) -> Optional[str]:
        """High-level wrapper for adventure cover generation (uses Advanced Model, 2:3 portrait)."""
        t2i = user_config.get("t2i_settings")
        if not t2i:
            logger.warning("No T2I settings found in user_config")
            return None

        provider = (t2i.get("advanced_model_provider") or t2i.get("provider", "openai")).lower()
        model = t2i.get("advanced_model")

        logger.info("Resolving adventure cover generation: provider=%s, model=%s", provider, model)

        if not model:
            raise ValueError("Missing image model configuration for adventure cover.")

        api_key = MediaEngine._resolve_api_key(provider, api_keys)
        if provider not in ("ollama", "stable_diffusion", "comfyui") and not api_key:
            logger.error(
                "API key resolution failed for provider: %s (Advanced Model/Cover)", provider
            )
            raise ValueError(
                f"Missing image configuration or API key for {provider} (Advanced Model/Cover). Please check your Visual Preferences in Admin settings."
            )

        safe_adventure_id = _sanitize_path_component(adventure_id)
        if not safe_adventure_id:
            raise ValueError("Invalid adventure identifier.")

        target_dir = _safe_data_path("adventures", "library", safe_adventure_id)
        # The folder already identifies the adventure: short ID prefix + label only.
        filename = asset_filename("cover", t2i.get("image_format"))

        # Clean original_prompt for cover generation:
        # Strip out structured [Sequence: ...], [Scene: ...], [NPC: ...] blocks to prevent multi-panel storyboarding
        clean_prompt = str(original_prompt or "").strip()
        tag_match = re.search(
            r"\[(?:Sequence|Scene|NPC|Item|Quest)\b", clean_prompt, flags=re.IGNORECASE
        )
        if tag_match:
            clean_prompt = clean_prompt[: tag_match.start()].strip()
        if not clean_prompt:
            clean_prompt = str(original_prompt or "").strip()
        if len(clean_prompt) > 400 and "." in clean_prompt[:400]:
            clean_prompt = clean_prompt[:400].rsplit(".", 1)[0] + "."
        elif len(clean_prompt) > 400:
            clean_prompt = clean_prompt[:400]

        prompt = prompts.ADVENTURE_COVER_PROMPT_TEMPLATE.format(
            title=title,
            original_prompt=clean_prompt,
            context=with_context(appearance_context(appearance)),
        )

        # Resolve steps and cfg_scale for advanced model
        options = dict(t2i)
        options["comfyui_profile"] = "advanced"
        # Covers are portrait so they fill the 3:4 tale cards; the portal hero fades them in.
        options["aspect_ratio"] = COVER_ASPECT_RATIO
        options.setdefault("session_title", title)
        existing_neg = options.get("negative_prompt") or ""
        anti_split_neg = "split screen, multi-panel, panels, comic strip, collage, triptych, diptych, multiple views, storyboard, frames, borders, dividers"
        options["negative_prompt"] = (
            f"{existing_neg}, {anti_split_neg}".strip(", ") if existing_neg else anti_split_neg
        )
        options["steps"] = t2i.get("advanced_steps")
        options["cfg_scale"] = t2i.get("advanced_cfg_scale")
        options["sampler_name"] = t2i.get("advanced_sampler_name")
        options["scheduler"] = t2i.get("advanced_scheduler")
        options["lumigen_profile"] = t2i.get("advanced_lumigen_profile") or t2i.get(
            "lumigen_profile"
        )
        options["lumigen_categories"] = (
            t2i.get("advanced_lumigen_categories") or t2i.get("lumigen_categories") or []
        )
        min_long_edge = t2i.get("advanced_min_long_edge")

        if provider in ("stable_diffusion", "ollama", "comfyui"):
            min_long_edge = local_image_edge(provider, options, min_long_edge)
            width, height = MediaEngine._resolve_sd_dimensions("COVER", min_long_edge)
            options["width"] = width
            options["height"] = height

        return await MediaEngine.generate_image(
            prompt=prompt,
            model=model,
            api_key=api_key,
            provider=provider,
            adventure_id=adventure_id,
            target_dir=target_dir,
            filename=filename,
            provider_options=options,
            style_instruction=style_instruction,
        )

    @staticmethod
    async def generate_placeholder(
        adventure_id: str,
        entity_id: str,
        target_dir: str,
        filename: Optional[str] = None,
        category: str = "",
        theme: Optional[str] = None,
    ) -> str:
        """Generate placeholders using static SVG assets for NPC/items and PIL for other categories."""
        safe_target_dir = target_dir
        try:
            safe_target_dir = _resolve_output_dir(target_dir)
            os.makedirs(safe_target_dir, exist_ok=True)
            cat = category.upper()

            static_svg_url = await MediaEngine._copy_static_svg_placeholder(
                target_dir=safe_target_dir,
                entity_id=entity_id,
                category=cat,
                filename=filename,
            )
            if static_svg_url:
                return static_svg_url

            # Determine format and extension
            # Default to PNG for placeholders to preserve transparency if needed,
            # though we currently convert to RGB in the strategy.
            ext = placeholder_extension(filename)

            if not filename:
                filename = f"placeholder_{entity_id}_{uuid.uuid4().hex[:6]}.{ext}"
            filename = _normalize_output_filename(filename, ext)

            filepath = _ensure_within_data_dir(os.path.join(safe_target_dir, filename))

            # Select strategy and theme based on category
            # Map theme string to ColorTheme enum
            color_theme = resolve_color_theme(theme)

            if cat == "COVER":
                strategy = OrganicGradientStrategy(theme=color_theme)
                width, height = 800, 1200
            elif cat in ["SCENE", "LANDSCAPE"]:
                # Scenes use random generation with subtle blur
                strategy = OrganicGradientStrategy(theme=color_theme)
                width, height = 1200, 800
            elif cat in ["CHARACTER", "AVATAR"]:
                # Avatars/characters still use the legacy SVG fallback.
                return await MediaEngine.generate_svg_placeholder(
                    adventure_id, entity_id, safe_target_dir, filename, category
                )
            else:
                strategy = OrganicGradientStrategy(theme=color_theme)
                width, height = 800, 600

            generator = PlaceholderImageGenerator(strategy=strategy)

            # Run in thread pool as PIL operations are blocking
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, generator.create_and_save, filepath, (width, height))

            rel_path = os.path.relpath(filepath, settings.DATA_DIR).replace("\\", "/")
            return f"/data/{rel_path}"
        except (OSError, ValueError, TypeError) as e:
            logger.error("Failed to generate high-quality placeholder: %s", e)
            cat = category.upper()
            # Keep NPC/item placeholders on curated static assets and avoid procedural SVG generation.
            if is_static_only_placeholder_category(cat):
                return ""
            # Fallback to SVG for non-item/non-npc categories.
            return await MediaEngine.generate_svg_placeholder(
                adventure_id, entity_id, safe_target_dir, filename, category
            )

    @staticmethod
    async def generate_svg_placeholder(
        adventure_id: str,
        entity_id: str,
        target_dir: str,
        filename: Optional[str] = "placeholder.svg",
        category: str = "",
    ) -> str:
        """
        Generates a procedural SVG placeholder as a fallback.
        Ensures consistent visual style for 'unmanifested' content.
        """
        _ = adventure_id
        try:
            safe_target_dir = _resolve_output_dir(target_dir)
            os.makedirs(safe_target_dir, exist_ok=True)
            default_stem = f"placeholder_{entity_id}_{uuid.uuid4().hex[:6]}"
            safe_filename = _normalize_svg_filename(filename, default_stem)

            filepath = _ensure_within_data_dir(os.path.join(safe_target_dir, safe_filename))
            generator = SVGPlaceholderGenerator(width=1200, height=800, num_shapes=15)
            generator.save(filepath, title=entity_id, category=category)

            rel_path = os.path.relpath(filepath, settings.DATA_DIR).replace("\\", "/")
            return f"/data/{rel_path}"
        except (OSError, ValueError, TypeError) as e:
            logger.error("Failed to generate SVG placeholder: %s", e)
            return ""
