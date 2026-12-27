import plotly.graph_objects as go
import pandas as pd

from personal_finance.books.coverage import Gap
from personal_finance.figures.colors import INK, NEGATIVE, POSITIVE
from personal_finance.figures.coverage import shade_uncovered
from personal_finance.fx import BASE, symbol


def plot_line_chart_account_plotly(
    accounts, account_id: str, window: int = 7, uncovered: list[Gap] | None = None
):
    """
    Create an interactive Plotly line chart for a single account.

    Parameters
    ----------
    accounts : AccountList
        Object containing merged_balances (DataFrame with date index)
    account_id : str
        The account to plot
    window : int
        Days in the rolling average (default 7); 1 plots the daily balance.
    uncovered : list of Gap
        Date ranges to shade grey (periods without coverage).

    Returns
    -------
    plotly.graph_objects.Figure
    """
    # One account is in its own currency, the total in pounds.
    if account_id == "total":
        balances, sign = accounts.merged_balances, symbol(BASE)
    else:
        balances, sign = accounts.native_balances, symbol(accounts[account_id].balance_currency)
    if window > 1:
        balances = balances.rolling(window=window, min_periods=1).mean()
    y = balances[account_id].fillna(0)
    x = y.index

    fig = go.Figure()
    # Positive and negative areas
    for values, color in [(y.clip(lower=0), POSITIVE), (y.clip(upper=0), NEGATIVE)]:
        fig.add_trace(
            go.Scatter(
                x=x,
                y=values,
                fill='tozeroy',
                mode='lines',
                line=dict(color=color),
                showlegend=False,
                hovertemplate=f"%{{x|%d %b %Y}}: {sign}%{{y:,.0f}}<extra></extra>",
            )
        )

    end_date = x.max()
    five_years_ago = end_date - pd.DateOffset(years=5)
    non_zero_dates = x[y != 0]
    first_active_date = non_zero_dates.min() if not non_zero_dates.empty else x.min()
    start_date = max(five_years_ago, first_active_date)

    # Label the extremes of the visible window.
    visible = y.loc[start_date:end_date]
    if visible.max() != visible.min():
        high, low = visible.idxmax(), visible.idxmin()
        fig.add_trace(
            go.Scatter(
                x=[high, low],
                y=[visible[high], visible[low]],
                mode='markers+text',
                marker=dict(color=INK, size=8),
                text=[f"Highest {sign}{visible[high]:,.0f}", f"Lowest {sign}{visible[low]:,.0f}"],
                textposition=["top center", "bottom center"],
                showlegend=False,
                hovertemplate="%{text} · %{x|%d %b %Y}<extra></extra>",
            )
        )

    shade_uncovered(fig, uncovered)

    fig.update_layout(
        xaxis_title="Date",
        yaxis_title=f"Balance ({sign.strip()})",
        hovermode="closest",
    )
    fig.update_yaxes(tickprefix=sign, zeroline=True)
    fig.update_xaxes(showgrid=True, range=[start_date, end_date])

    return fig
