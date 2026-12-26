"""Run an importer script in a separate process and read its result back."""
import json
import os
import subprocess
import sys
import tempfile
from io import StringIO
from pathlib import Path

import pandas as pd

TIMEOUT_SECONDS = 30
# What Python needs to start. The rest stays out of scripts' sight, above all DATABASE_URL.
# This prevents accidents; it is no protection from a malicious script, which can read files.
_ENVIRONMENT = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "TZ", "LD_LIBRARY_PATH")


class ScriptFailed(Exception):
    def __init__(self, message: str, line: int | None = None):
        super().__init__(message)
        self.message = message
        self.line = line


def run_script(
    source: str, file_name: str, data: bytes, timeout: float = TIMEOUT_SECONDS
) -> pd.DataFrame:
    with tempfile.TemporaryDirectory(prefix="pf-import-") as tmp:
        folder = Path(tmp)
        (folder / "importer.py").write_text(source, encoding="utf-8")
        (folder / "input").write_bytes(data)
        (folder / "name.txt").write_text(file_name, encoding="utf-8")
        try:
            done = subprocess.run(
                [sys.executable, "-I", "-m", "personal_finance.imports.runner", str(folder)],
                timeout=timeout,
                capture_output=True,
                cwd=folder,
                env={k: os.environ[k] for k in _ENVIRONMENT if k in os.environ},
            )
        except subprocess.TimeoutExpired:
            raise ScriptFailed(f"The importer took longer than {timeout:g} seconds.") from None
        error, result = folder / "error.json", folder / "result.json"
        if error.exists():
            info = json.loads(error.read_text(encoding="utf-8"))
            raise ScriptFailed(info["message"], info.get("line"))
        if done.returncode != 0 or not result.exists():
            lines = done.stderr.decode("utf-8", "replace").strip().splitlines()
            raise ScriptFailed(lines[-1] if lines else "The importer stopped without a result.")
        frame = pd.read_json(
            StringIO(result.read_text(encoding="utf-8")),
            orient="split",
            dtype=False,
            precise_float=True,
        ).reset_index(drop=True)
        frame.columns = [str(c) for c in frame.columns]
        if "Date" in frame.columns:
            frame["Date"] = pd.to_datetime(frame["Date"], format="ISO8601")
        for name in ("Amount", "Balance", "Shares", "Price"):
            if name in frame.columns:
                try:
                    frame[name] = pd.to_numeric(frame[name])
                except (ValueError, TypeError):
                    pass  # text stays text; the schema reports the rows
        return frame
