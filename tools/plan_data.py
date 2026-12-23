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

from common import ROOT, UserError, locked, norm, read_json, run, slugify, write_atomic

STORES = {"progress": "applications", "papers": "papers", "referees": "referees"}
PAPER_STATUS = ("todo", "ready")
REFEREE_STATUS = ("to_ask", "asked", "agreed", "sent", "declined")


def store_path(root, name):
    return root / "data" / f"{name}.json"


def read_store(root, name):
    path, part = store_path(root, name), STORES[name]
    if not path.exists():  # older data folders have none of these files
        return {}
    doc = read_json(path)
    if not isinstance(doc, dict) or not isinstance(doc.get(part), dict):
        raise UserError(f"{path} is damaged. It was not changed. Fix it or move it away, then try again")
    return doc[part]


def save_store(root, name, value):
    write_atomic(store_path(root, name), json.dumps({STORES[name]: value}, ensure_ascii=False, indent=2) + "\n")


def guide_steps(progress, key, guide):
    """The guide's steps with a lasting id and their tick.

    A rebuilt step is the same step when it kept its "id", or else its title.
    Saved data is not changed here.
    """
    old = progress.get(key, {}).get("steps", [])
    steps = [s for s in guide.get("steps") or [] if isinstance(s, dict)]
    by_id = {s["id"]: s for s in old}
    matches, used = [None] * len(steps), set()
    for number, step in enumerate(steps):  # ids first, so a moved title cannot steal one
        wanted = step.get("id")
        if isinstance(wanted, str) and wanted in by_id and wanted not in used:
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
        title = str(step.get("title") or "")
        if match:
            ident = match["id"]
        else:
            wanted = step.get("id") if isinstance(step.get("id"), str) else None
            base = slugify(wanted or title, 40)
            ident, extra = base, 2
            while ident in taken:
                ident, extra = f"{base}-{extra}", extra + 1
        taken.add(ident)
        out.append({"id": ident, "title": title, "done": bool(match and match["done"]), "done_on": match.get("done_on") if match else None,
                    "finish_by": step.get("finish_by"), "when": step.get("when"), "after_deadline": step.get("after_deadline") is True})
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
        progress[key] = {"steps": steps}
        for paper in papers.values():
            paper["needed_by"].pop(key, None)
        for doc in guide.get("documents") or []:
            ident = slugify(doc["name"])
            paper = papers.setdefault(ident, {"name": doc["name"], "status": "todo", "set_by_student": False, "needed_by": {}})
            paper["needed_by"][key] = {"how": doc.get("how"), "optional": doc.get("status") == "optional"}
            if doc.get("status") == "ready" and not paper["set_by_student"]:
                paper["status"] = "ready"
        papers = {i: p for i, p in papers.items() if p["needed_by"] or p["set_by_student"]}
        save_store(root, "progress", progress)
        save_store(root, "papers", papers)


def read_guide(root, key):
    path = root / "documents" / "applications" / key / "guide.json"
    return read_json(path) if path.is_file() else None


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def cmd_guide(args):
    path = args.infile.resolve()
    guide = read_json(path)
    if not isinstance(guide, dict) or not isinstance(guide.get("steps"), list):
        raise UserError(f"{path} is not a guide")
    if any(not isinstance(d, dict) or not isinstance(d.get("name"), str) for d in guide.get("documents") or []):
        raise UserError(f"{path}: every document needs a name")
    sync_guide(args.root, path.parent.name, guide)
    return cmd_show(argparse.Namespace(root=args.root, key=path.parent.name))


def cmd_tick(args):
    with locked(store_path(args.root, "progress")):
        progress = read_store(args.root, "progress")
        guide = read_guide(args.root, args.key)
        if guide and not any(s["id"] == args.step for s in progress.get(args.key, {}).get("steps", [])):
            sync_guide(args.root, args.key, guide)  # a guide from before ticks were saved
            progress = read_store(args.root, "progress")
        steps = progress.get(args.key, {}).get("steps", [])
        step = next((s for s in steps if s["id"] == args.step), None)
        if not step:
            raise UserError(f"no step '{args.step}' for '{args.key}'. Steps: {', '.join(s['id'] for s in steps) or 'none'}")
        step.update(done=not args.undo, done_on=None if args.undo else args.today.isoformat())
        save_store(args.root, "progress", progress)
    show(step)
    return 0


def cmd_paper(args):
    ident = slugify(args.name)
    with locked(store_path(args.root, "papers")):
        papers = read_store(args.root, "papers")
        paper = papers.setdefault(ident, {"name": args.name, "needed_by": {}})
        paper.update(status=args.status, set_by_student=True)
        save_store(args.root, "papers", papers)
    show(paper)
    return 0


def cmd_referee(args):
    if bool(args.key) != bool(args.status):
        raise UserError("--key and --status go together")
    if not norm(args.name):
        raise UserError("--name is empty")
    ident = slugify(args.name)
    with locked(store_path(args.root, "referees")):
        referees = read_store(args.root, "referees")
        person = referees.setdefault(ident, {"name": args.name, "role": "", "applications": {}})
        if args.role:
            person["role"] = args.role
        if args.key:
            person["applications"][args.key] = {"status": args.status, "since": args.today.isoformat()}
        save_store(args.root, "referees", referees)
    show(person)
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
