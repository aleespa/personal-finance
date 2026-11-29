"""Coverage edits for an account: pure functions returning a Change."""
from datetime import date, timedelta
from uuid import UUID

from personal_finance.books import coverage
from personal_finance.books.content import AccountRecord, BlockRecord, BookContent
from personal_finance.books.editing import Change, EditInvalid, NeedsConfirmation
from personal_finance.books.repository import BookRows, Closures

KIND = "coverage"


def declare_coverage(rows: BookRows, account_uid: UUID, start: date, end: date, confirm: bool) -> Change:
    account = _account(rows, account_uid)
    if start > end:
        raise EditInvalid([(("body", "end"), "End must be on or after start.")])
    add, close = coverage.place_block(rows, account_uid, start, end)
    entry_ids = [
        i for i, e in rows.entries if e.account_uid == account_uid and start <= e.date.date() <= end
    ]
    if (entry_ids or close) and not confirm:
        overlapped = [b for i, b in rows.blocks if i in set(close)]
        raise NeedsConfirmation(overlap_message(account, start, end, overlapped, len(entry_ids)))
    summary = f"Declared coverage for {account.account_id}: {start:%d %b %Y} to {end:%d %b %Y}"
    if entry_ids:
        summary += f", {entries_text(len(entry_ids))} removed"
    return Change(KIND, summary, BookContent([], [], {}, add), Closures(entries=entry_ids, blocks=close))


def confirm_assumed(rows: BookRows, account_uid: UUID) -> Change:
    """Mark the account's assumed blocks as confirmed: same ranges and vintage, entries untouched."""
    account = _account(rows, account_uid)
    assumed = [(i, b) for i, b in rows.blocks if b.account_uid == account_uid and b.assumed]
    if not assumed:
        raise EditInvalid([(("body",), "Nothing to save.")])
    add = [BlockRecord(b.account_uid, b.start, b.end, False, origin=b.origin) for _, b in assumed]
    return Change(
        KIND, f"Confirmed coverage for {account.account_id}", BookContent([], [], {}, add),
        Closures(blocks=[i for i, _ in assumed]),
    )


def _account(rows: BookRows, account_uid: UUID) -> AccountRecord:
    account = next((a for _, a in rows.accounts if a.account_uid == account_uid), None)
    if account is None:
        raise EditInvalid([(("path", "account_uid"), "Unknown account.")])
    return account


def entries_text(n: int) -> str:
    return "1 entry" if n == 1 else f"{n} entries"


def overlap_message(
    account: AccountRecord, start: date, end: date, overlapped: list[BlockRecord], entries: int,
) -> str:
    declaring = f"{start:%d/%m/%Y} to {end:%d/%m/%Y}"
    if not overlapped:
        return f"{account.account_id}: declaring {declaring} replaces {entries_text(entries)}."
    # The dates already covered: each overlapped block clipped to [start, end], contiguous ones merged.
    ranges: list[list[date]] = []
    for b in sorted(overlapped, key=lambda b: b.start):
        lo, hi = max(b.start, start), min(b.end, end)
        if ranges and lo <= ranges[-1][1] + timedelta(days=1):
            ranges[-1][1] = max(ranges[-1][1], hi)
        else:
            ranges.append([lo, hi])
    named = ", ".join(f"{lo:%d/%m/%Y} to {hi:%d/%m/%Y}" for lo, hi in ranges)
    stamps = sorted({b.vintage for b in overlapped if b.vintage is not None})
    added = [f"{v:%d/%m/%Y}" for v in stamps]
    if any(b.vintage is None for b in overlapped):
        added.append("unknown")
    verb = "is" if len(ranges) == 1 else "are"
    replaces = "that coverage" + (f" and {entries_text(entries)}" if entries else "")
    return (
        f"{account.account_id}: {named} {verb} already covered (added {', '.join(added)})."
        f" Declaring {declaring} replaces {replaces}."
    )
