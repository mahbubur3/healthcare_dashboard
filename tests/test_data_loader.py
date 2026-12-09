import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import data_loader as dl


HEADER = ("Name,Age,Gender,Blood Type,Medical Condition,Date of Admission,Doctor,"
          "Hospital,Insurance Provider,Billing Amount,Room Number,Admission Type,"
          "Discharge Date,Medication,Test Results\n")

GOOD_ROW = ("john SMITH,45,Male,A+,Asthma,01/03/2021,Dr Who,City Hospital,Aetna,"
            "\"£1,200.50\",101,Urgent,05/03/2021,Aspirin,Normal\n")


def make_temp_csv(text, encoding="utf-8"):
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding=encoding)
    f.write(text)
    f.close()
    return f.name


class TestCleaningFunctions(unittest.TestCase):
    def test_age_valid(self):
        self.assertEqual(dl.clean_age("45"), 45)
        self.assertEqual(dl.clean_age(" 30 "), 30)

    def test_age_invalid(self):
        self.assertIsNone(dl.clean_age(""))
        self.assertIsNone(dl.clean_age("abc"))
        self.assertIsNone(dl.clean_age("-5"))
        self.assertIsNone(dl.clean_age("150"))

    def test_billing_both_formats(self):
        self.assertEqual(dl.clean_billing("£18,856.28"), 18856.28)
        self.assertEqual(dl.clean_billing("14238.31781"), 14238.32)

    def test_billing_invalid(self):
        self.assertIsNone(dl.clean_billing(""))
        self.assertIsNone(dl.clean_billing("free"))

    def test_date_formats(self):
        self.assertEqual(dl.clean_date("31/01/2024"), date(2024, 1, 31))
        self.assertEqual(dl.clean_date("2024-01-31"), date(2024, 1, 31))

    def test_date_invalid(self):
        self.assertIsNone(dl.clean_date("31/02/2024"))
        self.assertIsNone(dl.clean_date("yesterday"))
        self.assertIsNone(dl.clean_date(""))

    def test_name_casing(self):
        self.assertEqual(dl.clean_name("LesLie TErRy"), "Leslie Terry")

    def test_hospital_trailing_and(self):
        self.assertEqual(dl.clean_hospital("Sons Rich and"), "Sons Rich")
        self.assertEqual(dl.clean_hospital("Nelson Walker Myers, and"), "Nelson Walker Myers")
        self.assertEqual(dl.clean_hospital("Powers Miller, and Flores"), "Powers Miller, and Flores")

    def test_hospital_cleanup(self):
        self.assertEqual(dl.clean_hospital("and Garcia Morris Cunningham,"), "Garcia Morris Cunningham")
        self.assertEqual(dl.clean_hospital("Kim Inc"), "Kim Inc")

    def test_category(self):
        self.assertEqual(dl.clean_category("male", dl.VALID_GENDERS), "Male")
        self.assertIsNone(dl.clean_category("Z+", dl.VALID_BLOOD_TYPES))


class TestFileErrors(unittest.TestCase):
    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            dl.read_csv_file("does_not_exist.csv")

    def test_wrong_file_type(self):
        path = make_temp_csv("hello")
        new_path = path.replace(".csv", ".txt")
        os.rename(path, new_path)
        with self.assertRaises(ValueError):
            dl.read_csv_file(new_path)
        os.remove(new_path)

    def test_empty_file(self):
        path = make_temp_csv("")
        with self.assertRaises(ValueError):
            dl.read_csv_file(path)
        os.remove(path)

    def test_missing_columns(self):
        path = make_temp_csv("Name,Age\nBob,40\n")
        with self.assertRaises(ValueError):
            dl.read_csv_file(path)
        os.remove(path)

    def test_header_only(self):
        path = make_temp_csv(HEADER)
        with self.assertRaises(ValueError):
            dl.read_csv_file(path)
        os.remove(path)

    def test_cp1252_pound_sign(self):
        path = make_temp_csv(HEADER + GOOD_ROW, encoding="cp1252")
        rows, encoding = dl.read_csv_file(path)
        self.assertEqual(encoding, "cp1252")
        self.assertEqual(len(rows), 1)
        os.remove(path)


class TestLoadDataset(unittest.TestCase):
    def test_good_row(self):
        path = make_temp_csv(HEADER + GOOD_ROW)
        records, issues, info = dl.load_dataset(path)
        r = records[0]
        self.assertEqual(r["Name"], "John Smith")
        self.assertEqual(r["Age"], 45)
        self.assertEqual(r["Billing Amount"], 1200.50)
        self.assertEqual(r["Date of Admission"], date(2021, 3, 1))
        self.assertEqual(info["invalid_count"], 0)
        os.remove(path)

    def test_bad_values_are_logged(self):
        bad_row = (",abc,Robot,Z+,,not a date,,,,-50,room,Walk-in,"
                   "05/03/2021,,Maybe\n")
        path = make_temp_csv(HEADER + bad_row)
        records, issues, info = dl.load_dataset(path)
        r = records[0]
        self.assertEqual(r["Name"], "Unknown")
        self.assertIsNone(r["Age"])
        self.assertEqual(r["Gender"], "Unknown")
        self.assertIsNone(r["Billing Amount"]) 
        self.assertIsNone(r["Date of Admission"])
        self.assertIsNone(r["Room Number"])
        self.assertGreater(info["invalid_count"], 5)
        os.remove(path)

    def test_discharge_before_admission(self):
        row = GOOD_ROW.replace("05/03/2021", "01/01/2021")
        path = make_temp_csv(HEADER + row)
        records, issues, info = dl.load_dataset(path)
        self.assertIsNone(records[0]["Discharge Date"])
        os.remove(path)

    def test_duplicates_and_empty_rows(self):
        path = make_temp_csv(HEADER + GOOD_ROW + GOOD_ROW + ",,,,,,,,,,\n")
        records, issues, info = dl.load_dataset(path)
        self.assertEqual(len(records), 1)
        self.assertEqual(info["duplicates_skipped"], 1)
        os.remove(path)

    def test_real_dataset(self):
        records, issues, info = dl.load_dataset(
            os.path.join(os.path.dirname(__file__), "..", "data", "healthcare_dataset.csv"))
        self.assertEqual(len(records), 499)
        self.assertEqual(len([r for r in records if r["Billing Amount"] is None]), 1)


if __name__ == "__main__":
    unittest.main()
