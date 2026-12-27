from collections import UserDict
from dataclasses import dataclass, field
from typing import Optional, Literal

import pandas as pd

from personal_finance.fx import BASE, FxRates, daily_rates
from personal_finance.schemas import BALANCES_SCHEMA, validate_sheet


@dataclass
class Account:
    account_id: str
    bank: Optional[str]
    account_number: Optional[str]
    type: Literal["Current", "Savings", "Credit Card", "Loan", "Investment"]
    currency: str  # one of schemas.CURRENCIES
    status: Literal["Active", "Closed"]
    transactions: pd.DataFrame
    closed_date: Optional[pd.Timestamp] = None
    balance: Optional[pd.DataFrame] = None
    # Investment accounts: the daily valuation of the account's own trades
    # (``holdings.get_historical_holdings``); its ``balance`` (invested cost basis) is added to
    # the cash balance.
    investments: Optional[pd.DataFrame] = None

    def __post_init__(self):
        self.transactions = validate_sheet(self.transactions, BALANCES_SCHEMA, self.account_id)

    @property
    def balance_currency(self) -> str:
        """The currency the account's balances are in. Trades are valued in pounds, so an
        account with trades counts as pounds whatever its currency says."""
        return BASE if self.investments is not None else self.currency

    def calculate_balance(self, start_date: str, end_date: str):
        self.transactions['date'] = pd.to_datetime(self.transactions.date, dayfirst=False).dt.date
        df_sorted = self.transactions.sort_values(['date', 'transaction_number'], ascending=[True, False])
        balance = df_sorted.drop_duplicates(subset='date', keep='first')
        balance = balance.sort_values('date')[['date', 'balance']].reset_index(drop=True)
        full_dates = pd.date_range(start=start_date, end=end_date)
        balance = balance.set_index('date').reindex(full_dates)
        balance.index.name = 'date'
        balance = balance.ffill()
        if self.investments is not None:
            invested = (
                self.investments.assign(date=pd.to_datetime(self.investments["date"]))
                .set_index("date")["balance"]
                .reindex(full_dates).ffill().fillna(0.0)
            )
            # Trades are entries, so cash is known wherever an amount is invested; days before
            # the first entry stay blank as for any account.
            balance["balance"] = balance["balance"] + invested
        if self.closed_date is not None:
            # A closed account holds nothing after its closing date.
            balance.loc[balance.index > self.closed_date, 'balance'] = 0.0
        self.balance = (
            balance
            .reset_index()
            .rename(columns={'balance': self.account_id}, inplace=False)
        )


class AccountList(UserDict):
    def __init__(self, accounts: dict[str, Account] = None):
        super().__init__(accounts or {})
        # Daily balances in pounds, one column per account plus "total". An account whose
        # currency has no exchange rate is blank and not in the total.
        self.merged_balances: Optional[pd.DataFrame] = None
        # The same days and accounts, each in its own currency (``Account.balance_currency``).
        self.native_balances: Optional[pd.DataFrame] = None
        self.rates: Optional[FxRates] = None  # the exchange rates merged_balances used

    def get_ids(self) -> list[str]:
        return list(self.data.keys())

    def get_account(self, account_id: str) -> Account:
        return self.data[account_id]

    def calculate_balances(self, start_date: Optional[str] = None, end_date: Optional[str] = None):
        if not self.data:
            self.merged_balances = pd.DataFrame()
            return
            
        if start_date is None:
            start_date = min(pd.to_datetime(acc.transactions.date).min() for acc in self.data.values()).normalize()
        if end_date is None:
            end_date = max(pd.to_datetime(acc.transactions.date).max() for acc in self.data.values()).normalize()
            
        for account in self.data.values():
            account.calculate_balance(start_date, end_date)

        self.merge_balances()

    def merge_balances(self):
        frames = []
        for account in self.data.values():
            if account.balance is not None:
                balance = account.balance[['date', account.account_id]]
                frames.append(balance.set_index('date'))

        if not frames:
            return
            
        merged_balances = pd.concat(frames, axis=1, join='outer')
        merged_balances.index = pd.to_datetime(merged_balances.index)
        full_dates = pd.date_range(merged_balances.index.min(), merged_balances.index.max())
        merged_balances = (
            merged_balances.reindex(full_dates)
            .rename_axis('date')
            .fillna(0)
            .ffill()
        )
        self.native_balances = merged_balances
        merged_balances = self._in_pounds(merged_balances)
        merged_balances['total'] = merged_balances.sum(axis=1)

        self.merged_balances = merged_balances

    def _in_pounds(self, native: pd.DataFrame) -> pd.DataFrame:
        """Each day's balances at that day's exchange rate."""
        foreign = {
            a.account_id: a.balance_currency for a in self.data.values()
            if a.balance_currency != BASE and a.account_id in native
        }
        self.rates = daily_rates(set(foreign.values()), native.index.min(), native.index.max())
        pounds = native.copy()
        for account_id, currency in foreign.items():
            rate = self.rates.get(currency)
            pounds[account_id] = float("nan") if rate is None else native[account_id] * rate
        return pounds

    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.data.values())[key]
        return super().__getitem__(key)




