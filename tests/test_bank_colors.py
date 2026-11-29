import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pandas as pd

from personal_finance.books.sheets import workbook_to_sheets
from personal_finance.data import create_accounts
from personal_finance.figures import bank_colors as bc
from personal_finance.figures.balance_pie_chart import plot_account_balance_pie
from personal_finance.figures.colors import CATEGORICAL, OTHER, SEQUENTIAL
from personal_finance.figures.stacked_accounts import plot_stacked_ts_balance_by_bank
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401


def fake_accounts(sizes: dict[tuple[str, str], float]):
    """Accounts keyed by (account id, bank), each with a constant balance."""
    index = pd.date_range("2025-01-01", "2025-03-31")
    balances = pd.DataFrame({aid: value for (aid, _), value in sizes.items()}, index=index)
    balances["total"] = balances.sum(axis=1)
    accounts = {aid: SimpleNamespace(account_id=aid, bank=bank) for (aid, bank) in sizes}
    return SimpleNamespace(values=accounts.values, merged_balances=balances)


BRANDS = {
    "Northbank": "#00afe9",
    "Westgate Bank": "#ec0000",
    "Westgate Markets": "#EC0000",
    "Pocket": "#000000",
}


@mock.patch.object(bc, "_load_brand_colors", return_value=BRANDS)
class BankGroupTests(unittest.TestCase):
    def test_up_to_eight_banks_each_get_a_palette_slot_by_size(self, _):
        accounts = fake_accounts({("Small", "Harbor"): 10, ("Big", "Northbank"): 500, ("Card", "Cardco"): -200})
        groups = bc.bank_groups(accounts)
        self.assertEqual(list(groups.palette), ["Northbank", "Cardco", "Harbor"])
        self.assertEqual(list(groups.palette.values()), CATEGORICAL[:3])
        self.assertEqual(groups.group_of, {"Small": "Harbor", "Big": "Northbank", "Card": "Cardco"})

    def test_more_than_eight_banks_fold_into_other(self, _):
        sizes = {(f"Acc{i}", f"Bank{i}"): 100 * (i + 1) for i in range(10)}
        groups = bc.bank_groups(fake_accounts(sizes))
        self.assertEqual(len(groups.palette), 8)
        self.assertEqual(list(groups.palette)[:7], [f"Bank{i}" for i in range(9, 2, -1)])
        self.assertEqual(groups.palette[bc.OTHER_BANKS], OTHER)
        self.assertEqual(groups.brand[bc.OTHER_BANKS], OTHER)
        self.assertEqual({groups.group_of[f"Acc{i}"] for i in range(3)}, {bc.OTHER_BANKS})

    def test_accounts_of_a_bank_count_together(self, _):
        accounts = fake_accounts({
            ("R1", "Pocket"): 100, ("R2", "Pocket"): 100, ("R3", "Pocket"): 100,
            ("B", "Northbank"): 250,
        })
        self.assertEqual(list(bc.bank_groups(accounts).palette), ["Pocket", "Northbank"])

    def test_brand_colours_with_fallbacks(self, _):
        accounts = fake_accounts({
            ("B", "Northbank"): 500,
            ("Holdings", None): 400,
            ("M", "Harbor"): 300,
        })
        groups = bc.bank_groups(accounts)
        self.assertEqual(groups.brand["Northbank"], "#00afe9")
        # Holdings has a built-in brand colour; banks without an entry use their palette slot.
        self.assertEqual(groups.brand["Holdings"], bc.HOLDINGS_BRAND)
        self.assertEqual(groups.brand["Harbor"], groups.palette["Harbor"])

    def test_holdings_can_have_a_brand_colour(self, load):
        load.return_value = {**BRANDS, "Holdings": "#FFC107"}
        accounts = fake_accounts({("Holdings", None): 400, ("B", "Northbank"): 100})
        self.assertEqual(bc.bank_groups(accounts).brand["Holdings"], "#ffc107")

    def test_duplicate_brand_colour_falls_back_for_the_smaller_bank(self, _):
        accounts = fake_accounts({("UK", "Westgate Bank"): 500, ("MX", "Westgate Markets"): 200})
        groups = bc.bank_groups(accounts)
        self.assertEqual(groups.brand["Westgate Bank"], "#ec0000")
        self.assertEqual(groups.brand["Westgate Markets"], groups.palette["Westgate Markets"])

    def test_holdings_and_blank_banks(self, _):
        accounts = fake_accounts({("Holdings", None): 50, ("Cash", ""): 20})
        groups = bc.bank_groups(accounts)
        self.assertEqual(groups.group_of, {"Holdings": bc.HOLDINGS, "Cash": bc.NO_BANK})

    def test_frontend_palette_matches(self, _):
        theme = Path("web/src/app/shared/chart-theme.ts").read_text(encoding="utf-8")
        light = re.search(r"light: \{.*?colorway: \[(.*?)\]", theme, re.S).group(1)
        self.assertEqual(re.findall(r"'(#[0-9a-f]{6})'", light), CATEGORICAL)
        sequential = re.search(r"light: \{.*?sequential: \[(.*?)\]", theme, re.S).group(1)
        self.assertEqual(re.findall(r"'(#[0-9a-f]{6})'", sequential), SEQUENTIAL)


class OptionalBrandFileTests(unittest.TestCase):
    def test_brand_colours_file_is_optional(self):
        with tempfile.TemporaryDirectory() as empty, mock.patch.object(bc, "PROJECT_ROOT", Path(empty)):
            groups = bc.bank_groups(fake_accounts({("Holdings", None): 300, ("N", "Northbank"): 200}))
        self.assertEqual(groups.brand["Holdings"], "#b8860b")
        self.assertEqual(groups.brand["Northbank"], groups.palette["Northbank"])


class ChartColourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.accounts = create_accounts(workbook_to_sheets(Path("data/demo_data.xlsx")))
        cls.accounts.calculate_balances()
        cls.groups = bc.bank_groups(cls.accounts)

    def test_by_bank_view_uses_brand_colours(self):
        fig = plot_stacked_ts_balance_by_bank(self.accounts, None, None)
        legend = {t.name: t.marker.color for t in fig.data if t.showlegend}
        self.assertEqual(legend, self.groups.brand)

    def test_by_account_view_uses_palette_colours(self):
        fig = plot_stacked_ts_balance_by_bank(self.accounts, None, None, view="account")
        legend = {t.name: (t.legendgroup, t.marker.color) for t in fig.data if t.showlegend}
        self.assertEqual(set(legend), set(self.accounts.get_ids()))
        for account_id, (group, color) in legend.items():
            self.assertEqual(group, self.groups.group_of[account_id])
            self.assertEqual(color, self.groups.palette[group])

    def test_both_views_keep_every_balance(self):
        monthly = self.accounts.merged_balances["total"].resample("ME").last()
        for view in ["bank", "account"]:
            with self.subTest(view=view):
                fig = plot_stacked_ts_balance_by_bank(self.accounts, None, None, view=view)
                stacked = sum(pd.Series(t.y) for t in fig.data)
                pd.testing.assert_series_equal(
                    stacked, pd.Series(monthly.to_numpy()), check_names=False
                )

    def test_treemap_uses_brand_colours(self):
        trace = plot_account_balance_pie(self.accounts, self.accounts.merged_balances.index.max()).data[0]
        for label, parent, color in zip(trace.labels, trace.parents, trace.marker.colors):
            group = label if not parent else parent
            if group != "Holdings" or not parent:
                self.assertEqual(color, self.groups.brand[group], label)


if __name__ == "__main__":
    unittest.main()
