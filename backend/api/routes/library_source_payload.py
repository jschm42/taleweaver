"""Request and response parts the adventure and card source settings share."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from pydantic import BaseModel, Field, ValidationError

from backend.services.library_core.sources import (
    BUILTIN_SOURCE_ID,
    MAX_SERVER_SOURCES,
    SERVER_PREFIX,
    LibrarySource,
    SourceSettings,
    SourceUrlError,
    StoredSource,
    normalize_source_url,
    unique_ids,
)


class ServerSourceInput(BaseModel):
    id: str | None = Field(default=None, max_length=32)
    name: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=1, max_length=500)


class SourceSettingsPayload(BaseModel):
    builtin_enabled: bool = True
    default_source_id: str = Field(default=BUILTIN_SOURCE_ID, max_length=60)
    sources: list[ServerSourceInput] = Field(default_factory=list, max_length=MAX_SERVER_SOURCES)


def public_source_settings(config: SourceSettings, builtin: LibrarySource) -> dict[str, Any]:
    """The stored settings plus the built-in source, which the admin cannot edit."""
    return {
        **config.model_dump(),
        "builtin": builtin.model_dump(include={"id", "name", "url"}),
    }


def _stored(item: ServerSourceInput) -> StoredSource:
    """Sources may point to internal hosts (a LAN mirror), but must use https."""
    try:
        data: dict[str, Any] = {
            "name": item.name,
            "url": normalize_source_url(item.url),
        }
        if item.id:
            data["id"] = item.id
        return StoredSource.model_validate(data)
    except (SourceUrlError, ValidationError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{item.name}: {exc}") from exc


def validated_sources(payload: SourceSettingsPayload) -> SourceSettings:
    """The payload as settings; answers 422 for a bad URL or an unknown default source."""
    sources = unique_ids([_stored(item) for item in payload.sources])
    shared_ids = [f"{SERVER_PREFIX}{source.id}" for source in sources]
    if payload.builtin_enabled:
        shared_ids.insert(0, BUILTIN_SOURCE_ID)
    if shared_ids and payload.default_source_id not in shared_ids:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "The default source must be the built-in source or one of the server sources",
        )
    return SourceSettings(
        builtin_enabled=payload.builtin_enabled,
        default_source_id=payload.default_source_id if shared_ids else "",
        sources=sources,
    )
