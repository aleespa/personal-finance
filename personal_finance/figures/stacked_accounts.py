import pandas as pd
import plotly.graph_objects as go

from personal_finance.figures.bank_colors import bank_groups, bank_of


def plot_stacked_ts_balance_by_bank(accounts, start_date, end_date):
    """
    Diverging stacked month-end balances, one colour per bank group.

    Positive balances stack upward and negative ones downward, split per
    account before grouping, so a bank's credit card doesn't cancel out its
    current account. Hovering a segment lists the accounts behind it.

    Parameters
    ----------
    accounts : AccountList
        The AccountList object with merged_balances
    start_date, end_date : str or pd.Timestamp
        Date range for the chart

    Returns
    -------
    fig : plotly.graph_objects.Figure
    """
    groups = bank_groups(accounts)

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
    for group, color in groups.colors.items():
        columns = [aid for aid in monthly.columns if groups.group_of.get(aid) == group]
        for values, show_legend in [(positive, True), (negative, False)]:
            part = values[columns]
            fig.add_trace(
                go.Bar(
                    x=monthly.index,
                    y=part.sum(axis=1),
                    name=group,
                    legendgroup=group,
                    showlegend=show_legend,
                    marker_color=color,
                    customdata=_breakdown(part, accounts, group),
                    hovertemplate=(
                        "<b>%{fullData.name}</b> · %{x|%b %Y}<br>"
                        "£%{y:,.0f}%{customdata}<extra></extra>"
                    ),
                )
            )

    fig.update_layout(
        barmode="relative",  # diverging stacked bars
        xaxis=dict(title="Month", tickformat="%b\n%Y"),
        yaxis=dict(title="Balance (£)", tickprefix="£"),
        legend=dict(title="Bank"),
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
            rows.append("")  # e.g. Holdings: the account is the group
            continue
        rows.append("".join(f"<br>  {label(aid)}: £{value:,.0f}" for aid, value in items))
    return rows
