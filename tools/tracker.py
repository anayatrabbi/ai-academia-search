#!/usr/bin/env python3
"""Applications you are working on or have sent (data/tracker.csv).

  set    add an application, or update the one with the same key
  list   print applications, with days left and days without news
  rules  keep a dated copy of the official rules, and see what changed
  sent   keep an untouched copy of what was sent, or list the copies
  record stages, feedback, result and follow-up drafts of one application
"""
import argparse
import csv
import io
import json
import sys
from datetime import date
from pathlib import Path

import records
from common import TRACKER, UserError, locked, parse_day, run, write_atomic

FIELDS = ["key", "title", "provider", "country", "status", "deadline", "submitted", "last_news", "url", "folder", "notes"]
OPEN = ("preparing", "submitted", "interview", "waitlisted", "admitted", "awarded")
FINAL = ("accepted", "rejected", "declined", "withdrawn", "no_response")
WAITING = ("submitted", "interview", "waitlisted")


def read_rows(path):
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != FIELDS:  # never show what is in it: --tracker could name any file
            raise UserError(f"{path} has unexpected columns. It is not an application list")
        rows = [dict(row) for row in reader]
        if any(None in row or None in row.values() for row in rows):
            raise UserError(f"{path} has a row with the wrong number of parts")
        return rows


def safe(value):
    """One line, and never a spreadsheet formula when opened in Excel."""
    value = " ".join(str(value).split())
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def write_rows(path, rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    write_atomic(path, out.getvalue())


def cmd_set(args):
    with locked(args.tracker):
        return set_row(args)


def set_row(args):
    fields = {name: getattr(args, name) for name in ("status", "title", "provider", "country", "deadline", "submitted", "url", "folder")}
    created, row = update(args.tracker, args.key, args.today, news=args.news, note=args.note, **fields)
    print(json.dumps({"created": created, **row}, ensure_ascii=False, indent=2))
    return 0


def update(path, key, today, news=False, note=None, unsend=False, **fields):
    """Add or change one application: (was it new, the saved row). The caller holds the lock.

    unsend: a status set back to "preparing" also removes the day it was sent.
    """
    rows = read_rows(path)
    row = next((r for r in rows if r["key"] == key), None)
    created = row is None
    if created:
        if not (fields.get("title") and fields.get("status")):
            raise UserError("a new application needs --title and --status")
        row = dict.fromkeys(FIELDS, "")
        row["key"] = key
        rows.append(row)
    for name in ("deadline", "submitted"):
        if fields.get(name) and not parse_day(fields[name]):
            raise UserError(f"--{name} must be YYYY-MM-DD")
    was = row["status"]
    for name, value in fields.items():
        if value:
            row[name] = safe(value)
    if unsend and row["status"] == "preparing":
        row["submitted"] = ""
    if row["status"] == "submitted" and not row["submitted"]:
        row["submitted"] = today.isoformat()
    changed = fields.get("status") and fields["status"] != was
    if fields.get("status") or news:
        row["last_news"] = today.isoformat()
    if note:
        entry = f"{today.isoformat()}: {' '.join(note.split())}"
        row["notes"] = f"{row['notes']} | {entry}" if row["notes"] else entry
    write_rows(path, rows)
    data = Path(path).resolve().parent
    if changed and data.name == "data" and Path(path).name == "tracker.csv":  # the project's own list: keep the history beside the documents
        records.add_stage(data.parent, key, row["status"], today)
    return created, row


def describe(row, today):
    due, news = parse_day(row["deadline"]), parse_day(row["last_news"])
    return {**row, "days_left": (due - today).days if due and row["status"] == "preparing" else None,
            "days_quiet": (today - news).days if news and row["status"] in WAITING else None}


def cmd_list(args):
    rows = [describe(r, args.today) for r in read_rows(args.tracker) if args.all or r["status"] in OPEN]
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    base = argparse.ArgumentParser(add_help=False)
    base.add_argument("--tracker", type=Path, default=TRACKER)
    base.add_argument("--today", type=date.fromisoformat, default=date.today())
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("set", parents=[base])
    p.add_argument("--key", required=True)
    p.add_argument("--status", choices=OPEN + FINAL)
    for name in ("title", "provider", "country", "deadline", "submitted", "url", "folder", "note"):
        p.add_argument(f"--{name}")
    p.add_argument("--news", action="store_true", help="heard from them today, status unchanged")
    p.set_defaults(func=cmd_set)
    p = sub.add_parser("list", parents=[base])
    p.add_argument("--all", action="store_true", help="include finished applications")
    p.set_defaults(func=cmd_list)
    dated = argparse.ArgumentParser(add_help=False)
    dated.add_argument("--today", type=date.fromisoformat, default=date.today())
    records.add_commands(sub, dated)
    args = parser.parse_args(argv)
    if getattr(args, "tracker", None) and args.tracker.suffix.casefold() != ".csv":
        raise UserError("--tracker must be a .csv file")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(run(main))
