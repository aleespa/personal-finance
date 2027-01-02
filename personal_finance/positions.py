"""One row per asset for the Investments page: shares, average cost, price, gains and income.

Pure: it takes the pipeline's trades (``data.create_holdings``: date, account, full_name,
isin, yf_name, shares, price, amount; ``Sell`` shares negative), the prices the valuation
used (``holdings.price_history``) and the dividends (``dividends_from_entries``).

Costs follow the valuation's average-cost method, per account: a buy adds its shares at
their price, a sell takes shares out at the account's average cost and realizes the
difference to its price.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd

from personal_finance.holdings import PriceHistory

_EMPTY = 1e-6  # fewer shares than this count as none, as in holdings._calculate_invested


@dataclass
class _Book:
    """An account's running position in one asset."""
    shares: float = 0.0
    cost: float = 0.0
    realized: list[tuple[pd.Timestamp, float]] = field(default_factory=list)
    # (date, cost, shares) after each day's trades, for the average-cost line.
    history: list[tuple[pd.Timestamp, float, float]] = field(default_factory=list)

    def trade(self, day: pd.Timestamp, shares: float, price: float) -> None:
        if shares > 0:
            self.cost += shares * price
            self.shares += shares
        else:
            average = self.cost / self.shares if self.shares > _EMPTY else 0.0
            sold = min(-shares, self.shares)
            self.realized.append((day, sold * (price - average)))
            self.shares += shares
            self.cost -= sold * average
            if self.shares <= _EMPTY:
                self.shares, self.cost = 0.0, 0.0
        self.history.append((day, self.cost, self.shares))


def dividends_from_entries(entries) -> pd.DataFrame:
    """The ``Dividend`` entries that name an ISIN: date, isin, amount."""
    rows = [
        {"date": pd.Timestamp(e.date).normalize(), "isin": str(e.raw["isin"]), "amount": float(e.amount)}
        for e in entries
        if e.raw.get("type") == "Dividend" and e.raw.get("isin") and e.amount is not None
    ]
    return pd.DataFrame(rows, columns=["date", "isin", "amount"])


def _books(trades: pd.DataFrame) -> dict[str, dict[str, _Book]]:
    """ISIN -> account -> its running position after every trade."""
    books: dict[str, dict[str, _Book]] = {}
    ordered = trades.assign(date=pd.to_datetime(trades["date"]).dt.normalize())
    ordered = ordered.sort_values("date", kind="stable")
    for row in ordered.itertuples(index=False):
        book = books.setdefault(str(row.isin), {}).setdefault(row.account, _Book())
        book.trade(row.date, float(row.shares), float(row.price))
    return books


def positions(
    trades: pd.DataFrame | None,
    prices: PriceHistory | None,
    dividends: pd.DataFrame | None,
    end: date,
) -> dict | None:
    """``{"positions": [...], "totals": {...}}``, current holdings first by market value,
    then closed ones by last trade; None without trades."""
    if trades is None or trades.empty:
        return None
    end_ts = pd.Timestamp(end)
    year_start = pd.Timestamp(end.year, 1, 1)
    dividends_since = end_ts - pd.Timedelta(days=365)
    dividends = dividends if dividends is not None else pd.DataFrame(columns=["date", "isin", "amount"])
    trades = trades.assign(date=pd.to_datetime(trades["date"]).dt.normalize(), isin=trades["isin"].astype(str))

    rows = []
    for isin, accounts in _books(trades).items():
        own = trades[trades["isin"] == isin]
        shares = sum(b.shares for b in accounts.values())
        cost = sum(b.cost for b in accounts.values())
        held = shares > _EMPTY
        price = price_date = source = None
        if held and prices is not None and isin in prices.prices:
            column = prices.prices[isin].loc[:end_ts].dropna()
            if len(column):
                price = float(column.iloc[-1])
                through = prices.market_through.get(isin)
                source = "market" if through is not None else "trade"
                price_date = (through if through is not None else column.index[-1]).date()
        value = None if price is None else shares * price
        # A trade price only stands in for the value: the gain on it says nothing.
        gain = value - cost if source == "market" else None
        realized = [(d, r) for b in accounts.values() for d, r in b.realized]
        paid = dividends[dividends["isin"] == isin]
        tickers = own["yf_name"].dropna() if "yf_name" in own else pd.Series(dtype=object)
        rows.append({
            "isin": isin,
            "name": str(own["full_name"].dropna().iloc[-1]) if own["full_name"].notna().any() else isin,
            "ticker": str(tickers.iloc[0]) if len(tickers) else None,
            "status": "current" if held else "closed",
            "shares": shares if held else 0.0,
            "avg_cost": cost / shares if held else None,
            "price": price,
            "price_date": price_date,
            "price_source": source,
            "cost_basis": cost if held else 0.0,
            "market_value": value,
            "unrealized": gain,
            "unrealized_pct": None if gain is None or cost <= 0 else gain / cost,
            "weight": None,
            "realized": sum(r for _, r in realized),
            "realized_year": sum(r for d, r in realized if d >= year_start),
            "sales_year": sum(1 for d, _ in realized if d >= year_start),
            "dividends": float(paid["amount"].sum()),
            "dividends_12m": float(paid.loc[paid["date"] > dividends_since, "amount"].sum()),
            "first_bought": own["date"].min().date(),
            "last_trade": own["date"].max().date(),
            "accounts": [
                {
                    "account": account,
                    "shares": book.shares,
                    "cost_basis": book.cost,
                    "market_value": None if price is None else book.shares * price,
                }
                for account, book in sorted(accounts.items())
                if book.shares > _EMPTY
            ],
            "trades": [
                {
                    "date": r.date.date(),
                    "account": r.account,
                    "type": "Buy" if r.shares > 0 else "Sell",
                    "shares": abs(float(r.shares)),
                    "price": float(r.price),
                    "amount": _trade_amount(r),
                }
                for r in own.sort_values("date", ascending=False, kind="stable").itertuples(index=False)
            ],
        })

    current = [r for r in rows if r["status"] == "current"]
    closed = [r for r in rows if r["status"] == "closed"]
    total_value = sum(r["market_value"] or 0.0 for r in current)
    for r in current:
        r["weight"] = None if r["market_value"] is None or total_value <= 0 else r["market_value"] / total_value
    current.sort(key=lambda r: (-(r["market_value"] or 0.0), r["name"]))
    closed.sort(key=lambda r: (r["last_trade"], r["name"]), reverse=True)

    # The gain covers the holdings with a market price; unknown when none has one.
    priced = [r for r in current if r["unrealized"] is not None]
    unrealized = sum(r["unrealized"] for r in priced) if priced or not current else None
    priced_cost = sum(r["cost_basis"] for r in priced)
    return {
        "positions": current + closed,
        "totals": {
            "market_value": total_value,
            "cost_basis": sum(r["cost_basis"] for r in current),
            "unrealized": unrealized,
            "unrealized_pct": None if unrealized is None or priced_cost <= 0 else unrealized / priced_cost,
            "unpriced": len(current) - len(priced),
            "realized_year": sum(r["realized_year"] for r in rows),
            "sales_year": sum(r["sales_year"] for r in rows),
            "dividends_12m": sum(r["dividends_12m"] for r in rows),
            "dividend_payers_12m": sum(1 for r in rows if r["dividends_12m"] != 0),
            "current": len(current),
            "closed": len(closed),
            "prices_through": max((r["price_date"] for r in priced), default=None),
        },
    }


def _trade_amount(row) -> float:
    """The trade's recorded amount (unsigned), else shares times price."""
    amount = getattr(row, "amount", None)
    if amount is not None and not pd.isna(amount):
        return abs(float(amount))
    return abs(float(row.shares)) * float(row.price)


def average_cost_series(trades: pd.DataFrame, isin: str, days: pd.DatetimeIndex) -> pd.Series:
    """The average cost per share of ``isin`` over ``days`` (all accounts together); NaN
    while none is held."""
    accounts = _books(trades.assign(isin=trades["isin"].astype(str))).get(isin, {})
    cost = pd.Series(0.0, index=days)
    shares = pd.Series(0.0, index=days)
    for book in accounts.values():
        frame = pd.DataFrame(book.history, columns=["date", "cost", "shares"])
        frame = frame.groupby("date").last().reindex(days).ffill().fillna(0.0)
        cost = cost + frame["cost"]
        shares = shares + frame["shares"]
    return (cost / shares).where(shares > _EMPTY)


def period_start(period: str, end: date, first_bought: date | None = None) -> date:
    """The first day of a comparison period ending on ``end``."""
    if period == "1m":
        return (pd.Timestamp(end) - pd.DateOffset(months=1)).date()
    if period == "6m":
        return (pd.Timestamp(end) - pd.DateOffset(months=6)).date()
    if period == "ytd":
        return date(end.year, 1, 1)
    if period == "since" and first_bought is not None:
        return first_bought
    return end - timedelta(days=365)
