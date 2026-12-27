"""Pure bank rules: names and colours."""
import re
from collections.abc import Iterable
from uuid import UUID

from personal_finance.books.content import BankRecord
from personal_finance.figures.colors import CATEGORICAL

NO_BANK = "No bank"
_RESERVED = {NO_BANK.casefold()}
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def bank_key(name: str) -> str:
    """Bank names are compared ignoring case and surrounding spaces."""
    return name.strip().casefold()


def check_name(name: str, banks: Iterable[BankRecord], own_uid: UUID | None) -> str | None:
    """The problem with a bank name, or None. `banks` are the open banks; `own_uid` is the bank renamed."""
    stripped = name.strip()
    if not stripped:
        return "Bank name is required."
    if bank_key(stripped) in _RESERVED:
        return f"'{stripped}' is a reserved name."
    for bank in banks:
        if bank.bank_uid != own_uid and bank_key(bank.name) == bank_key(stripped):
            return f"There is already a bank called {bank.name}."
    return None


def check_color(color: str) -> str | None:
    return None if _COLOR.fullmatch(color) else "Colour must look like #1a2b3c."


def default_color(banks: Iterable[BankRecord]) -> str:
    """The first palette colour no bank uses; past eight banks, the palette cycles."""
    own = list(banks)
    used = {b.color.lower() for b in own}
    for color in CATEGORICAL:
        if color not in used:
            return color
    return CATEGORICAL[len(own) % len(CATEGORICAL)]
