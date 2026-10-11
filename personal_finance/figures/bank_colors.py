"""Bank groups and their colours, shared by every chart coloured by bank.

Colour can only keep about eight series apart, so accounts are grouped by
bank (Holdings is a group of its own) and the groups are ranked by their peak
month-end size. With up to eight groups each gets a slot of the validated
categorical palette, in rank order; with more, the top seven do and the rest
fold into a grey "Other banks" group.

The ranking uses the whole history, so a group keeps its colour whatever date
range or month a chart shows. ``calculate_balances`` must have run first.
"""
from dataclasses import dataclass

from personal_finance.figures.colors import CATEGORICAL, OTHER

HOLDINGS = "Holdings"
NO_BANK = "No bank"
OTHER_BANKS = "Other banks"


@dataclass(frozen=True)
class BankGroups:
    # account id -> group name (a bank, "Holdings" or "Other banks")
    group_of: dict[str, str]
    # group name -> colour, in rank order (the order to stack and list them)
    colors: dict[str, str]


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

    colors = {bank: CATEGORICAL[i] for i, bank in enumerate(kept)}
    if folded:
        colors[OTHER_BANKS] = OTHER
    group_of = {
        account_id: bank if bank in colors else OTHER_BANKS
        for account_id, bank in banks.items()
    }
    return BankGroups(group_of=group_of, colors=colors)


def _rank_banks(accounts, banks: dict[str, str]) -> list[str]:
    """Banks by peak month-end size (positive plus negative balances), largest first."""
    monthly = accounts.merged_balances.drop(columns="total").resample("ME").last().abs()
    size = {}
    for bank in set(banks.values()):
        columns = [aid for aid, b in banks.items() if b == bank and aid in monthly.columns]
        size[bank] = float(monthly[columns].sum(axis=1).max()) if columns else 0.0
    return sorted(size, key=lambda bank: (-size[bank], bank))
