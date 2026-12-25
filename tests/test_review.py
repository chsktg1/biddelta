"""Acceptance tests use the shipped selectable PDFs, not a precomputed report."""

import csv
from copy import deepcopy
from io import StringIO

import pymupdf
import pytest

from biddelta.extract import LocalExtractor, grounded, read_pdf, verify
from biddelta.fixtures import AMENDMENT, CHANGE, DIRECTORY, ORIGINAL, TENDER, render
from biddelta.models import Decision
from biddelta.review import csv_bytes, review

T = (DIRECTORY / "tender.pdf").read_bytes()
A = (DIRECTORY / "addendum.pdf").read_bytes()
C = (DIRECTORY / "conflict.pdf").read_bytes()


def modify(sheets, before, after):
    data = deepcopy(sheets)
    for _, clauses in data:
        for i, (label, instruction, note) in enumerate(clauses):
            if before in instruction:
                clauses[i] = (label, instruction.replace(before, after), note)
                return render(CHANGE if sheets is AMENDMENT else ORIGINAL, data)
    raise AssertionError("Test premise did not change a clause")


def compact(c):
    return (c.document, c.page, c.quote) if c else None


def rows(result):
    return [
        (
            r.key,
            r.obligation,
            r.status,
            r.active,
            compact(r.original),
            compact(r.addendum),
        )
        for r in result.items
    ]


def export(result):
    return list(csv.DictReader(StringIO(csv_bytes(result).decode("utf-8"))))


EXPECTED = [
    (
        "1.1",
        "deadline",
        "replaced",
        "May 17, 2026",
        ("original", 1, "[1.1] Submission deadline: May 10, 2026."),
        (
            "addendum",
            2,
            "[A.2] Replaces clause 1.1: Submission deadline: May 17, 2026.",
        ),
    ),
    (
        "2.1",
        "form",
        "unchanged",
        "Form A",
        ("original", 2, "[2.1] Required form: Form A."),
        None,
    ),
    (
        "2.2",
        "form",
        "withdrawn",
        None,
        ("original", 2, "[2.2] Required form: Form B."),
        ("addendum", 1, "[2.2] Form B is withdrawn."),
    ),
    (
        "2.3",
        "form",
        "added",
        "Form C",
        None,
        ("addendum", 1, "[2.3] Added required form: Form C."),
    ),
    (
        "1.2",
        "channel",
        "unchanged",
        "Northbridge Bid Portal",
        ("original", 1, "[1.2] Submission channel: Northbridge Bid Portal."),
        None,
    ),
]


def test_entire_checklist_every_source_page_and_question():
    result = review(T, A)
    assert result.pages == {"original": 2, "addendum": 2}
    assert rows(result) == EXPECTED
    assert [compact(c) for c in result.excluded] == [
        ("addendum", 1, "[A.1] Clarification deadline: May 12, 2026.")
    ]
    assert result.excluded[0].obligation == "clarification"
    assert result.excluded[0].value == "May 12, 2026"
    assert all(not row.reviewable for row in result.items)


def test_every_highlight_maps_back_to_correct_pdf_ink():
    result = review(T, A)
    evidence = [c for row in result.items for c in (row.original, row.addendum) if c]
    assert len(evidence) == 7
    for source in evidence + result.excluded:
        with pymupdf.open(stream=T if source.document == "original" else A) as pdf:
            page = pdf[source.page - 1]
            x0, y0, x1, y1 = source.box
            assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
            rect = page.rect
            clip = (
                x0 * rect.width - 1,
                y0 * rect.height - 1,
                x1 * rect.width + 1,
                y1 * rect.height + 1,
            )
            assert page.get_text(clip=clip).strip() == source.quote


def test_active_csv_complete_values_flags_pages_and_quotes():
    result = review(T, A)
    records = export(result)
    assert [
        (
            r["clause"],
            r["field"],
            r["active_value"],
            r["status"],
            r["unresolved"],
            r["original_page"],
            r["addendum_page"],
        )
        for r in records
    ] == [
        ("1.1", "deadline", "May 17, 2026", "replaced", "no", "1", "2"),
        ("2.1", "form", "Form A", "unchanged", "no", "2", ""),
        ("2.3", "form", "Form C", "added", "no", "", "1"),
        ("1.2", "channel", "Northbridge Bid Portal", "unchanged", "no", "1", ""),
    ]
    assert b"May 12" not in csv_bytes(result) and b"Form B" not in csv_bytes(result)
    for record, row in zip(records, [r for r in result.items if r.active], strict=True):
        for role in ("original", "addendum"):
            source = getattr(row, role)
            assert record[role + "_quote"] == (source.quote if source else "")
            assert record[role + "_value"] == (source.value if source else "")


def test_removing_only_replacement_wording_forces_one_flagged_conflict():
    altered = modify(AMENDMENT, "Replaces clause", "Clause")
    assert review(T, altered) == review(T, C)
    result = review(T, altered)
    assert rows(result)[1:] == EXPECTED[1:]
    assert rows(result)[0] == (
        "1.1",
        "deadline",
        "unresolved",
        None,
        EXPECTED[0][4],
        ("addendum", 2, "[A.2] Clause 1.1: Submission deadline: May 17, 2026."),
    )
    assert result.items[0].reviewable
    records = export(result)
    assert len(records) == 4 and records[1:] == export(review(T, A))[1:]
    assert records[0] == {
        "clause": "1.1",
        "field": "deadline",
        "active_value": "",
        "status": "unresolved",
        "unresolved": "yes",
        "original_value": "May 10, 2026",
        "original_page": "1",
        "original_quote": EXPECTED[0][4][2],
        "addendum_value": "May 17, 2026",
        "addendum_page": "2",
        "addendum_quote": "[A.2] Clause 1.1: Submission deadline: May 17, 2026.",
        "review_choice": "",
        "review_reason": "",
    }


def test_no_reference_at_all_does_not_create_two_deadlines():
    report = review(T, modify(AMENDMENT, "Replaces clause 1.1: ", ""))
    assert rows(report)[0][2:4] == ("unresolved", None)
    assert len(report.items) == 5


def test_later_question_even_with_replacement_language_cannot_change_bid():
    report = review(
        T,
        modify(
            AMENDMENT, "Submission deadline: May 17", "Clarification deadline: May 29"
        ),
    )
    assert rows(report)[0][2:4] == ("unchanged", "May 10, 2026")
    assert len(report.excluded) == 2
    assert b"May 29" not in csv_bytes(report)


def test_matching_obligation_and_reference_can_move_deadline_earlier():
    result = review(T, modify(AMENDMENT, "May 17", "May 8"))
    assert rows(result)[0][2:4] == ("replaced", "May 8, 2026")


def test_changed_base_portal_is_preserved_not_hardcoded():
    changed = modify(TENDER, "Northbridge Bid Portal", "Other Portal")
    assert rows(review(changed, A))[-1][2:4] == ("unchanged", "Other Portal")


def test_wrong_reference_cannot_override_a_different_obligation():
    report = review(T, modify(AMENDMENT, "clause 1.1", "clause 1.2"))
    assert rows(report)[0][2:4] == ("unchanged", "May 10, 2026")
    assert rows(report)[-1][2:4] == ("unresolved", None)
    assert not report.items[-1].reviewable
    assert all(i.status != "replaced" for i in report.items)


def test_missing_target_even_with_explicit_wording_is_flagged():
    result = review(T, modify(AMENDMENT, "clause 1.1", "clause 9.9"))
    assert rows(result)[0][2:4] == ("unresolved", None)


def test_wrong_form_name_cannot_withdraw_by_id_alone():
    result = review(T, modify(AMENDMENT, "Form B", "Form X"))
    assert rows(result)[2][2:4] == ("unresolved", None)
    assert not result.items[2].reviewable


def test_same_id_same_value_without_replacement_is_corroboration():
    result = review(
        T,
        modify(
            AMENDMENT,
            "[A.2] Replaces clause 1.1: Submission deadline: May 17",
            "[1.1] Submission deadline: May 10",
        ),
    )
    assert rows(result)[0][2:4] == ("unchanged", "May 10, 2026")
    assert result.items[0].addendum.page == 2


def test_reject_model_quote_that_is_not_on_cited_page():
    class Fabricator(LocalExtractor):
        def extract(self, source):
            claims = super().extract(source)
            if source.document == "addendum":
                claims[-1] = claims[-1].model_copy(
                    update={
                        "quote": "[A.2] Replaces clause 1.1: Submission deadline: May 28, 2026.",
                        "value": "May 28, 2026",
                    }
                )
            return claims

    with pytest.raises(ValueError, match="Quote absent"):
        review(T, A, extractor=Fabricator())


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ({"page": 1}, "Quote absent"),
        ({"page": 3}, "does not exist"),
        ({"quote": "May 17, 2026"}, "Quote absent"),
        ({"document": "original"}, "does not exist"),
        ({"value": "May 30, 2026"}, "does not agree"),
        ({"reference": "2.1"}, "does not agree"),
        ({"action": "withdraw"}, "does not agree"),
    ],
)
def test_grounding_rejects_real_quote_wrong_page_or_invented_metadata(
    mutation, message
):
    source = read_pdf(A, "addendum")
    candidate = LocalExtractor().extract(source)[-1]
    with pytest.raises(ValueError, match=message):
        verify(source, candidate.model_copy(update=mutation))


def test_missing_claim_is_rejected():
    class Omission(LocalExtractor):
        def extract(self, source):
            return super().extract(source)[:-1]

    with pytest.raises(ValueError, match="every marked clause"):
        grounded(read_pdf(T, "original"), Omission())


@pytest.mark.parametrize(
    ("choice", "value"), [("original", "May 10, 2026"), ("addendum", "May 17, 2026")]
)
def test_manual_review_is_auditable_and_reversible(choice, value):
    decision = Decision(key="1.1", choice=choice, reason="Demo policy")
    output = review(T, C, (decision,))
    assert rows(output)[0][2:4] == ("reviewed", value)
    assert rows(output)[0][4:] == rows(review(T, C))[0][4:]
    assert export(output)[0]["review_reason"] == "Demo policy"
    assert export(output)[0]["review_choice"] == choice
    assert review(T, C).items[0].status == "unresolved"


def test_block_unjustified_duplicate_or_unnecessary_decision():
    d = Decision(key="1.1", choice="addendum", reason="Test")
    for change, decisions in [
        (A, (d,)),
        (C, (d, d)),
        (C, (d.model_copy(update={"reason": " "}),)),
    ]:
        with pytest.raises(ValueError, match="pending conflict"):
            review(T, change, decisions)


def test_csv_reason_is_escaped_for_spreadsheet():
    d = Decision(key="1.1", choice="original", reason="  =2+2")
    assert export(review(T, C, (d,)))[0]["review_reason"] == "'=2+2"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("[2.3]", "[2.2]"),
        ("May 17", "May 41"),
        ("Replaces", "Possibly replaces"),
    ],
)
def test_reject_duplicate_id_bad_date_or_unknown_syntax(before, after):
    with pytest.raises(ValueError):
        review(T, modify(AMENDMENT, before, after))
