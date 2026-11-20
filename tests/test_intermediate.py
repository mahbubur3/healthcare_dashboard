import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import intermediate as im
from data_loader import load_dataset


def make_record(condition, admission, admit, discharge, bill):
    return {
        "Medical Condition": condition, "Admission Type": admission,
        "Date of Admission": admit, "Discharge Date": discharge,
        "Billing Amount": bill,
    }


def make_sample():
    sample = [
        make_record("Asthma", "Urgent", date(2021, 1, 1), date(2021, 1, 11), 1000.0),   # 10 days
        make_record("Asthma", "Elective", date(2021, 2, 1), date(2021, 2, 5), 400.0),   # 4 days
        make_record("Cancer", "Urgent", date(2022, 2, 1), date(2022, 2, 21), 2000.0),   # 20 days
        make_record("Cancer", "Urgent", date(2022, 3, 1), date(2022, 3, 1), 300.0),     # same day
        make_record("Cancer", "Elective", None, date(2022, 3, 1), 500.0),               # missing date
    ]
    return im.add_derived_fields(sample)


class TestLengthOfStay(unittest.TestCase):
    def test_stay_days(self):
        s = make_sample()
        self.assertEqual(s[0]["Length of Stay"], 10)
        self.assertEqual(s[2]["Length of Stay"], 20)
        self.assertEqual(s[3]["Length of Stay"], 0)

    def test_missing_date_gives_none(self):
        s = make_sample()
        self.assertIsNone(s[4]["Length of Stay"])
        self.assertIsNone(s[4]["Billing per Day"])

    def test_across_month_end(self):
        r = make_record("X", "Y", date(2020, 2, 25), date(2020, 3, 2), 0)
        self.assertEqual(im.length_of_stay(r), 6)  # 2020 is a leap year

    def test_stay_stats_skip_missing(self):
        stats = im.stay_stats(make_sample())
        self.assertEqual(stats["count"], 4)
        self.assertEqual(stats["mean"], 8.5)  # (10+4+20+0)/4

    def test_stay_bands(self):
        self.assertEqual(im.get_stay_band(7), "Up to 1 week")
        self.assertEqual(im.get_stay_band(8), "1-2 weeks")
        self.assertEqual(im.get_stay_band(22), "Over 3 weeks")
        self.assertEqual(im.get_stay_band(None), "Unknown")


class TestBillingPerDay(unittest.TestCase):
    def test_normal(self):
        s = make_sample()
        self.assertEqual(s[0]["Billing per Day"], 100.0)  # 1000 / 10

    def test_same_day_no_divide_by_zero(self):
        s = make_sample()
        self.assertEqual(s[3]["Billing per Day"], 300.0)  # counted as 1 day

    def test_missing_bill(self):
        r = make_record("X", "Y", date(2021, 1, 1), date(2021, 1, 3), None)
        im.add_derived_fields([r])
        self.assertIsNone(r["Billing per Day"])


class TestGrouping(unittest.TestCase):
    def test_group_stats(self):
        g = im.group_stats(make_sample(), "Medical Condition", "Length of Stay")
        self.assertEqual(g["Asthma"]["mean"], 7)    # (10+4)/2
        self.assertEqual(g["Cancer"]["count"], 2)   # the missing date is skipped

    def test_group_billing_total(self):
        g = im.group_stats(make_sample(), "Admission Type", "Billing Amount")
        self.assertEqual(g["Urgent"]["total"], 3300.0)

    def test_sorted_by_mean(self):
        g = im.group_stats(make_sample(), "Medical Condition", "Length of Stay")
        self.assertEqual(im.sorted_by_mean(g)[0][0], "Cancer")  # 10 vs 7

    def test_two_way_average(self):
        t = im.two_way_average(make_sample(), "Medical Condition", "Admission Type", "Length of Stay")
        self.assertEqual(t["Cancer"]["Urgent"], 10)   # (20+0)/2
        self.assertIsNone(t["Cancer"]["Elective"])    # only record has a missing date

    def test_find_extremes(self):
        t = im.two_way_average(make_sample(), "Medical Condition", "Admission Type", "Length of Stay")
        high, low = im.find_extremes(t)
        self.assertEqual(high[2], 10)
        self.assertEqual(low[:2], ("Asthma", "Elective"))
        self.assertEqual(low[2], 4)


class TestAdmissionsOverTime(unittest.TestCase):
    def test_by_year(self):
        self.assertEqual(im.admissions_by_year(make_sample()), {2021: 2, 2022: 2})

    def test_timeline_fills_gaps(self):
        timeline = im.admissions_by_month(make_sample())
        self.assertEqual(len(timeline), 15)
        self.assertEqual(timeline["2021-06"], 0)
        self.assertEqual(timeline["2022-03"], 1)

    def test_partial_years(self):
        rows = im.yearly_monthly_average(make_sample())
        self.assertEqual(rows[0][0], 2021)
        self.assertFalse(rows[0][4])
        self.assertTrue(rows[1][4])

    def test_month_names_and_weekdays(self):
        months = im.admissions_by_month_name(make_sample())
        self.assertEqual(months["Feb"], 2)
        self.assertEqual(len(months), 12)
        days = im.admissions_by_weekday(make_sample())
        self.assertEqual(sum(days.values()), 4)

    def test_empty_list(self):
        self.assertEqual(im.admissions_by_month([]), {})


class TestFiltering(unittest.TestCase):
    def test_filter_by(self):
        self.assertEqual(len(im.filter_by(make_sample(), "Medical Condition", "Cancer")), 3)
        self.assertEqual(len(im.filter_by(make_sample(), "Medical Condition", "All")), 5)
        self.assertEqual(im.filter_by(make_sample(), "Medical Condition", "Flu"), [])

    def test_date_range(self):
        result = im.filter_by_date_range(make_sample(), date(2021, 1, 1), date(2021, 12, 31))
        self.assertEqual(len(result), 2)

    def test_date_range_one_side(self):
        result = im.filter_by_date_range(make_sample(), start=date(2022, 1, 1))
        self.assertEqual(len(result), 2)

    def test_date_range_backwards(self):
        with self.assertRaises(ValueError):
            im.filter_by_date_range(make_sample(), date(2022, 1, 1), date(2021, 1, 1))

    def test_parse_date_input(self):
        self.assertEqual(im.parse_date_input("05/03/2021"), date(2021, 3, 5))
        self.assertIsNone(im.parse_date_input(""))
        for bad in ["2021-03-05", "31/02/2021", "hello", "1/2"]:
            with self.assertRaises(ValueError):
                im.parse_date_input(bad)


class TestRealData(unittest.TestCase):
    def test_real_numbers(self):
        path = os.path.join(os.path.dirname(__file__), "..", "data", "healthcare_dataset.csv")
        records, issues, info = load_dataset(path)
        im.add_derived_fields(records)
        stats = im.stay_stats(records)
        self.assertEqual(stats["min"], 1)
        self.assertEqual(stats["max"], 30)
        partial = [row[0] for row in im.yearly_monthly_average(records) if row[4]]
        self.assertEqual(partial, [2019, 2024])


if __name__ == "__main__":
    unittest.main()
