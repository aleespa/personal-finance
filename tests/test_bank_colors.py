import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pandas as pd

from personal_finance.data import create_accounts
from personal_finance.figures import bank_colors as bc
from personal_finance.figures.balance_pie_chart import plot_account_balance_pie
from personal_finance.figures.colors import CATEGORICAL, OTHER, SEQUENTIAL
from personal_finance.figures.stacked_accounts import plot_stacked_ts_balance_by_bank


def fake_accounts(sizes: dict[tuple[str, str], float]):
    """Accounts keyed by (account id, bank), each with a constant balance."""
    index = pd.date_range("2025-01-01", "2025-03-31")
    balances = pd.DataFrame({aid: value for (aid, _), value in sizes.items()}, index=index)
    balances["total"] = balances.sum(axis=1)
    accounts = {aid: SimpleNamespace(account_id=aid, bank=bank) for (aid, bank) in sizes}
    return SimpleNamespace(values=accounts.values, merged_balances=balances)


BRANDS = {
    "Barclays": "#00afe9",
    "Santander UK": "#ec0000",
    "Santander Mexico": "#EC0000",
    "Revolut": "#000000",
}


@mock.patch.object(bc, "_load_brand_colors", return_value=BRANDS)
class BankGroupTests(unittest.TestCase):
    def test_up_to_eight_banks_each_get_a_palette_slot_by_size(self, _):
        accounts = fake_accounts({("Small", "Monzo"): 10, ("Big", "Barclays"): 500, ("Card", "AMEX"): -200})
        groups = bc.bank_groups(accounts)
        self.assertEqual(list(groups.palette), ["Barclays", "AMEX", "Monzo"])
        self.assertEqual(list(groups.palette.values()), CATEGORICAL[:3])
        self.assertEqual(groups.group_of, {"Small": "Monzo", "Big": "Barclays", "Card": "AMEX"})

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
            ("R1", "Revolut"): 100, ("R2", "Revolut"): 100, ("R3", "Revolut"): 100,
            ("B", "Barclays"): 250,
        })
        self.assertEqual(list(bc.bank_groups(accounts).palette), ["Revolut", "Barclays"])

    def test_brand_colours_with_fallbacks(self, _):
        accounts = fake_accounts({
            ("B", "Barclays"): 500,
            ("Holdings", None): 400,
            ("M", "Monzo"): 300,
        })
        groups = bc.bank_groups(accounts)
        self.assertEqual(groups.brand["Barclays"], "#00afe9")
        # Without a brand entry, Holdings and banks use their palette slot.
        self.assertEqual(groups.brand["Holdings"], groups.palette["Holdings"])
        self.assertEqual(groups.brand["Monzo"], groups.palette["Monzo"])

    def test_holdings_can_have_a_brand_colour(self, load):
        load.return_value = {**BRANDS, "Holdings": "#FFC107"}
        accounts = fake_accounts({("Holdings", None): 400, ("B", "Barclays"): 100})
        self.assertEqual(bc.bank_groups(accounts).brand["Holdings"], "#ffc107")

    def test_duplicate_brand_colour_falls_back_for_the_smaller_bank(self, _):
        accounts = fake_accounts({("UK", "Santander UK"): 500, ("MX", "Santander Mexico"): 200})
        groups = bc.bank_groups(accounts)
        self.assertEqual(groups.brand["Santander UK"], "#ec0000")
        self.assertEqual(groups.brand["Santander Mexico"], groups.palette["Santander Mexico"])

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


class ChartColourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.accounts = create_accounts(Path("data/demo_data.xlsx"))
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
