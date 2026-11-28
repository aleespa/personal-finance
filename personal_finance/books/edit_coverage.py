"""Declaring coverage for an account: a pure edit returning a Change."""
from datetime import date
from uuid import UUID

from personal_finance.books import coverage
from personal_finance.books.content import BookContent
from personal_finance.books.editing import Change, EditInvalid, NeedsConfirmation
from personal_finance.books.repository import BookRows, Closures

KIND = "coverage"


def declare_coverage(rows: BookRows, account_uid: UUID, start: date, end: date, confirm: bool) -> Change:
    account = next((a for _, a in rows.accounts if a.account_uid == account_uid), None)
    if account is None:
        raise EditInvalid([(("path", "account_uid"), "Unknown account.")])
    if start > end:
        raise EditInvalid([(("body", "end"), "End must be on or after start.")])
    add, close = coverage.place_block(rows, account_uid, start, end)
    entry_ids = [
        i for i, e in rows.entries if e.account_uid == account_uid and start <= e.date.date() <= end
    ]
    if (entry_ids or close) and not confirm:
        overlapped = [b for i, b in rows.blocks if i in set(close)]
        stamps = sorted({b.vintage for b in overlapped if b.vintage is not None})
        names = [f"{v:%d/%m/%Y}" for v in stamps]
        if any(b.vintage is None for b in overlapped):
            names.append("unknown")
        raise NeedsConfirmation(
            f"{account.account_id}: {start:%d/%m/%Y} to {end:%d/%m/%Y} is already covered "
            f"(added {', '.join(names)}). Declaring it replaces {len(entry_ids)} entries."
        )
    summary = f"Declared coverage for {account.account_id}: {start:%d %b %Y} to {end:%d %b %Y}"
    if entry_ids:
        summary += f", {len(entry_ids)} entries removed"
    return Change(KIND, summary, BookContent([], [], {}, add), Closures(entries=entry_ids, blocks=close))
