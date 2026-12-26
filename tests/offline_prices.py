"""Keep tests off the network and away from the real price cache.

Import ``setUpModule`` and ``tearDownModule`` into a test module (unittest
runs them around the module) and every price lookup in it returns nothing, so
holdings fall back to their cost basis. The price cache is redirected to a
temporary directory, leaving the repository's ``price_cache.csv`` alone.
"""
import logging
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

import pandas as pd

_stack: ExitStack | None = None
_LOGGER = "personal_finance.holdings"


def start() -> None:
    global _stack
    stop()
    _stack = ExitStack()
    logger = logging.getLogger(_LOGGER)
    previous = logger.level
    logger.setLevel(logging.ERROR)  # the cost-basis fallback warning is expected here
    _stack.callback(logger.setLevel, previous)
    tmp = _stack.enter_context(tempfile.TemporaryDirectory())
    _stack.enter_context(mock.patch("personal_finance.holdings.data_dir", return_value=Path(tmp)))
    for name in ("_fetch_from_yf", "_fetch_from_eodhd"):
        _stack.enter_context(
            mock.patch(f"personal_finance.holdings.{name}", return_value=pd.Series(dtype=float))
        )


def stop() -> None:
    global _stack
    if _stack is not None:
        _stack.close()
        _stack = None


setUpModule = start
tearDownModule = stop
