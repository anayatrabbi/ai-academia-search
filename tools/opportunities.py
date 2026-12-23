#!/usr/bin/env python3
"""The saved list of programmes and scholarships (data/opportunities.json).

  add         store search results, skipping ones already saved
  candidates  pick the entries /rank should check next
  score       write /rank's results back and print the ranking
  sweep       close entries whose deadline has passed, list the ones closing soon
  show        print one entry, by key or by its number in the last ranking

The model finds and judges; this file remembers, compares dates and does the
arithmetic, so a long list never has to be read into the conversation.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

from common import (CLOSING_SOON_DAYS, STATE, TRACKER, UserError, clean_url, is_web_url, locked, norm,
                    parse_day, read_json, run, slugify, write_atomic)
from tracker import read_rows

KINDS = ("programme", "scholarship", "assistantship", "research_position", "exchange", "short_course", "other")
FUNDING = ("full", "partial", "tuition_only", "none", "unknown")
SOURCES = ("official", "aggregator")
GATES = ("eligibility", "timing", "funding")
VERDICTS = ("PASS", "FLAG", "FAIL")
# Kept in step with evaluation.md; tests/test_docs.py compares the two.
WEIGHTS = {"academic": 30, "funding": 30, "alignment": 25, "feasibility": 15}
BANDS = ((75, "Strong match"), (60, "Good match"), (45, "Possible"), (30, "Weak"), (0, "Poor"))
FIELDS = ("title", "provider", "country", "kind", "levels", "field", "funding", "funding_note", "opens",
          "deadline", "deadline_note", "act_by", "act_by_note", "intake", "url", "source_type", "extra_step", "recurring", "fit")
MAX_ATTEMPTS = 3


def load(path):
    if not Path(path).exists():
        return {"items": {}, "last_ranking": []}
    doc = read_json(path)
    if not isinstance(doc, dict) or not isinstance(doc.get("items"), dict):
        raise UserError(f"{path} is not an opportunities file")
    doc.setdefault("last_ranking", [])
    return doc


def save(path, doc):
    write_atomic(path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


def make_key(item):
    # Intake is part of the identity: next year's call is a new opportunity.
    return "_".join(slugify(item.get(k) or fallback) for k, fallback in
                    (("provider", "unknown"), ("title", ""), ("intake", "any")))


def next_due(item, today):
    """The first date that matters. A scholarship due in February can need an
    admission application in January, and that earlier date is the real one."""
    days = [parse_day(item.get(k)) for k in ("act_by", "deadline")]
    ahead = [d for d in days if d and d >= today]
    return min(ahead) if ahead else None


def bad_act_by(item):
    if item.get("act_by") is None:
        return None
    act, due = parse_day(item["act_by"]), parse_day(item.get("deadline"))
    if not act or not str(item.get("act_by_note") or "").strip():
        return "act_by must be YYYY-MM-DD with an act_by_note saying what is due"
    return "act_by must not be after the deadline" if due and act > due else None


def check_new(item):
    if not isinstance(item, dict):
        return "not an object"
    for name in ("title", "provider", "country"):
        if not isinstance(item.get(name), str) or not item[name].strip():
            return f"missing {name}"
    if not is_web_url(item.get("url")):
        return "url is not a web address"
    for name, allowed in (("kind", KINDS), ("funding", FUNDING), ("source_type", SOURCES)):
        if item.get(name) not in allowed:
            return f"{name} must be one of {', '.join(allowed)}"
    for name in ("deadline", "opens"):
        if item.get(name) is not None and not parse_day(item[name]):
            return f"{name} must be YYYY-MM-DD or null (put wording like 'varies' in deadline_note)"
    return bad_act_by(item)


def cmd_add(args):
    doc = load(args.state)
    results = read_json(args.results)
    if not isinstance(results, list):
        raise UserError("results must be a JSON array")
    by_url = {(clean_url(i["url"]), norm(i.get("intake"))): k for k, i in doc["items"].items()}
    added, known, invalid = [], [], []
    for item in results:
        problem = check_new(item)
        if problem:
            invalid.append({"title": item.get("title") if isinstance(item, dict) else None, "problem": problem})
            continue
        key, url_key = make_key(item), (clean_url(item["url"]), norm(item.get("intake")))
        old = key if key in doc["items"] else by_url.get(url_key)
        # "distinct" is for one page that really lists several separate awards.
        if old and (old == key or not item.get("distinct")):
            entry = doc["items"][old]
            if entry["source_type"] == "aggregator" and item["source_type"] == "official":
                entry.update({k: item[k] for k in ("url", "source_type", "deadline") if item.get(k)})
            known.append(old)
            continue
        entry = {k: item.get(k) for k in FIELDS}
        passed = parse_day(entry["deadline"]) and parse_day(entry["deadline"]) < args.today
        entry.update(first_seen=args.today.isoformat(), status="closed" if passed else "new")
        doc["items"][key] = entry
        by_url[url_key] = key
        added.append({"key": key, "title": entry["title"], "status": entry["status"]})
    save(args.state, doc)
    show({"added": added, "already_saved": known, "invalid": invalid})
    return 1 if invalid else 0


def tracked(path):
    return {r["key"] for r in read_rows(path)}


def cmd_candidates(args):
    doc, in_tracker = load(args.state), tracked(args.tracker)
    wanted = ("new", "unreachable", "ranked", "check_manually") if args.all else ("new", "unreachable")
    focus = norm(args.focus)
    pool = []
    for key, item in doc["items"].items():
        if item["status"] not in wanted or key in in_tracker:
            continue
        if focus and focus not in norm(" ".join(str(item.get(f) or "") for f in ("title", "provider", "country", "field", "kind"))):
            continue
        pool.append((key, item))
    order = {"high": 0, "medium": 1, "low": 2}
    # Good guesses first, then the nearest deadline; undated entries last.
    pool.sort(key=lambda p: (order.get(p[1].get("fit"), 3), next_due(p[1], args.today) or date.max))
    chosen = pool[:args.limit] if args.limit else pool
    keep = ("title", "provider", "country", "kind", "levels", "funding", "deadline", "deadline_note", "act_by", "act_by_note", "intake", "url",
            "source_type", "extra_step")
    show({"eligible": len(pool), "deferred": len(pool) - len(chosen),
          "candidates": [{"key": k, **{f: i.get(f) for f in keep}} for k, i in chosen]})
    return 0


def band(score):
    return next(name for floor, name in BANDS if score >= floor)


def check_result(result, items):
    if not isinstance(result, dict) or result.get("key") not in items:
        return "unknown key"
    if result.get("status") not in ("scored", "closed", "unreachable"):
        return "status must be scored, closed or unreachable"
    if result.get("deadline") is not None and not parse_day(result["deadline"]):
        return "deadline must be YYYY-MM-DD or null"
    dates = bad_act_by({"deadline": items[result["key"]].get("deadline"), **{k: v for k, v in result.items() if v}})
    if dates:
        return dates
    if result["status"] != "scored":
        return None if str(result.get("reason") or "").strip() else "reason is required"
    if not is_web_url(result.get("official_url")):
        return "official_url is required: score from the official page"
    scores, gates = result.get("scores"), result.get("gates")
    if not isinstance(scores, dict) or set(scores) != set(WEIGHTS):
        return f"scores must be exactly {', '.join(WEIGHTS)}"
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100 for v in scores.values()):
        return "scores must be numbers from 0 to 100"
    if not isinstance(gates, dict) or set(gates) != set(GATES):
        return f"gates must be exactly {', '.join(GATES)}"
    for name, gate in gates.items():
        if not isinstance(gate, dict) or gate.get("verdict") not in VERDICTS:
            return f"gate {name} needs a verdict of PASS, FLAG or FAIL"
        if gate["verdict"] != "PASS" and not str(gate.get("note") or "").strip():
            return f"gate {name} is {gate['verdict']} and needs a note saying why"
    return None


def cmd_score(args):
    doc = load(args.state)
    results = read_json(args.results)
    if not isinstance(results, list):
        raise UserError("results must be a JSON array")
    out = {"ranked": [], "excluded": [], "closed": [], "unreachable": [], "errors": []}
    now = args.today.isoformat()
    for result in results:
        problem = check_result(result, doc["items"])
        if problem:
            out["errors"].append({"key": result.get("key") if isinstance(result, dict) else None, "problem": problem})
            continue
        key, item = result["key"], doc["items"][result["key"]]
        if result.get("deadline"):  # null means "not stated", which never erases a known date
            item["deadline"] = result["deadline"]
        for name in ("deadline_note", "act_by", "act_by_note", "opens", "extra_step", "funding", "funding_note", "guard"):
            if result.get(name):
                item[name] = result[name]
        row = {"key": key, "title": item["title"], "provider": item["provider"], "country": item["country"]}
        due = parse_day(item.get("deadline"))
        if result["status"] == "unreachable":
            item["attempts"] = item.get("attempts", 0) + 1
            item["status"] = "check_manually" if item["attempts"] >= MAX_ATTEMPTS else "unreachable"
            item["reason"] = str(result["reason"])[:200]
            out["unreachable"].append({**row, "url": item["url"], "attempts": item["attempts"],
                                       "status": item["status"], "reason": item["reason"]})
            continue
        item.pop("attempts", None)
        if result["status"] == "closed" or (due and due < args.today):
            item["status"] = "closed"
            item["reason"] = str(result.get("reason") or f"deadline {item['deadline']} has passed")[:200]
            out["closed"].append({**row, "url": item["url"], "reason": item["reason"], "recurring": bool(item.get("recurring"))})
            continue
        item.pop("reason", None)
        score = int(sum(result["scores"][k] * w for k, w in WEIGHTS.items()) / 100 + 0.5)
        item.update(status="ranked", score=score, verdict=band(score), scores=result["scores"], gates=result["gates"],
                    strengths=(result.get("strengths") or [])[:3], gaps=(result.get("gaps") or [])[:3],
                    url=result["official_url"], source_type="official", checked=now)
        failed = [g for g in GATES if result["gates"][g]["verdict"] == "FAIL"]
        (out["excluded"] if failed else out["ranked"]).append({**row, **view(item, args.today)})
    out["ranked"].sort(key=lambda r: (-r["score"], r["next_due"] or "9999"))
    if out["ranked"]:
        doc["last_ranking"] = [r["key"] for r in out["ranked"]]
    for number, row in enumerate(out["ranked"], 1):
        row["number"] = number
    save(args.state, doc)
    show(out)
    return 1 if out["errors"] else 0


def view(item, today):
    due = next_due(item, today)
    keep = ("score", "verdict", "funding", "funding_note", "deadline", "deadline_note", "act_by", "act_by_note", "url", "extra_step",
            "strengths", "gaps", "gates", "guard")
    left = (due - today).days if due else None
    return {**{k: item.get(k) for k in keep}, "next_due": due.isoformat() if due else None, "days_left": left,
            "urgent": left is not None and left <= CLOSING_SOON_DAYS}


def cmd_sweep(args):
    doc = load(args.state)
    closed, soon, watch = [], [], []
    for key, item in doc["items"].items():
        due, first = parse_day(item.get("deadline")), next_due(item, args.today)
        row = {"key": key, "title": item["title"], "deadline": item.get("deadline"), "url": item["url"]}
        if due and due < args.today and item["status"] in ("new", "ranked", "unreachable"):
            item["status"] = "closed"
            closed.append(row)
        elif first and (first - args.today).days <= CLOSING_SOON_DAYS and item["status"] in ("new", "ranked"):
            what = item["act_by_note"] if first.isoformat() == item.get("act_by") else "application deadline"
            soon.append({**row, "next_due": first.isoformat(), "what": what, "days_left": (first - args.today).days})
        if item["status"] == "closed" and item.get("recurring"):
            watch.append(row)
    if closed:
        save(args.state, doc)
    show({"newly_closed": closed, "closing_soon": sorted(soon, key=lambda r: r["next_due"]), "watch_next_year": watch})
    return 0


def code(key):
    """A short name for one entry with no words from a web page in it, safe to copy into a command."""
    return "id-" + hashlib.sha1(key.encode("utf-8", "replace")).hexdigest()[:10]


def resolve(doc, ref):
    if re.fullmatch(r"id-[0-9a-f]{10}", ref):
        found = next((k for k in doc["items"] if code(k) == ref), None)
        if found:
            return found
    if ref.isdigit():
        if not 1 <= int(ref) <= len(doc["last_ranking"]):
            raise UserError(f"no number {ref} in the last ranking ({len(doc['last_ranking'])} entries)")
        return doc["last_ranking"][int(ref) - 1]
    if ref in doc["items"]:
        return ref
    hits = [k for k, i in doc["items"].items() if norm(ref) and norm(ref) in norm(f"{i['title']} {i['provider']}")]
    if len(hits) == 1:
        return hits[0]
    raise UserError(f"{len(hits)} entries match '{ref}'" + (": " + ", ".join(hits[:8]) if hits else ""))


def cmd_show(args):
    doc = load(args.state)
    key = resolve(doc, args.ref)
    show({"key": key, **doc["items"][key]})
    return 0


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    base = argparse.ArgumentParser(add_help=False)
    base.add_argument("--state", type=Path, default=STATE)
    base.add_argument("--tracker", type=Path, default=TRACKER)
    base.add_argument("--today", type=date.fromisoformat, default=date.today())
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func in (("add", cmd_add), ("score", cmd_score)):
        p = sub.add_parser(name, parents=[base])
        p.add_argument("--results", type=Path, required=True)
        p.set_defaults(func=func)
    p = sub.add_parser("candidates", parents=[base])
    p.add_argument("--all", action="store_true")
    p.add_argument("--focus")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(func=cmd_candidates)
    sub.add_parser("sweep", parents=[base]).set_defaults(func=cmd_sweep)
    p = sub.add_parser("show", parents=[base])
    p.add_argument("ref")
    p.set_defaults(func=cmd_show)
    args = parser.parse_args(argv)
    if args.func in (cmd_add, cmd_score, cmd_sweep):  # they read, change and save
        with locked(args.state):
            return args.func(args)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(run(main))
