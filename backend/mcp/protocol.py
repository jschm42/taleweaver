"""MCP 2026-07-28 protocol versioning and header validation helpers."""

from __future__ import annotations

import base64
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

LATEST_PROTOCOL_VERSION = "2026-07-28"
SUPPORTED_PROTOCOL_VERSIONS = (
    LATEST_PROTOCOL_VERSION,
    "2025-11-25",
    "2025-06-18",
    "2025-03-26",
    "2024-11-05",
)
MODERN_PROTOCOL_VERSIONS = frozenset({LATEST_PROTOCOL_VERSION})
LEGACY_PROTOCOL_VERSIONS = frozenset(SUPPORTED_PROTOCOL_VERSIONS) - MODERN_PROTOCOL_VERSIONS
DEFAULT_LEGACY_VERSION = "2025-11-25"
CACHEABLE_METHODS = frozenset(
    {
        "server/discover",
        "tools/list",
        "prompts/list",
        "resources/list",
        "resources/templates/list",
        "resources/read",
    }
)
NAME_METHODS = frozenset({"tools/call", "resources/read", "prompts/get"})
SERVER_INFO_META_KEY = "io.modelcontextprotocol/serverInfo"


class InvalidParamsError(Exception):
    """Maps to JSON-RPC -32602 Invalid params."""


class UnsupportedProtocolVersionError(Exception):
    """Maps to MCP -32022 Unsupported protocol version."""

    def __init__(self, requested: Optional[str]):
        self.requested = requested
        super().__init__(f"Unsupported protocol version: {requested!r}")


class HeaderMismatchError(Exception):
    """Maps to MCP -32020 Header mismatch."""


@dataclass(frozen=True)
class RequestVersions:
    """Protocol era and versions declared by a single MCP request."""

    meta_version: Optional[str]
    header_version: Optional[str]
    requested: Optional[str]
    modern: bool


def jsonrpc_error(
    req_id: Any,
    code: int,
    message: str,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a JSON-RPC 2.0 error response body."""
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": error}


def jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    """Build a JSON-RPC 2.0 success response body."""
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def extract_meta_version(msg: dict[str, Any]) -> Optional[str]:
    """Read the per-request protocol version from nested or flat ``_meta`` forms."""
    params = msg.get("params")
    if not isinstance(params, dict):
        return None
    meta = params.get("_meta")
    if not isinstance(meta, dict):
        return None
    nested = meta.get("io.modelcontextprotocol")
    if isinstance(nested, dict):
        value = nested.get("protocolVersion")
        if isinstance(value, str) and value:
            return value
    for key in ("io.modelcontextprotocol/protocolVersion", "protocolVersion"):
        value = meta.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def classify_request(msg: dict[str, Any], headers: Mapping[str, str]) -> RequestVersions:
    """Determine whether a request is modern (2026-07-28) or legacy."""
    meta_version = extract_meta_version(msg)
    header_version = headers.get("mcp-protocol-version")
    if isinstance(header_version, str) and header_version.strip():
        header_version = header_version.strip()
    else:
        header_version = None
    if meta_version and header_version and meta_version != header_version:
        # A mismatch still identifies a modern client when either value is modern.
        modern = (
            meta_version in MODERN_PROTOCOL_VERSIONS
            or header_version in MODERN_PROTOCOL_VERSIONS
            or meta_version not in SUPPORTED_PROTOCOL_VERSIONS
            or header_version not in SUPPORTED_PROTOCOL_VERSIONS
        )
    else:
        declared = [value for value in (meta_version, header_version) if value]
        modern = any(value not in LEGACY_PROTOCOL_VERSIONS for value in declared)
    return RequestVersions(
        meta_version=meta_version,
        header_version=header_version,
        requested=meta_version or header_version,
        modern=modern,
    )


def decode_header_value(value: str) -> str:
    """Decode the RFC-compatible Base64 sentinel used by MCP header mirroring."""
    prefix, suffix = "=?base64?", "?="
    if value.startswith(prefix) and value.endswith(suffix):
        encoded = value[len(prefix) : -len(suffix)]
        try:
            return base64.b64decode(encoded, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError) as exc:
            raise HeaderMismatchError(f"Invalid Base64 header value: {value!r}") from exc
    if value != value.strip() or any(ord(char) < 0x20 or ord(char) > 0x7E for char in value):
        raise HeaderMismatchError(f"Header value is not plain ASCII: {value!r}")
    return value


def validate_headers(
    versions: RequestVersions,
    msg: dict[str, Any],
    headers: Mapping[str, str],
) -> None:
    """Enforce the mirrored headers required by Streamable HTTP in 2026-07-28."""
    if not versions.modern:
        return
    if not versions.header_version:
        raise HeaderMismatchError("Missing MCP-Protocol-Version header")
    if not versions.meta_version:
        raise HeaderMismatchError("Missing _meta protocolVersion")
    if versions.header_version != versions.meta_version:
        raise HeaderMismatchError(
            f"MCP-Protocol-Version header {versions.header_version!r} "
            f"does not match _meta protocolVersion {versions.meta_version!r}"
        )

    method = msg.get("method")
    method_header = headers.get("mcp-method")
    if not method_header or decode_header_value(method_header) != method:
        raise HeaderMismatchError("Mcp-Method header does not match request method")

    if method in NAME_METHODS:
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        expected = (
            params.get("name") if method in {"tools/call", "prompts/get"} else params.get("uri")
        )
        name_header = headers.get("mcp-name")
        if expected is None:
            if name_header is not None:
                raise HeaderMismatchError("Mcp-Name header is not allowed for this request")
            return
        if not name_header or decode_header_value(name_header) != str(expected):
            raise HeaderMismatchError("Mcp-Name header does not match request body")


def with_server_meta(result: dict[str, Any], server_info: dict[str, str]) -> dict[str, Any]:
    """Add server identity to every modern result's ``_meta`` object."""
    meta = dict(result.get("_meta") or {})
    meta[SERVER_INFO_META_KEY] = server_info
    return {**result, "_meta": meta}


def with_cache_hints(result: dict[str, Any], method: str, modern: bool) -> dict[str, Any]:
    """Add required cache hints to complete, cacheable modern results."""
    if not modern or method not in CACHEABLE_METHODS:
        return result
    if result.get("resultType") != "complete":
        return result
    return {**result, "ttlMs": 0, "cacheScope": "private"}
