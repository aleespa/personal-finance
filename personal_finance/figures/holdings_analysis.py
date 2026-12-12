"""Market data for the Investments page: per-ticker returns, the performance comparison and
the correlation heatmap, from Yahoo Finance closes in each ticker's own currency."""
from datetime import date, timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import yfinance as yf

from personal_finance.figures.colors import CATEGORICAL, INK
from personal_finance.holdings import YF_DOWNLOAD_LOCK

# Closes per (tickers, start, end). Several charts and the returns need the same
# download; failed downloads are not stored so they are retried.
_PRICE_CACHE: dict[tuple[tuple[str, ...], date, date], pd.DataFrame] = {}
_PRICE_CACHE_SIZE = 16

# The most lines the comparison draws: the categorical palette has eight colours.
MAX_LINES = len(CATEGORICAL)


def _prices(tickers, start: date, end: date) -> pd.DataFrame:
    # One download at a time (holdings.YF_DOWNLOAD_LOCK); the cache check is inside, so a
    # request waiting on the same download then finds it cached.
    with YF_DOWNLOAD_LOCK:
        return _prices_unlocked(tickers, start, end)


def _prices_unlocked(tickers, start: date, end: date) -> pd.DataFrame:
    key = (tuple(sorted(set(tickers))), start, end)
    if key in _PRICE_CACHE:
        return _PRICE_CACHE[key].copy()

    # yfinance's end is exclusive
    data = yf.download(list(key[0]), start=start, end=end + timedelta(days=1), progress=False)
    if data.empty:
        return pd.DataFrame()

    prices = data["Adj Close"] if "Adj Close" in data.columns else data["Close"]
    if isinstance(prices, pd.Series):
        prices = prices.to_frame(name=key[0][0])
    prices = prices.dropna(axis=1, how="all")
    if prices.empty:
        return pd.DataFrame()

    if len(_PRICE_CACHE) >= _PRICE_CACHE_SIZE:
        _PRICE_CACHE.pop(next(iter(_PRICE_CACHE)))
    _PRICE_CACHE[key] = prices
    return prices.copy()


def _last_year_prices(tickers, end: date | None = None) -> pd.DataFrame:
    end = end or date.today()
    return _prices(tickers, end - timedelta(days=365), end)


def ticker_returns(tickers, end: date | None = None) -> dict | None:
    """Ticker -> last year's return, annualized volatility and weekly closes (for a
    sparkline); None when the download fails. A ticker without prices is left out."""
    prices = _last_year_prices(tickers, end)
    if prices.empty:
        return None
    result = {}
    for ticker in prices.columns:
        series = prices[ticker].dropna()
        series = series[series > 0]
        if len(series) < 2:
            continue
        returns = np.log(series).diff().dropna()
        weekly = series.resample("W").last().dropna()
        result[str(ticker)] = {
            "return_1y": float(series.iloc[-1] / series.iloc[0] - 1),
            "volatility_1y": float(returns.std() * np.sqrt(252)) if len(returns) > 1 else None,
            "spark": [round(float(v), 4) for v in weekly],
        }
    return result


def plot_correlation_heatmap(tickers, names: dict[str, str], end: date | None = None):
    """How the holdings' daily returns moved together over the last year: one cell per
    pair, labelled by holding name, similar holdings next to each other."""
    prices = _last_year_prices(tickers, end)
    if prices.empty:
        return None
    returns = np.log(prices[[t for t in tickers if t in prices]]).diff().dropna(how="all")
    corr = returns.corr()
    if corr.empty:
        return None
    # Order by the first principal component, so holdings that move together sit together.
    values = corr.fillna(0).to_numpy()
    order = np.argsort(np.linalg.eigh(values)[1][:, -1])
    corr = corr.iloc[order, order]
    shown = corr.where(~np.eye(len(corr), dtype=bool))
    labels = [names.get(t, t) for t in corr.columns]

    fig = go.Figure(go.Heatmap(
        z=shown.to_numpy(),
        x=labels,
        y=labels,
        coloraxis="coloraxis",
        text=[["" if np.isnan(v) else f"{v:.2f}" for v in row] for row in shown.to_numpy()],
        texttemplate="%{text}",
        hovertemplate="%{y} and %{x}: %{z:.2f}<extra></extra>",
        xgap=2,
        ygap=2,
    ))
    fig.update_layout(
        coloraxis=dict(cmin=-1, cmax=1, colorbar=dict(title="Correlation")),
        xaxis=dict(tickangle=-30),
        yaxis=dict(autorange="reversed"),
        margin=dict(l=160, b=120),
    )
    return fig


def plot_compare(lines: list[dict], start: date, end: date):
    """Prices indexed to 100 on the first day of the period, one line per entry of
    ``lines`` (``ticker``, ``name``, optional ``benchmark`` and ``highlight``). Each legend
    entry carries the line's return over the period; best first. None when no line has
    prices."""
    prices = _prices([line["ticker"] for line in lines], start, end)
    if prices.empty:
        return None

    traces = []
    colors = iter(CATEGORICAL)
    for line in lines:
        color = INK if line.get("benchmark") else next(colors)
        if line["ticker"] not in prices:
            continue
        series = prices[line["ticker"]].loc[pd.Timestamp(start):].dropna()
        series = series[series > 0]
        if series.empty:
            continue
        indexed = series / series.iloc[0] * 100
        change = indexed.iloc[-1] / 100 - 1
        traces.append((change, go.Scatter(
            x=indexed.index,
            y=indexed,
            mode="lines",
            name=f"{line['name']} {change:+.1%}",
            line=dict(
                color=color,
                width=3.5 if line.get("highlight") else 2,
                dash="dash" if line.get("benchmark") else "solid",
            ),
            hovertemplate=f"{line['name']}: %{{y:.1f}}<extra></extra>",
        )))
    if not traces:
        return None

    fig = go.Figure([trace for _, trace in sorted(traces, key=lambda t: -t[0])])
    # The no-change line, as a trace so the frontend themes its colour.
    fig.add_trace(go.Scatter(
        x=[pd.Timestamp(start), pd.Timestamp(end)], y=[100, 100], mode="lines",
        line=dict(color=INK, width=1), opacity=0.35, showlegend=False, hoverinfo="skip",
    ))
    fig.update_layout(
        xaxis=dict(title="Date"),
        yaxis=dict(title="Indexed price (start = 100)"),
        legend=dict(title="Return over the period"),
        hovermode="x unified",
    )
    return fig
