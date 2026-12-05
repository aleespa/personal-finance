"""Bank groups and their colours, shared by every chart coloured by bank.

Accounts are grouped by bank (Holdings is a group of its own, accounts without a bank form
"No bank") and the groups are ranked by their peak month-end size over the whole history, so a
group keeps its place whatever range or month a chart shows. Every bank is shown.

Colours come from the Book's banks (``LoadedVersion.bank_colors``): ``brand`` is a group's colour
and ``shade`` gives each account a shade of its group's colour, for charts that draw accounts
individually. "No bank", and a bank without a colour, are the neutral ``OTHER``.
``calculate_balances`` must have run first.
"""
import colorsys
from dataclasses import dataclass

from personal_finance.figures.colors import OTHER

HOLDINGS = "Holdings"
HOLDINGS_BRAND = "#b8860b"
NO_BANK = "No bank"

# Shades step lightness by this much, alternately lighter and darker, within these bounds.
_STEP = 0.10
_LIGHTNESS = (0.22, 0.82)


@dataclass(frozen=True)
class BankGroups:
    # account id -> group name (a bank, "Holdings" or "No bank")
    group_of: dict[str, str]
    # group name -> colour, in rank order (the order to stack and list them)
    brand: dict[str, str]
    # account id -> a shade of its group's colour (the first account gets the colour itself)
    shade: dict[str, str]
    # account id -> (its index in its group, the group's account count): the frontend rebuilds
    # shades from the themed group colour with these (figure trace `meta`)
    shade_index: dict[str, tuple[int, int]]


def bank_of(account) -> str:
    """The bank an account belongs to; Holdings and blank banks get their own names."""
    if account.account_id == HOLDINGS:
        return HOLDINGS
    return account.bank if isinstance(account.bank, str) and account.bank else NO_BANK


def bank_groups(accounts, colors: dict[str, str]) -> BankGroups:
    group_of = {acc.account_id: bank_of(acc) for acc in accounts.values()}
    ranked = _rank_banks(accounts, group_of)
    defaults = {HOLDINGS: HOLDINGS_BRAND, NO_BANK: OTHER}
    brand = {
        bank: (colors.get(bank) if bank != NO_BANK else None) or defaults.get(bank, OTHER)
        for bank in ranked
    }
    brand = {bank: color.lower() for bank, color in brand.items()}
    shades: dict[str, str] = {}
    shade_index: dict[str, tuple[int, int]] = {}
    for bank in ranked:
        members = [aid for aid, b in group_of.items() if b == bank]
        for index, account_id in enumerate(members):
            shades[account_id] = shade(brand[bank], index, len(members))
            shade_index[account_id] = (index, len(members))
    return BankGroups(group_of=group_of, brand=brand, shade=shades, shade_index=shade_index)


def shade_meta(groups: BankGroups, account_id: str) -> list:
    """[group colour, index, count]: what the frontend needs to rebuild an account's shade."""
    index, count = groups.shade_index[account_id]
    return [groups.brand[groups.group_of[account_id]], index, count]


def shade(color: str, index: int, count: int) -> str:
    """The `index`-th of `count` shades of `color`: the colour itself first, then lighter and
    darker in turn, keeping its hue and saturation."""
    if index == 0:
        return color
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    low, high = _LIGHTNESS
    # Candidate lightnesses: +1, -1, +2, -2, ... steps; those outside the bounds are skipped,
    # so every account still gets a distinct shade.
    candidates = []
    step = 1
    while len(candidates) < count - 1 and step < 20:
        for sign in (1, -1):
            value = light + sign * step * _STEP
            if low <= value <= high:
                candidates.append(value)
        step += 1
    if index - 1 < len(candidates):
        light = candidates[index - 1]
    else:  # more accounts than fit: spread evenly across the bounds
        light = low + (high - low) * index / max(count - 1, 1)
    rr, gg, bb = colorsys.hls_to_rgb(hue, light, sat)
    return "#" + "".join(f"{round(c * 255):02x}" for c in (rr, gg, bb))


def _rank_banks(accounts, banks: dict[str, str]) -> list[str]:
    """Banks by peak month-end size (positive plus negative balances), largest first."""
    monthly = accounts.merged_balances.drop(columns="total").resample("ME").last().abs()
    size = {}
    for bank in set(banks.values()):
        columns = [aid for aid, b in banks.items() if b == bank and aid in monthly.columns]
        size[bank] = float(monthly[columns].sum(axis=1).max()) if columns else 0.0
    return sorted(size, key=lambda bank: (-size[bank], bank))
