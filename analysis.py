import statistics
from collections import Counter
from data_loader import load_dataset, format_money


AGE_GROUPS = [
    ("Under 18", 0, 17),
    ("18-29", 18, 29),
    ("30-44", 30, 44),
    ("45-59", 45, 59),
    ("60-74", 60, 74),
    ("75+", 75, 200),
]


def get_values(records, column):
    """Returns all the values in one column, leaving out the missing ones (None)."""
    values = []
    for record in records:
        if record[column] is not None:
            values.append(record[column])
    return values


def percent(part, whole):
    if whole == 0:
        return 0.0 
    return round(part / whole * 100, 1)


def number_stats(values):
    """Works out the usual statistics for a list of numbers.
    I made this one function so age and billing don't repeat the same code."""
    if len(values) == 0:
        return None

    stats = {
        "count": len(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
    }
    stats["range"] = stats["max"] - stats["min"]

    # stdev needs at least 2 values or it crashes
    if len(values) >= 2:
        stats["std_dev"] = statistics.stdev(values)
    else:
        stats["std_dev"] = 0.0
    return stats


# record count
def count_records(records):
    return len(records)


def count_complete_records(records):
    """Counts records that have no missing values at all."""
    complete = 0
    for record in records:
        if None not in record.values() and "Unknown" not in record.values():
            complete += 1
    return complete


# age
def age_stats(records):
    ages = get_values(records, "Age")
    stats = number_stats(ages)
    if stats is None:
        return None
    stats["mode"] = statistics.multimode(ages)
    return stats


def get_age_group(age):
    if age is None:
        return "Unknown"
    for label, low, high in AGE_GROUPS:
        if low <= age <= high:
            return label
    return "Unknown"


def age_group_counts(records):
    counts = {}
    for label, low, high in AGE_GROUPS:
        counts[label] = 0

    for record in records:
        group = get_age_group(record["Age"])
        counts[group] = counts.get(group, 0) + 1

    if counts["Under 18"] == 0:
        del counts["Under 18"]
    return counts


# frequency analysis
def frequency(records, column):
    """How many times each value appears in a column, most common first.
    Returns a list of (value, count, percent)."""
    counter = Counter()
    for record in records:
        counter[record[column]] += 1

    total = len(records)
    result = []
    for value, count in counter.most_common():
        result.append((value, count, percent(count, total)))
    return result


def cross_count(records, row_column, col_column):
    """Counts two columns together, e.g. condition vs test result.
    Gives back a nested dictionary like table["Diabetes"]["Normal"] = 30"""
    table = {}
    for record in records:
        row_value = record[row_column]
        col_value = record[col_column]
        if row_value not in table:
            table[row_value] = {}
        table[row_value][col_value] = table[row_value].get(col_value, 0) + 1
    return table


# billing
def billing_stats(records):
    amounts = get_values(records, "Billing Amount")
    stats = number_stats(amounts)
    if stats is None:
        return None
    stats["total"] = sum(amounts)
    stats["missing"] = len(records) - len(amounts)
    return stats


def average_billing_by(records, column):
    """Average bill for each value of a column, e.g. by insurance provider.
    Returns a list of (value, average, number of bills), highest first."""
    groups = {}
    for record in records:
        if record["Billing Amount"] is None:
            continue  # skip the invalid bill
        key = record[column]
        if key not in groups:
            groups[key] = []
        groups[key].append(record["Billing Amount"])

    result = []
    for key, amounts in groups.items():
        result.append((key, statistics.mean(amounts), len(amounts)))

    result.sort(key=lambda x: x[1], reverse=True)
    return result


# test results
def test_result_stats(records):
    """Counts and percentages for Normal / Abnormal / Inconclusive."""
    return frequency(records, "Test Results")


def abnormal_rate_by(records, column):
    """For each value in a column, what % of test results were Abnormal.
    e.g. abnormal_rate_by(records, "Medical Condition")
    Returns a list of (value, abnormal count, total, percent), highest % first."""
    table = cross_count(records, column, "Test Results")
    result = []
    for value, results in table.items():
        total = sum(results.values())
        abnormal = results.get("Abnormal", 0)
        result.append((value, abnormal, total, percent(abnormal, total)))

    result.sort(key=lambda x: x[3], reverse=True)
    return result


# patient search 
def search_patients(records, name="", patient_id="", condition="",
                    min_age=None, max_age=None, test_result=""):
    """Searches the records. Any search box left empty is ignored,
    so you can search by one thing or combine them.
    Name search is partial and not case sensitive ("smi" finds "Smith")."""

    if min_age is not None and max_age is not None and min_age > max_age:
        raise ValueError("Minimum age can't be bigger than maximum age")

    name = name.strip().lower()
    patient_id = patient_id.strip().upper()
    condition = condition.strip().lower()
    test_result = test_result.strip().lower()

    matches = []
    for record in records:
        if name and name not in record["Name"].lower():
            continue
        if patient_id and record["Patient ID"] != patient_id:
            continue
        if condition and record["Medical Condition"].lower() != condition:
            continue
        if test_result and record["Test Results"].lower() != test_result:
            continue
        # for the age checks, a missing age can't match an age search
        if min_age is not None and (record["Age"] is None or record["Age"] < min_age):
            continue
        if max_age is not None and (record["Age"] is None or record["Age"] > max_age):
            continue
        matches.append(record)

    return matches


def parse_age_input(text):
    """Turns what the user typed into an age number.
    Empty box -> None (means 'no limit'). Raises ValueError if it's not valid."""
    text = text.strip()
    if text == "":
        return None
    if not text.isdigit():
        raise ValueError(f"'{text}' is not a valid age - please enter a whole number")
    return int(text)


#printing for console
# the dashboard will replace these later
def print_heading(title):
    print("\n" + title)
    print("-" * len(title))

def print_number_stats(stats, money=False):
    if stats is None:
        print("  no data")
        return
    for key in ["count", "mean", "median", "min", "max", "range", "std_dev", "total"]:
        if key not in stats:
            continue
        value = stats[key]
        if money and key != "count":
            value = format_money(value)
        elif isinstance(value, float):
            value = round(value, 2)
        print(f"  {key:<8} {value}")


def print_frequency(rows):
    for value, count, pct in rows:
        print(f"  {value:<18} {count:>4}  ({pct}%)")


def print_summary(records):
    print("=" * 55)
    print(" CORE ANALYSIS")
    print("=" * 55)
    print(f"Total records:     {count_records(records)}")
    print(f"Complete records:  {count_complete_records(records)}")

    print_heading("Age statistics")
    stats = age_stats(records)
    print_number_stats(stats)
    print(f"  mode     {stats['mode']}")

    print_heading("Patients by age group")
    for group, count in age_group_counts(records).items():
        print(f"  {group:<10} {count:>4}  ({percent(count, len(records))}%)")

    for column in ["Gender", "Medical Condition", "Admission Type",
                   "Blood Type", "Insurance Provider", "Medication"]:
        print_heading(f"Frequency - {column}")
        print_frequency(frequency(records, column))

    print_heading("Billing statistics")
    print_number_stats(billing_stats(records), money=True)
    print(f"  missing  {billing_stats(records)['missing']} (invalid bills left out)")

    print_heading("Average bill by insurance provider")
    for provider, avg, n in average_billing_by(records, "Insurance Provider"):
        print(f"  {provider:<18} {format_money(avg):>12}  ({n} bills)")

    print_heading("Test results")
    print_frequency(test_result_stats(records))

    print_heading("% Abnormal test results by condition")
    for condition, abnormal, total, pct in abnormal_rate_by(records, "Medical Condition"):
        print(f"  {condition:<14} {abnormal:>3} / {total:<3} ({pct}%)")

    print_heading("Search example: name contains 'smith', age 60+")
    results = search_patients(records, name="smith", min_age=60)
    print(f"  {len(results)} match(es)")
    for r in results:
        print(f"  {r['Patient ID']} | {r['Name']} | {r['Age']} | {r['Medical Condition']}")
    print("=" * 55)


if __name__ == "__main__":
    try:
        records, issues, info = load_dataset()
        print_summary(records)
    except (FileNotFoundError, ValueError) as error:
        print("Error:", error)
