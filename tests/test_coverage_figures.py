import unittest
import uuid
from datetime import date

from personal_finance.books.content import BlockRecord
from personal_finance.figures.colors import NEGATIVE, OTHER, SEQUENTIAL
from personal_finance.figures.coverage import (
    UNCOVERED_OPACITY, plot_account_coverage, plot_coverage, vintage_ranks,
)

UID = uuid.uuid4()
DAY_MS = 86_400_000


def block(start, end, vintage, assumed=False):
    return BlockRecord(UID, date.fromisoformat(start), date.fromisoformat(end), assumed, 1, date.fromisoformat(vintage))


def by_name(fig, name):
    return [t for t in fig.data if t.name == name]


class CoverageFigureTests(unittest.TestCase):
    def test_account_coverage_figure_segments_and_colours(self):
        blocks = [
            block("2025-01-01", "2025-01-31", "2025-02-01"),
            block("2025-03-01", "2025-03-31", "2025-04-01"),
            block("2025-04-01", "2025-04-10", "2025-04-01", assumed=True),
        ]
        fig = plot_account_coverage(blocks, date(2025, 5, 1), "Main")
        segments = by_name(fig, "block")
        self.assertEqual(len(segments), 3)
        self.assertEqual(segments[0].base[0], "2025-01-01")
        self.assertEqual(segments[0].x[0], 31 * DAY_MS)
        self.assertEqual(list(segments[0].marker.color), [0.35])  # oldest vintage: the floor
        self.assertEqual(list(segments[1].marker.color), [1.0])  # newest: rank 1
        m = segments[0].marker
        self.assertEqual((m.cmin, m.cmax, m.showscale), (0, 1, False))
        self.assertEqual([c[1] for c in m.colorscale], SEQUENTIAL)
        self.assertIn("added 01/02/2025", segments[0].hovertext[0])
        self.assertIsNone(segments[0].marker.pattern.shape or None)
        assumed = segments[2]
        self.assertEqual(assumed.marker.pattern.shape, "/")
        self.assertEqual(list(assumed.marker.color), [1.0])
        self.assertIn("assumed", assumed.hovertext[0])
        gap = by_name(fig, "gap")
        self.assertEqual(len(gap), 1)
        self.assertEqual(gap[0].marker.color, NEGATIVE)
        self.assertEqual(gap[0].base[0], "2025-02-01")
        self.assertEqual(gap[0].x[0], 28 * DAY_MS)
        behind = by_name(fig, "behind")
        self.assertEqual(behind[0].marker.color, OTHER)
        self.assertEqual(behind[0].base[0], "2025-04-11")
        self.assertEqual(fig.data[0].meta, "sequential")

    def test_vintage_ranks_start_at_the_floor(self):
        # Pinned to the same values as vintageRanks in web/src/app/shared/chart-theme.spec.ts.
        a, b, c = date(2025, 1, 1), date(2025, 2, 1), date(2025, 3, 1)
        ranks = vintage_ranks({a, b, c, None})
        self.assertEqual([ranks[v] for v in (a, b, c)], [0.35, 0.675, 1.0])
        self.assertEqual(ranks[None], 0.35)
        self.assertEqual(vintage_ranks({a})[a], 1.0)
        self.assertEqual(vintage_ranks(set()), {None: 0.35})

    def test_uncovered_opacity_is_visible_on_dark_surfaces(self):
        self.assertEqual(UNCOVERED_OPACITY, 0.18)

    def test_single_vintage_is_most_prominent(self):
        fig = plot_account_coverage([block("2025-01-01", "2025-01-31", "2025-02-01")], date(2025, 1, 31), "Main")
        self.assertEqual(list(by_name(fig, "block")[0].marker.color), [1.0])
        self.assertEqual(by_name(fig, "behind"), [])

    def test_closed_account_has_no_behind_segment(self):
        blocks = [block("2025-01-01", "2025-01-31", "2025-02-01")]
        fig = plot_account_coverage(blocks, date(2025, 5, 1), "Old", closed_date=date(2025, 1, 31))
        self.assertEqual(by_name(fig, "behind"), [])
        strip = plot_coverage({"Old": blocks}, date(2025, 5, 1), {"Old": date(2025, 1, 31)})
        self.assertEqual(by_name(strip, "behind"), [])

    def test_all_accounts_one_row_each(self):
        coverage = {
            "A": [block("2025-01-01", "2025-01-31", "2025-02-01")],
            "B": [],
        }
        fig = plot_coverage(coverage, date(2025, 2, 10))
        self.assertEqual({t.y[0] for t in fig.data}, {"A"})
        self.assertEqual(list(fig.layout.yaxis.categoryarray), ["A", "B"])


if __name__ == "__main__":
    unittest.main()
