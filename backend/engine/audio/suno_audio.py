"""Suno MCP audio transport: JSON-RPC tool calls for audio generation over Streamable HTTP."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any, Optional

import httpx

from backend.engine.audio.comfyui_audio import MAX_AUDIO_BYTES, AudioResult
from backend.engine.media.lumigen import ssl_verify_for_url
from backend.utils.path_security import validate_provider_url

logger = logging.getLogger(__name__)

DEFAULT_SUNO_URL = "https://api.suno.com/mcp"
DEFAULT_SUNO_TIMEOUT = 300
DEFAULT_SUNO_MODEL = "v4"
POLL_INTERVAL_SECONDS = 3.0


def _headers(api_key: Optional[str]) -> dict[str, str]:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    return headers


def _extract_json_rpc(response: httpx.Response) -> dict[str, Any]:
    if response.status_code == 401:
        raise ValueError("Suno MCP rejected the Bearer token (HTTP 401).")
    if response.is_error:
        raise ValueError(
            f"Suno MCP request failed (HTTP {response.status_code}): {response.text[:200]}"
        )
    content_type = response.headers.get("content-type", "")
    if "text/event-stream" in content_type:
        last: dict[str, Any] = {}
        for line in response.text.splitlines():
            if line.startswith("data:"):
                raw = line[5:].strip()
                if raw:
                    last = json.loads(raw)
        return last
    return response.json()


def _tool_error_message(result: dict[str, Any]) -> str:
    structured = result.get("structuredContent") or {}
    if isinstance(structured, dict) and structured.get("error"):
        return str(structured["error"])
    for block in result.get("content") or []:
        if isinstance(block, dict) and block.get("text"):
            return str(block["text"])
    return "Suno MCP tool call failed."


async def call_mcp_tool(
    client: httpx.AsyncClient,
    url: str,
    api_key: Optional[str],
    tool_name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """Invoke an MCP tool over Streamable HTTP JSON-RPC."""
    response = await client.post(
        url,
        headers=_headers(api_key),
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        },
    )
    payload = _extract_json_rpc(response)
    if "error" in payload:
        err = payload["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise ValueError(f"Suno MCP error: {msg}")
    result = payload.get("result") or {}
    if result.get("isError"):
        raise ValueError(_tool_error_message(result))
    return result


async def list_tools(
    client: httpx.AsyncClient,
    url: str,
    api_key: Optional[str],
) -> list[str]:
    """List tool names available on the MCP server."""
    try:
        response = await client.post(
            url,
            headers=_headers(api_key),
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        payload = _extract_json_rpc(response)
        tools = (payload.get("result") or {}).get("tools") or []
        return [t["name"] for t in tools if isinstance(t, dict) and "name" in t]
    except Exception as exc:
        logger.debug("tools/list failed on %s: %s", url, exc)
        return []


def _extract_audio_result(result: dict[str, Any]) -> Optional[AudioResult]:
    """Extract inline base64 audio if returned directly by the MCP tool."""
    for block in result.get("content") or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "audio" and block.get("data"):
            ext = block.get("mimeType", "").split("/")[-1] or "mp3"
            return AudioResult(data=base64.b64decode(block["data"]), extension=ext)
    return None


def _find_url_in_dict(data: dict[str, Any]) -> Optional[str]:
    for key in ("audio_url", "url", "download_url"):
        val = data.get(key)
        if isinstance(val, str) and val.startswith("http"):
            return val
    return None


def _parse_json_dict(text: str) -> Optional[dict[str, Any]]:
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except (json.JSONDecodeError, TypeError) as exc:
        logger.debug("Failed to parse JSON text block: %s", exc)
        return None


def _extract_audio_url(result: dict[str, Any]) -> Optional[str]:
    """Extract audio download URL from structuredContent or text blocks."""
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        found = _find_url_in_dict(structured)
        if found:
            return found

    for block in result.get("content") or []:
        if not isinstance(block, dict) or block.get("type") != "text":
            continue
        text = str(block.get("text") or "").strip()
        if text.startswith("http://") or text.startswith("https://"):
            return text
        if text.startswith("{") and text.endswith("}"):
            parsed = _parse_json_dict(text)
            if parsed:
                found = _find_url_in_dict(parsed)
                if found:
                    return found
    return None


def _extract_clip_id(result: dict[str, Any]) -> Optional[str]:
    """Extract clip ID from audio-create response."""
    candidates = []
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        candidates.append(structured)
    for block in result.get("content") or []:
        if not isinstance(block, dict) or block.get("type") != "text":
            continue
        text = str(block.get("text") or "").strip()
        if text.startswith("{") and text.endswith("}"):
            parsed = _parse_json_dict(text)
            if parsed:
                candidates.append(parsed)
    for c in candidates:
        if c.get("id") and isinstance(c["id"], str):
            return c["id"]
        if c.get("clip_ids") and isinstance(c["clip_ids"], list) and c["clip_ids"]:
            return str(c["clip_ids"][0])
    return None


async def _download_audio(client: httpx.AsyncClient, audio_url: str) -> AudioResult:
    target_url = validate_provider_url(audio_url)
    resp = await client.get(target_url, timeout=60.0)
    if resp.is_error:
        raise ValueError(
            f"Failed to download Suno audio from {target_url} (HTTP {resp.status_code})."
        )
    if len(resp.content) > MAX_AUDIO_BYTES:
        raise ValueError(f"Suno audio file exceeds max allowed size ({MAX_AUDIO_BYTES} bytes).")
    ext = "wav" if "wav" in resp.headers.get("content-type", "") else "mp3"
    return AudioResult(data=resp.content, extension=ext)


async def _poll_clip_audio(
    client: httpx.AsyncClient,
    url: str,
    api_key: Optional[str],
    tool_name: str,
    params: dict[str, Any],
) -> Optional[str]:
    try:
        res = await call_mcp_tool(client, url, api_key, tool_name, params)
        return _extract_audio_url(res)
    except Exception as exc:
        logger.debug("%s poll error: %s", tool_name, exc)
        return None


async def _wait_for_clip_audio(
    client: httpx.AsyncClient,
    url: str,
    api_key: Optional[str],
    clip_id: str,
    tool_set: set[str],
    timeout_seconds: int,
) -> str:
    start_time = asyncio.get_event_loop().time()
    if "audio-wait" in tool_set or not tool_set:
        url_found = await _poll_clip_audio(
            client, url, api_key, "audio-wait", {"ids": [clip_id], "until": "complete"}
        )
        if url_found:
            return url_found

    download_tool = "audio-download" if ("audio-download" in tool_set or not tool_set) else None

    while asyncio.get_event_loop().time() - start_time < timeout_seconds:
        if download_tool:
            url_found = await _poll_clip_audio(
                client,
                url,
                api_key,
                download_tool,
                {"id": clip_id, "format": "mp3", "confirm": True},
            )
            if url_found:
                return url_found

        if "audio-retrieve" in tool_set:
            url_found = await _poll_clip_audio(
                client, url, api_key, "audio-retrieve", {"id": clip_id}
            )
            if url_found:
                return url_found

        await asyncio.sleep(POLL_INTERVAL_SECONDS)

    raise TimeoutError(
        f"Suno MCP generation timed out after {timeout_seconds} seconds for clip {clip_id}."
    )


def _resolve_create_tool(tool_set: set[str]) -> str:
    if not tool_set:
        return "audio-create"
    for candidate in (
        "audio-create",
        "suno_generate_music",
        "generate_music",
        "generate_song",
        "generate",
    ):
        if candidate in tool_set:
            return candidate
    return "audio-create"


def _build_create_arguments(
    create_tool: str,
    prompt: str,
    title: str,
    model: str,
    duration: Optional[int],
    negative_prompt: str,
    instrumental: bool,
) -> dict[str, Any]:
    args: dict[str, Any] = {
        "style": prompt,
        "lyrics": "",
        "title": title[:256],
        "instrumental": instrumental,
    }
    if model:
        args["model"] = model
    if duration and 15 <= duration <= 360:
        args["duration"] = duration
    if negative_prompt:
        args["negative_style"] = negative_prompt
    if create_tool != "audio-create":
        args["prompt"] = prompt
        args["tags"] = prompt
    return args


async def render_suno(
    prompt: str,
    *,
    suno_url: str = DEFAULT_SUNO_URL,
    api_key: Optional[str] = None,
    timeout: int = DEFAULT_SUNO_TIMEOUT,
    model: str = DEFAULT_SUNO_MODEL,
    duration: Optional[int] = None,
    negative_prompt: str = "",
    title: str = "TaleWeaver Track",
    instrumental: bool = True,
) -> AudioResult:
    """Render a track using Suno MCP server tools."""
    if not api_key:
        raise ValueError("Suno MCP requires an API key or Bearer token.")

    url = validate_provider_url(suno_url or DEFAULT_SUNO_URL)
    ssl_verify = ssl_verify_for_url(url)
    timeout_total = max(30, min(1800, int(timeout or DEFAULT_SUNO_TIMEOUT)))

    async with httpx.AsyncClient(timeout=timeout_total, verify=ssl_verify) as client:
        available_tools = await list_tools(client, url, api_key)
        tool_set = set(available_tools)
        create_tool = _resolve_create_tool(tool_set)
        arguments = _build_create_arguments(
            create_tool,
            prompt,
            title,
            model,
            duration,
            negative_prompt,
            instrumental,
        )

        result = await call_mcp_tool(client, url, api_key, create_tool, arguments)

        audio = _extract_audio_result(result)
        if audio:
            return audio

        audio_url = _extract_audio_url(result)
        if audio_url:
            return await _download_audio(client, audio_url)

        clip_id = _extract_clip_id(result)
        if not clip_id:
            raise ValueError("Suno MCP did not return audio data, URL, or clip ID.")

        audio_url = await _wait_for_clip_audio(
            client, url, api_key, clip_id, tool_set, timeout_total
        )
        return await _download_audio(client, audio_url)
