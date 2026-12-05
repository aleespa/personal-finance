from datetime import date, timedelta
from uuid import UUID
from typing import Annotated, Literal, Optional

import pandas as pd
import plotly.graph_objects as go
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from personal_finance.account_stats import account_entries, account_stats
from personal_finance.bank_stats import bank_rows
from personal_finance.api.models import (
    AccountCoverage,
    AccountInfo,
    AccountsTable,
    BalancesTable,
    BankRow,
    BanksTable,
    CoverageBlock,
    CoverageGap,
    CoverageTable,
    EntriesTable,
    Summary,
    VersionMeta,
)
from personal_finance.figures.account_detail import plot_account_activity, plot_account_flows
from personal_finance.books.coverage import Gap, covered_through, first_covered, gaps, uncovered_ranges
from personal_finance.figures.account_line import plot_line_chart_account_plotly
from personal_finance.figures.balance_pie_chart import plot_account_balance_pie
from personal_finance.figures.bank_colors import bank_groups, shade_meta
from personal_finance.figures.colors import OTHER
from personal_finance.figures.holdings_analysis import (
    plot_covariance_heatmap,
    plot_tickers_evolution,
)
from personal_finance.figures.holdings_pnl import plot_holdings_pnl
from personal_finance.figures.monthly_bars import plot_monthly_cumulative, plot_monthly_diff_plotly
from personal_finance.figures.stacked_accounts import plot_stacked_ts_balance_by_bank
from personal_finance.books.repository import BookNotFound, VersionNotFound
from personal_finance.books.version import LoadedVersion
from personal_finance.summary import active_tickers, compute_summary

# Endpoints are plain `def` so the blocking pandas and price-fetching work runs
# in FastAPI's thread pool instead of on the event loop.
router = APIRouter()


def current_version(request: Request, book_id: UUID, seq: int) -> LoadedVersion:
    try:
        return request.app.state.versions.get(book_id, seq)
    except BookNotFound:
        raise HTTPException(404, "Book not found.")
    except VersionNotFound:
        raise HTTPException(409, "This version doesn't exist or was undone.")
    except ValueError as error:
        # Content that the pipeline rejects can't be shown; never a 500.
        raise HTTPException(409, str(error))


Version = Annotated[LoadedVersion, Depends(current_version)]


@router.get("/books/{book_id}/versions/{seq}/meta")
def version_meta(workbook: Version) -> VersionMeta:
    mb = workbook.accounts.merged_balances
    months = mb.resample("ME").last().index
    return VersionMeta(
        book_id=workbook.book_id,
        update=workbook.seq,
        as_of=workbook.as_of or workbook.end_date,
        accounts=[
            AccountInfo(
                id=acc.account_id,
                bank=acc.bank if isinstance(acc.bank, str) else None,
                type=acc.type,
                currency=acc.currency,
                status=acc.status,
                uid=workbook.account_uids.get(acc.account_id),
            )
            for acc in workbook.accounts.values()
        ],
        date_min=mb.index.min().date(),
        date_max=mb.index.max().date(),
        years=sorted(workbook.year_data, reverse=True),
        months=[m.date() for m in sorted(months, reverse=True)],
        has_holdings="Holdings" in workbook.accounts,
    )


@router.get("/books/{book_id}/versions/{seq}/summary")
def summary(workbook: Version) -> Summary:
    flags = [
        r["flag"]
        for r in account_stats(
            workbook.accounts, workbook.holdings, workbook.coverage, workbook.end_date
        )
    ]
    return Summary(
        **compute_summary(workbook.accounts),
        accounts_with_gaps=sum(f in ("gaps", "gaps_behind") for f in flags),
        accounts_behind=sum(f in ("behind", "gaps_behind") for f in flags),
    )


@router.get("/books/{book_id}/versions/{seq}/accounts")
def accounts_table(workbook: Version) -> AccountsTable:
    return AccountsTable(
        accounts=account_stats(
            workbook.accounts, workbook.holdings, workbook.coverage, workbook.end_date
        ),
    )


@router.get("/books/{book_id}/versions/{seq}/banks")
def banks_table(workbook: Version) -> BanksTable:
    return BanksTable(rows=[BankRow(**row) for row in bank_rows(workbook)])


@router.get("/books/{book_id}/versions/{seq}/coverage")
def coverage_table(workbook: Version) -> CoverageTable:
    closed = _closed_dates(workbook)
    groups = bank_groups(workbook.accounts, workbook.bank_colors)
    return CoverageTable(
        end_date=workbook.end_date,
        accounts=[
            AccountCoverage(
                id=account_id,
                uid=workbook.coverage_uids[account_id],
                covered_from=first_covered(blocks),
                covered_through=covered_through(blocks),
                behind=closed.get(account_id) is None
                and (covered_through(blocks) or workbook.end_date) < workbook.end_date,
                # Accounts the version leaves out (no entries) aren't in any bank group.
                shade=shade_meta(groups, account_id) if account_id in groups.shade_index else (OTHER, 0, 1),
                blocks=[
                    CoverageBlock(start=b.start, end=b.end, update=b.update, vintage=b.vintage)
                    for b in blocks
                ],
                gaps=[CoverageGap(start=g.start, end=g.end, days=g.days) for g in gaps(blocks)],
            )
            for account_id, blocks in workbook.coverage.items()
        ],
    )


@router.get("/books/{book_id}/versions/{seq}/entries")
def entries_table(workbook: Version, account: str) -> EntriesTable:
    _check_account(workbook, account)
    return EntriesTable(**account_entries(workbook.accounts, account, workbook.holdings))


def _check_account(workbook: LoadedVersion, account: str) -> None:
    """422 unless ``account`` is one of the workbook's accounts ("total" isn't)."""
    if account not in workbook.accounts:
        raise HTTPException(422, f"Unknown account: {account}")


@router.get("/books/{book_id}/versions/{seq}/balances")
def balances(
    workbook: Version,
    start: Optional[date] = None,
    end: Optional[date] = None,
    accounts: Annotated[Optional[list[str]], Query()] = None,
) -> BalancesTable:
    mb = workbook.accounts.merged_balances
    if accounts is None:
        accounts = [a.account_id for a in workbook.accounts.values() if a.status == "Active"]
    unknown = [a for a in accounts if a not in workbook.accounts]
    if unknown:
        raise HTTPException(422, f"Unknown account(s): {', '.join(unknown)}")

    frame = (
        mb.loc[_ts(start):_ts(end), accounts]
        .sort_index(ascending=False)
        .rename_axis("date")
        .reset_index()
    )
    frame["date"] = frame["date"].dt.strftime("%Y-%m-%d")
    return BalancesTable(columns=list(frame.columns), rows=frame.to_dict("records"))


def _ts(value: Optional[date]) -> Optional[pd.Timestamp]:
    return pd.Timestamp(value) if value is not None else None


# --- Charts -----------------------------------------------------------------

def figure_response(fig: go.Figure) -> Response:
    # The frontend owns the theme, so drop the builder's template.
    fig.update_layout(template="none")
    return Response(fig.to_json(), media_type="application/json")


@router.get("/books/{book_id}/versions/{seq}/charts/monthly-diff")
def monthly_diff_chart(workbook: Version, year: int) -> Response:
    if year not in workbook.year_data:
        raise HTTPException(422, f"No monthly data for {year}.")
    return figure_response(plot_monthly_diff_plotly(year, workbook.year_data[year]))


@router.get("/books/{book_id}/versions/{seq}/charts/monthly-cumulative")
def monthly_cumulative_chart(workbook: Version) -> Response:
    return figure_response(plot_monthly_cumulative(workbook.year_data))


@router.get("/books/{book_id}/versions/{seq}/charts/account-line")
def account_line_chart(workbook: Version, account: str = "total", smooth: bool = True) -> Response:
    if account not in workbook.accounts.merged_balances.columns:
        raise HTTPException(422, f"Unknown account: {account}")
    return figure_response(
        plot_line_chart_account_plotly(
            workbook.accounts, account, smooth=smooth,
            uncovered=_uncovered(workbook, account),
        )
    )


def _closed_dates(workbook: LoadedVersion) -> dict[str, Optional[date]]:
    return {
        a.account_id: None if a.closed_date is None or pd.isna(a.closed_date)
        else pd.Timestamp(a.closed_date).date()
        for a in workbook.accounts.values()
    }


def _account_uncovered(workbook: LoadedVersion, account: str) -> list[Gap]:
    """A closed account is only expected to be covered until it closed."""
    closed = _closed_dates(workbook).get(account)
    until = min(closed, workbook.end_date) if closed else workbook.end_date
    return uncovered_ranges(workbook.coverage.get(account, []), until)


def _uncovered(workbook: LoadedVersion, account: str) -> list[Gap]:
    """Uncovered ranges of one account, or for "total" the union over all accounts.

    A closed account counts only until it closed, so its earlier gaps still show in the total.
    """
    if account != "total":
        return _account_uncovered(workbook, account)
    ranges = [
        g
        for acc in workbook.accounts.values()
        for g in _account_uncovered(workbook, acc.account_id)
    ]
    merged: list[Gap] = []
    for g in sorted(ranges, key=lambda g: g.start):
        if merged and g.start <= merged[-1].end + timedelta(days=1):
            if g.end > merged[-1].end:
                merged[-1] = Gap(merged[-1].start, g.end)
        else:
            merged.append(g)
    return merged


@router.get("/books/{book_id}/versions/{seq}/charts/account-flows")
def account_flows_chart(workbook: Version, account: str) -> Response:
    _check_account(workbook, account)
    return figure_response(plot_account_flows(workbook.accounts, account))


@router.get("/books/{book_id}/versions/{seq}/charts/account-activity")
def account_activity_chart(workbook: Version, account: str) -> Response:
    _check_account(workbook, account)
    return figure_response(plot_account_activity(workbook.accounts, account, workbook.holdings))


@router.get("/books/{book_id}/versions/{seq}/charts/balance-treemap")
def balance_treemap_chart(workbook: Version, month: Optional[date] = None) -> Response:
    month = month or workbook.accounts.merged_balances.index.max().date()
    try:
        fig = plot_account_balance_pie(workbook.accounts, month, workbook.bank_colors)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return figure_response(fig)


@router.get("/books/{book_id}/versions/{seq}/charts/balances-by-bank")
def balances_by_bank_chart(workbook: Version, view: Literal["bank", "account"] = "bank") -> Response:
    return figure_response(
        plot_stacked_ts_balance_by_bank(
            workbook.accounts, None, None, view=view, uncovered=_uncovered(workbook, "total"),
            colors=workbook.bank_colors,
        )
    )


@router.get("/books/{book_id}/versions/{seq}/charts/holdings-pnl")
def holdings_pnl_chart(workbook: Version) -> Response:
    if "Holdings" not in workbook.accounts:
        raise HTTPException(409, "This version has no holdings.")
    return figure_response(plot_holdings_pnl(workbook.accounts, None, None))


@router.get("/books/{book_id}/versions/{seq}/charts/holdings-correlation")
def holdings_correlation_chart(workbook: Version) -> Response:
    tickers, _ = _tickers_or_409(workbook)
    return _price_figure(plot_covariance_heatmap(tickers, end=workbook.end_date))


@router.get("/books/{book_id}/versions/{seq}/charts/holdings-evolution")
def holdings_evolution_chart(workbook: Version) -> Response:
    tickers, names = _tickers_or_409(workbook)
    return _price_figure(plot_tickers_evolution(tickers, names, end=workbook.end_date))


def _tickers_or_409(workbook: LoadedVersion) -> tuple[list[str], dict[str, str]]:
    # 409 rather than 404: the UI treats 404 as "Book gone, back to the Books list".
    tickers, names = active_tickers(workbook.holdings)
    if not tickers:
        raise HTTPException(409, "No current holdings to analyse.")
    return tickers, names


def _price_figure(fig: Optional[go.Figure]) -> Response:
    if fig is None:
        raise HTTPException(503, "Could not load prices.")
    return figure_response(fig)
