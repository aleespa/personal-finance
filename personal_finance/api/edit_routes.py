from datetime import date
from typing import Callable, Optional
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from personal_finance.api.books_routes import _repo, _update_info
from personal_finance.api.edit_models import (
    AccountBody, AccountListItem, AccountOut, AccountsOut, EntriesBody, EntriesOut, OrderBody,
    TickerOut, TickersBody, TickersOut, entry_out,
)
from personal_finance.api.models import UpdateInfo
from personal_finance.books.edit_accounts import (
    AccountInput, add_account, delete_account, edit_account, reorder_accounts,
)
from personal_finance.books.edit_entries import EntryInput, TradeInput, set_entries, set_tickers
from personal_finance.books.editing import Change, EditInvalid, preview
from personal_finance.books.repository import BookRows, StaleUpdate
from personal_finance.books.version import build_version

# Every write is one update, saved only if the dashboard can still build the result.
router = APIRouter()


def _save(
    request: Request, book_id: UUID, base_update: Optional[int], compute: Callable[[BookRows], Change],
    nest: bool = False,
) -> JSONResponse | UpdateInfo:
    repo = _repo(request)
    rows = repo.load_rows(book_id)
    if rows.seq != base_update:
        raise StaleUpdate(f"Latest update is {rows.seq}, expected {base_update}")
    try:
        change = compute(rows)
    except EditInvalid as error:
        if not nest:
            raise
        raise EditInvalid([
            (("body", "account") + loc[1:] if loc[0] == "body" and len(loc) > 1 else loc, msg)
            for loc, msg in error.problems
        ])
    content = preview(rows, change)
    if content.entries:
        try:
            build_version(content, date.today(), book_id, 0)
        except ValueError as error:
            return JSONResponse({"detail": [{"loc": ["body"], "msg": str(error)}]}, status_code=422)
    update = repo.apply_update(
        book_id, change.kind, change.summary, change.add, change.close, expected_latest=base_update,
    )
    request.app.state.versions.forget(book_id)
    return _update_info(update, update.seq)


def _account_input(body: AccountBody) -> AccountInput:
    return AccountInput(**body.account.model_dump())


@router.get("/books/{book_id}/accounts")
def list_accounts(request: Request, book_id: UUID) -> AccountsOut:
    rows = _repo(request).load_rows(book_id)
    counts: dict[UUID, int] = {}
    for _, entry in rows.entries:
        counts[entry.account_uid] = counts.get(entry.account_uid, 0) + 1
    ordered = sorted(rows.accounts, key=lambda t: (t[1].position, t[0]))
    return AccountsOut(
        base_update=rows.seq,
        accounts=[
            AccountListItem(**AccountOut.of(a).model_dump(), entries=counts.get(a.account_uid, 0))
            for _, a in ordered
        ],
    )


@router.post("/books/{book_id}/accounts", status_code=201)
def create_account(request: Request, book_id: UUID, body: AccountBody) -> UpdateInfo:
    return _save(request, book_id, body.base_update, lambda rows: add_account(rows, _account_input(body)), nest=True)


@router.put("/books/{book_id}/accounts/order", status_code=201)
def order_accounts(request: Request, book_id: UUID, body: OrderBody) -> UpdateInfo:
    return _save(request, book_id, body.base_update, lambda rows: reorder_accounts(rows, body.account_uids))


@router.patch("/books/{book_id}/accounts/{account_uid}", status_code=201)
def update_account(request: Request, book_id: UUID, account_uid: UUID, body: AccountBody) -> UpdateInfo:
    return _save(
        request, book_id, body.base_update, lambda rows: edit_account(rows, account_uid, _account_input(body)),
        nest=True,
    )


@router.delete("/books/{book_id}/accounts/{account_uid}", status_code=201)
def remove_account(
    request: Request, book_id: UUID, account_uid: UUID, base_update: Optional[int], with_entries: bool = False,
) -> UpdateInfo:
    return _save(request, book_id, base_update, lambda rows: delete_account(rows, account_uid, with_entries))


@router.get("/books/{book_id}/accounts/{account_uid}/entries")
def get_entries(request: Request, book_id: UUID, account_uid: UUID) -> EntriesOut:
    rows = _repo(request).load_rows(book_id)
    account = next((a for _, a in rows.accounts if a.account_uid == account_uid), None)
    if account is None:
        raise EditInvalid([(("path", "account_uid"), "Unknown account.")])
    entries, previous = [], None
    for row_id, entry in rows.entries:
        if entry.account_uid != account_uid:
            continue
        entries.append(entry_out(row_id, entry, previous))
        previous = entry.balance
    return EntriesOut(
        base_update=rows.seq, account=AccountOut.of(account), entries=entries,
        tickers={isin: yf for _, isin, yf in rows.tickers},
    )


@router.put("/books/{book_id}/accounts/{account_uid}/entries", status_code=201)
def put_entries(request: Request, book_id: UUID, account_uid: UUID, body: EntriesBody) -> UpdateInfo:
    items = [
        EntryInput(
            id=e.id, date=e.date, balance=e.balance, description=e.description,
            trade=None if e.trade is None else TradeInput(**e.trade.model_dump()),
        )
        for e in body.entries
    ]
    return _save(
        request, book_id, body.base_update, lambda rows: set_entries(rows, account_uid, items, body.new_tickers),
    )


@router.get("/books/{book_id}/tickers")
def get_tickers(request: Request, book_id: UUID) -> TickersOut:
    rows = _repo(request).load_rows(book_id)
    yf = {isin: name for _, isin, name in rows.tickers}
    names: dict[str, str] = {}
    shares: dict[str, float] = {}
    for _, entry in rows.entries:
        if entry.trade is not None:
            names[entry.trade.isin] = entry.trade.name
            shares[entry.trade.isin] = shares.get(entry.trade.isin, 0.0) + entry.trade.shares
    tickers = [
        TickerOut(isin=isin, name=names.get(isin), yf_name=yf.get(isin), held=shares.get(isin, 0.0) > 0)
        for isin in set(yf) | set(names)
    ]
    tickers.sort(key=lambda t: (t.name or "", t.isin))
    return TickersOut(base_update=rows.seq, tickers=tickers)


@router.put("/books/{book_id}/tickers", status_code=201)
def put_tickers(request: Request, book_id: UUID, body: TickersBody) -> UpdateInfo:
    return _save(request, book_id, body.base_update, lambda rows: set_tickers(rows, body.tickers))
