import unittest

from personal_finance.figures.coverage import UNCOVERED_OPACITY


class CoverageFigureTests(unittest.TestCase):
    def test_uncovered_opacity_is_visible_on_dark_surfaces(self):
        self.assertEqual(UNCOVERED_OPACITY, 0.18)


if __name__ == "__main__":
    unittest.main()
