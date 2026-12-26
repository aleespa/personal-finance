"""Postgres storage for Books: versioned rows, undo and delete."""
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from uuid import UUID, uuid4

import sqlalchemy as sa

from personal_finance.books.backup import TABLES as BACKUP_TABLES, BackupData
from personal_finance.books.content import (
    AccountRecord,
    BankRecord,
    BlockRecord,
    BookContent,
    EntryRecord,
    ImporterRecord,
    TradeDetails,
    entry_sort_key,
)
from personal_finance.db import tables


class BookNotFound(LookupError):
    pass


class VersionNotFound(LookupError):
    pass


class NotLatestUpdate(Exception):
    pass


class InvalidClosure(ValueError):
    pass


class StaleUpdate(Exception):
    pass


ANY_LATEST = object()


@dataclass(frozen=True)
class BookRow:
    id: UUID
    name: str
    created_at: datetime
    latest_update: int | None
    updates: int


@dataclass(frozen=True)
class UpdateRow:
    seq: int
    kind: str
    summary: str
    created_at: datetime
    as_of: date
    undone: bool
    file_name: str | None


@dataclass(frozen=True)
class Closures:
    """Row ids (of the accounts, entries and tickers tables) to close."""
    accounts: list[int] = field(default_factory=list)
    entries: list[int] = field(default_factory=list)
    tickers: list[int] = field(default_factory=list)
    blocks: list[int] = field(default_factory=list)
    importers: list[int] = field(default_factory=list)
    banks: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class BookRows:
    """The open rows of a Book's latest update, each with its row id."""
    seq: int | None
    accounts: list[tuple[int, AccountRecord]]
    entries: list[tuple[int, EntryRecord]]
    tickers: list[tuple[int, str, str]]  # row id, isin, yf_name
    blocks: list[tuple[int, BlockRecord]] = field(default_factory=list)
    importers: list[tuple[int, ImporterRecord]] = field(default_factory=list)
    banks: list[tuple[int, BankRecord]] = field(default_factory=list)


_BOOK_COLUMNS = [
    tables.books.c.id,
    tables.books.c.name,
    tables.books.c.created_at,
    sa.select(sa.func.max(tables.updates.c.seq))
    .where(tables.updates.c.book_id == tables.books.c.id, tables.updates.c.undone_at.is_(None))
    .scalar_subquery().label("latest_update"),
    sa.select(sa.func.count())
    .where(tables.updates.c.book_id == tables.books.c.id, tables.updates.c.undone_at.is_(None))
    .scalar_subquery().label("updates"),
]

_UPDATE_COLUMNS = [
    tables.updates.c.seq,
    tables.updates.c.kind,
    tables.updates.c.summary,
    tables.updates.c.created_at,
    tables.updates.c.as_of,
    tables.updates.c.undone_at,
    tables.updates.c.file_name,
]


def _update_row(row) -> UpdateRow:
    return UpdateRow(
        seq=row.seq, kind=row.kind, summary=row.summary, created_at=row.created_at,
        as_of=row.as_of, undone=row.undone_at is not None, file_name=row.file_name,
    )


class BookRepository:
    def __init__(self, engine: sa.Engine):
        self.engine = engine

    # Books

    def create_book(self, name: str, owner_id: UUID | None = None) -> BookRow:
        book_id = uuid4()
        with self.engine.begin() as conn:
            conn.execute(
                sa.insert(tables.books),
                {"id": book_id, "name": name, "created_at": datetime.now(timezone.utc), "owner_id": owner_id},
            )
            return self._book(conn, book_id)

    def list_books(self, owner_id: UUID) -> list[BookRow]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                sa.select(*_BOOK_COLUMNS).where(tables.books.c.owner_id == owner_id)
                .order_by(tables.books.c.created_at.desc())
            ).all()
        return [BookRow(*row) for row in rows]

    def is_owner(self, book_id: UUID, user_id: UUID) -> bool:
        with self.engine.connect() as conn:
            return conn.execute(
                sa.select(tables.books.c.id)
                .where(tables.books.c.id == book_id, tables.books.c.owner_id == user_id)
            ).first() is not None

    def get_book(self, book_id: UUID) -> BookRow:
        with self.engine.connect() as conn:
            return self._book(conn, book_id)

    def rename_book(self, book_id: UUID, name: str) -> BookRow:
        with self.engine.begin() as conn:
            self._lock_book(conn, book_id)
            conn.execute(sa.update(tables.books).where(tables.books.c.id == book_id).values(name=name))
            return self._book(conn, book_id)

    def delete_book(self, book_id: UUID) -> None:
        with self.engine.begin() as conn:
            self._lock_book(conn, book_id)
            conn.execute(sa.delete(tables.books).where(tables.books.c.id == book_id))

    # Updates

    def apply_update(
        self,
        book_id: UUID,
        kind: str,
        summary: str,
        add: BookContent,
        close: Closures = Closures(),
        as_of: date | None = None,
        file: tuple[str, bytes] | None = None,
        expected_latest: int | None | object = ANY_LATEST,
        importer_row: int | None = None,
    ) -> UpdateRow:
        with self.engine.begin() as conn:
            self._lock_book(conn, book_id)
            if expected_latest is not ANY_LATEST:
                latest = self._latest_seq(conn, book_id)
                if latest != expected_latest:
                    raise StaleUpdate(f"Latest update is {latest}, expected {expected_latest}")
            seq = (
                conn.execute(
                    sa.select(sa.func.coalesce(sa.func.max(tables.updates.c.seq), 0))
                    .where(tables.updates.c.book_id == book_id)
                ).scalar_one()
                + 1
            )
            conn.execute(
                sa.insert(tables.updates),
                {
                    "book_id": book_id, "seq": seq, "kind": kind, "summary": summary,
                    "created_at": datetime.now(timezone.utc), "as_of": as_of or date.today(),
                    "file_name": file[0] if file else None,
                    "file_bytes": file[1] if file else None,
                    "importer_row": importer_row,
                },
            )
            for table, ids in (
                (tables.accounts, close.accounts),
                (tables.entries, close.entries),
                (tables.tickers, close.tickers),
                (tables.blocks, close.blocks),
                (tables.importers, close.importers),
                (tables.banks, close.banks),
            ):
                self._close(conn, table, book_id, ids, seq)
            self._insert_content(conn, book_id, add, seq)
            return self._update(conn, book_id, seq)

    def get_update(self, book_id: UUID, seq: int) -> UpdateRow:
        with self.engine.connect() as conn:
            self._require_book(conn, book_id)
            return self._update(conn, book_id, seq)

    def list_updates(self, book_id: UUID) -> list[UpdateRow]:
        with self.engine.connect() as conn:
            self._require_book(conn, book_id)
            rows = conn.execute(
                sa.select(*_UPDATE_COLUMNS)
                .where(tables.updates.c.book_id == book_id)
                .order_by(tables.updates.c.seq.desc())
            ).all()
        return [_update_row(row) for row in rows]

    def undo(self, book_id: UUID, seq: int) -> UpdateRow:
        with self.engine.begin() as conn:
            self._lock_book(conn, book_id)
            latest = conn.execute(
                sa.select(sa.func.max(tables.updates.c.seq))
                .where(tables.updates.c.book_id == book_id, tables.updates.c.undone_at.is_(None))
            ).scalar_one()
            if latest != seq:
                raise NotLatestUpdate(f"Update {seq} is not the latest update")
            for table in (
                tables.accounts, tables.entries, tables.tickers, tables.blocks, tables.importers, tables.banks,
            ):
                conn.execute(
                    sa.delete(table).where(table.c.book_id == book_id, table.c.valid_from == seq)
                )
                conn.execute(
                    sa.update(table)
                    .where(table.c.book_id == book_id, table.c.valid_to == seq)
                    .values(valid_to=None)
                )
            conn.execute(
                sa.update(tables.updates)
                .where(tables.updates.c.book_id == book_id, tables.updates.c.seq == seq)
                .values(undone_at=datetime.now(timezone.utc))
            )
            return self._update(conn, book_id, seq)

    def update_file(self, book_id: UUID, seq: int) -> tuple[str, bytes]:
        with self.engine.connect() as conn:
            self._require_book(conn, book_id)
            row = conn.execute(
                sa.select(tables.updates.c.file_name, tables.updates.c.file_bytes)
                .where(tables.updates.c.book_id == book_id, tables.updates.c.seq == seq)
            ).one_or_none()
        if row is None or row.file_name is None or row.file_bytes is None:
            raise VersionNotFound(f"Update {seq} has no file")
        return row.file_name, bytes(row.file_bytes)

    # Content

    def load_content(self, book_id: UUID, seq: int) -> BookContent:
        with self.engine.connect() as conn:
            self._require_book(conn, book_id)
            update = self._update(conn, book_id, seq)
            if update.undone:
                raise VersionNotFound(f"Version {seq} was undone")

            def visible(table):
                return sa.and_(
                    table.c.book_id == book_id,
                    table.c.valid_from <= seq,
                    sa.or_(table.c.valid_to.is_(None), table.c.valid_to > seq),
                )

            accounts, entries, tickers, blocks, importers, banks = self._read_rows(conn, book_id, visible)
        return BookContent(
            accounts=[a for _, a in accounts],
            entries=[e for _, e in entries],
            tickers={isin: yf for _, isin, yf in tickers},
            blocks=[b for _, b in blocks],
            importers=[i for _, i in importers],
            banks=[b for _, b in banks],
        )

    def load_rows(self, book_id: UUID) -> BookRows:
        with self.engine.connect() as conn:
            self._require_book(conn, book_id)
            seq = self._latest_seq(conn, book_id)
            if seq is None:
                return BookRows(seq=None, accounts=[], entries=[], tickers=[], blocks=[])

            def visible(table):
                return sa.and_(
                    table.c.book_id == book_id,
                    table.c.valid_from <= seq,
                    table.c.valid_to.is_(None),
                )

            accounts, entries, tickers, blocks, importers, banks = self._read_rows(conn, book_id, visible)
        return BookRows(
            seq=seq, accounts=accounts, entries=entries, tickers=tickers, blocks=blocks, importers=importers,
            banks=banks,
        )

    # Helpers

    # Backup

    def export_rows(self, book_id: UUID) -> BackupData:
        """Every row of a Book, closed and undone ones included, read as one snapshot."""
        with self.engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
            book = self._book(conn, book_id)
            data = {}
            files = {}
            for name in BACKUP_TABLES:
                table = tables.metadata.tables[name]
                rows = conn.execute(
                    sa.select(table).where(table.c.book_id == book_id).order_by(table.c.id)
                ).mappings().all()
                data[name] = []
                for row in rows:
                    row = dict(row)
                    del row["book_id"]
                    if name == "updates":
                        content = row.pop("file_bytes")
                        if content is not None:
                            files[row["seq"]] = content
                    data[name].append(row)
            return BackupData(
                book={"id": book.id, "name": book.name, "created_at": book.created_at},
                tables=data, files=files,
            )

    def restore(self, data: BackupData, owner_id: UUID | None = None) -> BookRow:
        """Insert a backup as a new Book, with new row ids, in one transaction."""
        book_id = uuid4()
        with self.engine.begin() as conn:
            conn.execute(sa.insert(tables.books).values(
                id=book_id, name=data.book["name"], created_at=data.book["created_at"], owner_id=owner_id,
            ))

            def insert(table, rows) -> list[int]:
                if not rows:
                    return []
                rows = [{**{k: v for k, v in row.items() if k != "id"}, "book_id": book_id} for row in rows]
                return list(conn.execute(
                    sa.insert(table).returning(table.c.id, sort_by_parameter_order=True), rows
                ).scalars())

            importers = data.tables["importers"]
            new_ids = dict(zip((r["id"] for r in importers), insert(tables.importers, importers)))
            insert(tables.updates, [
                {**row, "importer_row": new_ids.get(row["importer_row"]), "file_bytes": data.files.get(row["seq"])}
                for row in data.tables["updates"]
            ])
            for name in ("accounts", "entries", "tickers", "blocks", "banks"):
                insert(tables.metadata.tables[name], data.tables[name])
            return self._book(conn, book_id)

    def _latest_seq(self, conn, book_id: UUID) -> int | None:
        return conn.execute(
            sa.select(sa.func.max(tables.updates.c.seq))
            .where(tables.updates.c.book_id == book_id, tables.updates.c.undone_at.is_(None))
        ).scalar_one()

    def _read_rows(self, conn, book_id: UUID, visible):
        acc, ent, tic = tables.accounts, tables.entries, tables.tickers
        accounts = [
            (r.id, AccountRecord(
                account_uid=r.account_uid, account_id=r.account_id, bank_uid=r.bank_uid,
                account_number=r.account_number, type=r.type, currency=r.currency,
                status=r.status, closed_date=r.closed_date, position=r.position,
            ))
            for r in conn.execute(sa.select(acc).where(visible(acc)).order_by(acc.c.position, acc.c.id))
        ]
        position = {a.account_uid: a.position for _, a in accounts}
        rows = conn.execute(sa.select(ent).where(visible(ent))).all()
        rows.sort(key=lambda r: entry_sort_key(
            position.get(r.account_uid, len(position)), r.date, r.transaction_number, r.id,
        ))
        entries = [
            (r.id, EntryRecord(
                account_uid=r.account_uid, date=r.date, balance=r.balance,
                transaction_number=r.transaction_number, description=r.description,
                amount=r.amount, external_id=r.external_id, raw=r.raw,
                trade=None if r.trade_isin is None else TradeDetails(
                    isin=r.trade_isin, name=r.trade_name, type=r.trade_type,
                    shares=r.trade_shares, price=r.trade_price, amount=r.trade_amount,
                ),
            ))
            for r in rows
        ]
        tickers = [
            (r.id, r.isin, r.yf_name)
            for r in conn.execute(sa.select(tic).where(visible(tic)).order_by(tic.c.id))
        ]
        blk, upd = tables.blocks, tables.updates
        block_rows = conn.execute(
            sa.select(blk, upd.c.as_of)
            .join(upd, sa.and_(upd.c.book_id == blk.c.book_id, upd.c.seq == blk.c.origin_update), isouter=True)
            .where(visible(blk))
        ).all()
        block_rows.sort(key=lambda r: (position.get(r.account_uid, len(position)), r.start_date, r.id))
        blocks = [
            (r.id, BlockRecord(
                account_uid=r.account_uid, start=r.start_date, end=r.end_date,
                update=r.origin_update, vintage=r.as_of, origin=r.origin_update,
            ))
            for r in block_rows
        ]
        imp = tables.importers
        importers = [
            (r.id, ImporterRecord(
                importer_uid=r.importer_uid, name=r.name, source=r.source, account_uid=r.account_uid,
                routes=None if r.routes is None else {k: UUID(v["value"]) for k, v in r.routes.items()},
            ))
            for r in conn.execute(sa.select(imp).where(visible(imp)).order_by(imp.c.id))
        ]
        bnk = tables.banks
        banks = [
            (r.id, BankRecord(bank_uid=r.bank_uid, name=r.name, color=r.color))
            for r in conn.execute(sa.select(bnk).where(visible(bnk)).order_by(bnk.c.id))
        ]
        return accounts, entries, tickers, blocks, importers, banks

    def _book(self, conn, book_id: UUID) -> BookRow:
        row = conn.execute(sa.select(*_BOOK_COLUMNS).where(tables.books.c.id == book_id)).one_or_none()
        if row is None:
            raise BookNotFound(str(book_id))
        return BookRow(*row)

    def _require_book(self, conn, book_id: UUID) -> None:
        self._book_exists(conn, book_id, lock=False)

    def _lock_book(self, conn, book_id: UUID) -> None:
        """Serialise writers on one Book so seq numbers are never duplicated."""
        self._book_exists(conn, book_id, lock=True)

    def _book_exists(self, conn, book_id: UUID, lock: bool) -> None:
        query = sa.select(tables.books.c.id).where(tables.books.c.id == book_id)
        if lock:
            query = query.with_for_update()
        if conn.execute(query).first() is None:
            raise BookNotFound(str(book_id))

    def _update(self, conn, book_id: UUID, seq: int) -> UpdateRow:
        row = conn.execute(
            sa.select(*_UPDATE_COLUMNS)
            .where(tables.updates.c.book_id == book_id, tables.updates.c.seq == seq)
        ).one_or_none()
        if row is None:
            raise VersionNotFound(f"Version {seq} not found")
        return _update_row(row)

    def _close(self, conn, table, book_id: UUID, ids: list[int], seq: int) -> None:
        if not ids:
            return
        unique = set(ids)
        result = conn.execute(
            sa.update(table)
            .where(table.c.book_id == book_id, table.c.id.in_(unique), table.c.valid_to.is_(None))
            .values(valid_to=seq)
        )
        if result.rowcount != len(unique):
            raise InvalidClosure(f"Cannot close {table.name} rows {sorted(unique)}: not all are open in this Book")

    def _insert_content(self, conn, book_id: UUID, content: BookContent, seq: int) -> None:
        if content.accounts:
            conn.execute(sa.insert(tables.accounts), [
                {
                    "book_id": book_id, "account_uid": a.account_uid, "account_id": a.account_id,
                    "bank_uid": a.bank_uid, "account_number": a.account_number, "type": a.type,
                    "currency": a.currency, "status": a.status, "closed_date": a.closed_date,
                    "position": a.position, "valid_from": seq,
                }
                for a in content.accounts
            ])
        if content.entries:
            conn.execute(sa.insert(tables.entries), [
                {
                    "book_id": book_id, "account_uid": e.account_uid, "date": e.date,
                    "balance": e.balance, "transaction_number": e.transaction_number,
                    "description": e.description, "amount": e.amount,
                    "external_id": e.external_id, "raw": e.raw,
                    "trade_isin": e.trade.isin if e.trade else None,
                    "trade_name": e.trade.name if e.trade else None,
                    "trade_type": e.trade.type if e.trade else None,
                    "trade_shares": e.trade.shares if e.trade else None,
                    "trade_price": e.trade.price if e.trade else None,
                    "trade_amount": e.trade.amount if e.trade else None,
                    "valid_from": seq,
                }
                for e in content.entries
            ])
        if content.blocks:
            conn.execute(sa.insert(tables.blocks), [
                {
                    "book_id": book_id, "account_uid": b.account_uid, "start_date": b.start,
                    "end_date": b.end, "valid_from": seq,
                    "origin_update": seq if b.origin is None else b.origin,
                }
                for b in content.blocks
            ])
        if content.importers:
            conn.execute(sa.insert(tables.importers), [
                {
                    "book_id": book_id, "importer_uid": i.importer_uid, "name": i.name,
                    "source": i.source, "account_uid": i.account_uid,
                    "routes": None if i.routes is None else {k: {"value": str(v)} for k, v in i.routes.items()},
                    "valid_from": seq,
                }
                for i in content.importers
            ])
        if content.banks:
            conn.execute(sa.insert(tables.banks), [
                {
                    "book_id": book_id, "bank_uid": b.bank_uid, "name": b.name, "color": b.color,
                    "valid_from": seq,
                }
                for b in content.banks
            ])
        if content.tickers:
            conn.execute(sa.insert(tables.tickers), [
                {"book_id": book_id, "isin": isin, "yf_name": yf, "valid_from": seq}
                for isin, yf in content.tickers.items()
            ])
