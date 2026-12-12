"""The Investments page: holdings table, returns and charts, per dashboard version."""
from typing import Annotated, Literal, Optional

import pandas as pd
from fastapi import APIRouter, HTTPException, Query, Response

from personal_finance.api.models import InvestmentReturns, Investments
from personal_finance.api.routes import Version, figure_response
from personal_finance.books.version import LoadedVersion
from personal_finance.figures.holdings_analysis import (
    MAX_LINES,
    plot_compare,
    plot_correlation_heatmap,
    ticker_returns,
)
from personal_finance.figures.investment_charts import plot_holding_price, plot_portfolio_value
from personal_finance.positions import average_cost_series, period_start, positions

router = APIRouter()

_BASE = "/books/{book_id}/versions/{seq}"
Period = Literal["1m", "6m", "ytd", "1y", "since"]


def _positions(workbook: LoadedVersion) -> dict:
    # 409 rather than 404: the UI treats 404 as "Book gone, back to the Books list".
    result = positions(workbook.holdings, workbook.prices, workbook.dividends, workbook.end_date)
    if result is None:
        raise HTTPException(409, "This version has no holdings.")
    return result


def _current_tickers(workbook: LoadedVersion) -> tuple[list[str], dict[str, str]]:
    held = [p for p in _positions(workbook)["positions"] if p["status"] == "current" and p["ticker"]]
    if not held:
        raise HTTPException(409, "No current holdings to analyse.")
    return [p["ticker"] for p in held], {p["ticker"]: p["name"] for p in held}


def _price_figure(fig) -> Response:
    if fig is None:
        raise HTTPException(503, "Could not load prices.")
    return figure_response(fig)


@router.get(f"{_BASE}/investments")
def investments(workbook: Version) -> Investments:
    return Investments(as_of=workbook.end_date, **_positions(workbook))


@router.get(f"{_BASE}/investments/returns")
def investment_returns(workbook: Version) -> InvestmentReturns:
    tickers, _ = _current_tickers(workbook)
    returns = ticker_returns(tickers, end=workbook.end_date)
    if returns is None:
        raise HTTPException(503, "Could not load prices.")
    return InvestmentReturns(returns=returns)


@router.get(f"{_BASE}/charts/portfolio-value")
def portfolio_value_chart(workbook: Version) -> Response:
    if workbook.investments is None:
        raise HTTPException(409, "This version has no holdings.")
    return figure_response(plot_portfolio_value(workbook.investments))


@router.get(f"{_BASE}/charts/holding-price")
def holding_price_chart(workbook: Version, isin: str) -> Response:
    position = next((p for p in _positions(workbook)["positions"] if p["isin"] == isin), None)
    if position is None or workbook.prices is None or isin not in workbook.prices.prices:
        raise HTTPException(422, f"No holding has ISIN '{isin}'.")
    last = workbook.end_date if position["status"] == "current" else position["last_trade"]
    days = pd.date_range(position["first_bought"], last, freq="D")
    price = workbook.prices.prices[isin].reindex(days)
    average = average_cost_series(workbook.holdings, isin, days)
    return figure_response(plot_holding_price(price, average, position["trades"]))


@router.get(f"{_BASE}/charts/holdings-compare")
def holdings_compare_chart(
    workbook: Version,
    ticker: Annotated[list[str], Query()],
    period: Period = "1y",
    benchmark: Optional[str] = None,
    highlight: Optional[str] = None,
) -> Response:
    held = {p["ticker"]: p for p in _positions(workbook)["positions"] if p["ticker"]}
    unknown = [t for t in ticker if t not in held]
    if unknown:
        raise HTTPException(422, f"Not a ticker of this Book: {', '.join(unknown)}.")
    tickers = list(dict.fromkeys(ticker))
    benchmark = (benchmark or "").strip() or None
    if len(tickers) + (benchmark is not None) > MAX_LINES:
        raise HTTPException(422, f"Compare at most {MAX_LINES} lines.")
    first = min(held[t]["first_bought"] for t in tickers)
    start = period_start(period, workbook.end_date, first)
    lines = [{"ticker": t, "name": held[t]["name"], "highlight": t == highlight} for t in tickers]
    if benchmark:
        lines.append({"ticker": benchmark, "name": f"{benchmark} (benchmark)", "benchmark": True})
    return _price_figure(plot_compare(lines, start, workbook.end_date))


@router.get(f"{_BASE}/charts/holdings-correlation")
def holdings_correlation_chart(workbook: Version) -> Response:
    tickers, names = _current_tickers(workbook)
    return _price_figure(plot_correlation_heatmap(tickers, names, end=workbook.end_date))
