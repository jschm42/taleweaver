"""Pydantic schemas of the AI assistant in the adventure editor."""

import json
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from backend.schemas.validation import FixProposal, FixProposalEntityPatch, ValidationFinding

ASSISTANT_MESSAGE_MAX = 4000
ASSISTANT_REPLY_MAX = 12000
ASSISTANT_SUMMARY_MAX = 4000
ASSISTANT_HISTORY_MAX = 40
ASSISTANT_DRAFT_MAX = 60000

ContextLevel = Literal["page", "adventure"]
AssistantTargetType = Literal[
    "scene",
    "object",
    "npc",
    "exit",
    "protagonist",
    "sequence",
    "quest",
    "section",
    "cutscene",
    "script",
    "adventure",
]


class AssistantMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(..., max_length=ASSISTANT_REPLY_MAX)


class AssistantPage(BaseModel):
    """What the author has open: the page, the edited element and its form values."""

    page: str = Field(..., pattern=r"^[a-z0-9_-]{1,40}$")
    label: str = Field("", max_length=200)
    target_type: Optional[AssistantTargetType] = None
    target_id: Optional[str] = Field(None, max_length=80)
    values: dict[str, Any] = Field(
        default_factory=dict,
        description="Current form values, unsaved input included.",
    )

    @field_validator("values")
    @classmethod
    def _limit_values(cls, values: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(values, ensure_ascii=False, default=str)) > ASSISTANT_DRAFT_MAX:
            raise ValueError("The form values of this page are too large.")
        return values


class AssistantRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=ASSISTANT_MESSAGE_MAX)
    history: list[AssistantMessage] = Field(default_factory=list, max_length=ASSISTANT_HISTORY_MAX)
    history_summary: str = Field("", max_length=ASSISTANT_SUMMARY_MAX)
    page: Optional[AssistantPage] = None
    context_level: ContextLevel = "page"
    suggested: bool = Field(
        False, description="The message is one of the editor's (English) suggestions."
    )


class AssistantPageInfoRequest(BaseModel):
    page: Optional[AssistantPage] = None


class AssistantTokens(BaseModel):
    """Estimated prompt tokens per message for each context level, without the conversation."""

    page: int
    adventure: int


class AssistantPageInfo(BaseModel):
    tokens: AssistantTokens
    findings: list[ValidationFinding] = Field(
        default_factory=list, description="Structural findings that concern the open page."
    )


class AssistantPatch(FixProposalEntityPatch):
    """A patch with what the author needs to judge it."""

    target_name: str = ""
    previous: dict[str, Any] = Field(
        default_factory=dict, description="Stored value of every changed field; null when empty."
    )
    used_by: list[str] = Field(
        default_factory=list, description="Deletions only: the places that name the element."
    )


class AssistantProposal(FixProposal):
    patches: list[AssistantPatch] = Field(default_factory=list)  # type: ignore[assignment]


class AssistantResponse(BaseModel):
    answer: str = ""
    proposals: list[AssistantProposal] = Field(
        default_factory=list, description="Up to 3 change proposals; empty for a plain answer."
    )
    history_summary: str = Field("", description="Summary that replaces the oldest messages.")
    summarized_messages: int = Field(
        0, description="How many leading history messages the new summary covers."
    )
    error: Optional[str] = Field(
        None,
        description="User-safe failure text; the HTTP status stays 200 so a retry is possible.",
    )


class AssistantApplyRequest(BaseModel):
    proposal: FixProposal = Field(..., description="The proposal the author wants to apply.")


class AssistantApplyResponse(BaseModel):
    status: Literal["applied", "no_op", "partial"]
    applied_targets: list[str] = Field(
        default_factory=list,
        description="List of '<target_type>:<target_id>' identifiers that were modified.",
    )
    message: Optional[str] = None
    change_id: Optional[str] = Field(None, description="Names the change for the undo.")
    new_findings: list[ValidationFinding] = Field(
        default_factory=list, description="Structural findings the change introduced."
    )


class AssistantUndoResponse(BaseModel):
    title: str
    new_findings: list[ValidationFinding] = Field(default_factory=list)
