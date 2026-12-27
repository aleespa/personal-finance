"""Daily exchange rates to pounds, from Yahoo Finance.

Rates are cached in ``fx_rates.csv`` next to the price cache. A missing rate is never
taken as 1: a day without one uses the last known rate, and a currency without any has no
column in ``FxRates.rates``.
"""
import logging
import os
import threading
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import yfinance as yf

from personal_finance.paths import data_dir

logger = logging.getLogger(__name__)

BASE = "GBP"
SYMBOLS = {"GBP": "£", "EUR": "€", "USD": "US$", "MXN": "MX$"}  # as the browser writes them in en-GB

# yf.download keeps its results in module-level state, so two downloads at once (several
# requests of a page in the thread pool) mix up their columns. Every yf.download holds this.
YF_DOWNLOAD_LOCK = threading.Lock()

# Covers the whole read, fetch and rewrite of fx_rates.csv.
_CACHE_LOCK = threading.Lock()
# Downloads start this many days early, so a range of only weekend days still gets an answer
# and an empty one means the download failed. Also how long a rate can take to be published.
_MARGIN = pd.Timedelta(days=7)


def symbol(currency: str) -> str:
    return SYMBOLS.get(currency, f"{currency} ")


@dataclass
class FxRates:
    """Pounds per unit of each currency, for every day asked for."""
    # Days without a rate carry the last one forward; days before the first rate use the first.
    rates: pd.DataFrame
    through: dict[str, pd.Timestamp] = field(default_factory=dict)  # last day with a real rate
    since: dict[str, pd.Timestamp] = field(default_factory=dict)  # first day with a real rate
    # Currencies whose download returned nothing this time.
    failed: frozenset[str] = frozenset()

    def get(self, currency: str) -> pd.Series | None:
        """The currency's daily rates, or None when there are none at all."""
        return self.rates[currency] if currency in self.rates else None


def daily_rates(currencies, start, end) -> FxRates:
    """Rates for every day from ``start`` to ``end``, from the cache, then Yahoo Finance."""
    days = pd.date_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize(), freq="D")
    wanted = sorted(set(currencies) - {BASE})
    if not wanted or days.empty:
        return FxRates(pd.DataFrame(index=days))
    with _CACHE_LOCK:
        return _daily_rates(wanted, days)


def _daily_rates(currencies: list[str], days: pd.DatetimeIndex) -> FxRates:
    path = data_dir() / "fx_rates.csv"
    if path.exists():
        cache = pd.read_csv(path, parse_dates=["date"])
    else:
        cache = pd.DataFrame({"date": pd.Series(dtype="datetime64[ns]"), "currency": pd.Series(dtype=str),
                              "rate": pd.Series(dtype=float)})
    columns, through, since, failed, new = {}, {}, {}, set(), []

    for currency in currencies:
        known = cache[cache["currency"] == currency].set_index("date")["rate"]
        missing = days.difference(known.index)
        if len(missing):
            fetched = _fetch(currency, missing[0] - _MARGIN, missing[-1])
            fetched = fetched[(fetched > 0) & np.isfinite(fetched)]
            if fetched.empty:
                failed.add(currency)
                logger.warning(f"Could not fetch {currency} exchange rates up to {missing[-1].date()}.")
            else:
                # A day Yahoo answered without a rate (a weekend) isn't asked for again, unless
                # it is so recent that its rate may still come.
                settled = max(fetched.index.max(), pd.Timestamp.now().normalize() - _MARGIN)
                blank = missing[missing <= settled].difference(fetched.index)
                fetched = pd.concat([fetched, pd.Series(np.nan, index=blank, dtype=float)])
                # Today's rate still moves, so it is used but not kept.
                final = fetched[fetched.index < pd.Timestamp.now().normalize()]
                new.append(pd.DataFrame({"date": final.index, "currency": currency, "rate": final.to_numpy()}))
                known = fetched.combine_first(known)
        real = known.dropna().sort_index()
        # Up to the last day only: an old version doesn't use later rates.
        until = real.loc[: days[-1]]
        if until.empty:
            until = real.iloc[:1]
        if until.empty:
            continue
        columns[currency] = until.reindex(until.index.union(days)).ffill().bfill().reindex(days)
        through[currency], since[currency] = until.index[-1], until.index[0]

    if new:
        updated = pd.concat([f for f in (cache, *new) if len(f)], ignore_index=True)
        updated = updated.drop_duplicates(subset=["date", "currency"], keep="last")
        # Replaced in one go, so stopping the server can't leave half a file.
        partial = path.with_suffix(".tmp")
        updated.sort_values(["currency", "date"]).to_csv(partial, index=False)
        os.replace(partial, path)
    return FxRates(pd.DataFrame(columns, index=days), through, since, frozenset(failed))


def _fetch(currency: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """Pounds per unit on the days Yahoo has a rate for; empty when the download fails.

    Asks for units per pound and inverts: Yahoo rounds rates to a few decimals, which
    would cost a currency worth a few pence most of its digits.
    """
    try:
        with YF_DOWNLOAD_LOCK:
            data = yf.download(
                f"{BASE}{currency}=X", start=start, end=end + pd.Timedelta(days=1), progress=False,
            )
        if data is None or data.empty:
            return pd.Series(dtype=float)
        close = data["Close"]
        if isinstance(close, pd.DataFrame):
            close = close.iloc[:, 0]
        close.index = close.index.tz_localize(None).normalize()
        close = close[~close.index.duplicated(keep="last")].dropna()
        return 1 / close[close > 0]
    except Exception as e:
        logger.warning(f"Exchange rate download failed for {currency}: {e}")
        return pd.Series(dtype=float)


def to_pounds(prices: pd.Series, currency: str | None) -> pd.Series:
    """Prices by day in ``currency`` (Yahoo's or EODHD's code) in pounds; empty when there is
    no rate, so an unconverted price is never taken for pounds."""
    if prices.empty or not currency or currency == BASE:
        return prices
    if currency in ("GBp", "GBX"):
        return prices / 100
    rate = daily_rates([currency], prices.index.min(), prices.index.max()).get(currency)
    return pd.Series(dtype=float) if rate is None else prices * rate.reindex(prices.index)


def describe(accounts) -> dict[str, list[str]]:
    """``{"rates": [...], "warnings": [...]}``: the rate each foreign currency had on the last
    day, and what readers of the totals must know. ``accounts`` is an ``AccountList`` with
    balances."""
    by_currency: dict[str, list[str]] = {}
    warnings = []
    for account in accounts.values():
        if account.balance_currency != BASE:
            by_currency.setdefault(account.balance_currency, []).append(account.account_id)
        elif account.currency != BASE:
            warnings.append(
                f"{account.account_id} is in {account.currency} but holds investments, which can't "
                "be converted yet. Its amounts count as pounds."
            )
    fx, lines = accounts.rates, []
    for currency in sorted(by_currency):
        names = ", ".join(by_currency[currency])
        rate = fx.get(currency)
        if rate is None:
            warnings.append(f"No {currency} exchange rate could be downloaded. Not in the totals: {names}.")
            continue
        through, since = fx.through[currency], fx.since[currency]
        lines.append(f"{symbol(currency)}1 = £{rate.iloc[-1]:.4f} on {through.day} {through:%b %Y}")
        if (rate.index[-1] - through) > _MARGIN:
            warnings.append(
                f"The latest {currency} exchange rate is from {through.day} {through:%b %Y}. Later days use it too."
            )
        first = min(pd.Timestamp(accounts[a].transactions["date"].min()) for a in by_currency[currency])
        if since - first > _MARGIN:
            warnings.append(
                f"{currency} exchange rates start on {since.day} {since:%b %Y}. Earlier days use that rate."
            )
    return {"rates": lines, "warnings": warnings}
