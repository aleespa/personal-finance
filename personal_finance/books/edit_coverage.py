"""Coverage edits for an account: pure functions returning a Change."""
from dataclasses import replace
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


def remove_coverage(rows: BookRows, account_uid: UUID, start: date, confirm: bool) -> Change:
    """Remove the account's block starting on `start` and every later block, with their entries.

    Removal is by whole blocks, so coverage ends earlier and no gap is made. A closed account whose
    closed date is after the remaining coverage is reopened, since its coverage no longer reaches
    the closure.
    """
    account = _account(rows, account_uid)
    blocks = [(i, b) for i, b in rows.blocks if b.account_uid == account_uid]
    if not any(b.start == start for _, b in blocks):
        raise EditInvalid([
            (("body", "start"), f"No coverage block of {account.account_id} starts on {start:%d/%m/%Y}."),
        ])
    removed = [(i, b) for i, b in blocks if b.start >= start]
    entry_ids = [i for i, e in rows.entries if e.account_uid == account_uid and e.date.date() >= start]
    through = max(b.end for _, b in removed)
    all_gone = len(removed) == len(blocks)
    # A closed account must be covered to its closed date; reopen it when what remains ends earlier.
    remaining_through = max((b.end for _, b in blocks if b.start < start), default=None)
    reopen = account.closed_date is not None and (
        remaining_through is None or account.closed_date > remaining_through
    )
    if not confirm:
        message = (
            f"{account.account_id}: removing coverage from {start:%d/%m/%Y} removes"
            f" {blocks_text(len(removed))} ({start:%d/%m/%Y} to {through:%d/%m/%Y})"
            f" and {entries_text(len(entry_ids))}."
        )
        if all_gone:
            message += (
                f" This removes all of {account.account_id}'s coverage,"
                " so it will no longer appear on the dashboard."
            )
        if reopen:
            message += f" It also reopens the account, closed on {account.closed_date:%d/%m/%Y}."
        raise NeedsConfirmation(message)
    summary = (
        f"Removed coverage for {account.account_id} from {start:%d %b %Y}:"
        f" {blocks_text(len(removed))}, {entries_text(len(entry_ids))} removed"
    )
    accounts: list[AccountRecord] = []
    account_ids: list[int] = []
    if reopen:
        summary += ", account reopened"
        accounts = [replace(account, closed_date=None, status="Active")]
        account_ids = [i for i, a in rows.accounts if a.account_uid == account_uid]
    return Change(
        KIND, summary, BookContent(accounts, [], {}, []),
        Closures(accounts=account_ids, entries=entry_ids, blocks=[i for i, _ in removed]),
    )


def blocks_text(n: int) -> str:
    return "1 block" if n == 1 else f"{n} blocks"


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
