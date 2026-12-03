"""Stateless Streamable HTTP JSON-RPC 2.0 transport for TaleWeaver MCP."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any, Optional

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import settings
from backend.core.database import get_db
from backend.core.public_url import allowed_browser_origins
from backend.mcp.context import McpPermissionError, McpRequestContext, authenticate_mcp_request
from backend.mcp.protocol import (
    LATEST_PROTOCOL_VERSION,
    SUPPORTED_PROTOCOL_VERSIONS,
    HeaderMismatchError,
    InvalidParamsError,
    UnsupportedProtocolVersionError,
    classify_request,
    extract_meta_version,
    jsonrpc_error,
    jsonrpc_result,
    validate_headers,
    with_cache_hints,
    with_server_meta,
)
from backend.mcp.registry import mcp_registry

router = APIRouter(tags=["MCP"])


_LISTEN_MAX_SECONDS = 600.0
_LISTEN_MAX_PER_USER = 4
_LISTEN_KEEPALIVE_SECONDS = 15.0
_active_listen_streams: dict[str, int] = {}


@dataclass
class _SseListen:
    """Marker for a modern ``subscriptions/listen`` response stream."""

    req_id: Any
    user_key: str | None = None


@dataclass
class _RpcResponse:
    body: Optional[dict[str, Any]]
    status_code: int = 200
    stream: _SseListen | None = None
    extra_headers: dict[str, str] = field(default_factory=dict)


def _server_capabilities(ctx: McpRequestContext, *, modern: bool) -> dict[str, Any]:
    capabilities: dict[str, Any] = {}
    if mcp_registry.list_tools(ctx):
        capabilities["tools"] = {"listChanged": False}
    if mcp_registry.list_resources(ctx) or mcp_registry.list_resource_templates(ctx):
        capabilities["resources"] = (
            {"listChanged": False} if modern else {"subscribe": False, "listChanged": False}
        )
    if mcp_registry.list_prompts(ctx):
        capabilities["prompts"] = {"listChanged": False}
    return capabilities


def _server_info() -> dict[str, str]:
    return {
        "name": "taleweaver",
        "title": "TaleWeaver MCP Server",
        "version": settings.APP_VERSION,
    }


def _instructions() -> str:
    return (
        "Use TaleWeaver MCP tools to inspect adventures and sessions, read live docs, "
        "or run enabled authoring and diagnostics workflows."
    )


async def _handle_initialize(ctx: McpRequestContext, params: dict[str, Any]) -> dict[str, Any]:
    # Legacy handshake for 2025-11-25 and earlier clients.
    requested = params.get("protocolVersion")
    negotiated = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else "2025-11-25"
    return {
        "protocolVersion": negotiated,
        "capabilities": _server_capabilities(ctx, modern=False),
        "serverInfo": _server_info(),
        "instructions": _instructions(),
    }


async def _handle_discover(ctx: McpRequestContext, _params: dict[str, Any]) -> dict[str, Any]:
    return {
        "resultType": "complete",
        "supportedVersions": list(SUPPORTED_PROTOCOL_VERSIONS),
        "capabilities": _server_capabilities(ctx, modern=True),
        "instructions": _instructions(),
    }


async def _handle_ping(_ctx: McpRequestContext, _params: dict[str, Any]) -> dict[str, Any]:
    # Available to legacy clients only; removed from the 2026-07-28 core protocol.
    return {"resultType": "complete"}


async def _handle_tools_list(ctx: McpRequestContext, _params: dict[str, Any]) -> dict[str, Any]:
    return {"resultType": "complete", "tools": mcp_registry.list_tools(ctx)}


async def _handle_resources_list(ctx: McpRequestContext, _params: dict[str, Any]) -> dict[str, Any]:
    return {"resultType": "complete", "resources": mcp_registry.list_resources(ctx)}


async def _handle_resource_templates_list(
    ctx: McpRequestContext, _params: dict[str, Any]
) -> dict[str, Any]:
    return {
        "resultType": "complete",
        "resourceTemplates": mcp_registry.list_resource_templates(ctx),
    }


async def _handle_prompts_list(ctx: McpRequestContext, _params: dict[str, Any]) -> dict[str, Any]:
    return {"resultType": "complete", "prompts": mcp_registry.list_prompts(ctx)}


async def _handle_tools_call(ctx: McpRequestContext, params: dict[str, Any]) -> dict[str, Any]:
    name = params.get("name")
    if not isinstance(name, str) or not name.strip():
        raise InvalidParamsError("tools/call requires a non-empty string 'name'.")
    arguments = params.get("arguments")
    if arguments is not None and not isinstance(arguments, dict):
        raise InvalidParamsError("tools/call 'arguments' must be an object.")
    try:
        return await mcp_registry.call_tool(ctx, name, arguments)
    except KeyError as exc:
        raise InvalidParamsError(str(exc)) from exc
    except (McpPermissionError, LookupError, ValueError, ValidationError) as exc:
        error = (
            exc
            if isinstance(exc, (McpPermissionError, LookupError, ValueError))
            else ValueError(str(exc))
        )
        return {
            "resultType": "complete",
            **mcp_registry.permission_error_result(error),
        }


async def _handle_resources_read(ctx: McpRequestContext, params: dict[str, Any]) -> dict[str, Any]:
    uri = params.get("uri")
    if not isinstance(uri, str) or not uri.strip():
        raise InvalidParamsError("resources/read requires a non-empty string 'uri'.")
    content = await mcp_registry.read_resource(ctx, uri.strip())
    return {"resultType": "complete", "contents": [content]}


async def _handle_prompts_get(ctx: McpRequestContext, params: dict[str, Any]) -> dict[str, Any]:
    name = params.get("name")
    if not isinstance(name, str) or not name.strip():
        raise InvalidParamsError("prompts/get requires a non-empty string 'name'.")
    raw_args = params.get("arguments")
    if raw_args is not None and not isinstance(raw_args, dict):
        raise InvalidParamsError("prompts/get 'arguments' must be an object.")
    str_args = {str(k): str(v) for k, v in (raw_args or {}).items() if v is not None}
    result = await mcp_registry.get_prompt(ctx, name.strip(), str_args)
    if isinstance(result, dict) and "resultType" not in result:
        return {"resultType": "complete", **result}
    return result


_METHOD_HANDLERS = {
    "initialize": _handle_initialize,
    "server/discover": _handle_discover,
    "ping": _handle_ping,
    "tools/list": _handle_tools_list,
    "tools/call": _handle_tools_call,
    "resources/list": _handle_resources_list,
    "resources/templates/list": _handle_resource_templates_list,
    "resources/read": _handle_resources_read,
    "prompts/list": _handle_prompts_list,
    "prompts/get": _handle_prompts_get,
}


def _modern_result(result: Any, method: str, modern: bool) -> dict[str, Any]:
    normalized = result if isinstance(result, dict) else {"result": result}
    normalized.setdefault("resultType", "complete")
    normalized = with_server_meta(normalized, _server_info())
    return with_cache_hints(normalized, method, modern)


def _rpc_error_response(req_id: Any, exc: Exception, *, modern: bool) -> _RpcResponse:
    """Map RPC execution exceptions to JSON-RPC responses."""
    if isinstance(exc, InvalidParamsError):
        return _RpcResponse(jsonrpc_error(req_id, -32602, str(exc)))
    if isinstance(exc, HeaderMismatchError):
        return _RpcResponse(jsonrpc_error(req_id, -32020, str(exc)), status_code=400)
    if isinstance(exc, UnsupportedProtocolVersionError):
        return _RpcResponse(
            jsonrpc_error(
                req_id,
                -32022,
                "Unsupported protocol version",
                {"supported": list(SUPPORTED_PROTOCOL_VERSIONS), "requested": exc.requested},
            ),
            status_code=400,
        )
    if isinstance(exc, McpPermissionError):
        return _RpcResponse(jsonrpc_error(req_id, -32003, str(exc)))
    if isinstance(exc, LookupError):
        code = -32601 if str(exc).startswith("Method not found:") else -32602
        status = 404 if modern and code == -32601 else 200
        return _RpcResponse(jsonrpc_error(req_id, code, str(exc)), status_code=status)
    return _RpcResponse(jsonrpc_error(req_id, -32602, str(exc)))


async def _execute_rpc(
    ctx: McpRequestContext,
    req_id: Any,
    method: str,
    params: dict[str, Any],
    *,
    modern: bool,
    allow_stream: bool = True,
) -> _RpcResponse:
    try:
        if modern and method in {"initialize", "ping"}:
            raise LookupError(f"Method not found: {method}")
        if modern and method == "subscriptions/listen":
            if not allow_stream:
                raise InvalidParamsError(
                    "subscriptions/listen is not allowed inside a JSON-RPC batch."
                )
            # The slot is reserved when the SSE response is created, so a
            # discarded response can never leak it.
            response = _RpcResponse(None, 200, stream=_SseListen(req_id, user_key=ctx.user.id))
        else:
            handler = _METHOD_HANDLERS.get(method)
            if handler is None:
                raise LookupError(f"Method not found: {method}")
            result = await handler(ctx, params)
            response = _RpcResponse(jsonrpc_result(req_id, _modern_result(result, method, modern)))
    except (
        InvalidParamsError,
        HeaderMismatchError,
        UnsupportedProtocolVersionError,
        McpPermissionError,
        LookupError,
        ValueError,
    ) as exc:
        response = _rpc_error_response(req_id, exc, modern=modern)
    return response


def _invalid_message_response(msg: Any) -> _RpcResponse | None:
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _RpcResponse(
            jsonrpc_error(None, -32600, "Invalid JSON-RPC 2.0 request object."), 400
        )
    req_id = msg.get("id")
    is_notification = "id" not in msg
    if not is_notification and (not isinstance(req_id, (str, int)) or isinstance(req_id, bool)):
        return _RpcResponse(
            jsonrpc_error(None, -32600, "Request id must be a string or integer."), 400
        )
    if not isinstance(msg.get("method"), str):
        if is_notification:
            return _RpcResponse(None, 202)
        return _RpcResponse(jsonrpc_error(req_id, -32600, "Missing method."), 400)
    return None


async def _process_message(
    ctx: McpRequestContext,
    msg: Any,
    headers: dict[str, str],
    *,
    allow_stream: bool = True,
) -> _RpcResponse:
    invalid = _invalid_message_response(msg)
    if invalid is not None:
        return invalid
    req_id = msg.get("id")
    method = str(msg.get("method"))
    if "id" not in msg or method.startswith("notifications/"):
        return _RpcResponse(None, 202)

    params = msg.get("params") or {}
    if not isinstance(params, dict):
        return _RpcResponse(jsonrpc_error(req_id, -32602, "Params must be a JSON object."))

    versions = classify_request(msg, headers)
    if versions.requested and versions.requested not in SUPPORTED_PROTOCOL_VERSIONS:
        exc = UnsupportedProtocolVersionError(versions.requested)
        return _RpcResponse(
            jsonrpc_error(
                req_id,
                -32022,
                "Unsupported protocol version",
                {"supported": list(SUPPORTED_PROTOCOL_VERSIONS), "requested": exc.requested},
            ),
            status_code=400,
        )
    try:
        validate_headers(versions, msg, headers)
    except HeaderMismatchError as exc:
        return _RpcResponse(jsonrpc_error(req_id, -32020, str(exc)), status_code=400)
    return await _execute_rpc(
        ctx, req_id, method, params, modern=versions.modern, allow_stream=allow_stream
    )


def _origin_allowed(origin: str, request: Request) -> bool:
    return origin.rstrip("/") in allowed_browser_origins(request)


def _reserve_listen_stream(user_key: str) -> bool:
    """Reserve a subscription slot, returning False when the user is at the cap."""
    if _active_listen_streams.get(user_key, 0) >= _LISTEN_MAX_PER_USER:
        return False
    _active_listen_streams[user_key] = _active_listen_streams.get(user_key, 0) + 1
    return True


def _release_listen_stream(user_key: str | None) -> None:
    if user_key is None:
        return
    remaining = _active_listen_streams.get(user_key, 1) - 1
    if remaining > 0:
        _active_listen_streams[user_key] = remaining
    else:
        _active_listen_streams.pop(user_key, None)


async def _listen_stream(stream: _SseListen):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + _LISTEN_MAX_SECONDS
    try:
        yield (
            "event: message\n"
            "data: "
            + json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/subscriptions/acknowledged",
                    "params": {"filter": {}},
                }
            )
            + "\n\n"
        )
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                return
            await asyncio.sleep(min(_LISTEN_KEEPALIVE_SECONDS, remaining))
            if loop.time() >= deadline:
                return
            yield ": keep-alive\n\n"
    except asyncio.CancelledError:
        return
    finally:
        _release_listen_stream(stream.user_key)


def _response_headers(request: Request, payload: Any, result: Any = None) -> dict[str, str]:
    """Mirror the protocol version selected for this response."""
    if isinstance(payload, list) and payload:
        payload = payload[0]
    requested = extract_meta_version(payload) if isinstance(payload, dict) else None
    negotiated = None
    if isinstance(result, dict) and isinstance(result.get("result"), dict):
        negotiated = result["result"].get("protocolVersion")
    header_version = request.headers.get("mcp-protocol-version")
    proto = negotiated or requested or header_version
    if proto not in SUPPORTED_PROTOCOL_VERSIONS:
        proto = LATEST_PROTOCOL_VERSION
    return {"MCP-Protocol-Version": str(proto)}


def _batch_response(
    request: Request,
    payload: list[Any],
    results: list[_RpcResponse],
    response_headers: dict[str, str],
) -> Response:
    """Format a JSON-RPC batch response, preserving per-item status semantics."""
    bodies = [result.body for result in results if result.body is not None]
    if not bodies:
        return Response(status_code=202, headers=response_headers)
    batch_headers = _response_headers(request, payload, bodies[0])
    status_code = max(result.status_code for result in results if result.body is not None)
    return JSONResponse(status_code=status_code, content=bodies, headers=batch_headers)


def _single_response(request: Request, payload: Any, result: _RpcResponse) -> Response:
    """Format a single JSON-RPC response, including subscription SSE streams."""
    response_headers = _response_headers(request, payload, result.body)
    if result.stream is not None:
        if not _reserve_listen_stream(result.stream.user_key or ""):
            return JSONResponse(
                status_code=429,
                content=jsonrpc_error(
                    result.stream.req_id,
                    -32003,
                    "Too many concurrent subscription streams.",
                ),
                headers=response_headers,
            )
        stream_headers = {
            **response_headers,
            **result.extra_headers,
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
        return StreamingResponse(
            _listen_stream(result.stream),
            media_type="text/event-stream",
            headers=stream_headers,
        )
    if result.body is None:
        return Response(status_code=202, headers=response_headers)
    return JSONResponse(
        status_code=result.status_code, content=result.body, headers=response_headers
    )


@router.post("/mcp")
async def mcp_post(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """Stateless Streamable HTTP MCP JSON-RPC 2.0 endpoint."""
    origin = request.headers.get("origin")
    if origin and not _origin_allowed(origin, request):
        return JSONResponse(
            status_code=403, content=jsonrpc_error(None, -32600, "Forbidden origin")
        )

    ctx = await authenticate_mcp_request(db, request)
    headers = dict(request.headers)
    response_headers = _response_headers(request, None)
    try:
        payload = json.loads(await request.body())
        response_headers = _response_headers(request, payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JSONResponse(
            status_code=400,
            content=jsonrpc_error(None, -32700, "Parse error: invalid JSON body."),
            headers=response_headers,
        )

    if isinstance(payload, list):
        if not payload:
            return JSONResponse(
                status_code=400,
                content=jsonrpc_error(None, -32600, "Invalid empty JSON-RPC batch."),
                headers=response_headers,
            )
        results = [
            await _process_message(ctx, item, headers, allow_stream=False) for item in payload
        ]
        return _batch_response(request, payload, results, response_headers)

    result = await _process_message(ctx, payload, headers)
    return _single_response(request, payload, result)


@router.get("/mcp")
async def mcp_get() -> Response:
    """The standalone GET SSE stream was removed in MCP 2026-07-28."""
    return JSONResponse(
        status_code=405,
        content={
            "detail": "GET SSE stream is not supported; send JSON-RPC requests via POST /mcp."
        },
        headers={"Allow": "POST"},
    )


@router.delete("/mcp")
async def mcp_delete() -> Response:
    """Protocol-level sessions were removed in MCP 2026-07-28."""
    return Response(
        status_code=405,
        headers={"Allow": "POST"},
    )
