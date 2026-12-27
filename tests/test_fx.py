"""Exchange rates: the cache, failures, and balances converted to pounds."""
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from unittest import mock
from uuid import uuid4

import pandas as pd

from personal_finance import fx, holdings
from personal_finance.account import Account, AccountList
from personal_finance.account_stats import account_entries, account_stats
from personal_finance.api.versions import _RETRY_SECONDS, VersionCache
from personal_finance.figures.account_detail import plot_account_flows
from personal_finance.figures.account_line import plot_line_chart_account_plotly
from personal_finance.figures.balance_pie_chart import plot_account_balance_pie
from personal_finance.schemas import CURRENCIES
from personal_finance.summary import compute_summary


def series(values: dict[str, float]) -> pd.Series:
    return pd.Series(list(values.values()), index=pd.DatetimeIndex(list(values)), dtype=float)


EMPTY = pd.Series(dtype=float)
# Friday and Monday; the weekend has no rates.
WEEK = {"2025-01-02": 0.04, "2025-01-03": 0.05, "2025-01-06": 0.10}


class FxCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for target in ("personal_finance.fx.data_dir", "personal_finance.holdings.data_dir"):
            patch = mock.patch(target, return_value=self.folder)
            patch.start()
            self.addCleanup(patch.stop)

    def fetch(self, result):
        patch = mock.patch("personal_finance.fx._fetch", side_effect=lambda *a: result.copy())
        self.addCleanup(patch.stop)
        return patch.start()


class DailyRatesTests(FxCase):
    def test_weekends_use_the_last_rate(self):
        self.fetch(series(WEEK))
        rates = fx.daily_rates(["MXN", "GBP"], "2025-01-03", "2025-01-06")
        self.assertEqual(list(rates.rates["MXN"]), [0.05, 0.05, 0.05, 0.10])
        self.assertNotIn("GBP", rates.rates)
        self.assertEqual(rates.through["MXN"], pd.Timestamp("2025-01-06"))

    def test_fetched_days_are_not_asked_for_again(self):
        fetch = self.fetch(series(WEEK))
        first = fx.daily_rates(["MXN"], "2025-01-03", "2025-01-06").rates
        again = fx.daily_rates(["MXN"], "2025-01-03", "2025-01-06").rates
        self.assertEqual(fetch.call_count, 1)
        pd.testing.assert_frame_equal(first, again, check_freq=False)

    def test_only_new_days_are_fetched(self):
        fetch = self.fetch(series(WEEK))
        fx.daily_rates(["MXN"], "2025-01-03", "2025-01-06")
        fx.daily_rates(["MXN"], "2025-01-03", "2025-01-08")
        self.assertEqual(fetch.call_args.args[1:], (pd.Timestamp("2024-12-31"), pd.Timestamp("2025-01-08")))

    def test_failed_download_is_not_remembered(self):
        self.fetch(EMPTY)
        rates = fx.daily_rates(["MXN"], "2025-01-03", "2025-01-06")
        self.assertIsNone(rates.get("MXN"))
        self.assertEqual(rates.failed, {"MXN"})
        self.fetch(series(WEEK))
        self.assertIsNotNone(fx.daily_rates(["MXN"], "2025-01-03", "2025-01-06").get("MXN"))

    def test_failed_download_uses_the_last_saved_rate(self):
        self.fetch(series(WEEK))
        fx.daily_rates(["MXN"], "2025-01-03", "2025-01-06")
        self.fetch(EMPTY)
        rates = fx.daily_rates(["MXN"], "2025-01-03", "2025-02-10")
        self.assertEqual(rates.rates["MXN"].iloc[-1], 0.10)
        self.assertEqual(rates.through["MXN"], pd.Timestamp("2025-01-06"))

    def test_an_older_version_ignores_later_rates(self):
        self.fetch(series(WEEK))
        fx.daily_rates(["MXN"], "2025-01-03", "2025-01-06")
        rates = fx.daily_rates(["MXN"], "2025-01-03", "2025-01-05")
        self.assertEqual(list(rates.rates["MXN"]), [0.05] * 3)
        self.assertEqual(rates.through["MXN"], pd.Timestamp("2025-01-03"))

    def test_days_before_the_first_rate_use_it(self):
        self.fetch(series({"2025-01-06": 0.10}))
        rates = fx.daily_rates(["MXN"], "2024-12-01", "2025-01-06")
        self.assertEqual(rates.rates["MXN"].iloc[0], 0.10)
        self.assertEqual(rates.since["MXN"], pd.Timestamp("2025-01-06"))

    def test_todays_rate_is_used_but_not_saved(self):
        today = pd.Timestamp.now().normalize()
        fetch = self.fetch(pd.Series([0.04, 0.05], index=[today - pd.Timedelta(days=1), today]))
        for _ in range(2):
            rates = fx.daily_rates(["MXN"], today - pd.Timedelta(days=1), today)
            self.assertEqual(list(rates.rates["MXN"]), [0.04, 0.05])
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(len(pd.read_csv(self.folder / "fx_rates.csv")), 1)

    def test_yahoo_rate_per_pound_is_inverted(self):
        days = pd.DatetimeIndex(["2025-01-02", "2025-01-03"])
        frame = pd.DataFrame([[25.0], [20.0]], index=days,
                             columns=pd.MultiIndex.from_tuples([("Close", "GBPMXN=X")]))
        with mock.patch("personal_finance.fx.yf.download", return_value=frame) as download:
            rates = fx._fetch("MXN", days[0], days[1])
        self.assertEqual(download.call_args.args[0], "GBPMXN=X")
        self.assertEqual(list(rates), [0.04, 0.05])

    def test_every_currency_has_a_symbol(self):
        self.assertEqual(set(CURRENCIES), set(fx.SYMBOLS))


class SharePriceTests(FxCase):
    PRICES = pd.Series([10.0, 20.0], index=pd.DatetimeIndex(["2025-01-03", "2025-01-06"]))

    def test_converted_at_each_days_rate(self):
        self.fetch(series(WEEK))
        self.assertEqual(list(fx.to_pounds(self.PRICES, "USD")), [0.5, 2.0])
        self.assertEqual(list(fx.to_pounds(self.PRICES, "GBp")), [0.1, 0.2])

    def test_no_rate_means_no_price(self):
        self.fetch(EMPTY)
        ticker = mock.Mock(fast_info={"currency": "USD"})
        ticker.history.return_value = pd.DataFrame({"Close": self.PRICES.tz_localize("UTC")})
        with mock.patch("personal_finance.holdings.yf.Ticker", return_value=ticker):
            prices = holdings._fetch_from_yf("DEMO", self.PRICES.index[0], self.PRICES.index[-1])
        self.assertTrue(prices.empty)


def account(account_id: str, currency: str, entries: list[tuple[str, float]], **extra) -> Account:
    return Account(
        account_id, extra.pop("bank", "Northbank"), None, extra.pop("type", "Savings"), currency, "Active",
        pd.DataFrame({
            "date": pd.to_datetime([d for d, _ in entries]),
            "balance": [float(b) for _, b in entries],
            "transaction_number": range(1, len(entries) + 1),
        }), **extra,
    )


class ConvertedBalancesTests(FxCase):
    def accounts(self, **extra) -> AccountList:
        accounts = AccountList({
            "Pounds": account("Pounds", "GBP", [("2025-01-03", 100)]),
            "Pesos": account("Pesos", "MXN", [("2025-01-03", 1000)], **extra),
        })
        accounts.calculate_balances("2025-01-03", "2025-01-06")
        return accounts

    def test_each_day_uses_its_own_rate(self):
        self.fetch(series(WEEK))
        accounts = self.accounts()
        self.assertEqual(list(accounts.merged_balances["Pesos"]), [50, 50, 50, 100])
        self.assertEqual(list(accounts.merged_balances["total"]), [150, 150, 150, 200])
        self.assertEqual(list(accounts.native_balances["Pesos"]), [1000] * 4)
        self.assertEqual(compute_summary(accounts)["total_balance"], 200)

    def test_account_facts_are_in_its_currency(self):
        self.fetch(series(WEEK))
        accounts = self.accounts()
        pesos = {r["id"]: r for r in account_stats(accounts)}["Pesos"]
        self.assertEqual((pesos["balance"], pesos["balance_currency"], pesos["balance_gbp"]), (1000, "MXN", 100))
        self.assertEqual(pesos["share_of_assets"], 0.5)
        self.assertEqual(pesos["highest"]["value"], 1000)
        self.assertEqual(account_entries(accounts, "Pesos")["currency"], "MXN")
        line = plot_line_chart_account_plotly(accounts, "Pesos", window=1)
        self.assertEqual((line.layout.yaxis.tickprefix, line.data[0].y[-1]), ("MX$", 1000))
        self.assertEqual(plot_account_flows(accounts, "Pesos").layout.yaxis.tickprefix, "MX$")
        total = plot_line_chart_account_plotly(accounts, "total", window=1)
        self.assertEqual((total.layout.yaxis.tickprefix, total.data[0].y[-1]), ("£", 200))
        self.assertEqual(fx.describe(accounts), {"rates": ["MX$1 = £0.1000 on 6 Jan 2025"], "warnings": []})

    def test_no_rate_leaves_the_account_out_and_says_so(self):
        self.fetch(EMPTY)
        accounts = self.accounts()
        self.assertEqual(compute_summary(accounts)["total_balance"], 100)
        pesos = {r["id"]: r for r in account_stats(accounts)}["Pesos"]
        self.assertEqual((pesos["balance"], pesos["balance_gbp"], pesos["share_of_assets"]), (1000, None, None))
        tiles = plot_account_balance_pie(accounts, date(2025, 1, 6)).data[0].labels
        self.assertNotIn("Pesos", tiles)
        self.assertEqual(fx.describe(accounts)["warnings"],
                         ["No MXN exchange rate could be downloaded. Not in the totals: Pesos."])

    def test_an_old_rate_is_dated(self):
        self.fetch(series(WEEK))
        accounts = AccountList({"Pesos": account("Pesos", "MXN", [("2025-01-03", 1000)])})
        accounts.calculate_balances("2025-01-03", "2025-02-10")
        self.assertIn("The latest MXN exchange rate is from 6 Jan 2025", fx.describe(accounts)["warnings"][0])

    def test_foreign_account_with_trades_counts_as_pounds_and_says_so(self):
        fetch = self.fetch(series(WEEK))
        trades = pd.DataFrame({"date": pd.to_datetime(["2025-01-03"]), "balance": [10.0], "valuation": [12.0]})
        accounts = self.accounts(type="Investment", investments=trades)
        self.assertEqual(accounts.merged_balances["Pesos"].iloc[-1], 1010)
        fetch.assert_not_called()
        self.assertIn("Its amounts count as pounds", fx.describe(accounts)["warnings"][0])


class RetryTests(unittest.TestCase):
    def test_a_version_without_rates_is_built_again_later(self):
        repo = mock.Mock()
        repo.get_update.return_value = mock.Mock(undone=False)
        book = uuid4()

        def version(failed):
            return mock.Mock(book_id=book, seq=1, accounts=mock.Mock(rates=mock.Mock(failed=failed)))

        cache = VersionCache(repo)
        good = version(frozenset())
        with mock.patch("personal_finance.api.versions.build_version") as build, \
             mock.patch("personal_finance.api.versions.time.monotonic") as clock:
            clock.return_value = 0
            build.side_effect = [version({"MXN"}), good]
            cache.get(book, 1)
            cache.get(book, 1)
            self.assertEqual(build.call_count, 1)
            clock.return_value = _RETRY_SECONDS * 2
            self.assertIs(cache.get(book, 1), good)
            clock.return_value = _RETRY_SECONDS * 9
            self.assertIs(cache.get(book, 1), good)

    def test_a_slow_build_holds_up_only_its_own_version(self):
        repo = mock.Mock()
        repo.get_update.return_value = mock.Mock(undone=False)
        cache, slow, quick = VersionCache(repo), uuid4(), uuid4()
        started, release = threading.Event(), threading.Event()

        def build(content, as_of, book, seq):
            if book == slow:
                started.set()
                release.wait(10)
            return mock.Mock(accounts=mock.Mock(rates=None))

        with mock.patch("personal_finance.api.versions.build_version", side_effect=build) as built, \
             ThreadPoolExecutor() as pool:
            try:
                waiting = [pool.submit(cache.get, slow, 1) for _ in range(3)]
                self.assertTrue(started.wait(10))
                pool.submit(cache.get, quick, 1).result(10)
            finally:
                release.set()
            self.assertEqual(len({id(f.result(10)) for f in waiting}), 1)
            self.assertEqual(built.call_count, 2)


if __name__ == "__main__":
    unittest.main()
