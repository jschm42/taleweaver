"""A player's default copyright notice and license for content they create or generate.

The profile keeps them in ``User.game_settings["content_credits"]``. They fill the credits of new
content (Talewyrd cards, generated adventures); existing content is never changed.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

CONTENT_CREDITS_KEY = "content_credits"
# Shown as a link, so only web addresses (or nothing) are accepted.
LICENSE_URL_PATTERN = r"^(https?://\S+)?$"


class ContentCredits(BaseModel):
    copyright: str = Field(default="", max_length=100)
    license: str = Field(default="", max_length=100)
    license_url: str = Field(default="", max_length=500, pattern=LICENSE_URL_PATTERN)

    @field_validator("copyright", "license", "license_url", mode="before")
    @classmethod
    def _strip(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


def resolve_content_credits(game_settings: Optional[dict[str, Any]]) -> ContentCredits:
    """The player's defaults; empty fields when nothing is set."""
    return ContentCredits.model_validate((game_settings or {}).get(CONTENT_CREDITS_KEY) or {})
