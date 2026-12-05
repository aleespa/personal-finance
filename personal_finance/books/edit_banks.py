"""Pure bank edits: rename and recolour, as a Change from a Book's open rows."""
from dataclasses import replace
from uuid import UUID

from personal_finance.books.banks import check_color, check_name
from personal_finance.books.content import BookContent
from personal_finance.books.editing import Change, EditInvalid
from personal_finance.books.repository import BookRows, Closures

KIND = "bank change"


def edit_bank(rows: BookRows, bank_uid: UUID, name: str | None, color: str | None) -> Change:
    found = next(((i, b) for i, b in rows.banks if b.bank_uid == bank_uid), None)
    if found is None:
        raise EditInvalid([(("path", "bank_uid"), "Unknown bank.")])
    row_id, old = found
    problems = []
    new_name = old.name if name is None else name.strip()
    if new_name != old.name:
        if old.holdings:
            problems.append((("body", "name"), "The Holdings colour can be changed, not its name."))
        elif (message := check_name(new_name, (b for _, b in rows.banks), bank_uid)) is not None:
            problems.append((("body", "name"), message))
    new_color = old.color if color is None else color
    if (message := check_color(new_color)) is not None:
        problems.append((("body", "color"), message))
    if problems:
        raise EditInvalid(problems)
    new = replace(old, name=new_name, color=new_color.lower())
    if new == old:
        raise EditInvalid([(("body",), "Nothing to save.")])
    if new.name != old.name and new.color != old.color:
        summary = f"Renamed bank {old.name} to {new.name} and changed its colour"
    elif new.name != old.name:
        summary = f"Renamed bank {old.name} to {new.name}"
    else:
        summary = f"Changed the colour of {old.name}"
    return Change(KIND, summary, BookContent([], [], {}, banks=[new]), Closures(banks=[row_id]))
