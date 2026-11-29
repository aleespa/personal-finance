"""Pure account edits: each returns a Change computed from a Book's open rows."""
from dataclasses import dataclass, replace
from datetime import date
from uuid import UUID, uuid4

from personal_finance.books import coverage
from personal_finance.books.content import AccountRecord, BookContent
from personal_finance.books.editing import Change, EditInvalid, NeedsConfirmation
from personal_finance.books.repository import BookRows, Closures
from personal_finance.schemas import ACCOUNT_TYPES, CURRENCIES

KIND = "account change"
# "Accounts" would replace the Accounts sheet when the Book is turned back into sheets.
RESERVED_IDS = {"Holdings", "total", "Accounts"}


@dataclass(frozen=True)
class AccountInput:
    account_id: str
    bank: str | None
    account_number: str | None
    type: str
    currency: str
    closed: bool
    closed_date: date | None


def add_account(rows: BookRows, data: AccountInput) -> Change:
    _validate(rows, data, None)
    position = max((a.position for _, a in rows.accounts), default=-1) + 1
    record = _record(uuid4(), position, data)
    return Change(KIND, f"Added account {record.account_id}", BookContent([record], [], {}), Closures())


def edit_account(rows: BookRows, account_uid: UUID, data: AccountInput) -> Change:
    row_id, old = _find(rows, account_uid)
    _validate(rows, data, old)
    new = _record(account_uid, old.position, data)
    old = replace(old, status=old.status or "Active")  # a workbook may leave it blank
    if new == old:
        raise EditInvalid([(("body",), "Nothing to save.")])
    if new.account_id != old.account_id:
        summary = f"Edited account {new.account_id} (renamed from {old.account_id})"
    elif new.status != old.status and replace(new, status=old.status, closed_date=old.closed_date) == old:
        verb = "Closed" if new.status == "Closed" else "Reopened"
        summary = f"{verb} account {new.account_id}"
    else:
        summary = f"Edited account {new.account_id}"
    return Change(KIND, summary, BookContent([new], [], {}), Closures(accounts=[row_id]))


def delete_account(rows: BookRows, account_uid: UUID, with_entries: bool) -> Change:
    row_id, old = _find(rows, account_uid)
    for _, importer in rows.importers:
        if importer.account_uid == account_uid or account_uid in (importer.routes or {}).values():
            raise NeedsConfirmation(
                f"Account {old.account_id} is used by importer {importer.name}. Delete the importer first."
            )
    entry_ids = [i for i, e in rows.entries if e.account_uid == account_uid]
    if entry_ids and not with_entries:
        raise NeedsConfirmation(f"Account {old.account_id} has {len(entry_ids)} entries. Delete them too?")
    block_ids = [i for i, b in rows.blocks if b.account_uid == account_uid]
    summary = f"Deleted account {old.account_id}"
    if entry_ids:
        summary += f" and its {len(entry_ids)} entries"
    return Change(KIND, summary, BookContent([], [], {}), Closures(accounts=[row_id], entries=entry_ids, blocks=block_ids))


def reorder_accounts(rows: BookRows, account_uids: list[UUID]) -> Change:
    current = {a.account_uid for _, a in rows.accounts}
    if len(account_uids) != len(set(account_uids)) or set(account_uids) != current:
        raise EditInvalid([(("body", "account_uids"), "The order must list every account once.")])
    ordered = sorted(rows.accounts, key=lambda t: (t[1].position, t[0]))
    if account_uids == [a.account_uid for _, a in ordered]:
        raise EditInvalid([(("body",), "Nothing to save.")])
    new_position = {uid: n for n, uid in enumerate(account_uids)}
    moved = [(i, a) for i, a in rows.accounts if a.position != new_position[a.account_uid]]
    if not moved:
        raise EditInvalid([(("body",), "Nothing to save.")])
    added = [replace(a, position=new_position[a.account_uid]) for _, a in moved]
    return Change(
        KIND, "Reordered accounts", BookContent(added, [], {}), Closures(accounts=[i for i, _ in moved]),
    )


def _find(rows: BookRows, account_uid: UUID) -> tuple[int, AccountRecord]:
    for row_id, account in rows.accounts:
        if account.account_uid == account_uid:
            return row_id, account
    raise EditInvalid([(("path", "account_uid"), "Unknown account.")])


def _record(uid: UUID, position: int, data: AccountInput) -> AccountRecord:
    return AccountRecord(
        account_uid=uid, account_id=data.account_id.strip(), bank=data.bank,
        account_number=data.account_number, type=data.type, currency=data.currency,
        status="Closed" if data.closed else "Active", closed_date=data.closed_date, position=position,
    )


def _validate(rows: BookRows, data: AccountInput, own: AccountRecord | None) -> None:
    problems: list[tuple[tuple[str | int, ...], str]] = []
    account_id = data.account_id.strip()
    taken = {a.account_id for _, a in rows.accounts if own is None or a.account_uid != own.account_uid}
    if not account_id:
        problems.append((("body", "account_id"), "Account id is required."))
    elif account_id in RESERVED_IDS:
        problems.append((("body", "account_id"), f"'{account_id}' is a reserved name."))
    elif account_id in taken:
        problems.append((("body", "account_id"), f"Account id '{account_id}' is already used."))
    if data.type not in ACCOUNT_TYPES:
        problems.append((("body", "type"), f"Type must be one of {', '.join(ACCOUNT_TYPES)}."))
    elif own is not None and own.type == "Investment" and data.type != "Investment" and any(
        e.trade is not None for _, e in rows.entries if e.account_uid == own.account_uid
    ):
        problems.append((("body", "type"), "This account has trades; it must stay an Investment account."))
    if data.currency not in CURRENCIES:
        problems.append((("body", "currency"), f"Currency must be one of {', '.join(CURRENCIES)}."))
    if data.closed_date is not None:
        if not data.closed:
            problems.append((("body", "closed_date"), "A closed date needs the account to be closed."))
        elif own is not None:
            last = max((e.date.date() for _, e in rows.entries if e.account_uid == own.account_uid), default=None)
            if last is not None and data.closed_date < last:
                problems.append((("body", "closed_date"), f"Closed date is before the last entry ({last:%d/%m/%Y})."))
            through = coverage.covered_through(coverage.account_blocks((b for _, b in rows.blocks), own.account_uid))
            # Checked only when the date changes, so other edits of an existing account still save.
            if through is not None and data.closed_date != own.closed_date and data.closed_date > through:
                problems.append((
                    ("body", "closed_date"),
                    f"Closed date can't be after the account's coverage ({through:%d/%m/%Y}).",
                ))
    if problems:
        raise EditInvalid(problems)
