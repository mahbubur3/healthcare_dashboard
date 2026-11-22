from intermediate import filter_by, filter_by_date_range, parse_date_input


FILTER_COLUMNS = {
    "Condition": "Medical Condition",
    "Admission": "Admission Type",
    "Gender": "Gender",
    "Age group": "Age Group",
    "Insurance": "Insurance Provider",
    "Test result": "Test Results",
}

SMALL_SAMPLE = 30
AGE_ORDER = ["Under 18", "18-29", "30-44", "45-59", "60-74", "75+", "Unknown"]


def get_filter_options(records, column):
    values = set(r[column] for r in records if r[column] is not None)
    if column == "Age Group":
        options = [v for v in AGE_ORDER if v in values]
    else:
        options = sorted(values)
    return ["All"] + options


def apply_filters(records, choices, start_text="", end_text=""):
    start = parse_date_input(start_text)
    end = parse_date_input(end_text)

    result = records
    for label, value in choices.items():
        if label not in FILTER_COLUMNS:
            continue
        result = filter_by(result, FILTER_COLUMNS[label], value)

    if start is not None or end is not None:
        result = filter_by_date_range(result, start, end)
    return result


def describe_filters(choices, start_text="", end_text=""):
    """Short text saying which filters are on, e.g.
    'Condition: Asthma | Gender: Female | From 01/01/2021'
    Shown above the charts and (in step 6) at the top of exports,
    so it's always clear what data a chart or file is based on."""
    parts = []
    for label, value in choices.items():
        if value and value != "All":
            parts.append(f"{label}: {value}")
    if start_text.strip():
        parts.append(f"From {start_text.strip()}")
    if end_text.strip():
        parts.append(f"To {end_text.strip()}")
    if not parts:
        return "All records (no filters)"
    return " | ".join(parts)


def sample_warning(filtered_count):
    """Warning message for very small selections (or '' if it's fine)."""
    if filtered_count == 0:
        return "No records match these filters."
    if filtered_count < SMALL_SAMPLE:
        return (f"Only {filtered_count} records - patterns and percentages "
                f"may not be reliable.")
    return ""
