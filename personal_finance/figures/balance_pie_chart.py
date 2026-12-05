import pandas as pd
import plotly.graph_objects as go

from personal_finance.figures.bank_colors import HOLDINGS, bank_groups, bank_of, shade_meta
from personal_finance.figures.colors import NEGATIVE, OTHER, POSITIVE


def plot_account_balance_pie(accounts, selected_date, colors: dict[str, str] | None = None):
    """
    Plot a treemap chart of account balances for a specific date (month-end),
    grouped by bank -> account: banks in their colours, accounts in shades of them (see bank_colors.py).
    Holdings are subdivided by ticker and colored green/red.
    """
    mb = accounts.merged_balances
    monthly = mb[[col for col in mb.columns if col != "total"]].resample("ME").last()
    selected_date = pd.to_datetime(selected_date)

    possible_dates = monthly.index[monthly.index <= selected_date]
    if len(possible_dates) == 0:
        raise ValueError("No available month-end data before the selected date.")
    date = possible_dates[-1]

    balances = monthly.loc[date]
    positive_balances = balances[balances > 0]

    # Same groups and colours as the by-bank chart; built from the whole
    # history, so they don't change with the month.
    groups = bank_groups(accounts, colors or {})

    ids = []
    labels = []
    parents = []
    values = []
    tile_colors = []
    tile_shades = []  # per tile: shade_meta for account tiles, else None

    # 1. Bank groups and their accounts
    for group, color in groups.brand.items():
        if group == HOLDINGS:
            continue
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

        for aid in acc_ids:
            bank = bank_of(accounts[aid])
            ids.append(f"{group}_{aid}")
            labels.append(aid if bank == group else f"{aid} ({bank})")
            parents.append(group)
            values.append(positive_balances[aid])
            tile_colors.append(groups.shade[aid])
            tile_shades.append(shade_meta(groups, aid))

    # 2. Holdings
    if "Holdings" in positive_balances.index:
        holdings_acc = accounts["Holdings"]
        
        tx_df = holdings_acc.transactions
        past_tx = tx_df[pd.to_datetime(tx_df['date']).dt.date <= date.date()]
        
        holdings_sub_ids = []
        holdings_sub_labels = []
        holdings_sub_parents = []
        holdings_sub_values = []
        holdings_sub_colors = []

        if not past_tx.empty:
            latest = past_tx.iloc[-1]
            cols_to_exclude = {"date", "balance", "transaction_number", "valuation"}
            tickers = [c for c in tx_df.columns if c not in cols_to_exclude 
                      and not c.endswith("_valuation") and not c.endswith("_invested")]
            
            for ticker in sorted(tickers):
                inv_val = latest.get(f"{ticker}_invested", 0)
                pnl = latest.get(ticker, 0)
                if inv_val > 0:
                    holdings_sub_ids.append(f"Holdings_{ticker}")
                    holdings_sub_labels.append(ticker)
                    holdings_sub_parents.append("Holdings")
                    holdings_sub_values.append(inv_val)
                    holdings_sub_colors.append(POSITIVE if pnl >= 0 else NEGATIVE)

        # Use the sum of added tickers for consistency
        current_holdings_sum = sum(holdings_sub_values)
        if current_holdings_sum > 0:
            ids.append("Holdings")
            labels.append("Holdings")
            parents.append("")
            values.append(current_holdings_sum)
            tile_colors.append(groups.brand.get(HOLDINGS, OTHER))
            tile_shades.append(None)
            
            ids.extend(holdings_sub_ids)
            labels.extend(holdings_sub_labels)
            parents.extend(holdings_sub_parents)
            values.extend(holdings_sub_values)
            tile_colors.extend(holdings_sub_colors)
            tile_shades.extend([None] * len(holdings_sub_colors))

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
        title=f"Account Balance Distribution — {date.strftime('%b %Y')}",
        height=500,
        margin=dict(t=50, l=10, r=10, b=10)
    )

    return fig