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

Filters (--month, --from, --to, --category, --enterprise, --type) work on
list, summary, monthly and export.

Data is saved to farm_ledger.json. Before every save the previous version is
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
CURRENCY = ""  # put your symbol here if you like, for example "N" or "NGN "
KINDS = ("income", "expense")
REQUIRED_FIELDS = ("id", "date", "type", "amount", "category", "enterprise", "note")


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


def save_entries(entries, path=DATA_FILE):
    """Back up the old file, then replace it in one step (safe against crashes)."""
    path = Path(path)
    if path.exists():
        shutil.copy2(path, backup_path(path))
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(entries, indent=2))
    os.replace(temp, path)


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

    export = sub.add_parser("export", help="save entries to a CSV file")
    export.add_argument("path", nargs="?", default="farm_ledger.csv")
    add_filter_arguments(export)
    return parser


def filtered(entries, args):
    return filter_entries(
        entries,
        month=args.month,
        start=parse_day(args.start, allow_future=True) if args.start else None,
        end=parse_day(args.end, allow_future=True) if args.end else None,
        category=args.category,
        enterprise=args.enterprise,
        kind=args.kind,
    )


def describe_filters(args):
    parts = []
    if args.month:
        parts.append(args.month)
    if args.start:
        parts.append(f"from {args.start}")
    if args.end:
        parts.append(f"to {args.end}")
    if args.category:
        parts.append(f"category={args.category}")
    if args.enterprise:
        parts.append(f"enterprise={args.enterprise}")
    if args.kind:
        parts.append(args.kind)
    return ", ".join(parts) or "all time"


def describe(entry):
    return f"#{entry['id']}: {entry['type']} {money(Decimal(entry['amount']))} ({entry['category']}, {entry['enterprise']}) on {entry['date']}"


def main(argv=None):
    args = build_parser().parse_args(argv)
    entries = load_entries()

    try:
        if args.command == "add":
            day = parse_day(args.date) if args.date else None
            entry = add_entry(entries, args.kind, parse_amount(args.amount),
                              args.category, args.enterprise, args.note, day)
            save_entries(entries)
            print("Saved " + describe(entry))
        elif args.command == "edit":
            entry = edit_entry(
                entries, args.entry_id, kind=args.kind,
                amount=parse_amount(args.amount) if args.amount is not None else None,
                category=args.category, enterprise=args.enterprise, note=args.note,
                day=parse_day(args.date) if args.date else None,
            )
            save_entries(entries)
            print("Updated " + describe(entry))
        elif args.command == "delete":
            entry = delete_entry(entries, args.entry_id)
            save_entries(entries)
            print("Deleted " + describe(entry))
        elif args.command == "list":
            print_entries(filtered(entries, args))
        elif args.command == "summary":
            print_summary(filtered(entries, args), describe_filters(args))
        elif args.command == "monthly":
            print_monthly(filtered(entries, args), describe_filters(args))
        elif args.command == "export":
            chosen = filtered(entries, args)
            export_csv(chosen, args.path)
            print(f"Exported {len(chosen)} entries to {args.path}")
    except ValueError as err:
        raise SystemExit(f"Error: {err}")


if __name__ == "__main__":
    main()