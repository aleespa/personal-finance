import math
import unittest
from pathlib import Path

import pandas as pd

import dataclasses

from personal_finance.account_stats import account_entries
from personal_finance.books.seed import content_from_workbook
from personal_finance.books.sheets import content_to_sheets
from personal_finance.books.sheets import workbook_to_sheets
from personal_finance.data import create_accounts, create_holdings
from personal_finance.figures.account_detail import (
    monthly_flows,
    plot_account_activity,
    plot_account_flows,
)
from personal_finance.figures.account_line import plot_line_chart_account_plotly
from personal_finance.figures.colors import NEGATIVE, POSITIVE
from datetime import date

from tests.book_fixtures import investment_sheets, simple_sheets
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401


def accounts():
    """'Main' has five entries in 2025; 'Old' closed on 1 April. Data ends 2025-07-01."""
    sheets = {
        "Accounts": pd.DataFrame([
            {"Account id": "Main", "Bank": "Northbank", "Type": "Current", "Currency": "GBP", "Closed date": None},
            {"Account id": "Old", "Bank": "Northbank", "Type": "Savings", "Currency": "GBP", "Closed date": "01/04/2025"},
            {"Account id": "Card", "Bank": "Cardco", "Type": "Credit Card", "Currency": "GBP", "Closed date": None},
        ]),
        # Steps: +200 and -50 on 15 Jan, -200 on 1 Mar, +350 on 1 Jun.
        "Main": pd.DataFrame({
            "Date": ["01/01/2025", "15/01/2025", "15/01/2025", "01/03/2025", "01/06/2025"],
            "Balance": [100.0, 300.0, 250.0, 50.0, 400.0],
            "Transaction number": [1, 2, 3, 4, 5],
        }),
        "Old": pd.DataFrame({
            "Date": ["01/01/2025", "01/03/2025"],
            "Balance": [1000.0, 0.0],
            "Transaction number": [1, 2],
        }),
        "Card": pd.DataFrame({
            "Date": ["01/01/2025", "01/07/2025"],
            "Balance": [0.0, -100.0],
            "Transaction number": [1, 2],
        }),
    }
    result = create_accounts(sheets)
    result.calculate_balances()
    return result


class MonthlyFlowTests(unittest.TestCase):
    def test_flows_per_month(self):
        flows = monthly_flows(accounts(), "Main")
        self.assertEqual([str(p) for p in flows.index], [f"2025-0{m}" for m in range(1, 8)])
        self.assertEqual(flows.loc[pd.Period("2025-01"), "inflow"], 200.0)
        self.assertEqual(flows.loc[pd.Period("2025-01"), "outflow"], -50.0)
        self.assertEqual(flows["net"].tolist(), [150.0, 0.0, -200.0, 0.0, 0.0, 350.0, 0.0])

    def test_opens_on_the_last_two_years(self):
        workbook = workbook_to_sheets(Path("data/demo_data.xlsx"))
        demo = create_accounts(workbook)
        demo.calculate_balances()
        fig = plot_account_flows(demo, "Northbank Current")
        self.assertGreater(len(fig.data[0].x), 24)  # the full history is there to zoom out to
        start, end = (pd.Timestamp(v) for v in fig.layout.xaxis.range)
        last = pd.Timestamp(fig.data[0].x[-1]).to_period("M")
        self.assertEqual(end, (last + 1).to_timestamp())
        self.assertEqual(start, (last - 23).to_timestamp())

    def test_short_histories_show_in_full(self):
        self.assertIsNone(plot_account_flows(accounts(), "Main").layout.xaxis.range)

    def test_shows_in_out_and_net(self):
        fig = plot_account_flows(accounts(), "Main")
        self.assertEqual([t.name for t in fig.data], ["In", "Out", "Net"])
        inflow, outflow, net = fig.data
        self.assertEqual((inflow.marker.color, outflow.marker.color), (POSITIVE, NEGATIVE))
        self.assertEqual(list(inflow.y)[:3], [200.0, 0.0, 0.0])
        self.assertEqual(list(outflow.y)[:3], [-50.0, 0.0, -200.0])
        self.assertEqual(list(net.y)[:3], [150.0, 0.0, -200.0])


class ActivityTests(unittest.TestCase):
    def grid(self, account_id):
        trace = plot_account_activity(accounts(), account_id).data[0]
        return list(trace.y), [None if math.isnan(v) else v for v in trace.z[0]]

    def test_counts_per_month_with_gaps_as_zero(self):
        years, row = self.grid("Main")
        self.assertEqual(years, ["2025"])
        # Jan has three entries; months after the data ends are blank.
        self.assertEqual(row, [3, 0, 1, 0, 0, 1, 0, None, None, None, None, None])

    def test_closed_account_stops_at_closing(self):
        _, row = self.grid("Old")
        self.assertEqual(row[:4], [1, 0, 1, 0])
        self.assertTrue(all(v is None for v in row[4:]))

    def test_marked_for_sequential_theming(self):
        self.assertEqual(plot_account_activity(accounts(), "Main").data[0].meta, "sequential")


class AccountLineTests(unittest.TestCase):
    def test_daily_balance_with_extremes_labelled(self):
        fig = plot_line_chart_account_plotly(accounts(), "Main", window=1)
        markers = fig.data[-1]
        self.assertEqual(list(markers.text), ["Highest £400", "Lowest £50"])
        self.assertEqual(list(markers.y), [400.0, 50.0])

    def test_smoothed_by_default(self):
        smooth = plot_line_chart_account_plotly(accounts(), "Main")
        daily = plot_line_chart_account_plotly(accounts(), "Main", window=1)
        self.assertNotEqual(list(smooth.data[0].y), list(daily.data[0].y))

    def test_window_one_is_daily(self):
        acc = accounts()
        fig = plot_line_chart_account_plotly(acc, "Main", window=1)
        daily = acc.merged_balances["Main"].fillna(0)
        self.assertEqual(list(fig.data[0].y), list(daily.clip(lower=0)))

    def test_window_30_is_rolling_mean(self):
        acc = accounts()
        fig = plot_line_chart_account_plotly(acc, "Main", window=30)
        rolled = acc.merged_balances.rolling(window=30, min_periods=1).mean()["Main"].fillna(0)
        self.assertEqual(list(fig.data[0].y), list(rolled.clip(lower=0)))


class EntriesTests(unittest.TestCase):
    def test_bank_account_entries_newest_first(self):
        table = account_entries(accounts(), "Main")
        self.assertEqual([c["kind"] for c in table["columns"]], ["date", "number", "money", "signed_money"])
        self.assertEqual(table["rows"][0], {"date": "2025-06-01", "transaction_number": 5.0, "balance": 400.0, "change": 350.0})
        self.assertIsNone(table["rows"][-1]["change"])  # opening balance
        self.assertEqual(len(table["rows"]), 5)

    def test_investment_account_lists_its_own_entries(self):
        workbook = workbook_to_sheets(Path("data/demo_data.xlsx"))
        demo = create_accounts(workbook)
        demo.calculate_balances()
        table = account_entries(demo, "Example Broker ISA")
        fields = [c["field"] for c in table["columns"]]
        for field in ["date", "balance", "change", "trade_type", "isin", "name", "shares", "price"]:
            self.assertIn(field, fields)
        self.assertEqual(len(table["rows"]), len(demo["Example Broker ISA"].transactions))
        trades = [r for r in table["rows"] if r["isin"] is not None]
        others = [r for r in table["rows"] if r["isin"] is None]
        self.assertTrue(trades and others)
        self.assertTrue(all(r["trade_type"] in ("Buy", "Sell") and r["shares"] for r in trades))
        self.assertTrue(all(r["shares"] is None and r["price"] is None for r in others))

    def test_trade_amount_is_the_signed_trade_amount(self):
        """A trade's Amount is the trade's, signed (Buy out, Sell in), whatever the entry stored:
        a trade entered by hand stores the cash change, which can be 0."""
        content = content_from_workbook(investment_sheets()).content
        entries = [dataclasses.replace(e, amount=0.0 if e.trade else e.amount) for e in content.entries]
        built = create_accounts(content_to_sheets(dataclasses.replace(content, entries=entries)))
        built.calculate_balances()
        rows = {r["trade_type"]: r["amount"] for r in account_entries(built, "Broker")["rows"] if r["trade_type"]}
        self.assertEqual(rows, {"Buy": -400.0, "Sell": 110.0})

    def test_entries_show_description_amount_reference(self):
        content = content_from_workbook(simple_sheets()).content
        details = {
            date(2025, 2, 1): ("Salary", 50.0, "REF-2"),
            date(2025, 3, 1): ("Groceries", -30.0, None),
        }
        entries = [
            dataclasses.replace(e, description=d[0], amount=d[1], external_id=d[2])
            if (d := details.get(e.date.date())) else e
            for e in content.entries
        ]
        built = create_accounts(content_to_sheets(dataclasses.replace(content, entries=entries)))
        built.calculate_balances()
        table = account_entries(built, "Bank A")
        self.assertEqual(
            [c["field"] for c in table["columns"]],
            ["date", "transaction_number", "description", "amount", "balance", "change", "reference"],
        )
        self.assertEqual(
            [c["kind"] for c in table["columns"]],
            ["date", "number", "text", "signed_money", "money", "signed_money", "text"],
        )
        newest, middle, oldest = table["rows"]
        self.assertEqual((newest["description"], newest["amount"], newest["reference"]), ("Groceries", -30.0, None))
        self.assertEqual((middle["description"], middle["amount"], middle["reference"]), ("Salary", 50.0, "REF-2"))
        self.assertIsNone(oldest["description"])


if __name__ == "__main__":
    unittest.main()
