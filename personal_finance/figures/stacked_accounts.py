from typing import Literal

import pandas as pd
import plotly.graph_objects as go

from personal_finance.books.coverage import Gap
from personal_finance.figures.bank_colors import bank_groups, shade_meta, bank_of
from personal_finance.figures.coverage import shade_uncovered

View = Literal["bank", "account"]


def plot_stacked_ts_balance_by_bank(
    accounts, start_date, end_date, view: View = "bank", uncovered: list[Gap] | None = None,
    colors: dict[str, str] | None = None,
):
    """
    Diverging stacked month-end balances.

    ``view="bank"`` stacks one segment per bank group in its brand colour;
    hovering a segment lists the accounts behind it. ``view="account"`` stacks
    one segment per account, in its bank group's palette colour, with the
    legend grouped by bank.

    Positive balances stack upward and negative ones downward, split per
    account, so a bank's credit card doesn't cancel out its current account.

    Parameters
    ----------
    accounts : AccountList
        The AccountList object with merged_balances
    start_date, end_date : str or pd.Timestamp
        Date range for the chart
    view : "bank" or "account"
    uncovered : list of Gap
        Periods no account's coverage vouches for, shaded behind the bars.

    Returns
    -------
    fig : plotly.graph_objects.Figure
    """
    groups = bank_groups(accounts, colors or {})

    monthly = (
        accounts.merged_balances.loc[start_date:end_date]
        .drop(columns="total")
        .resample("ME")
        .last()
        .fillna(0)
    )
    positive = monthly.clip(lower=0)
    negative = monthly.clip(upper=0)

    fig = go.Figure()
    for group in groups.brand:
        columns = [aid for aid in monthly.columns if groups.group_of.get(aid) == group]
        if view == "bank":
            for values, show_legend in [(positive, True), (negative, False)]:
                part = values[columns]
                fig.add_trace(
                    go.Bar(
                        x=monthly.index,
                        y=part.sum(axis=1),
                        name=group,
                        legendgroup=group,
                        showlegend=show_legend,
                        marker_color=groups.brand[group],
                        customdata=_breakdown(part, accounts, group),
                        hovertemplate=(
                            "<b>%{fullData.name}</b> · %{x|%b %Y}<br>"
                            "£%{y:,.0f}%{customdata}<extra></extra>"
                        ),
                    )
                )
        else:
            for account_id in sorted(columns):
                bank = bank_of(accounts[account_id])
                for values, show_legend in [(positive, True), (negative, False)]:
                    fig.add_trace(
                        go.Bar(
                            x=monthly.index,
                            y=values[account_id],
                            name=account_id,
                            legendgroup=group,
                            legendgrouptitle_text=group,
                            showlegend=show_legend,
                            marker_color=groups.shade[account_id],
                            meta={"shade": shade_meta(groups, account_id)},
                            hovertemplate=(
                                f"<b>%{{fullData.name}}</b> ({bank}) · %{{x|%b %Y}}<br>"
                                "£%{y:,.0f}<extra></extra>"
                            ),
                        )
                    )

    shade_uncovered(fig, uncovered)
    fig.update_layout(
        barmode="relative",  # diverging stacked bars
        xaxis=dict(title="Month", tickformat="%b\n%Y"),
        yaxis=dict(title="Balance (£)", tickprefix="£"),
        legend=dict(title="Bank" if view == "bank" else None, groupclick="toggleitem"),
        hovermode="closest",
    )
    return fig


def _breakdown(part: pd.DataFrame, accounts, group: str) -> list[str]:
    """Per month, the accounts making up one stacked segment, for the hover label."""
    def label(account_id):
        # In the folded group, also name each account's bank.
        bank = bank_of(accounts[account_id])
        return account_id if bank == group else f"{account_id} ({bank})"

    rows = []
    for _, month in part.iterrows():
        items = [(aid, value) for aid, value in month.items() if round(value) != 0]
        if len(items) == 1 and items[0][0] == group:
            rows.append("")  # the only account is named like its group
            continue
        rows.append("".join(f"<br>  {label(aid)}: £{value:,.0f}" for aid, value in items))
    return rows
