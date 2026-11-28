"""Coverage timelines: one bar segment per block, gaps and the stretch not yet covered."""
from datetime import date, timedelta

import plotly.graph_objects as go

from personal_finance.books.content import BlockRecord
from personal_finance.books.coverage import covered_through, gaps
from personal_finance.figures.colors import NEGATIVE, OTHER, SEQUENTIAL

_DAY_MS = 86_400_000
_DAY = timedelta(days=1)


def _fmt(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _mix(low: str, high: str, t: float) -> str:
    a = [int(low[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(high[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def vintage_colours(vintages: set[date | None]) -> dict[date | None, str]:
    """Interpolate the sequential scale by vintage rank: oldest lightest, newest darkest."""
    known = sorted(v for v in vintages if v is not None)
    colours: dict[date | None, str] = {None: SEQUENTIAL[0]}
    for i, v in enumerate(known):
        colours[v] = _mix(*SEQUENTIAL, i / (len(known) - 1)) if len(known) > 1 else SEQUENTIAL[1]
    return colours


def _segment(fig, row: str, name: str, start: date, end: date, colour: str, hover: str,
             pattern: str = "", meta=None) -> None:
    fig.add_trace(go.Bar(
        orientation="h",
        y=[row],
        base=[start.isoformat()],
        x=[((end - start).days + 1) * _DAY_MS],
        name=name,
        marker=dict(color=colour, pattern=dict(shape=pattern, fgcolor="#ffffff"), line=dict(width=0)),
        hovertext=[hover],
        hoverinfo="text",
        showlegend=False,
        meta=meta,
    ))


def _add_row(fig, row: str, blocks: list[BlockRecord], end_date: date, colours) -> None:
    for b in sorted(blocks, key=lambda b: (b.start, b.end)):
        if b.assumed:
            origin = "assumed"
        else:
            origin = f"added {_fmt(b.vintage)}" if b.vintage else "added"
        _segment(
            fig, row, "block", b.start, b.end, colours[b.vintage],
            f"{_fmt(b.start)} to {_fmt(b.end)} ({origin})",
            pattern="/" if b.assumed else "", meta="sequential",
        )
    for g in gaps(blocks):
        _segment(fig, row, "gap", g.start, g.end, NEGATIVE,
                 f"Gap {_fmt(g.start)} to {_fmt(g.end)} ({g.days} days)")
    through = covered_through(blocks)
    if through is not None and end_date > through:
        _segment(fig, row, "behind", through + _DAY, end_date, OTHER,
                 f"Not covered since {_fmt(through)}")


def _figure(rows: dict[str, list[BlockRecord]], end_date: date, height: int) -> go.Figure:
    colours = vintage_colours({b.vintage for blocks in rows.values() for b in blocks})
    fig = go.Figure()
    for row, blocks in rows.items():
        _add_row(fig, row, blocks, end_date, colours)
    fig.update_layout(barmode="overlay", bargap=0.3, height=height, hovermode="closest")
    fig.update_xaxes(type="date", showgrid=True)
    fig.update_yaxes(
        autorange="reversed", categoryorder="array", categoryarray=list(rows), type="category"
    )
    return fig


def plot_account_coverage(blocks: list[BlockRecord], end_date: date, account_id: str) -> go.Figure:
    """Timeline of one account's blocks, gaps and the stretch up to ``end_date`` not covered."""
    return _figure({account_id: blocks}, end_date, height=160)


def plot_coverage(coverage: dict[str, list[BlockRecord]], end_date: date) -> go.Figure:
    """One timeline row per account, vintages ranked across all accounts."""
    return _figure(coverage, end_date, height=max(160, 40 * len(coverage) + 80))
