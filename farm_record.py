"""Farm bookkeeping: record income and expenses, then see profit by month,
category (feed, seeds, labour...) and enterprise (maize, poultry, cassava...).

Usage:
    python farm_ledger.py add expense 45000 --category feed --enterprise poultry --note "50 bags"
    python farm_ledger.py add income 120000 --category sales --enterprise maize --date 2026-12-05
    python farm_ledger.py list --month 2026-12
    python farm_ledger.py summary
    python farm_ledger.py delete 3
    python farm_ledger.py export --month 2026-12 report.csv

Data is saved to farm_ledger.json in the current folder.
"""

import argparse
import csv
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

DATA_FILE = Path("farm_ledger.json")
CURRENCY = ""  # put your symbol here if you like, for example "N" or "NGN "
KINDS = ("income", "expense")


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


def parse_day(text):
    """Turn '2026-12-05' into a date. Future dates are not allowed."""
    try:
        day = date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"'{text}' is not a valid date. Use YYYY-MM-DD.")
    if day > date.today():
        raise ValueError("Date cannot be in the future.")
    return day


def parse_month(text):
    """Check a month like '2026-12' and return it unchanged."""
    try:
        date.fromisoformat(f"{text}-01")
    except ValueError:
        raise ValueError(f"'{text}' is not a valid month. Use YYYY-MM.")
    return text


# ---------- storage ----------

def load_entries(path=DATA_FILE):
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        raise SystemExit(f"{path} is corrupted. Fix it or restore a backup.")


def save_entries(entries, path=DATA_FILE):
    path.write_text(json.dumps(entries, indent=2))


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


def delete_entry(entries, entry_id):
    for entry in entries:
        if entry["id"] == entry_id:
            entries.remove(entry)
            return entry
    raise ValueError(f"No entry with id {entry_id}.")


def select_month(entries, month=None):
    if month is None:
        return list(entries)
    parse_month(month)
    return [e for e in entries if e["date"].startswith(month)]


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


def export_csv(entries, path):
    fields = ["id", "date", "type", "amount", "category", "enterprise", "note"]
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(sorted(entries, key=lambda x: (x["date"], x["id"])))


# ---------- command line ----------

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

    lst = sub.add_parser("list", help="show entries")
    lst.add_argument("--month", help="YYYY-MM")

    summ = sub.add_parser("summary", help="income, expenses and profit")
    summ.add_argument("--month", help="YYYY-MM")

    delete = sub.add_parser("delete", help="remove an entry by id")
    delete.add_argument("entry_id", type=int)

    export = sub.add_parser("export", help="save entries to a CSV file")
    export.add_argument("path", nargs="?", default="farm_ledger.csv")
    export.add_argument("--month", help="YYYY-MM")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    entries = load_entries()

    try:
        if args.command == "add":
            day = parse_day(args.date) if args.date else None
            entry = add_entry(entries, args.kind, parse_amount(args.amount),
                              args.category, args.enterprise, args.note, day)
            save_entries(entries)
            print(f"Saved #{entry['id']}: {entry['type']} {money(Decimal(entry['amount']))} "
                  f"({entry['category']}, {entry['enterprise']}) on {entry['date']}")
        elif args.command == "delete":
            entry = delete_entry(entries, args.entry_id)
            save_entries(entries)
            print(f"Deleted #{entry['id']}: {entry['type']} {money(Decimal(entry['amount']))} on {entry['date']}")
        elif args.command == "list":
            print_entries(select_month(entries, args.month))
        elif args.command == "summary":
            print_summary(select_month(entries, args.month), args.month or "all time")
        elif args.command == "export":
            chosen = select_month(entries, args.month)
            export_csv(chosen, args.path)
            print(f"Exported {len(chosen)} entries to {args.path}")
    except ValueError as err:
        raise SystemExit(f"Error: {err}")


if __name__ == "__main__":
    main()