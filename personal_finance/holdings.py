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

from personal_finance.paths import data_dir

logger = logging.getLogger(__name__)

# yf.download keeps its results in module-level state, so two downloads at once (several
# requests of a page in the thread pool) mix up their columns. Every yf.download holds this.
YF_DOWNLOAD_LOCK = threading.Lock()

# Reading, extending and rewriting price_cache.csv is one step: versions built at the same
# time would otherwise lose each other's prices or read a half-written file.
_CACHE_LOCK = threading.Lock()
_EODHD_TIMEOUT = 30

def _calculate_invested(group: pd.DataFrame) -> pd.Series:
    group = group.sort_values("date")
    avg_cost = 0.0
    current_shares = 0.0
    
    records = []
    for _, row in group.iterrows():
        shares_transacted = row["shares"]
        price = row["price"]
        date = row["date"]
        
        if shares_transacted > 0:
            total_cost = (current_shares * avg_cost) + (shares_transacted * price)
            current_shares += shares_transacted
            avg_cost = total_cost / current_shares if current_shares > 0 else 0
        else:
            current_shares += shares_transacted
            if current_shares <= 1e-6:
                current_shares = 0
                avg_cost = 0
                
        records.append({"date": date, "invested": current_shares * avg_cost})
        
    return pd.DataFrame(records).groupby("date")["invested"].last()

def _fetch_from_yf(yf_name: str, start_date: datetime, end_date: datetime) -> pd.Series:
    try:
        t = yf.Ticker(yf_name)
        # Add 1 day to end_date to ensure inclusive fetching
        data = t.history(start=start_date, end=end_date + pd.Timedelta(days=1))
        if data.empty:
            return pd.Series(dtype=float)
            
        data.index = data.index.tz_localize(None).normalize()
        series = data["Close"]
        
        currency = t.fast_info.get("currency", "GBP")
        if currency == "GBp":
            series = series / 100
        elif currency and currency != "GBP":
            fx_ticker = f"{currency}GBP=X"
            with YF_DOWNLOAD_LOCK:
                fx_data = yf.download(fx_ticker, start=start_date, end=end_date + pd.Timedelta(days=1), progress=False)
            if not fx_data.empty:
                fx_series = fx_data["Adj Close"] if "Adj Close" in fx_data.columns else fx_data["Close"]
                if isinstance(fx_series, pd.DataFrame):
                    fx_series = fx_series.iloc[:, 0]
                fx_series.index = fx_series.index.tz_localize(None).normalize()
                fx_series = fx_series.reindex(series.index).ffill().bfill()
                series = series * fx_series
                
        return series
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
        
        if currency == "GBX":
            series = series / 100
        elif currency and currency != "GBP":
            fx_ticker = f"{currency}GBP=X"
            with YF_DOWNLOAD_LOCK:
                fx_data = yf.download(fx_ticker, start=start_date, end=end_date + pd.Timedelta(days=1), progress=False)
            if not fx_data.empty:
                fx_series = fx_data["Adj Close"] if "Adj Close" in fx_data.columns else fx_data["Close"]
                if isinstance(fx_series, pd.DataFrame):
                    fx_series = fx_series.iloc[:, 0]
                fx_series.index = fx_series.index.tz_localize(None).normalize()
                fx_series = fx_series.reindex(series.index).ffill().bfill()
                series = series * fx_series
                
        return series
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


def _get_contiguous_ranges(dates: pd.DatetimeIndex, max_gap_days: int = 7):
    if len(dates) == 0:
        return []
    
    ranges = []
    start_date = dates[0]
    diffs = dates.to_series().diff()
    
    for i in range(1, len(dates)):
        if diffs.iloc[i].days > max_gap_days:
            end_date = dates[i-1]
            ranges.append((start_date, end_date))
            start_date = dates[i]
            
    ranges.append((start_date, dates[-1]))
    return ranges


@dataclass
class PriceHistory:
    """Daily GBP prices per ISIN, as the valuation uses them."""
    # From the first trade to the end date, one column per ISIN. Gaps are filled forward
    # from the last market price, then (before any market price) with the trade price.
    prices: pd.DataFrame
    # ISIN -> the last day with a market price on or before the end date; None when every
    # price is a trade price.
    market_through: dict[str, pd.Timestamp | None]


def price_history(table: pd.DataFrame, end_date: datetime) -> PriceHistory:
    """Prices for the ISINs in ``table`` (trades: date, isin, yf_name, shares, price), from
    ``price_cache.csv``, then yfinance, then EODHD, for the days they are held."""
    with _CACHE_LOCK:
        return _price_history(table, end_date)


def _price_history(table: pd.DataFrame, end_date: datetime) -> PriceHistory:
    table = table.assign(date=pd.to_datetime(table["date"]).dt.normalize(), isin=table["isin"].astype(str))
    date_range = pd.date_range(table["date"].min(), end_date, freq="D")

    cache_path = data_dir() / "price_cache.csv"
    if os.path.exists(cache_path):
        cache_df = pd.read_csv(cache_path, parse_dates=["date"])
    else:
        cache_df = pd.DataFrame(columns=["date", "isin", "close"])
        
    cache_df["date"] = pd.to_datetime(cache_df["date"])
    price_data_dict = {}
    market_through = {}
    new_data_list = []
    
    for isin, group in table.groupby("isin"):
        asset_start_date = group["date"].min()
        full_range = pd.date_range(asset_start_date, end_date, freq="D")
        required_dates = _get_required_dates(group, end_date)
        
        merged_series = pd.Series(dtype=float)
        
        if isin in cache_df["isin"].values:
            asset_cache = cache_df[cache_df["isin"] == isin].copy()
            asset_cache.set_index("date", inplace=True)
            merged_series = asset_cache["close"]
            
            # In case cache has duplicates, keep last
            merged_series = merged_series[~merged_series.index.duplicated(keep="last")]
        
        missing_dates = required_dates.difference(merged_series.index)
        
        if not missing_dates.empty:
            yf_names = group["yf_name"].dropna().unique()
            primary_yf_name = yf_names[0] if len(yf_names) > 0 else None
            
            all_fetched = pd.Series(dtype=float)
            failed_dates = pd.DatetimeIndex([])
            
            for block_start, block_end in _get_contiguous_ranges(missing_dates, max_gap_days=7):
                fetched_prices = pd.Series(dtype=float)
                if primary_yf_name:
                    fetched_prices = _fetch_from_yf(primary_yf_name, block_start, block_end)
                    
                if fetched_prices.empty:
                    fetched_prices = _fetch_from_eodhd(isin, block_start, block_end)
                    
                if fetched_prices.empty:
                    logger.warning(f"Could not fetch prices from YF or EODHD for ISIN {isin} between {block_start.date()} and {block_end.date()}.")
                    failed_dates = failed_dates.union(
                        missing_dates[(missing_dates >= block_start) & (missing_dates <= block_end)]
                    )
                else:
                    all_fetched = pd.concat([all_fetched, fetched_prices])

            if not all_fetched.empty:
                all_fetched = all_fetched[~all_fetched.index.duplicated(keep="last")]
                merged_series = pd.concat([merged_series, all_fetched])
                merged_series = merged_series[~merged_series.index.duplicated(keep="last")]
                
                new_data = all_fetched.reset_index()
                new_data.columns = ["date", "close"]
                new_data["isin"] = isin
                new_data_list.append(new_data)

            # A day the source answered without a price (a weekend) is never asked for again. When
            # nothing came back, the source may just be down or blocking us, so ask next time.
            unfetched_dates = missing_dates.difference(all_fetched.index).difference(failed_dates)
            if not unfetched_dates.empty:
                unfetched_data = pd.DataFrame({
                    "date": unfetched_dates,
                    "isin": isin,
                    "close": np.nan
                })
                new_data_list.append(unfetched_data)

        known = merged_series.sort_index().loc[: pd.Timestamp(end_date)].dropna()
        market_through[isin] = known.index[-1] if len(known) else None
                
        # Forward fill over the full possible range. This perfectly carries cache NaNs 
        # as well as bridging any gaps where there was no holding.
        merged_series = merged_series.reindex(full_range).ffill()
        
        # Fallback to cost basis for remaining NaNs
        if merged_series.isna().any():
            cost_series = group.set_index("date")["price"]
            cost_series = cost_series[~cost_series.index.duplicated(keep="last")].reindex(full_range).ffill()
            merged_series = merged_series.fillna(cost_series)
            
        merged_series = merged_series.bfill()
        price_data_dict[isin] = merged_series
        
    price_data = pd.DataFrame(price_data_dict).reindex(date_range).ffill()
    
    if new_data_list:
        new_data_df = pd.concat(new_data_list, ignore_index=True)
        updated_cache = pd.concat([cache_df, new_data_df], ignore_index=True)
        updated_cache.drop_duplicates(subset=["date", "isin"], keep="last", inplace=True)
        # Replaced in one go, so stopping the server can't leave half a file.
        partial = cache_path.with_suffix(".tmp")
        updated_cache.sort_values(["isin", "date"]).to_csv(partial, index=False)
        os.replace(partial, cache_path)

    return PriceHistory(price_data, market_through)


def get_historical_holdings(
    table: pd.DataFrame,
    end_date: datetime = None
) -> pd.DataFrame:
    if end_date is None:
        end_date = datetime.now()

    table = table.assign(Date=pd.to_datetime(table["date"]))
    table["date"] = pd.to_datetime(table["date"]).dt.normalize()
    start_date = table["date"].min()
    date_range = pd.date_range(start_date, end_date, freq="D")
    
    table["isin"] = table["isin"].astype(str)
    isin_names = table.groupby("isin")["full_name"].first().to_dict()
    price_data = price_history(table, end_date).prices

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
    invested_series_list = []
    for isin, group in table.groupby("isin"):
        s = _calculate_invested(group)
        s.name = isin
        invested_series_list.append(s)
        
    invested_df = pd.concat(invested_series_list, axis=1) if invested_series_list else pd.DataFrame()
    invested = (
        invested_df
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
