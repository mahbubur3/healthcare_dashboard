import statistics
from analysis import get_values, percent, get_age_group
from data_loader import load_dataset, format_money, EXPECTED_COLUMNS
from intermediate import add_derived_fields

IQR_MULTIPLIER = 1.5
MIN_VALUES_FOR_IQR = 4

def quartiles(values):
    q1, q2, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return q1, q2, q3


def iqr_bounds(values, multiplier=IQR_MULTIPLIER):
    q1, median, q3 = quartiles(values)
    iqr = q3 - q1
    low = q1 - multiplier * iqr
    high = q3 + multiplier * iqr
    return low, high


def find_outliers(records, column, group_column=None, multiplier=IQR_MULTIPLIER):
    groups = {}
    for record in records:
        if record[column] is None:
            continue
        key = record[group_column] if group_column else "All"
        groups.setdefault(key, []).append(record)

    outliers = []
    for key, group in groups.items():
        values = [r[column] for r in group]
        if len(values) < MIN_VALUES_FOR_IQR:
            continue  # not enough data in this group to judge
        low, high = iqr_bounds(values, multiplier)

        for record in group:
            value = record[column]
            if value < low:
                direction = "low"
            elif value > high:
                direction = "high"
            else:
                continue

            limit = high if direction == "high" else low
            outliers.append({
                "record": record,
                "column": column,
                "value": value,
                "group": key,
                "direction": direction,
                "low_limit": low,
                "high_limit": high,
                "distance": abs(value - limit),
                "reason": f"{column} {direction}er than the {key} limit of {limit:,.2f}",
            })

    outliers.sort(key=lambda o: o["distance"], reverse=True)
    return outliers


def outlier_overview(records, columns):
    rows = []
    for column in columns:
        values = get_values(records, column)
        if len(values) < MIN_VALUES_FOR_IQR:
            continue
        low, high = iqr_bounds(values)
        found = find_outliers(records, column)
        rows.append((column, low, high, len(found)))
    return rows


def count_outliers_by(outliers, column):
    counts = {}
    for o in outliers:
        key = o["record"][column]
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda x: x[1], reverse=True))


def column_completeness(records):
    result = []
    total = len(records)
    for column in EXPECTED_COLUMNS:
        filled = 0
        for record in records:
            if record[column] is not None and record[column] != "Unknown":
                filled += 1
        result.append((column, filled, total, percent(filled, total)))
    return result


def repeated_names(records):
    by_name = {}
    for record in records:
        if record["Name"] == "Unknown":
            continue
        by_name.setdefault(record["Name"], []).append(record)

    result = []
    for name, group in by_name.items():
        if len(group) < 2:
            continue
        genders = set(r["Gender"] for r in group)
        blood = set(r["Blood Type"] for r in group)
        if len(genders) == 1 and len(blood) == 1:
            verdict = "possibly the same patient"
        else:
            verdict = "different people (gender/blood type differ)"
        ids = [r["Patient ID"] for r in group]
        result.append((name, ids, verdict))
    return result


def room_clashes(records):
    by_room = {}
    for record in records:
        if record["Room Number"] is None or record["Date of Admission"] is None:
            continue
        key = (record["Hospital"], record["Room Number"])
        by_room.setdefault(key, []).append(record)

    clashes = []
    for (hospital, room), group in by_room.items():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if a["Date of Admission"] <= b["Discharge Date"] and \
                   b["Date of Admission"] <= a["Discharge Date"]:
                    clashes.append((hospital, room, a["Patient ID"], b["Patient ID"]))
    return clashes


def records_with_invalid_values(issues):
    rows = set()
    for issue in issues:
        if issue["kind"] == "invalid":
            rows.add(issue["row"])
    return rows


def count_issues(issues, kind):
    counts = {}
    for issue in issues:
        if issue["kind"] == kind:
            counts[issue["column"]] = counts.get(issue["column"], 0) + 1
    return counts


def build_quality_report(records, issues, info):
    bad_rows = records_with_invalid_values(issues)
    completeness = column_completeness(records)
    overall_complete = statistics.mean([row[3] for row in completeness])

    report = {
        "file": info["file"],
        "rows_in_file": info["rows_in_file"],
        "records_loaded": info["records_loaded"],
        "duplicates_skipped": info["duplicates_skipped"],
        "completeness": completeness,
        "overall_completeness": round(overall_complete, 1),
        "invalid_by_column": count_issues(issues, "invalid"),
        "fixed_by_column": count_issues(issues, "fixed"),
        "records_fully_valid": len(records) - len(bad_rows),
        "percent_fully_valid": percent(len(records) - len(bad_rows), len(records)),
        "repeated_names": repeated_names(records),
        "room_clashes": room_clashes(records),
        "billing_per_day_outliers": len(find_outliers(records, "Billing per Day")),
    }
    return report


def quality_report_text(report):
    lines = []
    lines.append("DATA QUALITY REPORT")
    lines.append("=" * 50)
    lines.append(f"File: {report['file']}")
    lines.append(f"Rows in file: {report['rows_in_file']}   "
                 f"Loaded: {report['records_loaded']}   "
                 f"Duplicates skipped: {report['duplicates_skipped']}")
    lines.append("")
    lines.append(f"Records with no invalid values: {report['records_fully_valid']} "
                 f"({report['percent_fully_valid']}%)")
    lines.append(f"Average column completeness:   {report['overall_completeness']}%")

    lines.append("")
    lines.append("1. COMPLETENESS (usable values per column)")
    for column, filled, total, pct in report["completeness"]:
        flag = "" if pct == 100 else "  <-- check"
        lines.append(f"   {column:<20} {filled:>4}/{total}  {pct:>5}%{flag}")

    lines.append("")
    lines.append("2. VALIDITY (values that couldn't be used)")
    if report["invalid_by_column"]:
        for column, n in report["invalid_by_column"].items():
            lines.append(f"   {column:<20} {n}")
    else:
        lines.append("   none")

    lines.append("")
    lines.append("   Formatting automatically fixed:")
    for column, n in report["fixed_by_column"].items():
        lines.append(f"   {column:<20} {n}")

    lines.append("")
    lines.append("3. UNIQUENESS (names appearing more than once)")
    if report["repeated_names"]:
        for name, ids, verdict in report["repeated_names"]:
            lines.append(f"   {name}: {', '.join(ids)} - {verdict}")
    else:
        lines.append("   none")

    lines.append("")
    lines.append("4. CONSISTENCY")
    lines.append(f"   Same room + hospital at the same time: {len(report['room_clashes'])}")
    for hospital, room, a, b in report["room_clashes"]:
        lines.append(f"     {hospital} room {room}: {a} and {b}")
    lines.append(f"   Unusual billing per day (IQR outliers): {report['billing_per_day_outliers']}")
    lines.append("     (flagged for checking - not necessarily errors)")
    return "\n".join(lines)


MIN_GROUP_SIZE = 5
SHORTER_THAN = 0.75   # 25% or more below typical
LONGER_THAN = 1.25    # 25% or more above typical
RSI_LABELS = ["Shorter than typical", "Typical", "Longer than typical"]


def typical_stays(records, columns):
    groups = {}
    for record in records:
        if record["Length of Stay"] is None:
            continue
        key = tuple(record[c] for c in columns)
        groups.setdefault(key, []).append(record["Length of Stay"])

    result = {}
    for key, stays in groups.items():
        result[key] = (statistics.median(stays), len(stays))
    return result


def rsi_label(rsi):
    if rsi is None:
        return "Unknown"
    if rsi < SHORTER_THAN:
        return RSI_LABELS[0]
    if rsi > LONGER_THAN:
        return RSI_LABELS[2]
    return RSI_LABELS[1]


def add_relative_stay(records):
    detailed = typical_stays(records, ["Medical Condition", "Admission Type"])
    by_condition = typical_stays(records, ["Medical Condition"])

    for record in records:
        stay = record["Length of Stay"]
        key = (record["Medical Condition"], record["Admission Type"])
        typical = None

        if key in detailed and detailed[key][1] >= MIN_GROUP_SIZE:
            typical = detailed[key][0]
        elif (record["Medical Condition"],) in by_condition:
            typical = by_condition[(record["Medical Condition"],)][0]  # fallback

        if stay is None or typical is None or typical == 0:
            rsi = None
        else:
            rsi = round(stay / typical, 2)

        record["Typical Stay"] = typical
        record["Relative Stay Index"] = rsi
        record["RSI Band"] = rsi_label(rsi)
    return records


def rsi_by(records, column):
    groups = {}
    for record in records:
        if record["Relative Stay Index"] is None:
            continue
        groups.setdefault(record[column], []).append(record)

    result = []
    for key, group in groups.items():
        longer = len([r for r in group if r["RSI Band"] == "Longer than typical"])
        avg = statistics.mean([r["Relative Stay Index"] for r in group])
        result.append((key, longer, len(group), percent(longer, len(group)), round(avg, 2)))
    result.sort(key=lambda x: x[3], reverse=True)
    return result


def add_age_group(records):
    for record in records:
        record["Age Group"] = get_age_group(record["Age"])
    return records


def prepare_records(records):
    add_derived_fields(records)
    add_age_group(records)
    add_relative_stay(records)
    return records


# printing [console testing]
def print_summary(records, issues, info):
    print("=" * 60)
    print(" ADVANCED FEATURES")
    print("=" * 60)

    print("\nFEATURE 1 - OUTLIERS (IQR rule, 1.5 x IQR)")
    print("-" * 45)
    for column, low, high, n in outlier_overview(
            records, ["Age", "Billing Amount", "Length of Stay", "Billing per Day"]):
        print(f"  {column:<16} limits {low:>10,.2f} to {high:>10,.2f}   outliers: {n}")

    outliers = find_outliers(records, "Billing per Day")
    print(f"\n  Billing per day - top 5 of {len(outliers)}:")
    for o in outliers[:5]:
        r = o["record"]
        print(f"  {r['Patient ID']}  {format_money(o['value']):>11}/day  "
              f"({r['Length of Stay']} day stay, bill {format_money(r['Billing Amount'])})")

    print("\n  Billing per day outliers by stay band:")
    for band, n in count_outliers_by(outliers, "Stay Band").items():
        print(f"    {band:<14} {n}")

    grouped = find_outliers(records, "Billing per Day", group_column="Medical Condition")
    print(f"\n  Compared within each condition instead: {len(grouped)} outliers")
    for condition, n in count_outliers_by(grouped, "Medical Condition").items():
        print(f"    {condition:<14} {n}")

    by_band = find_outliers(records, "Billing per Day", group_column="Stay Band")
    print(f"\n  Compared within each stay band instead: {len(by_band)} outliers")
    for band, n in count_outliers_by(by_band, "Stay Band").items():
        print(f"    {band:<14} {n}")

    print("\nFEATURE 2 - DATA QUALITY REPORT")
    print("-" * 45)
    print(quality_report_text(build_quality_report(records, issues, info)))

    print("\nFEATURE 3 - RELATIVE STAY INDEX")
    print("-" * 45)
    typical = typical_stays(records, ["Medical Condition", "Admission Type"])
    print("  Typical (median) stay by condition + admission type:")
    for key in sorted(typical):
        median, n = typical[key]
        print(f"    {key[0]:<13} {key[1]:<10} {median:>5.1f} days  ({n} patients)")

    bands = {}
    for r in records:
        bands[r["RSI Band"]] = bands.get(r["RSI Band"], 0) + 1
    print("\n  Patients in each RSI band:")
    for label in RSI_LABELS:
        print(f"    {label:<22} {bands.get(label, 0):>4} ({percent(bands.get(label, 0), len(records))}%)")

    for column in ["Age Group", "Gender", "Insurance Provider"]:
        print(f"\n  % staying longer than typical, by {column}:")
        for key, longer, total, pct, avg in rsi_by(records, column):
            print(f"    {key:<18} {longer:>3}/{total:<3} ({pct:>4}%)   avg RSI {avg}")
    print("=" * 60)


if __name__ == "__main__":
    try:
        records, issues, info = load_dataset()
        prepare_records(records)
        print_summary(records, issues, info)
    except (FileNotFoundError, ValueError) as error:
        print("Error:", error)
