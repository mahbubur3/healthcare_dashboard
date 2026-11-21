# python3 -m unittest discover tests

import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import advanced as adv
from data_loader import load_dataset, EXPECTED_COLUMNS


def make_record(pid, value=None, condition="Asthma", admission="Urgent", stay=10,
                name=None, gender="Male", blood="A+", room=101, hospital="City",
                start=date(2021, 1, 1)):
    record = {c: "x" for c in EXPECTED_COLUMNS}
    record.update({
        "Patient ID": pid, "Name": name or pid, "Age": 40, "Gender": gender,
        "Blood Type": blood, "Medical Condition": condition,
        "Admission Type": admission, "Room Number": room, "Hospital": hospital,
        "Billing Amount": 1000.0, "Date of Admission": start,
        "Discharge Date": start + timedelta(days=stay),
        "Length of Stay": stay, "Billing per Day": value,
    })
    return record


class TestOutliers(unittest.TestCase):
    def test_quartiles(self):
        self.assertEqual(adv.quartiles([1, 2, 3, 4, 5, 6, 7, 8, 9]), (3, 5, 7))

    def test_iqr_bounds(self):
        self.assertEqual(adv.iqr_bounds([1, 2, 3, 4, 5, 6, 7, 8, 9]), (-3, 13))

    def test_finds_high_and_low(self):
        values = [10, 11, 12, 13, 14, 15, 16, 100, -50]
        records = [make_record(f"P{i}", v) for i, v in enumerate(values)]
        found = adv.find_outliers(records, "Billing per Day")
        self.assertEqual(len(found), 2)
        directions = sorted(o["direction"] for o in found)
        self.assertEqual(directions, ["high", "low"])
        self.assertEqual(found[0]["value"], 100)
        self.assertEqual(found[0]["high_limit"], 21)
        self.assertEqual(found[1]["low_limit"], 5)

    def test_no_outliers(self):
        records = [make_record(f"P{i}", v) for i, v in enumerate([5, 6, 7, 8, 9])]
        self.assertEqual(adv.find_outliers(records, "Billing per Day"), [])

    def test_skips_missing_values(self):
        records = [make_record(f"P{i}", v) for i, v in enumerate([1, 2, 3, 4, 5, None])]
        self.assertEqual(adv.find_outliers(records, "Billing per Day"), [])

    def test_too_few_values(self):
        records = [make_record("P1", 1), make_record("P2", 1000)]
        self.assertEqual(adv.find_outliers(records, "Billing per Day"), [])

    def test_grouped_outliers(self):
        # 100 is normal for Cancer but an outlier for Asthma
        records = [make_record(f"A{i}", v, "Asthma") for i, v in enumerate([10, 11, 12, 13, 100])]
        records += [make_record(f"C{i}", v, "Cancer") for i, v in enumerate([95, 100, 105, 110, 98])]
        overall = adv.find_outliers(records, "Billing per Day")
        grouped = adv.find_outliers(records, "Billing per Day", group_column="Medical Condition")
        self.assertEqual(overall, [])          # mixed together nothing stands out
        self.assertEqual(len(grouped), 1)
        self.assertEqual(grouped[0]["record"]["Patient ID"], "A4")


class TestDataQuality(unittest.TestCase):
    def test_completeness(self):
        records = [make_record("P1", 1), make_record("P2", 1)]
        records[1]["Age"] = None
        records[1]["Gender"] = "Unknown"
        rows = {row[0]: row for row in adv.column_completeness(records)}
        self.assertEqual(rows["Age"][3], 50.0)
        self.assertEqual(rows["Gender"][3], 50.0)
        self.assertEqual(rows["Name"][3], 100.0)

    def test_repeated_names_same_patient(self):
        records = [make_record("P1", name="Ann Lee"), make_record("P2", name="Ann Lee")]
        result = adv.repeated_names(records)
        self.assertEqual(result[0][2], "possibly the same patient")

    def test_repeated_names_different_people(self):
        records = [make_record("P1", name="Ann Lee", blood="A+"),
                   make_record("P2", name="Ann Lee", blood="O-")]
        self.assertIn("different people", adv.repeated_names(records)[0][2])

    def test_room_clash(self):
        records = [make_record("P1", start=date(2021, 1, 1), stay=10),
                   make_record("P2", start=date(2021, 1, 5), stay=3)]   # inside P1's stay
        self.assertEqual(len(adv.room_clashes(records)), 1)

    def test_no_clash_different_room_or_time(self):
        records = [make_record("P1", start=date(2021, 1, 1), stay=5),
                   make_record("P2", start=date(2021, 2, 1), stay=5),               # later
                   make_record("P3", start=date(2021, 1, 1), stay=5, room=102)]     # other room
        self.assertEqual(adv.room_clashes(records), [])

    def test_report_text(self):
        path = os.path.join(os.path.dirname(__file__), "..", "data", "healthcare_dataset.csv")
        records, issues, info = load_dataset(path)
        adv.prepare_records(records)
        report = adv.build_quality_report(records, issues, info)
        self.assertEqual(report["records_fully_valid"], 498)
        text = adv.quality_report_text(report)
        self.assertIn("COMPLETENESS", text)
        self.assertIn("Michael Smith", text)


class TestRelativeStay(unittest.TestCase):
    def test_rsi_labels(self):
        self.assertEqual(adv.rsi_label(0.5), "Shorter than typical")
        self.assertEqual(adv.rsi_label(0.75), "Typical")   # edges count as typical
        self.assertEqual(adv.rsi_label(1.25), "Typical")
        self.assertEqual(adv.rsi_label(2.0), "Longer than typical")
        self.assertEqual(adv.rsi_label(None), "Unknown")

    def test_rsi_value(self):
        records = [make_record(f"P{i}", stay=s) for i, s in enumerate([5, 8, 10, 12, 20])]
        adv.add_relative_stay(records)
        self.assertEqual(records[2]["Typical Stay"], 10)
        self.assertEqual(records[4]["Relative Stay Index"], 2.0)    # 20 / 10
        self.assertEqual(records[0]["Relative Stay Index"], 0.5)    # 5 / 10
        self.assertEqual(records[4]["RSI Band"], "Longer than typical")

    def test_small_group_falls_back_to_condition(self):
        records = [make_record(f"P{i}", stay=s) for i, s in enumerate([10, 10, 10, 10, 10])]
        records.append(make_record("E1", admission="Emergency", stay=30))
        adv.add_relative_stay(records)
        self.assertEqual(records[-1]["Typical Stay"], 10)   # median of all 6 Asthma = 10
        self.assertEqual(records[-1]["Relative Stay Index"], 3.0)

    def test_missing_stay(self):
        records = [make_record(f"P{i}", stay=10) for i in range(5)]
        records[0]["Length of Stay"] = None
        adv.add_relative_stay(records)
        self.assertIsNone(records[0]["Relative Stay Index"])
        self.assertEqual(records[0]["RSI Band"], "Unknown")

    def test_rsi_by(self):
        records = [make_record(f"P{i}", stay=s) for i, s in enumerate([5, 10, 10, 10, 20])]
        adv.add_relative_stay(records)
        rows = adv.rsi_by(records, "Gender")
        self.assertEqual(rows[0][:4], ("Male", 1, 5, 20.0))   # only the 20 day stay is longer


if __name__ == "__main__":
    unittest.main()
