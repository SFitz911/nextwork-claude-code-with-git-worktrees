# Budget tracker

A small command-line budget tracker written with the Python standard library only.
Data is stored in `budget.json` in the directory where you run it. Amounts are
negative for expenses and positive for income.

Run it as `python3 budget.py <command>`.

## Commands

| Command | Example | What it does |
| --- | --- | --- |
| `add DATE AMOUNT NOTE [--category CAT]` | `python3 budget.py add 2026-12-02 -120 "groceries" --category food` | Add an income or expense row. `CAT` is one of `food`, `rent`, `transport`, `fun`, `other` (default `other`). |
| `list` | `python3 budget.py list` | Show all transactions with 1-based index numbers. |
| `delete INDEX` | `python3 budget.py delete 4` | Remove the transaction at the given 1-based index from `list`. |
| `balance` | `python3 budget.py balance` | Print the total of all transactions. |
| `categories` | `python3 budget.py categories` | Show total spending per category with its share of all spending, biggest first. |
| `summary` | `python3 budget.py summary` | Show income, expenses, and net per month, plus totals. |
| `budget CATEGORY AMOUNT` | `python3 budget.py budget food 100` | Set a monthly spending limit for a category (stored in `limits.json`). |
| `check` | `python3 budget.py check` | List categories that are over their limit in the latest month. |
| `chart [--html FILE]` | `python3 budget.py chart --html chart.html` | Print a text bar chart of monthly income and expenses, or write an HTML SVG chart to `FILE`. |
| `export [--out FILE]` | `python3 budget.py export --out export.csv` | Write transactions as CSV to `FILE`, or to stdout when `--out` is omitted. |
| `import FILE` | `python3 budget.py import import.csv` | Add transactions from a CSV file. The header must include `date,amount,note`; `category` is optional. Invalid rows are skipped and reported. |

## Example session

```
$ python3 budget.py add 2026-12-01 2500 "salary" --category other
added
$ python3 budget.py add 2026-12-02 -120 "groceries" --category food
added
$ python3 budget.py budget food 100
limit for food set to 100.00 per month
$ python3 budget.py check
2026-12: 1 category over limit
food       spent    120.00  limit    100.00  over by     20.00
```

## Running the tests

```
python3 -m unittest -q
```
