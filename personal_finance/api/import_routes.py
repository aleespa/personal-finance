import json
import math
from datetime import date, datetime
from typing import Annotated, Literal, Optional
from uuid import UUID

import pandas as pd
from fastapi import APIRouter, Depends, Form, Request, UploadFile
from pydantic import BaseModel

from personal_finance.api.books_routes import _repo
from personal_finance.api.edit_models import TradeOut
from personal_finance.api.edit_routes import _save
from personal_finance.api.models import UpdateInfo
from personal_finance.api.security import require_importers
from personal_finance.books.content import EntryRecord
from personal_finance.books.edit_importers import (
    ImporterInput, _find, add_importer, delete_importer, edit_importer,
)
from personal_finance.books.editing import EditInvalid, NeedsConfirmation
from personal_finance.books.import_rows import ImportProblems, split_output
from personal_finance.books.imports import ImportPlan, output_problems, plan_import
from personal_finance.books.repository import BookRows, StaleUpdate
from personal_finance.imports.prompt import build_prompt
from personal_finance.imports.run import ScriptFailed, run_script

router = APIRouter()
_RUNS_SCRIPTS = [Depends(require_importers)]
TRY_ROWS = 50
PREVIEW_ROWS = 200


class ImporterBody(BaseModel):
    base_update: Optional[int]
    name: str
    source: str
    account_uid: Optional[UUID] = None
    routes: Optional[dict[str, UUID]] = None


class ImporterOut(BaseModel):
    importer_uid: UUID
    name: str
    source: str
    account_uid: Optional[UUID]
    routes: Optional[dict[str, UUID]]


class ImportersOut(BaseModel):
    base_update: Optional[int]
    importers: list[ImporterOut]


class ImportRowOut(BaseModel):
    date: str
    description: Optional[str]
    amount: Optional[float]
    balance: Optional[float]
    external_id: Optional[str]
    trade: Optional[TradeOut]


class AccountPreviewOut(BaseModel):
    account_uid: UUID
    account_id: str
    rows: list[ImportRowOut]
    row_count: int
    replaced: int
    overlap_message: Optional[str]
    opening_balance: Optional[float]
    needs_opening_balance: bool
    closing_balance: float
    next_entry_balance: Optional[float]


class PreviewOut(BaseModel):
    start: Optional[date]
    end: Optional[date]
    accounts: list[AccountPreviewOut]
    missing_tickers: list[str]
    errors: list[str]
    overlaps: bool


class TryOut(BaseModel):
    columns: list[str]
    rows: list[dict]
    row_count: int
    error: Optional[dict]
    unmapped_values: list[str]
    problems: list[str]  # what an import would refuse about the rows


class PromptOut(BaseModel):
    prompt: str


def _number(value) -> Optional[float]:
    return None if value is None or math.isnan(value) else float(value)


def _row_out(entry: EntryRecord) -> ImportRowOut:
    return ImportRowOut(
        date=entry.date.isoformat(), description=entry.description, amount=_number(entry.amount),
        balance=_number(entry.balance), external_id=entry.external_id,
        trade=TradeOut.of(entry.trade),
    )


def _json_value(value):
    if isinstance(value, (pd.Timestamp, datetime)):
        return None if pd.isna(value) else value.isoformat()
    if value is None:
        return None
    if hasattr(value, "item") and getattr(value, "ndim", None) == 0:
        value = value.item()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (str, bool, int)):
        return value
    return str(value)


@router.get("/books/{book_id}/importers")
def list_importers(request: Request, book_id: UUID) -> ImportersOut:
    rows = _repo(request).load_rows(book_id)
    items = sorted((i for _, i in rows.importers), key=lambda i: (i.name.lower(), i.importer_uid))
    return ImportersOut(base_update=rows.seq, importers=[
        ImporterOut(importer_uid=i.importer_uid, name=i.name, source=i.source, account_uid=i.account_uid,
                    routes=i.routes) for i in items
    ])


@router.get("/books/{book_id}/importers/prompt")
def importer_prompt(
    book_id: UUID, content: Literal["cash", "investment", "both"] = "cash", routed: bool = False,
) -> PromptOut:
    """A prompt for an AI assistant to write an importer, sent with a bank file. Has no Book data."""
    return PromptOut(prompt=build_prompt(content, routed))


def _input(body: ImporterBody) -> ImporterInput:
    return ImporterInput(body.name, body.source, body.account_uid, body.routes)


@router.post("/books/{book_id}/importers", status_code=201, dependencies=_RUNS_SCRIPTS)
def create_importer(request: Request, book_id: UUID, body: ImporterBody) -> UpdateInfo:
    return _save(request, book_id, body.base_update, lambda rows: add_importer(rows, _input(body)))


@router.patch("/books/{book_id}/importers/{importer_uid}", status_code=201, dependencies=_RUNS_SCRIPTS)
def update_importer(request: Request, book_id: UUID, importer_uid: UUID, body: ImporterBody) -> UpdateInfo:
    return _save(
        request, book_id, body.base_update, lambda rows: edit_importer(rows, importer_uid, _input(body)),
    )


@router.delete("/books/{book_id}/importers/{importer_uid}", status_code=201)
def remove_importer(request: Request, book_id: UUID, importer_uid: UUID, base_update: Optional[int]) -> UpdateInfo:
    return _save(request, book_id, base_update, lambda rows: delete_importer(rows, importer_uid))


@router.post("/books/{book_id}/importers/try", dependencies=_RUNS_SCRIPTS)
def try_importer(
    request: Request, book_id: UUID, source: Annotated[str, Form()], file: UploadFile,
    routes: Annotated[Optional[str], Form()] = None, account_uid: Annotated[Optional[UUID], Form()] = None,
) -> TryOut:
    book = _repo(request).load_rows(book_id)
    targets = None if routes is None else _routes_field(routes)
    data = file.file.read()
    try:
        frame = run_script(source, file.filename or "file", data)
    except ScriptFailed as error:
        return TryOut(columns=[], rows=[], row_count=0, error={"message": error.message, "line": error.line},
                      unmapped_values=[], problems=[])
    rows = [
        {str(k): _json_value(v) for k, v in record.items()}
        for record in frame.head(TRY_ROWS).to_dict(orient="records")
    ]
    unmapped: list[str] = []
    if targets is not None:
        known = {k.strip() for k in targets}
        column = next((c for c in frame.columns if str(c).strip().lower() == "account"), None)
        if column is not None:
            values = {
                str(int(v) if isinstance(v, float) and v.is_integer() else v).strip()
                for v in frame[column] if not pd.isna(v)
            }
            unmapped = sorted(v for v in values if v not in known)
    return TryOut(columns=[str(c) for c in frame.columns], rows=rows, row_count=len(frame), error=None,
                  unmapped_values=unmapped, problems=output_problems(
                      frame, None if targets is not None else account_uid, targets,
                      {a.account_uid: a for _, a in book.accounts},
                  ))


def _routes_field(text: str) -> dict[str, UUID]:
    try:
        return {k: UUID(v) for k, v in _json_field(text, "routes", dict).items()}
    except (ValueError, TypeError, AttributeError):
        raise EditInvalid([(("body", "routes"), "routes is not valid.")])


def _json_field(text: Optional[str], name: str, kind: type):
    if not text:
        return kind()
    try:
        value = json.loads(text)
    except ValueError:
        value = None
    if not isinstance(value, kind):
        raise EditInvalid([(("body", name), f"{name} is not valid.")])
    return value


def _date_field(text: Optional[str], name: str) -> Optional[date]:
    if not text or not text.strip():
        return None
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise EditInvalid([(("body", name), f"{name} must be a date as YYYY-MM-DD.")])


def _check_range(start: Optional[date], end: Optional[date]) -> None:
    if start is not None and end is not None and end < start:
        raise EditInvalid([(("body", "end"), "End must be on or after start.")])


def _parse_fields(opening_balances: Optional[str], tickers: Optional[str]):
    raw = _json_field(opening_balances, "opening_balances", dict)
    try:
        opening = {UUID(k): float(v) for k, v in raw.items()}
        if not all(math.isfinite(v) for v in opening.values()):
            raise ValueError("not finite")
    except (ValueError, TypeError):
        raise EditInvalid([(("body", "opening_balances"), "opening_balances is not valid.")])
    names = _json_field(tickers, "tickers", dict)
    return opening, {str(k): str(v) for k, v in names.items() if v is not None}


def _plan(
    rows: BookRows, importer_uid: UUID, file_name: str, data: bytes, start: Optional[date], end: Optional[date],
    opening: dict[UUID, float], tickers: dict[str, str],
) -> ImportPlan:
    """The plan for an import; script and output problems become errors in the plan."""
    _, importer = _find(rows, importer_uid)
    try:
        frame = run_script(importer.source, file_name, data)
        parsed = split_output(frame, importer, {a.account_uid: a for _, a in rows.accounts})
        if not any(parsed.values()) and (start is None or end is None):
            raise ImportProblems(["The importer returned no rows."])
    except ScriptFailed as error:
        message = error.message if error.line is None else f"Line {error.line}: {error.message}"
        return ImportPlan(start or date.today(), end or date.today(), [], [], [message], False, None)
    except ImportProblems as error:
        return ImportPlan(start or date.today(), end or date.today(), [], [], error.lines, False, None)
    return plan_import(rows, importer, parsed, file_name, start, end, opening, tickers)


@router.post("/books/{book_id}/imports/preview", dependencies=_RUNS_SCRIPTS)
def preview_import(
    request: Request, book_id: UUID, file: UploadFile, importer_uid: Annotated[UUID, Form()],
    base_update: Annotated[Optional[int], Form()] = None, start: Annotated[Optional[str], Form()] = None,
    end: Annotated[Optional[str], Form()] = None, opening_balances: Annotated[Optional[str], Form()] = None,
    tickers: Annotated[Optional[str], Form()] = None,
) -> PreviewOut:
    first, last = _date_field(start, "start"), _date_field(end, "end")
    _check_range(first, last)
    opening, names = _parse_fields(opening_balances, tickers)
    data = file.file.read()
    rows = _repo(request).load_rows(book_id)
    plan = _plan(rows, importer_uid, file.filename or "file", data, first, last, opening, names)
    return PreviewOut(
        start=plan.start if plan.accounts else first, end=plan.end if plan.accounts else last,
        accounts=[
            AccountPreviewOut(
                account_uid=a.account_uid, account_id=a.account_id,
                rows=[_row_out(e) for e in a.entries[:PREVIEW_ROWS]], row_count=len(a.entries),
                replaced=a.replaced, overlap_message=a.overlap_message, opening_balance=a.opening_balance,
                needs_opening_balance=a.needs_opening_balance, closing_balance=a.closing_balance,
                next_entry_balance=a.next_entry_balance,
            ) for a in plan.accounts
        ],
        missing_tickers=plan.missing_tickers, errors=plan.errors, overlaps=plan.overlaps,
    )


@router.post("/books/{book_id}/imports", status_code=201, dependencies=_RUNS_SCRIPTS)
def confirm_import(
    request: Request, book_id: UUID, file: UploadFile, importer_uid: Annotated[UUID, Form()],
    base_update: Annotated[Optional[int], Form()] = None, start: Annotated[Optional[str], Form()] = None,
    end: Annotated[Optional[str], Form()] = None, opening_balances: Annotated[Optional[str], Form()] = None,
    tickers: Annotated[Optional[str], Form()] = None, confirm: Annotated[bool, Form()] = False,
) -> UpdateInfo:
    first, last = _date_field(start, "start"), _date_field(end, "end")
    _check_range(first, last)
    opening, names = _parse_fields(opening_balances, tickers)
    data = file.file.read()
    name = file.filename or "file"
    rows = _repo(request).load_rows(book_id)
    if rows.seq != base_update:
        raise StaleUpdate(f"Latest update is {rows.seq}, expected {base_update}")
    row_id, _ = _find(rows, importer_uid)

    def compute(current: BookRows):
        plan = _plan(current, importer_uid, name, data, first, last, opening, names)
        if plan.errors or plan.change is None:
            raise EditInvalid([(("body",), message) for message in plan.errors])
        if plan.overlaps and not confirm:
            raise NeedsConfirmation(" ".join(a.overlap_message for a in plan.accounts if a.overlap_message))
        return plan.change

    return _save(request, book_id, base_update, compute, file=(name, data), importer_row=row_id)
