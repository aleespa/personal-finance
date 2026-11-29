"""The child process that runs an importer script (see run.py).

Usage: python -I -m personal_finance.imports.runner <folder>
Reads importer.py, input and name.txt from the folder; writes result.json or error.json.
Always exits 0 once it got as far as running the script.
"""
import json
import sys
import traceback
from pathlib import Path


DATE_MESSAGE = "'Date' must be datetime values; use dates(...)."


def _is_datetime(column) -> bool:
    import pandas as pd

    if pd.api.types.is_datetime64_any_dtype(column):
        return True
    # Mixed time zone offsets leave an object column of Timestamps.
    return column.dtype == object and bool(column.map(lambda v: isinstance(v, pd.Timestamp)).all())


def main(folder: Path) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        source = (folder / "importer.py").read_text(encoding="utf-8")
        name = (folder / "name.txt").read_text(encoding="utf-8")
        data = (folder / "input").read_bytes()
        import pandas as pd
        from pf_import import ImportFile

        namespace: dict = {"__name__": "importer"}
        exec(compile(source, "importer", "exec"), namespace)
        if "parse" not in namespace:
            raise ValueError("The importer must define parse(file).")
        result = namespace["parse"](ImportFile(name, data))
        if not isinstance(result, pd.DataFrame):
            raise TypeError(f"parse must return a pandas DataFrame (got {type(result).__name__}).")
        for column in result.columns:
            if str(column).strip().lower() == "date" and not _is_datetime(result[column]):
                raise TypeError(DATE_MESSAGE)
        (folder / "result.json").write_text(
            result.to_json(orient="split", date_format="iso", date_unit="us"), encoding="utf-8"
        )
    except BaseException as error:  # SystemExit and KeyboardInterrupt included
        line = None
        for frame in traceback.extract_tb(error.__traceback__):
            if frame.filename == "importer":
                line = frame.lineno
        if isinstance(error, SyntaxError) and line is None:
            line = error.lineno
        if isinstance(error, TypeError) and str(error).startswith(("parse must return", DATE_MESSAGE)):
            message = str(error)
        else:
            message = f"{type(error).__name__}: {error}"
        (folder / "error.json").write_text(
            json.dumps({"message": message, "line": line}), encoding="utf-8"
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
