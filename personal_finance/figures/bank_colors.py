"""Colours that follow a bank (and its accounts) across every chart.

Banks listed in ``bank_colors.json`` get their brand colour; any other bank gets
a generated hue. Accounts take their bank's colour, varied in lightness when a
bank has several, so an account keeps the same colour in every chart.

The palette is built from all accounts, not just the ones being plotted, so
filtering a chart never repaints the survivors. Colours are theme-agnostic: the
frontend lightens any that lack contrast on the dark background.
"""
import colorsys
import json
import logging

from personal_finance.paths import PROJECT_ROOT

logger = logging.getLogger(__name__)

HOLDINGS_COLOR = "#555555"
OTHER_BANK = "Other"

_GOLDEN_RATIO = 0.618033988749895


def bank_of(account) -> str:
    """The bank an account is grouped under; blank banks become 'Other'."""
    return account.bank if isinstance(account.bank, str) and account.bank else OTHER_BANK


def bank_colors(accounts) -> dict[str, str]:
    """Hex colour per bank for every bank in ``accounts`` (Holdings excluded)."""
    return {bank: _hsl_to_hex(*hsl) for bank, hsl in _bank_hsl(accounts).items()}


def account_colors(accounts) -> dict[str, str]:
    """Hex colour per account id: its bank's colour, varied within a bank."""
    bank_hsl = _bank_hsl(accounts)
    colors = {}
    for bank, (h, s, l) in bank_hsl.items():
        ids = sorted(
            acc.account_id
            for acc in accounts.values()
            if acc.account_id != "Holdings" and bank_of(acc) == bank
        )
        # Spread the accounts of one bank across +/-0.15 lightness around it.
        step = 0.30 / (len(ids) - 1) if len(ids) > 1 else 0
        for idx, account_id in enumerate(ids):
            lightness = l if len(ids) == 1 else max(0.25, min(0.75, l - 0.15 + idx * step))
            colors[account_id] = _hsl_to_hex(h, s, lightness)
    if "Holdings" in accounts:
        colors["Holdings"] = HOLDINGS_COLOR
    return colors


def _bank_hsl(accounts) -> dict[str, tuple[float, float, float]]:
    config = _load_brand_colors()
    banks = sorted({bank_of(acc) for acc in accounts.values() if acc.account_id != "Holdings"})
    palette = {}
    hue = 0.0
    for bank in banks:
        if bank in config:
            palette[bank] = _hex_to_hsl(config[bank])
        else:
            palette[bank] = (hue % 1.0, 0.70, 0.45)
            hue += _GOLDEN_RATIO
    return palette


def _load_brand_colors() -> dict[str, str]:
    path = PROJECT_ROOT / "bank_colors.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        logger.warning(f"Ignoring {path}: {error}")
        return {}


def _hsl_to_hex(h: float, s: float, l: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def _hex_to_hsl(hex_str: str) -> tuple[float, float, float]:
    hex_str = hex_str.lstrip("#")
    r, g, b = (int(hex_str[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h, s, l
