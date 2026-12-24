#!/usr/bin/env python3
"""The screens, on this computer only. Start it with start.bat (Windows) or start.command (Mac).

It listens on 127.0.0.1, answers only its own address, needs a secret made at
start for anything private, serves a fixed list of files, and cannot run
commands. It saves through the same Python functions the AI uses.
"""
import argparse
import hashlib
import hmac
import json
import re
import secrets
import sys
import threading
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import ics_file
import more_screens
import tracker
from common import ROOT, UserError, is_web_url, locked, parse_day, read_json, run, slugify
from guide_view import guide_view
from opportunities import load, next_due
from plan_data import REFEREE_STATUS, PAPER_STATUS, guide_steps, read_store, set_paper, set_referee, sync_guide, tick, tick_early
from timeline import read_guides, ruled_out, timeline, today_view
from tracker import OPEN, read_rows

WEB = Path(__file__).resolve().parent / "web"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css"),
         "/en.json": ("en.json", "application/json"), "/bn.json": ("bn.json", "application/json")}
HEADERS = {"Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; "
                                      "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
           "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}
MAX_BODY = 4096
PORT = 8765


# What the screens show. Read again for every request, so changes by Claude appear.

def version(root, today):
    paths = [*sorted((root / "data").glob("*.[jc]s*")), root / "profile" / "profile.md",
             *sorted((root / "documents" / "applications").glob("*/guide.*"))]
    seen = [today.isoformat()]
    for path in paths:
        try:
            info = path.stat()
        except OSError:
            continue
        seen.append(f"{path}:{info.st_mtime_ns}:{info.st_size}")
    return hashlib.sha256("\n".join(seen).encode("utf-8", "replace")).hexdigest()[:16]


def language(root):
    """The screens' language, from the report language in the profile. English when in doubt."""
    try:
        text = (root / "profile" / "profile.md").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return "en"
    match = re.search(r"^[-*] \*\*Report language(?::\*\*|\*\*:)[ \t]*(\S+)", text, re.M)
    return "bn" if match and match[1].casefold().strip(".,;") in ("bn", "bangla", "bengali", "বাংলা") else "en"


def goal(root):
    try:
        text = (root / "profile" / "profile.md").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    found = {}
    for name, label in (("degree", "Degree wanted"), ("subjects", "Subjects"), ("start", "Start")):
        match = re.search(rf"^- \*\*{label}:\*\*[ \t]*(.+)$", text, re.M)
        value = match[1].strip() if match else ""
        found[name] = "" if value.casefold() == "not given" else value[:120]
    return found if any(found.values()) else None


def options(root, today, guides):
    doc = load(root / "data" / "opportunities.json")
    rows = {r["key"]: r for r in read_rows(root / "data" / "tracker.csv")}
    events = timeline(root, today)["events"]  # the same dates as on Today
    out = []
    for key in {**doc["items"], **rows}:
        item, row = doc["items"].get(key, {}), rows.get(key, {})
        failed = [g.get("note") for g in (item.get("gates") or {}).values() if g.get("verdict") == "FAIL"]
        if row and not (failed and row["status"] == "preparing"):
            status = row["status"]
        elif failed:
            status = "cannot_apply"
        elif item["status"] == "closed":
            status = "closed"
        elif item["status"] in ("unreachable", "check_manually"):
            status = "unreachable"
        else:
            status = "not_started"
        dates = [e for e in events if e["key"] == key and e["kind"] in ("act_by", "deadline", "saved_deadline")]
        ahead = [e for e in dates if not e["done"] and not e["passed"]]
        event = ahead[0] if ahead else next((e for e in reversed(dates) if e["kind"] == "deadline"), None)
        if event:
            due = parse_day(event["date"])
        else:  # closed, finished or ruled out: there is nothing left to do by a date
            due = next_due(item, today) or parse_day(item.get("deadline")) or parse_day(row.get("deadline"))
        url = item.get("url") or row.get("url")
        number = doc["last_ranking"].index(key) + 1 if key in doc["last_ranking"] else None
        guide = guides.get(key, {})
        kind = event["kind"] if event else None
        early = kind == "act_by" and event["date"] != item.get("deadline")
        of_item = bool(due) and parse_day(item.get("deadline")) == due
        note = item.get("act_by_note") if kind == "act_by" else item.get("deadline_note") if of_item else None
        if kind == "saved_deadline":
            note = event["what"]
        elif kind != "act_by" and due and parse_day(guide.get("deadline")) == due:
            note = note or guide.get("deadline_note")  # often the only place with the time of day
        checked = item.get("checked") if item.get("source_type") == "official" else None
        if event:
            checked = (checked if of_item or kind == "act_by" else guide.get("prepared")) if event["confirmed"] else None
        out.append({"key": key, "title": item.get("title") or row.get("title") or key,
                    "place": ", ".join(v for v in (item.get("provider") or row.get("provider"), item.get("country") or row.get("country")) if v),
                    "score": item.get("score") if item.get("status") == "ranked" else None, "verdict": item.get("verdict"),
                    "funding": item.get("funding") or "unknown", "funding_note": item.get("funding_note"),
                    "date": due.isoformat() if due else None, "days_left": (due - today).days if due else None,
                    "early": early, "date_note": note,
                    "checked": checked if parse_day(checked) else None,
                    "url": url if is_web_url(url) else None, "status": status, "why_not": failed[0] if failed else None,
                    "has_guide": key in guides,
                    # Only our own words and numbers are copied: even a key is made from a web page's words.
                    "command": f"/guide {number}" if number else "/rank"})
    order = {"cannot_apply": 2, "closed": 3}
    out.sort(key=lambda o: (order.get(o["status"], 1 if o["score"] is None else 0), -(o["score"] or 0), o["date"] or "9999", o["title"]))
    return out, rows


def early_done(root, today):
    """Early dates the student ticked, so a tick can be undone."""
    progress, items = read_store(root, "progress"), load(root / "data" / "opportunities.json")["items"]
    return [{"key": key, "title": item.get("title") or key, "date": item["act_by"], "what": item.get("act_by_note")}
            for key, item in items.items() if parse_day(item.get("act_by")) and progress.get(key, {}).get("early_done") == item["act_by"]]


def steps_to_show(root, guides, rows):
    """Every guide step of an open application, so a tick can always be seen and undone."""
    progress = read_store(root, "progress")
    items = load(root / "data" / "opportunities.json")["items"]
    out = []
    for key, guide in guides.items():
        row = rows.get(key)
        if (row and row["status"] not in OPEN) or ruled_out(items.get(key, {}), row):
            continue
        title = (row or {}).get("title") or guide.get("title") or key
        sent = bool(row) and row["status"] != "preparing"
        for step in guide_steps(progress, key, guide):
            if sent and not step["after_deadline"] and not step["done"]:
                continue  # it was sent: preparing is over
            out.append({"key": key, "title": title, "step": step["id"], "what": step["title"], "date": step["finish_by"],
                        "when": step["when"], "done": step["done"]})
    return sorted(out, key=lambda s: s["date"] or "9999")


def dated_events(root, today, guides):
    """The timeline for the screen. A time of day is attached only to the date it was written for."""
    items = load(root / "data" / "opportunities.json")["items"]
    out = []
    for event in timeline(root, today)["events"]:
        item, guide, note = items.get(event["key"], {}), guides.get(event["key"], {}), None
        if event["kind"] == "deadline":
            due = parse_day(event["date"])
            note = item.get("deadline_note") if parse_day(item.get("deadline")) == due else None
            if not note and parse_day(guide.get("deadline")) == due:
                note = guide.get("deadline_note")
        out.append({**event, "note": note if isinstance(note, str) else None})
    return out


def set_status(root, today, key, status):
    """A status button on the Guide screen. Saved by the same code the AI uses."""
    if not isinstance(key, str) or status not in tracker.OPEN + tracker.FINAL:
        raise UserError("no such option or status")
    path = root / "data" / "tracker.csv"
    with locked(path):
        item = load(root / "data" / "opportunities.json")["items"].get(key, {})
        guide = read_guides(root)[0].get(key)
        old = next((r for r in tracker.read_rows(path) if r["key"] == key), None)
        if not (item or guide or old):
            raise UserError("no such option")
        fields = {"status": status}
        if not old:
            guide = guide or {}
            final = next((e for e in timeline(root, today)["events"] if e["key"] == key and e["kind"] == "deadline"), None)
            text = lambda name: next((v for v in (item.get(name), guide.get(name)) if isinstance(v, str) and v), None)
            fields.update(title=text("title") or key, provider=text("provider"), country=text("country"),
                          url=item.get("url") if is_web_url(item.get("url")) else None,
                          deadline=final["date"] if final and final["confirmed"] else None,  # never an unconfirmed date
                          folder=f"documents/applications/{key}" if guide else None)
        tracker.update(path, key, today, unsend=True, **fields)


def known_keys(root):
    return (load(root / "data" / "opportunities.json")["items"].keys() | read_guides(root)[0].keys()
            | {r["key"] for r in tracker.read_rows(root / "data" / "tracker.csv")})


def mark_paper(root, ident, status):
    if not isinstance(ident, str) or status not in PAPER_STATUS:
        raise UserError("no such paper or status")
    with locked(root / "data" / "papers.json"):
        guides = read_guides(root)[0]
        paper = next((p for p in more_screens.papers(root, guides) if p["id"] == ident), None)
        if not paper:
            raise UserError("no such paper")
        for key in paper["unsaved"]:  # a guide that was never saved: keep its link to the paper
            sync_guide(root, key, guides[key])
        set_paper(root, paper["name"], status)


def referee_change(root, today, data):
    """A new person, or where one person is with one application."""
    ident, name, role, key, status = (data.get(f) for f in ("id", "name", "role", "key", "status"))
    short = lambda v: isinstance(v, str) and v.strip() and len(v) <= 120
    with locked(root / "data" / "referees.json"):
        if ident is None:
            if not short(name) or (role and not short(role)):
                raise UserError("a name of at most 120 letters is needed")
            if slugify(name.strip()) in read_store(root, "referees"):
                raise UserError("a person with this name is already listed")  # never write over them
        else:
            person = read_store(root, "referees").get(ident) if isinstance(ident, str) else None
            if not person or not isinstance(key, str) or status not in REFEREE_STATUS or key not in known_keys(root):
                raise UserError("no such referee, application or status")
            name, role = person["name"], None
        if (key is None) != (status is None) or (key is not None and
                                                 (not isinstance(key, str) or key not in known_keys(root) or status not in REFEREE_STATUS)):
            raise UserError("an application and a status go together")
        set_referee(root, name.strip(), today, role and role.strip(), key, status, ident)


def build_state(root, today):
    base = {"date": today.isoformat(), "version": version(root, today), "goal": goal(root), "language": language(root),
            "words": read_json(Path(__file__).resolve().parent / "words.json")["words"], "commands": more_screens.commands()}
    try:
        guides, _ = read_guides(root)
        found, rows = options(root, today, guides)
        view = today_view(root, today)
        view["steps"] = steps_to_show(root, guides, rows)
        ticked = early_done(root, today)
        events = [{k: v for k, v in e.items() if k != "url"} for e in dated_events(root, today, guides)]
        shown = {key: guide_view(root, key, guide) for key, guide in guides.items()}
        by_key = {o["key"]: o for o in found}
        finals = {}
        for event in events:
            if event["kind"] in ("deadline", "saved_deadline"):
                finals.setdefault(event["key"], []).append(event["passed"])
        late = {k for k, passed in finals.items() if all(passed) and rows.get(k, {}).get("status", "preparing") == "preparing"}
        rest = {"papers": more_screens.shown_papers(root, guides, rows, by_key, late), "referees": more_screens.referees(root, by_key),
                "about": more_screens.about(root)}
        json.dumps([found, view, events, shown, rest], allow_nan=False)  # a browser cannot read NaN
    except Exception as exc:  # a hand-edited file can break in many ways; say so and change nothing
        print(f"damaged data: {exc!r}", file=sys.stderr)
        where = re.search(r"(opportunities\.json|tracker\.csv|progress\.json|papers\.json|referees\.json)", str(exc))
        return {**base, "damaged": where[1] if where else ""}  # empty: we do not know which file
    rejected = [r for r in rows.values() if r["status"] == "rejected" and parse_day(r["last_news"])
                and (today - parse_day(r["last_news"])).days <= 14]
    open_option = next((o["key"] for o in found if o["status"] == "not_started" and (o["days_left"] is None or o["days_left"] >= 0)), None)
    return {**base, "first_start": not (root / "profile" / "profile.md").is_file() and not found, "options": found, "today": view, "early_done": ticked, "events": events, "guides": shown, **rest,
            "rejected": rejected[-1]["title"] if rejected else None, "next_option": open_option}


# The server

class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "AcademicSearch", ""
    timeout = 10

    def log_message(self, *args):
        pass

    def end_headers(self):
        for name, value in HEADERS.items():
            self.send_header(name, value)
        super().end_headers()

    def send(self, status, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8", "replace")
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def ours(self):
        """Our own address only: stops other names that point here (DNS rebinding)."""
        port = self.server.server_port
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def secret(self):
        given = str(self.headers.get("X-Token") or "")
        return hmac.compare_digest(given.encode("utf-8", "replace"), self.server.token.encode())

    def do_GET(self):
        if not self.ours():
            return self.send(403, {"error": "forbidden"})
        if self.path in FILES:
            name, kind = FILES[self.path]
            return self.send(200, (WEB / name).read_bytes(), kind)
        if self.path not in ("/api/state", "/api/version", "/api/calendar"):
            return self.send(404, {"error": "not found"})
        if not self.secret():
            return self.send(403, {"error": "forbidden"})
        root, today = self.server.root, self.server.today or date.today()
        if self.path == "/api/version":
            return self.send(200, {"version": version(root, today)})
        if self.path == "/api/calendar":
            try:
                text = ics_file.render(dated_events(root, today, read_guides(root)[0]), today)
                return self.send(200, text.encode("utf-8", "replace"), "text/calendar")
            except Exception as exc:  # damaged data: the screen says so
                print(f"no calendar: {exc!r}", file=sys.stderr)
                return self.send(400, {"error": "no calendar"})
        return self.send(200, build_state(root, today))

    def do_POST(self):
        length = self.headers.get("Content-Length") or "0"
        length = int(length) if re.fullmatch(r"[0-9]{1,9}", length) else -1
        # Read before answering, or Windows may drop the answer. Never more than a little.
        raw = self.rfile.read(min(length, 1_000_000)) if length > 0 else b""
        origin = self.headers.get("Origin")
        starting = self.path == "/api/start"  # the only request made before the browser has the secret
        if (not self.ours() or not (starting or self.secret()) or (origin is not None and origin != f"http://{self.headers.get('Host')}")
                or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none")):
            return self.send(403, {"error": "forbidden"})
        if self.path not in ("/api/start", "/api/tick", "/api/early", "/api/open", "/api/status", "/api/paper", "/api/referee"):
            return self.send(404, {"error": "not found"})
        if length > MAX_BODY:
            return self.send(413, {"error": "too large"})
        try:
            if self.headers.get("Content-Type") != "application/json":
                raise UserError("not JSON")
            data = json.loads(raw)
            if starting:
                token = self.server.trade(data.get("code") if isinstance(data, dict) else None)
                return self.send(200, {"token": token}) if token else self.send(403, {"error": "forbidden"})
            if self.path == "/api/early":
                key, day = (data.get("key"), data.get("date")) if isinstance(data, dict) else (None, None)
                items = load(self.server.root / "data" / "opportunities.json")["items"]
                if not isinstance(key, str) or not isinstance(day, str) or items.get(key, {}).get("act_by") != day \
                        or not isinstance(data.get("done"), bool):
                    raise UserError("no such early date")
                tick_early(self.server.root, key, day, data["done"])
                return self.send(200, {"ok": True})
            if self.path == "/api/status":
                if not isinstance(data, dict):
                    raise UserError("key and status are needed")
                set_status(self.server.root, self.server.today or date.today(), data.get("key"), data.get("status"))
                return self.send(200, {"ok": True})
            if self.path in ("/api/paper", "/api/referee"):
                if not isinstance(data, dict):
                    raise UserError("details are needed")
                if self.path == "/api/paper":
                    mark_paper(self.server.root, data.get("id"), data.get("status"))
                else:
                    referee_change(self.server.root, self.server.today or date.today(), data)
                return self.send(200, {"ok": True})
            guides = read_guides(self.server.root)[0]
            key = data.get("key") if isinstance(data, dict) else None
            if not isinstance(key, str) or key not in guides:  # only names found on disk ever become part of a path
                raise UserError("no guide for this option")
            if self.path == "/api/open":
                page = self.server.root / "documents" / "applications" / key / "guide.html"
                if not page.is_file():
                    raise UserError("no guide page yet")
                self.server.opener(page.resolve().as_uri())
            else:
                if not isinstance(data.get("step"), str) or not isinstance(data.get("done"), bool):
                    raise UserError("step and done are needed")
                tick(self.server.root, key, data["step"], data["done"], self.server.today or date.today())
        except (UserError, ValueError, OSError, RecursionError, AttributeError, TypeError, KeyError) as exc:  # hand-edited files
            print(f"refused: {exc!r}", file=sys.stderr)
            return self.send(400, {"error": "not saved"})
        return self.send(200, {"ok": True})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, reusing an address would let two copies share one port.
    allow_reuse_address = sys.platform != "win32"

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # a closed tab is not a fault
            super().handle_error(request, address)

    def trade(self, given):
        """The secret for the code in the address, once. Others on a shared computer may see that address."""
        with self.lock:
            if not self.code or not hmac.compare_digest(str(given).encode("utf-8", "replace"), self.code.encode()):
                return None
            self.code = None
            return self.token


def make_server(root=ROOT, port=PORT, today=None, opener=webbrowser.open):
    try:
        server = Server(("127.0.0.1", port), Handler)
    except OSError:  # busy, perhaps a copy that is still open
        server = Server(("127.0.0.1", 0), Handler)
    server.root, server.today, server.opener = Path(root), today, opener
    server.token, server.code, server.lock = secrets.token_urlsafe(32), secrets.token_urlsafe(32), threading.Lock()
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT, help="project folder (default: this project)")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--today", type=date.fromisoformat)
    parser.add_argument("--no-browser", action="store_true", help="only print the address")
    args = parser.parse_args(argv)
    server = make_server(args.root, args.port, args.today)
    address = f"http://127.0.0.1:{server.server_port}/#key={server.code}"
    print("The app is running. Keep this window open. Close it to stop the app.", flush=True)
    if args.no_browser or not webbrowser.open(address):
        print(f"Open this address in your browser:\n{address}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    if sys.version_info < (3, 10):
        sys.exit("Please install Python 3.10 or newer from python.org, then start again.")
    sys.exit(run(main))
