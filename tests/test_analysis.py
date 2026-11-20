import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import analysis as an
from data_loader import load_dataset


def make_record(pid, name, age, condition, bill, result, gender="Male"):
    return {
        "Patient ID": pid, "Name": name, "Age": age, "Gender": gender,
        "Blood Type": "A+", "Admission Type": "Urgent", "Test Results": result,
        "Medical Condition": condition, "Doctor": "Dr X", "Insurance Provider": "Aetna",
        "Medication": "Aspirin", "Hospital": "City", "Billing Amount": bill,
        "Room Number": 100, "Date of Admission": date(2021, 1, 1),
        "Discharge Date": date(2021, 1, 5),
    }


SAMPLE = [
    make_record("P0001", "John Smith", 20, "Asthma", 100.0, "Normal"),
    make_record("P0002", "Jane Smithson", 40, "Asthma", 300.0, "Abnormal", "Female"),
    make_record("P0003", "Bob Jones", 60, "Cancer", 500.0, "Abnormal"),
    make_record("P0004", "Amy Brown", 80, "Cancer", None, "Inconclusive", "Female"),
]


class TestCounts(unittest.TestCase):
    def test_count_records(self):
        self.assertEqual(an.count_records(SAMPLE), 4)
        self.assertEqual(an.count_records([]), 0)

    def test_complete_records(self):
        self.assertEqual(an.count_complete_records(SAMPLE), 3)


class TestAgeStats(unittest.TestCase):
    def test_age_stats(self):
        stats = an.age_stats(SAMPLE)
        self.assertEqual(stats["count"], 4)
        self.assertEqual(stats["mean"], 50)
        self.assertEqual(stats["median"], 50) 
        self.assertEqual(stats["min"], 20)
        self.assertEqual(stats["max"], 80)
        self.assertEqual(stats["range"], 60)

    def test_age_stats_empty(self):
        self.assertIsNone(an.age_stats([]))

    def test_age_stats_one_record(self):
        stats = an.age_stats(SAMPLE[:1])
        self.assertEqual(stats["std_dev"], 0.0)

    def test_age_groups(self):
        self.assertEqual(an.get_age_group(18), "18-29")
        self.assertEqual(an.get_age_group(29), "18-29")
        self.assertEqual(an.get_age_group(30), "30-44")
        self.assertEqual(an.get_age_group(75), "75+")
        self.assertEqual(an.get_age_group(None), "Unknown")

    def test_age_group_counts(self):
        counts = an.age_group_counts(SAMPLE)
        self.assertEqual(counts["18-29"], 1)
        self.assertEqual(counts["75+"], 1)
        self.assertNotIn("Under 18", counts)


class TestFrequency(unittest.TestCase):
    def test_frequency(self):
        rows = an.frequency(SAMPLE, "Medical Condition")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][1], 2)
        self.assertEqual(rows[0][2], 50.0)

    def test_cross_count(self):
        table = an.cross_count(SAMPLE, "Medical Condition", "Test Results")
        self.assertEqual(table["Cancer"]["Abnormal"], 1)
        self.assertEqual(table["Asthma"]["Normal"], 1)

    def test_percent_zero(self):
        self.assertEqual(an.percent(5, 0), 0.0)


class TestBilling(unittest.TestCase):
    def test_billing_skips_missing(self):
        stats = an.billing_stats(SAMPLE)
        self.assertEqual(stats["count"], 3)
        self.assertEqual(stats["total"], 900.0)
        self.assertEqual(stats["mean"], 300.0)
        self.assertEqual(stats["missing"], 1)

    def test_average_billing_by(self):
        result = an.average_billing_by(SAMPLE, "Medical Condition")
        self.assertEqual(result[0], ("Cancer", 500.0, 1))
        self.assertEqual(result[1], ("Asthma", 200.0, 2))


class TestTestResults(unittest.TestCase):
    def test_result_counts(self):
        rows = an.test_result_stats(SAMPLE)
        self.assertEqual(rows[0], ("Abnormal", 2, 50.0))

    def test_abnormal_rate(self):
        rows = an.abnormal_rate_by(SAMPLE, "Medical Condition")
        self.assertEqual(rows[0][0], "Asthma")
        self.assertEqual(rows[0][3], 50.0)


class TestSearch(unittest.TestCase):
    def test_name_partial_and_case(self):
        results = an.search_patients(SAMPLE, name="SMITH")
        self.assertEqual(len(results), 2)  

    def test_patient_id(self):
        results = an.search_patients(SAMPLE, patient_id="p0003")
        self.assertEqual(results[0]["Name"], "Bob Jones")

    def test_combined_search(self):
        results = an.search_patients(SAMPLE, condition="asthma", min_age=30)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["Name"], "Jane Smithson")

    def test_no_match(self):
        self.assertEqual(an.search_patients(SAMPLE, name="zzz"), [])

    def test_empty_search_returns_all(self):
        self.assertEqual(len(an.search_patients(SAMPLE)), 4)

    def test_bad_age_range(self):
        with self.assertRaises(ValueError):
            an.search_patients(SAMPLE, min_age=60, max_age=20)

    def test_parse_age_input(self):
        self.assertEqual(an.parse_age_input(" 45 "), 45)
        self.assertIsNone(an.parse_age_input(""))
        with self.assertRaises(ValueError):
            an.parse_age_input("forty")
        with self.assertRaises(ValueError):
            an.parse_age_input("-5")


class TestRealData(unittest.TestCase):
    def test_real_dataset_numbers(self):
        path = os.path.join(os.path.dirname(__file__), "..", "data", "healthcare_dataset.csv")
        records, issues, info = load_dataset(path)
        self.assertEqual(an.age_stats(records)["median"], 49)
        self.assertEqual(round(an.billing_stats(records)["mean"], 2), 25063.42)
        self.assertEqual(an.frequency(records, "Medical Condition")[0][0], "Diabetes")


if __name__ == "__main__":
    unittest.main()
