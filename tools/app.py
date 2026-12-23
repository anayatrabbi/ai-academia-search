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
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from common import ROOT, UserError, is_web_url, parse_day, read_json, run
from opportunities import load, next_due
from plan_data import guide_steps, read_store, tick
from timeline import read_guides, today_view
from tracker import OPEN, read_rows

WEB = Path(__file__).resolve().parent / "web"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css"),
         "/en.json": ("en.json", "application/json")}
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
    out = []
    for key in {**doc["items"], **rows}:
        item, row = doc["items"].get(key, {}), rows.get(key, {})
        failed = [g.get("note") for g in (item.get("gates") or {}).values() if g.get("verdict") == "FAIL"]
        if row:
            status = row["status"]
        elif failed:
            status = "cannot_apply"
        elif item["status"] == "closed":
            status = "closed"
        elif item["status"] in ("unreachable", "check_manually"):
            status = "unreachable"
        else:
            status = "not_started"
        due = next_due(item, today) or parse_day(item.get("deadline")) or parse_day(row.get("deadline"))
        url = item.get("url") or row.get("url")
        number = doc["last_ranking"].index(key) + 1 if key in doc["last_ranking"] else None
        early = bool(due) and due.isoformat() == item.get("act_by") and item.get("act_by") != item.get("deadline")
        guide = guides.get(key, {})
        note = item.get("act_by_note") if due and due.isoformat() == item.get("act_by") else item.get("deadline_note")
        if not early and due and parse_day(guide.get("deadline")) == due:
            note = note or guide.get("deadline_note")  # often the only place with the time of day
        out.append({"key": key, "title": item.get("title") or row.get("title") or key,
                    "place": ", ".join(v for v in (item.get("provider") or row.get("provider"), item.get("country") or row.get("country")) if v),
                    "score": item.get("score") if item.get("status") == "ranked" else None, "verdict": item.get("verdict"),
                    "funding": item.get("funding") or "unknown", "funding_note": item.get("funding_note"),
                    "date": due.isoformat() if due else None, "days_left": (due - today).days if due else None,
                    "early": early, "date_note": note,
                    "checked": item.get("checked") if item.get("source_type") == "official" else None,
                    "url": url if is_web_url(url) else None, "status": status, "why_not": failed[0] if failed else None,
                    "has_guide": key in guides and (root / "documents" / "applications" / key / "guide.html").is_file(),
                    # Only our own words and numbers are copied: even a key is made from a web page's words.
                    "command": f"/guide {number}" if number else "/rank"})
    order = {"cannot_apply": 2, "closed": 3}
    out.sort(key=lambda o: (order.get(o["status"], 1 if o["score"] is None else 0), -(o["score"] or 0), o["date"] or "9999", o["title"]))
    return out, rows


def steps_to_show(root, guides, rows):
    """Every guide step of an open application, so a tick can always be seen and undone."""
    progress = read_store(root, "progress")
    out = []
    for key, guide in guides.items():
        row = rows.get(key)
        if row and row["status"] not in OPEN:
            continue
        title = (row or {}).get("title") or guide.get("title") or key
        for step in guide_steps(progress, key, guide):
            out.append({"key": key, "title": title, "step": step["id"], "what": step["title"], "date": step["finish_by"],
                        "when": step["when"], "done": step["done"]})
    return sorted(out, key=lambda s: s["date"] or "9999")


def build_state(root, today):
    base = {"date": today.isoformat(), "version": version(root, today), "goal": goal(root),
            "words": read_json(Path(__file__).resolve().parent / "words.json")["words"]}
    try:
        guides, _ = read_guides(root)
        found, rows = options(root, today, guides)
        view = today_view(root, today)
        view["steps"] = steps_to_show(root, guides, rows)
        json.dumps([found, view], allow_nan=False)  # a browser cannot read NaN
    except Exception as exc:  # a hand-edited file can break in many ways; say so and change nothing
        print(f"damaged data: {exc!r}", file=sys.stderr)
        where = re.search(r"(opportunities\.json|tracker\.csv|progress\.json|papers\.json|referees\.json)", str(exc))
        return {**base, "damaged": where[1] if where else ""}  # empty: we do not know which file
    rejected = [r for r in rows.values() if r["status"] == "rejected" and parse_day(r["last_news"])
                and (today - parse_day(r["last_news"])).days <= 14]
    open_option = next((o["key"] for o in found if o["status"] == "not_started" and (o["days_left"] is None or o["days_left"] >= 0)), None)
    return {**base, "first_start": not (root / "profile" / "profile.md").is_file() and not found, "options": found, "today": view,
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
        if self.path not in ("/api/state", "/api/version"):
            return self.send(404, {"error": "not found"})
        if not self.secret():
            return self.send(403, {"error": "forbidden"})
        root, today = self.server.root, self.server.today or date.today()
        if self.path == "/api/version":
            return self.send(200, {"version": version(root, today)})
        return self.send(200, build_state(root, today))

    def do_POST(self):
        length = self.headers.get("Content-Length") or "0"
        length = int(length) if re.fullmatch(r"[0-9]{1,9}", length) else -1
        # Read before answering, or Windows may drop the answer. Never more than a little.
        raw = self.rfile.read(min(length, 1_000_000)) if length > 0 else b""
        origin = self.headers.get("Origin")
        if (not self.ours() or not self.secret() or (origin is not None and origin != f"http://{self.headers.get('Host')}")
                or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none")):
            return self.send(403, {"error": "forbidden"})
        if self.path not in ("/api/tick", "/api/open"):
            return self.send(404, {"error": "not found"})
        if length > MAX_BODY:
            return self.send(413, {"error": "too large"})
        try:
            if self.headers.get("Content-Type") != "application/json":
                raise UserError("not JSON")
            data = json.loads(raw)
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
        except (UserError, ValueError, OSError, RecursionError) as exc:
            print(f"refused: {exc!r}", file=sys.stderr)
            return self.send(400, {"error": "not saved"})
        return self.send(200, {"ok": True})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, reusing an address would let two copies share one port.
    allow_reuse_address = sys.platform != "win32"


def make_server(root=ROOT, port=PORT, today=None, opener=webbrowser.open):
    try:
        server = Server(("127.0.0.1", port), Handler)
    except OSError:  # busy, perhaps a copy that is still open
        server = Server(("127.0.0.1", 0), Handler)
    server.root, server.today, server.opener = Path(root), today, opener
    server.token = secrets.token_urlsafe(32)
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT, help="project folder (default: this project)")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--today", type=date.fromisoformat)
    parser.add_argument("--no-browser", action="store_true", help="only print the address")
    args = parser.parse_args(argv)
    server = make_server(args.root, args.port, args.today)
    address = f"http://127.0.0.1:{server.server_port}/#key={server.token}"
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
