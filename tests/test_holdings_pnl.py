import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

from personal_finance.account import AccountList
from personal_finance.figures.colors import CATEGORICAL, INK, OTHER
from personal_finance.figures.holdings_pnl import OTHER_HOLDINGS, plot_holdings_pnl
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401


def holdings(series: dict[str, tuple[list[float], list[float]]]) -> AccountList:
    """A Holdings account from {name: (pnl per day, invested per day)}."""
    days = len(next(iter(series.values()))[0])
    frame = {"date": pd.date_range("2025-01-01", periods=days)}
    for name, (pnl, invested) in series.items():
        frame[name] = pnl
        frame[f"{name}_valuation"] = np.add(pnl, invested)
        frame[f"{name}_invested"] = invested
    frame["balance"] = frame["valuation"] = frame["transaction_number"] = range(days)
    transactions = pd.DataFrame(frame)
    return AccountList({"Holdings": SimpleNamespace(account_id="Holdings", transactions=transactions)})


def traces(fig):
    return {t.name: t for t in fig.data}


class HoldingsPnlTests(unittest.TestCase):
    def test_total_and_one_line_per_holding(self):
        fig = plot_holdings_pnl(holdings({
            "Fund A": ([10, 20, 30], [100, 100, 100]),
            "Fund B": ([-5, -15, 5], [50, 50, 50]),
        }), None, None)
        lines = traces(fig)
        self.assertEqual(list(lines), ["Total", "Fund A", "Fund B"])
        self.assertEqual(list(lines["Total"].y), [5, 5, 35])
        self.assertEqual(lines["Total"].line.color, INK)
        self.assertGreater(lines["Total"].line.width, lines["Fund A"].line.width)
        self.assertTrue(all(t.stackgroup is None for t in fig.data))

    def test_lines_are_blank_while_not_held(self):
        fig = plot_holdings_pnl(holdings({
            "Sold": ([4, 0, 0], [100, 0, 0]),
            "Bought": ([0, 0, 7], [0, 0, 60]),
        }), None, None)
        lines = traces(fig)
        self.assertEqual(list(np.isnan(np.asarray(lines["Sold"].y, dtype=float))), [False, True, True])
        self.assertEqual(list(np.isnan(np.asarray(lines["Bought"].y, dtype=float))), [True, True, False])
        self.assertEqual(list(lines["Total"].y)[0], 4)
        self.assertTrue(np.isnan(lines["Total"].y[1]))

    def test_colours_follow_the_size_ranking(self):
        fig = plot_holdings_pnl(holdings({
            "Small": ([1, 2], [10, 10]),
            "Big": ([-90, 50], [10, 10]),
        }), None, None)
        lines = traces(fig)
        self.assertEqual(lines["Big"].line.color, CATEGORICAL[0])
        self.assertEqual(lines["Small"].line.color, CATEGORICAL[1])

    def test_more_than_eight_holdings_fold_into_other(self):
        series = {f"H{i}": ([float(i + 1)] * 2, [10, 10]) for i in range(10)}
        lines = traces(plot_holdings_pnl(holdings(series), None, None))
        self.assertEqual(len(lines), 1 + 7 + 1)
        self.assertEqual(lines[OTHER_HOLDINGS].line.color, OTHER)
        # H0, H1 and H2 are the smallest: 1 + 2 + 3.
        self.assertEqual(list(lines[OTHER_HOLDINGS].y), [6.0, 6.0])

    def test_eight_holdings_all_get_a_colour(self):
        series = {f"H{i}": ([float(i + 1)] * 2, [10, 10]) for i in range(8)}
        lines = traces(plot_holdings_pnl(holdings(series), None, None))
        self.assertNotIn(OTHER_HOLDINGS, lines)
        self.assertEqual(len(lines), 9)

    def test_no_holdings_account(self):
        self.assertIsNone(plot_holdings_pnl(AccountList({}), None, None))


if __name__ == "__main__":
    unittest.main()
