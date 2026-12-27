"""What changes when the app runs on a server: names, docs, files and what scripts can see."""
import logging
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock
from uuid import uuid4

import pandas as pd
import requests

from personal_finance import holdings
from personal_finance.api.main import create_app
from personal_finance.books.seed import content_from_workbook
from personal_finance.books.version import build_version
from personal_finance.data import read_workbook
from personal_finance.paths import PROJECT_ROOT, data_dir
from tests.auth_client import anonymous_client

DUMMY_URL = "postgresql+psycopg://x:x@127.0.0.1:1/x"


def client():
    return anonymous_client(create_app(frontend_dir=None, database_url=DUMMY_URL))


class SettingsTests(unittest.TestCase):
    def status(self, host):
        return client().get("/", headers={"Host": host}).status_code

    def test_allowed_hosts(self):
        self.assertEqual(self.status("books.example.net"), 400)
        with mock.patch.dict(os.environ, {"PF_ALLOWED_HOSTS": "Books.example.net, other.example.net"}):
            for host in ("books.example.net", "books.example.net:443", "other.example.net", "localhost:8000"):
                self.assertEqual(self.status(host), 200)
            self.assertEqual(self.status("evil.example"), 400)

    def test_allowed_hosts_must_be_plain_names(self):
        for value in ("*", "*.example.net", "https://books.example.net", "books.example.net:443"):
            with mock.patch.dict(os.environ, {"PF_ALLOWED_HOSTS": value}):
                with self.assertRaisesRegex(RuntimeError, "plain names"):
                    client()

    def test_api_docs_can_be_turned_off(self):
        self.assertEqual(client().get("/openapi.json").status_code, 200)
        with mock.patch.dict(os.environ, {"PF_API_DOCS": "off"}):
            for path in ("/docs", "/redoc", "/openapi.json"):
                self.assertEqual(client().get(path).status_code, 404)

    def test_data_dir(self):
        with mock.patch.dict(os.environ, {"PF_DATA_DIR": ""}):
            self.assertEqual(data_dir(), PROJECT_ROOT)
        with mock.patch.dict(os.environ, {"PF_DATA_DIR": "/data"}):
            self.assertEqual(data_dir(), Path("/data"))


@unittest.skipUnless(sys.platform == "linux", "only Linux has /proc")
class ImporterIsolationTests(unittest.TestCase):
    def test_scripts_cannot_read_the_servers_environment(self):
        server = """
from personal_finance.api.process import hide_from_children
from personal_finance.imports.run import ScriptFailed, run_script
hide_from_children()
try:
    run_script("import os\\ndef parse(file):\\n    open(f'/proc/{os.getppid()}/environ').read()", "f.csv", b"")
except ScriptFailed as error:
    print(error)
"""
        done = subprocess.run([sys.executable, "-c", server], capture_output=True, text=True, cwd=PROJECT_ROOT)
        if hasattr(os, "getuid") and os.getuid() == 0:
            self.skipTest("root can read every process")
        self.assertIn("PermissionError", done.stdout, done.stderr)


class PriceCacheTests(unittest.TestCase):
    DAYS = pd.date_range("2025-03-06", "2025-03-10")  # Thursday to Monday

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for patch in (
            mock.patch.object(holdings, "data_dir", return_value=self.folder),
            mock.patch.object(holdings, "_fetch_from_eodhd", return_value=pd.Series(dtype=float)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        logging.disable(logging.WARNING)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.trades = pd.DataFrame({
            "date": [self.DAYS[0]], "isin": ["XS0000000001"], "yf_name": ["DEMO1.L"], "shares": [1.0], "price": [90.0],
        })

    def prices(self, fetched):
        with mock.patch.object(holdings, "_fetch_from_yf", return_value=fetched) as fetch:
            history = holdings.price_history(self.trades, self.DAYS[-1])
        return history.prices["XS0000000001"], fetch.call_count

    def test_a_failed_download_is_tried_again(self):
        prices, _ = self.prices(pd.Series(dtype=float))
        self.assertEqual(prices.iloc[-1], 90.0)
        weekdays = self.DAYS[[0, 1, 4]]
        prices, calls = self.prices(pd.Series([100.0, 101.0, 102.0], index=weekdays))
        self.assertEqual((calls, prices.iloc[-1]), (1, 102.0))
        # Now the weekend is known to have no prices, so nothing is asked for.
        _, calls = self.prices(pd.Series(dtype=float))
        self.assertEqual(calls, 0)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["price_cache.csv"])


    def test_a_version_reads_the_cache_once(self):
        content = content_from_workbook(read_workbook("data/demo_data.xlsx")).content
        with mock.patch.object(holdings, "_fetch_from_yf", return_value=pd.Series(dtype=float)), \
             mock.patch.object(holdings, "_market_prices", wraps=holdings._market_prices) as looked_up, \
             mock.patch("personal_finance.fx.data_dir", return_value=self.folder), \
             mock.patch("personal_finance.fx._fetch", return_value=pd.Series(dtype=float)):
            build_version(content, date(2025, 6, 1), uuid4(), 1)
        looked_up.assert_called_once()


class EodhdLogTests(unittest.TestCase):
    def test_the_api_key_stays_out_of_the_log(self):
        response = requests.Response()
        response.status_code, response.url = 402, "https://eodhd.example/?api_token=sekret"
        with mock.patch.dict(os.environ, {"EODHD_API_KEY": "sekret"}), \
             mock.patch.object(holdings.requests, "get", return_value=response), \
             self.assertLogs(holdings.logger, "WARNING") as logs:
            holdings._fetch_from_eodhd("XS0000000001", pd.Timestamp("2025-01-01"), pd.Timestamp("2025-01-02"))
        self.assertIn("HTTPError 402", logs.output[0])
        self.assertNotIn("sekret", logs.output[0])


if __name__ == "__main__":
    unittest.main()
