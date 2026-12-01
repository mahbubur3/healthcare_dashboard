import csv
import json
import os
import shutil
from datetime import datetime

import charts
from analysis import (count_records, count_complete_records, age_stats, billing_stats, frequency, abnormal_rate_by)
from intermediate import stay_stats, group_stats, yearly_monthly_average
from advanced import (find_outliers, rsi_by, build_quality_report, quality_report_text)
from data_loader import format_date


RECORD_COLUMNS = [
    ("Patient ID", "Patient ID"),
    ("Name", "Name"),
    ("Age", "Age"),
    ("Age Group", "Age Group"),
    ("Gender", "Gender"),
    ("Blood Type", "Blood Type"),
    ("Medical Condition", "Medical Condition"),
    ("Admission Type", "Admission Type"),
    ("Date of Admission", "Date of Admission (dd/mm/yyyy)"),
    ("Discharge Date", "Discharge Date (dd/mm/yyyy)"),
    ("Length of Stay", "Length of Stay (days)"),
    ("Stay Band", "Stay Band"),
    ("Doctor", "Doctor"),
    ("Hospital", "Hospital"),
    ("Room Number", "Room Number"),
    ("Insurance Provider", "Insurance Provider"),
    ("Billing Amount", "Billing Amount (GBP)"),
    ("Billing per Day", "Billing per Day (GBP)"),
    ("Medication", "Medication"),
    ("Test Results", "Test Results"),
    ("Typical Stay", "Typical Stay for Similar Patients (days)"),
    ("Relative Stay Index", "Relative Stay Index"),
    ("RSI Band", "RSI Band"),
]

NAME_COLUMNS = ["Name", "Doctor"]
EXPORT_OPTIONS = {
    "records": "Filtered patient records (CSV)",
    "summary": "Summary statistics (JSON + readable TXT)",
    "outliers": "Billing-per-day outliers (CSV)",
    "quality": "Data quality report (TXT)",
    "charts": "Chart pages (PNG images)",
}

DISCLAIMER = ("This data is synthetic. Results are patterns in this dataset only - "
              "they are not medical advice or medical conclusions.")


#small helpers
def clean_for_file(value):
    if value is None:
        return ""
    if hasattr(value, "strftime"):
        return format_date(value)
    if isinstance(value, float):
        return round(value, 2)
    return value


def round_numbers(data):
    if isinstance(data, dict):
        return {str(k): round_numbers(v) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [round_numbers(v) for v in data]
    if isinstance(data, float):
        return round(data, 2)
    if hasattr(data, "strftime"):
        return format_date(data)
    return data


def make_export_folder(parent_folder):
    if not os.path.isdir(parent_folder):
        raise ValueError(f"The folder does not exist: {parent_folder}")
    name = "export_" + datetime.now().strftime("%Y-%m-%d_%H%M")
    folder = os.path.join(parent_folder, name)
    number = 2
    while os.path.exists(folder):
        folder = os.path.join(parent_folder, f"{name}_{number}")
        number += 1
    os.makedirs(folder)
    return folder


# building the content
def chosen_columns(remove_names):
    if remove_names:
        return [c for c in RECORD_COLUMNS if c[0] not in NAME_COLUMNS]
    return RECORD_COLUMNS

def stats_to_dict(stats):
    return stats if stats is not None else {}

def build_summary(records, outlier_mode):
    outliers_by_mode = {}
    for mode, column in charts.OUTLIER_MODES.items():
        outliers_by_mode[mode] = len(find_outliers(records, "Billing per Day", group_column=column))

    summary = {
        "record counts": {
            "records": count_records(records),
            "complete records": count_complete_records(records),
        },
        "age": stats_to_dict(age_stats(records)),
        "length of stay (days)": stats_to_dict(stay_stats(records)),
        "billing (GBP)": stats_to_dict(billing_stats(records)),
        "patients by condition": {v: c for v, c, p in frequency(records, "Medical Condition")},
        "patients by admission type": {v: c for v, c, p in frequency(records, "Admission Type")},
        "patients by gender": {v: c for v, c, p in frequency(records, "Gender")},
        "test results (%)": {v: p for v, c, p in frequency(records, "Test Results")},
        "abnormal test results by condition (%)": {
            row[0]: row[3] for row in abnormal_rate_by(records, "Medical Condition")},
        "average stay by condition (days)": {
            k: s["mean"] for k, s in group_stats(records, "Medical Condition", "Length of Stay").items()},
        "average bill by condition (GBP)": {
            k: s["mean"] for k, s in group_stats(records, "Medical Condition", "Billing Amount").items()},
        "average bill per day by condition (GBP)": {
            k: s["mean"] for k, s in group_stats(records, "Medical Condition", "Billing per Day").items()},
        "admissions per month by year": {
            str(year): {"total": total, "months of data": months, "per month": avg, "partial year": partial}
            for year, total, months, avg, partial in yearly_monthly_average(records)},
        "% staying longer than typical by age group": {
            row[0]: row[3] for row in rsi_by(records, "Age Group")},
        "billing per day outliers": {
            "comparison used in this export": outlier_mode,
            "count with each comparison": outliers_by_mode,
        },
    }
    return round_numbers(summary)

def summary_to_text(data, indent=0):
    lines = []
    space = "  " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            lines.append("")
            lines.append(f"{space}{key.upper() if indent == 0 else key}")
            lines.extend(summary_to_text(value, indent + 1))
        else:
            if isinstance(value, float):
                value = f"{value:,.2f}"
            elif isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            label = key.replace("_", " ")
            lines.append(f"{space}  {label:<38} {value}")
    return lines


#writing the files
def write_records_csv(records, path, remove_names):
    columns = chosen_columns(remove_names)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([heading for column, heading in columns])
        for record in records:
            writer.writerow([clean_for_file(record.get(column)) for column, heading in columns])
    return len(records)


def write_outliers_csv(records, path, outlier_mode, remove_names):
    found = find_outliers(records, "Billing per Day", group_column=charts.OUTLIER_MODES[outlier_mode])
    headings = ["Patient ID", "Medical Condition", "Admission Type", "Length of Stay (days)",
                "Billing Amount (GBP)", "Billing per Day (GBP)", "High or Low",
                "Compared With", "Group", "Lower Limit (GBP)", "Upper Limit (GBP)"]
    if not remove_names:
        headings.insert(1, "Name")

    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(headings)
        for o in found:
            r = o["record"]
            row = [r["Patient ID"], r["Medical Condition"], r["Admission Type"],
                   r["Length of Stay"], clean_for_file(r["Billing Amount"]),
                   clean_for_file(o["value"]), o["direction"], outlier_mode, o["group"],
                   clean_for_file(o["low_limit"]), clean_for_file(o["high_limit"])]
            if not remove_names:
                row.insert(1, r["Name"])
            writer.writerow(row)
    return len(found)


def write_text(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_info_file(path, details):
    lines = [
        "HEALTHCARE DASHBOARD - EXPORT INFORMATION",
        "=" * 50,
        f"Exported:          {details['time']}",
        f"Source file:       {details['source']}",
        f"Filters used:      {details['filters']}",
        f"Records exported:  {details['count']} of {details['total']}",
        f"Names removed:     {'Yes' if details['remove_names'] else 'NO - contains names'}",
        "",
        DISCLAIMER,
        "",
        "FILES",
    ]
    for file_name, description in details["files"]:
        lines.append(f"  {file_name:<28} {description}")

    lines += [
        "",
        "NOTES",
        "  - Money is in GBP with no currency sign, so spreadsheets treat it as a number.",
        "  - Dates are dd/mm/yyyy. Empty cells mean the value was missing or invalid.",
        "  - Length of Stay = Discharge Date - Date of Admission.",
        "  - Billing per Day = Billing Amount / Length of Stay (same-day stays count as 1 day).",
        "  - Relative Stay Index = Length of Stay / median stay for patients with the same",
        "    condition and admission type. 1.0 = typical, 2.0 = twice as long.",
        "    Below 0.75 = shorter than typical, above 1.25 = longer than typical.",
        "  - Outliers use the IQR rule (below Q1 - 1.5 x IQR or above Q3 + 1.5 x IQR).",
        "    They are flagged for checking and are not necessarily errors.",
    ]
    if details["remove_names"]:
        lines += [
            "  - Patient and doctor names were removed and replaced by the Patient ID.",
            "    This is pseudonymised, not fully anonymous: dates, hospital and age",
            "    together could still identify someone if this were real patient data.",
        ]
    else:
        lines += ["  - WARNING: this export contains names. Do not share it."]
    write_text(path, "\n".join(lines) + "\n")


def export_results(records, all_records, issues, info, parent_folder, options,
                   remove_names=True, filters_text="All records (no filters)", outlier_mode="Same stay length"):
    if not options:
        raise ValueError("Please tick at least one thing to export.")
    unknown = [o for o in options if o not in EXPORT_OPTIONS]
    if unknown:
        raise ValueError(f"Unknown export option: {', '.join(unknown)}")
    if not records:
        raise ValueError("There are no records to export - the filters match nothing.")

    folder = make_export_folder(parent_folder)
    try:
        files = write_export_files(folder, records, all_records, issues, info, options,remove_names, filters_text, outlier_mode)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return folder, files


def write_export_files(folder, records, all_records, issues, info, options, remove_names, filters_text, outlier_mode):
    files = []

    if "records" in options:
        n = write_records_csv(records, os.path.join(folder, "records.csv"), remove_names)
        files.append(("records.csv", f"{n} patient records, one per row"))

    if "summary" in options:
        summary = build_summary(records, outlier_mode)
        with open(os.path.join(folder, "summary.json"), "w", encoding="utf-8") as f:
            json.dump({"export details": {"filters": filters_text, "records": len(records), "note": DISCLAIMER},
                       "results": summary}, f, indent=2, ensure_ascii=False)
        text = ["SUMMARY STATISTICS", "=" * 50, f"Filters: {filters_text}", DISCLAIMER]
        text += summary_to_text(summary)
        write_text(os.path.join(folder, "summary.txt"), "\n".join(text) + "\n")
        files.append(("summary.json", "all statistics, structured (for other programs)"))
        files.append(("summary.txt", "the same statistics, easy to read"))

    if "outliers" in options:
        n = write_outliers_csv(records, os.path.join(folder, "outliers.csv"), outlier_mode, remove_names)
        files.append(("outliers.csv", f"{n} billing-per-day outlier(s) ({outlier_mode.lower()})"))

    if "quality" in options:
        report = build_quality_report(all_records, issues, info)
        write_text(os.path.join(folder, "data_quality.txt"), quality_report_text(report) + "\n")
        files.append(("data_quality.txt", "data quality report for the whole file"))

    if "charts" in options:
        for page in charts.PAGES:
            file_name = "charts_" + page.lower().replace(" ", "_") + ".png"
            charts.save_page(page, records, os.path.join(folder, file_name), subtitle=filters_text)
            files.append((file_name, f"{page} charts for the selection"))

    details = {
        "time": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "source": info.get("file", "unknown"),
        "filters": filters_text,
        "count": len(records),
        "total": len(all_records),
        "remove_names": remove_names,
        "files": [("export_info.txt", "this file")] + files,
    }
    write_info_file(os.path.join(folder, "export_info.txt"), details)
    return details["files"]
