import logging
import os
import threading
from dataclasses import dataclass
from dotenv import load_dotenv
from datetime import datetime

import numpy as np
import pandas as pd
import requests
import yfinance as yf

from personal_finance.fx import to_pounds
from personal_finance.paths import data_dir

logger = logging.getLogger(__name__)

# Reading, extending and rewriting price_cache.csv is one step: versions built at the same
# time would otherwise lose each other's prices or read a half-written file.
_CACHE_LOCK = threading.Lock()
_EODHD_TIMEOUT = 30

def _calculate_invested(group: pd.DataFrame) -> pd.Series:
    """What the shares held cost at average cost, at the end of each day with a trade."""
    group = group.sort_values("date")
    average = held = 0.0
    invested = {}
    for day, shares, price in zip(group["date"], group["shares"], group["price"]):
        if shares > 0:
            average = (held * average + shares * price) / (held + shares) if held + shares > 0 else 0.0
            held += shares
        else:
            held += shares
            if held <= 1e-6:
                held = average = 0.0
        invested[day] = held * average
    return pd.Series(invested)


def _fetch_from_yf(yf_name: str, start_date: datetime, end_date: datetime) -> pd.Series:
    try:
        t = yf.Ticker(yf_name)
        # Add 1 day to end_date to ensure inclusive fetching
        data = t.history(start=start_date, end=end_date + pd.Timedelta(days=1))
        if data.empty:
            return pd.Series(dtype=float)
            
        data.index = data.index.tz_localize(None).normalize()
        series = data["Close"]
        
        return to_pounds(series, t.fast_info.get("currency", "GBP"))
    except Exception as e:
        logger.warning(f"YF fetch failed for {yf_name}: {e}")
        return pd.Series(dtype=float)


def _fetch_from_eodhd(isin: str, start_date: datetime, end_date: datetime) -> pd.Series:
    load_dotenv()
    api_key = os.environ.get("EODHD_API_KEY")
    if not api_key:
        return pd.Series(dtype=float)
        
    try:
        search_url = f"https://eodhd.com/api/search/{isin}?api_token={api_key}&fmt=json"
        search_resp = requests.get(search_url, timeout=_EODHD_TIMEOUT)
        search_resp.raise_for_status()
        search_data = search_resp.json()
        if not search_data:
            return pd.Series(dtype=float)
            
        eod_ticker = search_data[0]["Code"] + "." + search_data[0]["Exchange"]
        currency = search_data[0].get("Currency", "GBP")
        
        eod_url = f"https://eodhd.com/api/eod/{eod_ticker}?from={start_date.strftime('%Y-%m-%d')}&to={end_date.strftime('%Y-%m-%d')}&api_token={api_key}&fmt=json"
        eod_resp = requests.get(eod_url, timeout=_EODHD_TIMEOUT)
        eod_resp.raise_for_status()
        eod_data = eod_resp.json()
        
        if not eod_data:
            return pd.Series(dtype=float)
            
        df = pd.DataFrame(eod_data)
        df["date"] = pd.to_datetime(df["date"])
        df.set_index("date", inplace=True)
        series = df["adjusted_close"] if "adjusted_close" in df.columns else df["close"]
        
        return to_pounds(series, currency)
    except Exception as e:
        # Not the message: it holds the URL, and that holds the API key.
        status = getattr(getattr(e, "response", None), "status_code", None)
        logger.warning(f"EODHD fetch failed for ISIN {isin}: {type(e).__name__}{f' {status}' if status else ''}")
        return pd.Series(dtype=float)


def _get_required_dates(group: pd.DataFrame, end_date: datetime) -> pd.DatetimeIndex:
    daily_shares = group.groupby("date")["shares"].sum()
    first_date = daily_shares.index.min()
    full_range = pd.date_range(first_date, end_date, freq="D")
    
    cum_shares = daily_shares.reindex(full_range, fill_value=0).cumsum()
    # Epsilon for float comparisons
    required = cum_shares[cum_shares > 1e-6].index
    
    tx_dates = daily_shares[daily_shares != 0].index
    required = required.union(tx_dates)
    
    return required.sort_values()


def _get_contiguous_ranges(dates: pd.DatetimeIndex, max_gap_days: int = 7) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """(first, last) of each run of sorted dates with no gap of more than ``max_gap_days``."""
    if len(dates) == 0:
        return []
    breaks = np.flatnonzero(np.diff(dates) > pd.Timedelta(days=max_gap_days))
    return list(zip(dates[[0, *(breaks + 1)]], dates[[*breaks, -1]]))


@dataclass
class PriceHistory:
    """Daily GBP prices per ISIN, as the valuation uses them."""
    # From the first trade to the end date, one column per ISIN. Gaps are filled forward
    # from the last market price, then (before any market price) with the trade price.
    prices: pd.DataFrame
    # ISIN -> the last day with a market price on or before the end date; None when every
    # price is a trade price.
    market_through: dict[str, pd.Timestamp | None]


def market_prices(trades: pd.DataFrame, end_date: datetime) -> dict[str, pd.Series]:
    """Known GBP market prices by day for each ISIN in ``trades`` (date, isin, yf_name, shares,
    price), NaN on days without one: from ``price_cache.csv``, then yfinance, then EODHD, for the
    days the shares are held. The slow part of a valuation, so a version calls it once."""
    trades = _normalized(trades)
    with _CACHE_LOCK:
        return _market_prices(trades, end_date)


def _normalized(trades: pd.DataFrame) -> pd.DataFrame:
    return trades.assign(date=pd.to_datetime(trades["date"]).dt.normalize(), isin=trades["isin"].astype(str))


def _market_prices(trades: pd.DataFrame, end_date: datetime) -> dict[str, pd.Series]:
    cache_path = data_dir() / "price_cache.csv"
    if cache_path.exists():
        cache = pd.read_csv(cache_path, parse_dates=["date"])
    else:
        cache = pd.DataFrame({"date": pd.Series(dtype="datetime64[ns]"), "isin": pd.Series(dtype=str),
                              "close": pd.Series(dtype=float)})
    wanted = cache[cache["isin"].isin(trades["isin"].unique())]
    cached = {isin: rows.set_index("date")["close"] for isin, rows in wanted.groupby("isin")}
    nothing = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    prices, new_rows = {}, []

    for isin, group in trades.groupby("isin"):
        known = cached.get(isin, nothing)
        known = known[~known.index.duplicated(keep="last")]
        missing = _get_required_dates(group, end_date).difference(known.index)
        if not missing.empty:
            tickers = group["yf_name"].dropna()
            fetched, failed = _fetch_missing(isin, tickers.iloc[0] if len(tickers) else None, missing)
            # A day the source answered without a price (a weekend) is never asked for again. When
            # nothing came back, the source may just be down or blocking us, so ask next time.
            unpriced = missing.difference(fetched.index).difference(failed)
            for series in (fetched, pd.Series(np.nan, index=unpriced)):
                if not series.empty:
                    new_rows.append(pd.DataFrame({"date": series.index, "isin": isin, "close": series.to_numpy()}))
            if not fetched.empty:
                known = pd.concat([known[~known.index.isin(fetched.index)], fetched])
        prices[isin] = known.sort_index()

    if new_rows:
        updated = pd.concat([f for f in (cache, *new_rows) if len(f)], ignore_index=True)
        updated = updated.drop_duplicates(subset=["date", "isin"], keep="last")
        # Replaced in one go, so stopping the server can't leave half a file.
        partial = cache_path.with_suffix(".tmp")
        updated.sort_values(["isin", "date"]).to_csv(partial, index=False)
        os.replace(partial, cache_path)
    return prices


def _fetch_missing(isin: str, ticker: str | None, missing: pd.DatetimeIndex) -> tuple[pd.Series, pd.DatetimeIndex]:
    """Downloaded prices for the missing days, and the days for which no source answered."""
    fetched, failed = [], pd.DatetimeIndex([])
    for start, end in _get_contiguous_ranges(missing):
        prices = _fetch_from_yf(ticker, start, end) if ticker else pd.Series(dtype=float)
        if prices.empty:
            prices = _fetch_from_eodhd(isin, start, end)
        if prices.empty:
            logger.warning(f"Could not fetch prices from YF or EODHD for ISIN {isin} between {start.date()} and {end.date()}.")
            failed = failed.union(missing[(missing >= start) & (missing <= end)])
        else:
            fetched.append(prices)
    if not fetched:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([])), failed
    found = pd.concat(fetched)
    return found[~found.index.duplicated(keep="last")], failed


def price_history(
    trades: pd.DataFrame, end_date: datetime, market: dict[str, pd.Series] | None = None
) -> PriceHistory:
    """Prices for the ISINs in ``trades`` for every day from the first trade to ``end_date``.
    ``market`` are the prices from ``market_prices``, looked up here when not given."""
    if market is None:
        market = market_prices(trades, end_date)
    trades = _normalized(trades)
    prices, market_through = {}, {}
    for isin, group in trades.groupby("isin"):
        days = pd.date_range(group["date"].min(), end_date, freq="D")
        known = market[isin]
        real = known.loc[: pd.Timestamp(end_date)].dropna()
        market_through[isin] = real.index[-1] if len(real) else None
        # Fill gaps forward, including those where nothing was held, then use the trade prices
        # for days before the first market price.
        filled = known.reindex(days).ffill()
        if filled.isna().any():
            paid = group.set_index("date")["price"]
            filled = filled.fillna(paid[~paid.index.duplicated(keep="last")].reindex(days).ffill())
        prices[isin] = filled.bfill()
    days = pd.date_range(trades["date"].min(), end_date, freq="D")
    return PriceHistory(pd.DataFrame(prices).reindex(days).ffill(), market_through)


def get_historical_holdings(
    table: pd.DataFrame,
    end_date: datetime | None = None,
    market: dict[str, pd.Series] | None = None,
) -> pd.DataFrame:
    """The daily valuation of the trades in ``table``. ``market`` as in ``price_history``."""
    if end_date is None:
        end_date = datetime.now()

    table = _normalized(table)
    date_range = pd.date_range(table["date"].min(), end_date, freq="D")
    isin_names = table.groupby("isin")["full_name"].first().to_dict()
    price_data = price_history(table, end_date, market).prices

    # Calculate historical shares per ISIN
    holdings = (
        table.groupby(["isin", "date"])["shares"]
        .sum()
        .groupby(level=0)
        .cumsum()
        .reset_index()
        .pivot(index="date", columns="isin", values="shares")
        .reindex(date_range)
        .ffill()
        .fillna(0)
    )

    # Calculate historical invested amount per ISIN
    invested = (
        pd.DataFrame({isin: _calculate_invested(group) for isin, group in table.groupby("isin")})
        .reindex(date_range)
        .ffill()
        .fillna(0)
    )

    valuation_matrix = holdings.mul(price_data)
    unrealized_matrix = valuation_matrix - invested

    val_df = valuation_matrix.rename(columns=lambda x: f"{isin_names.get(x, x)}_valuation")
    inv_df = invested.rename(columns=lambda x: f"{isin_names.get(x, x)}_invested")
    
    output = (
        pd.concat([unrealized_matrix, val_df, inv_df], axis=1)
        .assign(**{
            "balance": invested.sum(axis=1),
            "valuation": valuation_matrix.sum(axis=1),
            "transaction_number": np.arange(1, 1+len(holdings))
        })
        .rename(columns=isin_names)
        .rename_axis("date")
        .reset_index()
    )
    if os.environ.get("PF_DEBUG"):
        output.to_csv(data_dir() / "holdings.csv")

    return output


def combine_investments(frames: list[pd.DataFrame]) -> pd.DataFrame | None:
    """Several accounts' valuation frames as one: summed column by column over the union of
    their days (an account adds 0 before its first trade); the same asset in two accounts
    adds up under its one name. None when there are no frames."""
    if not frames:
        return None
    indexed = [
        f.drop(columns="transaction_number", errors="ignore")
        .assign(date=pd.to_datetime(f["date"]))
        .set_index("date")
        for f in frames
    ]
    days = indexed[0].index
    for frame in indexed[1:]:
        days = days.union(frame.index)
    total = None
    for frame in indexed:
        frame = frame.reindex(days).fillna(0.0)
        total = frame if total is None else total.add(frame, fill_value=0.0)
    return total.sort_index().rename_axis("date").reset_index()
