"""Per-bank facts for the Overview's Banks table."""
from datetime import date
from typing import Optional

import pandas as pd

from personal_finance.books.version import LoadedVersion
from personal_finance.figures.bank_colors import HOLDINGS, NO_BANK, bank_groups


def bank_rows(version: LoadedVersion) -> list[dict]:
    """One row per bank, in the charts' rank order, then banks without data by name.

    Values are as of the version's last day; ``delta_1y`` is the change since the day nearest a
    year earlier (as in the headline figure), and None when no account of the bank had a balance
    by then.
    """
    accounts = version.accounts
    mb = accounts.merged_balances
    groups = bank_groups(accounts, version.bank_colors)
    one_year_ago = mb.index[-1] - pd.DateOffset(years=1)
    past = mb.index.get_indexer([one_year_ago], method="nearest")[0]
    uid_of = {b.name: b.bank_uid for b in version.banks}
    # Account counts include accounts without entries (as in Manage accounts); None = no bank.
    counts: dict[object, tuple[int, int]] = {}
    for account in version.all_accounts:
        total, closed = counts.get(account.bank_uid, (0, 0))
        counts[account.bank_uid] = (total + 1, closed + (account.status == "Closed"))

    def account_counts(bank: str, members) -> tuple[int, int]:
        if bank == HOLDINGS:
            return len(members), 0
        return counts.get(None if bank == NO_BANK else uid_of.get(bank), (0, 0))

    rows = []
    for bank, color in groups.brand.items():
        members = [accounts[aid] for aid, g in groups.group_of.items() if g == bank]
        ids = [a.account_id for a in members]
        first = min((_first_entry(version, a) for a in members), default=None)
        latest = mb[ids].iloc[-1].fillna(0)
        delta = None
        if first is not None and first <= mb.index[past].date():
            delta = float(latest.sum() - mb[ids].iloc[past].fillna(0).sum())
        total, closed = account_counts(bank, members)
        rows.append({
            "bank_uid": None if bank == NO_BANK else uid_of.get(bank),
            "name": bank,
            "color": color,
            "editable": bank != NO_BANK,
            "accounts": total,
            "closed_accounts": closed,
            "balance": float(latest.sum()),
            "delta_1y": delta,
            "first_entry": first,
            "transactions": sum(_transactions(version, a) for a in members),
        })

    shown = {r["name"] for r in rows}
    for bank in sorted((b for b in version.banks if b.name not in shown and not b.holdings),
                       key=lambda b: b.name.casefold()):
        rows.append({
            "bank_uid": bank.bank_uid, "name": bank.name, "color": bank.color, "editable": True,
            "accounts": counts.get(bank.bank_uid, (0, 0))[0], "closed_accounts": counts.get(bank.bank_uid, (0, 0))[1], "balance": 0.0, "delta_1y": None,
            "first_entry": None, "transactions": 0,
        })

    counts: dict[str, int] = {}
    for row in rows:
        counts[row["color"].lower()] = counts.get(row["color"].lower(), 0) + 1
    for row in rows:
        row["duplicate_color"] = counts[row["color"].lower()] > 1
    return rows


def _first_entry(version: LoadedVersion, account) -> Optional[date]:
    if account.account_id == HOLDINGS and version.holdings is not None and len(version.holdings):
        return pd.to_datetime(version.holdings["date"]).min().date()
    dates = pd.to_datetime(account.transactions["date"])
    return None if dates.empty else dates.min().date()


def _transactions(version: LoadedVersion, account) -> int:
    if account.account_id == HOLDINGS:
        return 0 if version.holdings is None else len(version.holdings)
    return len(account.transactions)
