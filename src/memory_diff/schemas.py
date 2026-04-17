from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

MemoryType = Literal["user", "feedback", "project", "reference"]
MemoryAction = Literal["create", "update", "delete"]


class MemoryOp(BaseModel):
    """A single proposed change to the memory store."""

    action: MemoryAction
    type: MemoryType = Field(description="Which memory category this record belongs to.")
    name: str = Field(
        description="Short kebab-case identifier, e.g. 'user-background' or 'project-hypothesis'."
    )
    title: str = Field(description="Human-readable title for the index.")
    description: str = Field(
        description="One-line hook explaining when this memory is relevant in future turns."
    )
    content: str = Field(
        default="",
        description="Full memory body (markdown). Required for create/update; ignored for delete.",
    )
    reason: str = Field(description="Why this change is being proposed.")


class MemoryPatch(BaseModel):
    """A batch of memory operations proposed at the end of a turn."""

    ops: list[MemoryOp] = Field(default_factory=list)
    notes: str = Field(
        default="",
        description="Optional commentary the agent wants to surface to the user about what was learned.",
    )
