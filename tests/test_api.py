import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from uuid import UUID

import numpy as np
import pandas as pd

from personal_finance.api.main import create_app
from personal_finance.figures import holdings_analysis
from tests import offline_prices
from tests.auth_client import signed_in_client
from tests.book_fixtures import simple_sheets
from tests.db_support import reset_database, test_database_url
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

DEMO = Path("data/demo_data.xlsx")


def workbook_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer) as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name, index=False)
    return buffer.getvalue()


def upload(client, content: bytes, name: str = "book.xlsx"):
    return client.post("/api/books/from-workbook", files={"file": (name, content)})


def fake_download(tickers, start="2025-01-01"):
    index = pd.date_range(start, periods=30, freq="B")
    rng = np.random.default_rng(0)
    close = pd.DataFrame(
        100 + rng.normal(0, 1, (len(index), len(tickers))).cumsum(axis=0),
        index=index,
        columns=tickers,
    )
    return pd.concat({"Close": close}, axis=1)


class DemoWorkbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.client = signed_in_client(create_app(frontend_dir=None, database_url=test_database_url()))
        response = upload(cls.client, DEMO.read_bytes())
        assert response.status_code == 201, response.text
        cls.addClassCleanup(cls.client.app.state.books.engine.dispose)
        cls.base = f"/api/books/{response.json()['id']}/versions/1"
        cls.meta = cls.client.get(f"{cls.base}/meta").json()

    def setUp(self):
        holdings_analysis._PRICE_CACHE.clear()

    def test_foreign_account(self):
        rows = {r["id"]: r for r in self.client.get(f"{self.base}/accounts").json()["accounts"]}
        pesos = rows["Peso Savings"]
        self.assertEqual((pesos["balance"], pesos["balance_currency"]), (62831.85, "MXN"))
        self.assertAlmostEqual(pesos["balance_gbp"], 62831.85 * offline_prices.RATE)
        total = self.client.get(f"{self.base}/summary").json()["total_balance"]
        self.assertAlmostEqual(total, sum(r["balance_gbp"] for r in rows.values()))
        self.assertEqual(len(self.meta["exchange_rates"]["rates"]), 1)
        self.assertEqual(self.meta["exchange_rates"]["warnings"], [])
        entries = self.client.get(f"{self.base}/entries", params={"account": "Peso Savings"}).json()
        self.assertEqual(entries["currency"], "MXN")

    def test_foreign_account_without_a_rate(self):
        self.client.app.state.versions.forget(UUID(self.meta["book_id"]))
        self.addCleanup(self.client.app.state.versions.forget, UUID(self.meta["book_id"]))
        with tempfile.TemporaryDirectory() as folder, \
             mock.patch("personal_finance.fx.data_dir", return_value=Path(folder)), \
             mock.patch("personal_finance.fx._fetch", return_value=pd.Series(dtype=float)):
            meta = self.client.get(f"{self.base}/meta").json()
        self.assertIn("Not in the totals: Peso Savings", meta["exchange_rates"]["warnings"][0])
        rows = {r["id"]: r for r in self.client.get(f"{self.base}/accounts").json()["accounts"]}
        self.assertIsNone(rows["Peso Savings"]["balance_gbp"])
        balances = self.client.get(f"{self.base}/balances", params={"accounts": ["Peso Savings"]}).json()
        self.assertIsNone(balances["rows"][0]["Peso Savings"])
        banks = {r["name"]: r for r in self.client.get(f"{self.base}/banks").json()["rows"]}
        self.assertIsNone(banks["Banco Ejemplo"]["account_list"][0]["balance"])
        for path in ("summary", "charts/account-line", "charts/account-line?account=Peso Savings",
                     "charts/balance-treemap", "charts/balances-by-bank", "charts/balances-by-bank?view=account",
                     "charts/monthly-cumulative"):
            self.assertEqual(self.client.get(f"{self.base}/{path}").status_code, 200, path)

    def test_upload_metadata(self):
        self.assertTrue(self.meta["has_holdings"])
        ids = {a["id"] for a in self.meta["accounts"]}
        self.assertNotIn("Holdings", ids)
        self.assertTrue(all(a["uid"] for a in self.meta["accounts"]))
        self.assertIn("Northbank Current", ids)
        self.assertIn("Demo Investments", ids)
        self.assertIn("Example Broker ISA", ids)
        self.assertEqual(self.meta["years"], sorted(self.meta["years"], reverse=True))
        self.assertLessEqual(self.meta["date_min"], self.meta["date_max"])
        self.assertGreater(len(self.meta["months"]), 0)

    def test_summary(self):
        response = self.client.get(f"{self.base}/summary")
        self.assertEqual(response.status_code, 200)
        summary = response.json()
        self.assertEqual(
            summary["active_accounts"] + summary["closed_accounts"], len(self.meta["accounts"])
        )
        # Offline, no holding has a market price: the gain is unknown, as on Investments.
        self.assertIsNone(summary["unrealized_gains"])
        totals = self.client.get(f"{self.base}/investments").json()["totals"]
        self.assertEqual(summary["unpriced_holdings"], totals["current"])
        self.assertGreater(totals["current"], 0)

    def test_accounts_table(self):
        response = self.client.get(f"{self.base}/accounts")
        self.assertEqual(response.status_code, 200, response.text)
        table = response.json()
        self.assertNotIn("stale_after_days", table)
        self.assertIn("covered_through", table["accounts"][0])
        self.assertEqual(
            [row["id"] for row in table["accounts"]], [a["id"] for a in self.meta["accounts"]]
        )
        northbank = next(row for row in table["accounts"] if row["id"] == "Northbank Current")
        self.assertEqual(northbank["account_number"], "5678")
        self.assertRegex(northbank["highest"]["date"], r"^\d{4}-\d{2}-\d{2}$")

    def test_account_detail_endpoints(self):
        for account in ["Northbank Current", "Example Broker ISA"]:
            with self.subTest(account=account):
                entries = self.client.get(f"{self.base}/entries", params={"account": account})
                self.assertEqual(entries.status_code, 200, entries.text)
                self.assertGreater(len(entries.json()["rows"]), 0)
                self.assert_figure("account-flows", account=account)
                self.assert_figure("account-activity", account=account)
        self.assert_figure("account-line", account="Northbank Current", window=1)
        self.assert_figure("account-line", account="Northbank Current", window=30)

    def test_account_detail_needs_a_real_account(self):
        for path in ["entries", "charts/account-flows", "charts/account-activity"]:
            with self.subTest(path=path):
                response = self.client.get(f"{self.base}/{path}", params={"account": "total"})
                self.assertEqual(response.status_code, 422)

    def test_balances_default_to_active_accounts(self):
        table = self.client.get(f"{self.base}/balances").json()
        active = [a["id"] for a in self.meta["accounts"] if a["status"] == "Active"]
        self.assertEqual(table["columns"], ["date"] + active)
        dates = [row["date"] for row in table["rows"]]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_balances_filtered(self):
        response = self.client.get(
            f"{self.base}/balances",
            params={"start": "2025-01-01", "end": "2025-01-31", "accounts": ["Northbank Current"]},
        )
        table = response.json()
        self.assertEqual(table["columns"], ["date", "Northbank Current"])
        self.assertEqual(len(table["rows"]), 31)
        self.assertEqual(table["rows"][0]["date"], "2025-01-31")

    def test_balances_unknown_account(self):
        response = self.client.get(f"{self.base}/balances", params={"accounts": ["Nope"]})
        self.assertEqual(response.status_code, 422)

    def assert_figure(self, path, **params):
        response = self.client.get(f"{self.base}/charts/{path}", params=params)
        self.assertEqual(response.status_code, 200, response.text)
        figure = response.json()
        self.assertIn("data", figure)
        self.assertIn("layout", figure)
        self.assertNotIn("plotly_white", response.text)
        return figure

    def test_charts(self):
        year = self.meta["years"][0]
        mid_month = self.meta["months"][1][:8] + "15"
        self.assert_figure("monthly-diff", year=year)
        cumulative = self.assert_figure("monthly-cumulative")
        self.assertEqual(len(cumulative["data"]), len(self.meta["years"]))
        self.assert_figure("account-line")
        self.assert_figure("account-line", account="Northbank Current")
        self.assert_figure("balance-treemap")
        self.assert_figure("balance-treemap", date=mid_month)
        self.assert_figure("balances-by-bank")
        self.assert_figure("balances-by-bank", view="account")
        self.assert_figure("portfolio-value")

    def test_analysis_charts(self):
        with mock.patch.object(
            holdings_analysis.yf, "download", side_effect=lambda t, start, **_: fake_download(t, start)
        ):
            self.assert_figure("holdings-correlation")
            self.assert_figure("holdings-compare", ticker="DEMO1.L", period="since", benchmark="WORLD.L")
            returns = self.client.get(f"{self.base}/investments/returns")
            self.assertEqual(returns.status_code, 200)
            self.assertIn("DEMO1.L", returns.json()["returns"])

    def test_investments(self):
        response = self.client.get(f"{self.base}/investments")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        current = [p for p in body["positions"] if p["status"] == "current"]
        self.assertEqual(body["totals"]["current"], len(current))
        self.assertGreater(len(current), 0)
        # The table values the holdings exactly as the balances do.
        investments = self.client.app.state.versions.get(UUID(self.meta["book_id"]), 1).investments
        self.assertAlmostEqual(body["totals"]["market_value"], investments["valuation"].iloc[-1], places=6)
        self.assertAlmostEqual(body["totals"]["cost_basis"], investments["balance"].iloc[-1], places=6)
        self.assertAlmostEqual(sum(p["weight"] for p in current), 1.0)
        for position in body["positions"]:
            with self.subTest(isin=position["isin"]):
                self.assertTrue(position["trades"])
                self.assert_figure("holding-price", isin=position["isin"])

    def test_investment_bad_params(self):
        for path, params in [
            ("holding-price", {"isin": "NOPE"}),
            ("holdings-compare", {}),
            ("holdings-compare", {"ticker": "NOPE.L"}),
            ("holdings-compare", {"ticker": "DEMO1.L", "period": "2y"}),
        ]:
            with self.subTest(path=path, params=params):
                response = self.client.get(f"{self.base}/charts/{path}", params=params)
                self.assertEqual(response.status_code, 422)

    def test_analysis_charts_without_prices(self):
        with mock.patch.object(holdings_analysis.yf, "download", return_value=pd.DataFrame()):
            response = self.client.get(f"{self.base}/charts/holdings-correlation")
        self.assertEqual(response.status_code, 503)

    def test_chart_bad_params(self):
        for path, params in [
            ("monthly-diff", {"year": 1900}),
            ("account-line", {"account": "Nope"}),
            ("account-line", {"window": 0}),
            ("balance-treemap", {"date": "1900-01-31"}),
            ("balances-by-bank", {"view": "ticker"}),
        ]:
            with self.subTest(path=path):
                response = self.client.get(f"{self.base}/charts/{path}", params=params)
                self.assertEqual(response.status_code, 422)


class UploadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()

    def setUp(self):
        self.client = signed_in_client(create_app(frontend_dir=None, database_url=test_database_url()))
        self.addCleanup(self.client.app.state.books.engine.dispose)

    def test_validation_error(self):
        sheets = simple_sheets()
        del sheets["Bank A"]
        response = upload(self.client, workbook_bytes(sheets))
        self.assertEqual(response.status_code, 422)
        self.assertIn("has no sheet named 'Bank A'", response.json()["detail"])

    def test_not_a_workbook(self):
        response = upload(self.client, b"date,balance\n", name="book.csv")
        self.assertEqual(response.status_code, 422)
        self.assertIn("Excel workbook", response.json()["detail"])

    def test_without_holdings(self):
        response = upload(self.client, workbook_bytes(simple_sheets()))
        self.assertEqual(response.status_code, 201)
        base = f"/api/books/{response.json()['id']}/versions/1"
        self.assertFalse(self.client.get(f"{base}/meta").json()["has_holdings"])
        self.assertIsNone(self.client.get(f"{base}/summary").json()["unrealized_gains"])
        for chart in ["portfolio-value", "holdings-correlation", "holding-price?isin=X", "holdings-compare?ticker=X"]:
            with self.subTest(chart=chart):
                self.assertEqual(self.client.get(f"{base}/charts/{chart}").status_code, 409)
        for path in ["investments", "investments/returns"]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(f"{base}/{path}").status_code, 409)

    def test_each_workbook_makes_its_own_book(self):
        first = upload(self.client, workbook_bytes(simple_sheets())).json()["id"]
        second = upload(self.client, workbook_bytes(simple_sheets())).json()["id"]
        self.assertNotEqual(first, second)
        for book in (first, second):
            self.assertEqual(self.client.get(f"/api/books/{book}/versions/1/summary").status_code, 200)

    def test_unknown_book_is_404(self):
        response = self.client.get(
            "/api/books/00000000-0000-0000-0000-000000000000/versions/1/charts/account-line"
        )
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
