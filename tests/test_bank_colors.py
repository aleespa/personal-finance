import colorsys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from personal_finance.data import create_accounts
from personal_finance.figures import bank_colors as bc
from personal_finance.figures.balance_pie_chart import plot_account_balance_pie
from personal_finance.figures.stacked_accounts import plot_stacked_ts_balance_by_bank


def accounts(*pairs):
    return {aid: SimpleNamespace(account_id=aid, bank=bank) for aid, bank in pairs}


def hue(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return round(colorsys.rgb_to_hls(r, g, b)[0], 2)


BRANDS = {"Barclays": "#00afe9", "Revolut": "#000000", "Monzo": "#fe4b60"}


@mock.patch.object(bc, "_load_brand_colors", return_value=BRANDS)
class BankColorTests(unittest.TestCase):
    def test_single_account_gets_the_brand_colour(self, _):
        colors = bc.account_colors(accounts(("Current", "Barclays")))
        self.assertEqual(colors, {"Current": "#00afe9"})

    def test_accounts_of_one_bank_share_its_hue(self, _):
        colors = bc.account_colors(accounts(("Monzo A", "Monzo"), ("Monzo B", "Monzo")))
        self.assertNotEqual(colors["Monzo A"], colors["Monzo B"])
        self.assertEqual(hue(colors["Monzo A"]), hue(colors["Monzo B"]))

    def test_unlisted_banks_keep_their_colour_when_others_change(self, _):
        # Colours depend on the full set of banks, not on what a chart shows.
        both = bc.bank_colors(accounts(("A", "Alpha"), ("B", "Beta")))
        again = bc.bank_colors(accounts(("B", "Beta"), ("A", "Alpha")))
        self.assertEqual(both, again)

    def test_blank_bank_is_other(self, _):
        colors = bc.bank_colors(accounts(("Cash", None), ("Jar", "")))
        self.assertEqual(list(colors), [bc.OTHER_BANK])

    def test_holdings(self, _):
        colors = bc.account_colors(accounts(("Holdings", None), ("Current", "Barclays")))
        self.assertEqual(colors["Holdings"], bc.HOLDINGS_COLOR)
        self.assertNotIn(bc.OTHER_BANK, bc.bank_colors(accounts(("Holdings", None))))


class ChartsShareColoursTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.accounts = create_accounts(Path("data/demo_data.xlsx"))
        cls.accounts.calculate_balances()

    def treemap_colors(self, month):
        trace = plot_account_balance_pie(self.accounts, month).data[0]
        return {
            label: color
            for label, parent, color in zip(trace.labels, trace.parents, trace.marker.colors)
            if parent and parent != "Holdings"
        }

    def test_treemap_and_stacked_chart_match(self):
        treemap = self.treemap_colors(self.accounts.merged_balances.index.max())
        stacked = {
            trace.name.split(" (")[0]: trace.marker.color
            for trace in plot_stacked_ts_balance_by_bank(self.accounts, None, None).data
            if trace.showlegend is not False
        }
        self.assertGreater(len(treemap), 1)
        for account_id, color in treemap.items():
            self.assertEqual(stacked[account_id], color, account_id)

    def test_treemap_colours_do_not_change_with_the_month(self):
        months = self.accounts.merged_balances.resample("ME").last().index
        first, last = self.treemap_colors(months[12]), self.treemap_colors(months[-1])
        for account_id in first.keys() & last.keys():
            self.assertEqual(first[account_id], last[account_id], account_id)


if __name__ == "__main__":
    unittest.main()
