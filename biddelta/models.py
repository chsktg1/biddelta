"""Public evidence and review contracts. Page numbers are one-based throughout."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Document = Literal["original", "addendum"]
Obligation = Literal["deadline", "form", "channel", "clarification"]
Status = Literal[
    "unchanged", "replaced", "added", "withdrawn", "unresolved", "reviewed"
]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class Citation(Record):
    document: Document
    page: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=240)


class Clause(Citation):
    identifier: str
    reference: str | None = None
    obligation: Obligation
    action: Literal["state", "replace", "withdraw", "add"]
    value: str


class Passage(Clause):
    # Normalized PyMuPDF coordinates relative to the top left of an unrotated page.
    box: tuple[float, float, float, float]


class Decision(Record):
    key: str
    choice: Literal["original", "addendum"]
    reason: str = Field(min_length=1, max_length=300)


class Item(Record):
    key: str
    status: Status
    obligation: Obligation
    active: str | None
    original: Passage | None
    addendum: Passage | None
    explanation: str
    reviewable: bool = False
    decision: Decision | None = None


class Review(Record):
    title: str
    number: str
    pages: dict[str, int]
    items: list[Item]
    excluded: list[Passage]
