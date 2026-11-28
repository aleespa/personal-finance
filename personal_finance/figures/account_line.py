import plotly.graph_objects as go
import pandas as pd

from personal_finance.books.coverage import Gap
from personal_finance.figures.colors import INK, NEGATIVE, OTHER, POSITIVE


def plot_line_chart_account_plotly(
    accounts, account_id: str, smooth: bool = True, uncovered: list[Gap] | None = None
):
    """
    Create an interactive Plotly line chart for a single account.

    Parameters
    ----------
    accounts : AccountList
        Object containing merged_balances (DataFrame with date index)
    account_id : str
        The account to plot
    smooth : bool
        Plot the 7-day rolling average (default) instead of the daily balance.
    uncovered : list of Gap
        Date ranges to shade grey (periods without coverage).

    Returns
    -------
    plotly.graph_objects.Figure
    """
    balances = accounts.merged_balances
    if smooth:
        balances = balances.rolling(window=7, min_periods=1).mean()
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
                hovertemplate="%{x|%d %b %Y}: £%{y:,.0f}<extra></extra>",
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
                text=[f"Highest £{visible[high]:,.0f}", f"Lowest £{visible[low]:,.0f}"],
                textposition=["top center", "bottom center"],
                showlegend=False,
                hovertemplate="%{text} · %{x|%d %b %Y}<extra></extra>",
            )
        )

    for gap in uncovered or []:
        fig.add_shape(
            type="rect", xref="x", yref="paper", y0=0, y1=1,
            x0=pd.Timestamp(gap.start), x1=pd.Timestamp(gap.end) + pd.Timedelta(days=1),
            fillcolor=OTHER, opacity=0.12, line=dict(width=0), layer="below",
        )

    fig.update_layout(
        xaxis_title="Date",
        yaxis_title="Balance (£)",
        hovermode="closest",
    )
    fig.update_yaxes(tickprefix="£", zeroline=True)
    fig.update_xaxes(showgrid=True, range=[start_date, end_date])

    return fig
