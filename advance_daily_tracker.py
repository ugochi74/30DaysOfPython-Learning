"""Daily habit tracker: add, complete, list, and remove habits from the terminal.

Data is saved to habits.json in the current folder.

Usage:
    python habit_tracker.py add "morning workout"
    python habit_tracker.py done "morning workout"
    python habit_tracker.py list
    python habit_tracker.py remove "morning workout"
"""

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

DATA_FILE = Path("habits.json")


# ---------- storage ----------

def load_habits(path=DATA_FILE):
    """Return the list of habits from disk, or an empty list if no file yet."""
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        raise SystemExit(f"{path} is corrupted. Fix it or delete it and try again.")


def save_habits(habits, path=DATA_FILE):
    path.write_text(json.dumps(habits, indent=2))


# ---------- core logic ----------

def find_habit(habits, name):
    """Find a habit by name, ignoring upper/lower case. Return None if missing."""
    for habit in habits:
        if habit["name"].lower() == name.strip().lower():
            return habit
    return None


def add_habit(habits, name):
    name = name.strip()
    if not name:
        raise ValueError("Habit name cannot be empty.")
    if find_habit(habits, name):
        raise ValueError(f"Habit '{name}' already exists.")
    habit = {"name": name, "created": str(date.today()), "done_dates": []}
    habits.append(habit)
    return habit


def complete_habit(habits, name, day=None):
    habit = find_habit(habits, name)
    if habit is None:
        raise ValueError(f"No habit named '{name}'.")
    day = str(day or date.today())
    if day in habit["done_dates"]:
        raise ValueError(f"'{habit['name']}' is already marked done for {day}.")
    habit["done_dates"].append(day)
    habit["done_dates"].sort()
    return habit


def remove_habit(habits, name):
    habit = find_habit(habits, name)
    if habit is None:
        raise ValueError(f"No habit named '{name}'.")
    habits.remove(habit)
    return habit


def current_streak(habit, today=None):
    """Count consecutive days done, ending today (or yesterday if not done yet today)."""
    today = today or date.today()
    done = set(habit["done_dates"])
    day = today if str(today) in done else today - timedelta(days=1)
    streak = 0
    while str(day) in done:
        streak += 1
        day -= timedelta(days=1)
    return streak


# ---------- display ----------

def print_habits(habits):
    if not habits:
        print("No habits yet. Add one with: python habit_tracker.py add \"name\"")
        return
    today = str(date.today())
    for habit in habits:
        status = "done" if today in habit["done_dates"] else "not yet"
        streak = current_streak(habit)
        print(f"- {habit['name']:<25} today: {status:<8} streak: {streak} day(s)")


# ---------- command line ----------

def build_parser():
    parser = argparse.ArgumentParser(description="Track your daily habits.")
    sub = parser.add_subparsers(dest="command", required=True)

    for command, help_text in [
        ("add", "add a new habit"),
        ("done", "mark a habit done for today"),
        ("remove", "delete a habit"),
    ]:
        p = sub.add_parser(command, help=help_text)
        p.add_argument("name", help="habit name (use quotes if it has spaces)")

    sub.add_parser("list", help="show all habits and streaks")
    return parser


def main():
    args = build_parser().parse_args()
    habits = load_habits()

    try:
        if args.command == "add":
            habit = add_habit(habits, args.name)
            print(f"Added: {habit['name']}")
        elif args.command == "done":
            habit = complete_habit(habits, args.name)
            print(f"Nice! {habit['name']} done. Streak: {current_streak(habit)} day(s)")
        elif args.command == "remove":
            habit = remove_habit(habits, args.name)
            print(f"Removed: {habit['name']}")
        elif args.command == "list":
            print_habits(habits)
            return
    except ValueError as err:
        raise SystemExit(f"Error: {err}")

    save_habits(habits)


if __name__ == "__main__":
    main()