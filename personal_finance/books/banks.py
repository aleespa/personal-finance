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


def banks_from_accounts(account_rows: list[dict], update_seqs: list[int]) -> tuple[list[dict], list[dict]]:
    """Bank rows for account rows that store the bank as text (before migration 0004).

    One bank per distinct trimmed name, in order of first appearance (lowest `valid_from`, then
    `position`), with default colours; it is valid from the first of its account rows and open
    while any of them is. A Holdings row starts at the first update. Returns the bank rows and the
    account rows with `bank_uid` in place of `bank`.

    A name that is now reserved ("Holdings", "No bank", any case) becomes "<name> (bank)",
    numbered if taken.

    Frozen: migration 0004 and the backup upgrade from 0003 both use it, so changing it changes
    what they produce.
    """
    names: dict[str, list[dict]] = {}
    for row in sorted(account_rows, key=lambda r: (r["valid_from"], r["position"])):
        name = (row.get("bank") or "").strip()
        if name:
            names.setdefault(name, []).append(row)

    # Before 0004 any text was accepted, so a bank may carry a now-reserved name: it becomes
    # "<name> (bank)", numbered if that is taken too.
    renamed: dict[str, str] = {}
    taken = {bank_key(n) for n in names if bank_key(n) not in _RESERVED}
    for name in names:
        if bank_key(name) in _RESERVED:
            new, n = f"{name} (bank)", 2
            while bank_key(new) in taken:
                new, n = f"{name} (bank) {n}", n + 1
            taken.add(bank_key(new))
            renamed[name] = new

    banks: list[dict] = []
    records: list[BankRecord] = []
    uid_of: dict[str, UUID] = {}
    for name, rows in names.items():
        uid = uuid4()
        color = default_color(records)
        records.append(BankRecord(uid, name, color))
        uid_of[name] = uid
        ends = [r["valid_to"] for r in rows]
        banks.append({
            "bank_uid": uid, "name": renamed.get(name, name), "color": color, "holdings": False,
            "valid_from": min(r["valid_from"] for r in rows),
            "valid_to": None if None in ends else max(ends),
        })
    if update_seqs:
        banks.append({
            "bank_uid": uuid4(), "name": HOLDINGS_NAME, "color": HOLDINGS_COLOR, "holdings": True,
            "valid_from": min(update_seqs), "valid_to": None,
        })

    accounts = []
    for row in account_rows:
        row = dict(row)
        name = (row.pop("bank", None) or "").strip()
        row["bank_uid"] = uid_of.get(name)
        accounts.append(row)
    return banks, accounts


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
