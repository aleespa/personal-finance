import colorsys
import re
import unittest
from pathlib import Path
from types import SimpleNamespace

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


COLORS = {"Northbank": "#00afe9", "Westgate Bank": "#ec0000", "Harbor": "#2a78d6"}


class BankGroupTests(unittest.TestCase):
    def test_groups_use_given_colors_and_rank(self):
        accounts = fake_accounts({("Small", "Harbor"): 10, ("Big", "Northbank"): 500, ("Card", "Westgate Bank"): -200})
        groups = bc.bank_groups(accounts, COLORS)
        self.assertEqual(list(groups.brand), ["Northbank", "Westgate Bank", "Harbor"])
        self.assertEqual(groups.brand["Northbank"], "#00afe9")
        self.assertEqual(groups.group_of, {"Small": "Harbor", "Big": "Northbank", "Card": "Westgate Bank"})

    def test_more_than_eight_banks_all_shown(self):
        sizes = {(f"Acc{i}", f"Bank{i}"): 100 * (i + 1) for i in range(9)}
        colors = {f"Bank{i}": CATEGORICAL[i % 8] for i in range(9)}
        groups = bc.bank_groups(fake_accounts(sizes), colors)
        self.assertEqual(len(groups.brand), 9)
        self.assertEqual({groups.group_of[f"Acc{i}"] for i in range(9)}, {f"Bank{i}" for i in range(9)})

    def test_accounts_of_a_bank_count_together(self):
        accounts = fake_accounts({
            ("R1", "Harbor"): 100, ("R2", "Harbor"): 100, ("R3", "Harbor"): 100,
            ("B", "Northbank"): 250,
        })
        self.assertEqual(list(bc.bank_groups(accounts, COLORS).brand), ["Harbor", "Northbank"])

    def test_no_bank_is_other_and_missing_color_falls_back(self):
        accounts = fake_accounts({("Holdings", None): 50, ("Cash", ""): 20, ("X", "Unknown"): 10})
        groups = bc.bank_groups(accounts, COLORS)
        # "Holdings" is an ordinary account id now: without a bank it is in "No bank".
        self.assertEqual(groups.group_of, {"Holdings": bc.NO_BANK, "Cash": bc.NO_BANK, "X": "Unknown"})
        self.assertEqual(groups.brand[bc.NO_BANK], OTHER)
        self.assertEqual(groups.brand["Unknown"], OTHER)

    def test_duplicate_colours_are_kept(self):
        accounts = fake_accounts({("A", "Northbank"): 500, ("B", "Harbor"): 200})
        groups = bc.bank_groups(accounts, {"Northbank": "#ec0000", "Harbor": "#EC0000"})
        self.assertEqual((groups.brand["Northbank"], groups.brand["Harbor"]), ("#ec0000", "#ec0000"))

    def test_shades_per_account(self):
        accounts = fake_accounts({("A1", "Northbank"): 500, ("A2", "Northbank"): 100, ("C", "Harbor"): 50})
        groups = bc.bank_groups(accounts, COLORS)
        self.assertEqual(groups.shade["A1"], "#00afe9")
        self.assertNotEqual(groups.shade["A2"], "#00afe9")
        self.assertEqual(groups.shade["C"], "#2a78d6")

    def test_shade_rules(self):
        base = "#2a78d6"
        shades = [bc.shade(base, i, 6) for i in range(6)]
        self.assertEqual(shades[0], base)
        self.assertEqual(len(set(shades)), 6)
        hue = colorsys.rgb_to_hls(*_rgb(base))[0]
        for color in shades:
            h, light, _ = colorsys.rgb_to_hls(*_rgb(color))
            self.assertAlmostEqual(h, hue, delta=0.02)
            self.assertGreaterEqual(light, 0.22 - 1e-9)
            self.assertLessEqual(light, 0.82 + 1e-9)
        self.assertEqual(shades, [bc.shade(base, i, 6) for i in range(6)])
        lights = sorted(colorsys.rgb_to_hls(*_rgb(c))[1] for c in shades)
        self.assertTrue(all(b - a >= 0.05 for a, b in zip(lights, lights[1:])), lights)

    def test_frontend_palette_matches(self):
        theme = Path("web/src/app/shared/chart-theme.ts").read_text(encoding="utf-8")
        light = re.search(r"light: \{.*?colorway: \[(.*?)\]", theme, re.S).group(1)
        self.assertEqual(re.findall(r"'(#[0-9a-f]{6})'", light), CATEGORICAL)
        sequential = re.search(r"light: \{.*?sequential: \[(.*?)\]", theme, re.S).group(1)
        self.assertEqual(re.findall(r"'(#[0-9a-f]{6})'", sequential), SEQUENTIAL)


def _rgb(color: str) -> tuple[float, float, float]:
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


class ChartColourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.accounts = create_accounts(workbook_to_sheets(Path("data/demo_data.xlsx")))
        cls.accounts.calculate_balances()
        banks = {a.bank for a in cls.accounts.values() if isinstance(a.bank, str) and a.bank}
        cls.colors = {bank: CATEGORICAL[n % 8] for n, bank in enumerate(sorted(banks))}
        cls.groups = bc.bank_groups(cls.accounts, cls.colors)

    def test_by_bank_view_uses_bank_colours(self):
        fig = plot_stacked_ts_balance_by_bank(self.accounts, None, None, colors=self.colors)
        legend = {t.name: t.marker.color for t in fig.data if t.showlegend}
        self.assertEqual(legend, self.groups.brand)

    def test_by_account_view_uses_shades(self):
        fig = plot_stacked_ts_balance_by_bank(self.accounts, None, None, view="account", colors=self.colors)
        legend = {t.name: (t.legendgroup, t.marker.color) for t in fig.data if t.showlegend}
        self.assertEqual(set(legend), set(self.accounts.get_ids()))
        for account_id, (group, color) in legend.items():
            self.assertEqual(group, self.groups.group_of[account_id])
            self.assertEqual(color, self.groups.shade[account_id])

    def test_both_views_keep_every_balance(self):
        monthly = self.accounts.merged_balances["total"].resample("ME").last()
        for view in ["bank", "account"]:
            with self.subTest(view=view):
                fig = plot_stacked_ts_balance_by_bank(self.accounts, None, None, view=view, colors=self.colors)
                stacked = sum(pd.Series(t.y) for t in fig.data)
                pd.testing.assert_series_equal(
                    stacked, pd.Series(monthly.to_numpy()), check_names=False
                )

    def test_treemap_bank_tiles_use_bank_colour_and_accounts_shades(self):
        trace = plot_account_balance_pie(
            self.accounts, self.accounts.merged_balances.index.max(), self.colors,
        ).data[0]
        banks = {i for i, p in zip(trace.ids, trace.parents) if not p}
        for tile_id, parent, color in zip(trace.ids, trace.parents, trace.marker.colors):
            if not parent:
                self.assertEqual(color, self.groups.brand[tile_id], tile_id)
            elif parent in banks:
                account_id = tile_id[len(parent) + 1:]
                self.assertEqual(color, self.groups.shade[account_id], tile_id)


class TreemapInvestmentTests(unittest.TestCase):
    """An Investment account's tile holds its own shares (at cost) and its cash."""

    setUpClass = classmethod(ChartColourTests.setUpClass.__func__)

    def test_investment_tiles_split_into_assets_and_cash(self):
        when = self.accounts.merged_balances.index.max()
        trace = plot_account_balance_pie(self.accounts, when, self.colors).data[0]
        tiles = {i: (p, v) for i, p, v in zip(trace.ids, trace.parents, trace.values)}
        self.assertNotIn("Holdings", tiles)
        for account in (a for a in self.accounts.values() if a.investments is not None):
            tile = f"{self.groups.group_of[account.account_id]}_{account.account_id}"
            if tile not in tiles:
                continue
            children = {i: v for i, (p, v) in tiles.items() if p == tile}
            with self.subTest(account=account.account_id):
                self.assertTrue(children)
                self.assertAlmostEqual(tiles[tile][1], sum(children.values()))
                latest = account.investments.iloc[-1]
                invested = sum(v for i, v in children.items() if not i.endswith("_Cash"))
                self.assertAlmostEqual(invested, float(latest["balance"]), places=6)


class TreemapDateTests(unittest.TestCase):
    """The treemap shows the balances of the chosen day, not of a month-end."""

    setUpClass = classmethod(ChartColourTests.setUpClass.__func__)

    def test_treemap_uses_that_days_balances(self):
        mb = self.accounts.merged_balances.drop(columns="total")
        mid_month = [d for d in mb.index if d.day == 15]
        # A day whose balances differ from its month-end's, so a month-end snap would fail.
        day = next(d for d in reversed(mid_month)
                   if not mb.loc[d].equals(mb.loc[:d + pd.offsets.MonthEnd(0)].iloc[-1]))
        trace = plot_account_balance_pie(self.accounts, day, self.colors).data[0]
        banks = {i for i, p in zip(trace.ids, trace.parents) if not p}
        shown = sum(v for v, p in zip(trace.values, trace.parents) if not p)
        expected = mb.loc[day][mb.loc[day] > 0].sum()
        self.assertTrue(banks)
        self.assertAlmostEqual(shown, expected, places=6)

    def test_treemap_before_first_date_raises(self):
        with self.assertRaises(ValueError):
            plot_account_balance_pie(self.accounts, pd.Timestamp("1900-01-01"), self.colors)


class ShadeMetaTests(unittest.TestCase):
    """Shades are rebuilt by the frontend after theming, so figures say which shade each is."""

    setUpClass = classmethod(ChartColourTests.setUpClass.__func__)

    def test_by_account_traces_carry_shade_meta(self):
        fig = plot_stacked_ts_balance_by_bank(self.accounts, None, None, view="account", colors=self.colors)
        for trace in fig.data:
            group = self.groups.group_of[trace.name]
            index, count = self.groups.shade_index[trace.name]
            self.assertEqual(list(trace.meta["shade"]), [self.groups.brand[group], index, count], trace.name)

    def test_treemap_carries_shade_meta_per_tile(self):
        trace = plot_account_balance_pie(
            self.accounts, self.accounts.merged_balances.index.max(), self.colors,
        ).data[0]
        shades = trace.meta["shades"]
        self.assertEqual(len(shades), len(trace.ids))
        banks = {i for i, p in zip(trace.ids, trace.parents) if not p}
        account_of = {i: i[len(p) + 1:] for i, p in zip(trace.ids, trace.parents) if p in banks}
        for tile_id, parent, shade in zip(trace.ids, trace.parents, shades):
            if parent in banks or (parent in account_of and tile_id == f"{parent}_Cash"):
                # Account tiles, and an investment account's cash, carry the account's shade.
                account_id = account_of.get(tile_id) or account_of[parent]
                parent = self.groups.group_of[account_id]
                index, count = self.groups.shade_index[account_id]
                self.assertEqual(list(shade), [self.groups.brand[parent], index, count], tile_id)
            else:
                self.assertIsNone(shade, tile_id)

    def test_shade_index_counts_accounts_per_bank(self):
        accounts = fake_accounts({("A1", "Northbank"): 500, ("A2", "Northbank"): 100, ("C", "Harbor"): 50})
        groups = bc.bank_groups(accounts, COLORS)
        self.assertEqual(groups.shade_index, {"A1": (0, 2), "A2": (1, 2), "C": (0, 1)})
