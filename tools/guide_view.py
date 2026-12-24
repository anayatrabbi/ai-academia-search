"""What the Guide screen shows from one guide.json. Read only.

A guide is written by the AI or by hand, so every value is taken as text or left
out, and only web addresses become links. Dates to act on are not taken from
here: the screen uses the same timeline as every other screen.
"""
from common import is_web_url, parse_day, slugify
from plan_data import guide_steps, read_store


def text(value):
    return value if isinstance(value, str) else ""


def link(value):
    return value if is_web_url(value) else None


def day(value):
    return value.strip() if parse_day(value) else None


def rows(guide, name, *fields):
    """The entries of a list in the guide, with only these fields, all text."""
    values = guide.get(name) if isinstance(guide.get(name), list) else []
    return [{f: text(v.get(f)) for f in fields} for v in values if isinstance(v, dict)]


def lines(value):
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def guide_view(root, key, guide):
    sources = [{"title": text(s.get("title")) or link(s.get("url")) or "", "url": link(s.get("url")), "checked": day(s.get("checked"))}
               for s in (guide.get("sources") if isinstance(guide.get("sources"), list) else []) if isinstance(s, dict)]
    opened = {s["url"]: s["checked"] for s in sources if s["url"]}
    prepared = day(guide.get("prepared"))
    facts = []
    for fact in rows(guide, "facts", "label", "value", "status", "source_url"):
        url = link(fact.pop("source_url"))
        status = fact["status"] if fact["status"] in ("verified", "estimate") else "unverified"
        facts.append({**fact, "status": status, "url": url,
                      "checked": (opened.get(url) or prepared) if status == "verified" else None})
    said = {f["label"].strip().casefold(): f for f in facts}
    saved = guide_steps(read_store(root, "progress"), key, guide)
    steps = []
    for step, kept in zip(guide["steps"], saved):
        steps.append({"step": kept["id"], "what": kept["title"], "date": day(kept["finish_by"]), "when": text(kept["when"]),
                      "done": kept["done"], "after_deadline": kept["after_deadline"], "do": lines(step.get("do")), "link": link(step.get("link")),
                      **{f: text(step.get(f)) for f in ("why", "need", "cost", "takes", "warning", "done_when")}})
    papers = read_store(root, "papers").values()
    ready = {slugify(p["name"]) for p in papers if p["status"] == "ready" and key in p["needed_by"]}
    documents = rows(guide, "documents", "name", "how", "status")
    for doc in documents:  # what the student says now is newer than the guide
        if slugify(doc["name"]) in ready:
            doc["status"] = "ready"
        elif doc["status"] != "optional":
            doc["status"] = "todo"
    return {"title": text(guide.get("title")), "summary": text(guide.get("summary")), "verdict": text(guide.get("verdict")),
            "prepared": prepared, "deadline": day(guide.get("deadline")), "steps": steps, "facts": facts,
            "pays": said.get("it pays", {}).get("value", ""), "not_pays": said.get("it does not pay", {}).get("value", ""),
            "eligibility": rows(guide, "eligibility", "requirement", "you", "status", "action"), "documents": documents,
            "costs": rows(guide, "costs", "item", "amount", "who_pays"), "watch_out": lines(guide.get("watch_out")),
            "ask_them": lines(guide.get("ask_them")), "glossary": rows(guide, "glossary", "term", "meaning"), "sources": sources,
            "has_page": (root / "documents" / "applications" / key / "guide.html").is_file()}
