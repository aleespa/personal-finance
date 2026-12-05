"""In-memory content of a Book: accounts, entries and tickers."""
from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID


@dataclass(frozen=True)
class AccountRecord:
    account_uid: UUID
    account_id: str
    bank_uid: UUID | None
    account_number: str | None
    type: str
    currency: str
    status: str | None
    closed_date: date | None
    position: int


@dataclass(frozen=True)
class TradeDetails:
    isin: str
    name: str
    type: str  # "Buy" / "Sell"
    shares: float  # negative for sells
    price: float
    amount: float


@dataclass(frozen=True)
class EntryRecord:
    account_uid: UUID
    date: datetime
    balance: float
    transaction_number: float | None
    description: str | None
    amount: float | None
    external_id: str | None
    raw: dict[str, str | float | int | bool | None]
    trade: TradeDetails | None


@dataclass(frozen=True)
class BlockRecord:
    """A period [start, end] (inclusive) of an account with complete data."""
    account_uid: UUID
    start: date
    end: date
    assumed: bool = False
    update: int | None = None  # seq of the update that first added this coverage; filled only when read
    vintage: date | None = None  # as_of of that update; filled only when read
    origin: int | None = None  # seq of the update that first added this coverage; None = the applying update


@dataclass(frozen=True)
class ImporterRecord:
    """A stored importer script. Exactly one of `account_uid` and `routes` is set."""
    importer_uid: UUID
    name: str
    source: str
    account_uid: UUID | None
    routes: dict[str, UUID] | None


@dataclass(frozen=True)
class BankRecord:
    """A bank of the Book. The Holdings row (``holdings``) colours the Holdings pseudo-account."""
    bank_uid: UUID
    name: str
    color: str  # #rrggbb, lowercase
    holdings: bool = False


@dataclass(frozen=True)
class BookContent:
    accounts: list[AccountRecord]
    entries: list[EntryRecord]
    tickers: dict[str, str]  # ISIN -> YF name
    blocks: list[BlockRecord] = field(default_factory=list)
    importers: list[ImporterRecord] = field(default_factory=list)
    banks: list[BankRecord] = field(default_factory=list)


def entry_sort_key(position: int, date: datetime, transaction_number: float | None, row_id: float):
    """Order of a Book's entries: account position, date, transaction number (unnumbered last), row id."""
    return (position, date, transaction_number is None, transaction_number or 0.0, row_id)
