import csv
import json
from io import StringIO

import pymupdf
import pytest
from fastapi.testclient import TestClient

from biddelta.api import app
from biddelta.fixtures import DIRECTORY

client = TestClient(app, base_url="http://127.0.0.1:8765")
tender, addendum, conflict = [
    (DIRECTORY / name).read_bytes()
    for name in ("tender.pdf", "addendum.pdf", "conflict.pdf")
]


def post(route="review", first=tender, second=addendum, **kwargs):
    return client.post(
        "/api/" + route,
        files={"original": ("t.pdf", first), "addendum": ("a.pdf", second)},
        **kwargs,
    )


def test_fixture_and_posted_pdf_pair():
    assert client.get("/api/fixtures/tender.pdf").content == tender
    assert client.get("/api/fixtures/other.pdf").status_code == 404
    response = post()
    assert response.status_code == 200
    assert [r["status"] for r in response.json()["items"]] == [
        "replaced",
        "unchanged",
        "withdrawn",
        "added",
        "unchanged",
    ]


def test_api_recomputes_export_and_decision():
    response = post("checklist.csv", second=conflict)
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert next(csv.DictReader(StringIO(response.text)))["unresolved"] == "yes"
    data = {
        "decisions": json.dumps(
            [{"key": "1.1", "choice": "original", "reason": "Review"}]
        )
    }
    reviewed = post("checklist.csv", second=conflict, data=data)
    assert (
        next(csv.DictReader(StringIO(reviewed.text)))["active_value"] == "May 10, 2026"
    )
    assert post(data=data).status_code == 422
    assert post(data={"decisions": "not valid JSON"}).status_code == 422


@pytest.mark.parametrize(
    "bad", [b"no", b"%PDF-broken", b"%PDF-" + b"x" * 2000000, addendum]
)
def test_reject_non_fixture_or_swapped_files(bad):
    assert post(first=bad).status_code == 422


def test_blank_page_is_not_a_source():
    with pymupdf.open() as blank:
        blank.new_page()
        response = post(second=blank.tobytes())
    assert response.status_code == 422
    assert "Selectable text" in response.json()["detail"]


def test_local_origin_and_host():
    assert post(headers={"Origin": "https://example.invalid"}).status_code == 403
    assert post(headers={"Host": "example.invalid"}).status_code == 400
    assert post(headers={"Origin": "http://127.0.0.1:8765"}).status_code == 200
