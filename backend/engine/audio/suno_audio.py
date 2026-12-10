"""Suno MCP audio transport: renders a track with the tools of Suno's MCP server.

Speaks MCP over Streamable HTTP (``initialize`` handshake, ``Mcp-Session-Id``, JSON or SSE
answers) with the Suno account's OAuth access token. A render is ``audio-create`` (instrumental
custom mode, an idempotency key so a retry is never charged twice), ``audio-wait`` until the clip
is complete, then ``audio-download`` for the file URL.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
import uuid
from typing import Any, Optional

import httpx

from backend.engine.audio.comfyui_audio import MAX_AUDIO_BYTES, AudioResult
from backend.engine.audio.suno_oauth import DEFAULT_SUNO_MCP_URL, SunoAuthError
from backend.engine.media.lumigen import ssl_verify_for_url
from backend.utils.path_security import validate_provider_url

logger = logging.getLogger(__name__)

DEFAULT_SUNO_URL = DEFAULT_SUNO_MCP_URL
DEFAULT_SUNO_TIMEOUT = 300
MCP_PROTOCOL_VERSION = "2025-06-18"
POLL_INTERVAL_SECONDS = 3.0
CREATE_TOOL = "audio-create"
WAIT_TOOL = "audio-wait"
DOWNLOAD_TOOL = "audio-download"
DONE_STATUSES = {"complete", "error"}
MAX_DOWNLOAD_CALLS = 4
FILE_URL_KEYS = ("url", "download_url", "audio_url", "file_url")


def _parse_body(response: httpx.Response, request_id: int) -> dict[str, Any]:
    """The JSON-RPC answer to ``request_id`` from a JSON or an SSE response."""
    if "text/event-stream" not in response.headers.get("content-type", ""):
        data = response.json()
        return data if isinstance(data, dict) else {}
    answer: dict[str, Any] = {}
    for line in response.text.splitlines():
        raw = line[5:].strip() if line.startswith("data:") else ""
        message = json.loads(raw) if raw else None
        if isinstance(message, dict) and message.get("id") == request_id:
            answer = message
    return answer


class SunoMcpClient:
    """A minimal MCP client session (tools only) against one Streamable HTTP endpoint."""

    def __init__(self, client: httpx.AsyncClient, url: str, access_token: str) -> None:
        self._client = client
        self._url = url
        self._token = access_token.strip()
        self._session_id: Optional[str] = None
        self._protocol: Optional[str] = None
        self._next_id = 0

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._token}",
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        if self._protocol:
            headers["MCP-Protocol-Version"] = self._protocol
        return headers

    async def _post(self, payload: dict[str, Any]) -> httpx.Response:
        response = await self._client.post(self._url, headers=self._headers(), json=payload)
        if response.status_code == 401:
            raise SunoAuthError("Suno MCP rejected the access token (HTTP 401).")
        if response.is_error:
            raise ValueError(
                f"Suno MCP request failed (HTTP {response.status_code}): {response.text[:200]}"
            )
        return response

    async def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self._next_id += 1
        request_id = self._next_id
        response = await self._post(
            {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        )
        session_id = response.headers.get("mcp-session-id")
        if session_id:
            self._session_id = session_id
        payload = _parse_body(response, request_id)
        error = payload.get("error")
        if error:
            message = error.get("message") if isinstance(error, dict) else error
            raise ValueError(f"Suno MCP error: {message}")
        result = payload.get("result")
        return result if isinstance(result, dict) else {}

    async def initialize(self) -> None:
        result = await self.request(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "TaleWeaver", "version": "1.0"},
            },
        )
        self._protocol = str(result.get("protocolVersion") or MCP_PROTOCOL_VERSION)
        await self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    async def list_tools(self) -> set[str]:
        tools = (await self.request("tools/list", {})).get("tools") or []
        return {t["name"] for t in tools if isinstance(t, dict) and t.get("name")}

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = await self.request("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            raise ValueError(f"Suno MCP tool {name} failed: {_tool_error_message(result)}")
        return result


def _tool_error_message(result: dict[str, Any]) -> str:
    data = tool_data(result)
    if data.get("error"):
        return str(data["error"])
    for block in result.get("content") or []:
        if isinstance(block, dict) and block.get("text"):
            return str(block["text"])[:300]
    return "unknown error"


def tool_data(result: dict[str, Any]) -> dict[str, Any]:
    """The tool's JSON answer: ``structuredContent`` or the first JSON text block."""
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    for block in result.get("content") or []:
        text = str(block.get("text") or "").strip() if isinstance(block, dict) else ""
        if not text.startswith("{"):
            continue
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            logger.debug("Suno MCP text block is no JSON object: %s", text[:80])
            continue
        if isinstance(parsed, dict):
            return parsed
    return {}


def inline_audio(result: dict[str, Any]) -> Optional[AudioResult]:
    """Audio returned inline as an MCP ``audio`` content block."""
    for block in result.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "audio" and block.get("data"):
            ext = str(block.get("mimeType") or "").split("/")[-1] or "mp3"
            return AudioResult(data=base64.b64decode(block["data"]), extension=ext)
    return None


def build_create_arguments(
    prompt: str,
    *,
    title: str,
    model: str,
    duration: Optional[int],
    negative_prompt: str,
    instrumental: bool,
    idempotency_key: str,
) -> dict[str, Any]:
    """``audio-create`` arguments: custom mode (style tags) for instrumentals, else simple mode."""
    args: dict[str, Any] = {"idempotency_key": idempotency_key, "title": title[:256]}
    if instrumental:
        args["instrumental"] = True
        args["style"] = prompt[:1000]
        if negative_prompt:
            args["negative_style"] = negative_prompt[:1000]
    else:
        args["description"] = prompt[:3000]
    if model:
        args["model"] = model
    if duration and 15 <= int(duration) <= 360:
        args["duration"] = int(duration)
    return args


def first_clip_id(data: dict[str, Any]) -> Optional[str]:
    clip_ids = data.get("clip_ids")
    if isinstance(clip_ids, list) and clip_ids:
        return str(clip_ids[0])
    clip_id = data.get("id")
    return clip_id if isinstance(clip_id, str) and clip_id else None


async def wait_for_clip(mcp: SunoMcpClient, clip_id: str, deadline: float) -> None:
    """Call ``audio-wait`` (about 50 s per call) until the clip is complete."""
    while time.monotonic() < deadline:
        data = tool_data(await mcp.call_tool(WAIT_TOOL, {"ids": [clip_id], "until": "complete"}))
        status = str(data.get("status") or "")
        if status == "error":
            raise ValueError(f"Suno could not generate the song: {data.get('error') or status}")
        if status in DONE_STATUSES:
            return
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
    raise TimeoutError(f"Suno MCP generation timed out for clip {clip_id}.")


def _url_of(node: dict[str, Any]) -> Optional[str]:
    values = (node.get(key) for key in FILE_URL_KEYS)
    return next((v for v in values if isinstance(v, str) and v.startswith("https://")), None)


def find_file_url(result: dict[str, Any]) -> Optional[str]:
    """The file URL of an ``audio-download`` answer: a URL key in its JSON or a bare URL text."""
    stack: list[Any] = [tool_data(result)]
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
            continue
        if not isinstance(node, dict):
            continue
        url = _url_of(node)
        if url:
            return url
        stack.extend(v for v in node.values() if isinstance(v, (dict, list)))
    for block in result.get("content") or []:
        text = str(block.get("text") or "").strip() if isinstance(block, dict) else ""
        if text.startswith("https://") and " " not in text:
            return text
    return None


def _answer_excerpt(result: dict[str, Any]) -> str:
    data = tool_data(result)
    if data:
        return json.dumps(data)[:300]
    texts = [str(b.get("text") or "") for b in result.get("content") or [] if isinstance(b, dict)]
    return " ".join(texts)[:300] or "empty answer"


async def download_url(
    mcp: SunoMcpClient, clip_id: str, deadline: float, spend_credits: bool
) -> str:
    """The mp3 URL from ``audio-download``; spends a download credit only when allowed.

    Every call counts as a suno.com download, so the tool is called again only while Suno
    answers ``processing`` (the tool itself already waits up to about 50 s), at most
    ``MAX_DOWNLOAD_CALLS`` times; any other answer without a URL stops the render.
    """
    args: dict[str, Any] = {"id": clip_id, "format": "mp3"}
    for _ in range(MAX_DOWNLOAD_CALLS):
        if time.monotonic() >= deadline:
            break
        result = await mcp.call_tool(DOWNLOAD_TOOL, args)
        url = find_file_url(result)
        if url:
            return url
        status = str(tool_data(result).get("status") or "")
        if status == "requires_credit" and not spend_credits:
            raise ValueError(
                "Downloading this Suno song needs a suno.com download credit. Allow it in "
                "Admin > Audio (Suno: spend download credits) or download the song on suno.com."
            )
        if status == "requires_credit" and not args.get("confirm"):
            args["confirm"] = True
            continue
        if status != "processing":
            raise ValueError(f"Suno audio-download gave no file URL: {_answer_excerpt(result)}")
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
    raise TimeoutError(f"Suno was still preparing the download of clip {clip_id}.")


async def _download_audio(client: httpx.AsyncClient, audio_url: str) -> AudioResult:
    target_url = validate_provider_url(audio_url)
    response = await client.get(target_url, timeout=60.0, follow_redirects=True)
    if response.is_error:
        raise ValueError(f"Failed to download the Suno audio (HTTP {response.status_code}).")
    if len(response.content) > MAX_AUDIO_BYTES:
        raise ValueError(f"Suno audio file exceeds max allowed size ({MAX_AUDIO_BYTES} bytes).")
    ext = "wav" if "wav" in response.headers.get("content-type", "") else "mp3"
    return AudioResult(data=response.content, extension=ext)


async def render_suno(
    prompt: str,
    *,
    access_token: Optional[str],
    suno_url: str = DEFAULT_SUNO_URL,
    timeout: int = DEFAULT_SUNO_TIMEOUT,
    model: str = "",
    duration: Optional[int] = None,
    negative_prompt: str = "",
    title: str = "TaleWeaver Track",
    instrumental: bool = True,
    spend_download_credits: bool = False,
    idempotency_key: Optional[str] = None,
) -> AudioResult:
    """Render a track with Suno's MCP tools; raises ``SunoAuthError`` when the token is refused."""
    if not access_token:
        raise ValueError("Connect a Suno account in Admin > Audio first.")
    url = validate_provider_url(suno_url or DEFAULT_SUNO_URL)
    timeout_total = max(30, min(1800, int(timeout or DEFAULT_SUNO_TIMEOUT)))
    deadline = time.monotonic() + timeout_total
    async with httpx.AsyncClient(timeout=120, verify=ssl_verify_for_url(url)) as client:
        mcp = SunoMcpClient(client, url, access_token)
        await mcp.initialize()
        tools = await mcp.list_tools()
        missing = {CREATE_TOOL, WAIT_TOOL, DOWNLOAD_TOOL} - tools
        if missing:
            raise ValueError(f"The Suno MCP server lacks the tools {', '.join(sorted(missing))}.")
        arguments = build_create_arguments(
            prompt,
            title=title,
            model=model,
            duration=duration,
            negative_prompt=negative_prompt,
            instrumental=instrumental,
            idempotency_key=idempotency_key or str(uuid.uuid4()),
        )
        created = await mcp.call_tool(CREATE_TOOL, arguments)
        audio = inline_audio(created)
        if audio:
            return audio
        clip_id = first_clip_id(tool_data(created))
        if not clip_id:
            raise ValueError("Suno MCP audio-create returned no clip id.")
        await wait_for_clip(mcp, clip_id, deadline)
        file_url = await download_url(mcp, clip_id, deadline, spend_download_credits)
        return await _download_audio(client, file_url)
