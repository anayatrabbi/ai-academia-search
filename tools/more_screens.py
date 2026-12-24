"""What the Papers, "What can I do?" and "About me" screens show. Read only."""
import re
from pathlib import Path

from common import ROOT, slugify
from plan_data import read_store
from tracker import OPEN

COMMANDS = ROOT / ".claude" / "commands"
ORDER = ["setup", "search", "rank", "guide", "apply", "interview", "outcome"]  # the path in CLAUDE.md; others follow


def commands(folder=COMMANDS):
    """Every command file, so a new command appears by itself."""
    found = []
    for path in Path(folder).glob("*.md"):
        try:
            head = re.match(r"---\r?\n(.*?)\r?\n---", path.read_text(encoding="utf-8-sig"), re.S)
        except (OSError, UnicodeDecodeError):
            continue
        about = re.search(r"^description:[ \t]*(.+?)[ \t\r]*$", head[1], re.M) if head else None
        found.append({"name": path.stem, "about": about[1] if about else ""})
    return sorted(found, key=lambda c: (ORDER.index(c["name"]) if c["name"] in ORDER else len(ORDER), c["name"]))


def papers(root, guides):
    """Each paper once: the saved ones, plus those of guides that were never saved."""
    saved = read_store(root, "progress")
    out = {ident: {"id": ident, "name": p["name"], "status": p["status"], "by_student": bool(p.get("set_by_student")),
                   "needed_by": dict(p["needed_by"]), "unsaved": []} for ident, p in read_store(root, "papers").items()}
    for key, guide in guides.items():
        if key in saved and saved[key].get("steps"):
            continue
        for doc in guide["documents"]:
            ident = slugify(doc["name"])
            paper = out.setdefault(ident, {"id": ident, "name": doc["name"], "status": "todo", "by_student": False,
                                           "needed_by": {}, "unsaved": []})
            paper["needed_by"][key] = {"how": doc.get("how"), "optional": doc.get("status") == "optional"}
            paper["unsaved"].append(key)
            if doc.get("status") == "ready" and not paper["by_student"]:
                paper["status"] = "ready"
    return list(out.values())


def shown_papers(root, guides, rows, options, late):
    """Without applications that are finished, ruled out or too late: nothing is needed for those."""
    out = []
    for paper in papers(root, guides):
        needed = []
        for key, need in sorted(paper["needed_by"].items()):
            status = options.get(key, {}).get("status")
            if key in late or status in ("closed", "cannot_apply") or (key in rows and rows[key]["status"] not in OPEN):
                continue
            needed.append({"key": key, "title": options.get(key, {}).get("title") or (guides.get(key) or {}).get("title") or key,
                           "how": need.get("how") if isinstance(need.get("how"), str) else "", "optional": bool(need.get("optional"))})
        if needed or paper["by_student"]:
            out.append({"id": paper["id"], "name": paper["name"], "status": paper["status"], "needed_by": needed})
    return sorted(out, key=lambda p: (p["status"] == "ready", all(n["optional"] for n in p["needed_by"]), p["name"].casefold()))


def referees(root, options):
    out = []
    for ident, person in read_store(root, "referees").items():
        entries = []
        for key, entry in person["applications"].items():
            option = options.get(key, {})
            number = option.get("command", "")
            number = number[len("/guide "):] + " " if number.startswith("/guide ") else ""
            entries.append({"key": key, "title": option.get("title") or key, "status": entry["status"],
                            "since": entry["since"] if isinstance(entry.get("since"), str) else None,
                            "command": f"/apply {number}reference"})  # our own words and numbers only
        out.append({"id": ident, "name": person["name"], "role": str(person.get("role") or ""),
                    "applications": sorted(entries, key=lambda e: e["title"])})
    return sorted(out, key=lambda r: r["name"].casefold())


# About me

MISSING = ("degree", "subjects", "countries", "start", "citizenship", "education", "grade", "lowest_grade", "tests", "funding", "referees")
GOAL = ("Degree wanted", "Subjects", "Target countries", "Start")
PERSON = ("Citizenship", "Lives in", "Passport valid until")  # not the name, email, phone or birth date: not needed here
MONEY = ("Funding needed", "Can pay before arrival")


def given(value):
    return bool(value) and value.casefold().rstrip(".") not in ("not given", "not given yet", "unknown")


def fields(text, wanted=None):
    found = [[name.strip(), value.strip()[:300]] for name, value in re.findall(r"^[-*] \*\*([^*\n]+?)(?::\*\*|\*\*:)[ \t]*(.*)$", text, re.M)]
    return [[n, v] for n, v in found if given(v) and (wanted is None or n in wanted)]


def about(root):
    try:
        text = (root / "profile" / "profile.md").read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError):
        return {"unreadable": True}
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    parts = {m[0].strip(): m[1] for m in re.findall(r"^## ([^\n]+)\n(.*?)(?=^## |\Z)", text, re.M | re.S)}
    studies = []
    for title, body in re.findall(r"^### ([^\n]+)\n(.*?)(?=^### |\Z)", parts.get("Education", ""), re.M | re.S):
        lines = fields(body)
        if title.strip() or lines:
            studies.append({"title": title.strip()[:200], "lines": lines})
    table = [[c.strip()[:100] for c in line.strip().strip("|").split("|")]
             for line in parts.get("Tests", "").splitlines() if line.strip().startswith("|")]
    tests = [row for row in table[1:] if any(map(given, row)) and not all(re.fullmatch(r":?-*:?", c) for c in row)]
    out = {"goal": fields(parts.get("Goal", ""), GOAL), "person": fields(parts.get("Person", ""), PERSON), "studies": studies,
           "tests": tests, "money": fields(parts.get("Money", ""), MONEY)}
    have = {name for name, _ in out["goal"] + out["person"] + out["money"] + [f for s in studies for f in s["lines"]]}
    needed = {"degree": "Degree wanted", "subjects": "Subjects", "countries": "Target countries", "start": "Start",
              "citizenship": "Citizenship", "education": None, "grade": "Grade", "lowest_grade": "Lowest passing grade",
              "tests": None, "funding": "Funding needed", "referees": None}
    filled = {"education": bool(studies), "tests": bool(tests),
              "referees": any(given(line.strip(" -*")) for line in parts.get("Referees", "").splitlines()) or bool(read_store(root, "referees"))}
    out["missing"] = [item for item in MISSING if not filled.get(item, needed[item] in have)]
    return out
