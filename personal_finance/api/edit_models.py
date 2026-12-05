from datetime import date, datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, field_validator

from personal_finance.books.content import AccountRecord, BankRecord, EntryRecord


def _blank_to_none(value):
    if isinstance(value, str):
        return value.strip() or None
    return value


class NewBankIn(BaseModel):
    name: str
    color: str


class AccountIn(BaseModel):
    account_id: str
    bank_uid: Optional[UUID] = None
    new_bank: Optional[NewBankIn] = None
    account_number: Optional[str] = None
    type: str
    currency: str
    closed: bool = False
    closed_date: Optional[date] = None

    @field_validator("account_id")
    @classmethod
    def strip_id(cls, value: str) -> str:
        return value.strip()

    @field_validator("account_number")
    @classmethod
    def blank(cls, value):
        return _blank_to_none(value)


class AccountOut(BaseModel):
    uid: UUID
    account_id: str
    bank_uid: Optional[UUID]
    bank: Optional[str]  # the bank's name
    bank_color: Optional[str]
    account_number: Optional[str]
    type: str
    currency: str
    closed: bool
    closed_date: Optional[date]

    @classmethod
    def of(cls, account: AccountRecord, banks: dict[UUID, BankRecord]) -> "AccountOut":
        bank = banks.get(account.bank_uid)
        return cls(
            uid=account.account_uid, account_id=account.account_id, bank_uid=account.bank_uid,
            bank=None if bank is None else bank.name, bank_color=None if bank is None else bank.color,
            account_number=account.account_number, type=account.type, currency=account.currency,
            closed=account.status == "Closed", closed_date=account.closed_date,
        )


class AccountListItem(AccountOut):
    entries: int
    covered_through: Optional[date] = None
    gaps: int = 0
    gap_days: int = 0
    assumed: bool = False  # some of its coverage is assumed (made by the migration) and can be confirmed


class AccountsOut(BaseModel):
    base_update: Optional[int]
    accounts: list[AccountListItem]


class AccountBody(BaseModel):
    base_update: Optional[int]
    account: AccountIn


class OrderBody(BaseModel):
    base_update: Optional[int]
    account_uids: list[UUID]


class TradeIn(BaseModel):
    isin: str
    name: str
    type: str
    shares: float
    price: float
    amount: float

    @field_validator("isin", "name")
    @classmethod
    def strip(cls, value: str) -> str:
        return value.strip()


class TradeOut(BaseModel):
    isin: str
    name: str
    type: str
    shares: float
    price: float
    amount: float


class EntryIn(BaseModel):
    id: Optional[int] = None
    date: datetime
    balance: float
    description: Optional[str] = None
    trade: Optional[TradeIn] = None

    @field_validator("description")
    @classmethod
    def blank(cls, value):
        return _blank_to_none(value)

    @field_validator("date")
    @classmethod
    def naive(cls, value: datetime) -> datetime:
        if value.tzinfo is not None:
            raise ValueError("Send the date without a time zone.")
        return value


class EntryOut(BaseModel):
    id: int
    date: datetime
    balance: float
    description: Optional[str]
    change: Optional[float]
    trade: Optional[TradeOut]


class EntriesBody(BaseModel):
    base_update: Optional[int]
    entries: list[EntryIn]
    new_tickers: dict[str, Optional[str]] = {}
    covered_from: Optional[date] = None
    covered_to: Optional[date] = None


class BlockOut(BaseModel):
    start: date
    end: date
    assumed: bool
    update: Optional[int]
    vintage: Optional[date]


class ConfirmCoverageBody(BaseModel):
    base_update: Optional[int]


class RemoveCoverageBody(BaseModel):
    base_update: Optional[int]
    start: date
    confirm: bool = False


class CoverageBody(BaseModel):
    base_update: Optional[int]
    start: date
    end: date
    confirm: bool = False


class EntriesOut(BaseModel):
    base_update: Optional[int]
    account: AccountOut
    entries: list[EntryOut]
    blocks: list[BlockOut] = []
    covered_through: Optional[date] = None
    tickers: dict[str, str]


class TickerOut(BaseModel):
    isin: str
    name: Optional[str]
    yf_name: Optional[str]
    held: bool


class TickersOut(BaseModel):
    base_update: Optional[int]
    tickers: list[TickerOut]


class BankOut(BaseModel):
    bank_uid: UUID
    name: str
    color: str
    holdings: bool
    accounts: int  # open accounts in the bank


class BanksOut(BaseModel):
    base_update: Optional[int]
    banks: list[BankOut]


class BankBody(BaseModel):
    base_update: Optional[int]
    name: Optional[str] = None
    color: Optional[str] = None


class TickersBody(BaseModel):
    base_update: Optional[int]
    tickers: dict[str, Optional[str]]


def entry_out(row_id: int, entry: EntryRecord, previous: Optional[float]) -> EntryOut:
    trade = entry.trade
    return EntryOut(
        id=row_id, date=entry.date, balance=entry.balance, description=entry.description,
        change=None if previous is None else entry.balance - previous,
        trade=None if trade is None else TradeOut(
            isin=trade.isin, name=trade.name, type=trade.type, shares=abs(trade.shares),
            price=trade.price, amount=trade.amount,
        ),
    )
