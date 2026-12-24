"""Proof and results, kept inside documents/applications/<key>/.

  rules/     dated copies of the official rules, cleaned by page_guard.py
  sent/      untouched copies of what was sent, with fingerprints
  record.json  stages, feedback, result and follow-up drafts

These run through tracker.py, which needs no permission each time. So they only
read files from documents/ (rules also from the temp folder), never write over
a saved copy, and only ever write inside one application folder or the temp folder.
"""
import difflib
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

import page_guard
from common import KEPT, ROOT, UserError, is_web_url, locked, read_json, write_atomic
from page_decode import decode_page

MAX_BYTES = 25_000_000
MAX_FOLLOWUPS = 2
RESULTS = ("admitted", "awarded", "accepted", "rejected", "declined", "withdrawn", "no_response")


def app_folder(root, key):
    """The folder of one application. A key is made from a web page's words, so it must be a plain name."""
    if (not isinstance(key, str) or not key or len(key) > 150 or any(c in key for c in '/\\:*?"<>|')
            or key.startswith(".") or key.endswith((".", " ")) or not key.isprintable()):
        raise UserError("this is not an application key")
    base = Path(root) / "documents" / "applications"
    for folder in (base / key, *(base / key / name for name in KEPT)):  # a link must not lead outside
        if folder.resolve() != base.resolve() / folder.relative_to(base):
            raise UserError(f"{folder} is a link to another place. Use a normal folder")
    return base / key


def inside(path, folder):
    return path.resolve().is_relative_to(folder.resolve())


def read_source(path, *folders, temp=False):
    path = Path(path)
    if not path.is_file():
        raise UserError(f"not a file: {path}")
    if not (any(inside(path, f) for f in folders) or (temp and page_guard._readable_input(path))) or page_guard._hardlinked(path):
        raise UserError(f"{path} is not in a folder this may read. Copy it into documents/applications/<key>/ first")
    if path.stat().st_size > MAX_BYTES:
        raise UserError(f"{path} is larger than {MAX_BYTES // 1_000_000} MB")
    return path.read_bytes()


def create(path, data):
    """Write a new file, never over an old one, and mark it read-only."""
    with open(path, "xb") as handle:
        handle.write(data)
    os.chmod(path, 0o444)


def next_path(folder, stem, suffix=""):
    number, path = 1, folder / f"{stem}{suffix}"
    while path.exists():
        number += 1
        path = folder / f"{stem}-{number}{suffix}"
    return path


def in_order(path):
    """2026-12-24, 2026-12-24-2, ... 2026-12-24-10."""
    name = path.stem if path.is_file() else path.name
    return name[:10], int(name[11:]) if name[11:].isdigit() else 1


# What was sent

def save_sent(root, key, files, today):
    folder = app_folder(root, key)
    if not files:
        raise UserError("name the files that were sent with --file")
    documents = Path(root) / "documents"
    contents = {}
    for path in map(Path, files):
        if path.name.casefold() in {n.casefold() for n in contents} or path.name.casefold() == "manifest.json":
            raise UserError(f"two files are called {path.name}, or a file is called manifest.json: rename one")
        contents[path.name] = read_source(path, documents)  # all read before anything is made
    with locked(folder / "record.json"):
        (folder / "sent").mkdir(parents=True, exist_ok=True)
        out = next_path(folder / "sent", today.isoformat())
        number = 1 + max((saved_number(p) for p in (folder / "sent").iterdir()), default=0)
        partial = folder / "sent" / f".partial-{out.name}"
        shutil.rmtree(partial, ignore_errors=True)
        try:
            partial.mkdir()
            for name, data in contents.items():
                create(partial / name, data)
            listed = [{"name": n, "bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in contents.items()]
            manifest = {"date": today.isoformat(), "number": number, "files": listed}
            create(partial / "manifest.json", (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            partial.rename(out)  # only a complete copy gets a date as its name
        except (OSError, UnicodeError) as exc:
            shutil.rmtree(partial, ignore_errors=True)
            raise UserError(f"nothing was saved: {exc}") from exc
    return out


def saved_number(folder):
    try:
        number = read_json(folder / "manifest.json").get("number")
    except (UserError, AttributeError):
        return 0
    return number if isinstance(number, int) else 0


def sent_copies(root, key):
    """Oldest first. "unchanged" is false when a file no longer matches its fingerprint."""
    folder = app_folder(root, key) / "sent"
    out = []
    for one in sorted((p for p in folder.glob("*") if p.is_dir() and not p.name.startswith(".")), key=lambda p: (saved_number(p), p.name)):
        try:
            manifest = read_json(one / "manifest.json")
            listed = [(one / Path(f["name"]).name, f["sha256"]) for f in manifest["files"]]
            same = {p.name for p in one.iterdir()} == {p.name for p, _ in listed} | {"manifest.json"} and all(p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == digest for p, digest in listed)
        except (UserError, KeyError, TypeError, OSError):
            listed, same = [], False
        out.append({"date": one.name[:10], "folder": str(one), "files": [str(p) for p, _ in listed], "unchanged": same})
    return out


# Official rules

def save_rules(root, key, infile, url, today, changes=None):
    folder = app_folder(root, key)
    if not is_web_url(url):
        raise UserError("--url must be the web address of the page")
    if changes is not None:
        changes = Path(changes)
        if not (page_guard._inside_temp(changes) and page_guard._inside_temp(changes.parent)) or page_guard._inside_repo(changes.resolve()):
            raise UserError("--changes must be a file in the temp folder")
    data = read_source(infile, Path(root) / "documents", temp=True)
    warning, suffix = "", ".pdf"
    if not data.startswith(b"%PDF"):
        text, findings = page_guard.guard(decode_page(data), "auto")
        warning, suffix = findings["verdict"], ".txt"
        if not text:
            raise UserError(f"nothing was saved: there is no readable text. {warning}")
        data = (text + "\n").encode("utf-8", "replace")
    with locked(folder / "record.json"):
        history = folder / "rules" / hashlib.sha256(url.encode("utf-8", "replace")).hexdigest()[:8]
        history.mkdir(parents=True, exist_ok=True)
        if not (history / "address.txt").exists():
            create(history / "address.txt", (url + "\n").encode("utf-8", "replace"))
        older = sorted((p for p in history.iterdir() if p.suffix in (".txt", ".pdf") and p.name != "address.txt"), key=lambda p: (p.stat().st_mtime_ns, in_order(p)))  # in the order of saving
        result = {"status": "first copy", "added": 0, "removed": 0, "warning": warning}
        if older:
            previous = older[-1].read_bytes()
            if previous == data:
                return {**result, "status": "same", "saved": str(older[-1])}
            result["status"] = "changed"
            if suffix == ".txt" and older[-1].suffix == ".txt":
                lines = list(difflib.unified_diff(previous.decode("utf-8", "replace").splitlines(), data.decode("utf-8").splitlines(),
                                                  older[-1].name, today.isoformat(), n=1, lineterm=""))
                result.update(added=sum(l.startswith("+") for l in lines[2:]), removed=sum(l.startswith("-") for l in lines[2:]))
                if changes is not None:
                    write_atomic(changes, "\n".join([url, *lines]) + "\n")
                    result["changes"] = str(changes)
        path = next_path(history, today.isoformat(), suffix)
        create(path, data)
    return {**result, "saved": str(path)}


# The record of one application

EMPTY = {"stages": [], "feedback": [], "result": None, "followups": []}


def read_record(root, key):
    path = app_folder(root, key) / "record.json"
    if not path.exists():
        return {name: list(v) if isinstance(v, list) else v for name, v in EMPTY.items()}
    record = read_json(path)
    if not isinstance(record, dict) or not all(isinstance(record.get(n), list) for n in ("stages", "feedback", "followups")):
        raise UserError(f"{path} is damaged. It was not changed")
    return record


def _change(root, key, edit):
    folder = app_folder(root, key)
    with locked(folder / "record.json"):
        record = read_record(root, key)
        edit(record)
        write_atomic(folder / "record.json", json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    return record


def add_stage(root, key, status, today):
    """Called for every new status. A record that cannot be written never stops the status from being saved."""
    def edit(record):
        record["stages"].append({"date": today.isoformat(), "stage": status})
        record["result"] = status if status in RESULTS else None
    try:
        _change(root, key, edit)
    except (UserError, OSError) as exc:
        print(f"warning: the status is saved, but the application record was not: {exc}", file=sys.stderr)


def add_feedback(root, key, text, today):
    if not text.strip():
        raise UserError("--feedback is empty")
    return _change(root, key, lambda r: r["feedback"].append({"date": today.isoformat(), "text": text.strip()}))


def save_followup(root, key, draft, today):
    folder = app_folder(root, key)
    data = read_source(draft, Path(root) / "documents", temp=True)
    with locked(folder / "record.json"):
        count = len(read_record(root, key)["followups"])
        if count >= MAX_FOLLOWUPS:
            raise UserError(f"there are already {MAX_FOLLOWUPS} follow-up drafts. Do not send more")
        (folder / "followups").mkdir(parents=True, exist_ok=True)
        path = next_path(folder / "followups", f"followup-{count + 1}", ".md")
        create(path, data)
        _change(root, key, lambda r: r["followups"].append({"date": today.isoformat(), "file": path.name}))
    return path


# Command line, added to tracker.py

def add_commands(sub, today_args):
    def command(name, func, about):
        p = sub.add_parser(name, parents=[today_args], help=about)
        p.add_argument("--key", required=True)
        p.set_defaults(func=func)
        return p

    p = command("rules", cmd_rules, "keep a dated copy of an official page or PDF")
    p.add_argument("--in", dest="infile", type=Path, required=True)
    p.add_argument("--url", required=True)
    p.add_argument("--changes", type=Path, help="write what changed to this file in the temp folder")
    command("sent", cmd_sent, "keep what was sent (--file), or list the copies").add_argument("--file", type=Path, action="append")
    p = command("record", cmd_record, "stages, feedback and result")
    p.add_argument("--feedback")
    p.add_argument("--followup", type=Path, help="keep a follow-up draft, at most two")


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def cmd_rules(args):
    show(save_rules(ROOT, args.key, args.infile, args.url, args.today, args.changes))
    return 0


def cmd_sent(args):
    if args.file:
        print(f"saved={save_sent(ROOT, args.key, args.file, args.today)}")
    else:
        show(sent_copies(ROOT, args.key))
    return 0


def cmd_record(args):
    if args.feedback is not None:
        add_feedback(ROOT, args.key, args.feedback, args.today)
    if args.followup:
        print(f"saved={save_followup(ROOT, args.key, args.followup, args.today)}")
    show(read_record(ROOT, args.key))
    return 0
