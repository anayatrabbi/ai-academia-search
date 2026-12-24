#!/usr/bin/env python3
"""Saved steps, papers and referees, plus what the screens show.

  guide     remember the steps and papers of one guide.json (report.py does this itself)
  tick      mark a guide step as done, or not done with --undo
  paper     say whether a paper is ready
  referee   add a referee, or record where they are for one application
  show      print saved steps (--key), papers and referees
  today     the next step, this week, missed dates and who has not answered
  timeline  every date from options, applications and guides
  calendar  write all dates to a calendar file (reports/plan.ics)
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

from common import ROOT, UserError, locked, norm, parse_day, read_json, run, slugify, write_atomic

STORES = {"progress": "applications", "papers": "papers", "referees": "referees"}
PAPER_STATUS = ("todo", "ready")
REFEREE_STATUS = ("to_ask", "asked", "agreed", "sent", "declined")


def store_path(root, name):
    return root / "data" / f"{name}.json"


def _step_ok(step):
    return isinstance(step, dict) and isinstance(step.get("id"), str) and isinstance(step.get("title"), str) and isinstance(step.get("done"), bool)


ENTRY_OK = {
    "progress": lambda v: isinstance(v.get("steps"), list) and all(map(_step_ok, v["steps"])),
    "papers": lambda v: isinstance(v.get("name"), str) and isinstance(v.get("needed_by"), dict) and v.get("status") in PAPER_STATUS
    and all(isinstance(n, dict) for n in v["needed_by"].values()),
    "referees": lambda v: isinstance(v.get("name"), str) and isinstance(v.get("applications"), dict)
    and all(isinstance(a, dict) and a.get("status") in REFEREE_STATUS for a in v["applications"].values()),
}


def read_store(root, name):
    path, part = store_path(root, name), STORES[name]
    if not path.exists():  # older data folders have none of these files
        return {}
    doc = read_json(path)
    if (not isinstance(doc, dict) or not isinstance(doc.get(part), dict)
            or not all(isinstance(v, dict) and ENTRY_OK[name](v) for v in doc[part].values())):
        raise UserError(f"{path} is damaged. It was not changed. Fix it or move it away, then try again")
    return doc[part]


def save_store(root, name, value):
    write_atomic(store_path(root, name), json.dumps({STORES[name]: value}, ensure_ascii=False, indent=2) + "\n")


def load_guide(path):
    """A guide.json with only usable values. It is written by the AI or by hand, so nothing is taken on trust."""
    guide = read_json(path)
    if not isinstance(guide, dict) or not isinstance(guide.get("steps"), list) or not all(isinstance(s, dict) for s in guide["steps"]):
        raise UserError(f"{path} does not look like a guide")

    def listed(name):
        return [v for v in guide[name] if isinstance(v, dict)] if isinstance(guide.get(name), list) else []

    def words(value):
        return value if isinstance(value, str) else None

    steps = [{**s, "title": str(s.get("title") or ""), "id": words(s.get("id")), "when": words(s.get("when")),
              "finish_by": s["finish_by"].strip() if parse_day(s.get("finish_by")) else None} for s in guide["steps"]]
    return {**guide, "title": words(guide.get("title")), "steps": steps, "facts": listed("facts"),
            "documents": [d for d in listed("documents") if words(d.get("name")) and norm(d["name"])]}


def guide_steps(progress, key, guide):
    """The guide's steps with a lasting id and their tick.

    A rebuilt step is the same step when it kept its "id", or else its title.
    Saved data is not changed here.
    """
    old = progress.get(key, {}).get("steps", [])
    steps = guide.get("steps", [])
    by_id = {s["id"]: s for s in old}
    matches, used = [None] * len(steps), set()
    for number, step in enumerate(steps):  # ids first, so a moved title cannot steal one
        wanted = step["id"]
        if wanted and wanted not in by_id:
            wanted = slugify(wanted, 40)  # the form it was saved in
        if wanted in by_id and wanted not in used:
            matches[number] = by_id[wanted]
            used.add(wanted)
    for number, step in enumerate(steps):
        if not matches[number]:
            match = next((s for s in old if s["id"] not in used and norm(s["title"]) == norm(step.get("title"))), None)
            if match:
                matches[number] = match
                used.add(match["id"])
    taken, out = set(by_id), []
    for step, match in zip(steps, matches):
        title = step["title"]
        if match:
            ident = match["id"]
        else:
            base = slugify(step["id"] or title, 40)
            ident, extra = base, 2
            while ident in taken:
                ident, extra = f"{base}-{extra}", extra + 1
        taken.add(ident)
        out.append({"id": ident, "title": title, "done": bool(match and match["done"]), "done_on": match.get("done_on") if match else None,
                    "finish_by": step["finish_by"], "when": step["when"], "after_deadline": step.get("after_deadline") is True})
    return out


def sync_guide(root, key, guide):
    """Save the steps and papers of a guide that passed its checks."""
    with locked(store_path(root, "progress")):
        progress, papers = read_store(root, "progress"), read_store(root, "papers")  # both readable before either is saved
        old = progress.get(key, {}).get("steps", [])
        steps = [{k: s[k] for k in ("id", "title", "done", "done_on")} for s in guide_steps(progress, key, guide)]
        kept = {s["id"] for s in steps}
        # A ticked step that left the guide is remembered, in case the next rebuild brings it back.
        steps += [{**s, "gone": True} for s in old if s["id"] not in kept and s["done"]]
        progress[key] = {**progress.get(key, {}), "steps": steps}
        for paper in papers.values():
            paper["needed_by"].pop(key, None)
        for doc in guide["documents"]:
            ident = slugify(doc["name"])
            paper = papers.setdefault(ident, {"name": doc["name"], "status": "todo", "set_by_student": False, "needed_by": {}})
            paper["needed_by"][key] = {"how": doc.get("how"), "optional": doc.get("status") == "optional", "ready": doc.get("status") == "ready"}
        for paper in papers.values():
            if not paper.get("set_by_student"):  # what the guides say now, so a correction takes "ready" back
                paper["status"] = "ready" if any(n.get("ready") for n in paper["needed_by"].values()) else "todo"
        papers = {i: p for i, p in papers.items() if p["needed_by"] or p.get("set_by_student")}
        save_store(root, "progress", progress)
        save_store(root, "papers", papers)


def read_guide(root, key):
    path = root / "documents" / "applications" / key / "guide.json"
    return load_guide(path) if path.is_file() else None


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def cmd_guide(args):
    path = args.infile.resolve()
    sync_guide(args.root, path.parent.name, load_guide(path))
    return cmd_show(argparse.Namespace(root=args.root, key=path.parent.name))


def tick(root, key, ident, done, today):
    with locked(store_path(root, "progress")):
        progress = read_store(root, "progress")
        guide = read_guide(root, key)
        if guide and not any(s["id"] == ident for s in progress.get(key, {}).get("steps", [])):
            sync_guide(root, key, guide)  # a guide from before ticks were saved
            progress = read_store(root, "progress")
        steps = progress.get(key, {}).get("steps", [])
        step = next((s for s in steps if s["id"] == ident), None)
        if not step:
            raise UserError(f"no step '{ident}' for '{key}'. Steps: {', '.join(s['id'] for s in steps) or 'none'}")
        step.update(done=done, done_on=today.isoformat() if done else None)
        save_store(root, "progress", progress)
    return step


def tick_early(root, key, day, done):
    """The early date of an option. It is kept with the date, so a new early date is not ticked."""
    with locked(store_path(root, "progress")):
        progress = read_store(root, "progress")
        entry = progress.setdefault(key, {"steps": []})
        entry["early_done"] = day if done else None
        save_store(root, "progress", progress)


def cmd_tick(args):
    show(tick(args.root, args.key, args.step, not args.undo, args.today))
    return 0


def set_paper(root, name, status):
    with locked(store_path(root, "papers")):
        papers = read_store(root, "papers")
        paper = papers.setdefault(slugify(name), {"name": name, "needed_by": {}})
        paper.update(status=status, set_by_student=True)
        save_store(root, "papers", papers)
    return paper


def cmd_paper(args):
    show(set_paper(args.root, args.name, args.status))
    return 0


def set_referee(root, name, today, role=None, key=None, status=None, ident=None):
    if bool(key) != bool(status):
        raise UserError("--key and --status go together")
    if not norm(name):
        raise UserError("--name is empty")
    with locked(store_path(root, "referees")):
        referees = read_store(root, "referees")
        person = referees.setdefault(ident or slugify(name), {"name": name, "role": "", "applications": {}})
        if role:
            person["role"] = role
        if key:
            person["applications"][key] = {"status": status, "since": today.isoformat()}
        save_store(root, "referees", referees)
    return person


def cmd_referee(args):
    show(set_referee(args.root, args.name, args.today, args.role, args.key, args.status))
    return 0


def cmd_show(args):
    out = {}
    if args.key:
        guide = read_guide(args.root, args.key)
        progress = read_store(args.root, "progress")
        out["key"] = args.key
        out["steps"] = guide_steps(progress, args.key, guide) if guide else [
            s for s in progress.get(args.key, {}).get("steps", []) if not s.get("gone")]
    papers = read_store(args.root, "papers").values()
    out["papers"] = [{**p, "needed_by": sorted(p["needed_by"])} for p in papers if not args.key or args.key in p["needed_by"]]
    out["referees"] = list(read_store(args.root, "referees").values())
    show(out)
    return 0


def cmd_today(args):
    from timeline import today_view  # imported here: timeline.py imports this file
    show(today_view(args.root, args.today))
    return 0


def cmd_timeline(args):
    from timeline import timeline
    show(timeline(args.root, args.today))
    return 0


def cmd_calendar(args):
    import ics_file
    from timeline import timeline
    out = (args.out or args.root / "reports" / "plan.ics").resolve()
    if out.suffix != ".ics":
        raise UserError("--out must end in .ics")
    line = timeline(args.root, args.today)
    write_atomic(out, ics_file.render(line["events"], args.today))
    for problem in line["problems"]:
        print(f"warning: {problem}")
    print(f"calendar: {out} ({len(line['events'])} dates)")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    base = argparse.ArgumentParser(add_help=False)
    base.add_argument("--root", type=Path, default=ROOT, help="project folder (default: this project)")
    base.add_argument("--today", type=date.fromisoformat, default=date.today())
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, func):
        p = sub.add_parser(name, parents=[base])
        p.set_defaults(func=func)
        return p

    add("guide", cmd_guide).add_argument("--in", dest="infile", type=Path, required=True)
    p = add("tick", cmd_tick)
    p.add_argument("--key", required=True)
    p.add_argument("--step", required=True)
    p.add_argument("--undo", action="store_true")
    p = add("paper", cmd_paper)
    p.add_argument("--name", required=True)
    p.add_argument("--status", required=True, choices=PAPER_STATUS)
    p = add("referee", cmd_referee)
    p.add_argument("--name", required=True)
    p.add_argument("--role")
    p.add_argument("--key")
    p.add_argument("--status", choices=REFEREE_STATUS)
    add("show", cmd_show).add_argument("--key")
    add("today", cmd_today)
    add("timeline", cmd_timeline)
    add("calendar", cmd_calendar).add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(run(main))
