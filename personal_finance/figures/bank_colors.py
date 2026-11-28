"""Bank groups and their colours, shared by every chart coloured by bank.

Accounts are grouped by bank (Holdings is a group of its own) and the groups
are ranked by their peak month-end size. With up to eight groups all are
shown; with more, the top seven are and the rest fold into "Other banks".

Each group has two colours:

- ``palette``: a slot of the validated colour-blind-safe palette, in rank
  order. Used where accounts are shown individually (the by-account view).
- ``brand``: the bank's colour from the optional, git-ignored
  ``bank_colors.json`` (repo root; copy ``bank_colors.example.json``). Holdings
  uses ``HOLDINGS_BRAND`` unless the file overrides it. Banks without an entry
  fall back to their palette colour; so does a bank whose brand colour is
  identical to a larger bank's (e.g. two banks of the same group).

"Other banks" is grey in both. The ranking uses the whole history, so a group
keeps its colours whatever date range or month a chart shows.
``calculate_balances`` must have run first.
"""
import json
import logging
from dataclasses import dataclass

from personal_finance.figures.colors import CATEGORICAL, OTHER
from personal_finance.paths import PROJECT_ROOT

logger = logging.getLogger(__name__)

HOLDINGS = "Holdings"
HOLDINGS_BRAND = "#b8860b"
NO_BANK = "No bank"
OTHER_BANKS = "Other banks"


@dataclass(frozen=True)
class BankGroups:
    # account id -> group name (a bank, "Holdings" or "Other banks")
    group_of: dict[str, str]
    # group name -> palette colour, in rank order (the order to stack and list them)
    palette: dict[str, str]
    # group name -> brand colour, same keys and order
    brand: dict[str, str]


def bank_of(account) -> str:
    """The bank an account belongs to; Holdings and blank banks get their own names."""
    if account.account_id == HOLDINGS:
        return HOLDINGS
    return account.bank if isinstance(account.bank, str) and account.bank else NO_BANK


def bank_groups(accounts) -> BankGroups:
    banks = {acc.account_id: bank_of(acc) for acc in accounts.values()}
    ranked = _rank_banks(accounts, banks)

    if len(ranked) <= len(CATEGORICAL):
        kept, folded = ranked, []
    else:
        kept, folded = ranked[: len(CATEGORICAL) - 1], ranked[len(CATEGORICAL) - 1 :]

    palette = {bank: CATEGORICAL[i] for i, bank in enumerate(kept)}
    brands = {HOLDINGS: HOLDINGS_BRAND, **_load_brand_colors()}
    brand, used = {}, set()
    for bank in kept:
        color = brands.get(bank, "").lower()
        if not color or color in used:
            color = palette[bank]
        brand[bank] = color
        used.add(color)
    if folded:
        palette[OTHER_BANKS] = brand[OTHER_BANKS] = OTHER

    group_of = {
        account_id: bank if bank in palette else OTHER_BANKS
        for account_id, bank in banks.items()
    }
    return BankGroups(group_of=group_of, palette=palette, brand=brand)


def _rank_banks(accounts, banks: dict[str, str]) -> list[str]:
    """Banks by peak month-end size (positive plus negative balances), largest first."""
    monthly = accounts.merged_balances.drop(columns="total").resample("ME").last().abs()
    size = {}
    for bank in set(banks.values()):
        columns = [aid for aid, b in banks.items() if b == bank and aid in monthly.columns]
        size[bank] = float(monthly[columns].sum(axis=1).max()) if columns else 0.0
    return sorted(size, key=lambda bank: (-size[bank], bank))


def _load_brand_colors() -> dict[str, str]:
    path = PROJECT_ROOT / "bank_colors.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        logger.warning(f"Ignoring {path}: {error}")
        return {}
