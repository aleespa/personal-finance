"""In-memory content of a Book: accounts, entries and tickers."""
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID


@dataclass(frozen=True)
class AccountRecord:
    account_uid: UUID
    account_id: str
    bank: str | None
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
class BookContent:
    accounts: list[AccountRecord]
    entries: list[EntryRecord]
    tickers: dict[str, str]  # ISIN -> YF name


def entry_sort_key(position: int, date: datetime, transaction_number: float | None, row_id: float):
    """Order of a Book's entries: account position, date, transaction number (unnumbered last), row id."""
    return (position, date, transaction_number is None, transaction_number or 0.0, row_id)
