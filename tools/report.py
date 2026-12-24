#!/usr/bin/env python3
"""Build the reports people actually read. Offline HTML, plus PDF for documents.

  guide      step-by-step application guide from a JSON file (checked first)
  shortlist  comparison page of the last ranking
  dashboard  everything saved and every application, on one page
  doc        a Markdown document (SOP, CV, letter) as print-ready HTML and PDF

`guide` refuses vague guides: every step must say what to do, when, and how you
know it is finished; every verified fact must link to the page that states it.
"""
import argparse
import html
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import check_pdf
from common import CLOSING_SOON_DAYS, ROOT, STATE, TRACKER, UserError, is_web_url, parse_day, read_json, run, refuse_kept, write_atomic
from opportunities import load, view
from plan_data import load_guide, sync_guide
from tracker import OPEN, describe, read_rows

REPORTS = ROOT / "reports"
FACT_STATUS = ("verified", "unverified", "estimate")
MATCH = {"met": "You meet this", "fixable": "You can fix this", "unclear": "Ask to confirm", "not_met": "You do not meet this"}
DOC_STATUS = {"ready": "Ready", "todo": "To do", "optional": "Optional"}
LONG_SENTENCE = 28


def text_of(value):
    return isinstance(value, str) and bool(value.strip())


def check_guide(g):
    """Return (errors, warnings). Errors stop the report; warnings ask for plainer words."""
    errors, warnings = [], []
    if not isinstance(g, dict):
        return ["guide must be a JSON object"], []
    for name in ("title", "provider", "country", "summary", "verdict"):
        if not text_of(g.get(name)):
            errors.append(f"{name} is missing")
    prepared = parse_day(g.get("prepared"))
    if not prepared:
        errors.append("prepared must be YYYY-MM-DD")
    due = parse_day(g.get("deadline"))
    if g.get("deadline") and not due:
        errors.append("deadline must be YYYY-MM-DD or null")
    elif not due and not text_of(g.get("deadline_note")):
        errors.append("a null deadline needs a deadline_note saying how to find it")
    if due and prepared and due < prepared:
        errors.append("the deadline has already passed; do not write a guide for this cycle")

    def rows(name, least=0):
        value = g.get(name) or []
        if not isinstance(value, list) or any(not isinstance(v, dict) for v in value):
            errors.append(f"{name} must be a list of objects")
            return []
        if len(value) < least:
            errors.append(f"{name} needs at least {least}")
        return value

    for i, fact in enumerate(rows("facts", 3), 1):
        at = f"fact {i} ({fact.get('label')})"
        if not text_of(fact.get("label")) or not text_of(fact.get("value")):
            errors.append(f"{at}: label and value are required")
        if fact.get("status") not in FACT_STATUS:
            errors.append(f"{at}: status must be {', '.join(FACT_STATUS)}")
        elif fact["status"] == "verified" and not is_web_url(fact.get("source_url")):
            errors.append(f"{at}: a verified fact needs source_url")
    for i, item in enumerate(rows("eligibility", 1), 1):
        if not text_of(item.get("requirement")) or not text_of(item.get("you")) or item.get("status") not in MATCH:
            errors.append(f"eligibility {i}: needs requirement, you, and status ({', '.join(MATCH)})")
        elif item["status"] != "met" and not text_of(item.get("action")):
            errors.append(f"eligibility {i}: '{item['status']}' needs an action telling the reader what to do")
    last = None
    before = 0
    for i, step in enumerate(rows("steps", 3), 1):
        at = f"step {i}"
        if not text_of(step.get("title")):
            errors.append(f"{at}: title is missing")
        do = step.get("do")
        if not isinstance(do, list) or not do or not all(text_of(d) for d in do):
            errors.append(f"{at}: do must list the actions, in order")
            do = []
        if not text_of(step.get("done_when")):
            errors.append(f"{at}: done_when is missing (how does the reader know it is finished?)")
        if step.get("link") and not is_web_url(step["link"]):
            errors.append(f"{at}: link is not a web address")
        finish = parse_day(step.get("finish_by"))
        if step.get("finish_by") and not finish:
            errors.append(f"{at}: finish_by must be YYYY-MM-DD")
        if not finish and not text_of(step.get("when")):
            errors.append(f"{at}: needs finish_by, or 'when' in words")
        after = step.get("after_deadline") is True
        before += not after
        if finish:
            if prepared and finish < prepared:
                errors.append(f"{at}: finish_by is before the guide was written")
            if due and finish > due and not after:
                errors.append(f"{at}: finish_by is after the deadline; set after_deadline if that is right")
            if last and finish < last:
                errors.append(f"{at}: finish_by is earlier than the step before it")
            last = finish
        for sentence in [s for d in do for s in re.split(r"(?<=[.!?।])\s+", d)]:
            if len(sentence.split()) > LONG_SENTENCE:
                warnings.append(f"{at}: split this long sentence: {sentence[:70]}...")
    if not before:
        errors.append("no step comes before the deadline")
    for i, doc in enumerate(rows("documents"), 1):
        if not text_of(doc.get("name")) or not text_of(doc.get("how")) or doc.get("status") not in DOC_STATUS:
            errors.append(f"document {i}: needs name, how, and status ({', '.join(DOC_STATUS)})")
    for i, item in enumerate(rows("costs"), 1):
        if not text_of(item.get("item")) or not text_of(item.get("amount")):
            errors.append(f"cost {i}: needs item and amount")
    for i, word in enumerate(rows("glossary"), 1):
        if not text_of(word.get("term")) or not text_of(word.get("meaning")):
            errors.append(f"glossary {i}: needs term and meaning")
    unopened = set()
    for i, src in enumerate(rows("sources", 1), 1):
        opened = "checked" in src and (src["checked"] is None or parse_day(src["checked"]))
        if not text_of(src.get("title")) or not is_web_url(src.get("url")) or not opened:
            errors.append(f"source {i}: needs title, url and checked (YYYY-MM-DD, or null if nobody could open it)")
        elif src["checked"] is None:
            unopened.add(src["url"])
    for i, fact in enumerate(g.get("facts") if isinstance(g.get("facts"), list) else [], 1):
        if isinstance(fact, dict) and fact.get("status") == "verified" and fact.get("source_url") in unopened:
            errors.append(f"fact {i}: its source was not opened, so it cannot be 'verified'")
    for name in ("watch_out", "ask_them"):
        if not isinstance(g.get(name) or [], list) or not all(text_of(v) for v in g.get(name) or []):
            errors.append(f"{name} must be a list of sentences")
    return errors, warnings


CSS = """
:root{--bg:#fbfbf9;--card:#fff;--ink:#1d2430;--soft:#5a6474;--line:#dcdfe4;--accent:#0a5c8f;--good:#1a6b3c;--warn:#8a5300;--bad:#a32020}
@media(prefers-color-scheme:dark){:root{--bg:#14181e;--card:#1c222b;--ink:#e8ebef;--soft:#a5afbd;--line:#343d4a;--accent:#7cc0ec;--good:#7fd1a0;--warn:#f0b75e;--bad:#f39a9a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.6 system-ui,"Segoe UI","Noto Sans Bengali",sans-serif}
main{max-width:50rem;margin:0 auto;padding:2rem 1.1rem 4rem}main.wide{max-width:72rem}
h1{font-size:1.9rem;line-height:1.2;margin:.2rem 0}h2{font-size:1.3rem;margin:2.6rem 0 .8rem}h3{font-size:1.08rem;margin:0}
a{color:var(--accent)}p{margin:.5rem 0}.soft{color:var(--soft)}.small{font-size:.88rem}
.card,.step{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:1rem 1.15rem;margin:.8rem 0}
.next{border:2px solid var(--accent)}.big{font-size:1.25rem;font-weight:650}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{text-align:left;vertical-align:top;padding:.55rem .7rem;border-bottom:1px solid var(--line)}
th{font-size:.88rem;color:var(--soft);font-weight:600}td{overflow-wrap:break-word;min-width:6rem}td:first-child:not(:only-child){min-width:2rem}
.good{color:var(--good);font-weight:600}.warn{color:var(--warn);font-weight:600}.bad{color:var(--bad);font-weight:600}
.step label{display:flex;gap:.7rem;align-items:flex-start;cursor:pointer}.step input{width:1.35rem;height:1.35rem;margin:.15rem 0 0;flex:none}
.step:has(input:checked){opacity:.6}.step ol{margin:.6rem 0;padding-left:1.4rem}.step li{margin:.3rem 0}.step .body{padding-left:2.05rem;overflow-wrap:anywhere}
@media print{:root{--bg:#fff;--card:#fff;--ink:#000;--soft:#444;--line:#bbb;--accent:#000}body{font-size:11pt}.step,.card{break-inside:avoid}main{max-width:none;padding:0}}
"""
SCRIPT = """
const boxes=[...document.querySelectorAll('input[data-k]')];
const show=()=>{document.getElementById('progress').textContent=boxes.filter(b=>b.checked).length+' of '+boxes.length+' steps done'};
boxes.forEach(b=>{try{b.checked=localStorage.getItem(b.dataset.k)==='1'}catch(e){}
b.addEventListener('change',()=>{try{localStorage.setItem(b.dataset.k,b.checked?'1':'0')}catch(e){}show()})});show();
"""


def e(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def link(url, label=None):
    if not is_web_url(url):
        return e(label or "")
    return f'<a href="{e(url)}" rel="noopener noreferrer">{e(label or url)}</a>'


def nice(value):
    day = parse_day(value)
    return f"{day.day} {day:%B %Y}" if day else ""


def page(title, body, wide=False, script="", lang="en"):
    return (f'<!doctype html>\n<html lang="{e(lang)}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{e(title)}</title><style>{CSS}</style></head><body><main{' class=wide' if wide else ''}>\n{body}\n"
            f"</main>{f'<script>{script}</script>' if script else ''}</body></html>\n")


def table(heads, rows):
    if not rows:
        return ""
    head = "".join(f"<th>{e(h)}</th>" for h in heads)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>' + "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows) + "</tbody></table></div>"


def listing(items):
    return "<ul>" + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def headings(language):
    """(say, date) for the guide's own words. The guide's content is written in its language already.

    Fact labels stay English in guide.json, because the screens look for them, and are translated here.
    """
    if not str(language).lower().startswith("bn"):
        return (lambda text, **values: text.format(**values) if values else text), nice
    words = read_json(Path(__file__).resolve().parent / "guide_bn.json")
    digits = str.maketrans("0123456789", words["digits"])

    def say(text, **values):
        said = words.get(text, text)
        return said.format(**{k: str(v).translate(digits) if isinstance(v, int) else v for k, v in values.items()}) if values else said

    def when(value):
        day = parse_day(value)
        return f"{day.day} {words['months'][day.month - 1]} {day.year}".translate(digits) if day else ""
    return say, when


def render_guide(g):
    t, date_of = headings(g.get("language", "en"))
    due = parse_day(g.get("deadline"))
    days = (due - parse_day(g["prepared"])).days if due else None
    first = g["steps"][0]
    out = [f'<p class="soft">{place(g)}</p><h1>{e(g["title"])}</h1>',
           f'<p>{e(g["summary"])}</p>',
           f'<div class="card"><p class="big">{e(g["verdict"])}</p>'
           + (f'<p>{t("Deadline:")} <strong>{date_of(g["deadline"])}</strong>, {t("{days} days after this guide was written.", days=days)}</p>' if due else "")
           + (f'<p>{e(g["deadline_note"])}</p>' if g.get("deadline_note") else "") + "</div>",
           f'<div class="card next"><p class="soft small">{t("Do this first")}</p><p class="big">{e(first["title"])}</p><p>{e(first["do"][0])}</p></div>',
           f"<h2>{t('Key facts')}</h2>"]
    label = {status: f'<span class="{tone}">{t(text)}</span>' for status, tone, text in
             (("verified", "good", "Checked"), ("unverified", "warn", "Not confirmed"), ("estimate", "warn", "Estimate"))}
    out.append(table((t("What"), t("Answer"), t("Source")), [
        (e(t(f["label"])), e(f["value"]), label[f["status"]] + (" " + link(f["source_url"], t("see page")) if f.get("source_url") else ""))
        for f in g["facts"]]))
    tone = {"met": "good", "fixable": "warn", "unclear": "warn", "not_met": "bad"}
    out.append(f"<h2>{t('Can you apply?')}</h2>" + table((t("They ask for"), t("You have"), t("Result")), [
        (e(i["requirement"]), e(i["you"]), f'<span class="{tone[i["status"]]}">{t(MATCH[i["status"]])}</span>'
         + (f'<br>{e(i["action"])}' if i.get("action") else "")) for i in g["eligibility"]]))
    out.append(f'<h2>{t("What to do, step by step")}</h2><p class="soft">{t("Tick a step when it is done.")} <span id="progress"></span></p>')
    for n, s in enumerate(g["steps"], 1):
        key = e(f"{g['title']}|{g['prepared']}|{n}")
        when = t("Finish by {date}", date=date_of(s["finish_by"])) if s.get("finish_by") else e(s["when"])
        takes = f', {t("time needed:")} {e(s["takes"][:1].lower() + s["takes"][1:])}' if s.get("takes") else ""
        parts = [f'<section class="step"><label><input type="checkbox" data-k="{key}"><span><h3>{t("Step {n}.", n=n)} {e(s["title"])}</h3>'
                 f'<span class="soft small">{when}{takes}</span></span></label><div class="body">']
        if s.get("why"):
            parts.append(f'<p>{e(s["why"])}</p>')
        parts.append("<ol>" + "".join(f"<li>{e(d)}</li>" for d in s["do"]) + "</ol>")
        for name, title in (("need", "You need"), ("cost", "Cost")):
            if s.get(name):
                parts.append(f"<p><strong>{t(title)}:</strong> {e(s[name])}</p>")
        if s.get("link"):
            parts.append(f'<p><strong>{t("Where:")}</strong> {link(s["link"])}</p>')
        if s.get("warning"):
            parts.append(f'<p class="warn">{t("Careful:")} {e(s["warning"])}</p>')
        out.append("".join(parts) + f'<p><strong>{t("Done when:")}</strong> {e(s["done_when"])}</p></div></section>')
    if g.get("documents"):
        tone = {"ready": "good", "todo": "warn", "optional": "soft"}
        out.append(f"<h2>{t('Documents')}</h2>" + table((t("Document"), t("How to get it"), t("Status")), [
            (e(d["name"]), e(d["how"]), f'<span class="{tone[d["status"]]}">{t(DOC_STATUS[d["status"]])}</span>') for d in g["documents"]]))
    if g.get("costs"):
        out.append(f"<h2>{t('Money')}</h2>" + table((t("Item"), t("Amount"), t("Who pays")), [
            (e(c["item"]), e(c["amount"]), e(c.get("who_pays"))) for c in g["costs"]]))
    for name, title in (("watch_out", "Watch out for"), ("ask_them", "Questions to ask before you apply")):
        if g.get(name):
            out.append(f"<h2>{t(title)}</h2>{listing(g[name])}")
    if g.get("glossary"):
        out.append(f"<h2>{t('Words explained')}</h2>" + table((t("Word"), t("Meaning")), [(e(w["term"]), e(w["meaning"])) for w in g["glossary"]]))
    out.append(f"<h2>{t('Sources')}</h2><ul>" + "".join(
        f'<li>{link(s["url"], s["title"])} ' + (f'<span class="soft small">{t("checked {date}", date=date_of(s["checked"]))}</span></li>' if s["checked"]
                                                 else f'<span class="warn small">{t("not opened")}</span></li>')
        for s in g["sources"]) + "</ul>")
    written = t("Written {date}. Rules and dates change. Open the official page again before you pay or submit. "
                "This is guidance, not a promise of admission, funding or a visa.", date=date_of(g["prepared"]))
    out.append(f'<p class="soft small">{written}</p>')
    counted = t("{done} of {total} steps done")
    script = SCRIPT
    if counted != "{done} of {total} steps done":
        script = SCRIPT.replace("boxes.filter(b=>b.checked).length+' of '+boxes.length+' steps done'",
                                f"'{counted}'.replace('{{done}}',boxes.filter(b=>b.checked).length.toLocaleString('bn-BD'))"
                                ".replace('{total}',boxes.length.toLocaleString('bn-BD'))")
    return page(f'{g["title"]}: {t("application guide")}', "\n".join(out), script=script, lang=g.get("language", "en"))


FUND = {"full": "Full funding", "partial": "Part funding", "tuition_only": "Tuition only", "none": "No funding", "unknown": "Funding not confirmed"}


def place(item):
    return e(", ".join(v for v in (item.get("provider"), item.get("country")) if v))


def countdown(day, today):
    left = (day - today).days
    tone = "bad" if left < 0 else "warn" if left <= CLOSING_SOON_DAYS else "soft"
    words = "passed" if left < 0 else "today" if left == 0 else f"{left} day{'s' * (left != 1)} left"
    return f'<span class="{tone}">{words}</span>'


def when_cell(item, today):
    due = parse_day(item.get("deadline"))
    if not due:
        return e(item.get("deadline_note") or "Not announced")
    first = parse_day(item.get("act_by"))
    if first and today <= first < due:
        return (f'<strong>{nice(item["act_by"])}</strong><br>{e(item["act_by_note"])}<br>{countdown(first, today)}'
                f'<br><span class="soft small">Final deadline {nice(item["deadline"])}</span>')
    return f'{nice(item["deadline"])}<br>{countdown(due, today)}'


def render_shortlist(doc, today):
    # Numbers must match "/guide 3", so they come from the ranking, not this filtered list.
    items = [(n, doc["items"][k] | view(doc["items"][k], today)) for n, k in enumerate(doc["last_ranking"], 1)
             if doc["items"][k]["status"] == "ranked"]
    if not items:
        raise UserError("nothing ranked yet; run /rank first")
    body = ["<h1>Your best options</h1><p>Best match first. Scores compare these options with your profile. They are not your chance of "
            f"winning. Made on {nice(today.isoformat())}.</p>",
            table(("#", "Option", "Match", "Funding", "Next date"), [
                (n, f'{link(i["url"], i["title"])}<br><span class="soft small">{place(i)}</span>',
                 f'<strong>{i["score"]}</strong> / 100<br>{e(i["verdict"])}',
                 f'{FUND.get(i.get("funding"), "")}<br><span class="soft small">{e(i.get("funding_note"))}</span>', when_cell(i, today))
                for n, i in items])]
    for n, i in items:
        flags = [g["note"] for g in i["gates"].values() if g["verdict"] == "FLAG"]
        body.append(f'<section class="card"><h3>{n}. {e(i["title"])}</h3>'
                    + (f'<p><strong>Why it suits you</strong></p>{listing(i["strengths"])}' if i["strengths"] else "")
                    + (f'<p><strong>What is missing</strong></p>{listing(i["gaps"])}' if i["gaps"] else "")
                    + (f'<p class="warn">Check these first</p>{listing(flags)}' if flags else "")
                    + (f'<p><strong>Extra step:</strong> {e(i["extra_step"])}</p>' if i.get("extra_step") else "")
                    + f'<p class="soft small">Official page checked {nice(i.get("checked"))}. For the full steps, type /guide {n}</p></section>')
    return page("Your best options", "\n".join(body), wide=True)


def render_dashboard(doc, rows, today):
    def with_early_date(row):
        # The tracker stores only the final deadline; an earlier required date lives with the saved opportunity.
        saved = doc["items"].get(row["key"], {})
        return describe(row, today) | {k: saved.get(k) for k in ("act_by", "act_by_note", "deadline_note")}

    def next_date(row):
        first = row["act_by"]
        return min(row["deadline"] or "9999", first if first and first >= today.isoformat() else "9999")

    active = sorted((with_early_date(r) for r in rows if r["status"] in OPEN), key=next_date)
    preparing = [r for r in active if r["status"] == "preparing"]
    sent = [r for r in active if r["status"] != "preparing"]
    started = {r["key"] for r in rows}
    ranked = sorted((i for k, i in doc["items"].items() if i["status"] == "ranked" and k not in started
                     and not any(g["verdict"] == "FAIL" for g in i["gates"].values())), key=lambda i: -i["score"])
    watch = [i for k, i in doc["items"].items() if i["status"] == "closed" and i.get("recurring") and k not in started]
    done = [r for r in rows if r["status"] not in OPEN]
    unchecked = [i for k, i in doc["items"].items() if i["status"] in ("new", "unreachable", "check_manually") and k not in started]

    def name(r):
        return f'{link(r["url"], r["title"])}<br><span class="soft small">{place(r)}</span>'

    def note(r):
        return e(r["notes"].split(" | ")[-1])

    body = ["<h1>Your study search</h1>",
            f'<p>{len(preparing)} being prepared, {len(sent)} sent and open, {len(ranked)} good options not started. '
            f'Updated {nice(today.isoformat())}.</p>']
    if preparing:
        body.append(f'<div class="card next"><p class="soft small">Work on this next</p><p class="big">{e(preparing[0]["title"])}</p>'
                    f'<p>{when_cell(preparing[0], today)}</p></div>')
    sections = (
        ("Being prepared", ("Application", "Deadline", "Last note"), [(name(r), when_cell(r, today), note(r)) for r in preparing]),
        ("Sent, waiting", ("Application", "Status", "No news for", "Last note"),
         [(name(r), e(r["status"].capitalize()), f'{r["days_quiet"]} days' if r["days_quiet"] is not None else "", note(r)) for r in sent]),
        ("Good options not started", ("Option", "Match", "Funding", "Next date"),
         [(name(i), f'<strong>{i["score"]}</strong> {e(i["verdict"])}', FUND.get(i.get("funding"), ""), when_cell(i, today)) for i in ranked]),
        ("Saved, not checked yet", ("Option", "Funding", "Deadline, not confirmed"),
         [(name(i), FUND.get(i.get("funding"), ""), when_cell(i, today)) for i in unchecked]),
        ("Closed now, usually opens again", ("Option", "Last deadline"), [(name(i), nice(i.get("deadline")) or "Not known") for i in watch]),
        ("Finished", ("Application", "Result"), [(name(r), e(r["status"].replace("_", " ").capitalize())) for r in done]))
    shown = [f"<h2>{title}</h2>" + table(heads, cells) for title, heads, cells in sections if cells]
    body += shown or ["<p>Nothing saved yet. Start with /setup, then /search.</p>"]
    return page("Your study search", "\n".join(body), wide=True)


def inline(text):
    text = e(text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"(?<!\*)\*([^*\s][^*]*)\*(?!\*)", r"<em>\1</em>", text)


def markdown(source):
    """The subset letters and CVs need: headings, lists, paragraphs, bold, italic, links."""
    out, para, kind = [], [], None

    def flush(close=True):
        nonlocal kind
        if para:
            # Two trailing spaces keep a line break, as in an address block.
            joined = "".join(inline(p.strip()) + ("<br>" if p.endswith("  ") else " ") for p in para).strip()
            out.append(f"<p>{joined.removesuffix('<br>')}</p>")
            para.clear()
        if close and kind:
            out.append(f"</{kind}>")
            kind = None

    for line in re.sub(r"<!--.*?-->", "", source, flags=re.S).splitlines():
        head, item = re.match(r"(#{1,3})\s+(.+)", line), re.match(r"\s*([-*]|\d+\.)\s+(.+)", line)
        if head:
            flush()
            out.append(f"<h{len(head[1])}>{inline(head[2])}</h{len(head[1])}>")
        elif item:
            tag = "ol" if item[1][0].isdigit() else "ul"
            flush(close=kind != tag)
            if not kind:
                kind = tag
                out.append(f"<{tag}>")
            out.append(f"<li>{inline(item[2])}</li>")
        elif not line.strip():
            flush()
        elif kind and line.startswith("  ") and out[-1].endswith("</li>"):
            out[-1] = out[-1][:-5] + " " + inline(line.strip()) + "</li>"
        else:
            if kind:
                flush()
            para.append(line)
    flush()
    return "\n".join(out)


DOC_CSS = """@page{size:A4;margin:22mm 20mm}body{font:11.5pt/1.45 "Times New Roman",Times,"Noto Serif Bengali",serif;color:#000;max-width:170mm;margin:0 auto}
h1{font-size:18pt;margin:0 0 4pt}h2{font-size:12.5pt;margin:13pt 0 4pt;border-bottom:.6pt solid #888;padding-bottom:2pt;break-after:avoid}
h3{font-size:11.5pt;margin:8pt 0 1pt;break-after:avoid}p{margin:0 0 7pt}ul,ol{margin:2pt 0 7pt;padding-left:16pt}li{margin:1.5pt 0;break-inside:avoid}a{color:#000}"""


def find_browser():
    names = ("msedge", "google-chrome", "chrome", "chromium", "chromium-browser", "microsoft-edge")
    fixed = (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")
    return next((p for p in map(shutil.which, names) if p), None) or next((p for p in fixed if Path(p).exists()), None)


def make_pdf(source, target):
    """Print with Edge or Chrome. Returns the page count, or None if no PDF came out."""
    refuse_kept(target)
    browser = find_browser()
    if not browser:
        return None
    try:
        target.unlink(missing_ok=True)  # so an old PDF can never pass for a new one
    except OSError as exc:
        raise UserError(f"close {target.name} first, it is open in another program") from exc
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        try:
            subprocess.run([browser, "--headless", "--disable-gpu", "--disable-extensions", f"--user-data-dir={profile}",
                            "--no-pdf-header-footer", f"--print-to-pdf={target}", source.as_uri()],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=50, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
    if not target.exists():
        return None
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", target.read_bytes())) or None


def cmd_doc(args):
    source = args.infile.resolve()
    if source.suffix != ".md":
        raise UserError("--in must be a .md file")
    try:
        raw = source.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise UserError(f"cannot read {source}: {exc}") from exc
    left = re.findall(r"\[(?:YOUR|TODO|ADD|CHECK)\b[^\]]*\]", raw)
    if left:
        raise UserError("unfinished placeholders: " + ", ".join(sorted(set(left))))
    body = markdown(raw)
    words = len(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())
    target, pdf = source.with_suffix(".html"), source.with_suffix(".pdf")
    refuse_kept(pdf)
    write_atomic(target, f'<!doctype html><html lang="{e(args.lang)}"><head><meta charset="utf-8"><title>{e(source.stem)}</title>'
                         f"<style>{DOC_CSS}</style></head><body>{body}</body></html>")
    pages = make_pdf(target, pdf)
    print(f"words: {words}\nhtml: {target}")
    print(f"pdf: {pdf} ({pages} page{'s' if pages != 1 else ''})" if pages else
          "pdf: not made (Edge or Chrome is missing, or printing failed). Open the html file and print it to PDF.")
    problems = []
    if args.max_words and words > args.max_words:
        problems.append(f"{words - args.max_words} words over the limit of {args.max_words}")
    if args.max_pages and pages and pages > args.max_pages:
        problems.append(f"{pages} pages, limit is {args.max_pages}")
    for p in problems:
        print(f"TOO LONG: {p}")
    return 1 if check_made_pdf(pdf if pages else None, source.stem, args) or problems else 0


def check_made_pdf(pdf, name, args):
    """Say what is wrong with the PDF just made, and what was not checked. True when something must be fixed."""
    if not pdf:
        print("Not checked: the PDF itself, because none was made.")
        return False
    try:
        results = check_pdf.check(pdf, args.max_pages, args.max_mb, contact=name.lower().startswith("cv"))
    except UserError as exc:
        print(f"Not checked: {exc}")
        return False
    print("\n".join(check_pdf.report_lines(results)))
    return any(state == "problem" for _, state, _ in results)


def finish(path, content):
    path = Path(path).resolve()
    if path.suffix != ".html":
        raise UserError("--out must end in .html")
    write_atomic(path, content)
    print(f"report: {path}")
    return 0


def cmd_guide(args):
    guide = read_json(args.infile)
    errors, warnings = check_guide(guide)
    for w in warnings:
        print(f"plainer: {w}")
    if errors:
        raise UserError("guide not written:\n  - " + "\n  - ".join(errors))
    folder = args.infile.resolve().parent  # <project>/documents/applications/<key>
    if folder.parent.name == "applications" and folder.parent.parent.name == "documents":
        sync_guide(folder.parents[2], folder.name, load_guide(args.infile))  # remembers ticks and papers across rebuilds
    return finish(args.out or args.infile.with_suffix(".html"), render_guide(guide))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    base = argparse.ArgumentParser(add_help=False)
    base.add_argument("--state", type=Path, default=STATE)
    base.add_argument("--tracker", type=Path, default=TRACKER)
    base.add_argument("--today", type=date.fromisoformat, default=date.today())
    base.add_argument("--out", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("guide", parents=[base])
    p.add_argument("--in", dest="infile", type=Path, required=True)
    p.set_defaults(func=cmd_guide)
    sub.add_parser("shortlist", parents=[base]).set_defaults(
        func=lambda a: finish(a.out or REPORTS / "shortlist.html", render_shortlist(load(a.state), a.today)))
    sub.add_parser("dashboard", parents=[base]).set_defaults(
        func=lambda a: finish(a.out or REPORTS / "dashboard.html", render_dashboard(load(a.state), read_rows(a.tracker), a.today)))
    p = sub.add_parser("doc")
    p.add_argument("--in", dest="infile", type=Path, required=True)
    p.add_argument("--max-words", type=int)
    p.add_argument("--max-pages", type=int)
    p.add_argument("--max-mb", type=float, default=check_pdf.DEFAULT_MB, help="the upload limit of the programme")
    p.add_argument("--lang", default="en")
    p.set_defaults(func=cmd_doc)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(run(main))
