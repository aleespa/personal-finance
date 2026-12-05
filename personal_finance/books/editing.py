"""Shared types for hand edits of a Book: a Change and its preview."""
from dataclasses import dataclass

from personal_finance.books.content import BookContent, entry_sort_key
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


def preview(rows: BookRows, change: Change) -> BookContent:
    """The Book's content after the change, in the order `load_content` returns it."""
    closed_accounts = set(change.close.accounts)
    closed_entries = set(change.close.entries)
    closed_tickers = set(change.close.tickers)
    # Added rows have no id yet: they sort after the open rows with the same key.
    kept = [a for i, a in rows.accounts if i not in closed_accounts]
    accounts = sorted(enumerate(kept + list(change.add.accounts)), key=lambda t: (t[1].position, t[0]))
    position = {a.account_uid: a.position for _, a in accounts}
    entries = [(e, i) for i, e in rows.entries if i not in closed_entries]
    entries += [(e, float("inf")) for e in change.add.entries]
    entries.sort(key=lambda t: entry_sort_key(
        position.get(t[0].account_uid, len(position)), t[0].date, t[0].transaction_number, t[1],
    ))
    tickers = {isin: yf for i, isin, yf in rows.tickers if i not in closed_tickers}
    tickers.update(change.add.tickers)
    return BookContent(
        accounts=[a for _, a in accounts], entries=[e for e, _ in entries], tickers=tickers,
        blocks=[b for i, b in rows.blocks if i not in set(change.close.blocks)] + list(change.add.blocks),
        importers=[m for i, m in rows.importers if i not in set(change.close.importers)]
        + list(change.add.importers),
        banks=[b for i, b in rows.banks if i not in set(change.close.banks)] + list(change.add.banks),
    )
