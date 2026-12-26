import io
from datetime import date, datetime, timezone
import logging
from pathlib import PurePath
from urllib.parse import quote
from typing import Annotated, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Form, HTTPException, Request, Response, UploadFile
from python_calamine import CalamineError

from personal_finance.api.models import BookCreate, BookInfo, UpdateInfo
from personal_finance.api.security import CurrentUser
from personal_finance.books.backup import backup_file_name, read_backup, write_backup
from personal_finance.books.repository import (
    BookRepository,
    BookRow,
    NotLatestUpdate,
    UpdateRow,
    VersionNotFound,
)
from personal_finance.books.seed import content_from_workbook
from personal_finance.books.version import build_version
from personal_finance.data import read_workbook
from personal_finance.db.migrate import head_revision, revision_history

# Sync endpoints run in FastAPI's thread pool. BookNotFound is turned into a
# 404 by an exception handler in main.py.
router = APIRouter()


def _book_info(book: BookRow) -> BookInfo:
    return BookInfo(
        id=book.id, name=book.name, created_at=book.created_at,
        latest_update=book.latest_update, updates=book.updates,
    )


def _update_info(update: UpdateRow, latest: Optional[int]) -> UpdateInfo:
    return UpdateInfo(
        seq=update.seq, kind=update.kind, summary=update.summary, created_at=update.created_at,
        as_of=update.as_of, undone=update.undone, has_file=update.file_name is not None, file_name=update.file_name,
        can_undo=not update.undone and update.seq == latest,
    )


def _attachment(file_name: str) -> str:
    """Content-Disposition for a download: an ASCII fallback plus the exact UTF-8 name."""
    fallback = "".join(
        c if c.isascii() and c.isprintable() and c not in "\"\\" else "_" for c in file_name
    )
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(file_name)}"


def _repo(request: Request) -> BookRepository:
    return request.app.state.books


@router.get("/books")
def list_books(request: Request, user: CurrentUser) -> list[BookInfo]:
    return [_book_info(b) for b in _repo(request).list_books(user.id)]


@router.post("/books", status_code=201)
def create_book(request: Request, user: CurrentUser, body: BookCreate) -> BookInfo:
    return _book_info(_repo(request).create_book(body.name, user.id))


@router.post("/books/from-workbook", status_code=201)
def create_book_from_workbook(
    request: Request, user: CurrentUser, file: UploadFile, name: Annotated[Optional[str], Form()] = None
) -> BookInfo:
    data = file.file.read()
    try:
        sheets = read_workbook(io.BytesIO(data))
    except CalamineError:
        raise HTTPException(422, "Could not read the file as an Excel workbook.")
    # Build the dashboard version before creating the Book, so a workbook the
    # pipeline rejects gets a 422 and leaves nothing behind.
    today = date.today()
    try:
        seed = content_from_workbook(sheets)
        version = build_version(seed.content, today, uuid4(), 1)
    except ValueError as error:
        # WorkbookValidationError messages already name the sheet, column and row.
        raise HTTPException(422, str(error))

    filename = file.filename or "workbook.xlsx"
    book_name = (name or "").strip() or PurePath(filename).stem or "Book"
    repo = _repo(request)
    book = repo.create_book(book_name, user.id)
    try:
        update = repo.apply_update(
            book.id, "seed", seed.summary, seed.content, as_of=today, file=(filename, data)
        )
        created = repo.get_book(book.id)
    except Exception:
        try:
            repo.delete_book(book.id)
        except Exception:
            logging.getLogger(__name__).exception("Could not delete Book %s after a failed upload", book.id)
        raise
    version.book_id, version.seq, version.as_of = book.id, update.seq, update.as_of
    request.app.state.versions.put(version)
    return _book_info(created)


@router.post("/books/restore", status_code=201)
def restore_book(request: Request, user: CurrentUser, file: UploadFile) -> BookInfo:
    # BackupInvalid is turned into a 422 by an exception handler in main.py.
    data = read_backup(file.file.read(), revision_history())
    return _book_info(_repo(request).restore(data, user.id))


@router.get("/books/{book_id}/backup")
def backup_book(request: Request, book_id: UUID) -> Response:
    data = _repo(request).export_rows(book_id)
    blob = write_backup(data, datetime.now(timezone.utc), head_revision())
    return Response(
        blob,
        media_type="application/zip",
        headers={"Content-Disposition": _attachment(backup_file_name(data.book["name"], date.today()))},
    )


@router.get("/books/{book_id}")
def get_book(request: Request, book_id: UUID) -> BookInfo:
    return _book_info(_repo(request).get_book(book_id))


@router.patch("/books/{book_id}")
def rename_book(request: Request, book_id: UUID, body: BookCreate) -> BookInfo:
    return _book_info(_repo(request).rename_book(book_id, body.name))


@router.delete("/books/{book_id}", status_code=204)
def delete_book(request: Request, book_id: UUID) -> Response:
    _repo(request).delete_book(book_id)
    request.app.state.versions.forget(book_id)
    return Response(status_code=204)


@router.get("/books/{book_id}/updates")
def list_updates(request: Request, book_id: UUID) -> list[UpdateInfo]:
    repo = _repo(request)
    updates = repo.list_updates(book_id)
    latest = repo.get_book(book_id).latest_update
    return [_update_info(u, latest) for u in updates]


@router.post("/books/{book_id}/updates/{seq}/undo")
def undo_update(request: Request, book_id: UUID, seq: int) -> UpdateInfo:
    repo = _repo(request)
    try:
        update = repo.undo(book_id, seq)
    except NotLatestUpdate:
        raise HTTPException(409, "Only the latest update can be undone.")
    except VersionNotFound:
        raise HTTPException(409, "This version doesn't exist or was undone.")
    finally:
        request.app.state.versions.forget(book_id)
    return _update_info(update, repo.get_book(book_id).latest_update)


@router.get("/books/{book_id}/updates/{seq}/file")
def update_file(request: Request, book_id: UUID, seq: int) -> Response:
    try:
        file_name, data = _repo(request).update_file(book_id, seq)
    except VersionNotFound:
        raise HTTPException(409, "This update has no file.")
    return Response(
        data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": _attachment(file_name)},
    )
