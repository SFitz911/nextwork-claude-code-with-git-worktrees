import contextlib
import io
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import budget


class BaseTests(unittest.TestCase):
    def test_add_and_balance(self):
        rows = budget.add([], "2026-12-01", 1000, "pay")
        rows = budget.add(rows, "2026-12-02", -12.5, "lunch")
        self.assertEqual(budget.balance(rows), 987.5)

    def test_zero_rejected(self):
        with self.assertRaises(ValueError):
            budget.add([], "2026-12-01", 0, "nothing")


class CategoryTests(unittest.TestCase):
    def test_default_category_is_other(self):
        rows = budget.add([], "2026-12-01", -5, "gum")
        self.assertEqual(rows[0]["category"], "other")

    def test_explicit_category_stored(self):
        rows = budget.add([], "2026-12-01", -5, "bus", category="transport")
        self.assertEqual(rows[0]["category"], "transport")

    def test_unknown_category_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            budget.add([], "2026-12-01", -5, "x", category="travel")
        self.assertIn("allowed: food, rent, transport, fun, other", str(ctx.exception))

    def test_old_rows_without_category_count_as_other(self):
        rows = [{"date": "2026-11-01", "amount": -20.0, "note": "old"}]
        self.assertEqual(budget.expense_totals(rows), {"other": 20.0})

    def test_expense_totals_ignore_income(self):
        rows = budget.add([], "2026-12-01", 1000, "pay", category="other")
        rows = budget.add(rows, "2026-12-02", -30, "dinner", category="food")
        rows = budget.add(rows, "2026-12-03", -10, "snack", category="food")
        self.assertEqual(budget.expense_totals(rows), {"food": 40.0})

    def test_report_sorted_biggest_first_with_percent(self):
        rows = budget.add([], "2026-12-01", -100, "rent", category="rent")
        rows = budget.add(rows, "2026-12-02", -50, "groceries", category="food")
        rows = budget.add(rows, "2026-12-03", -50, "movie", category="fun")
        rows = budget.add(rows, "2026-12-04", 999, "salary")
        self.assertEqual(
            budget.category_report(rows),
            [("rent", 100.0, 50.0), ("food", 50.0, 25.0), ("fun", 50.0, 25.0)],
        )

    def test_report_empty_when_no_expenses(self):
        rows = budget.add([], "2026-12-01", 500, "pay")
        self.assertEqual(budget.category_report(rows), [])


SAMPLE = [
    {"date": "2026-11-01", "amount": 1000.0, "note": "pay"},
    {"date": "2026-11-05", "amount": -200.0, "note": "rent"},
    {"date": "2026-11-20", "amount": -50.25, "note": "food"},
    {"date": "2026-12-01", "amount": 1500.0, "note": "pay"},
    {"date": "2026-12-03", "amount": -300.0, "note": "bills"},
]


class SummaryTests(unittest.TestCase):
    def test_month_of(self):
        self.assertEqual(budget.month_of("2026-12-03"), "2026-12")
        with self.assertRaises(ValueError):
            budget.month_of("Dec 3 2026")

    def test_summarize_groups_by_month_in_order(self):
        s = budget.summarize(SAMPLE)
        self.assertEqual(list(s), ["2026-11", "2026-12"])
        self.assertEqual(s["2026-11"], {"income": 1000.0, "expenses": 250.25, "net": 749.75})
        self.assertEqual(s["2026-12"], {"income": 1500.0, "expenses": 300.0, "net": 1200.0})

    def test_totals(self):
        self.assertEqual(budget.totals(budget.summarize(SAMPLE)),
                         {"income": 2500.0, "expenses": 550.25, "net": 1949.75})

    def test_format_summary_has_total_line(self):
        out = budget.format_summary(budget.summarize(SAMPLE)).splitlines()
        self.assertTrue(out[0].startswith("MONTH"))
        self.assertTrue(out[-1].startswith("TOTAL"))
        self.assertIn("2026-11", out[1])
        self.assertIn("2500.00", out[-1])
        self.assertIn("1949.75", out[-1])

    def test_empty(self):
        self.assertEqual(budget.format_summary({}), "no data")
        self.assertEqual(budget.text_chart({}), "no data")


class ChartTests(unittest.TestCase):
    def test_text_chart_two_bars_per_month(self):
        lines = budget.text_chart(budget.summarize(SAMPLE)).splitlines()
        bars = [l for l in lines if "|" in l]
        self.assertEqual(len(bars), 4)  # 2 months x (income, expense)
        self.assertIn("#", bars[0])
        self.assertIn("=", bars[1])

    def test_svg_has_one_bar_pair_per_month(self):
        summary = budget.summarize(SAMPLE)
        doc = budget.html_chart(summary)
        self.assertEqual(doc.count('class="bar income"'), len(summary))
        self.assertEqual(doc.count('class="bar expense"'), len(summary))
        self.assertIn("<svg", doc)
        for month in summary:
            self.assertIn(f">{month}</text>", doc)

    def test_html_is_self_contained(self):
        doc = budget.html_chart(budget.summarize(SAMPLE))
        for forbidden in ("<script", "src=", "href=", "<link", "@import"):
            self.assertNotIn(forbidden, doc)

    def test_html_empty_summary_has_no_bars(self):
        doc = budget.html_chart({})
        self.assertEqual(doc.count('class="bar'), 0)
        self.assertIn("<svg", doc)


class SummaryCliTests(unittest.TestCase):
    def run_cli(self, argv, rows):
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "budget.json"
            db.write_text(json.dumps(rows))
            out = io.StringIO()
            with mock.patch.object(budget, "DB", db), contextlib.redirect_stdout(out):
                budget.main(argv)
            return out.getvalue(), tmp

    def test_summary_command(self):
        out, _ = self.run_cli(["summary"], SAMPLE)
        self.assertIn("TOTAL", out)
        self.assertIn("2026-12", out)

    def test_chart_html_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "chart.html"
            out, _ = self.run_cli(["chart", "--html", str(target)], SAMPLE)
            self.assertIn("wrote", out)
            doc = target.read_text(encoding="utf-8")
            self.assertEqual(doc.count('class="bar income"'), 2)
            self.assertEqual(doc.count('class="bar expense"'), 2)

    def test_chart_text_command(self):
        out, _ = self.run_cli(["chart"], SAMPLE)
        self.assertIn("2026-11 income", out)


class DateValidationTests(unittest.TestCase):
    def test_real_dates_accepted(self):
        for d in ["2026-12-01", "2028-02-29", "2000-02-29"]:
            self.assertEqual(budget.validate_date(d), d)

    def test_bad_dates_rejected(self):
        for d in ["2026-02-30", "2026-13-01", "2026-00-10", "2026-02-29", "2026-1-5",
                  "26-12-01", "2026/12/01", "2026-12-01x", " 2026-12-01", "", "2026-12-011"]:
            with self.subTest(date=d), self.assertRaises(ValueError):
                budget.validate_date(d)

    def test_add_rejects_bad_date(self):
        with self.assertRaises(ValueError):
            budget.add([], "2026-02-30", 5, "nope")


class CsvRoundTripTests(unittest.TestCase):
    def test_round_trip_gives_same_rows(self):
        rows = []
        rows = budget.add(rows, "2026-12-01", 1000, "pay, monthly")
        rows = budget.add(rows, "2026-12-02", -12.5, 'lunch "deli"')
        rows = budget.add(rows, "2026-12-03", 0.1, "two\nlines")
        rows = budget.add(rows, "2028-02-29", -3.333, "")
        buf = io.StringIO()
        budget.write_csv(rows, buf)
        buf.seek(0)
        good, skipped = budget.parse_csv(buf)
        self.assertEqual(skipped, [])
        self.assertEqual(good, rows)

    def test_export_header(self):
        buf = io.StringIO()
        budget.write_csv([], buf)
        self.assertEqual(buf.getvalue(), "date,amount,note\n")


class CsvImportTests(unittest.TestCase):
    def parse(self, text):
        return budget.parse_csv(io.StringIO(text))

    def test_bad_rows_skipped_and_reported(self):
        text = ("date,amount,note\n"
                "2026-12-01,10,ok\n"
                "2026-02-30,5,bad date\n"
                "2026-12-02,0,zero\n"
                "2026-12-03,abc,not a number\n"
                "2026-12-04,nan,nan\n"
                "2026-12-05,-4.5,fine\n")
        good, skipped = self.parse(text)
        self.assertEqual([r["note"] for r in good], ["ok", "fine"])
        self.assertEqual([n for n, _ in skipped], [2, 3, 4, 5])

    def test_missing_header_columns_raises(self):
        with self.assertRaises(ValueError):
            self.parse("date,amount\n2026-12-01,10\n")

    def test_empty_file_raises(self):
        with self.assertRaises(ValueError):
            self.parse("")

    def test_import_appends_to_existing_rows(self):
        existing = budget.add([], "2026-12-01", 100, "start")
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "in.csv"
            path.write_text("date,amount,note\n2026-12-02,-20,food\n2026-13-02,1,bad\n")
            good, skipped = budget.read_csv_file(path)
        existing.extend(good)
        self.assertEqual(budget.balance(existing), 80)
        self.assertEqual(len(skipped), 1)

    def test_import_reads_optional_category_column(self):
        good, skipped = self.parse(
            "date,amount,note,category\n"
            "2026-12-01,-9,bus,transport\n"
            "2026-12-02,-4,mystery,travel\n")
        self.assertEqual(good[0]["category"], "transport")
        self.assertEqual(len(skipped), 1)  # unknown category is a bad row


class ExportCliTests(unittest.TestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            budget.main(list(argv))
        return out.getvalue()

    def test_export_then_import_round_trip(self):
        original_db = budget.DB
        with tempfile.TemporaryDirectory() as d:
            budget.DB = pathlib.Path(d) / "a.json"
            try:
                self.run_cli("add", "2026-12-01", "1000", "pay")
                self.run_cli("add", "2026-12-02", "-12.5", "lunch")
                csv_path = pathlib.Path(d) / "out.csv"
                self.run_cli("export", "--out", str(csv_path))
                before = budget.load()
                budget.DB = pathlib.Path(d) / "b.json"
                self.run_cli("import", str(csv_path))
                self.assertEqual(budget.load(), before)
            finally:
                budget.DB = original_db

    def test_export_to_stdout(self):
        original_db = budget.DB
        with tempfile.TemporaryDirectory() as d:
            budget.DB = pathlib.Path(d) / "a.json"
            try:
                self.run_cli("add", "2026-12-01", "5", "x")
                out = self.run_cli("export")
                self.assertEqual(out.splitlines()[0], "date,amount,note")
                self.assertIn("2026-12-01,5.0,x", out)
            finally:
                budget.DB = original_db


class ParseIndexTests(unittest.TestCase):
    def test_valid_indexes_map_to_zero_based_positions(self):
        self.assertEqual(budget.parse_index("1", 3), 0)
        self.assertEqual(budget.parse_index("3", 3), 2)
        self.assertEqual(budget.parse_index(" 2 ", 3), 1)

    def test_non_numeric_rejected(self):
        for bad in ["abc", "", "1.5", "2x"]:
            with self.subTest(index=bad), self.assertRaises(ValueError) as ctx:
                budget.parse_index(bad, 3)
            self.assertIn("whole number", str(ctx.exception))

    def test_zero_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            budget.parse_index("0", 3)
        self.assertIn("1 or greater", str(ctx.exception))

    def test_negative_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            budget.parse_index("-1", 3)
        self.assertIn("1 or greater", str(ctx.exception))

    def test_out_of_range_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            budget.parse_index("4", 3)
        self.assertIn("no transaction at index 4; there are 3", str(ctx.exception))

    def test_any_index_rejected_when_list_empty(self):
        with self.assertRaises(ValueError):
            budget.parse_index("1", 0)


class DeleteRowTests(unittest.TestCase):
    def make_rows(self):
        rows = budget.add([], "2026-12-01", 1000, "pay")
        rows = budget.add(rows, "2026-12-02", -12.5, "lunch")
        return budget.add(rows, "2026-12-03", -30, "bus", category="transport")

    def test_delete_first_row(self):
        rows = self.make_rows()
        removed = budget.delete_row(rows, "1")
        self.assertEqual(removed["note"], "pay")
        self.assertEqual([r["note"] for r in rows], ["lunch", "bus"])

    def test_delete_last_row(self):
        rows = self.make_rows()
        removed = budget.delete_row(rows, "3")
        self.assertEqual(removed["note"], "bus")
        self.assertEqual(budget.balance(rows), 987.5)

    def test_bad_index_leaves_rows_unchanged(self):
        for bad in ["0", "-2", "x", "9"]:
            with self.subTest(index=bad):
                rows = self.make_rows()
                with self.assertRaises(ValueError):
                    budget.delete_row(rows, bad)
                self.assertEqual(len(rows), 3)


class ListFormatTests(unittest.TestCase):
    def test_format_row_shows_index(self):
        row = {"date": "2026-12-01", "amount": 5.0, "note": "x"}
        self.assertEqual(budget.format_row(7, row), "  7  2026-12-01       5.00  x")

    def test_list_command_prints_one_based_indexes(self):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "budget.json"
            db.write_text(json.dumps(SAMPLE))
            with mock.patch.object(budget, "DB", db), contextlib.redirect_stdout(out):
                budget.main(["list"])
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), len(SAMPLE))
        for n, line in enumerate(lines, start=1):
            self.assertTrue(line.lstrip().startswith(f"{n}  "), line)
        self.assertIn("rent", lines[1])


class DeleteCliTests(unittest.TestCase):
    def run_cli(self, argv, rows):
        """Run the CLI against a temp budget.json holding `rows`; return (stdout, saved rows)."""
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "budget.json"
            db.write_text(json.dumps(rows))
            out = io.StringIO()
            with mock.patch.object(budget, "DB", db), contextlib.redirect_stdout(out):
                budget.main(argv)
            return out.getvalue(), json.loads(db.read_text())

    def test_delete_removes_row_and_saves(self):
        out, saved = self.run_cli(["delete", "2"], SAMPLE)
        self.assertIn("deleted 2026-11-05", out)
        self.assertEqual(len(saved), len(SAMPLE) - 1)
        self.assertNotIn("rent", [r["note"] for r in saved])

    def test_bad_index_exits_with_error(self):
        for bad in ["0", "-1", "abc", "99"]:
            with self.subTest(index=bad):
                err = io.StringIO()
                with self.assertRaises(SystemExit) as ctx, contextlib.redirect_stderr(err):
                    self.run_cli(["delete", bad], SAMPLE)
                self.assertEqual(ctx.exception.code, 1)
                self.assertIn("budget: error:", err.getvalue())

    def test_bad_index_does_not_modify_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "budget.json"
            db.write_text(json.dumps(SAMPLE))
            with mock.patch.object(budget, "DB", db), \
                    contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                budget.main(["delete", "0"])
            self.assertEqual(json.loads(db.read_text()), SAMPLE)


class LimitParsingTests(unittest.TestCase):
    def test_valid_amounts_accepted(self):
        self.assertEqual(budget.parse_limit("300"), 300.0)
        self.assertEqual(budget.parse_limit("12.345"), 12.35)
        self.assertEqual(budget.parse_limit("0"), 0.0)

    def test_non_numeric_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            budget.parse_limit("lots")
        self.assertIn("must be a number", str(ctx.exception))

    def test_negative_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            budget.parse_limit("-5")
        self.assertIn("must not be negative", str(ctx.exception))

    def test_non_finite_rejected(self):
        for text in ("nan", "inf", "-inf"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                budget.parse_limit(text)


class LimitLogicTests(unittest.TestCase):
    def test_set_limit_stores_and_replaces(self):
        limits = budget.set_limit({}, "food", "200")
        self.assertEqual(limits, {"food": 200.0})
        limits = budget.set_limit(limits, "food", "150")
        self.assertEqual(limits, {"food": 150.0})

    def test_set_limit_rejects_unknown_category(self):
        with self.assertRaises(ValueError):
            budget.set_limit({}, "travel", "100")

    def test_latest_month(self):
        self.assertIsNone(budget.latest_month([]))
        self.assertEqual(budget.latest_month(SAMPLE), "2026-12")

    def test_over_limits_uses_latest_month_only(self):
        rows = budget.add([], "2026-11-01", -500, "big", category="food")
        rows = budget.add(rows, "2026-12-01", -120, "groceries", category="food")
        rows = budget.add(rows, "2026-12-02", -40, "bus", category="transport")
        month, over = budget.over_limits(rows, {"food": 100, "transport": 50})
        self.assertEqual(month, "2026-12")
        self.assertEqual(over, [("food", 120.0, 100.0)])

    def test_spending_equal_to_limit_is_not_over(self):
        rows = budget.add([], "2026-12-01", -100, "rent", category="rent")
        self.assertEqual(budget.over_limits(rows, {"rent": 100}), ("2026-12", []))

    def test_category_without_spending_is_not_over(self):
        rows = budget.add([], "2026-12-01", -10, "gum", category="other")
        self.assertEqual(budget.over_limits(rows, {"fun": 0}), ("2026-12", []))

    def test_income_does_not_count_toward_limit(self):
        rows = budget.add([], "2026-12-01", 500, "pay", category="food")
        self.assertEqual(budget.over_limits(rows, {"food": 0}), ("2026-12", []))

    def test_no_rows_means_no_month(self):
        self.assertEqual(budget.over_limits([], {"food": 1}), (None, []))

    def test_old_rows_count_as_other(self):
        rows = [{"date": "2026-12-01", "amount": -30.0, "note": "old"}]
        self.assertEqual(budget.over_limits(rows, {"other": 20}),
                         ("2026-12", [("other", 30.0, 20.0)]))

    def test_format_check_messages(self):
        self.assertEqual(budget.format_check(None, [], {}), "no data")
        self.assertIn("no limits set", budget.format_check("2026-12", [], {}))
        self.assertIn("no categories are over", budget.format_check("2026-12", [], {"food": 5}))
        text = budget.format_check("2026-12", [("food", 120.0, 100.0)], {"food": 100})
        self.assertIn("1 category over limit", text)
        self.assertIn("food", text)
        self.assertIn("over by     20.00", text)


class LimitCliTests(unittest.TestCase):
    def run_cli(self, argv, rows=None):
        """Run the CLI in a temp dir holding budget.json (rows) and limits.json (if any)."""
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "budget.json"
            db.write_text(json.dumps(rows or []))
            out = io.StringIO()
            with mock.patch.object(budget, "DB", db), contextlib.redirect_stdout(out):
                budget.main(argv)
            limits_file = pathlib.Path(tmp) / "limits.json"
            saved = json.loads(limits_file.read_text()) if limits_file.exists() else None
            return out.getvalue(), saved

    def test_budget_command_saves_limit(self):
        out, saved = self.run_cli(["budget", "food", "250"])
        self.assertIn("food", out)
        self.assertEqual(saved, {"food": 250.0})

    def test_budget_command_rejects_bad_amount(self):
        with self.assertRaises(SystemExit) as ctx, mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.run_cli(["budget", "food", "-3"])
        self.assertEqual(ctx.exception.code, 1)
        self.assertIn("must not be negative", err.getvalue())

    def test_budget_command_rejects_non_numeric(self):
        with self.assertRaises(SystemExit), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.run_cli(["budget", "food", "abc"])
        self.assertIn("must be a number", err.getvalue())

    def test_budget_command_rejects_unknown_category(self):
        with self.assertRaises(SystemExit), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.run_cli(["budget", "travel", "100"])
        self.assertIn("unknown category", err.getvalue())

    def test_missing_args_rejected(self):
        with self.assertRaises(SystemExit) as ctx, mock.patch("sys.stderr", new_callable=io.StringIO):
            self.run_cli(["budget", "food"])
        self.assertEqual(ctx.exception.code, 2)

    def test_check_reports_over_limit(self):
        rows = budget.add([], "2026-12-01", -120, "groceries", category="food")
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "budget.json"
            db.write_text(json.dumps(rows))
            (pathlib.Path(tmp) / "limits.json").write_text(json.dumps({"food": 100}))
            out = io.StringIO()
            with mock.patch.object(budget, "DB", db), contextlib.redirect_stdout(out):
                budget.main(["check"])
        self.assertIn("food", out.getvalue())
        self.assertIn("over", out.getvalue())

    def test_check_says_none_over(self):
        rows = budget.add([], "2026-12-01", -50, "groceries", category="food")
        with tempfile.TemporaryDirectory() as tmp:
            db = pathlib.Path(tmp) / "budget.json"
            db.write_text(json.dumps(rows))
            (pathlib.Path(tmp) / "limits.json").write_text(json.dumps({"food": 100}))
            out = io.StringIO()
            with mock.patch.object(budget, "DB", db), contextlib.redirect_stdout(out):
                budget.main(["check"])
        self.assertIn("no categories are over their limit", out.getvalue())


if __name__ == "__main__":
    unittest.main()
