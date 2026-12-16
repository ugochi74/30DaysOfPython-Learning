"""Farm bookkeeping: record income and expenses, then see profit by month,
category (feed, seeds, labour...) and enterprise (maize, poultry, cassava...).

Usage:
    python farm_ledger.py add expense 45000 --category feed --enterprise poultry --note "50 bags"
    python farm_ledger.py add income 120000 --category sales --enterprise maize --date 2026-12-05
    python farm_ledger.py edit 3 --amount 47000 --note "corrected price"
    python farm_ledger.py list --month 2026-12 --type expense
    python farm_ledger.py summary --enterprise maize
    python farm_ledger.py monthly --from 2026-01-01 --to 2026-12-31
    python farm_ledger.py delete 3
    python farm_ledger.py export --month 2026-12 report.csv
    python farm_ledger.py budget set feed 50000
    python farm_ledger.py budget check
    python farm_ledger.py report --month 2026-12
    python farm_ledger.py undo

Filters (--month, --from, --to, --category, --enterprise, --type) work on
list, summary, monthly and export.

Data is saved to farm_ledger.json (budgets in farm_budgets.json). Before every save the previous version is
copied to farm_ledger.json.bak, and the file is written safely so a crash
mid-save cannot corrupt it.
"""

import argparse
import csv
import json
import os
import shutil
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

DATA_FILE = Path("farm_ledger.json")
BUDGET_FILE = Path("farm_budgets.json")
CURRENCY = ""  # put your symbol here if you like, for example "N" or "NGN "
KINDS = ("income", "expense")
REQUIRED_FIELDS = ("id", "date", "type", "amount", "category", "enterprise", "note")
WARN_AT = Decimal("0.8")  # warn when 80% of a budget is used


# ---------- input checking ----------

def parse_amount(text):
    """Turn '45,000.50' into Decimal('45000.50'). Must be a positive number."""
    try:
        amount = Decimal(str(text).replace(",", "").strip())
    except InvalidOperation:
        raise ValueError(f"'{text}' is not a valid amount.")
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Amount must be greater than zero.")
    return amount.quantize(Decimal("0.01"))


def parse_day(text, allow_future=False):
    """Turn '2026-12-05' into a date. Future dates are rejected unless allowed."""
    try:
        day = date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"'{text}' is not a valid date. Use YYYY-MM-DD.")
    if day > date.today() and not allow_future:
        raise ValueError("Date cannot be in the future.")
    return day


def parse_month(text):
    """Check a month like '2026-12' and return it unchanged."""
    try:
        date.fromisoformat(f"{text}-01")
    except ValueError:
        raise ValueError(f"'{text}' is not a valid month. Use YYYY-MM.")
    return text


def validate_entries(entries):
    """Make sure data read from disk has the shape the program expects."""
    if not isinstance(entries, list):
        raise ValueError("the ledger file must contain a list of entries")
    for position, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict) or any(key not in entry for key in REQUIRED_FIELDS):
            raise ValueError(f"entry {position} is missing required fields")
        if entry["type"] not in KINDS:
            raise ValueError(f"entry {entry['id']} has an unknown type")
        try:
            Decimal(entry["amount"])
            date.fromisoformat(entry["date"])
        except (InvalidOperation, ValueError, TypeError):
            raise ValueError(f"entry {entry['id']} has an invalid amount or date")


# ---------- storage ----------

def backup_path(path):
    return path.with_suffix(path.suffix + ".bak")


def load_entries(path=DATA_FILE):
    path = Path(path)
    if not path.exists():
        return []
    try:
        entries = json.loads(path.read_text())
        validate_entries(entries)
    except ValueError as err:
        raise SystemExit(f"Could not read {path}: {err}. "
                         f"You can restore the last good copy from {backup_path(path)}.")
    return entries


def write_json_safely(data, path):
    """Back up the old file, then replace it in one step (safe against crashes)."""
    path = Path(path)
    if path.exists():
        shutil.copy2(path, backup_path(path))
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2))
    os.replace(temp, path)


def save_entries(entries, path=DATA_FILE):
    write_json_safely(entries, path)


# ---------- core logic ----------

def add_entry(entries, kind, amount, category, enterprise="general", note="", day=None):
    if kind not in KINDS:
        raise ValueError("Type must be 'income' or 'expense'.")
    category = category.strip().lower()
    if not category:
        raise ValueError("Category cannot be empty.")
    entry = {
        "id": max((e["id"] for e in entries), default=0) + 1,
        "date": str(day or date.today()),
        "type": kind,
        "amount": str(amount),
        "category": category,
        "enterprise": enterprise.strip().lower() or "general",
        "note": note.strip(),
    }
    entries.append(entry)
    return entry


def find_entry(entries, entry_id):
    for entry in entries:
        if entry["id"] == entry_id:
            return entry
    raise ValueError(f"No entry with id {entry_id}.")


def edit_entry(entries, entry_id, kind=None, amount=None, category=None,
               enterprise=None, note=None, day=None):
    """Change only the fields that are given. Nothing changes if any value is invalid."""
    entry = find_entry(entries, entry_id)
    updates = {}
    if kind is not None:
        if kind not in KINDS:
            raise ValueError("Type must be 'income' or 'expense'.")
        updates["type"] = kind
    if amount is not None:
        updates["amount"] = str(amount)
    if category is not None:
        category = category.strip().lower()
        if not category:
            raise ValueError("Category cannot be empty.")
        updates["category"] = category
    if enterprise is not None:
        updates["enterprise"] = enterprise.strip().lower() or "general"
    if note is not None:
        updates["note"] = note.strip()
    if day is not None:
        updates["date"] = str(day)
    if not updates:
        raise ValueError("Nothing to change. Use --amount, --category, --date and so on.")
    entry.update(updates)
    return entry


def delete_entry(entries, entry_id):
    entry = find_entry(entries, entry_id)
    entries.remove(entry)
    return entry


def select_month(entries, month=None):
    if month is None:
        return list(entries)
    parse_month(month)
    return [e for e in entries if e["date"].startswith(month)]


def filter_entries(entries, month=None, start=None, end=None,
                   category=None, enterprise=None, kind=None):
    """Keep only entries matching every filter that is given."""
    if start and end and start > end:
        raise ValueError("The --from date must not be after the --to date.")
    result = select_month(entries, month)
    if start:
        result = [e for e in result if e["date"] >= str(start)]
    if end:
        result = [e for e in result if e["date"] <= str(end)]
    if category:
        result = [e for e in result if e["category"] == category.strip().lower()]
    if enterprise:
        result = [e for e in result if e["enterprise"] == enterprise.strip().lower()]
    if kind:
        if kind not in KINDS:
            raise ValueError("Type must be 'income' or 'expense'.")
        result = [e for e in result if e["type"] == kind]
    return result


def totals(entries):
    """Return (income, expenses) as Decimals."""
    income = sum((Decimal(e["amount"]) for e in entries if e["type"] == "income"), Decimal(0))
    expenses = sum((Decimal(e["amount"]) for e in entries if e["type"] == "expense"), Decimal(0))
    return income, expenses


def group_totals(entries, key):
    """Return {value of key: (income, expenses)}, for example key='category'."""
    groups = defaultdict(lambda: [Decimal(0), Decimal(0)])
    for e in entries:
        index = 0 if e["type"] == "income" else 1
        groups[e[key]][index] += Decimal(e["amount"])
    return {name: tuple(pair) for name, pair in groups.items()}


def monthly_totals(entries):
    """Return {'2026-12': (income, expenses)} in date order."""
    months = defaultdict(lambda: [Decimal(0), Decimal(0)])
    for e in entries:
        index = 0 if e["type"] == "income" else 1
        months[e["date"][:7]][index] += Decimal(e["amount"])
    return {month: tuple(pair) for month, pair in sorted(months.items())}


# ---------- display ----------

def money(value):
    return f"{CURRENCY}{value:,.2f}"


def print_entries(entries):
    if not entries:
        print("No entries found.")
        return
    print(f"{'ID':>3}  {'Date':<10}  {'Type':<7}  {'Amount':>14}  {'Category':<12}  {'Enterprise':<12}  Note")
    for e in sorted(entries, key=lambda x: (x["date"], x["id"])):
        print(f"{e['id']:>3}  {e['date']:<10}  {e['type']:<7}  {money(Decimal(e['amount'])):>14}  "
              f"{e['category']:<12}  {e['enterprise']:<12}  {e['note']}")


def print_group(title, groups):
    print(f"\n{title}")
    print(f"  {'Name':<14}{'Income':>16}{'Expenses':>16}{'Profit':>16}")
    for name in sorted(groups):
        income, expenses = groups[name]
        print(f"  {name:<14}{money(income):>16}{money(expenses):>16}{money(income - expenses):>16}")


def print_summary(entries, label):
    if not entries:
        print(f"No entries for {label}.")
        return
    income, expenses = totals(entries)
    print(f"Summary for {label}")
    print(f"  Income   : {money(income):>16}")
    print(f"  Expenses : {money(expenses):>16}")
    print(f"  Profit   : {money(income - expenses):>16}")
    print_group("By category", group_totals(entries, "category"))
    print_group("By enterprise", group_totals(entries, "enterprise"))


def print_monthly(entries, label):
    if not entries:
        print(f"No entries for {label}.")
        return
    months = monthly_totals(entries)
    print(f"Month-by-month for {label}")
    print(f"  {'Month':<10}{'Income':>16}{'Expenses':>16}{'Profit':>16}")
    for month, (income, expenses) in months.items():
        print(f"  {month:<10}{money(income):>16}{money(expenses):>16}{money(income - expenses):>16}")
    income, expenses = totals(entries)
    print(f"  {'TOTAL':<10}{money(income):>16}{money(expenses):>16}{money(income - expenses):>16}")


def safe_cell(value):
    """Stop spreadsheet programs from running text like '=SUM(...)' as a formula."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def export_csv(entries, path):
    fields = list(REQUIRED_FIELDS)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for e in sorted(entries, key=lambda x: (x["date"], x["id"])):
            writer.writerow({k: safe_cell(e[k]) if k in ("category", "enterprise", "note") else e[k]
                             for k in fields})


# ---------- budgets, undo and reports ----------

def load_budgets(path=BUDGET_FILE):
    path = Path(path)
    if not path.exists():
        return {}
    try:
        budgets = json.loads(path.read_text())
        if not isinstance(budgets, dict):
            raise ValueError("it must map each category to an amount")
        for amount in budgets.values():
            if Decimal(amount) <= 0:
                raise ValueError("budget amounts must be above zero")
    except (ValueError, InvalidOperation, TypeError) as err:
        raise SystemExit(f"Could not read {path}: {err}. "
                         f"You can restore the last good copy from {backup_path(path)}.")
    return budgets


def save_budgets(budgets, path=BUDGET_FILE):
    write_json_safely(budgets, path)


def set_budget(budgets, category, amount):
    """Set the monthly spending limit for a category. Returns the cleaned category."""
    category = category.strip().lower()
    if not category:
        raise ValueError("Category cannot be empty.")
    budgets[category] = str(amount)
    return category


def remove_budget(budgets, category):
    category = category.strip().lower()
    if category not in budgets:
        raise ValueError(f"No budget set for '{category}'.")
    del budgets[category]
    return category


def budget_status(entries, budgets, month):
    """For each budgeted category: limit, spent, remaining and OK / WARNING / OVER."""
    parse_month(month)
    spent = defaultdict(Decimal)
    for e in select_month(entries, month):
        if e["type"] == "expense":
            spent[e["category"]] += Decimal(e["amount"])
    rows = []
    for category in sorted(budgets):
        limit = Decimal(budgets[category])
        used = spent.get(category, Decimal(0))
        if used > limit:
            state = "OVER"
        elif used >= limit * WARN_AT:
            state = "WARNING"
        else:
            state = "OK"
        rows.append({"category": category, "budget": limit, "spent": used,
                     "remaining": limit - used, "state": state})
    return rows


def budget_alert(entries, budgets, entry):
    """Return a warning message if this expense pushed its category near or over budget."""
    if entry["type"] != "expense" or entry["category"] not in budgets:
        return None
    month = entry["date"][:7]
    for row in budget_status(entries, budgets, month):
        if row["category"] == entry["category"] and row["state"] != "OK":
            return (f"Budget {row['state']}: {row['category']} has used {money(row['spent'])} "
                    f"of {money(row['budget'])} in {month}.")
    return None


def print_budget_status(rows, month):
    if not rows:
        print("No budgets set. Use: python farm_ledger.py budget set CATEGORY AMOUNT")
        return
    print(f"Budget check for {month}")
    print(f"  {'Category':<14}{'Budget':>16}{'Spent':>16}{'Left':>16}  Status")
    for row in rows:
        print(f"  {row['category']:<14}{money(row['budget']):>16}{money(row['spent']):>16}"
              f"{money(row['remaining']):>16}  {row['state']}")


def undo_last_change(path=DATA_FILE):
    """Swap the ledger with its backup. Running it twice puts things back (redo)."""
    path = Path(path)
    backup = backup_path(path)
    if not backup.exists():
        raise ValueError("Nothing to undo: no backup found.")
    try:
        previous_text = backup.read_text()
        previous = json.loads(previous_text)
        validate_entries(previous)
    except ValueError as err:
        raise ValueError(f"The backup file is damaged ({err}).")
    current_text = path.read_text() if path.exists() else "[]"
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(previous_text)
    os.replace(temp, path)
    backup.write_text(current_text)
    return len(previous)


def md_cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def md_group_table(groups):
    lines = ["| Name | Income | Expenses | Profit |", "|---|---:|---:|---:|"]
    for name in sorted(groups):
        income, expenses = groups[name]
        lines.append(f"| {md_cell(name)} | {money(income)} | {money(expenses)} | {money(income - expenses)} |")
    return lines


def build_report(entries, budgets, month):
    """Return a Markdown report for one month."""
    parse_month(month)
    chosen = select_month(entries, month)
    lines = [f"# Farm report: {month}", ""]
    if not chosen:
        lines.append("No entries recorded for this month.")
        return "\n".join(lines) + "\n"

    income, expenses = totals(chosen)
    lines += ["| | Amount |", "|---|---:|",
              f"| Income | {money(income)} |",
              f"| Expenses | {money(expenses)} |",
              f"| **Profit** | **{money(income - expenses)}** |"]
    lines += ["", "## By enterprise", ""] + md_group_table(group_totals(chosen, "enterprise"))
    lines += ["", "## By category", ""] + md_group_table(group_totals(chosen, "category"))

    expense_rows = sorted((e for e in chosen if e["type"] == "expense"),
                          key=lambda e: (-Decimal(e["amount"]), e["id"]))[:5]
    if expense_rows:
        lines += ["", "## Biggest expenses", "",
                  "| Date | Category | Enterprise | Amount | Note |", "|---|---|---|---:|---|"]
        for e in expense_rows:
            lines.append(f"| {e['date']} | {md_cell(e['category'])} | {md_cell(e['enterprise'])} | "
                         f"{money(Decimal(e['amount']))} | {md_cell(e['note'])} |")

    rows = budget_status(entries, budgets, month)
    if rows:
        lines += ["", "## Budget status", "",
                  "| Category | Budget | Spent | Left | Status |", "|---|---:|---:|---:|---|"]
        for row in rows:
            lines.append(f"| {md_cell(row['category'])} | {money(row['budget'])} | {money(row['spent'])} | "
                         f"{money(row['remaining'])} | {row['state']} |")
    return "\n".join(lines) + "\n"


# ---------- command line ----------

def add_filter_arguments(parser):
    parser.add_argument("--month", help="YYYY-MM")
    parser.add_argument("--from", dest="start", help="first date, YYYY-MM-DD")
    parser.add_argument("--to", dest="end", help="last date, YYYY-MM-DD")
    parser.add_argument("--category")
    parser.add_argument("--enterprise")
    parser.add_argument("--type", dest="kind", choices=KINDS)


def build_parser():
    parser = argparse.ArgumentParser(description="Farm bookkeeping ledger.")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="record income or an expense")
    add.add_argument("kind", choices=KINDS)
    add.add_argument("amount")
    add.add_argument("--category", required=True, help="e.g. feed, seeds, labour, sales")
    add.add_argument("--enterprise", default="general", help="e.g. maize, poultry, cassava")
    add.add_argument("--note", default="")
    add.add_argument("--date", help="YYYY-MM-DD (default: today)")

    edit = sub.add_parser("edit", help="correct an existing entry")
    edit.add_argument("entry_id", type=int)
    edit.add_argument("--type", dest="kind", choices=KINDS)
    edit.add_argument("--amount")
    edit.add_argument("--category")
    edit.add_argument("--enterprise")
    edit.add_argument("--note")
    edit.add_argument("--date")

    delete = sub.add_parser("delete", help="remove an entry by id")
    delete.add_argument("entry_id", type=int)

    add_filter_arguments(sub.add_parser("list", help="show entries"))
    add_filter_arguments(sub.add_parser("summary", help="income, expenses and profit"))
    add_filter_arguments(sub.add_parser("monthly", help="profit for each month"))

    budget = sub.add_parser("budget", help="monthly spending limits per category")
    budget_sub = budget.add_subparsers(dest="budget_command", required=True)
    budget_set = budget_sub.add_parser("set", help="set or change a monthly limit")
    budget_set.add_argument("category")
    budget_set.add_argument("amount")
    budget_remove = budget_sub.add_parser("remove", help="delete a limit")
    budget_remove.add_argument("category")
    budget_check = budget_sub.add_parser("check", help="spending versus limits")
    budget_check.add_argument("--month", help="YYYY-MM (default: this month)")

    report = sub.add_parser("report", help="write a Markdown report for one month")
    report.add_argument("path", nargs="?", help="default: farm_report_YYYY-MM.md")
    report.add_argument("--month", help="YYYY-MM (default: this month)")

    sub.add_parser("undo", help="restore the ledger as it was before the last change")

    export = sub.add_parser("export", help="save entries to a CSV file")
    export.add_argument("path", nargs="?", default="farm_ledger.csv")
    add_filter_arguments(export)
   