import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import filters

def make_record(condition, gender, age_group, admit):
    return {"Medical Condition": condition, "Admission Type": "Urgent", "Gender": gender,
            "Age Group": age_group, "Insurance Provider": "Aetna", "Test Results": "Normal",
            "Date of Admission": admit}


SAMPLE = [
    make_record("Asthma", "Male", "75+", date(2020, 6, 1)),
    make_record("Asthma", "Female", "18-29", date(2021, 6, 1)),
    make_record("Cancer", "Female", "45-59", date(2022, 6, 1)),
]


class TestFilterOptions(unittest.TestCase):
    def test_options_start_with_all(self):
        self.assertEqual(filters.get_filter_options(SAMPLE, "Medical Condition"),
                         ["All", "Asthma", "Cancer"])

    def test_age_groups_in_age_order(self):
        records = SAMPLE + [make_record("Asthma", "Male", "Under 18", date(2020, 1, 1))]
        self.assertEqual(filters.get_filter_options(records, "Age Group"),
                         ["All", "Under 18", "18-29", "45-59", "75+"])
        self.assertNotEqual(filters.get_filter_options(records, "Age Group")[1:],
                            sorted(["Under 18", "18-29", "45-59", "75+"]))


class TestApplyFilters(unittest.TestCase):
    def test_no_filters(self):
        self.assertEqual(len(filters.apply_filters(SAMPLE, {})), 3)
        everything_all = {label: "All" for label in filters.FILTER_COLUMNS}
        self.assertEqual(len(filters.apply_filters(SAMPLE, everything_all)), 3)

    def test_one_filter(self):
        self.assertEqual(len(filters.apply_filters(SAMPLE, {"Condition": "Asthma"})), 2)

    def test_combined_filters(self):
        result = filters.apply_filters(SAMPLE, {"Condition": "Asthma", "Gender": "Female"})
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["Age Group"], "18-29")

    def test_with_dates(self):
        result = filters.apply_filters(SAMPLE, {"Gender": "Female"}, "01/01/2022", "")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["Medical Condition"], "Cancer")

    def test_bad_date(self):
        with self.assertRaises(ValueError):
            filters.apply_filters(SAMPLE, {}, "2022-01-01", "")

    def test_unknown_filter_ignored(self):
        self.assertEqual(len(filters.apply_filters(SAMPLE, {"Colour": "Blue"})), 3)

    def test_no_matches(self):
        self.assertEqual(filters.apply_filters(SAMPLE, {"Condition": "Obesity"}), [])


class TestDescriptions(unittest.TestCase):
    def test_describe_nothing(self):
        self.assertEqual(filters.describe_filters({"Gender": "All"}), "All records (no filters)")

    def test_describe_filters(self):
        text = filters.describe_filters({"Condition": "Asthma", "Gender": "All"}, "01/01/2021", "")
        self.assertEqual(text, "Condition: Asthma | From 01/01/2021")

    def test_sample_warning(self):
        self.assertEqual(filters.sample_warning(0), "No records match these filters.")
        self.assertIn("may not be reliable", filters.sample_warning(5))
        self.assertEqual(filters.sample_warning(filters.SMALL_SAMPLE), "")


if __name__ == "__main__":
    unittest.main()
