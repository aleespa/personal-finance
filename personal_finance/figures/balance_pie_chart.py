import pandas as pd
import plotly.graph_objects as go

from personal_finance.figures.bank_colors import bank_groups, bank_of, shade_meta
from personal_finance.figures.colors import NEGATIVE, OTHER, POSITIVE


def plot_account_balance_pie(accounts, selected_date, colors: dict[str, str] | None = None):
    """
    Plot a treemap chart of account balances on a specific day (the last day with balances on
    or before `selected_date`),
    grouped by bank -> account: banks in their colours, accounts in shades of them (see bank_colors.py).
    An Investment account's tile holds one tile per asset it owns (at cost, green/red by its
    gain or loss) and a "Cash" tile for its uninvested money.
    """
    mb = accounts.merged_balances
    daily = mb[[col for col in mb.columns if col != "total"]]
    selected_date = pd.to_datetime(selected_date)

    possible_dates = daily.index[daily.index <= selected_date]
    if len(possible_dates) == 0:
        raise ValueError("No balances on or before the selected date.")
    date = possible_dates[-1]

    balances = daily.loc[date]
    positive_balances = balances[balances > 0]

    # Same groups and colours as the by-bank chart; built from the whole
    # history, so they don't change with the day.
    groups = bank_groups(accounts, colors or {})

    ids = []
    labels = []
    parents = []
    values = []
    tile_colors = []
    tile_shades = []  # per tile: shade_meta for account tiles, else None

    # 1. Bank groups and their accounts
    for group, color in groups.brand.items():
        acc_ids = sorted(
            aid for aid in positive_balances.index if groups.group_of.get(aid) == group
        )
        if not acc_ids:
            continue
        ids.append(group)
        labels.append(group)
        parents.append("")
        values.append(sum(positive_balances[aid] for aid in acc_ids))
        tile_colors.append(color)
        tile_shades.append(None)

        bank_index = len(values) - 1
        for aid in acc_ids:
            bank = bank_of(accounts[aid])
            tile = f"{group}_{aid}"
            children = _investment_tiles(accounts[aid], date, positive_balances[aid])
            value = sum(v for _, _, v, _ in children) if children else positive_balances[aid]
            ids.append(tile)
            labels.append(aid if bank == group else f"{aid} ({bank})")
            parents.append(group)
            values.append(value)
            tile_colors.append(groups.shade[aid])
            tile_shades.append(shade_meta(groups, aid))
            for child, label, child_value, child_color in children:
                ids.append(f"{tile}_{child}")
                labels.append(label)
                parents.append(tile)
                values.append(child_value)
                # The cash keeps the account's shade; assets are green or red.
                tile_colors.append(child_color or groups.shade[aid])
                tile_shades.append(None if child_color else shade_meta(groups, aid))
        # The bank's value is its tiles' sum, so branchvalues="total" adds up.
        values[bank_index] = sum(v for v, p in zip(values, parents) if p == group)

    fig = go.Figure(go.Treemap(
        ids=ids,
        labels=labels,
        parents=parents,
        values=values,
        branchvalues="total",
        marker=dict(colors=tile_colors, line=dict(width=0.5)),
        meta={"shades": tile_shades},
        texttemplate="<b>%{label}</b><br>£%{value:,.2f}",
        hovertemplate="<b>%{label}</b><br>Balance: £%{value:,.2f}<extra></extra>",
        textfont=dict(size=14),
    ))

    fig.update_layout(
        title=f"Account Balance Distribution — {date.strftime('%d %b %Y')}",
        height=500,
        margin=dict(t=50, l=10, r=10, b=10)
    )

    return fig


def _investment_tiles(account, date, balance: float) -> list[tuple[str, str, float, str | None]]:
    """(id, label, value, colour) of an Investment account's assets at cost on `date`, then
    its cash ("Cash", colour None) when positive; empty for other accounts."""
    frame = getattr(account, "investments", None)
    if frame is None:
        return []
    past = frame[pd.to_datetime(frame["date"]) <= date]
    if past.empty:
        return []
    latest = past.iloc[-1]
    assets = sorted(c[: -len("_invested")] for c in frame.columns if c.endswith("_invested"))
    tiles = [
        (asset, asset, float(latest[f"{asset}_invested"]),
         POSITIVE if latest.get(asset, 0) >= 0 else NEGATIVE)
        for asset in assets if latest[f"{asset}_invested"] > 0
    ]
    cash = balance - sum(v for _, _, v, _ in tiles)
    if cash > 0.005:
        tiles.append(("Cash", "Cash", cash, None))
    return tiles
