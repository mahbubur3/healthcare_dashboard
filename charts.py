from datetime import timedelta
from matplotlib.ticker import MaxNLocator
from analysis import AGE_GROUPS, frequency, cross_count, percent
from intermediate import (group_stats, two_way_average, admissions_by_month, yearly_monthly_average, admissions_by_month_name,
                          admissions_by_weekday, STAY_BANDS)
from advanced import find_outliers, rsi_by, SHORTER_THAN, LONGER_THAN


# colours
BLUE = "#2a78d6"
ORANGE = "#eb6834"
AQUA = "#1baf7a"
LIGHT_BLUE = "#9ec5f4"
GREY_TEXT = "#52514e"
GRID = "#e5e4e0"

# fixed colours for categories
TEST_RESULT_COLOURS = {"Normal": BLUE, "Abnormal": ORANGE, "Inconclusive": AQUA}
ADMISSION_COLOURS = {"Elective": BLUE, "Emergency": ORANGE, "Urgent": AQUA}

# which outlier comparison to use
OUTLIER_MODES = {
    "Same stay length": "Stay Band",
    "Same condition": "Medical Condition",
    "All patients": None,
}


#helpers
def style_axes(ax, title, xlabel, ylabel, n=None):
    if n is not None:
        title = f"{title}  (n={n})"
    ax.set_title(title, fontsize=10, fontweight="bold", loc="left")
    ax.set_xlabel(xlabel, fontsize=9, color=GREY_TEXT)
    ax.set_ylabel(ylabel, fontsize=9, color=GREY_TEXT)
    ax.tick_params(labelsize=8, colors=GREY_TEXT)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(GRID)
    if whole_numbers_only(xlabel):
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    if whole_numbers_only(ylabel):
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    if "(£)" in xlabel:
        ax.xaxis.set_major_formatter(money_label)
    if "(£)" in ylabel:
        ax.yaxis.set_major_formatter(money_label)


def money_label(value, position=None):
    if abs(value) >= 10000:
        return f"£{value / 1000:.0f}k"
    if abs(value) >= 1000:
        return f"£{value / 1000:.1f}k"
    return f"£{value:.0f}"


def whole_numbers_only(axis_label):
    return axis_label.startswith("Number of") or axis_label == "Admissions"

def no_data(ax, title):
    ax.clear()
    ax.set_title(title, fontsize=10, fontweight="bold", loc="left")
    ax.text(0.5, 0.5, "No records match the current filters",
            ha="center", va="center", fontsize=9, color=GREY_TEXT,
            transform=ax.transAxes)
    ax.set_xticks([])
    ax.set_yticks([])
    for side in ax.spines.values():
        side.set_visible(False)


def label_bars(ax, bars, values, fmt="{:,.0f}", horizontal=False):
    """Writes the value at the end of each bar."""
    for bar, value in zip(bars, values):
        if horizontal:
            ax.text(bar.get_width(), bar.get_y() + bar.get_height() / 2,
                    " " + fmt.format(value), va="center", fontsize=8, color=GREY_TEXT)
        else:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                    fmt.format(value), ha="center", va="bottom", fontsize=8, color=GREY_TEXT)


def values_of(records, column):
    return [r[column] for r in records if r[column] is not None]


def moving_average(values, window=3):
    result = []
    for i in range(len(values)):
        start = max(0, i - window + 1)
        part = values[start:i + 1]
        result.append(sum(part) / len(part))
    return result


# overview charts
def chart_conditions(ax, records):
    title = "Patients by medical condition"
    if not records:
        return no_data(ax, title)
    rows = frequency(records, "Medical Condition")
    rows.reverse()
    names = [r[0] for r in rows]
    counts = [r[1] for r in rows]
    bars = ax.barh(names, counts, color=BLUE, height=0.6)
    label_bars(ax, bars, counts, horizontal=True)
    style_axes(ax, title, "Number of patients", "", len(records))
    ax.grid(axis="y", visible=False)


def chart_age_groups(ax, records):
    title = "Patients by age group"
    ages = values_of(records, "Age")
    if not ages:
        return no_data(ax, title)
    labels = [g[0] for g in AGE_GROUPS]
    counts = [0] * len(labels)
    for r in records:
        if r["Age Group"] in labels:
            counts[labels.index(r["Age Group"])] += 1
    # leave out "Under 18" if nobody is in it
    if counts[0] == 0:
        labels, counts = labels[1:], counts[1:]
    bars = ax.bar(labels, counts, color=BLUE, width=0.6)
    label_bars(ax, bars, counts)
    ax.set_ylim(0, max(counts) * 1.15)
    style_axes(ax, title, "Age group (years)", "Number of patients", len(ages))
    ax.grid(axis="x", visible=False)


def chart_test_results(ax, records):
    title = "Test results by condition (%)"
    if not records:
        return no_data(ax, title)
    table = cross_count(records, "Medical Condition", "Test Results")
    conditions = sorted(table.keys(), reverse=True)

    left = [0] * len(conditions)
    for result, colour in TEST_RESULT_COLOURS.items():
        pcts = []
        for c in conditions:
            total = sum(table[c].values())
            pcts.append(percent(table[c].get(result, 0), total))
        bars = ax.barh(conditions, pcts, left=left, color=colour, label=result,
                       height=0.6, edgecolor="white", linewidth=1.5)
        for bar, p in zip(bars, pcts):
            if p >= 12:
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_y() + bar.get_height() / 2,
                        f"{p:.0f}%", ha="center", va="center", fontsize=7, color="white")
        left = [a + b for a, b in zip(left, pcts)]

    ax.set_xlim(0, 100)
    style_axes(ax, title, "% of patients with that condition", "", len(records))
    ax.legend(fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=3, frameon=False)
    ax.grid(axis="y", visible=False)


def chart_admission_types(ax, records):
    title = "Admissions by type"
    if not records:
        return no_data(ax, title)
    rows = frequency(records, "Admission Type")
    rows.sort(key=lambda r: r[0])
    names = [r[0] for r in rows]
    counts = [r[1] for r in rows]
    colours = [ADMISSION_COLOURS.get(n, BLUE) for n in names]
    bars = ax.bar(names, counts, color=colours, width=0.5)
    label_bars(ax, bars, counts)
    ax.set_ylim(0, max(counts) * 1.15)
    style_axes(ax, title, "Admission type", "Number of patients", len(records))
    ax.grid(axis="x", visible=False)


# lenngth of stay charts
def chart_stay_histogram(ax, records):
    title = "Length of stay"
    stays = values_of(records, "Length of Stay")
    if not stays:
        return no_data(ax, title)
    bins = list(range(0, max(stays) + 3, 2))
    ax.hist(stays, bins=bins, color=BLUE, edgecolor="white", linewidth=1)
    average = sum(stays) / len(stays)
    ax.axvline(average, color=ORANGE, linewidth=2, linestyle="--",
               label=f"Average {average:.1f} days")
    ax.set_ylim(0, ax.get_ylim()[1] * 1.15)
    ax.legend(fontsize=7, frameon=False, loc="upper right")
    style_axes(ax, title, "Days in hospital", "Number of patients", len(stays))
    ax.grid(axis="x", visible=False)


def chart_stay_by_condition(ax, records):
    title = "Average stay by condition and admission type"
    if not values_of(records, "Length of Stay"):
        return no_data(ax, title)
    table = two_way_average(records, "Medical Condition", "Admission Type", "Length of Stay")
    conditions = list(table.keys())
    types = [t for t in ADMISSION_COLOURS if any(t in table[c] for c in conditions)]
    width = 0.8 / len(types)

    for i, t in enumerate(types):
        positions = [x + (i - (len(types) - 1) / 2) * width for x in range(len(conditions))]
        heights = []
        for c in conditions:
            value = table[c].get(t)
            heights.append(value if value is not None else 0)
        ax.bar(positions, heights, width=width * 0.92, color=ADMISSION_COLOURS[t], label=t)

    ax.set_xticks(range(len(conditions)), conditions, rotation=20, ha="right")
    style_axes(ax, title, "", "Average days in hospital", len(values_of(records, "Length of Stay")))
    ax.legend(fontsize=7, frameon=False, ncol=3, loc="upper right")
    ax.set_ylim(0, ax.get_ylim()[1] * 1.15)  # room for the legend
    ax.grid(axis="x", visible=False)


def chart_rsi_histogram(ax, records):
    title = "Relative Stay Index (stay vs similar patients)"
    rsi = values_of(records, "Relative Stay Index")
    if not rsi:
        return no_data(ax, title)
    top = max(rsi) + 0.1
    bins = [i / 10 for i in range(0, int(top * 10) + 2)]
    ax.hist(rsi, bins=bins, color=BLUE, edgecolor="white", linewidth=1)
    for line in [SHORTER_THAN, LONGER_THAN]:
        ax.axvline(line, color=GREY_TEXT, linewidth=1.2, linestyle="--")
    ax.axvspan(SHORTER_THAN, LONGER_THAN, color=LIGHT_BLUE, alpha=0.25,
               label=f"Typical ({SHORTER_THAN} to {LONGER_THAN})")
    ax.set_ylim(0, ax.get_ylim()[1] * 1.15)
    ax.legend(fontsize=7, frameon=False, loc="upper right")
    style_axes(ax, title, "RSI (1.0 = typical, 2.0 = twice as long)", "Number of patients", len(rsi))
    ax.grid(axis="x", visible=False)


def chart_longer_by_age(ax, records):
    title = "% staying longer than typical, by age group"
    rows = rsi_by(records, "Age Group") if records else []
    if not rows:
        return no_data(ax, title)
    order = [g[0] for g in AGE_GROUPS]
    rows.sort(key=lambda r: order.index(r[0]) if r[0] in order else 99)
    labels = [r[0] for r in rows]
    pcts = [r[3] for r in rows]
    bars = ax.bar(labels, pcts, color=BLUE, width=0.6)
    for bar, r in zip(bars, rows):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                f"{r[3]:.0f}%\n({r[1]}/{r[2]})", ha="center", va="bottom", fontsize=7, color=GREY_TEXT)
    ax.set_ylim(0, max(max(pcts) * 1.3, 10))
    style_axes(ax, title, "Age group (years)", "% of patients",
               sum(r[2] for r in rows))
    ax.grid(axis="x", visible=False)


# BILLING CHARTS
def chart_bill_by_condition(ax, records):
    title = "Average bill by condition"
    if not values_of(records, "Billing Amount"):
        return no_data(ax, title)
    groups = group_stats(records, "Medical Condition", "Billing Amount")
    items = sorted(groups.items(), key=lambda x: x[1]["mean"])
    names = [i[0] for i in items]
    means = [i[1]["mean"] for i in items]
    bars = ax.barh(names, means, color=BLUE, height=0.6)
    label_bars(ax, bars, means, fmt="£{:,.0f}", horizontal=True)
    ax.set_xlim(0, max(means) * 1.25)
    style_axes(ax, title, "Average bill (£)", "", len(values_of(records, "Billing Amount")))
    ax.grid(axis="y", visible=False)


def chart_bill_by_admission(ax, records):
    title = "Average bill by admission type"
    if not values_of(records, "Billing Amount"):
        return no_data(ax, title)
    groups = group_stats(records, "Admission Type", "Billing Amount")
    names = sorted(groups.keys())
    means = [groups[n]["mean"] for n in names]
    colours = [ADMISSION_COLOURS.get(n, BLUE) for n in names]
    bars = ax.bar(names, means, color=colours, width=0.5)
    label_bars(ax, bars, means, fmt="£{:,.0f}")
    ax.set_ylim(0, max(means) * 1.15)
    style_axes(ax, title, "Admission type", "Average bill (£)",
               len(values_of(records, "Billing Amount")))
    ax.grid(axis="x", visible=False)


def chart_bill_per_day_boxplot(ax, records):
    title = "Billing per day by length of stay"
    labels = []
    data = []
    for label, low, high in STAY_BANDS:
        values = [r["Billing per Day"] for r in records
                  if r["Stay Band"] == label and r["Billing per Day"] is not None]
        if values:
            labels.append(label)
            data.append(values)
    if not data:
        return no_data(ax, title)
    box = ax.boxplot(data, patch_artist=True, widths=0.5,
                     medianprops={"color": ORANGE, "linewidth": 2},
                     flierprops={"marker": "o", "markersize": 4,
                                 "markerfacecolor": ORANGE, "markeredgecolor": "white"})
    for patch in box["boxes"]:
        patch.set_facecolor(LIGHT_BLUE)
        patch.set_edgecolor(BLUE)
    ax.set_xticks(range(1, len(labels) + 1), labels)
    style_axes(ax, title, "Length of stay", "Billing per day (£)", sum(len(d) for d in data))
    ax.grid(axis="x", visible=False)


def chart_outlier_scatter(ax, records, mode="Same stay length"):
    title = f"Billing per day outliers - compared with: {mode.lower()}"
    points = [r for r in records if r["Length of Stay"] is not None and r["Billing per Day"] is not None]
    if not points:
        return no_data(ax, title)
    outliers = find_outliers(points, "Billing per Day", group_column=OUTLIER_MODES[mode])
    outlier_ids = set(o["record"]["Patient ID"] for o in outliers)

    normal = [r for r in points if r["Patient ID"] not in outlier_ids]
    unusual = [r for r in points if r["Patient ID"] in outlier_ids]
    ax.scatter([r["Length of Stay"] for r in normal], [r["Billing per Day"] for r in normal],
               s=14, color=BLUE, alpha=0.45, label="Normal", edgecolors="none")
    ax.scatter([r["Length of Stay"] for r in unusual], [r["Billing per Day"] for r in unusual],
               s=36, color=ORANGE, label=f"Outlier ({len(unusual)})",
               edgecolors="white", linewidths=1)
    style_axes(ax, title, "Length of stay (days)", "Billing per day (£)", len(points))
    ax.legend(fontsize=7, frameon=False, loc="upper right")


# admissions over the time charts
def partial_months(records):
    dates = values_of(records, "Date of Admission")
    if not dates:
        return False, False
    first = min(dates)
    last = max(dates)
    next_day = last + timedelta(days=1)
    first_partial = first.day != 1
    last_partial = next_day.month == last.month
    return first_partial, last_partial


def chart_monthly_admissions(ax, records):
    title = "Admissions per month"
    timeline = admissions_by_month(records)
    if not timeline:
        return no_data(ax, title)
    months = list(timeline.keys())
    counts = list(timeline.values())
    x = list(range(len(months)))
    ax.plot(x, counts, color=LIGHT_BLUE, linewidth=1.5, label="Monthly count")
    if len(counts) >= 3:
        ax.plot(x, moving_average(counts, 3), color=BLUE, linewidth=2,
                label="3-month average")

    first_partial, last_partial = partial_months(records)
    partial_x = []
    if first_partial:
        partial_x.append(0)
    if last_partial and len(x) > 1:
        partial_x.append(x[-1])
    if partial_x:
        ax.scatter(partial_x, [counts[i] for i in partial_x], s=50, facecolors="white",
                   edgecolors=ORANGE, linewidths=2, zorder=3, label="Partial month")

    # one tick every 6 months or labels overlap
    step = 6 if len(months) > 12 else 1
    ticks = x[::step]
    names = []
    for m in months[::step]:
        year, month = m.split("-")
        names.append(f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][int(month)-1]} {year[2:]}")
    ax.set_xticks(ticks, names, rotation=45, ha="right")
    ax.set_ylim(0, max(counts) * 1.25)
    style_axes(ax, title, "", "Admissions", sum(counts))
    ax.legend(fontsize=7, frameon=False, loc="upper left", ncol=3)


def chart_yearly_admissions(ax, records):
    title = "Average admissions per month, by year"
    rows = yearly_monthly_average(records)
    if not rows:
        return no_data(ax, title)
    years = [str(r[0]) for r in rows]
    averages = [r[3] for r in rows]
    bars = ax.bar(years, averages, color=BLUE, width=0.6)
    for bar, r in zip(bars, rows):
        if r[4]:
            bar.set_facecolor(LIGHT_BLUE)
            bar.set_hatch("///")
            bar.set_edgecolor(BLUE)
        note = f"\n{r[2]} months" if r[4] else ""
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), f"{r[3]}{note}",
                ha="center", va="bottom", fontsize=7, color=GREY_TEXT)
    ax.set_ylim(0, max(averages) * 1.35)
    style_axes(ax, title, "Year (hatched = partial year)", "Admissions per month",
               sum(r[1] for r in rows))
    ax.grid(axis="x", visible=False)


def chart_calendar_months(ax, records):
    title = "Admissions by month of the year (all years)"
    counts = admissions_by_month_name(records)
    if sum(counts.values()) == 0:
        return no_data(ax, title)
    ax.bar(list(counts.keys()), list(counts.values()), color=BLUE, width=0.6)
    style_axes(ax, title, "Month", "Admissions", sum(counts.values()))
    ax.grid(axis="x", visible=False)


def chart_weekdays(ax, records):
    title = "Admissions by day of the week"
    counts = admissions_by_weekday(records)
    if sum(counts.values()) == 0:
        return no_data(ax, title)
    bars = ax.bar(list(counts.keys()), list(counts.values()), color=BLUE, width=0.6)
    label_bars(ax, bars, list(counts.values()))
    ax.set_ylim(0, max(counts.values()) * 1.15)
    style_axes(ax, title, "Day", "Admissions", sum(counts.values()))
    ax.grid(axis="x", visible=False)


# PAGES
PAGES = {
    "Overview": [chart_conditions, chart_age_groups, chart_test_results, chart_admission_types],
    "Length of Stay": [chart_stay_histogram, chart_stay_by_condition,
                       chart_rsi_histogram, chart_longer_by_age],
    "Billing": [chart_bill_by_condition, chart_bill_by_admission,
                chart_bill_per_day_boxplot, chart_outlier_scatter],
    "Admissions": [chart_monthly_admissions, chart_yearly_admissions,
                   chart_calendar_months, chart_weekdays],
}


def draw_page(fig, page_name, records, outlier_mode="Same stay length", subtitle=""):
    fig.clear()
    axes = fig.subplots(2, 2)
    for ax, chart_function in zip(axes.flat, PAGES[page_name]):
        if chart_function is chart_outlier_scatter:
            chart_function(ax, records, outlier_mode)
        else:
            chart_function(ax, records)
    if subtitle:
        fig.suptitle(subtitle, fontsize=9, color=GREY_TEXT, x=0.01, ha="left")
    return axes


def save_page(page_name, records, file_path, subtitle=""):
    from matplotlib.figure import Figure
    fig = Figure(figsize=(12, 8), layout="constrained")
    draw_page(fig, page_name, records, subtitle=subtitle)
    fig.savefig(file_path, dpi=110)
    return file_path
