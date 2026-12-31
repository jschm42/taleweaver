"""The structural validation findings that concern the open editor page."""

import re

from backend.schemas.assistant import AssistantPage
from backend.schemas.validation import ValidationFinding

_MAX_FINDINGS = 3
_SEVERITY_ORDER = {"error": 0, "warn": 1}
# How the validator names an element in a location, where that is not its kind.
_LOCATION_KINDS = {"npc": "entity", "object": "entity", "protagonist": "character"}
# Pages without an element that show the findings of the whole adventure.
_OVERVIEW_PAGES = frozenset({"validation", "world"})


def _concerns(finding: ValidationFinding, kind: str, element_id: str) -> bool:
    places = {f"{kind}:{element_id}", f"{_LOCATION_KINDS.get(kind, kind)}:{element_id}"}
    if finding.location in places:
        return True
    return re.search(rf"(?<![\w]){re.escape(element_id)}(?![\w])", finding.message) is not None


def page_findings(
    findings: list[ValidationFinding], page: AssistantPage | None
) -> list[ValidationFinding]:
    """The most severe findings about the open element, or about everything on overview pages."""
    if page is None:
        return []
    if page.target_id and page.target_type:
        kind, element_id = page.target_type, page.target_id
        found = [f for f in findings if _concerns(f, kind, element_id)]
    else:
        found = findings if page.page in _OVERVIEW_PAGES else []
    return sorted(found, key=lambda f: _SEVERITY_ORDER.get(f.severity, 2))[:_MAX_FINDINGS]
