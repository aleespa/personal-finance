import re
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from personal_finance.data import create_accounts
from personal_finance.figures import bank_colors as bc
from personal_finance.figures.balance_pie_chart import plot_account_balance_pie
from personal_finance.figures.colors import CATEGORICAL, OTHER
from personal_finance.figures.stacked_accounts import plot_stacked_ts_balance_by_bank


def fake_accounts(sizes: dict[tuple[str, str], float]):
    """Accounts keyed by (account id, bank), each with a constant balance."""
    index = pd.date_range("2025-01-01", "2025-03-31")
    balances = pd.DataFrame({aid: value for (aid, _), value in sizes.items()}, index=index)
    balances["total"] = balances.sum(axis=1)
    accounts = {
        aid: SimpleNamespace(account_id=aid, bank=bank) for (aid, bank) in sizes
    }
    return SimpleNamespace(
        values=accounts.values,
        merged_balances=balances,
    )


class BankGroupTests(unittest.TestCase):
    def test_up_to_eight_banks_each_get_a_palette_slot_by_size(self):
        accounts = fake_accounts({("Small", "Monzo"): 10, ("Big", "Barclays"): 500, ("Card", "AMEX"): -200})
        groups = bc.bank_groups(accounts)
        self.assertEqual(list(groups.colors), ["Barclays", "AMEX", "Monzo"])
        self.assertEqual(list(groups.colors.values()), CATEGORICAL[:3])
        self.assertEqual(groups.group_of, {"Small": "Monzo", "Big": "Barclays", "Card": "AMEX"})

    def test_more_than_eight_banks_fold_into_other(self):
        sizes = {(f"Acc{i}", f"Bank{i}"): 100 * (i + 1) for i in range(10)}
        groups = bc.bank_groups(fake_accounts(sizes))
        self.assertEqual(len(groups.colors), 8)
        self.assertEqual(list(groups.colors)[:7], [f"Bank{i}" for i in range(9, 2, -1)])
        self.assertEqual(groups.colors[bc.OTHER_BANKS], OTHER)
        self.assertEqual({groups.group_of[f"Acc{i}"] for i in range(3)}, {bc.OTHER_BANKS})

    def test_accounts_of_a_bank_count_together(self):
        accounts = fake_accounts({
            ("R1", "Revolut"): 100, ("R2", "Revolut"): 100, ("R3", "Revolut"): 100,
            ("B", "Barclays"): 250,
        })
        self.assertEqual(list(bc.bank_groups(accounts).colors), ["Revolut", "Barclays"])

    def test_holdings_and_blank_banks(self):
        accounts = fake_accounts({("Holdings", None): 50, ("Cash", ""): 20})
        groups = bc.bank_groups(accounts)
        self.assertEqual(groups.group_of, {"Holdings": bc.HOLDINGS, "Cash": bc.NO_BANK})

    def test_frontend_palette_matches(self):
        theme = Path("web/src/app/shared/chart-theme.ts").read_text(encoding="utf-8")
        light = re.search(r"light: \{.*?colorway: \[(.*?)\]", theme, re.S).group(1)
        self.assertEqual(re.findall(r"'(#[0-9a-f]{6})'", light), CATEGORICAL)


class ChartsShareColoursTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.accounts = create_accounts(Path("data/demo_data.xlsx"))
        cls.accounts.calculate_balances()
        cls.groups = bc.bank_groups(cls.accounts)

    def test_stacked_chart_has_one_legend_entry_per_group(self):
        fig = plot_stacked_ts_balance_by_bank(self.accounts, None, None)
        legend = {t.name: t.marker.color for t in fig.data if t.showlegend}
        self.assertEqual(legend, self.groups.colors)

    def test_stacked_chart_keeps_every_balance(self):
        fig = plot_stacked_ts_balance_by_bank(self.accounts, None, None)
        stacked = sum(pd.Series(t.y) for t in fig.data)
        monthly = self.accounts.merged_balances["total"].resample("ME").last()
        pd.testing.assert_series_equal(stacked, pd.Series(monthly.to_numpy()), check_names=False)

    def test_treemap_uses_the_group_colours(self):
        trace = plot_account_balance_pie(self.accounts, self.accounts.merged_balances.index.max()).data[0]
        for label, parent, color in zip(trace.labels, trace.parents, trace.marker.colors):
            group = label if not parent else parent
            if group != "Holdings" or not parent:
                self.assertEqual(color, self.groups.colors[group], label)


if __name__ == "__main__":
    unittest.main()
