import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

try:
    import dashboard
    HAVE_TKINTER = True
except ImportError:
    HAVE_TKINTER = False

from data_loader import load_dataset
from advanced import prepare_records


@unittest.skipUnless(HAVE_TKINTER, "tkinter is not installed")
class TestDashboardHelpers(unittest.TestCase):
    def test_display_value(self):
        self.assertEqual(dashboard.display_value("Billing Amount", 1234.5), "£1,234.50")
        self.assertEqual(dashboard.display_value("Date of Admission", date(2021, 3, 5)), "05/03/2021")
        self.assertEqual(dashboard.display_value("Age", None), "n/a")
        self.assertEqual(dashboard.display_value("Age", 40), "40")

    def test_sort_records(self):
        records = [{"Age": 50}, {"Age": None}, {"Age": 20}]
        ascending = dashboard.sort_records(records, "Age")
        descending = dashboard.sort_records(records, "Age", reverse=True)
        self.assertEqual([r["Age"] for r in ascending], [20, 50, None])
        self.assertEqual([r["Age"] for r in descending], [50, 20, None])

    def test_summary_text(self):
        path = os.path.join(os.path.dirname(__file__), "..", "data", "healthcare_dataset.csv")
        records, issues, info = load_dataset(path)
        prepare_records(records)
        text = dashboard.build_summary_text(records, records)
        self.assertIn("Showing 499 of 499 records", text)
        self.assertIn("not medical conclusions", text)
        empty = dashboard.build_summary_text(records, [])
        self.assertIn("No records match", empty)

    def test_patient_details(self):
        text = dashboard.patient_details_text({"Patient ID": "P0001", "Billing Amount": 10.0})
        self.assertEqual(text, "Patient ID: P0001\nBilling Amount: £10.00")


if __name__ == "__main__":
    unittest.main()
