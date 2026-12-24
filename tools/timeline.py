"""Every date in one list, and what to do today. Read only.

Dates are not copied anywhere: each call reads the saved options, the tracker
and the guides again.
"""
from common import UserError, parse_day
from opportunities import load
from plan_data import guide_steps, load_guide, read_store
from tracker import OPEN, WAITING, read_rows

QUIET_DAYS = 14
DATES_AHEAD_DAYS = 30  # "dates you cannot miss" on the Today screen
DEADLINE_LABELS = ("deadline", "final deadline", "application deadline")


def read_guides(root):
    """({key: guide}, [sentences about guides that could not be read])"""
    guides, problems = {}, []
    for path in sorted((root / "documents" / "applications").glob("*/guide.json")):
        try:
            guide = load_guide(path)
        except UserError as exc:
            problems.append(f"{path.parent.name}: the guide could not be read, so its dates are missing ({exc})")
            continue
        guides[path.parent.name] = guide
    return guides, problems


def confirmed_by_guide(guide):
    # Only the fact about this date: a verified "Nomination deadline" says nothing about the final one.
    return any(f.get("status") == "verified" and str(f.get("label")).strip().casefold() in DEADLINE_LABELS for f in guide.get("facts", []))


def sources(root):
    items = load(root / "data" / "opportunities.json")["items"]
    rows = {r["key"]: r for r in read_rows(root / "data" / "tracker.csv")}
    guides, problems = read_guides(root)
    return items, rows, guides, problems


def ruled_out(item, row):
    """The student cannot apply, or it closed before they started."""
    failed = any(g.get("verdict") == "FAIL" for g in (item.get("gates") or {}).values())
    if not row:
        return failed or item.get("status") == "closed"
    return failed and row["status"] == "preparing"


def timeline(root, today):
    items, rows, guides, problems = sources(root)
    progress = read_store(root, "progress")
    events = []
    for key in sorted(items.keys() | rows.keys() | guides.keys()):
        item, row, guide = items.get(key, {}), rows.get(key), guides.get(key, {})
        if (row and row["status"] not in OPEN) or ruled_out(item, row):
            continue
        base = {"key": key, "title": (row or {}).get("title") or item.get("title") or guide.get("title") or key,
                "status": row["status"] if row else None, "url": item.get("url") or (row or {}).get("url") or None}

        def add(day, kind, what, confirmed, done=False, step=None):
            due = parse_day(day)
            if due:
                left = (due - today).days
                events.append({**base, "date": due.isoformat(), "kind": kind, "what": what, "days_left": left, "passed": left < 0,
                               "confirmed": confirmed, "done": done, "step": step})

        sent = bool(row) and row["status"] != "preparing"
        # The newest full reading wins: a later /rank beats an older guide.
        newer = str(item.get("checked") or "") > str(guide.get("prepared") or "")
        from_guide = parse_day(guide.get("deadline")) and not (newer and parse_day(item.get("deadline")))
        checked = item.get("source_type") == "official" and bool(item.get("checked"))
        if from_guide:
            add(guide["deadline"], "deadline", "Final deadline", confirmed_by_guide(guide), sent)
        elif parse_day(item.get("deadline")):
            add(item["deadline"], "deadline", "Final deadline", checked, sent)
        elif row:
            add(row["deadline"], "deadline", "Final deadline", False, sent)
        shown = [e["date"] for e in events if e["key"] == key and e["kind"] == "deadline"]
        if row and shown and parse_day(row["deadline"]) and row["deadline"] not in shown:
            add(row["deadline"], "saved_deadline", "Deadline in your list is different. Check the official page", False, sent)
        early_done = bool(item.get("act_by")) and progress.get(key, {}).get("early_done") == item["act_by"]
        add(item.get("act_by"), "act_by", item.get("act_by_note") or "Something is due early", checked, sent or early_done)
        if not row or row["status"] == "preparing":
            add(item.get("opens"), "opens", "Applications open", checked, bool(parse_day(item.get("opens")) and parse_day(item["opens"]) <= today))
        for step in guide_steps(progress, key, guide):
            after = step["after_deadline"]
            add(step["finish_by"], "step", step["title"], True, step["done"] or (sent and not after), step["id"])
    order = {"opens": 0, "step": 1, "act_by": 2, "deadline": 3, "saved_deadline": 4}
    events.sort(key=lambda e: (e["date"], order[e["kind"]], e["title"]))  # stable: guide steps keep their order
    return {"events": events, "problems": problems}


def next_step(root, today, items, rows, guides, events):
    """The first unticked step: the oldest date first, steps without a date last."""
    progress = read_store(root, "progress")
    found = []
    for key, guide in guides.items():
        row = rows.get(key)
        if (row and row["status"] not in OPEN) or ruled_out(items.get(key, {}), row):
            continue
        preparing = not row or row["status"] == "preparing"
        dues = [e["date"] for e in events if e["key"] == key and e["kind"] in ("deadline", "saved_deadline")]
        if preparing and dues and max(dues) < today.isoformat():
            continue  # too late for this round; it is listed under "missed"
        for number, step in enumerate(guide_steps(progress, key, guide)):
            if not step["done"] and (preparing or step["after_deadline"]):
                found.append((step["finish_by"] or "9999", step["after_deadline"], key, number,
                              {"key": key, "title": (row or {}).get("title") or guide.get("title") or key, "step": step["id"],
                               "what": step["title"], "date": step["finish_by"], "when": step["when"]}))
    return min(found, key=lambda f: f[:4])[4] if found else None


def today_view(root, today):
    items, rows, guides, _ = sources(root)
    line = timeline(root, today)
    open_events = [e for e in line["events"] if not e["done"] and e["kind"] != "opens"]
    ahead = [e for e in open_events if not e["passed"]]
    # Only something the student is working on can be missed. Steps after the deadline count after sending too.
    missed = [e for e in open_events if e["passed"] and e["status"]]
    quiet = []
    for row in rows.values():
        news = parse_day(row["last_news"])
        if row["status"] in WAITING and news and (today - news).days >= QUIET_DAYS:
            quiet.append({"key": row["key"], "who": row["title"], "kind": "application", "about": "no news about this application", "days": (today - news).days})
    for person in read_store(root, "referees").values():
        for key, entry in person["applications"].items():
            since = parse_day(entry.get("since"))
            open_application = key not in rows or rows[key]["status"] in OPEN
            if entry["status"] == "asked" and since and (today - since).days >= QUIET_DAYS and open_application:
                quiet.append({"key": key, "who": person["name"], "kind": "referee", "about": "asked for a reference, no answer", "days": (today - since).days})
    return {"next": next_step(root, today, items, rows, guides, line["events"]),
            "week": [e for e in ahead if e["days_left"] <= 7],
            "soon": [e for e in ahead if e["kind"] != "step" and e["days_left"] <= DATES_AHEAD_DAYS],
            "missed": missed, "quiet": quiet, "next_date": ahead[0] if ahead else None, "problems": line["problems"]}
