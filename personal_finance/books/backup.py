"""Book backups: every row of a Book plus its stored files, as a checked zip.

Pure: `write_backup` turns a `BackupData` into zip bytes and `read_backup` turns zip bytes
back into one, checking everything before the repository writes anything. Values are
encoded by the column types in `db/tables.py`, so new columns are carried without code
changes. Every migration moves the head revision: `test_backed_up_columns_are_pinned_to_head`
fails until it is checked, and one that changes a backed-up table adds an `UPGRADES` step from
the previous revision's rows to the new ones (revisions without a step pass rows unchanged).
"""
import hashlib
import io
import json
import re
import zipfile
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from personal_finance.books.banks import banks_from_accounts
from personal_finance.db import tables as db

FORMAT = "personal-finance-book-backup"
FORMAT_VERSION = 1
TABLES: tuple[str, ...] = ("updates", "accounts", "banks", "entries", "tickers", "blocks", "importers")
VERSIONED: tuple[str, ...] = ("accounts", "banks", "entries", "tickers", "blocks", "importers")
NOT_BACKUP = "This file is not a Book backup."
NEWER = "This backup was made by a newer version of the app."
_SKIPPED = {"book_id", "file_bytes"}

# Schema revision -> function upgrading tables in that revision's shape to the next revision's.
# Empty until a migration changes a backed-up table.
UPGRADES: dict[str, Callable[[dict[str, list[dict]]], dict[str, list[dict]]]] = {}

# The revision that added each table that older backups don't have.
_ADDED_IN = {"banks": "0004"}


def tables_at(revision: str, history: Sequence[str]) -> tuple[str, ...]:
    """The table files a backup made at `revision` holds."""
    position = list(history).index(revision)
    return tuple(
        t for t in TABLES
        if t not in _ADDED_IN or _ADDED_IN[t] not in history or list(history).index(_ADDED_IN[t]) <= position
    )


def _upgrade_0003(tables: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """0003 -> 0004: bank names on accounts become bank rows (the same rules as the migration)."""
    seqs = [u["seq"] for u in tables["updates"] if u["undone_at"] is None]
    banks, accounts = banks_from_accounts(tables["accounts"], seqs)
    for n, bank in enumerate(banks, 1):
        bank["id"] = n
        bank["bank_uid"] = str(bank["bank_uid"])
    for account in accounts:
        account["bank_uid"] = None if account["bank_uid"] is None else str(account["bank_uid"])
    return {**tables, "accounts": accounts, "banks": banks}


UPGRADES["0003"] = _upgrade_0003


class BackupInvalid(ValueError):
    """The upload is not a usable backup; the message is shown to the user."""


@dataclass(frozen=True)
class BackupData:
    book: dict  # id: UUID, name: str, created_at: datetime
    tables: dict[str, list[dict]]  # every column but book_id (and updates.file_bytes)
    files: dict[int, bytes]  # update seq -> stored file


def columns(table: str) -> dict[str, sa.types.TypeEngine]:
    return {c.name: c.type for c in db.metadata.tables[table].columns if c.name not in _SKIPPED}


def _encode(value, kind):
    if value is None:
        return None
    if isinstance(kind, (sa.DateTime, sa.Date)):
        return value.isoformat()
    if isinstance(kind, PG_UUID):
        return str(value)
    return value


def _decode(value, kind):
    if value is None:
        return None
    if isinstance(kind, sa.DateTime):
        return datetime.fromisoformat(value)
    if isinstance(kind, sa.Date):
        return date.fromisoformat(value)
    if isinstance(kind, PG_UUID):
        return UUID(value)
    if isinstance(kind, sa.Double):
        return float(value)
    return value


def _damaged(name: str) -> BackupInvalid:
    return BackupInvalid(f"The backup is damaged: {name}.")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_backup(data: BackupData, exported_at: datetime, schema_revision: str) -> bytes:
    entries: dict[str, bytes] = {}
    for table in TABLES:
        kinds = columns(table)
        rows = sorted(data.tables[table], key=lambda r: r["id"])
        encoded = [{k: _encode(row[k], kinds[k]) if k in kinds else row[k] for k in row} for row in rows]
        entries[f"{table}.json"] = json.dumps(encoded, ensure_ascii=False).encode()
    for seq in sorted(data.files):
        entries[f"files/{seq}"] = data.files[seq]
    manifest = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "schema_revision": schema_revision,
        "exported_at": exported_at.isoformat(),
        "book": {
            "id": str(data.book["id"]),
            "name": data.book["name"],
            "created_at": data.book["created_at"].isoformat(),
        },
        "files": {name: _sha(content) for name, content in entries.items()},
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        for name, content in entries.items():
            archive.writestr(name, content)
    return out.getvalue()


def read_backup(blob: bytes, history: Sequence[str]) -> BackupData:
    """`history` is every schema revision, oldest first, ending with the current head."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(blob))
        manifest = json.loads(archive.read("manifest.json"))
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise BackupInvalid(NOT_BACKUP)
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise BackupInvalid(NOT_BACKUP)
    version = manifest.get("format_version")
    if version != FORMAT_VERSION:
        raise BackupInvalid(NEWER if isinstance(version, int) and version > FORMAT_VERSION else NOT_BACKUP)
    revision = manifest.get("schema_revision")
    if revision not in history:
        raise BackupInvalid(NEWER)

    listed = manifest.get("files")
    if not isinstance(listed, dict):
        raise _damaged("manifest.json")
    present = [n for n in archive.namelist() if n != "manifest.json"]
    for name in present:
        if name not in listed:
            raise _damaged(name)
    present_tables = tables_at(revision, history)
    for name in [*(f"{t}.json" for t in present_tables), *listed]:
        if name not in present:
            raise _damaged(name)
    contents = {}
    for name in present:
        try:
            contents[name] = archive.read(name)
        except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError):
            raise _damaged(name)  # bad CRC, broken compressed data, encrypted or unsupported entry
    for name, content in contents.items():
        if _sha(content) != listed[name]:
            raise _damaged(name)

    try:
        book = manifest["book"]
        book = {"id": UUID(book["id"]), "name": book["name"], "created_at": datetime.fromisoformat(book["created_at"])}
    except (KeyError, TypeError, ValueError):
        raise _damaged("manifest.json")

    raw: dict[str, list[dict]] = {}
    for table in present_tables:
        try:
            rows = json.loads(contents[f"{table}.json"])
        except ValueError:
            raise _damaged(f"{table}.json")
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise _damaged(f"{table}.json")
        raw[table] = rows
    for step in history[list(history).index(revision):-1]:
        raw = UPGRADES.get(step, lambda tables: tables)(raw)
    for table in TABLES:
        raw.setdefault(table, [])

    tables: dict[str, list[dict]] = {}
    for table in TABLES:
        kinds = columns(table)
        try:
            if any(set(row) != set(kinds) for row in raw[table]):
                raise ValueError
            tables[table] = [{k: _decode(row[k], kinds[k]) for k in kinds} for row in raw[table]]
        except (TypeError, ValueError, AttributeError):
            raise _damaged(f"{table}.json")

    files: dict[int, bytes] = {}
    for name, content in contents.items():
        match = re.fullmatch(r"files/(\d+)", name)
        if match:
            files[int(match.group(1))] = content
        elif name not in {f"{t}.json" for t in present_tables}:
            raise _damaged(name)

    _check_consistency(tables, files)
    return BackupData(book=book, tables=tables, files=files)


def _check_consistency(tables: dict[str, list[dict]], files: dict[int, bytes]) -> None:
    for table in TABLES:
        ids = [row["id"] for row in tables[table]]
        if not all(isinstance(i, int) for i in ids) or len(set(ids)) != len(ids):
            raise _damaged(f"{table}.json")
    seqs = [row["seq"] for row in tables["updates"]]
    if not all(isinstance(s, int) for s in seqs) or len(set(seqs)) != len(seqs):
        raise _damaged("updates.json")
    known = set(seqs)
    for table in VERSIONED:
        for row in tables[table]:
            start, end = row["valid_from"], row["valid_to"]
            if start not in known or (end is not None and (end not in known or end <= start)):
                raise _damaged(f"{table}.json")
    if any(row["origin_update"] not in known for row in tables["blocks"]):
        raise _damaged("blocks.json")
    with_files = {row["seq"] for row in tables["updates"] if row["file_name"] is not None}
    for seq in sorted(set(files) ^ with_files):
        raise _damaged(f"files/{seq}")


_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def backup_file_name(name: str, day: date) -> str:
    return f"{_UNSAFE.sub('_', name)} {day.isoformat()}.pfbook.zip"
