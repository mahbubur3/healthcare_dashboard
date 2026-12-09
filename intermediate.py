from datetime import date
from analysis import number_stats, get_values, percent
from data_loader import load_dataset, format_money


MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# stay bands in weeks - each one is (label, min days, max days)
STAY_BANDS = [
    ("Up to 1 week", 0, 7),
    ("1-2 weeks", 8, 14),
    ("2-3 weeks", 15, 21),
    ("Over 3 weeks", 22, 10000),
]


# length of stay
def length_of_stay(record):
    admit = record["Date of Admission"]
    discharge = record["Discharge Date"]
    if admit is None or discharge is None:
        return None
    return (discharge - admit).days


def billing_per_day(record):
    stay = record["Length of Stay"]
    bill = record["Billing Amount"]
    if stay is None or bill is None:
        return None
    days = max(stay, 1)
    return round(bill / days, 2)


def get_stay_band(days):
    if days is None:
        return "Unknown"
    for label, low, high in STAY_BANDS:
        if low <= days <= high:
            return label
    return "Unknown"


def add_derived_fields(records):
    for record in records:
        record["Length of Stay"] = length_of_stay(record)
        record["Billing per Day"] = billing_per_day(record)
        record["Stay Band"] = get_stay_band(record["Length of Stay"])
    return records


def stay_stats(records):
    return number_stats(get_values(records, "Length of Stay"))


#grouping
def group_stats(records, group_column, value_column):
    groups = {}
    for record in records:
        value = record[value_column]
        if value is None:
            continue
        key = record[group_column]
        if key not in groups:
            groups[key] = []
        groups[key].append(value)

    result = {}
    for key, values in groups.items():
        stats = number_stats(values)
        stats["total"] = sum(values)
        result[key] = stats
    return result


def sorted_by_mean(group_result):
    items = list(group_result.items())
    items.sort(key=lambda item: item[1]["mean"], reverse=True)
    return items


def two_way_average(records, row_column, col_column, value_column):
    sums = {}
    counts = {}
    rows = []
    cols = []
    for record in records:
        value = record[value_column]
        if value is None:
            continue
        r = record[row_column]
        c = record[col_column]
        if r not in rows:
            rows.append(r)
        if c not in cols:
            cols.append(c)
        sums[(r, c)] = sums.get((r, c), 0) + value
        counts[(r, c)] = counts.get((r, c), 0) + 1

    table = {}
    for r in sorted(rows):
        table[r] = {}
        for c in sorted(cols):
            if (r, c) in counts:
                table[r][c] = sums[(r, c)] / counts[(r, c)]
            else:
                table[r][c] = None
    return table


def find_extremes(table):
    cells = []
    for r in table:
        for c in table[r]:
            if table[r][c] is not None:
                cells.append((r, c, table[r][c]))
    if not cells:
        return None, None
    cells.sort(key=lambda x: x[2])
    return cells[-1], cells[0]


def stay_band_counts(records, column=None):
    if column is None:
        counts = {}
        for label, low, high in STAY_BANDS:
            counts[label] = 0
        for record in records:
            band = record["Stay Band"]
            counts[band] = counts.get(band, 0) + 1
        return counts

    table = {}
    for record in records:
        key = record[column]
        if key not in table:
            table[key] = {label: 0 for label, low, high in STAY_BANDS}
        table[key][record["Stay Band"]] = table[key].get(record["Stay Band"], 0) + 1
    return table


#admissions over time
def admissions_by_year(records):
    counts = {}
    for record in records:
        d = record["Date of Admission"]
        if d is None:
            continue
        counts[d.year] = counts.get(d.year, 0) + 1
    return dict(sorted(counts.items()))


def admissions_by_month(records):
    dates = get_values(records, "Date of Admission")
    if not dates:
        return {}

    counts = {}
    for d in dates:
        key = d.strftime("%Y-%m")
        counts[key] = counts.get(key, 0) + 1

    #gaps filling between first and last month
    first = min(dates)
    last = max(dates)
    timeline = {}
    year, month = first.year, first.month
    while (year, month) <= (last.year, last.month):
        key = f"{year}-{month:02d}"
        timeline[key] = counts.get(key, 0)
        month += 1
        if month > 12:
            month = 1
            year += 1
    return timeline


def months_covered_per_year(records):
    months = {}
    for key in admissions_by_month(records):
        year = int(key[:4])
        months[year] = months.get(year, 0) + 1
    return months


def yearly_monthly_average(records):
    totals = admissions_by_year(records)
    months = months_covered_per_year(records)
    result = []
    for year, total in totals.items():
        m = months[year]
        result.append((year, total, m, round(total / m, 1), m < 12))
    return result


def admissions_by_month_name(records):
    counts = {name: 0 for name in MONTH_NAMES}
    for d in get_values(records, "Date of Admission"):
        counts[MONTH_NAMES[d.month - 1]] += 1
    return counts


def admissions_by_weekday(records):
    counts = {name: 0 for name in WEEKDAY_NAMES}
    for d in get_values(records, "Date of Admission"):
        counts[WEEKDAY_NAMES[d.weekday()]] += 1
    return counts


def yearly_trend_by(records, column):
    table = {}
    for record in records:
        d = record["Date of Admission"]
        if d is None:
            continue
        if d.year not in table:
            table[d.year] = {}
        key = record[column]
        table[d.year][key] = table[d.year].get(key, 0) + 1
    return dict(sorted(table.items()))


# filtering
def filter_by(records, column, value):
    if value is None or value == "All":
        return records
    return [r for r in records if r[column] == value]


def parse_date_input(text):
    text = text.strip()
    if text == "":
        return None
    try:
        day, month, year = text.split("/")
        return date(int(year), int(month), int(day))
    except ValueError:
        raise ValueError(f"'{text}' is not a valid date - please use dd/mm/yyyy")


def filter_by_date_range(records, start=None, end=None):
    if start is not None and end is not None and start > end:
        raise ValueError("The start date must be before the end date")

    result = []
    for record in records:
        d = record["Date of Admission"]
        if d is None:
            continue
        if start is not None and d < start:
            continue
        if end is not None and d > end:
            continue
        result.append(record)
    return result


#printing (console testing)
def print_heading(title):
    print("\n" + title)
    print("-" * len(title))


def print_group(group_result, money=False, unit=""):
    for key, stats in sorted_by_mean(group_result):
        if money:
            avg = format_money(stats["mean"])
            total = format_money(stats["total"])
            print(f"  {key:<14} avg {avg:>11}   total {total:>15}   ({stats['count']})")
        else:
            print(f"  {key:<14} avg {stats['mean']:5.1f}{unit}   median {stats['median']:5.1f}{unit}"
                  f"   ({stats['count']})")


def print_table(table, money=False):
    cols = list(next(iter(table.values())).keys())
    print("  " + " " * 14 + "".join(f"{c:>12}" for c in cols))
    for r, row in table.items():
        line = f"  {r:<14}"
        for c in cols:
            v = row[c]
            if v is None:
                line += f"{'-':>12}"
            elif money:
                line += f"{format_money(v):>12}"
            else:
                line += f"{v:>12.1f}"
        print(line)


def print_summary(records):
    print("=" * 60)
    print(" INTERMEDIATE ANALYSIS")
    print("=" * 60)

    print_heading("Length of stay (days)")
    s = stay_stats(records)
    print(f"  mean {s['mean']:.1f}  median {s['median']}  min {s['min']}  "
          f"max {s['max']}  std dev {s['std_dev']:.1f}")

    print_heading("Stay bands")
    for band, n in stay_band_counts(records).items():
        print(f"  {band:<14} {n:>4}  ({percent(n, len(records))}%)")

    print_heading("Length of stay by medical condition")
    print_group(group_stats(records, "Medical Condition", "Length of Stay"), unit="d")

    print_heading("Length of stay by admission type")
    print_group(group_stats(records, "Admission Type", "Length of Stay"), unit="d")

    print_heading("Average stay - condition x admission type")
    table = two_way_average(records, "Medical Condition", "Admission Type", "Length of Stay")
    print_table(table)
    high, low = find_extremes(table)
    print(f"  longest:  {high[0]} / {high[1]} ({high[2]:.1f} days)")
    print(f"  shortest: {low[0]} / {low[1]} ({low[2]:.1f} days)")

    print_heading("Billing by medical condition")
    print_group(group_stats(records, "Medical Condition", "Billing Amount"), money=True)

    print_heading("Billing by admission type")
    print_group(group_stats(records, "Admission Type", "Billing Amount"), money=True)

    print_heading("Billing per day of stay")
    s = number_stats(get_values(records, "Billing per Day"))
    print(f"  mean {format_money(s['mean'])}  median {format_money(s['median'])}  "
          f"min {format_money(s['min'])}  max {format_money(s['max'])}")
    if s["mean"] > s["median"] * 1.25:
        print("  note: mean is much higher than median - a few very high values skew it")

    print_heading("Billing per day by condition")
    print_group(group_stats(records, "Medical Condition", "Billing per Day"), money=True)

    print_heading("Admissions per year")
    for year, total, months, avg, partial in yearly_monthly_average(records):
        note = "  <- partial year" if partial else ""
        print(f"  {year}  total {total:>3}  over {months:>2} months  = {avg:>4} per month{note}")

    print_heading("Admissions by calendar month (all years added up)")
    print("  " + "  ".join(f"{m} {n}" for m, n in admissions_by_month_name(records).items()))

    print_heading("Admissions by weekday")
    print("  " + "  ".join(f"{d} {n}" for d, n in admissions_by_weekday(records).items()))

    print_heading("Admission type per year")
    for year, row in yearly_trend_by(records, "Admission Type").items():
        print(f"  {year}  " + "  ".join(f"{k} {v}" for k, v in sorted(row.items())))

    print_heading("Filter example: Emergency admissions in 2021")
    subset = filter_by(records, "Admission Type", "Emergency")
    subset = filter_by_date_range(subset, date(2021, 1, 1), date(2021, 12, 31))
    s = stay_stats(subset)
    print(f"  {len(subset)} records, average stay {s['mean']:.1f} days")
    print("=" * 60)


if __name__ == "__main__":
    try:
        records, issues, info = load_dataset()
        add_derived_fields(records)
        print_summary(records)
    except (FileNotFoundError, ValueError) as error:
        print("Error:", error)
