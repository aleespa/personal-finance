"""Coverage timelines: one bar segment per block, gaps and the stretch not yet covered."""
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go

from personal_finance.books.content import BlockRecord
from personal_finance.books.coverage import Gap, covered_through, gaps
from personal_finance.figures.colors import NEGATIVE, OTHER, SEQUENTIAL

_DAY_MS = 86_400_000
_DAY = timedelta(days=1)
# Shading of uncovered periods behind balance charts; one value for every chart that shades them.
# 0.18 keeps the shading visible on the dark surface as well as the light one.
UNCOVERED_OPACITY = 0.18
# Lowest vintage rank: the oldest vintage still stands out from the surface. Must match
# VINTAGE_FLOOR in web/src/app/shared/chart-theme.ts.
VINTAGE_FLOOR = 0.35


def shade_uncovered(fig: go.Figure, uncovered: list[Gap] | None) -> None:
    """Shade each uncovered range (whole days) across the plot, behind the data."""
    for gap in uncovered or []:
        fig.add_shape(
            type="rect", xref="x", yref="paper", y0=0, y1=1,
            x0=pd.Timestamp(gap.start), x1=pd.Timestamp(gap.end) + pd.Timedelta(days=1),
            fillcolor=OTHER, opacity=UNCOVERED_OPACITY, line=dict(width=0), layer="below",
        )


def _fmt(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def vintage_ranks(vintages: set[date | None]) -> dict[date | None, float]:
    """Rank vintages onto [VINTAGE_FLOOR, 1]: oldest at the floor, newest 1; one vintage is 1,
    no vintage (unknown) the floor.

    The frontend maps the rank onto the theme's sequential scale, so the newest is the most
    prominent in either theme. The legend ranks the same way (``vintageRanks`` in chart-theme.ts).
    """
    known = sorted(v for v in vintages if v is not None)
    ranks: dict[date | None, float] = {None: VINTAGE_FLOOR}
    for i, v in enumerate(known):
        step = i / (len(known) - 1) if len(known) > 1 else 1.0
        ranks[v] = VINTAGE_FLOOR + (1 - VINTAGE_FLOOR) * step
    return ranks


def _segment(fig, row: str, name: str, start: date, end: date, colour: str, hover: str,
             pattern: str = "", meta=None, rank: float | None = None) -> None:
    marker = dict(color=colour, pattern=dict(shape=pattern), line=dict(width=0))
    if rank is not None:
        marker.update(
            color=[rank], cmin=0, cmax=1, showscale=False,
            colorscale=[[0, SEQUENTIAL[0]], [1, SEQUENTIAL[1]]],
        )
    fig.add_trace(go.Bar(
        orientation="h",
        y=[row],
        base=[start.isoformat()],
        x=[((end - start).days + 1) * _DAY_MS],
        name=name,
        marker=marker,
        hovertext=[hover],
        hoverinfo="text",
        showlegend=False,
        meta=meta,
    ))


def _add_row(
    fig, row: str, blocks: list[BlockRecord], end_date: date, ranks, closed: date | None = None
) -> None:
    for b in sorted(blocks, key=lambda b: (b.start, b.end)):
        if b.assumed:
            origin = "assumed"
        else:
            origin = f"added {_fmt(b.vintage)}" if b.vintage else "added"
        _segment(
            fig, row, "block", b.start, b.end, "",
            f"{_fmt(b.start)} to {_fmt(b.end)} ({origin})",
            pattern="/" if b.assumed else "", meta="sequential", rank=ranks[b.vintage],
        )
    for g in gaps(blocks):
        _segment(fig, row, "gap", g.start, g.end, NEGATIVE,
                 f"Gap {_fmt(g.start)} to {_fmt(g.end)} ({g.days} days)")
    through = covered_through(blocks)
    if closed is None and through is not None and end_date > through:
        _segment(fig, row, "behind", through + _DAY, end_date, OTHER,
                 f"Not covered since {_fmt(through)}")


def _figure(
    rows: dict[str, list[BlockRecord]], end_date: date, height: int,
    closed: dict[str, date | None] | None = None,
) -> go.Figure:
    closed = closed or {}
    ranks = vintage_ranks({b.vintage for blocks in rows.values() for b in blocks})
    fig = go.Figure()
    for row, blocks in rows.items():
        _add_row(fig, row, blocks, end_date, ranks, closed.get(row))
    fig.update_layout(barmode="overlay", bargap=0.3, height=height, hovermode="closest")
    fig.update_xaxes(type="date", showgrid=True)
    fig.update_yaxes(
        autorange="reversed", categoryorder="array", categoryarray=list(rows), type="category"
    )
    return fig


def plot_account_coverage(
    blocks: list[BlockRecord], end_date: date, account_id: str, closed_date: date | None = None
) -> go.Figure:
    """Timeline of one account's blocks, gaps and the stretch up to ``end_date`` not covered."""
    return _figure({account_id: blocks}, end_date, 160, {account_id: closed_date})


def plot_coverage(
    coverage: dict[str, list[BlockRecord]], end_date: date,
    closed: dict[str, date | None] | None = None,
) -> go.Figure:
    """One timeline row per account, vintages ranked across all accounts."""
    return _figure(coverage, end_date, max(160, 40 * len(coverage) + 80), closed)
