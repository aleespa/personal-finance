import unittest

import pandas as pd

from personal_finance.figures.colors import CATEGORICAL, OTHER
from personal_finance.figures.monthly_bars import plot_monthly_cumulative


def year(diffs: dict[int, float]) -> pd.DataFrame:
    """One year's monthly changes, indexed by month, as prepare_monthly_diff returns them."""
    months = pd.Index(list(diffs), name="month")
    return pd.DataFrame({"monthly_total": 0.0, "monthly_diff": list(diffs.values())}, index=months)


class MonthlyCumulativeTests(unittest.TestCase):
    def test_one_line_per_year_newest_first_each_from_zero(self):
        fig = plot_monthly_cumulative({
            2024: year({m: 1.0 for m in range(1, 13)}),
            2025: year({1: 10.0, 2: -5.0, 3: 20.0}),
        })
        self.assertEqual([t.name for t in fig.data], ["2025", "2024"])
        newest = fig.data[0]
        self.assertEqual(list(newest.y), [0.0, 10.0, 5.0, 25.0])
        # Years share one January-to-December axis (a leap year, so 29 February fits).
        self.assertEqual(
            [str(x)[:10] for x in newest.x], ["2000-01-01", "2000-01-31", "2000-02-29", "2000-03-31"],
        )
        self.assertEqual(list(fig.data[1].y)[-1], 12.0)

    def test_a_year_that_starts_mid_year_starts_from_zero_at_its_first_month(self):
        fig = plot_monthly_cumulative({2024: year({6: 3.0, 7: 4.0})})
        (line,) = fig.data
        self.assertEqual([str(x)[:10] for x in line.x], ["2000-05-31", "2000-06-30", "2000-07-31"])
        self.assertEqual(list(line.y), [0.0, 3.0, 7.0])

    def test_newest_years_take_palette_slots_and_older_ones_fold_to_grey(self):
        fig = plot_monthly_cumulative({y: year({1: 1.0}) for y in range(2015, 2025)})  # 10 years
        colours = {t.name: t.line.color for t in fig.data}
        self.assertEqual(colours["2024"], CATEGORICAL[0])
        self.assertEqual(colours["2023"], CATEGORICAL[1])
        self.assertEqual(colours["2017"], CATEGORICAL[7])
        self.assertEqual((colours["2016"], colours["2015"]), (OTHER, OTHER))
        self.assertGreater(fig.data[0].line.width, fig.data[1].line.width)


if __name__ == "__main__":
    unittest.main()
