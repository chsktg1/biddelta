"""Reconcile verified evidence. No chronological ranking or fuzzy references."""

import csv
from io import StringIO

from .extract import Extractor, LocalExtractor, grounded, read_pdf
from .fixtures import NUMBER, TITLE
from .models import Decision, Item, Passage, Review


def reconcile(originals: list[Passage], changes: list[Passage]) -> list[Item]:
    base = {c.identifier: c for c in originals}
    if any(
        sum(c.obligation == field for c in originals) != 1
        for field in ("deadline", "channel")
    ):
        raise ValueError("Expected one original deadline and one original channel.")
    if not any(c.obligation == "form" for c in originals):
        raise ValueError("Expected an original required form.")
    items = {
        key: Item(
            key=key,
            obligation=old.obligation,
            active=old.value,
            original=old,
            addendum=None,
            status="unchanged",
            explanation="The addendum does not change this clause.",
        )
        for key, old in base.items()
    }
    touched = set()
    for change in changes:
        key = change.reference or change.identifier
        old = base.get(key)
        # A new ID alone cannot update a singleton. Surface both values as one
        # conflict rather than publishing a second, apparently active deadline.
        unlinked = old is None and change.obligation in {"deadline", "channel"}
        if unlinked:
            old = next(c for c in originals if c.obligation == change.obligation)
            key = old.identifier
        if change.reference and change.identifier in base and change.identifier != key:
            raise ValueError(
                "Identifier and cross-reference point to different clauses."
            )
        if key in touched:
            raise ValueError("Multiple amendments to one clause are outside this demo.")
        touched.add(key)

        def result(
            status,
            active,
            message,
            reviewable=False,
            *,
            key=key,
            old=old,
            change=change,
        ):
            return Item(
                key=key,
                obligation=old.obligation if old else change.obligation,
                active=active,
                original=old,
                addendum=change,
                status=status,
                explanation=message,
                reviewable=reviewable,
            )

        if unlinked:
            item = result(
                "unresolved",
                None,
                "The new value has no matching identifier or "
                "reference. No value was selected.",
                True,
            )
        elif old is None:
            if change.action == "add" and not any(
                row.obligation == "form" and row.active == change.value
                for row in items.values()
            ):
                item = result(
                    "added",
                    change.value,
                    "The addendum explicitly requires a new form.",
                )
            else:
                item = result(
                    "unresolved",
                    None,
                    "No original clause matches this instruction. "
                    "The existing checklist has not been changed.",
                )
        elif old.obligation != change.obligation:
            item = result(
                "unresolved",
                None,
                "The reference points to a different obligation. "
                "Neither instruction can supersede the other.",
            )
        elif change.action == "withdraw" and old.value == change.value:
            item = result(
                "withdrawn",
                None,
                "The same clause and form are explicitly withdrawn. "
                "This form is not in the active CSV.",
            )
        elif change.action == "replace":
            item = result(
                "replaced",
                change.value,
                f"The addendum explicitly replaces clause {key} "
                "and addresses the same obligation.",
            )
        elif change.action == "state" and old.value == change.value:
            item = result(
                "unchanged", old.value, "Both documents state the same requirement."
            )
        elif change.action == "state":
            item = result(
                "unresolved",
                None,
                f"Clause {key} has two values. The addendum does not "
                "say it replaces the original. No value was selected.",
                True,
            )
        else:
            item = result(
                "unresolved",
                None,
                "The form or change instruction does not match the "
                "original clause. No value was selected.",
            )
        items[key] = item
    rank = {"deadline": 0, "form": 1, "channel": 2}
    return sorted(items.values(), key=lambda i: (rank[i.obligation], i.key))


def review(
    original: bytes,
    addendum: bytes,
    decisions: tuple[Decision, ...] = (),
    *,
    extractor: Extractor | None = None,
) -> Review:
    extractor = extractor or LocalExtractor()
    first = read_pdf(original, "original")
    second = read_pdf(addendum, "addendum")
    base = grounded(first, extractor)
    updates = grounded(second, extractor)
    excluded = [c for c in base + updates if c.obligation == "clarification"]
    rows = reconcile(
        [c for c in base if c.obligation != "clarification"],
        [c for c in updates if c.obligation != "clarification"],
    )
    for decision in decisions:
        index = next((i for i, row in enumerate(rows) if row.key == decision.key), None)
        if index is None or not rows[index].reviewable or not decision.reason.strip():
            raise ValueError(
                "Choose a pending conflict and give a reason for the decision."
            )
        row = rows[index]
        chosen = row.original if decision.choice == "original" else row.addendum
        rows[index] = row.model_copy(
            update={
                "status": "reviewed",
                "active": chosen.value,
                "decision": decision,
                "reviewable": False,
                "explanation": "A reviewer selected the "
                + decision.choice
                + " value. The documents still conflict.",
            }
        )
    return Review(
        title=TITLE,
        number=NUMBER,
        pages={"original": len(first.pages), "addendum": len(second.pages)},
        items=rows,
        excluded=excluded,
    )


def csv_bytes(report: Review) -> bytes:
    out = StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(
        [
            "clause",
            "field",
            "active_value",
            "status",
            "unresolved",
            "original_value",
            "original_page",
            "original_quote",
            "addendum_value",
            "addendum_page",
            "addendum_quote",
            "review_choice",
            "review_reason",
        ]
    )
    for row in report.items:
        if row.status == "withdrawn":
            continue
        decision = row.decision
        reason = decision.reason.strip() if decision else ""
        if reason.startswith(("=", "+", "-", "@")):
            reason = "'" + reason
        evidence = []
        for c in (row.original, row.addendum):
            evidence.extend((c.value, c.page, c.quote) if c else ("", "", ""))
        writer.writerow(
            [
                row.key,
                row.obligation,
                row.active,
                row.status,
                "yes" if row.status == "unresolved" else "no",
                *evidence,
                decision.choice if decision else "",
                reason,
            ]
        )
    return out.getvalue().encode("utf-8")
