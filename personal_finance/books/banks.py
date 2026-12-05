"""Pure bank rules: names, colours, and bank rows built from bank names (migration, old backups)."""
import re
from collections.abc import Iterable
from uuid import UUID, uuid4

from personal_finance.books.content import BankRecord
from personal_finance.figures.colors import CATEGORICAL

HOLDINGS_NAME = "Holdings"
HOLDINGS_COLOR = "#b8860b"
NO_BANK = "No bank"
_RESERVED = {HOLDINGS_NAME.casefold(), NO_BANK.casefold()}
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def bank_key(name: str) -> str:
    """Bank names are compared ignoring case and surrounding spaces."""
    return name.strip().casefold()


def check_name(name: str, banks: Iterable[BankRecord], own_uid: UUID | None) -> str | None:
    """The problem with a bank name, or None. `banks` are the open banks; `own_uid` is the bank renamed."""
    stripped = name.strip()
    if not stripped:
        return "Bank name is required."
    if bank_key(stripped) in _RESERVED:
        return f"'{stripped}' is a reserved name."
    for bank in banks:
        if not bank.holdings and bank.bank_uid != own_uid and bank_key(bank.name) == bank_key(stripped):
            return f"There is already a bank called {bank.name}."
    return None


def check_color(color: str) -> str | None:
    return None if _COLOR.fullmatch(color) else "Colour must look like #1a2b3c."


def default_color(banks: Iterable[BankRecord]) -> str:
    """The first palette colour no bank uses; past eight banks, the palette cycles."""
    own = [b for b in banks if not b.holdings]
    used = {b.color.lower() for b in own}
    for color in CATEGORICAL:
        if color not in used:
            return color
    return CATEGORICAL[len(own) % len(CATEGORICAL)]


def finalize_banks(rows, change):
    """Apply the bank invariants every write keeps.

    Adds the Holdings row when the Book has none, and closes every bank no account uses after
    the change (dropping instead a row the change itself added for that bank).
    `rows` is a `BookRows`, `change` an `editing.Change`; returns a `Change`.
    """
    from dataclasses import replace

    from personal_finance.books.editing import preview

    added = list(change.add.banks)
    closed = list(change.close.banks)
    if not any(b.holdings for row_id, b in rows.banks if row_id not in closed) and not any(b.holdings for b in added):
        added.append(BankRecord(uuid4(), HOLDINGS_NAME, HOLDINGS_COLOR, holdings=True))

    used = {a.bank_uid for a in preview(rows, change).accounts if a.bank_uid is not None}
    added = [b for b in added if b.holdings or b.bank_uid in used]
    for row_id, bank in rows.banks:
        if not bank.holdings and bank.bank_uid not in used and row_id not in closed:
            closed.append(row_id)

    if added == list(change.add.banks) and closed == list(change.close.banks):
        return change
    return replace(change, add=replace(change.add, banks=added), close=replace(change.close, banks=closed))
