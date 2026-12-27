import pandas as pd
import plotly.graph_objects as go

from personal_finance.figures.colors import CATEGORICAL, NEGATIVE, OTHER, POSITIVE

# Years share one January-to-December axis; a leap year, so 29 February has a place.
_AXIS_YEAR = 2000


def plot_monthly_diff_plotly(year: int, df: pd.DataFrame):
    y = df["monthly_diff"].to_numpy()
    months = df.index.to_numpy()

    dates = [
        pd.Timestamp(year=year, month=int(mo), day=15)
        for mo in months
    ]

    colors = [POSITIVE if v >= 0 else NEGATIVE for v in y]

    fig = go.Figure(
        data=[
            go.Bar(
                x=dates,
                y=y,
                marker_color=colors,
                hovertemplate="<b>%{x|%b %Y}</b><br>Δ £%{y:,.0f}<extra></extra>"
            )
        ]
    )

    fig.update_layout(
        title=f"Monthly Balance Difference — {year}",
        xaxis_title="Month",
        yaxis_title="Balance Difference (£)",
        height=500,
    )

    fig.update_xaxes(
        dtick="M1",
        tickformat="%b<br>%Y",
        range=[f"{year}-01-01", f"{year}-12-31"],
    )

    fig.update_yaxes(tickprefix="£")

    return fig

def plot_monthly_cumulative(year_data: dict[int, pd.DataFrame]) -> go.Figure:
    """One line per year, newest first: the running total of that year's monthly changes.

    Each line starts at 0 at the end of the month before its first change (1 January for a full
    year), so years can be compared on one January-to-December axis. The newest years take the
    categorical palette in order; years beyond its eight colours fold to grey.
    """
    fig = go.Figure()
    for rank, year in enumerate(sorted(year_data, reverse=True)):
        df = year_data[year]
        months = [int(m) for m in df.index]
        start = pd.Timestamp(_AXIS_YEAR, months[0], 1) - pd.Timedelta(days=1) if months[0] > 1 \
            else pd.Timestamp(_AXIS_YEAR, 1, 1)
        x = [start] + [pd.Timestamp(_AXIS_YEAR, m, 1) + pd.offsets.MonthEnd(0) for m in months]
        y = [0.0] + df["monthly_diff"].cumsum().astype(float).tolist()
        labels = ["Start"] + [pd.Timestamp(year, m, 1).strftime("%b %Y") for m in months]
        fig.add_trace(go.Scatter(
            x=x, y=y, name=str(year), mode="lines+markers",
            line=dict(color=CATEGORICAL[rank] if rank < len(CATEGORICAL) else OTHER,
                      width=3 if rank == 0 else 1.5),
            marker=dict(size=4),
            customdata=labels,
            hovertemplate=f"<b>{year}</b> %{{customdata}}<br>Since January £%{{y:,.0f}}<extra></extra>",
        ))
    fig.update_layout(height=500, hovermode="closest", legend=dict(title=dict(text="Year")))
    fig.update_xaxes(
        dtick="M1", tickformat="%b", range=[f"{_AXIS_YEAR}-01-01", f"{_AXIS_YEAR}-12-31"],
    )
    fig.update_yaxes(tickprefix="£", zeroline=True)
    return fig


def prepare_monthly_diff(merged_balances: pd.DataFrame) -> dict[int, pd.DataFrame]:
    """Year -> its months (``monthly_total`` at the month's end and ``monthly_diff``, the change
    since the month before, so January's is from December). The first month has no change."""
    total = merged_balances["total"]
    days = pd.DatetimeIndex(total.index)
    monthly = total.groupby([days.year.rename("year"), days.month.rename("month")]).last()
    changes = pd.DataFrame({"monthly_total": monthly, "monthly_diff": monthly.diff()}).dropna(subset=["monthly_diff"])
    return {int(year): months.droplevel("year") for year, months in changes.groupby(level="year")}
