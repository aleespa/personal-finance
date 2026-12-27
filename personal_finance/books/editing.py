"""Shared types for hand edits of a Book: a Change and its preview."""
from dataclasses import dataclass, replace
from uuid import UUID

from personal_finance.books.content import AccountRecord, BookContent, entry_sort_key
from personal_finance.books.repository import BookRows, Closures


@dataclass(frozen=True)
class Change:
    kind: str
    summary: str
    add: BookContent
    close: Closures


class EditInvalid(ValueError):
    def __init__(self, problems: list[tuple[tuple[str | int, ...], str]]):
        self.problems = problems
        super().__init__("; ".join(msg for _, msg in problems))


class NeedsConfirmation(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def find_account(rows: BookRows, account_uid: UUID) -> tuple[int, AccountRecord]:
    """The account's row id and record."""
    for row_id, account in rows.accounts:
        if account.account_uid == account_uid:
            return row_id, account
    raise EditInvalid([(("path", "account_uid"), "Unknown account.")])


def _kept(rows: list[tuple], closed: list[int]) -> list[tuple]:
    """The rows (row id first) a change leaves open."""
    ids = set(closed)
    return [row for row in rows if row[0] not in ids]


def finalize_banks(rows: BookRows, change: Change) -> Change:
    """The change, also closing every bank no account uses after it (a bank the change itself
    added for nobody is dropped instead)."""
    accounts = [a for _, a in _kept(rows.accounts, change.close.accounts)] + change.add.accounts
    used = {a.bank_uid for a in accounts}
    added = [b for b in change.add.banks if b.bank_uid in used]
    closed = list(change.close.banks)
    closed += [i for i, b in _kept(rows.banks, closed) if b.bank_uid not in used]
    return replace(change, add=replace(change.add, banks=added), close=replace(change.close, banks=closed))


def preview(rows: BookRows, change: Change) -> BookContent:
    """The Book's content after the change, in the order `load_content` returns it."""
    add, close = change.add, change.close

    def merged(open_rows, closed, added) -> list:
        return [record for _, record in _kept(open_rows, closed)] + list(added)

    # Added rows have no id yet: they sort after the open rows with the same key.
    accounts = sorted(merged(rows.accounts, close.accounts, add.accounts), key=lambda a: a.position)
    position = {a.account_uid: a.position for a in accounts}
    entries = [(e, i) for i, e in _kept(rows.entries, close.entries)]
    entries += [(e, float("inf")) for e in add.entries]
    entries.sort(key=lambda t: entry_sort_key(
        position.get(t[0].account_uid, len(position)), t[0].date, t[0].transaction_number, t[1],
    ))
    tickers = {isin: yf for _, isin, yf in _kept(rows.tickers, close.tickers)}
    tickers.update(add.tickers)
    return BookContent(
        accounts=accounts, entries=[e for e, _ in entries], tickers=tickers,
        blocks=merged(rows.blocks, close.blocks, add.blocks),
        importers=merged(rows.importers, close.importers, add.importers),
        banks=merged(rows.banks, close.banks, add.banks),
    )
