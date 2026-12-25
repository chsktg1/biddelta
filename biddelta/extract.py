"""Closed fixture grammar, selectable text extraction and independent evidence checks."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

import pymupdf as pdf

from .fixtures import CHANGE, NUMBER, ORIGINAL, TITLE
from .models import Citation, Clause, Document, Passage

MAX_BYTES = 2_000_000
ID = r"[A-Z0-9]{1,4}\.[0-9]{1,3}"
CLAUSE = re.compile(
    rf"\[(?P<id>{ID})\] (?:(?P<verb>Replaces clause|Clause) (?P<ref>{ID}): )?(?P<body>.+)\."
)
DATE = re.compile(
    r"(Submission|Clarification) deadline: ([A-Z][a-z]+ [1-9][0-9]?, [0-9]{4})"
)
REQUIRED = re.compile(r"(Added required form|Required form): (Form [A-Z])")
REMOVED = re.compile(r"(Form [A-Z]) is withdrawn")
CHANNEL = re.compile(r"Submission channel: ([A-Za-z][a-zA-Z0-9 -]{1,55})")


@dataclass(frozen=True)
class Line:
    text: str
    box: tuple[float, float, float, float]


@dataclass(frozen=True)
class Source:
    document: Document
    pages: tuple[tuple[Line, ...], ...]


def read_pdf(data: bytes, role: Document) -> Source:
    if len(data) > MAX_BYTES or not data.startswith(b"%PDF-"):
        raise ValueError("Expected a fixture PDF of at most 2 MB.")
    pages = []
    try:
        with pdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass or not 1 <= len(doc) <= 8:
                raise ValueError("Use an unencrypted fixture with 1 to 8 pages.")
            for page in doc:
                if page.rotation:
                    raise ValueError("Rotated pages are not supported.")
                lines = []
                w, h = page.rect.width, page.rect.height
                for block in page.get_text("dict", flags=pdf.TEXTFLAGS_TEXT)["blocks"]:
                    for line in block.get("lines", []):
                        text = "".join(span["text"] for span in line["spans"])
                        x0, y0, x1, y1 = line["bbox"]
                        lines.append(Line(text, (x0 / w, y0 / h, x1 / w, y1 / h)))
                if not lines:
                    raise ValueError(
                        "Selectable text required. Scans are not supported."
                    )
                headers = {TITLE, NUMBER, ORIGINAL if role == "original" else CHANGE}
                if not headers.issubset({line.text for line in lines}):
                    raise ValueError(
                        f"Use the synthetic {role} PDF for {NUMBER} in this slot."
                    )
                pages.append(tuple(lines))
    except (pdf.FileDataError, RuntimeError, IndexError, ZeroDivisionError) as exc:
        raise ValueError("Cannot open this fixture PDF.") from exc
    return Source(role, tuple(pages))


def parse(citation: Citation) -> Clause:
    """Interpret one complete marked instruction, never snippets of surrounding prose."""
    match = CLAUSE.fullmatch(citation.quote)
    if not match:
        raise ValueError("Unsupported clause syntax: " + citation.quote)
    identifier, verb, reference, body = match.groups()
    action = "replace" if verb == "Replaces clause" else "state"
    if date := DATE.fullmatch(body):
        label, value = date.groups()
        datetime.strptime(value, "%B %d, %Y")
        obligation = "deadline" if label == "Submission" else "clarification"
    elif form := REQUIRED.fullmatch(body):
        label, value = form.groups()
        obligation = "form"
        if label.startswith("Added"):
            if verb:
                raise ValueError("Incompatible addition and clause reference.")
            action = "add"
    elif removal := REMOVED.fullmatch(body):
        if action == "replace":
            raise ValueError("Incompatible withdrawal and replacement.")
        obligation, action, value = "form", "withdraw", removal[1]
    elif channel := CHANNEL.fullmatch(body):
        obligation, value = "channel", channel[1]
    else:
        raise ValueError("Unrecognized marked instruction: " + body)
    if citation.document == "original" and (verb or action != "state"):
        raise ValueError("Original clauses must be direct statements.")
    return Clause(
        **citation.model_dump(include={"document", "page", "quote"}),
        identifier=identifier,
        reference=reference,
        obligation=obligation,
        action=action,
        value=value,
    )


class Extractor(Protocol):
    def extract(self, source: Source) -> Sequence[Clause]: ...


def marked(source: Source):
    for page, lines in enumerate(source.pages, 1):
        for line in lines:
            if line.text.lstrip().startswith("["):
                yield Citation(document=source.document, page=page, quote=line.text)


class LocalExtractor:
    def extract(self, source: Source) -> list[Clause]:
        return [parse(c) for c in marked(source)]


def verify(source: Source, candidate: Clause) -> Passage:
    if candidate.document != source.document or not 1 <= candidate.page <= len(
        source.pages
    ):
        raise ValueError("Citation source or page does not exist.")
    matches = [
        line
        for line in source.pages[candidate.page - 1]
        if line.text == candidate.quote
    ]
    if len(matches) != 1:
        raise ValueError("Quote absent or not unique on its cited page.")
    if parse(candidate) != candidate:
        raise ValueError("Claim does not agree with the quoted instruction.")
    return Passage(**candidate.model_dump(), box=matches[0].box)


def grounded(source: Source, extractor: Extractor) -> list[Passage]:
    verified = [verify(source, clause) for clause in extractor.extract(source)]
    expected = list(marked(source))
    if not expected or sorted((c.page, c.quote) for c in verified) != sorted(
        (c.page, c.quote) for c in expected
    ):
        raise ValueError("Extraction must cover every marked clause exactly once.")
    if len({c.identifier for c in verified}) != len(verified):
        raise ValueError("Duplicate clause identifier.")
    order = {(c.page, c.quote): i for i, c in enumerate(expected)}
    return sorted(verified, key=lambda c: order[c.page, c.quote])
