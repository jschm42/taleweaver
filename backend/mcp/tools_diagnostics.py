"""MCP tools for database diagnostics, LLM telemetry, and playtest setting overrides."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from backend.core.playtest_overrides import (
    DEFAULT_TTL_SECONDS,
    MAX_TTL_SECONDS,
    begin_playtest_override,
    end_playtest_override,
    get_playtest_override_status,
)
from backend.mcp.context import McpRequestContext
from backend.mcp.registry import ToolSpec, mcp_registry
from backend.services.inspection_service import get_db_status
from backend.services.telemetry_service import analyze_llm_telemetry


class EmptyInput(BaseModel):
    pass


class BeginPlaytestOverrideInput(BaseModel):
    overrides: Optional[dict[str, bool]] = Field(
        default=None,
        description=(
            "Optional override map of allowed keys (auto_speak, auto_tts) to booleans. "
            'Defaults to {"auto_speak": false}.'
        ),
    )
    ttl_seconds: Optional[int] = Field(
        default=DEFAULT_TTL_SECONDS,
        ge=1,
        le=MAX_TTL_SECONDS,
        description="Time-to-live in seconds before auto-expiry (default 3600).",
    )
    session_id: Optional[str] = Field(
        default=None,
        min_length=1,
        description=(
            "Optional existing game session ID or unique prefix whose __tts_auto_speak__ "
            "flags should also be overridden."
        ),
    )


class TelemetryInput(BaseModel):
    log_name: Optional[str] = Field(
        default=None,
        description="Optional .jsonl filename inside data/logs/ (defaults to llm_debug.jsonl or llm_telemetry.jsonl).",
    )
    since_minutes: int = Field(
        default=0,
        ge=0,
        le=10080,
        description="Only analyze events within N minutes of the latest event (0 = all).",
    )
    split_ts: Optional[str] = Field(
        default=None,
        description="Optional ISO timestamp to compute before/after p50 latency deltas.",
    )
    limit: int = Field(
        default=20, ge=0, le=200, description="Max rows per section (0 = unlimited)."
    )


async def _tool_get_db_status(ctx: McpRequestContext, _args: EmptyInput) -> dict[str, Any]:
    return await get_db_status(ctx.db)


async def _tool_get_llm_telemetry(_ctx: McpRequestContext, args: TelemetryInput) -> dict[str, Any]:
    return analyze_llm_telemetry(
        log_name=args.log_name,
        since_minutes=args.since_minutes,
        split_ts=args.split_ts,
        limit=args.limit,
    )


async def _tool_begin_playtest_override(
    ctx: McpRequestContext, args: BeginPlaytestOverrideInput
) -> dict[str, Any]:
    return await begin_playtest_override(
        ctx.db,
        user=ctx.user,
        overrides=args.overrides,
        ttl_seconds=args.ttl_seconds,
        session_id=args.session_id,
        owner_id=ctx.scoped_owner_id,
    )


async def _tool_get_playtest_override(ctx: McpRequestContext, _args: EmptyInput) -> dict[str, Any]:
    return await get_playtest_override_status(ctx.db, acting_user=ctx.user)


async def _tool_end_playtest_override(ctx: McpRequestContext, _args: EmptyInput) -> dict[str, Any]:
    return await end_playtest_override(ctx.db, acting_user=ctx.user)


def register_diagnostics_tools() -> None:
    """Register all ``diagnostics`` MCP tools."""
    mcp_registry.register_tool(
        ToolSpec(
            name="get_db_status",
            description="Inspect database health, SQLite journal mode, table record counts, and data/ disk usage.",
            feature="diagnostics",
            input_model=EmptyInput,
            handler=_tool_get_db_status,
        )
    )
    mcp_registry.register_tool(
        ToolSpec(
            name="get_llm_telemetry",
            description="Analyze LLM turn pipeline and request/response latency percentiles (p50/p90/p95) from runtime logs.",
            feature="diagnostics",
            input_model=TelemetryInput,
            handler=_tool_get_llm_telemetry,
        )
    )
    mcp_registry.register_tool(
        ToolSpec(
            name="begin_playtest_override",
            description=(
                "Snapshot and temporarily override Auto-Speak / Auto-TTS settings for automated "
                "playtests with a TTL (default 3600s)."
            ),
            feature="diagnostics",
            input_model=BeginPlaytestOverrideInput,
            handler=_tool_begin_playtest_override,
            read_only=False,
        )
    )
    mcp_registry.register_tool(
        ToolSpec(
            name="get_playtest_override",
            description="Inspect active temporary playtest override status and remaining TTL.",
            feature="diagnostics",
            input_model=EmptyInput,
            handler=_tool_get_playtest_override,
            read_only=True,
        )
    )
    mcp_registry.register_tool(
        ToolSpec(
            name="end_playtest_override",
            description=(
                "Restore settings snapshotted by begin_playtest_override (idempotent if none active)."
            ),
            feature="diagnostics",
            input_model=EmptyInput,
            handler=_tool_end_playtest_override,
            read_only=False,
        )
    )
