from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel


class AccountInfo(BaseModel):
    id: str
    bank: Optional[str]
    type: str
    currency: str
    status: str


class WorkbookMeta(BaseModel):
    id: str
    accounts: list[AccountInfo]
    date_min: date
    date_max: date
    years: list[int]
    months: list[date]
    has_holdings: bool


class Summary(BaseModel):
    total_balance: float
    delta_1y: float
    total_credit: float
    active_accounts: int
    closed_accounts: int
    debit_accounts: int
    credit_accounts: int
    transactions: int
    unrealized_gains: Optional[float]


class BalancesTable(BaseModel):
    columns: list[str]
    rows: list[dict[str, float | str]]


class DatedValue(BaseModel):
    value: float
    date: date


class AccountStats(BaseModel):
    id: str
    bank: Optional[str]
    type: str
    currency: str
    status: str
    account_number: Optional[str]  # last four digits only
    balance: float
    share_of_assets: Optional[float]  # of all positive balances; None for debts
    change_1m: float
    change_12m: float
    change_ytd: float
    average_12m: float
    lowest: Optional[DatedValue]
    highest: Optional[DatedValue]
    largest_increase: Optional[DatedValue]
    largest_decrease: Optional[DatedValue]
    first_entry: Optional[date]
    last_entry: Optional[date]
    closed_date: Optional[date]
    age_years: Optional[float]
    entries: int
    entries_per_month: Optional[float]
    days_since_update: Optional[int]
    stale: bool
    trend: list[float]  # weekly balances over the last year


class AccountsTable(BaseModel):
    stale_after_days: int
    accounts: list[AccountStats]


class EntryColumn(BaseModel):
    field: str
    header: str
    kind: Literal["date", "text", "number", "money", "signed_money"]


class EntriesTable(BaseModel):
    columns: list[EntryColumn]
    rows: list[dict[str, float | str | None]]
