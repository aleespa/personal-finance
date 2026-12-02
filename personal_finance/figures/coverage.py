"""Shading of uncovered periods on balance charts. The coverage timelines are drawn by the frontend."""
import pandas as pd
import plotly.graph_objects as go

from personal_finance.books.coverage import Gap
from personal_finance.figures.colors import OTHER

# Shading of uncovered periods behind balance charts; one value for every chart that shades them.
# 0.18 keeps the shading visible on the dark surface as well as the light one.
UNCOVERED_OPACITY = 0.18


def shade_uncovered(fig: go.Figure, uncovered: list[Gap] | None) -> None:
    """Shade each uncovered range (whole days) across the plot, behind the data."""
    for gap in uncovered or []:
        fig.add_shape(
            type="rect", xref="x", yref="paper", y0=0, y1=1,
            x0=pd.Timestamp(gap.start), x1=pd.Timestamp(gap.end) + pd.Timedelta(days=1),
            fillcolor=OTHER, opacity=UNCOVERED_OPACITY, line=dict(width=0), layer="below",
        )
