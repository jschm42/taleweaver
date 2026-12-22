"""Age rating and content warning helpers, policy enforcement, and GM prompt guardrails."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.global_settings import read_server_settings

AGE_RATINGS: tuple[int, ...] = (0, 6, 12, 16, 18)
DEFAULT_MAX_AGE_RATING: int = 12
DEFAULT_ALLOW_UNRATED: bool = False

CONTENT_WARNING_IDS: tuple[str, ...] = (
    "mild_humor",
    "suggestive_themes",
    "fantasy_violence",
    "mild_horror",
    "horror",
    "strong_language",
    "substance_use",
    "graphic_violence",
    "sexual_content",
)
_CONTENT_WARNING_SET = frozenset(CONTENT_WARNING_IDS)

AGE_RATING_LABELS: dict[int, str] = {
    0: "0+ (All Ages)",
    6: "6+ (Children)",
    12: "12+ (Teens)",
    16: "16+ (Mature)",
    18: "18+ (Adults Only)",
}

_AGE_ALIASES: dict[str, int] = {
    "0": 0,
    "0+": 0,
    "all": 0,
    "all_ages": 0,
    "all ages": 0,
    "g": 0,
    "6": 6,
    "6+": 6,
    "pg": 6,
    "12": 12,
    "12+": 12,
    "pg-13": 12,
    "pg13": 12,
    "pg_13": 12,
    "16": 16,
    "16+": 16,
    "mature": 16,
    "r": 16,
    "18": 18,
    "18+": 18,
    "adults": 18,
    "adults_only": 18,
    "adults only": 18,
    "nc-17": 18,
    "ao": 18,
}

_PROMPT_GUIDANCE: dict[int, str] = {
    0: (
        "CONTENT RATING (0+ / All Ages): Keep all descriptions, dialogue, and outcomes "
        "family-friendly. Avoid violence, horror, profanity, substance use, or suggestive themes."
    ),
    6: (
        "CONTENT RATING (6+ / Children): Keep action mild and non-graphic, suspense gentle, "
        "and humor clean. Avoid profanity, gore, horror, or suggestive content."
    ),
    12: (
        "CONTENT RATING (12+ / Teens): Keep violence non-graphic, horror atmospheric rather than "
        "gory, and adult humor strictly sitcom-mild. Never generate explicit sexual content, "
        "nudity, graphic gore, or strong profanity."
    ),
    16: (
        "CONTENT RATING (16+ / Mature): Mature themes, intense suspense, and non-gratuitous "
        "violence are permitted. Never generate explicit sexual content, pornography, or "
        "gratuitous extreme gore."
    ),
    18: (
        "CONTENT RATING (18+ / Adults Only): Adult themes and dark horror are permitted within "
        "lawful bounds. Never generate unlawful, non-consensual sexual, or hateful content."
    ),
}


class AgeRatingPolicyError(Exception):
    """Raised when an adventure's age rating violates the server's library/import policy."""

    def __init__(
        self,
        age_rating: Optional[int],
        max_age_rating: int,
        allow_unrated: bool,
    ) -> None:
        self.age_rating = age_rating
        self.max_age_rating = max_age_rating
        self.allow_unrated = allow_unrated
        max_label = AGE_RATING_LABELS.get(max_age_rating, f"{max_age_rating}+")
        if age_rating is None:
            message = (
                "Unrated adventures are blocked by the server's age rating policy "
                f"(maximum allowed: {max_label})."
            )
        else:
            rating_label = AGE_RATING_LABELS.get(age_rating, f"{age_rating}+")
            message = (
                f"Adventure rated {rating_label} exceeds the server's maximum allowed "
                f"rating ({max_label})."
            )
        super().__init__(message)


def _parse_age_value(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        raise ValueError(f"Invalid age rating {value!r}; expected one of {AGE_RATINGS}.")
    if isinstance(value, int):
        if value in AGE_RATINGS:
            return value
        raise ValueError(f"Unsupported age rating {value!r}; expected one of {AGE_RATINGS}.")
    if isinstance(value, float) and value.is_integer():
        return _parse_age_value(int(value))
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if not cleaned or cleaned in {"unrated", "none", "null"}:
            return None
        if cleaned in _AGE_ALIASES:
            return _AGE_ALIASES[cleaned]
    raise ValueError(f"Unsupported age rating {value!r}; expected one of {AGE_RATINGS}.")


def normalize_age_rating(value: Any, *, strict: bool = False) -> Optional[int]:
    """Normalize an age rating into ``(0, 6, 12, 16, 18)`` or ``None``."""
    if value is None:
        return None
    try:
        return _parse_age_value(value)
    except ValueError:
        if strict:
            raise
        return None


def _split_warning_tokens(value: Any) -> list[str]:
    if isinstance(value, str):
        return [part.strip().lower().replace(" ", "_") for part in value.split(",")]
    if isinstance(value, (list, tuple)):
        return [str(part).strip().lower().replace(" ", "_") for part in value]
    raise ValueError("content_warnings must be a list of strings or a comma-separated string.")


def normalize_content_warnings(value: Any, *, strict: bool = False) -> list[str]:
    """Normalize content warnings to deduplicated canonical IDs in ``CONTENT_WARNING_IDS``."""
    if value is None:
        return []
    try:
        tokens = _split_warning_tokens(value)
    except ValueError:
        if strict:
            raise
        return []

    seen: set[str] = set()
    result: list[str] = []
    for token in tokens:
        if not token:
            continue
        if token not in _CONTENT_WARNING_SET:
            if strict:
                raise ValueError(
                    f"Unknown content warning {token!r}; allowed: {', '.join(CONTENT_WARNING_IDS)}."
                )
            continue
        if token not in seen:
            seen.add(token)
            result.append(token)
    return result


def manifest_age_rating(payload: dict[str, Any]) -> Optional[int]:
    """Read and normalize ``age_rating`` from ``payload['adventure']`` or top level."""
    adv = payload.get("adventure") if isinstance(payload.get("adventure"), dict) else {}
    raw = adv.get("age_rating") if adv.get("age_rating") is not None else payload.get("age_rating")
    return normalize_age_rating(raw, strict=False)


def manifest_content_warnings(payload: dict[str, Any]) -> list[str]:
    """Read and normalize ``content_warnings`` from ``payload['adventure']`` or top level."""
    adv = payload.get("adventure") if isinstance(payload.get("adventure"), dict) else {}
    raw = (
        adv.get("content_warnings")
        if adv.get("content_warnings") is not None
        else payload.get("content_warnings")
    )
    return normalize_content_warnings(raw, strict=False)


def is_age_rating_allowed(
    age_rating: Optional[int],
    *,
    max_age_rating: int = DEFAULT_MAX_AGE_RATING,
    allow_unrated: bool = DEFAULT_ALLOW_UNRATED,
) -> bool:
    """Return True when ``age_rating`` complies with ``max_age_rating`` and ``allow_unrated``."""
    normalized = normalize_age_rating(age_rating, strict=False)
    if normalized is None:
        return bool(allow_unrated)
    return normalized <= max_age_rating


def check_age_rating_allowed(
    age_rating: Optional[int],
    *,
    max_age_rating: int = DEFAULT_MAX_AGE_RATING,
    allow_unrated: bool = DEFAULT_ALLOW_UNRATED,
) -> None:
    """Raise :class:`AgeRatingPolicyError` if ``age_rating`` violates the policy."""
    normalized = normalize_age_rating(age_rating, strict=False)
    if not is_age_rating_allowed(
        normalized, max_age_rating=max_age_rating, allow_unrated=allow_unrated
    ):
        raise AgeRatingPolicyError(normalized, max_age_rating, allow_unrated)


def read_age_rating_policy(raw_library_settings: Optional[dict[str, Any]]) -> tuple[int, bool]:
    """Extract ``(max_age_rating, allow_unrated)`` from raw ``ServerSettings.library_settings``."""
    data = raw_library_settings if isinstance(raw_library_settings, dict) else {}
    max_rating = normalize_age_rating(data.get("max_age_rating"), strict=False)
    if max_rating is None:
        max_rating = DEFAULT_MAX_AGE_RATING
    raw_allow = data.get("allow_unrated")
    allow_unrated = bool(raw_allow) if isinstance(raw_allow, bool) else DEFAULT_ALLOW_UNRATED
    return max_rating, allow_unrated


def read_age_rating_enforcement(raw_library_settings: Optional[dict[str, Any]]) -> bool:
    """Return True when the server's age rating policy also hides already-imported content."""
    data = raw_library_settings if isinstance(raw_library_settings, dict) else {}
    return bool(data.get("enforce_age_rating_everywhere", False))


async def enforce_manifest_age_rating(db: AsyncSession, payload: dict[str, Any]) -> None:
    """Validate a manifest payload against the server's configured age rating policy."""
    server = await read_server_settings(db)
    max_rating, allow_unrated = read_age_rating_policy(server.library_settings)
    check_age_rating_allowed(
        manifest_age_rating(payload),
        max_age_rating=max_rating,
        allow_unrated=allow_unrated,
    )


def age_rating_prompt_block(age_rating: Optional[int]) -> str:
    """Return the GM runtime guardrail block for ``age_rating``, or ``''`` when unrated."""
    normalized = normalize_age_rating(age_rating, strict=False)
    if normalized is None:
        return ""
    guidance = _PROMPT_GUIDANCE.get(normalized, "")
    return f"\n\n{guidance}" if guidance else ""
