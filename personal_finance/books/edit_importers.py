"""Pure importer edits: each returns a Change computed from a Book's open rows."""
import ast
import sys
from dataclasses import dataclass
from uuid import UUID, uuid4

from personal_finance.books.content import BookContent, ImporterRecord
from personal_finance.books.editing import Change, EditInvalid
from personal_finance.books.repository import BookRows, Closures

KIND = "importer change"
ALLOWED_MODULES = sys.stdlib_module_names | {"pandas", "pf_import"}
Problem = tuple[tuple[str | int, ...], str]


@dataclass(frozen=True)
class ImporterInput:
    name: str
    source: str
    account_uid: UUID | None
    routes: dict[str, UUID] | None


def check_source(source: str) -> list[Problem]:
    """Problems with an importer script, without running it."""
    loc = ("body", "source")
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [(loc, f"Line {error.lineno or 1}: {error.msg}.")]
    problems: list[Problem] = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = ["." * node.level + (node.module or "")] if node.level else [node.module or ""]
        for name in names:
            if name.split(".")[0] not in ALLOWED_MODULES:  # a relative name starts with "."
                problems.append((node.lineno, (
                    loc, f"Line {node.lineno}: '{name}' can't be imported; "
                    "importers can use the standard library, pandas and pf_import.",
                )))
    problems.sort(key=lambda p: p[0])
    found = [p for _, p in problems]
    has_parse = any(
        isinstance(n, ast.FunctionDef) and n.name == "parse" and len(n.args.args) == 1
        and not (n.args.vararg or n.args.kwonlyargs or n.args.kwarg or n.args.posonlyargs)
        for n in tree.body
    )
    if not has_parse:
        found.append((loc, "The importer must define parse(file)."))
    return found


def add_importer(rows: BookRows, data: ImporterInput) -> Change:
    record = _record(uuid4(), data)
    _validate(rows, data, None)
    return Change(KIND, f"Added importer {record.name}", BookContent([], [], {}, importers=[record]), Closures())


def edit_importer(rows: BookRows, importer_uid: UUID, data: ImporterInput) -> Change:
    row_id, old = _find(rows, importer_uid)
    _validate(rows, data, old)
    new = _record(importer_uid, data)
    if new == old:
        raise EditInvalid([(("body",), "Nothing to save.")])
    return Change(KIND, f"Saved importer {new.name}", BookContent([], [], {}, importers=[new]),
                  Closures(importers=[row_id]))


def delete_importer(rows: BookRows, importer_uid: UUID) -> Change:
    row_id, old = _find(rows, importer_uid)
    return Change(KIND, f"Deleted importer {old.name}", BookContent([], [], {}), Closures(importers=[row_id]))


def _find(rows: BookRows, importer_uid: UUID) -> tuple[int, ImporterRecord]:
    for row_id, importer in rows.importers:
        if importer.importer_uid == importer_uid:
            return row_id, importer
    raise EditInvalid([(("path", "importer_uid"), "Unknown importer.")])


def _record(uid: UUID, data: ImporterInput) -> ImporterRecord:
    routes = {k.strip(): v for k, v in data.routes.items()} if data.routes else None
    return ImporterRecord(uid, data.name.strip(), data.source, data.account_uid, routes)


def _validate(rows: BookRows, data: ImporterInput, own: ImporterRecord | None) -> None:
    problems: list[Problem] = []
    name = data.name.strip()
    taken = {i.name.lower() for _, i in rows.importers if own is None or i.importer_uid != own.importer_uid}
    if not name:
        problems.append((("body", "name"), "Name is required."))
    elif name.lower() in taken:
        problems.append((("body", "name"), f"An importer named {name} already exists."))
    problems.extend(check_source(data.source))
    accounts = {a.account_uid: a for _, a in rows.accounts}

    def problem_with(uid: UUID) -> str | None:
        account = accounts.get(uid)
        if account is None:
            return "Account not found."
        return f"Account {account.account_id} is closed." if account.closed_date is not None else None

    if (data.account_uid is None) == (not data.routes):
        problems.append((("body", "account_uid"), "Choose one account or a routing table."))
    elif data.account_uid is not None:
        if (msg := problem_with(data.account_uid)) is not None:
            problems.append((("body", "account_uid"), msg))
    else:
        stripped = [v.strip() for v in data.routes]
        for value in dict.fromkeys(v for v in stripped if v and stripped.count(v) > 1):
            problems.append((("body", "routes", value), f"Routing value '{value}' is listed twice."))
        for value, uid in data.routes.items():
            if not value.strip():
                problems.append((("body", "routes"), "Routing values can't be blank."))
            elif (msg := problem_with(uid)) is not None:
                problems.append((("body", "routes", value.strip()), msg))
    if problems:
        raise EditInvalid(problems)
