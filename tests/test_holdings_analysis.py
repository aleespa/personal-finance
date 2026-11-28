import unittest
from datetime import date
from unittest import mock

import numpy as np
import pandas as pd

from personal_finance.figures import holdings_analysis
from personal_finance.figures.holdings_analysis import (
    plot_covariance_heatmap,
    plot_tickers_evolution,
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


class TestHoldingsAnalysis(unittest.TestCase):
    def setUp(self):
        holdings_analysis._PRICE_CACHE.clear()

    def test_failed_download_returns_none(self):
        with mock.patch.object(
            holdings_analysis.yf, "download", return_value=pd.DataFrame()
        ) as download:
            self.assertIsNone(plot_covariance_heatmap(TICKERS))
            self.assertIsNone(plot_tickers_evolution(TICKERS, {}))
        # Failures are not cached, so each chart retries the download.
        self.assertEqual(download.call_count, 2)

    def test_charts_share_one_download(self):
        with mock.patch.object(
            holdings_analysis.yf, "download", return_value=fake_download()
        ) as download:
            self.assertIsNotNone(plot_covariance_heatmap(TICKERS))
            self.assertIsNotNone(plot_tickers_evolution(list(reversed(TICKERS)), {}))
        download.assert_called_once()

    def test_last_year_window_ends_on_end_date(self):
        with mock.patch.object(
            holdings_analysis.yf, "download", return_value=fake_download()
        ) as download:
            plot_covariance_heatmap(TICKERS, end=date(2025, 6, 30))
        start, end = download.call_args.kwargs["start"], download.call_args.kwargs["end"]
        self.assertEqual(pd.Timestamp(start).date(), date(2024, 6, 30))
        self.assertEqual(pd.Timestamp(end).date(), date(2025, 7, 1))


if __name__ == "__main__":
    unittest.main()
