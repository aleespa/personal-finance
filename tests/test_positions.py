import unittest
from datetime import date
from types import SimpleNamespace

import pandas as pd

from personal_finance.holdings import PriceHistory
from personal_finance.positions import (
    average_cost_series,
    dividends_from_entries,
    period_start,
    positions,
)


def trades(rows):
    return pd.DataFrame(
        rows, columns=["date", "account", "full_name", "isin", "yf_name", "shares", "price", "amount"]
    ).assign(date=lambda f: pd.to_datetime(f["date"]))


def flat_prices(values: dict[str, float], start="2025-01-01", end="2025-12-31", through=None):
    days = pd.date_range(start, end, freq="D")
    frame = pd.DataFrame({isin: [price] * len(days) for isin, price in values.items()}, index=days)
    market = through if through is not None else {isin: days[-1] for isin in values}
    return PriceHistory(frame, market)


TRADES = trades([
    ["2025-01-10", "ISA", "Alpha Fund", "AAA", "AAA.L", 10.0, 10.0, 100.0],
    ["2025-02-10", "ISA", "Alpha Fund", "AAA", "AAA.L", 10.0, 20.0, 200.0],
    ["2025-03-10", "GIA", "Alpha Fund", "AAA", "AAA.L", 5.0, 30.0, 150.0],
    ["2025-04-10", "ISA", "Alpha Fund", "AAA", "AAA.L", -4.0, 25.0, 100.0],
    ["2025-01-15", "GIA", "Beta Co", "BBB", None, 2.0, 50.0, 100.0],
    ["2025-06-15", "GIA", "Beta Co", "BBB", None, -2.0, 40.0, 80.0],
])


class PositionsTests(unittest.TestCase):
    def setUp(self):
        self.result = positions(TRADES, flat_prices({"AAA": 22.0, "BBB": 45.0}), None, date(2025, 12, 31))
        self.rows = {r["isin"]: r for r in self.result["positions"]}

    def test_average_cost_per_account_and_realized_gain(self):
        alpha = self.rows["AAA"]
        # ISA: 20 shares at 15 average, sells 4 at 25 -> 40 realized, 16 left at 15.
        # GIA: 5 at 30. Together: 21 shares, cost 240 + 150.
        self.assertEqual(alpha["status"], "current")
        self.assertAlmostEqual(alpha["shares"], 21.0)
        self.assertAlmostEqual(alpha["cost_basis"], 390.0)
        self.assertAlmostEqual(alpha["avg_cost"], 390.0 / 21)
        self.assertAlmostEqual(alpha["realized"], 40.0)
        self.assertAlmostEqual(alpha["market_value"], 21 * 22.0)
        self.assertAlmostEqual(alpha["unrealized"], 21 * 22.0 - 390.0)
        self.assertEqual([a["account"] for a in alpha["accounts"]], ["GIA", "ISA"])
        self.assertEqual(alpha["first_bought"], date(2025, 1, 10))
        self.assertEqual(alpha["trades"][0]["type"], "Sell")
        self.assertEqual(alpha["trades"][0]["shares"], 4.0)

    def test_sold_out_holding_is_closed_with_its_loss(self):
        beta = self.rows["BBB"]
        self.assertEqual(beta["status"], "closed")
        self.assertIsNone(beta["market_value"])
        self.assertEqual(beta["accounts"], [])
        self.assertAlmostEqual(beta["realized"], -20.0)
        self.assertIsNone(beta["ticker"])

    def test_totals_cover_current_holdings(self):
        totals = self.result["totals"]
        self.assertEqual((totals["current"], totals["closed"]), (1, 1))
        self.assertAlmostEqual(totals["market_value"], 21 * 22.0)
        self.assertAlmostEqual(totals["realized_year"], 20.0)
        self.assertEqual(totals["sales_year"], 2)
        self.assertAlmostEqual(self.rows["AAA"]["weight"], 1.0)
        self.assertEqual([r["isin"] for r in self.result["positions"]], ["AAA", "BBB"])

    def test_trade_price_fallback_is_flagged(self):
        result = positions(
            TRADES, flat_prices({"AAA": 22.0, "BBB": 45.0}, through={"AAA": None}), None, date(2025, 12, 31)
        )
        alpha = result["positions"][0]
        self.assertEqual(alpha["price_source"], "trade")
        self.assertIsNone(result["totals"]["prices_through"])
        # The gain on a stand-in price is unknown, for the holding and in the total.
        self.assertIsNone(alpha["unrealized"])
        self.assertIsNone(alpha["unrealized_pct"])
        self.assertIsNone(result["totals"]["unrealized"])
        self.assertIsNone(result["totals"]["unrealized_pct"])
        self.assertEqual(result["totals"]["unpriced"], 1)
        self.assertAlmostEqual(result["totals"]["market_value"], 21 * 22.0)

    def test_total_gain_leaves_out_holdings_without_a_market_price(self):
        held = TRADES.iloc[:5]  # before Beta is sold
        prices = flat_prices({"AAA": 22.0, "BBB": 60.0}, through={"AAA": pd.Timestamp("2025-12-31"), "BBB": None})
        totals = positions(held, prices, None, date(2025, 12, 31))["totals"]
        self.assertAlmostEqual(totals["market_value"], 21 * 22.0 + 120.0)
        self.assertAlmostEqual(totals["cost_basis"], 490.0)
        self.assertAlmostEqual(totals["unrealized"], 21 * 22.0 - 390.0)
        self.assertAlmostEqual(totals["unrealized_pct"], (21 * 22.0 - 390.0) / 390.0)
        self.assertEqual(totals["unpriced"], 1)

    def test_total_gain_is_zero_when_everything_is_sold(self):
        sold = TRADES[TRADES["isin"] == "BBB"]
        totals = positions(sold, flat_prices({"BBB": 45.0}), None, date(2025, 12, 31))["totals"]
        self.assertEqual((totals["unrealized"], totals["unpriced"]), (0, 0))

    def test_market_price_date_is_the_last_market_day(self):
        prices = flat_prices({"AAA": 22.0}, through={"AAA": pd.Timestamp("2025-12-20")})
        alpha = positions(TRADES, prices, None, date(2025, 12, 31))["positions"][0]
        self.assertEqual(alpha["price_source"], "market")
        self.assertEqual(alpha["price_date"], date(2025, 12, 20))

    def test_dividends_by_isin(self):
        entries = [
            SimpleNamespace(date=pd.Timestamp("2025-06-01"), amount=3.0, raw={"type": "Dividend", "isin": "AAA"}),
            SimpleNamespace(date=pd.Timestamp("2024-06-01"), amount=2.0, raw={"type": "Dividend", "isin": "AAA"}),
            SimpleNamespace(date=pd.Timestamp("2025-06-01"), amount=9.0, raw={"type": "Dividend"}),
            SimpleNamespace(date=pd.Timestamp("2025-06-01"), amount=5.0, raw={"type": "Interest", "isin": "AAA"}),
        ]
        dividends = dividends_from_entries(entries)
        alpha = positions(TRADES, flat_prices({"AAA": 22.0}), dividends, date(2025, 12, 31))["positions"][0]
        self.assertAlmostEqual(alpha["dividends"], 5.0)
        self.assertAlmostEqual(alpha["dividends_12m"], 3.0)

    def test_no_trades(self):
        self.assertIsNone(positions(None, None, None, date(2025, 1, 1)))

    def test_average_cost_series(self):
        days = pd.date_range("2025-01-01", "2025-07-01", freq="D")
        series = average_cost_series(TRADES, "AAA", days)
        self.assertTrue(pd.isna(series[pd.Timestamp("2025-01-05")]))
        self.assertAlmostEqual(series[pd.Timestamp("2025-01-20")], 10.0)
        self.assertAlmostEqual(series[pd.Timestamp("2025-02-20")], 15.0)
        self.assertAlmostEqual(series[pd.Timestamp("2025-05-01")], 390.0 / 21)

    def test_period_start(self):
        end = date(2025, 8, 31)
        self.assertEqual(period_start("1m", end), date(2025, 7, 31))
        self.assertEqual(period_start("6m", end), date(2025, 2, 28))
        self.assertEqual(period_start("ytd", end), date(2025, 1, 1))
        self.assertEqual(period_start("1y", end), date(2024, 8, 31))
        self.assertEqual(period_start("since", end, date(2023, 3, 1)), date(2023, 3, 1))


if __name__ == "__main__":
    unittest.main()
