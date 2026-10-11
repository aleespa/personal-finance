import pandas as pd
import plotly.graph_objects as go

from personal_finance.figures.colors import CATEGORICAL, INK, OTHER

OTHER_HOLDINGS = "Other holdings"

_NOT_TICKERS = {"balance", "transaction_number", "valuation"}


def plot_holdings_pnl(accounts, start_date, end_date):
    """
    Unrealized gain/loss over time: one line per holding plus a bold total.

    A holding's line only shows while it is held. Holdings are ranked by their
    largest absolute gain or loss and take palette colours in that order; with
    more than eight, the top seven keep a colour and the rest are summed into a
    grey "Other holdings" line, so there is never a ninth colour.
    """
    if "Holdings" not in accounts.get_ids():
        return None

    df = accounts["Holdings"].transactions.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").sort_index().loc[start_date:end_date]

    tickers = [
        c for c in df.columns
        if c not in _NOT_TICKERS and not c.endswith(("_valuation", "_invested"))
    ]
    # Blank out the days a holding isn't held, so its line doesn't run along zero.
    pnl = pd.DataFrame({t: df[t].where(_is_held(df, t)) for t in tickers}, index=df.index)

    peak = pnl.abs().max().fillna(0)
    ranked = sorted(tickers, key=lambda t: (-peak[t], t))
    # The total uses the text colour, so up to eight holdings fit the palette.
    if len(ranked) > len(CATEGORICAL):
        shown, folded = ranked[: len(CATEGORICAL) - 1], ranked[len(CATEGORICAL) - 1 :]
    else:
        shown, folded = ranked, []

    fig = go.Figure()
    total = pnl.sum(axis=1, min_count=1)
    fig.add_trace(_line(total, "Total", INK, width=3))
    for ticker, color in zip(shown, CATEGORICAL):
        fig.add_trace(_line(pnl[ticker], ticker, color))
    if folded:
        fig.add_trace(_line(pnl[folded].sum(axis=1, min_count=1), OTHER_HOLDINGS, OTHER))

    fig.update_layout(
        xaxis=dict(title="Date"),
        yaxis=dict(title="Unrealized gain/loss (£)", tickprefix="£", zeroline=True),
        legend=dict(title="Holding"),
        hovermode="x unified",
    )
    return fig


def _is_held(df: pd.DataFrame, ticker: str) -> pd.Series:
    invested = f"{ticker}_invested"
    return df[invested] > 0 if invested in df else df[ticker] != 0


def _line(values: pd.Series, name: str, color: str, width: float = 2) -> go.Scatter:
    return go.Scatter(
        x=values.index,
        y=values,
        mode="lines",
        name=name,
        line=dict(color=color, width=width),
        hovertemplate="£%{y:,.0f}",
    )
