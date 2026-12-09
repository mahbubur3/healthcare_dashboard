import csv
import json
import os
import sys
import tempfile
import unittest
from datetime import date
from unittest import mock

import matplotlib
matplotlib.use("Agg")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import exporter
from data_loader import load_dataset
from advanced import prepare_records
from filters import apply_filters


ALL_OPTIONS = list(exporter.EXPORT_OPTIONS)


def read_csv(path):
    with open(path, encoding="utf-8-sig") as f:   # -sig removes the Excel marker
        return list(csv.DictReader(f))


class ExportTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        path = os.path.join(os.path.dirname(__file__), "..", "data", "healthcare_dataset.csv")
        cls.all_records, cls.issues, cls.info = load_dataset(path)
        prepare_records(cls.all_records)
        cls.cancer = apply_filters(cls.all_records, {"Condition": "Cancer"})

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.out = self.temp.name

    def tearDown(self):
        self.temp.cleanup()

    def export(self, records=None, options=None, remove_names=True, **extra):
        return exporter.export_results(
            records if records is not None else self.cancer, self.all_records,
            self.issues, self.info, self.out, options or ALL_OPTIONS,
            remove_names=remove_names, **extra)


class TestFilesCreated(ExportTestCase):

    def test_all_files(self):
        folder, files = self.export()
        names = sorted(os.listdir(folder))
        self.assertEqual(names, sorted(f[0] for f in files))
        for expected in ["export_info.txt", "records.csv", "summary.json", "summary.txt",
                         "outliers.csv", "data_quality.txt", "charts_billing.png"]:
            self.assertIn(expected, names)

    def test_only_selected_files(self):
        folder, files = self.export(options=["records"])
        self.assertEqual(sorted(os.listdir(folder)), ["export_info.txt", "records.csv"])

    def test_new_folder_every_time(self):
        first, _ = self.export(options=["records"])
        second, _ = self.export(options=["records"])
        self.assertNotEqual(first, second)
        self.assertEqual(len(os.listdir(self.out)), 2)


class TestRecordsCsv(ExportTestCase):
    def test_row_count_and_headings(self):
        folder, _ = self.export(options=["records"])
        rows = read_csv(os.path.join(folder, "records.csv"))
        self.assertEqual(len(rows), len(self.cancer))
        self.assertIn("Billing Amount (GBP)", rows[0])
        self.assertIn("Date of Admission (dd/mm/yyyy)", rows[0])

    def test_values_are_readable(self):
        folder, _ = self.export(options=["records"])
        row = read_csv(os.path.join(folder, "records.csv"))[0]
        original = self.cancer[0]
        self.assertEqual(row["Patient ID"], original["Patient ID"])
        # money is a plain number so spreadsheets can add it up
        self.assertEqual(float(row["Billing Amount (GBP)"]), round(original["Billing Amount"], 2))
        self.assertEqual(row["Date of Admission (dd/mm/yyyy)"],
                         original["Date of Admission"].strftime("%d/%m/%Y"))

    def test_missing_value_is_empty(self):
        bad = [r for r in self.all_records if r["Billing Amount"] is None]
        folder, _ = self.export(records=bad, options=["records"])
        row = read_csv(os.path.join(folder, "records.csv"))[0]
        self.assertEqual(row["Billing Amount (GBP)"], "")

    def test_names_removed(self):
        folder, _ = self.export(options=["records"])
        row = read_csv(os.path.join(folder, "records.csv"))[0]
        self.assertNotIn("Name", row)
        self.assertNotIn("Doctor", row)

    def test_names_kept_if_asked(self):
        folder, _ = self.export(options=["records"], remove_names=False)
        row = read_csv(os.path.join(folder, "records.csv"))[0]
        self.assertEqual(row["Name"], self.cancer[0]["Name"])
        with open(os.path.join(folder, "export_info.txt"), encoding="utf-8") as f:
            self.assertIn("contains names", f.read())


class TestPrivacy(ExportTestCase):

    def test_no_names_anywhere(self):
        """The most important export test: with 'remove names' on, no patient
        or doctor name should appear in ANY of the text files."""
        folder, _ = self.export()
        names = set()
        for r in self.cancer:
            names.add(r["Name"])
            names.add(r["Doctor"])
        for file_name in os.listdir(folder):
            if file_name.endswith(".png"):
                continue   # charts never show names
            with open(os.path.join(folder, file_name), encoding="utf-8-sig") as f:
                text = f.read()
            for name in names:
                # assertFalse instead of assertNotIn - assertNotIn prints the
                # whole file in the error message, which is unreadable
                self.assertFalse(name in text, f"'{name}' found in {file_name}")


class TestSummary(ExportTestCase):
    def test_json_is_valid_and_labelled(self):
        folder, _ = self.export(options=["summary"], filters_text="Condition: Cancer")
        with open(os.path.join(folder, "summary.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["export details"]["filters"], "Condition: Cancer")
        self.assertEqual(data["results"]["record counts"]["records"], len(self.cancer))
        self.assertIn("not medical advice", data["export details"]["note"])

    def test_numbers_rounded(self):
        summary = exporter.build_summary(self.cancer, "Same stay length")
        mean = summary["billing (GBP)"]["mean"]
        self.assertEqual(mean, round(mean, 2))

    def test_outlier_counts_for_each_mode(self):
        summary = exporter.build_summary(self.all_records, "Same stay length")
        counts = summary["billing per day outliers"]["count with each comparison"]
        self.assertEqual(counts, {"Same stay length": 4, "Same condition": 45, "All patients": 41})

    def test_text_version(self):
        folder, _ = self.export(options=["summary"])
        with open(os.path.join(folder, "summary.txt"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("AGE", text)
        self.assertIn("std dev", text)
        self.assertNotIn("std_dev", text)

    def test_round_numbers(self):
        data = {"a": 1.23456, "b": [2.5555, {"c": date(2021, 3, 5)}], "d": "text"}
        self.assertEqual(exporter.round_numbers(data),
                         {"a": 1.23, "b": [2.56, {"c": "05/03/2021"}], "d": "text"})


class TestOutliersCsv(ExportTestCase):
    def test_matches_chosen_mode(self):
        for mode, expected in [("All patients", 41), ("Same stay length", 4)]:
            folder, _ = self.export(records=self.all_records, options=["outliers"],
                                    outlier_mode=mode)
            rows = read_csv(os.path.join(folder, "outliers.csv"))
            self.assertEqual(len(rows), expected)
            self.assertEqual(rows[0]["Compared With"], mode)


class TestExportErrors(ExportTestCase):
    def test_no_records(self):
        with self.assertRaises(ValueError):
            self.export(records=[])

    def test_nothing_ticked(self):
        with self.assertRaises(ValueError):
            exporter.export_results(self.cancer, self.all_records, self.issues, self.info,
                                    self.out, [])

    def test_unknown_option(self):
        with self.assertRaises(ValueError):
            self.export(options=["records", "pictures"])

    def test_folder_does_not_exist(self):
        with self.assertRaises(ValueError):
            exporter.export_results(self.cancer, self.all_records, self.issues, self.info,
                                    os.path.join(self.out, "nope"), ["records"])

    def test_failed_write_leaves_nothing_behind(self):
        with mock.patch.object(exporter, "write_outliers_csv",
                               side_effect=PermissionError("Permission denied")):
            with self.assertRaises(OSError):
                self.export(options=["records", "outliers"])
        self.assertEqual(os.listdir(self.out), [])


if __name__ == "__main__":
    unittest.main()
