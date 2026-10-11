import pandas as pd
import plotly.graph_objects as go

from personal_finance.figures.bank_colors import (
    HOLDINGS_COLOR,
    account_colors,
    bank_colors,
    bank_of,
)
from personal_finance.figures.colors import NEGATIVE, POSITIVE


def plot_account_balance_pie(accounts, selected_date):
    """
    Plot a treemap chart of account balances for a specific date (month-end),
    grouped by Bank -> Account, with per-bank color families.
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

    # Map accounts to banks
    bank_map = {}
    unique_banks = set()
    for acc_id in positive_balances.index:
        if acc_id == "Holdings":
            continue
        bank = bank_of(accounts[acc_id])
        bank_map[acc_id] = bank
        unique_banks.add(bank)

    # Built from every account, so colours match the other charts and don't
    # change with the month.
    bank_hex = bank_colors(accounts)
    account_hex = account_colors(accounts)

    ids = []
    labels = []
    parents = []
    values = []
    colors = []

    # 1. Regular Banks and Accounts
    for bank in sorted(list(unique_banks)):
        acc_ids = [aid for aid, b in bank_map.items() if b == bank]
        bank_total = sum(positive_balances[aid] for aid in acc_ids)
        
        ids.append(bank)
        labels.append(bank)
        parents.append("")
        values.append(bank_total)
        colors.append(bank_hex[bank])

        for aid in sorted(acc_ids):
            ids.append(f"{bank}_{aid}")
            labels.append(aid)
            parents.append(bank)
            values.append(positive_balances[aid])
            colors.append(account_hex[aid])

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
            colors.append(HOLDINGS_COLOR)
            
            ids.extend(holdings_sub_ids)
            labels.extend(holdings_sub_labels)
            parents.extend(holdings_sub_parents)
            values.extend(holdings_sub_values)
            colors.extend(holdings_sub_colors)

    fig = go.Figure(go.Treemap(
        ids=ids,
        labels=labels,
        parents=parents,
        values=values,
        branchvalues="total",
        marker=dict(colors=colors, line=dict(width=0.5)),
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