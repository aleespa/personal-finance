"""Per-bank facts for the Banks page."""
from collections import Counter
from datetime import date
from typing import Optional

import pandas as pd

from personal_finance.books.version import LoadedVersion
from personal_finance.figures.bank_colors import NO_BANK, bank_groups


def bank_rows(version: LoadedVersion) -> list[dict]:
    """One row per bank, in the charts' rank order, then banks without data by name.

    Values are as of the version's last day; ``delta_1y`` is the change since the day nearest a
    year earlier (as in the headline figure), and None when no account of the bank had a balance
    by then. ``account_list`` holds the bank's accounts in Manage-accounts order (``balance``
    in pounds; None for an account without entries, or without an exchange rate) and ``share`` the bank's part of the sum of the
    positive bank balances (None unless its own balance is positive).
    """
    accounts = version.accounts
    mb = accounts.merged_balances
    groups = bank_groups(accounts, version.bank_colors)
    one_year_ago = mb.index[-1] - pd.DateOffset(years=1)
    past = mb.index.get_indexer([one_year_ago], method="nearest")[0]
    uid_of = {b.name: b.bank_uid for b in version.banks}
    latest_balances = mb.iloc[-1]

    def bank_row(bank_uid, name: str, color: str, **facts) -> dict:
        # Includes accounts without entries (as in Manage accounts); None = no bank.
        listed = [
            {
                "id": a.account_id,
                "balance": (
                    float(latest_balances[a.account_id])
                    if a.account_id in accounts and pd.notna(latest_balances[a.account_id]) else None
                ),
                "closed": a.status == "Closed",
            }
            for a in sorted(version.all_accounts, key=lambda a: a.position)
            if a.bank_uid == bank_uid
        ]
        return {
            "bank_uid": bank_uid, "name": name, "color": color, "editable": name != NO_BANK,
            "accounts": len(listed), "closed_accounts": sum(a["closed"] for a in listed),
            "account_list": listed, **facts,
        }

    rows = []
    for bank, color in groups.brand.items():
        members = [accounts[aid] for aid, g in groups.group_of.items() if g == bank]
        ids = [a.account_id for a in members]
        first = min((d for a in members if (d := _first_entry(a)) is not None), default=None)
        latest = mb[ids].iloc[-1].fillna(0)
        delta = None
        if first is not None and first <= mb.index[past].date():
            delta = float(latest.sum() - mb[ids].iloc[past].fillna(0).sum())
        rows.append(bank_row(
            uid_of.get(bank), bank, color, balance=float(latest.sum()), delta_1y=delta,
            first_entry=first, transactions=sum(len(a.transactions) for a in members),
        ))

    shown = {r["name"] for r in rows}
    for bank in sorted((b for b in version.banks if b.name not in shown),
                       key=lambda b: b.name.casefold()):
        rows.append(bank_row(
            bank.bank_uid, bank.name, bank.color, balance=0.0, delta_1y=None, first_entry=None, transactions=0,
        ))

    positive = sum(r["balance"] for r in rows if r["balance"] > 0)
    for row in rows:
        row["share"] = row["balance"] / positive if row["balance"] > 0 and positive else None

    uses = Counter(row["color"].lower() for row in rows)
    for row in rows:
        row["duplicate_color"] = uses[row["color"].lower()] > 1
    return rows


def _first_entry(account) -> Optional[date]:
    dates = pd.to_datetime(account.transactions["date"])
    return None if dates.empty else dates.min().date()

