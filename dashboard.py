import csv
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
import charts
import exporter
import filters
from data_loader import load_dataset, DEFAULT_FILE, format_money, format_date
from analysis import (age_stats, billing_stats, frequency, search_patients, parse_age_input, percent)
from intermediate import stay_stats
from advanced import (prepare_records, build_quality_report, quality_report_text, find_outliers)


APP_TITLE = "Healthcare Data Dashboard - CPS4003"
WARNING_COLOUR = "#b54708"

SEARCH_COLUMNS = [
    ("Patient ID", 75), ("Name", 150), ("Age", 45), ("Gender", 65),
    ("Medical Condition", 110), ("Admission Type", 95), ("Date of Admission", 105),
    ("Length of Stay", 90), ("Billing Amount", 100), ("Test Results", 95),
]

OUTLIER_COLUMNS = [
    ("Patient ID", 75), ("Medical Condition", 110), ("Length of Stay", 90),
    ("Billing Amount", 100), ("Billing per Day", 100), ("Limit", 90), ("Compared with", 120),
]


#  small helpers (no tkinter, so they can be tested) 
def display_value(column, value):
    """Turns a record value into text for the tables."""
    if value is None:
        return "n/a"
    if column in ["Billing Amount", "Billing per Day", "Limit"]:
        return format_money(value)
    if column in ["Date of Admission", "Discharge Date"]:
        return format_date(value)
    return str(value)


def build_summary_text(all_records, filtered):
    lines = ["NOTE: synthetic data. Results are patterns in this",
             "dataset, not medical conclusions.", ""]
    lines.append(f"Showing {len(filtered)} of {len(all_records)} records")
    if not filtered:
        lines.append("")
        lines.append("No records match the current filters.")
        return "\n".join(lines)

    age = age_stats(filtered)
    lines += ["", "AGE"]
    if age:
        lines.append(f"  Average   {age['mean']:.1f}")
        lines.append(f"  Median    {age['median']}")
        lines.append(f"  Range     {age['min']} - {age['max']}")

    bill = billing_stats(filtered)
    lines += ["", "BILLING"]
    if bill:
        lines.append(f"  Total     {format_money(bill['total'])}")
        lines.append(f"  Average   {format_money(bill['mean'])}")
        lines.append(f"  Median    {format_money(bill['median'])}")
        if bill["missing"]:
            lines.append(f"  ({bill['missing']} invalid bill left out)")

    stay = stay_stats(filtered)
    lines += ["", "LENGTH OF STAY"]
    if stay:
        lines.append(f"  Average   {stay['mean']:.1f} days")
        lines.append(f"  Median    {stay['median']} days")
        lines.append(f"  Range     {stay['min']} - {stay['max']} days")

    lines += ["", "MOST COMMON"]
    for label, column in [("Condition", "Medical Condition"), ("Admission", "Admission Type"),
                          ("Insurer", "Insurance Provider"), ("Medication", "Medication")]:
        value, count, pct = frequency(filtered, column)[0]
        lines.append(f"  {label:<10}{value} ({pct}%)")

    lines += ["", "TEST RESULTS"]
    for value, count, pct in frequency(filtered, "Test Results"):
        lines.append(f"  {value:<14}{count:>4} ({pct}%)")

    longer = len([r for r in filtered if r["RSI Band"] == "Longer than typical"])
    lines += ["", "STAYED LONGER THAN TYPICAL",
              f"  {longer} patients ({percent(longer, len(filtered))}%)"]
    return "\n".join(lines)


def sort_records(records, column, reverse=False):
    has_value = [r for r in records if r[column] is not None]
    missing = [r for r in records if r[column] is None]
    has_value.sort(key=lambda r: r[column], reverse=reverse)
    return has_value + missing


def patient_details_text(record):
    lines = []
    for column, value in record.items():
        lines.append(f"{column}: {display_value(column, value)}")
    return "\n".join(lines)


#the dashboard window
class HealthcareDashboard:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1360x880")
        self.root.minsize(1000, 680)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        #datas
        self.all_records = []
        self.filtered = []
        self.issues = []
        self.info = {}
        self.search_results = []
        self.sort_column = None
        self.sort_reverse = False

        self.filter_vars = {}
        self.filter_boxes = {}
        self.start_var = tk.StringVar()
        self.end_var = tk.StringVar()
        self.status_var = tk.StringVar(value="No file loaded")
        self.warning_var = tk.StringVar()
        self.outlier_mode = tk.StringVar(value="Same stay length")
        self.figures = {}   # page name -> (figure, canvas)

        # build the window (status bar before the tabs so it stays at the bottom)
        self.build_menu()
        self.build_filter_bar()
        self.build_status_bar()
        self.build_tabs()

        self.load_file(DEFAULT_FILE, first_time=True)

    # preparing the window
    def build_menu(self):
        menu_bar = tk.Menu(self.root)
        file_menu = tk.Menu(menu_bar, tearoff=0)
        file_menu.add_command(label="Open CSV...", command=self.open_file)
        file_menu.add_command(label="Export results...", command=self.open_export_dialog)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.close)
        menu_bar.add_cascade(label="File", menu=file_menu)

        help_menu = tk.Menu(menu_bar, tearoff=0)
        help_menu.add_command(label="About", command=self.show_about)
        menu_bar.add_cascade(label="Help", menu=help_menu)
        self.root.config(menu=menu_bar)

    def build_filter_bar(self):
        bar = ttk.LabelFrame(self.root, text="Filters (charts and tables update automatically)", padding=6)
        bar.pack(fill="x", padx=8, pady=(6, 2))

        column = 0
        for label in filters.FILTER_COLUMNS:
            ttk.Label(bar, text=label).grid(row=0, column=column, sticky="w", padx=3)
            var = tk.StringVar(value="All")
            box = ttk.Combobox(bar, textvariable=var, state="readonly", width=15)
            box.grid(row=1, column=column, padx=3)
            box.bind("<<ComboboxSelected>>", lambda event: self.apply_filters())
            self.filter_vars[label] = var
            self.filter_boxes[label] = box
            column += 1

        ttk.Label(bar, text="From (dd/mm/yyyy)").grid(row=0, column=column, sticky="w", padx=3)
        start = ttk.Entry(bar, textvariable=self.start_var, width=12)
        start.grid(row=1, column=column, padx=3)
        start.bind("<Return>", lambda event: self.apply_filters())

        ttk.Label(bar, text="To (dd/mm/yyyy)").grid(row=0, column=column + 1, sticky="w", padx=3)
        end = ttk.Entry(bar, textvariable=self.end_var, width=12)
        end.grid(row=1, column=column + 1, padx=3)
        end.bind("<Return>", lambda event: self.apply_filters())

        ttk.Button(bar, text="Apply", command=self.apply_filters).grid(
            row=1, column=column + 2, padx=(10, 3))
        ttk.Button(bar, text="Reset", command=self.reset_filters).grid(
            row=1, column=column + 3, padx=3)
        ttk.Button(bar, text="Export...", command=self.open_export_dialog).grid(
            row=1, column=column + 4, padx=(10, 3))

    def build_status_bar(self):
        bar = ttk.Frame(self.root, relief="sunken", padding=(6, 2))
        bar.pack(side="bottom", fill="x")
        ttk.Label(bar, textvariable=self.status_var).pack(side="left")
        tk.Label(bar, textvariable=self.warning_var, fg=WARNING_COLOUR).pack(side="right")

    def build_tabs(self):
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=8, pady=4)

        overview = ttk.Frame(self.tabs)
        self.tabs.add(overview, text="Overview")
        self.summary_box = ScrolledText(overview, width=40, font=("Courier", 9), wrap="word")
        self.summary_box.pack(side="left", fill="y", padx=(0, 6))
        chart_frame = ttk.Frame(overview)
        chart_frame.pack(side="left", fill="both", expand=True)
        self.make_chart_area(chart_frame, "Overview")

        for page in ["Length of Stay", "Billing", "Admissions"]:
            frame = ttk.Frame(self.tabs)
            self.tabs.add(frame, text=page)
            if page == "Billing":
                self.make_outlier_choice(frame).pack(fill="x", pady=(4, 0))
            self.make_chart_area(frame, page)

        self.build_search_tab()
        self.build_quality_tab()

    def make_chart_area(self, parent, page):
        fig = Figure(figsize=(10, 7), layout="constrained")
        canvas = FigureCanvasTkAgg(fig, master=parent)
        toolbar = NavigationToolbar2Tk(canvas, parent, pack_toolbar=False)
        toolbar.update()
        toolbar.pack(side="bottom", fill="x")
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figures[page] = (fig, canvas)

    def make_outlier_choice(self, parent):
        frame = ttk.Frame(parent)
        ttk.Label(frame, text="Find billing-per-day outliers by comparing with:").pack(side="left")
        for mode in charts.OUTLIER_MODES:
            ttk.Radiobutton(frame, text=mode, value=mode, variable=self.outlier_mode,
                            command=self.outlier_mode_changed).pack(side="left", padx=6)
        return frame

    def make_table(self, parent, columns, height=20):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        names = [c[0] for c in columns]
        tree = ttk.Treeview(frame, columns=names, show="headings", height=height)
        for name, width in columns:
            tree.heading(name, text=name)
            tree.column(name, width=width, anchor="w")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return tree

    def build_search_tab(self):
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text="Patient Search")
        form = ttk.LabelFrame(tab, text="Search (within the current filters)", padding=6)
        form.pack(fill="x")
        self.search_vars = {}
        fields = [("Name contains", 20), ("Patient ID", 10), ("Min age", 6), ("Max age", 6)]
        for i, (label, width) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=0, column=i, sticky="w", padx=3)
            var = tk.StringVar()
            entry = ttk.Entry(form, textvariable=var, width=width)
            entry.grid(row=1, column=i, padx=3)
            entry.bind("<Return>", lambda event: self.run_search())
            self.search_vars[label] = var

        ttk.Button(form, text="Search", command=self.run_search).grid(row=1, column=4, padx=(10, 3))
        ttk.Button(form, text="Clear", command=self.clear_search).grid(row=1, column=5, padx=3)
        self.search_count = tk.StringVar(value="Enter something to search for, or just press Search")
        ttk.Label(tab, textvariable=self.search_count).pack(anchor="w", pady=4)

        self.search_tree = self.make_table(tab, SEARCH_COLUMNS)
        for name, width in SEARCH_COLUMNS:
            self.search_tree.heading(name, command=lambda c=name: self.sort_results(c))
        self.search_tree.bind("<Double-1>", self.show_patient)
        ttk.Label(tab, text="Click a column heading to sort. Double-click a row for full details."
                  ).pack(anchor="w", pady=(4, 0))

    def build_quality_tab(self):
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text="Data Quality")
        left = ttk.Frame(tab)
        left.pack(side="left", fill="y")
        ttk.Label(left, text="Data quality report (whole file)").pack(anchor="w")
        self.quality_box = ScrolledText(left, width=62, font=("Courier", 9))
        self.quality_box.pack(fill="y", expand=True)
        right = ttk.Frame(tab, padding=(10, 0, 0, 0))
        right.pack(side="left", fill="both", expand=True)
        self.make_outlier_choice(right).pack(fill="x")
        self.outlier_count = tk.StringVar()
        ttk.Label(right, textvariable=self.outlier_count).pack(anchor="w", pady=4)
        self.outlier_tree = self.make_table(right, OUTLIER_COLUMNS)
        ttk.Label(right, text="Outliers are flagged for checking - they are not deleted "
                              "and are not necessarily errors.").pack(anchor="w", pady=(4, 0))

    #  loading the data 
    def load_file(self, path, first_time=False):
        try:
            records, issues, info = load_dataset(path)
        except FileNotFoundError as error:
            messagebox.showerror("File not found", f"{error}\n\nPlease choose the CSV file.")
            if first_time:
                self.open_file()
            return
        except (ValueError, csv.Error, OSError) as error:
            # ValueError = my own checks (empty file, missing columns...)
            # csv.Error = badly broken CSV, OSError = e.g. no permission
            messagebox.showerror("Could not load file", str(error))
            return

        prepare_records(records)
        self.all_records = records
        self.issues = issues
        self.info = info
        self.update_filter_options()
        self.show_quality_report()
        self.reset_filters()

        if info["invalid_count"] > 0:
            messagebox.showinfo("File loaded",
                                f"Loaded {info['records_loaded']} records.\n"
                                f"{info['invalid_count']} invalid value(s) were found - "
                                f"see the Data Quality tab.")

    def open_file(self):
        path = filedialog.askopenfilename(title="Choose the healthcare CSV file",
                                          filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
        if path:
            self.load_file(path)

    def update_filter_options(self):
        for label, column in filters.FILTER_COLUMNS.items():
            self.filter_boxes[label]["values"] = filters.get_filter_options(self.all_records, column)

    #  filtering 
    def current_choices(self):
        return {label: var.get() for label, var in self.filter_vars.items()}

    def apply_filters(self):
        try:
            self.filtered = filters.apply_filters(self.all_records, self.current_choices(),
                                                  self.start_var.get(), self.end_var.get())
        except ValueError as error:
            messagebox.showerror("Invalid filter", str(error))
            return
        self.refresh_everything()

    def reset_filters(self):
        for var in self.filter_vars.values():
            var.set("All")
        self.start_var.set("")
        self.end_var.set("")
        self.apply_filters()

    def describe_current_filters(self):
        return filters.describe_filters(self.current_choices(), self.start_var.get(),
                                        self.end_var.get())

    #  updating what in the screen
    def refresh_everything(self):
        description = self.describe_current_filters()
        self.status_var.set(f"Showing {len(self.filtered)} of {len(self.all_records)} records"
                            f"   |   {description}")
        self.warning_var.set(filters.sample_warning(len(self.filtered)))
        self.set_text(self.summary_box, build_summary_text(self.all_records, self.filtered))
        self.redraw_charts()
        self.show_outliers()
        self.run_search(quiet=True)

    def redraw_charts(self):
        description = self.describe_current_filters()
        for page, (fig, canvas) in self.figures.items():
            charts.draw_page(fig, page, self.filtered, self.outlier_mode.get(), description)
            canvas.draw_idle()

    def outlier_mode_changed(self):
        fig, canvas = self.figures["Billing"]
        charts.draw_page(fig, "Billing", self.filtered, self.outlier_mode.get(), self.describe_current_filters())
        canvas.draw_idle()
        self.show_outliers()

    def set_text(self, box, text):
        box.config(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", text)
        box.config(state="disabled")   # read only

    def fill_table(self, tree, rows):
        tree.delete(*tree.get_children())
        for row in rows:
            tree.insert("", "end", values=row)

    def show_quality_report(self):
        report = build_quality_report(self.all_records, self.issues, self.info)
        self.set_text(self.quality_box, quality_report_text(report))

    def show_outliers(self):
        mode = self.outlier_mode.get()
        found = find_outliers(self.filtered, "Billing per Day",
                              group_column=charts.OUTLIER_MODES[mode])
        rows = []
        for o in found:
            r = o["record"]
            limit = o["high_limit"] if o["direction"] == "high" else o["low_limit"]
            rows.append((r["Patient ID"], r["Medical Condition"], r["Length of Stay"],
                         display_value("Billing Amount", r["Billing Amount"]),
                         display_value("Billing per Day", o["value"]),
                         display_value("Limit", limit), o["group"]))
        self.fill_table(self.outlier_tree, rows)
        self.outlier_count.set(f"{len(found)} outlier(s) in the current selection "
                               f"(compared with: {mode.lower()}), most unusual first")

    #  search the patient
    def run_search(self, quiet=False):
        """quiet=True is used when the filters change - it re-runs the last
        search without showing error pop-ups."""
        try:
            min_age = parse_age_input(self.search_vars["Min age"].get())
            max_age = parse_age_input(self.search_vars["Max age"].get())
            results = search_patients(self.filtered,
                                      name=self.search_vars["Name contains"].get(),
                                      patient_id=self.search_vars["Patient ID"].get(),
                                      min_age=min_age, max_age=max_age)
        except ValueError as error:
            if not quiet:
                messagebox.showerror("Invalid search", str(error))
            return
        self.search_results = results
        self.show_search_results()

    def show_search_results(self):
        rows = []
        for r in self.search_results:
            rows.append([display_value(c, r[c]) for c, width in SEARCH_COLUMNS])
        self.fill_table(self.search_tree, rows)
        self.search_count.set(f"{len(self.search_results)} patient(s) found")

    def clear_search(self):
        for var in self.search_vars.values():
            var.set("")
        self.run_search()

    def sort_results(self, column):
        if column == self.sort_column:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = column
            self.sort_reverse = False
        self.search_results = sort_records(self.search_results, column, self.sort_reverse)
        self.show_search_results()

    def show_patient(self, event=None):
        selected = self.search_tree.focus()
        if not selected:
            return
        patient_id = self.search_tree.item(selected, "values")[0]
        for record in self.all_records:
            if record["Patient ID"] == patient_id:
                messagebox.showinfo(f"Patient {patient_id}", patient_details_text(record))
                return

    #export
    def open_export_dialog(self):
        if not self.filtered:
            messagebox.showerror("Nothing to export", "There are no records to export - the filters match nothing.")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Export results")
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"Exporting {len(self.filtered)} of {len(self.all_records)} records",
                  font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        ttk.Label(frame, text=f"Filters: {self.describe_current_filters()}").pack(anchor="w", pady=(0, 8))

        option_vars = {}
        for key, label in exporter.EXPORT_OPTIONS.items():
            var = tk.BooleanVar(value=True)
            ttk.Checkbutton(frame, text=label, variable=var).pack(anchor="w")
            option_vars[key] = var
        ttk.Label(frame, text=f"(outliers use the current comparison: "
                              f"{self.outlier_mode.get().lower()})").pack(anchor="w", padx=20)

        ttk.Separator(frame).pack(fill="x", pady=8)
        remove_names = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame, text="Remove patient and doctor names (recommended)",
                        variable=remove_names).pack(anchor="w")

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right")
        ttk.Button(buttons, text="Choose folder and export",
                   command=lambda: self.do_export(dialog, option_vars, remove_names)
                   ).pack(side="right", padx=6)

    def do_export(self, dialog, option_vars, remove_names):
        options = [key for key, var in option_vars.items() if var.get()]
        if not options:
            messagebox.showerror("Nothing selected", "Please tick at least one thing to export.", parent=dialog)
            return

        if not remove_names.get():
            ok = messagebox.askyesno("Export names?", "The export will contain patient and doctor names.\n"
                                     "Only do this if you really need them.\n\nContinue?",
                                     parent=dialog)
            if not ok:
                return

        folder = filedialog.askdirectory(title="Choose where to save the export", parent=dialog)
        if not folder:
            return

        try:
            export_folder, files = exporter.export_results(
                self.filtered, self.all_records, self.issues, self.info, folder, options,
                remove_names=remove_names.get(), filters_text=self.describe_current_filters(),
                outlier_mode=self.outlier_mode.get())
        except ValueError as error:
            messagebox.showerror("Could not export", str(error), parent=dialog)
            return
        except OSError as error:
            messagebox.showerror("Could not save files",
                                 f"{error}\n\nTry choosing a different folder.", parent=dialog)
            return

        dialog.destroy()
        file_list = "\n".join("  " + name for name, description in files)
        messagebox.showinfo("Export complete",
                            f"Saved {len(files)} files to:\n{export_folder}\n\n{file_list}")

    #  other 

    def show_about(self):
        messagebox.showinfo("About", f"{APP_TITLE}\n\n"
                            "Analyses a synthetic healthcare dataset.\n"
                            "It does not give medical advice or diagnoses - any patterns "
                            "are computational analysis of this dataset only.")

    def close(self):
        self.root.quit()
        self.root.destroy()


def main():
    root = tk.Tk()
    HealthcareDashboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()
