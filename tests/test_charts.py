import os
import sys
import unittest
from datetime import date

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import charts
from data_loader import load_dataset
from advanced import prepare_records


def load_real_records():
    path = os.path.join(os.path.dirname(__file__), "..", "data", "healthcare_dataset.csv")
    records, issues, info = load_dataset(path)
    return prepare_records(records)


ALL_CHARTS = [f for page in charts.PAGES.values() for f in page]


class TestEveryChart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = load_real_records()

    def draw(self, chart_function, records):
        fig = Figure()
        ax = fig.add_subplot()
        chart_function(ax, records)
        fig.canvas.draw()   # actually render it so drawing errors show up
        return ax

    def test_all_records(self):
        for chart_function in ALL_CHARTS:
            with self.subTest(chart=chart_function.__name__):
                ax = self.draw(chart_function, self.records)
                self.assertNotEqual(ax.get_title(loc="left"), "")
                self.assertIn("n=", ax.get_title(loc="left"))
                self.assertTrue(ax.get_xlabel() or ax.get_ylabel())

    def test_no_records(self):
        for chart_function in ALL_CHARTS:
            with self.subTest(chart=chart_function.__name__):
                ax = self.draw(chart_function, [])
                texts = [t.get_text() for t in ax.texts]
                self.assertIn("No records match the current filters", texts)

    def test_one_record(self):
        one = [self.records[0]]
        for chart_function in ALL_CHARTS:
            with self.subTest(chart=chart_function.__name__):
                self.draw(chart_function, one)

    def test_outlier_modes(self):
        for mode in charts.OUTLIER_MODES:
            ax = self.draw(lambda ax, r: charts.chart_outlier_scatter(ax, r, mode), self.records)
            self.assertIn(mode.lower(), ax.get_title(loc="left"))

    def test_draw_page_and_save(self):
        path = os.path.join(os.path.dirname(__file__), "test_page.png")
        charts.save_page("Billing", self.records, path, subtitle="test")
        self.assertTrue(os.path.getsize(path) > 0)
        os.remove(path)


class TestChartHelpers(unittest.TestCase):
    def test_moving_average(self):
        self.assertEqual(charts.moving_average([3, 6, 9, 12], 3), [3, 4.5, 6, 9])
        self.assertEqual(charts.moving_average([], 3), [])

    def test_money_label(self):
        self.assertEqual(charts.money_label(25000), "£25k")
        self.assertEqual(charts.money_label(3500), "£3.5k")
        self.assertEqual(charts.money_label(500), "£500")

    def test_whole_numbers_only(self):
        self.assertTrue(charts.whole_numbers_only("Number of patients"))
        self.assertTrue(charts.whole_numbers_only("Admissions"))
        self.assertFalse(charts.whole_numbers_only("Average days in hospital"))

    def test_partial_months(self):
        def rec(d):
            return {"Date of Admission": d}
        self.assertEqual(charts.partial_months([rec(date(2021, 1, 1)), rec(date(2021, 3, 31))]),
                         (False, False))
        self.assertEqual(charts.partial_months([rec(date(2019, 5, 12)), rec(date(2024, 5, 3))]),
                         (True, True))
        self.assertEqual(charts.partial_months([]), (False, False))

    def test_category_colours_fixed(self):
        self.assertEqual(charts.TEST_RESULT_COLOURS["Abnormal"], charts.ORANGE)
        self.assertEqual(len(set(charts.ADMISSION_COLOURS.values())), 3)


if __name__ == "__main__":
    unittest.main()
