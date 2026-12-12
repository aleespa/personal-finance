import unittest
from datetime import date
from unittest import mock

import numpy as np
import pandas as pd

from personal_finance.figures import holdings_analysis
from personal_finance.figures.holdings_analysis import (
    plot_compare,
    plot_correlation_heatmap,
    ticker_returns,
)
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

TICKERS = ["AAA.L", "BBB.L"]


def fake_download():
    """A frame shaped like yf.download's output for two tickers."""
    index = pd.date_range("2025-01-01", periods=30, freq="B")
    rng = np.random.default_rng(0)
    close = pd.DataFrame(
        100 + rng.normal(0, 1, (len(index), len(TICKERS))).cumsum(axis=0),
        index=index,
        columns=TICKERS,
    )
    return pd.concat({"Close": close}, axis=1)


NAMES = {"AAA.L": "Alpha Fund", "BBB.L": "Beta Fund"}
LINES = [{"ticker": "AAA.L", "name": "Alpha Fund", "highlight": True}, {"ticker": "BBB.L", "name": "Beta Fund"}]


class TestHoldingsAnalysis(unittest.TestCase):
    def setUp(self):
        holdings_analysis._PRICE_CACHE.clear()

    def patch_download(self, value):
        return mock.patch.object(holdings_analysis.yf, "download", return_value=value)

    def test_failed_download_returns_none(self):
        with self.patch_download(pd.DataFrame()) as download:
            self.assertIsNone(plot_correlation_heatmap(TICKERS, NAMES))
            self.assertIsNone(ticker_returns(TICKERS))
        # Failures are not cached, so each caller retries the download.
        self.assertEqual(download.call_count, 2)

    def test_returns_heatmap_share_one_download(self):
        with self.patch_download(fake_download()) as download:
            self.assertIsNotNone(plot_correlation_heatmap(TICKERS, NAMES))
            self.assertIsNotNone(ticker_returns(list(reversed(TICKERS))))
        download.assert_called_once()

    def test_last_year_window_ends_on_end_date(self):
        with self.patch_download(fake_download()) as download:
            plot_correlation_heatmap(TICKERS, NAMES, end=date(2025, 6, 30))
        start, end = download.call_args.kwargs["start"], download.call_args.kwargs["end"]
        self.assertEqual(pd.Timestamp(start).date(), date(2024, 6, 30))
        self.assertEqual(pd.Timestamp(end).date(), date(2025, 7, 1))

    def test_ticker_returns(self):
        prices = fake_download()["Close"]
        with self.patch_download(fake_download()):
            returns = ticker_returns(TICKERS)
        first = returns["AAA.L"]
        self.assertAlmostEqual(first["return_1y"], prices["AAA.L"].iloc[-1] / prices["AAA.L"].iloc[0] - 1)
        self.assertGreater(first["volatility_1y"], 0)
        self.assertEqual(first["spark"][-1], round(prices["AAA.L"].iloc[-1], 4))

    def test_heatmap_uses_names_and_hides_the_diagonal(self):
        with self.patch_download(fake_download()):
            fig = plot_correlation_heatmap(TICKERS, NAMES)
        heatmap = fig.data[0]
        self.assertEqual(set(heatmap.x), {"Alpha Fund", "Beta Fund"})
        self.assertTrue(np.isnan(heatmap.z[0][0]))
        self.assertEqual(fig.layout.coloraxis.cmin, -1)

    def test_compare_indexes_to_100_with_returns_in_the_legend(self):
        with self.patch_download(fake_download()):
            fig = plot_compare(LINES + [{"ticker": "BBB.L", "name": "Bench", "benchmark": True}],
                               date(2025, 1, 1), date(2025, 2, 11))
        lines = [t for t in fig.data if t.showlegend is not False]
        self.assertEqual(len(lines), 3)
        for trace in lines:
            self.assertAlmostEqual(trace.y[0], 100)
        alpha = next(t for t in lines if t.name.startswith("Alpha Fund"))
        self.assertEqual(alpha.line.width, 3.5)
        change = alpha.y[-1] / 100 - 1
        self.assertTrue(alpha.name.endswith(f"{change:+.1%}"))
        bench = next(t for t in lines if t.name.startswith("Bench"))
        self.assertEqual(bench.line.dash, "dash")
        changes = [t.y[-1] for t in lines]
        self.assertEqual(changes, sorted(changes, reverse=True))

    def test_downloads_hold_the_shared_lock(self):
        # yf.download isn't thread-safe: concurrent requests mixed up each other's columns.
        from personal_finance.holdings import YF_DOWNLOAD_LOCK

        def download(*_, **__):
            self.assertTrue(YF_DOWNLOAD_LOCK.locked())
            return fake_download()

        with mock.patch.object(holdings_analysis.yf, "download", side_effect=download):
            self.assertIsNotNone(ticker_returns(TICKERS))
        self.assertFalse(YF_DOWNLOAD_LOCK.locked())

    def test_compare_without_prices(self):
        with self.patch_download(pd.DataFrame()):
            self.assertIsNone(plot_compare(LINES, date(2025, 1, 1), date(2025, 2, 11)))


if __name__ == "__main__":
    unittest.main()
