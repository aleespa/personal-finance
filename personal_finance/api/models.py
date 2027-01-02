from datetime import date, datetime
from typing import Literal, Optional

from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class AccountInfo(BaseModel):
    id: str
    bank: Optional[str]
    type: str
    currency: str
    status: str
    uid: Optional[UUID] = None


class BookCreate(BaseModel):
    name: str = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name must not be blank.")
        return value


class BookInfo(BaseModel):
    id: UUID
    name: str
    created_at: datetime
    latest_update: Optional[int]
    updates: int


class UpdateInfo(BaseModel):
    seq: int
    kind: str
    summary: str
    created_at: datetime
    as_of: date
    undone: bool
    has_file: bool
    file_name: Optional[str] = None
    can_undo: bool


class ExchangeRates(BaseModel):
    """How the version's foreign-currency accounts were converted to pounds."""
    rates: list[str]  # e.g. "MX$1 = £0.0421 on 24 Dec 2026"
    warnings: list[str]


class VersionMeta(BaseModel):
    book_id: UUID
    update: int
    as_of: date
    accounts: list[AccountInfo]
    date_min: date
    date_max: date
    years: list[int]
    months: list[date]
    has_holdings: bool
    exchange_rates: ExchangeRates


class Summary(BaseModel):
    total_balance: float
    delta_1y: float
    total_credit: float
    active_accounts: int
    closed_accounts: int
    debit_accounts: int
    credit_accounts: int
    transactions: int
    unrealized_gains: Optional[float]  # None without holdings, or when none has a market price
    unpriced_holdings: int = 0  # current holdings left out of it: no market price
    accounts_with_gaps: int = 0
    accounts_behind: int = 0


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
    balance: float  # in balance_currency, as every amount of the account
    balance_currency: str
    balance_gbp: Optional[float]  # None: no exchange rate for the currency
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
    covered_through: Optional[date]
    gaps: int
    gap_days: int
    flag: Optional[Literal["gaps", "behind", "gaps_behind"]]
    trend: list[float]  # weekly balances over the last year


class AccountsTable(BaseModel):
    accounts: list[AccountStats]


class EntryColumn(BaseModel):
    field: str
    header: str
    kind: Literal["date", "text", "number", "money", "signed_money"]


class EntriesTable(BaseModel):
    currency: str
    columns: list[EntryColumn]
    rows: list[dict[str, float | str | None]]


class CoverageBlock(BaseModel):
    start: date
    end: date
    update: Optional[int]
    vintage: Optional[date]


class CoverageGap(BaseModel):
    start: date
    end: date
    days: int


class AccountCoverage(BaseModel):
    id: str
    uid: UUID
    covered_from: Optional[date]
    covered_through: Optional[date]
    behind: bool  # active and covered only up to before the version's date
    # [bank colour, index in the bank, accounts in the bank]: the frontend rebuilds the account's
    # chart shade from it, as for the charts' `meta.shade`
    shade: tuple[str, int, int]
    blocks: list[CoverageBlock]
    gaps: list[CoverageGap]


class CoverageTable(BaseModel):
    end_date: date
    accounts: list[AccountCoverage]


class BankAccount(BaseModel):
    id: str
    balance: Optional[float]  # in pounds; None: no entries yet, or no exchange rate
    closed: bool


class BankRow(BaseModel):
    bank_uid: Optional[UUID]
    name: str
    color: str
    editable: bool
    accounts: int
    closed_accounts: int
    balance: float
    delta_1y: Optional[float]
    first_entry: Optional[date]
    transactions: int
    duplicate_color: bool
    share: Optional[float]
    account_list: list[BankAccount]


class BanksTable(BaseModel):
    rows: list[BankRow]


class PositionAccount(BaseModel):
    account: str
    shares: float
    cost_basis: float
    market_value: Optional[float]


class PositionTrade(BaseModel):
    date: date
    account: str
    type: Literal["Buy", "Sell"]
    shares: float
    price: float
    amount: float


class Position(BaseModel):
    isin: str
    name: str
    ticker: Optional[str]
    status: Literal["current", "closed"]
    shares: float
    avg_cost: Optional[float]
    price: Optional[float]
    price_date: Optional[date]
    # "market": a fetched close (possibly carried forward from price_date); "trade": no
    # market price, so the last trade's price stands in.
    price_source: Optional[Literal["market", "trade"]]
    cost_basis: float
    market_value: Optional[float]
    unrealized: Optional[float]
    unrealized_pct: Optional[float]
    weight: Optional[float]  # share of the current holdings' market value
    realized: float  # gain or loss on every sale
    realized_year: float  # on sales in the as-of year
    sales_year: int
    dividends: float
    dividends_12m: float
    first_bought: date
    last_trade: date
    accounts: list[PositionAccount]  # where the shares are held now
    trades: list[PositionTrade]  # newest first


class InvestmentTotals(BaseModel):
    market_value: float
    cost_basis: float
    unrealized: Optional[float]  # of the holdings with a market price; None when none has one
    unrealized_pct: Optional[float]  # on those holdings' cost
    unpriced: int  # current holdings without a market price
    realized_year: float
    sales_year: int
    dividends_12m: float
    dividend_payers_12m: int
    current: int
    closed: int
    prices_through: Optional[date]


class Investments(BaseModel):
    as_of: date
    totals: InvestmentTotals
    positions: list[Position]  # current by market value, then closed by last trade


class TickerReturn(BaseModel):
    return_1y: float
    volatility_1y: Optional[float]
    spark: list[float]  # weekly closes over the last year, in the ticker's currency


class InvestmentReturns(BaseModel):
    returns: dict[str, TickerReturn]  # by ticker; a ticker without prices is missing

