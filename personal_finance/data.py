import re
from datetime import date

import pandas as pd

from personal_finance.account import Account, AccountList
from personal_finance.holdings import get_historical_holdings
from personal_finance.schemas import (
    ACCOUNTS_SCHEMA,
    BALANCES_SCHEMA,
    INVESTMENT_SCHEMA,
    TICKERS_SCHEMA,
    WorkbookValidationError,
    excel_rows,
    parse_dates,
    validate_sheet,
)


def read_workbook(source) -> dict[str, pd.DataFrame]:
    """Parse every sheet of the workbook at a path or in a file-like object."""
    return pd.read_excel(source, sheet_name=None, engine='calamine')


def create_holdings(data: dict[str, pd.DataFrame]) -> pd.DataFrame | None:
    """The pipeline's Holdings frame (built by ``books.sheets.content_to_sheets``), snake_cased."""
    if "Holdings" in data:
        return normalize_column_names(data["Holdings"])
    return None


def read_accounts_table(data: dict[str, pd.DataFrame]) -> pd.DataFrame | None:
    """The validated Accounts table, or None when there is no Accounts sheet."""
    if "Accounts" not in data:
        return None
    accounts_table = _clean(data["Accounts"])
    for column in ("closed_date", "covered_from", "covered_to"):
        accounts_table = parse_dates(accounts_table, "Accounts", column=column, required=False)
    accounts_table = validate_sheet(accounts_table, ACCOUNTS_SCHEMA, "Accounts")
    _check_status_matches_closed_date(accounts_table)
    return accounts_table


def create_accounts(
    data: dict[str, pd.DataFrame], end_date: date | None = None, market: dict[str, pd.Series] | None = None,
) -> AccountList:
    """The accounts in pipeline sheets (``books.sheets.content_to_sheets``). ``market`` are the
    prices of the traded ISINs (``holdings.market_prices``), looked up when not given."""
    accounts_dict = {}
    trades = create_holdings(data)

    accounts_table = read_accounts_table(data)
    if accounts_table is not None:
        for _, row in accounts_table.iterrows():
            account_id = row["account_id"]
            transactions = read_historical_data(data, account_id)
            closed_date = _closed_date(row, transactions)
            accounts_dict[account_id] = Account(
                account_id=account_id,
                bank=row["bank"],
                account_number=row.get("account_number"),
                type=row["type"],
                currency=row["currency"],
                status="Closed" if closed_date is not None else "Active",
                transactions=transactions,
                closed_date=closed_date,
                investments=_investments(trades, account_id, end_date, market),
            )

    return AccountList(accounts_dict)


def _investments(trades: pd.DataFrame | None, account_id: str, end_date: date | None, market):
    """The daily valuation of one account's trades, or None when it has none."""
    if trades is None or "account" not in trades:
        return None
    own = trades[trades["account"] == account_id].drop(columns="account")
    if own.empty:
        return None
    return get_historical_holdings(own, end_date=None if end_date is None else pd.Timestamp(end_date), market=market)


def _check_status_matches_closed_date(accounts_table: pd.DataFrame) -> None:
    if "status" not in accounts_table or "closed_date" not in accounts_table:
        return
    conflict = (accounts_table["status"] == "Active") & accounts_table["closed_date"].notna()
    if conflict.any():
        raise WorkbookValidationError(
            "Sheet 'Accounts' has accounts marked 'Active' that also have a "
            f"'Closed date' in Excel row(s) {excel_rows(accounts_table.index[conflict])}. "
            "Remove the date or set the status to 'Closed'."
        )


def _closed_date(row: pd.Series, transactions: pd.DataFrame):
    """Resolve when an account closed.

    An explicit 'Closed date' wins. An account marked 'Closed' without a date
    is treated as closed on the date of its last balance entry.
    """
    account_id = row["account_id"]
    closed_date = row.get("closed_date")
    if pd.notna(closed_date):
        late = transactions.index[transactions["date"] > closed_date]
        if len(late):
            raise WorkbookValidationError(
                f"Sheet '{account_id}' has balance entries after the account's "
                f"closed date {closed_date:%d/%m/%Y} in Excel row(s) {excel_rows(late)}."
            )
        return pd.Timestamp(closed_date)
    if row.get("status") == "Closed":
        return pd.Timestamp(transactions["date"].max())
    return None


def read_historical_data(data: dict[str, pd.DataFrame], account_id: str) -> pd.DataFrame:
    if account_id not in data:
        raise WorkbookValidationError(
            f"Account '{account_id}' is listed in the Accounts sheet but has no "
            f"sheet named '{account_id}'."
        )
    transactions = parse_dates(_clean(data[account_id]), account_id)
    if transactions.empty:
        raise WorkbookValidationError(f"Sheet '{account_id}' has no balance entries.")
    return validate_sheet(transactions, BALANCES_SCHEMA, account_id)


def read_investment_data(data: dict[str, pd.DataFrame], account_id: str) -> pd.DataFrame:
    """Read an investment account's sheet: trades and cash rows in one fixed layout."""
    if account_id not in data:
        raise WorkbookValidationError(
            f"Account '{account_id}' is listed in the Accounts sheet but has no "
            f"sheet named '{account_id}'."
        )
    rows = parse_dates(_clean(data[account_id]), account_id)
    if rows.empty:
        raise WorkbookValidationError(f"Sheet '{account_id}' has no entries.")
    rows = validate_sheet(rows, INVESTMENT_SCHEMA, account_id)
    rows = clean_trade_text(rows)
    _check_trades(rows, account_id)
    return rows


def clean_trade_text(rows: pd.DataFrame) -> pd.DataFrame:
    """Trim the ISIN (upper-cased) and Name columns; blanks become NaN."""
    rows = rows.copy()
    for column in ("isin", "name"):
        text = rows[column].astype("string").str.strip()
        rows[column] = text.str.upper().astype(object) if column == "isin" else text.astype(object)
        rows[column] = rows[column].where(rows[column].notna() & (rows[column] != ""), float("nan"))
    return rows


def _check_trades(
    rows: pd.DataFrame, label: str,
    where: str = "Excel row(s)",
    offset: int = 2,
    subject: str = "Sheet",
) -> None:
    trade = rows["type"].isin(["Buy", "Sell"])
    checks = [
        ("'ISIN' is blank on Buy/Sell rows", trade & rows["isin"].isna()),
        ("'Name' is blank on Buy/Sell rows", trade & rows["name"].isna()),
        ("'Shares' must be more than 0 on Buy/Sell rows", trade & ~(rows["shares"] > 0)),
        ("'Price' must be 0 or more on Buy/Sell rows", trade & ~(rows["price"] >= 0)),
    ]
    lines = [
        f"{message} in {where} {excel_rows(rows.index[bad], offset)}"
        for message, bad in checks
        if bad.any()
    ]
    if lines:
        raise WorkbookValidationError(
            f"{subject} '{label}' has problems:\n" + "\n".join(f"- {line}" for line in lines)
        )


def read_tickers(data: dict[str, pd.DataFrame]) -> dict[str, str | None] | None:
    """ISIN -> Yahoo Finance name from the Tickers sheet, or None when there is none."""
    if "Tickers" not in data:
        return None
    sheet = _clean(data["Tickers"])
    if "isin" in sheet.columns:
        sheet["isin"] = sheet["isin"].astype("string").str.strip().str.upper()
        sheet["isin"] = sheet["isin"].replace("", pd.NA)
    tickers = validate_sheet(sheet, TICKERS_SCHEMA, "Tickers")
    names = tickers["yf_name"].astype("string").str.strip()
    return {
        isin: (None if pd.isna(name) or name == "" else str(name))
        for isin, name in zip(tickers["isin"], names)
    }


def _clean(sheet: pd.DataFrame) -> pd.DataFrame:
    # Excel files often contain formatted-but-empty rows after the actual
    # table. They are not data. The original index is kept so errors can
    # point at the right Excel row.
    return sheet.pipe(normalize_column_names).dropna(how="all")


def normalize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [to_snake_case(col) for col in df.columns]
    return df


def to_snake_case(name: str) -> str:
    name = re.sub(r'[^0-9a-zA-Z]+', '_', name)
    name = name.lower()
    name = re.sub(r'^_+|_+$', '', name)
    if re.match(r'^\d', name):
        name = f'col_{name}'
    return name

