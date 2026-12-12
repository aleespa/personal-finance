"""The Investments page's own-data charts: the portfolio's value against its cost, and one
holding's price against the average cost paid."""
import pandas as pd
import plotly.graph_objects as go

from personal_finance.figures.colors import CATEGORICAL, INK, OTHER


def plot_portfolio_value(investments: pd.DataFrame | None):
    """Market value and cost basis of every holding together, per day."""
    if investments is None:
        return None
    df = investments.assign(date=pd.to_datetime(investments["date"])).set_index("date").sort_index()
    fig = go.Figure([
        go.Scatter(
            x=df.index, y=df["balance"], name="Cost basis", mode="lines",
            line=dict(color=OTHER, width=2, dash="dash"), fill="tozeroy",
            fillcolor="rgba(137, 135, 129, 0.15)", hovertemplate="£%{y:,.0f}",
        ),
        go.Scatter(
            x=df.index, y=df["valuation"], name="Market value", mode="lines",
            line=dict(color=CATEGORICAL[0], width=2.5), hovertemplate="£%{y:,.0f}",
        ),
    ])
    fig.update_layout(
        xaxis=dict(title="Date"),
        yaxis=dict(title="£", tickprefix="£", rangemode="tozero"),
        hovermode="x unified",
    )
    return fig


def plot_holding_price(price: pd.Series, average_cost: pd.Series, trades: list[dict]):
    """One holding's market price per share against the average cost per share paid
    (which moves only on trades), with a marker per buy and sell at its price."""
    fig = go.Figure([
        go.Scatter(
            x=average_cost.index, y=average_cost, name="Your average cost per share", mode="lines",
            line=dict(color=OTHER, width=2, dash="dash", shape="hv"),
            hovertemplate="£%{y:,.2f}", connectgaps=False,
        ),
        go.Scatter(
            x=price.index, y=price, name="Market price per share", mode="lines",
            line=dict(color=CATEGORICAL[0], width=2.5), hovertemplate="£%{y:,.2f}",
        ),
    ])
    for kind, symbol in (("Buy", "circle"), ("Sell", "diamond")):
        own = [t for t in trades if t["type"] == kind]
        if own:
            fig.add_trace(go.Scatter(
                x=[pd.Timestamp(t["date"]) for t in own], y=[t["price"] for t in own], name=kind,
                mode="markers",
                marker=dict(symbol=symbol, size=9, color=INK, line=dict(width=0)),
                customdata=[[t["shares"], t["account"]] for t in own],
                hovertemplate=kind + " %{customdata[0]:,.2f} @ £%{y:,.2f} (%{customdata[1]})<extra></extra>",
            ))
    fig.update_layout(
        yaxis=dict(title="Price per share", tickprefix="£"),
        hovermode="x unified",
        legend=dict(orientation="h", y=-0.25, x=0),
    )
    return fig
