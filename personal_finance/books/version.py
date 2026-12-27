"""A dashboard version of a Book: the pipeline's output ending on a given date."""
from dataclasses import dataclass, field, replace
from datetime import date
from uuid import UUID

import pandas as pd

from personal_finance.account import AccountList
from personal_finance.books.content import AccountRecord, BankRecord, BlockRecord, BookContent
from personal_finance.books.coverage import account_blocks
from personal_finance.books.sheets import content_to_sheets
from personal_finance.data import create_accounts, create_holdings
from personal_finance.holdings import PriceHistory, combine_investments, market_prices, price_history
from personal_finance.positions import dividends_from_entries
from personal_finance.figures.monthly_bars import prepare_monthly_diff


@dataclass
class LoadedVersion:
    book_id: UUID
    seq: int
    end_date: date
    accounts: AccountList
    holdings: pd.DataFrame | None  # every trade, with the account it belongs to
    year_data: dict
    as_of: date | None = None  # the update's date; end_date can be later
    account_uids: dict[str, UUID] = field(default_factory=dict)  # account id -> uid
    # Account id -> its coverage blocks, for every account in the content (also those
    # left out of the dashboard for lack of entries).
    coverage: dict[str, list[BlockRecord]] = field(default_factory=dict)
    coverage_uids: dict[str, UUID] = field(default_factory=dict)  # account id -> uid, same keys
    banks: list[BankRecord] = field(default_factory=list)  # the content's open banks
    bank_colors: dict[str, str] = field(default_factory=dict)  # bank name -> colour
    # Every account of the content, also those left out of the dashboard for lack of entries.
    all_accounts: list[AccountRecord] = field(default_factory=list)
    # The Investment accounts' valuation frames summed (holdings.combine_investments); None
    # without trades.
    investments: pd.DataFrame | None = None
    # The prices the valuation used, for every traded ISIN (holdings.price_history); None
    # without trades.
    prices: PriceHistory | None = None
    # Dividend entries that name an ISIN: date, isin, amount (positions.dividends_from_entries).
    dividends: pd.DataFrame | None = None

    def mark_saved(self, book_id: UUID, seq: int, as_of: date) -> None:
        """Turn a version built from unsaved content into the one update ``seq`` saved: what
        the database fills in when the content is read back is filled in here."""
        self.book_id, self.seq, self.as_of = book_id, seq, as_of
        self.coverage = {
            account_id: [
                replace(b, update=seq, vintage=as_of, origin=seq) if b.origin is None else b for b in blocks
            ]
            for account_id, blocks in self.coverage.items()
        }


def build_version(content: BookContent, as_of: date, book_id: UUID, seq: int) -> LoadedVersion:
    if not content.accounts:
        raise ValueError("This version has no accounts.")
    with_entries = {e.account_uid for e in content.entries}
    if not any(a.account_uid in with_entries for a in content.accounts):
        raise ValueError("No account has entries yet.")
    latest = max((e.date.date() for e in content.entries), default=as_of)
    end_date = max(as_of, latest)
    sheets = content_to_sheets(content)
    holdings = create_holdings(sheets)
    last_day = pd.Timestamp(end_date)
    market = None if holdings is None else market_prices(holdings, last_day)
    accounts = create_accounts(sheets, end_date=end_date, market=market)
    accounts.calculate_balances(end_date=end_date.isoformat())
    year_data = prepare_monthly_diff(accounts.merged_balances)
    built = [a for a in content.accounts if a.account_uid in with_entries]
    return LoadedVersion(
        book_id, seq, end_date, accounts, holdings, year_data, as_of,
        {a.account_id: a.account_uid for a in built},
        {a.account_id: account_blocks(content.blocks, a.account_uid) for a in content.accounts},
        {a.account_id: a.account_uid for a in content.accounts},
        list(content.banks),
        {b.name: b.color for b in content.banks},
        list(content.accounts),
        combine_investments([a.investments for a in accounts.values() if a.investments is not None]),
        None if holdings is None else price_history(holdings, last_day, market),
        dividends_from_entries(content.entries),
    )
