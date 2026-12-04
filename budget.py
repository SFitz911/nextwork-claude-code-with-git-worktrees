"""Budget tracker: add income or expenses (with categories), list them, show the balance,
spending by category, monthly summaries and charts, export to CSV, import from CSV.
Data lives in budget.json next to where you run it. Amounts: negative = expense, positive = income.
CSV format: header line `date,amount,note` (an optional `category` column is read on import), then one row per entry."""
import argparse
import csv
import datetime
import html
import json
import math
import pathlib
import re
import sys

DB = pathlib.Path("budget.json")
CATEGORIES = ("food", "rent", "transport", "fun", "other")
DEFAULT_CATEGORY = "other"
CSV_FIELDS = ["date", "amount", "note"]
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def load():
    return json.loads(DB.read_text()) if DB.exists() else []


def save(rows):
    DB.write_text(json.dumps(rows, indent=2))


def limits_path():
    """Monthly limits live in limits.json beside budget.json (budget.json itself is the transaction list)."""
    return DB.with_name("limits.json")


def load_limits():
    path = limits_path()
    return json.loads(path.read_text()) if path.exists() else {}


def save_limits(limits):
    limits_path().write_text(json.dumps(limits, indent=2))


def validate_date(value):
    """Accept only a real calendar date written exactly as YYYY-MM-DD."""
    if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
        raise ValueError(f"date must be YYYY-MM-DD, got {value!r}")
    try:
        datetime.date(int(value[:4]), int(value[5:7]), int(value[8:]))
    except ValueError:
        raise ValueError(f"not a real date: {value!r}") from None
    return value


def validate_amount(amount):
    if not math.isfinite(amount):
        raise ValueError("amount must be a finite number")
    if amount == 0:
        raise ValueError("amount must be non-zero")
    return amount


def validate_category(category):
    if category not in CATEGORIES:
        raise ValueError(
            f"unknown category {category!r}; allowed: {', '.join(CATEGORIES)}")
    return category


def add(rows, date, amount, note, category=DEFAULT_CATEGORY):
    validate_date(date)
    validate_amount(amount)
    validate_category(category)
    rows.append({"date": date, "amount": round(amount, 2), "note": note,
                 "category": category})
    return rows


def balance(rows):
    return round(sum(r["amount"] for r in rows), 2)


def parse_index(value, count):
    """Turn a 1-based CLI index into a 0-based list position for a list of `count` rows.
    Raises ValueError for non-numeric, zero, negative, or out-of-range input."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"index must be a whole number, got {value!r}") from None
    if number < 1:
        raise ValueError(f"index must be 1 or greater, got {number}")
    if number > count:
        raise ValueError(f"no transaction at index {number}; there are {count}")
    return number - 1


def delete_row(rows, index):
    """Remove the transaction shown as `index` (1-based) in `list` output and return it."""
    return rows.pop(parse_index(index, len(rows)))


def format_row(number, row):
    """One line of `list` output: the 1-based index, date, amount and note."""
    return f'{number:>3}  {row["date"]}  {row["amount"]:>9.2f}  {row["note"]}'


def row_category(row):
    """Rows written before categories existed have no 'category' key; treat them as 'other'."""
    return row.get("category", DEFAULT_CATEGORY)


def expense_totals(rows):
    """Total spending per category as positive numbers (expenses only)."""
    totals = {}
    for r in rows:
        if r["amount"] < 0:
            cat = row_category(r)
            totals[cat] = totals.get(cat, 0) + (-r["amount"])
    return {cat: round(total, 2) for cat, total in totals.items()}


def category_report(rows):
    """List of (category, total, percent_of_all_spending), biggest first."""
    totals = expense_totals(rows)
    grand = sum(totals.values())
    report = []
    for cat, total in sorted(totals.items(), key=lambda kv: (-kv[1], kv[0])):
        percent = round(100 * total / grand, 1) if grand else 0.0
        report.append((cat, total, percent))
    return report


def month_of(date):
    """Return the YYYY-MM part of a YYYY-MM-DD date."""
    return validate_date(date)[:7]


def summarize(rows):
    """Group rows by month: {'YYYY-MM': {'income', 'expenses', 'net'}}, months in order.
    Expenses are reported as positive numbers."""
    buckets = {}
    for r in rows:
        b = buckets.setdefault(month_of(r["date"]), {"income": 0.0, "expenses": 0.0})
        if r["amount"] > 0:
            b["income"] += r["amount"]
        else:
            b["expenses"] -= r["amount"]
    out = {}
    for month in sorted(buckets):
        inc = round(buckets[month]["income"], 2)
        exp = round(buckets[month]["expenses"], 2)
        out[month] = {"income": inc, "expenses": exp, "net": round(inc - exp, 2)}
    return out


def totals(summary):
    inc = round(sum(v["income"] for v in summary.values()), 2)
    exp = round(sum(v["expenses"] for v in summary.values()), 2)
    return {"income": inc, "expenses": exp, "net": round(inc - exp, 2)}


def format_summary(summary):
    if not summary:
        return "no data"
    lines = [f"{'MONTH':<8} {'INCOME':>10} {'EXPENSES':>10} {'NET':>10}"]
    for month, v in summary.items():
        lines.append(f"{month:<8} {v['income']:>10.2f} {v['expenses']:>10.2f} {v['net']:>10.2f}")
    t = totals(summary)
    lines.append(f"{'TOTAL':<8} {t['income']:>10.2f} {t['expenses']:>10.2f} {t['net']:>10.2f}")
    return "\n".join(lines)


def _peak(summary):
    """Largest single income or expense figure, never zero (avoids divide-by-zero)."""
    vals = [max(v["income"], v["expenses"]) for v in summary.values()]
    return max(vals + [0]) or 1


def text_chart(summary, width=40):
    """Two text bars per month: '#' for income, '=' for expenses, scaled to the peak."""
    if not summary:
        return "no data"
    peak = _peak(summary)
    lines = []
    for month, v in summary.items():
        for label, key, ch in (("income", "income", "#"), ("expense", "expenses", "=")):
            n = round(v[key] / peak * width)
            lines.append(f"{month} {label:<7} |{ch * n:<{width}}| {v[key]:>10.2f}")
        lines.append("")
    return "\n".join(lines).rstrip()


def svg_chart(summary, bar_w=18, gap=6, group_gap=24, height=300,
              pad_left=70, pad_top=20, pad_bottom=40):
    """Inline SVG bar chart: one income bar and one expense bar per month, with axes and labels."""
    months = list(summary)
    peak = _peak(summary)
    plot_h = height - pad_top - pad_bottom
    base_y = pad_top + plot_h
    group_w = 2 * bar_w + gap
    width = pad_left + max(len(months), 1) * (group_w + group_gap) + group_gap

    def y_of(val):
        return base_y - val / peak * plot_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="sans-serif">',
        f'<line x1="{pad_left}" y1="{pad_top}" x2="{pad_left}" y2="{base_y}" stroke="#333"/>',
        f'<line x1="{pad_left}" y1="{base_y}" x2="{width}" y2="{base_y}" stroke="#333"/>',
    ]
    for i in range(5):  # y-axis ticks and labels
        val = peak * i / 4
        ty = y_of(val)
        parts.append(f'<line x1="{pad_left - 4}" y1="{ty:.1f}" x2="{pad_left}" y2="{ty:.1f}" stroke="#333"/>')
        parts.append(f'<text x="{pad_left - 8}" y="{ty + 4:.1f}" text-anchor="end" font-size="11">{val:.2f}</text>')
    for i, (month, v) in enumerate(summary.items()):
        gx = pad_left + group_gap + i * (group_w + group_gap)
        for j, (cls, key, color) in enumerate((("income", "income", "#2e7d32"),
                                                ("expense", "expenses", "#c62828"))):
            x = gx + j * (bar_w + gap)
            top = y_of(v[key])
            parts.append(
                f'<rect class="bar {cls}" x="{x:.1f}" y="{top:.1f}" width="{bar_w}" '
                f'height="{base_y - top:.1f}" fill="{color}">'
                f'<title>{html.escape(month)} {cls}: {v[key]:.2f}</title></rect>')
        parts.append(f'<text x="{gx + group_w / 2:.1f}" y="{base_y + 16}" text-anchor="middle" '
                     f'font-size="11">{html.escape(month)}</text>')
    # legend
    parts.append(f'<rect x="{width - 110}" y="{pad_top}" width="10" height="10" fill="#2e7d32"/>'
                 f'<text x="{width - 96}" y="{pad_top + 9}" font-size="11">income</text>')
    parts.append(f'<rect x="{width - 110}" y="{pad_top + 16}" width="10" height="10" fill="#c62828"/>'
                 f'<text x="{width - 96}" y="{pad_top + 25}" font-size="11">expenses</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def html_chart(summary):
    """A single self-contained HTML page with the inline SVG chart."""
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        "<title>Monthly income vs expenses</title></head>",
        "<body>",
        "<h1>Monthly income vs expenses</h1>",
        svg_chart(summary),
        "</body></html>",
        "",
    ])


def parse_limit(text):
    """Turn the AMOUNT argument of `budget CATEGORY AMOUNT` into a non-negative finite float."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise ValueError(f"limit must be a number, got {text!r}") from None
    if not math.isfinite(value):
        raise ValueError("limit must be a finite number")
    if value < 0:
        raise ValueError(f"limit must not be negative, got {text!r}")
    return round(value, 2)


def set_limit(limits, category, amount):
    """Set (or replace) the monthly spending limit for one category."""
    validate_category(category)
    limits[category] = parse_limit(amount)
    return limits


def latest_month(rows):
    """The most recent YYYY-MM present in the transactions, or None when there are none."""
    months = [month_of(r["date"]) for r in rows]
    return max(months) if months else None


def over_limits(rows, limits):
    """For the latest month in rows, return (month, [(category, spent, limit), ...]) for every
    category whose spending exceeds its limit. Returns (None, []) when there are no rows."""
    month = latest_month(rows)
    if month is None:
        return None, []
    spent = expense_totals([r for r in rows if month_of(r["date"]) == month])
    over = []
    for cat, limit in sorted(limits.items()):
        amount = spent.get(cat, 0.0)
        if amount > limit:
            over.append((cat, amount, limit))
    return month, over


def format_check(month, over, limits):
    if month is None:
        return "no data"
    if not limits:
        return "no limits set; use: budget CATEGORY AMOUNT"
    if not over:
        return f"{month}: no categories are over their limit"
    lines = [f"{month}: {len(over)} categor{'y' if len(over) == 1 else 'ies'} over limit"]
    for cat, spent, limit in over:
        lines.append(f"{cat:<10} spent {spent:>9.2f}  limit {limit:>9.2f}  over by {spent - limit:>9.2f}")
    return "\n".join(lines)


def write_csv(rows, fh):
    """Write rows to an open text file as CSV, header first."""
    writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for r in rows:
        writer.writerow({"date": r["date"], "amount": repr(float(r["amount"])), "note": r["note"]})


def parse_row(raw):
    """Turn one CSV row (a dict) into a budget row, or raise ValueError saying why it is bad."""
    date = validate_date(raw.get("date"))
    try:
        amount = float(raw.get("amount"))
    except (TypeError, ValueError):
        raise ValueError(f"amount is not a number: {raw.get('amount')!r}") from None
    validate_amount(amount)
    category = validate_category(raw.get("category") or DEFAULT_CATEGORY)
    return {"date": date, "amount": round(amount, 2), "note": raw.get("note") or "",
            "category": category}


def parse_csv(fh):
    """Read CSV from an open text file. Returns (good_rows, skipped), where skipped is a
    list of (row_number, reason) for data rows that failed validation. Raises ValueError
    if the header is missing required columns."""
    reader = csv.DictReader(fh)
    if reader.fieldnames is None or not set(CSV_FIELDS) <= set(reader.fieldnames):
        raise ValueError(f"CSV header must contain: {','.join(CSV_FIELDS)}")
    good, skipped = [], []
    for rownum, raw in enumerate(reader, start=1):
        try:
            good.append(parse_row(raw))
        except ValueError as e:
            skipped.append((rownum, str(e)))
    return good, skipped


def export_csv(rows, out=None):
    """Write CSV to the file at `out`, or to stdout when out is None."""
    if out is None:
        write_csv(rows, sys.stdout)
    else:
        with open(out, "w", newline="", encoding="utf-8") as fh:
            write_csv(rows, fh)


def read_csv_file(path):
    """Read and validate the CSV file at `path`. Returns (good_rows, skipped)."""
    with open(path, newline="", encoding="utf-8") as fh:
        return parse_csv(fh)


def main(argv=None):
    p = argparse.ArgumentParser(prog="budget")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("date"); a.add_argument("amount", type=float); a.add_argument("note")
    a.add_argument("--category", default=DEFAULT_CATEGORY, choices=CATEGORIES,
                   help="one of: %(choices)s (default: %(default)s)")
    sub.add_parser("list")
    d = sub.add_parser("delete"); d.add_argument("index", help="1-based number shown by list")
    sub.add_parser("balance")
    sub.add_parser("categories")
    sub.add_parser("summary")
    bl = sub.add_parser("budget", help="set a monthly spending limit for a category")
    bl.add_argument("category", help="one of: %s" % ", ".join(CATEGORIES))
    bl.add_argument("amount", help="non-negative monthly limit")
    sub.add_parser("check", help="list categories over their limit in the latest month")
    c = sub.add_parser("chart"); c.add_argument("--html", metavar="FILE", help="write an HTML SVG chart to FILE")
    e = sub.add_parser("export"); e.add_argument("--out", metavar="FILE", help="write CSV to FILE instead of stdout")
    i = sub.add_parser("import"); i.add_argument("file")
    args = p.parse_args(argv)
    rows = load()
    try:
        if args.cmd == "add":
            save(add(rows, args.date, args.amount, args.note, args.category)); print("added")
        elif args.cmd == "list":
            for number, r in enumerate(rows, start=1):
                print(format_row(number, r))
        elif args.cmd == "delete":
            removed = delete_row(rows, args.index)
            save(rows)
            print(f'deleted {removed["date"]}  {removed["amount"]:.2f}  {removed["note"]}')
        elif args.cmd == "balance":
            print(f"{balance(rows):.2f}")
        elif args.cmd == "categories":
            for cat, total, percent in category_report(rows):
                print(f"{cat:<10} {total:>9.2f}  {percent:>5.1f}%")
        elif args.cmd == "summary":
            print(format_summary(summarize(rows)))
        elif args.cmd == "budget":
            limits = set_limit(load_limits(), args.category, args.amount)
            save_limits(limits)
            print(f"limit for {args.category} set to {limits[args.category]:.2f} per month")
        elif args.cmd == "check":
            limits = load_limits()
            month, over = over_limits(rows, limits)
            print(format_check(month, over, limits))
        elif args.cmd == "chart":
            summary = summarize(rows)
            if args.html:
                pathlib.Path(args.html).write_text(html_chart(summary), encoding="utf-8")
                print(f"wrote {args.html}")
            else:
                print(text_chart(summary))
        elif args.cmd == "export":
            export_csv(rows, args.out)
        elif args.cmd == "import":
            good, skipped = read_csv_file(args.file)
            rows.extend(good)
            save(rows)
            for rownum, reason in skipped:
                print(f"skipped row {rownum}: {reason}")
            print(f"imported {len(good)}, skipped {len(skipped)}")
    except ValueError as err:
        p.exit(1, f"budget: error: {err}\n")


if __name__ == "__main__":
    main()
