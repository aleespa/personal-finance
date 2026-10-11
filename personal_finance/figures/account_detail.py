"""Charts for one account on the Accounts tab: monthly flows and activity."""
import calendar
from typing import Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from personal_finance.account_stats import HOLDINGS, recorded_entries
from personal_finance.figures.colors import INK, NEGATIVE, POSITIVE, SEQUENTIAL

MONTHS = [calendar.month_abbr[m] for m in range(1, 13)]

# The flows chart opens on this many recent months; zoom out for the rest.
FLOWS_WINDOW_MONTHS = 24


def monthly_flows(accounts, account_id: str) -> pd.DataFrame:
    """Per calendar month: ``inflow`` (sum of rises between entries), ``outflow``
    (sum of falls, negative) and ``net``. Months without entries are zero; the
    range runs from the first entry to the end of the data."""
    entries = recorded_entries(accounts[account_id].transactions)
    steps = entries.dropna(subset=["change"])
    month = steps["date"].dt.to_period("M")
    flows = pd.DataFrame({
        "inflow": steps["change"].clip(lower=0).groupby(month).sum(),
        "outflow": steps["change"].clip(upper=0).groupby(month).sum(),
    })
    months = pd.period_range(
        entries["date"].min().to_period("M"),
        accounts.merged_balances.index.max().to_period("M"),
        freq="M",
    )
    flows = flows.reindex(months, fill_value=0.0)
    flows["net"] = flows["inflow"] + flows["outflow"]
    return flows


def plot_account_flows(accounts, account_id: str) -> go.Figure:
    """
    Per month: inflows as green bars up, outflows as red bars down, and the
    net as a diamond. Opens on the last ``FLOWS_WINDOW_MONTHS`` months; the
    full history is in the figure, so zooming out shows the rest.

    Balances are snapshots, so a flow is a change between entries: a transfer
    between two of your accounts is an outflow in one and an inflow in the other.
    """
    flows = monthly_flows(accounts, account_id)
    x = flows.index.to_timestamp() + pd.Timedelta(days=14)  # centre bars mid-month

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=x, y=flows["inflow"], name="In", marker_color=POSITIVE,
        hovertemplate="In · %{x|%b %Y}: £%{y:,.0f}<extra></extra>",
    ))
    fig.add_trace(go.Bar(
        x=x, y=flows["outflow"], name="Out", marker_color=NEGATIVE,
        hovertemplate="Out · %{x|%b %Y}: £%{y:,.0f}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=x, y=flows["net"], name="Net", mode="markers",
        marker=dict(color=INK, size=8, symbol="diamond"),
        hovertemplate="Net · %{x|%b %Y}: £%{y:+,.0f}<extra></extra>",
    ))

    xaxis = dict(title="Month", tickformat="%b\n%Y")
    if len(flows) > FLOWS_WINDOW_MONTHS:
        first_shown = flows.index[-FLOWS_WINDOW_MONTHS]
        xaxis["range"] = [first_shown.to_timestamp(), (flows.index[-1] + 1).to_timestamp()]

    fig.update_layout(
        barmode="relative",
        xaxis=xaxis,
        yaxis=dict(title="Change (£)", tickprefix="£", zeroline=True),
        hovermode="closest",
    )
    return fig


def plot_account_activity(accounts, account_id: str, holdings: Optional[pd.DataFrame] = None) -> go.Figure:
    """
    Entries per month as a years x months grid, newest year on top. Months
    outside the account's life are blank; months in it without entries show 0,
    so gaps in the record stand out. Holdings counts its trades.
    """
    account = accounts[account_id]
    if account_id == HOLDINGS:
        dates = pd.to_datetime(holdings["date"]) if holdings is not None else pd.Series(dtype="datetime64[ns]")
    else:
        dates = pd.to_datetime(account.transactions["date"])

    counts = dates.dt.to_period("M").value_counts()
    first = dates.min().to_period("M") if len(dates) else accounts.merged_balances.index.max().to_period("M")
    end = account.closed_date if account.closed_date is not None else accounts.merged_balances.index.max()
    life = pd.period_range(first, pd.Timestamp(end).to_period("M"), freq="M")

    years = list(range(life[-1].year, life[0].year - 1, -1))
    z = np.full((len(years), 12), np.nan)
    for period in life:
        z[years.index(period.year), period.month - 1] = counts.get(period, 0)

    fig = go.Figure(go.Heatmap(
        x=MONTHS,
        y=[str(year) for year in years],
        z=z,
        text=z,
        texttemplate="%{text:.0f}",
        colorscale=[[0, SEQUENTIAL[0]], [1, SEQUENTIAL[-1]]],
        zmin=0,
        showscale=False,
        xgap=2,
        ygap=2,
        # Tells the frontend to theme this as a one-hue sequential scale.
        meta="sequential",
        hovertemplate="%{x} %{y}: %{z:.0f} entries<extra></extra>",
    ))
    fig.update_layout(
        xaxis=dict(side="top", showgrid=False),
        yaxis=dict(autorange="reversed", type="category", showgrid=False),
    )
    return fig
