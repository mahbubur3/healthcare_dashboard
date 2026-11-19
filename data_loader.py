import csv
import os
from datetime import datetime


DEFAULT_FILE = os.path.join("data", "healthcare_dataset.csv")


EXPECTED_COLUMNS = [
    "Name", "Age", "Gender", "Blood Type", "Medical Condition",
    "Date of Admission", "Doctor", "Hospital", "Insurance Provider",
    "Billing Amount", "Room Number", "Admission Type", "Discharge Date",
    "Medication", "Test Results"
]

VALID_GENDERS = ["Male", "Female"]
VALID_BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
VALID_ADMISSION_TYPES = ["Emergency", "Urgent", "Elective"]
VALID_TEST_RESULTS = ["Normal", "Abnormal", "Inconclusive"]


DATE_FORMATS = ["%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"]

MIN_AGE = 0
MAX_AGE = 120


ENCODINGS_TO_TRY = ["utf-8", "cp1252"]


def read_csv_file(file_path):
    """Reads the CSV and returns (list of row dictionaries, encoding used).
    Raises an error with a clear message if something goes wrong."""

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Could not find the file: {file_path}")

    if not file_path.lower().endswith(".csv"):
        raise ValueError("The file must be a .csv file")

    if os.path.getsize(file_path) == 0:
        raise ValueError("The file is empty")

    for encoding in ENCODINGS_TO_TRY:
        try:
            with open(file_path, "r", encoding=encoding, newline="") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                columns = reader.fieldnames
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("Could not read the file with any known encoding")

    if columns is None:
        raise ValueError("The file has no header row")

    
    columns = [c.strip() for c in columns]
    missing = [c for c in EXPECTED_COLUMNS if c not in columns]
    if missing:
        raise ValueError("The file is missing these columns: " + ", ".join(missing))


    clean_rows = []
    for row in rows:
        clean_rows.append({k.strip(): v for k, v in row.items() if k is not None})

    if len(clean_rows) == 0:
        raise ValueError("The file has a header but no records")

    return clean_rows, encoding



def is_blank(value):
    return value is None or value.strip() == "" or value.strip().upper() in ["NA", "N/A", "NULL", "NONE"]


def clean_name(value):
    if is_blank(value):
        return None
    return value.strip().title()


def clean_age(value):
    if is_blank(value):
        return None
    try:
        age = int(float(value.strip()))
    except ValueError:
        return None
    if age < MIN_AGE or age > MAX_AGE:
        return None
    return age


def clean_billing(value):
    if is_blank(value):
        return None
    text = value.strip().replace("£", "").replace(",", "")
    try:
        amount = round(float(text), 2)
    except ValueError:
        return None
    return amount


def clean_date(value):
    if is_blank(value):
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            pass
    return None


def clean_room(value):
    if is_blank(value):
        return None
    try:
        room = int(value.strip())
    except ValueError:
        return None
    if room <= 0:
        return None
    return room


def clean_category(value, allowed):
    if is_blank(value):
        return None
    value = value.strip()
    for option in allowed:
        if value.upper() == option.upper():
            return option
    return None


def clean_text(value):
    if is_blank(value):
        return None
    return value.strip()


def clean_hospital(value):
    if is_blank(value):
        return None
    name = value.strip().strip(",").strip()
    if name.lower().startswith("and "):
        name = name[4:]
    return name


# cleaning one record
def add_issue(issues, row_num, column, raw_value, problem, kind="invalid"):
    issues.append({
        "row": row_num,
        "column": column,
        "value": raw_value,
        "problem": problem,
        "kind": kind
    })


def clean_record(raw, row_num, issues):
    """Cleans one row. Returns a new dictionary and adds any problems
    to the issues list. row_num is the line number in the file."""

    record = {}

    record["Patient ID"] = f"P{row_num - 1:04d}"

    record["Name"] = clean_name(raw.get("Name"))
    if record["Name"] is None:
        record["Name"] = "Unknown"
        add_issue(issues, row_num, "Name", raw.get("Name"), "missing - set to Unknown")
    elif record["Name"] != raw["Name"].strip():
        add_issue(issues, row_num, "Name", raw["Name"], "fixed capital letters", "fixed")

    record["Age"] = clean_age(raw.get("Age"))
    if record["Age"] is None:
        add_issue(issues, row_num, "Age", raw.get("Age"), "missing or not a valid age")

    record["Gender"] = clean_category(raw.get("Gender"), VALID_GENDERS)
    record["Blood Type"] = clean_category(raw.get("Blood Type"), VALID_BLOOD_TYPES)
    record["Admission Type"] = clean_category(raw.get("Admission Type"), VALID_ADMISSION_TYPES)
    record["Test Results"] = clean_category(raw.get("Test Results"), VALID_TEST_RESULTS)
    for col in ["Gender", "Blood Type", "Admission Type", "Test Results"]:
        if record[col] is None:
            record[col] = "Unknown"
            add_issue(issues, row_num, col, raw.get(col), "missing or not an allowed value")

    for col in ["Medical Condition", "Doctor", "Insurance Provider", "Medication"]:
        record[col] = clean_text(raw.get(col))
        if record[col] is None:
            record[col] = "Unknown"
            add_issue(issues, row_num, col, raw.get(col), "missing - set to Unknown")

    record["Hospital"] = clean_hospital(raw.get("Hospital"))
    if record["Hospital"] is None:
        record["Hospital"] = "Unknown"
        add_issue(issues, row_num, "Hospital", raw.get("Hospital"), "missing - set to Unknown")
    elif record["Hospital"] != raw["Hospital"].strip():
        add_issue(issues, row_num, "Hospital", raw["Hospital"], "removed extra comma / 'and'", "fixed")

    record["Billing Amount"] = clean_billing(raw.get("Billing Amount"))
    if record["Billing Amount"] is None:
        add_issue(issues, row_num, "Billing Amount", raw.get("Billing Amount"), "missing or not a number")
    elif record["Billing Amount"] < 0:
        # a bill can't really be negative so I don't use it in billing stats
        add_issue(issues, row_num, "Billing Amount", raw["Billing Amount"],
                  "negative amount - excluded from billing analysis")
        record["Billing Amount"] = None

    record["Room Number"] = clean_room(raw.get("Room Number"))
    if record["Room Number"] is None:
        add_issue(issues, row_num, "Room Number", raw.get("Room Number"), "missing or not a valid room")

    record["Date of Admission"] = clean_date(raw.get("Date of Admission"))
    record["Discharge Date"] = clean_date(raw.get("Discharge Date"))
    for col in ["Date of Admission", "Discharge Date"]:
        if record[col] is None:
            add_issue(issues, row_num, col, raw.get(col), "missing or unreadable date")

    # check dates that make sense together
    admit = record["Date of Admission"]
    discharge = record["Discharge Date"]
    if admit is not None and discharge is not None and discharge < admit:
        add_issue(issues, row_num, "Discharge Date", raw.get("Discharge Date"),
                  "discharge is before admission - dates not used")
        record["Date of Admission"] = None
        record["Discharge Date"] = None

    return record


# main loading function 
def load_dataset(file_path=DEFAULT_FILE):
    """Loads and cleans the whole file.
    Returns (records, issues, info) where info is a dictionary
    with details about the file."""

    raw_rows, encoding = read_csv_file(file_path)

    records = []
    issues = []
    seen = set()
    duplicates = 0

    # start at 2 because line 1 is the header
    for row_num, raw in enumerate(raw_rows, start=2):


        if all(is_blank(v) for v in raw.values()):
            add_issue(issues, row_num, "-", "", "empty row - skipped")
            continue

        # check for the exect duplicateate rows
        row_key = tuple(raw.get(c, "").strip() for c in EXPECTED_COLUMNS)
        if row_key in seen:
            duplicates += 1
            add_issue(issues, row_num, "-", "", "duplicate row - skipped")
            continue
        seen.add(row_key)

        records.append(clean_record(raw, row_num, issues))

    info = {
        "file": file_path,
        "encoding": encoding,
        "rows_in_file": len(raw_rows),
        "records_loaded": len(records),
        "duplicates_skipped": duplicates,
        "fixed_count": len([i for i in issues if i["kind"] == "fixed"]),
        "invalid_count": len([i for i in issues if i["kind"] == "invalid"]),
    }
    return records, issues, info


# showing the general information
def count_issues_by_problem(issues):
    counts = {}
    for issue in issues:
        key = issue["column"] + ": " + issue["problem"]
        counts[key] = counts.get(key, 0) + 1
    return counts


def get_date_range(records, column):
    dates = [r[column] for r in records if r[column] is not None]
    if not dates:
        return None, None
    return min(dates), max(dates)


def format_money(amount):
    if amount is None:
        return "n/a"
    return f"£{amount:,.2f}"


def format_date(d):
    if d is None:
        return "n/a"
    return d.strftime("%d/%m/%Y")


def show_dataset_info(records, issues, info):
    print("HEALTHCARE DATASETS - LOAD SUMMARY")
    print(f"File:              {info['file']}")
    print(f"Encoding used:     {info['encoding']}")
    print(f"Rows in file:      {info['rows_in_file']}")
    print(f"Records loaded:    {info['records_loaded']}")
    print(f"Duplicates skipped:{info['duplicates_skipped']:>4}")
    print(f"Columns:           {len(EXPECTED_COLUMNS)}")

    first, last = get_date_range(records, "Date of Admission")
    if first:
        print(f"Admissions from:   {first.strftime('%d/%m/%Y')} to {last.strftime('%d/%m/%Y')}")

    print("\nData types after cleaning (from the first record):")
    for key, value in records[0].items():
        print(f"  {key:<20} {type(value).__name__}")

    for kind in ["invalid", "fixed"]:
        group = [i for i in issues if i["kind"] == kind]
        print(f"\n{kind.upper()} values ({len(group)}):")
        if not group:
            print("  none")
        counts = count_issues_by_problem(group)
        for problem, count in sorted(counts.items(), key=lambda x: x[1], reverse=True):
            print(f"  {count:>4} x {problem}")

    print("\nFirst 3 records after cleaning:")
    for r in records[:3]:
        print(f"  {r['Patient ID']} | {r['Name']} | {r['Age']} | {r['Medical Condition']} | "
              f"{format_money(r['Billing Amount'])} | {format_date(r['Date of Admission'])}")


if __name__ == "__main__":
    try:
        records, issues, info = load_dataset()
        show_dataset_info(records, issues, info)
    except (FileNotFoundError, ValueError) as error:
        print("Error loading file:", error)
