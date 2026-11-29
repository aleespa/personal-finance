"""Prototype of the helpers an importer script gets (the app would provide these).

Contract: an importer defines parse(file: ImportFile) -> pd.DataFrame, rows oldest first.
Bank layout columns: Date (required), Amount and/or Balance (at least one), optional
Description, Reference, Account (routes rows when a file holds several accounts); any other
column is kept as extra data. Investment layout: Date, Type, ISIN, Name, Shares, Price, Amount
(Balance optional), as in the workbook.
"""
from html.parser import HTMLParser
from io import BytesIO, StringIO

import pandas as pd


class ImportFile:
    def __init__(self, name: str, data: bytes):
        self.name, self.data = name, data

    def text(self, encoding: str = "utf-8-sig") -> str:
        return self.data.decode(encoding)

    def csv(self, encoding: str = "utf-8-sig", **options) -> pd.DataFrame:
        return pd.read_csv(StringIO(self.text(encoding)), **options)

    def excel(self, sheet=0, header: str | None = None) -> pd.DataFrame:
        """A sheet; with header=<a column name>, the table starts at the row holding it."""
        raw = pd.read_excel(BytesIO(self.data), sheet_name=sheet, header=None, engine="calamine")
        return _from_header(raw.astype(object).where(raw.notna(), None).values.tolist(), header)

    def html_table(self, header: str, encoding: str = "utf-8") -> pd.DataFrame:
        """The HTML table rows, starting at the row whose cells include `header`."""
        parser = _Rows()
        parser.feed(self.text(encoding))
        return _from_header(parser.rows, header)


def money(values: pd.Series) -> pd.Series:
    """Text like '£1,234.56' or '-12.30' to numbers; blank cells become 0."""
    text = values.astype("string").fillna("").str.replace(r"[^0-9.\-]", "", regex=True)
    return pd.to_numeric(text.replace("", "0"))


def dates(values: pd.Series, fmt: str) -> pd.Series:
    """Parse with an explicit format (e.g. "%d/%m/%Y", or "ISO8601"); never guessed."""
    return pd.to_datetime(values, format=fmt)


def clean(values: pd.Series) -> pd.Series:
    """Collapse tabs and runs of spaces."""
    return values.astype("string").str.replace(r"\s+", " ", regex=True).str.strip()


def _from_header(rows: list[list], header: str | None) -> pd.DataFrame:
    start = 0
    if header is not None:
        start = next(
            (
                i for i, row in enumerate(rows)
                if any(str(cell).strip() == header for cell in row if cell is not None)
            ),
            None,
        )
        if start is None:
            raise ValueError(f"No row contains the header '{header}'.")
    names = [str(c).strip() if c not in (None, "") else None for c in rows[start]]
    width = len(names)
    body = [list(r[:width]) + [None] * (width - len(r)) for r in rows[start + 1:]]
    frame = pd.DataFrame(body, columns=[n or f"_{i}" for i, n in enumerate(names)])
    frame = frame[[n for n in frame.columns if not n.startswith("_")]]
    return frame.replace("", None).dropna(how="all").reset_index(drop=True)


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self._row, self._cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th"):
            self._cell = ""

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._row is not None:
            self._row.append((self._cell or "").strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell += data
