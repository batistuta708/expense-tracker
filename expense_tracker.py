#!/usr/bin/env python3
"""
Expense Tracker - single file CLI app
Features:
 - Store expenses in JSON (expenses.json)
 - Export to CSV
 - Show summaries and plots (matplotlib)
 - Optional Firebase sync (requires firebase_admin and service account)
"""

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import datetime, date
from pathlib import Path
from typing import List, Dict, Any

import matplotlib.pyplot as plt

DATA_FILE = Path("expenses.json")
DATE_FORMAT = "%Y-%m-%d"  # ISO-like: 2025-08-09


# -----------------------
# Data layer
# -----------------------
def load_expenses() -> List[Dict[str, Any]]:
    if not DATA_FILE.exists():
        return []
    with DATA_FILE.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_expenses(expenses: List[Dict[str, Any]]):
    with DATA_FILE.open("w", encoding="utf-8") as f:
        json.dump(expenses, f, ensure_ascii=False, indent=2)


def export_csv(expenses: List[Dict[str, Any]], csv_path: Path):
    keys = ["id", "date", "amount", "category", "note"]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        for e in expenses:
            writer.writerow({k: e.get(k, "") for k in keys})


# -----------------------
# Business logic
# -----------------------
def add_expense(amount: float, category: str, dt: date, note: str = ""):
    expenses = load_expenses()
    new_id = (max([e.get("id", 0) for e in expenses]) + 1) if expenses else 1
    entry = {
        "id": new_id,
        "date": dt.strftime(DATE_FORMAT),
        "amount": float(amount),
        "category": category,
        "note": note,
    }
    expenses.append(entry)
    save_expenses(expenses)
    print(f"Added: {entry}")


def list_expenses(expenses: List[Dict[str, Any]], start=None, end=None, category=None):
    def in_range(dstr):
        d = datetime.strptime(dstr, DATE_FORMAT).date()
        if start and d < start:
            return False
        if end and d > end:
            return False
        return True

    filtered = [e for e in expenses if in_range(e["date"]) and (category is None or e["category"] == category)]
    if not filtered:
        print("No expenses found for the given filters.")
        return
    for e in sorted(filtered, key=lambda x: x["date"]):
        print(f'{e["id"]:3} | {e["date"]} | {e["category"]:<12} | {e["amount"]:8.2f} | {e["note"]}')


def summarize(expenses: List[Dict[str, Any]]):
    total = sum(e["amount"] for e in expenses)
    by_cat = defaultdict(float)
    for e in expenses:
        by_cat[e["category"]] += e["amount"]
    print(f"Total expenses: {total:.2f}")
    print("By category:")
    for cat, amt in sorted(by_cat.items(), key=lambda x: -x[1]):
        print(f"  {cat:<12} {amt:10.2f}")


# -----------------------
# Charts (matplotlib)
# -----------------------
def plot_pie_by_category(expenses: List[Dict[str, Any]]):
    by_cat = defaultdict(float)
    for e in expenses:
        by_cat[e["category"]] += e["amount"]
    labels = list(by_cat.keys())
    sizes = list(by_cat.values())
    if not sizes:
        print("No data to plot.")
        return
    plt.figure(figsize=(6, 6))
    plt.pie(sizes, labels=labels, autopct="%1.1f%%", startangle=140)
    plt.title("Expenses by Category")
    plt.axis("equal")
    plt.show()


def plot_time_series(expenses: List[Dict[str, Any]]):
    # daily totals
    daily = defaultdict(float)
    for e in expenses:
        d = datetime.strptime(e["date"], DATE_FORMAT).date()
        daily[d] += e["amount"]
    if not daily:
        print("No data to plot.")
        return
    dates = sorted(daily.keys())
    totals = [daily[d] for d in dates]
    plt.figure(figsize=(10, 4))
    plt.plot(dates, totals, marker="o")
    plt.title("Daily Expense Totals")
    plt.xlabel("Date")
    plt.ylabel("Amount")
    plt.grid(True)
    plt.tight_layout()
    plt.show()


# -----------------------
# Optional: Firebase sync (requires setup)
# -----------------------
# NOTE: To use this you must: create a Firebase project, enable Cloud Firestore
# or Realtime DB, create a service account, download its JSON key, and install:
#   pip install firebase-admin
#
# Replace 'path/to/serviceAccountKey.json' with your downloaded key path.
# This snippet assumes use of Firestore.
def firebase_upload(expenses: List[Dict[str, Any]], service_account_json: str):
    try:
        import firebase_admin
        from firebase_admin import credentials, firestore
    except ImportError:
        print("firebase_admin not installed. Run: pip install firebase-admin")
        return

    cred = credentials.Certificate(service_account_json)
    firebase_admin.initialize_app(cred)
    db = firestore.client()
    col = db.collection("expenses")
    # simple strategy: clear and re-upload (small datasets only)
    docs = col.stream()
    for d in docs:
        d.reference.delete()
    for e in expenses:
        col.add(e)
    print("Uploaded to Firebase Firestore (collection: expenses).")


def firebase_download(service_account_json: str) -> List[Dict[str, Any]]:
    try:
        import firebase_admin
        from firebase_admin import credentials, firestore
    except ImportError:
        print("firebase_admin not installed. Run: pip install firebase-admin")
        return []

    cred = credentials.Certificate(service_account_json)
    firebase_admin.initialize_app(cred)
    db = firestore.client()
    col = db.collection("expenses")
    docs = col.stream()
    result = []
    for d in docs:
        payload = d.to_dict()
        # ensure fields match our format
        result.append(payload)
    save_expenses(result)
    print(f"Downloaded {len(result)} expenses from Firebase and saved to {DATA_FILE}")
    return result


# -----------------------
# CLI
# -----------------------
def parse_date(s: str):
    try:
        return datetime.strptime(s, DATE_FORMAT).date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"Date '{s}' must be in YYYY-MM-DD format")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="expense_tracker", description="Simple Expense Tracker")
    sub = parser.add_subparsers(dest="cmd")

    p_add = sub.add_parser("add", help="Add an expense")
    p_add.add_argument("amount", type=float)
    p_add.add_argument("category", type=str)
    p_add.add_argument("--date", type=parse_date, default=date.today(), help="YYYY-MM-DD")
    p_add.add_argument("--note", type=str, default="")

    p_list = sub.add_parser("list", help="List expenses")
    p_list.add_argument("--start", type=parse_date, default=None)
    p_list.add_argument("--end", type=parse_date, default=None)
    p_list.add_argument("--category", type=str, default=None)

    p_export = sub.add_parser("export", help="Export to CSV")
    p_export.add_argument("path", type=str)

    p_sum = sub.add_parser("summary", help="Show summary totals")

    p_plot = sub.add_parser("plot", help="Show charts")
    p_plot.add_argument("which", choices=["pie", "ts"], help="pie (by category) or ts (time series)")

    p_sync_up = sub.add_parser("sync-up", help="Upload local data to Firebase (firestore)")
    p_sync_up.add_argument("service_account", help="Path to Firebase service account JSON")

    p_sync_down = sub.add_parser("sync-down", help="Download data from Firebase and overwrite local file")
    p_sync_down.add_argument("service_account", help="Path to Firebase service account JSON")

    args = parser.parse_args(argv)

    if args.cmd == "add":
        add_expense(args.amount, args.category, args.date, args.note)
        return

    expenses = load_expenses()

    if args.cmd == "list":
        list_expenses(expenses, start=args.start, end=args.end, category=args.category)
    elif args.cmd == "export":
        export_csv(expenses, Path(args.path))
        print(f"Exported to {args.path}")
    elif args.cmd == "summary":
        summarize(expenses)
    elif args.cmd == "plot":
        if args.which == "pie":
            plot_pie_by_category(expenses)
        else:
            plot_time_series(expenses)
    elif args.cmd == "sync-up":
        firebase_upload(expenses, args.service_account)
    elif args.cmd == "sync-down":
        firebase_download(args.service_account)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
