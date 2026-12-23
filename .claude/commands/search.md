---
description: Find programmes, scholarships and other funding that fit your profile
---
# /search

Input `$ARGUMENTS`: nothing (use the profile), a country, a subject, or a type (`scholarship`, `phd`, `assistantship`, `tuition-free`).
Words typed here override the profile for this search only.

Read `profile/profile.md` (missing: run /setup first), then `web-research.md`, `sources.md`, and `home/<country>.md` in
`.claude/skills/academic-assistant/`. No `home/` file for their country: say so and carry on.

Never open an outside page or run a web search in this session. `page-reader` agents do both, as `web-research.md` says.
Give them addresses, searches, questions, citizenship, degree and subject. Never the profile.

## 1. Close what has expired
`python tools/opportunities.py sweep`. (Linux and macOS: `python3`.) Mention anything closing soon at the end.

## 2. Search in four directions
1. **Government awards** of each target country for the student's citizenship.
2. **University awards** and fee waivers for the degree and subject.
3. **Programmes** that fit, including tuition-free ones and Erasmus Mundus.
4. **Other paid routes**: assistantships, paid PhD posts, home-country and development-bank money, exchanges.

Ask `page-reader` to open the official sources for each target country first, then to search with the year and the student's country, for example
"Hungary government scholarship 2027/28 master Bangladesh". Start independent readers together. For "any country", start with the
awards open to the student's citizenship and pick about six countries where their profile and budget fit; say which and why.
Do not stop at the famous names: aim for 8 to 15 real options including some less known ones.

## 3. Read the official page of each promising result
Ask `page-reader` for: exact name, who gives it, level, who can apply, what it pays, opening date, deadline, start term.
Look for the **hidden extra step** (`evaluation.md`). If only an aggregator could be read, save it with `source_type: "aggregator"`;
/rank must confirm it later. Save only what a reader returned, and report its `warnings`.

**No official page opens** (blocked, site down, no connection): still save what the search found. Use `source_type: "aggregator"`
even for an official address, because nobody has read it. Set `funding: "unknown"`, `deadline: null`, and put any date in
`deadline_note` as "seen in a search, not checked: ...".

## 4. Save
Write a JSON array to a temporary file outside the project, then `python tools/opportunities.py add --results <file>`:
```json
[{"title": "", "provider": "", "country": "", "kind": "programme|scholarship|assistantship|research_position|exchange|short_course|other",
  "levels": ["master"], "field": "", "funding": "full|partial|tuition_only|none|unknown", "funding_note": "", "opens": null,
  "deadline": "YYYY-MM-DD or null", "deadline_note": "", "act_by": null, "act_by_note": "", "intake": "2027", "url": "", "source_type": "official|aggregator",
  "extra_step": null, "recurring": true, "fit": "high|medium|low"}]
```
- `intake` is only the start year, or year and term if there are several.
- `deadline` is this year's confirmed date only. An old date goes in `deadline_note` as "last year: ...".
- `act_by`: if something is due **before** the final deadline (admission application, nomination, registration), put that date here and say
  what it is in `act_by_note`. The countdown uses it.
- Several different awards on one page: add `"distinct": true`.
- If the tool reports `invalid`, correct those entries and add them again.

## 5. Show
A table of new results, best first: number, name (linked), country, what it pays, deadline with days left, one reason it fits, one thing to check.
Then, in plain words:
- anything closing within 21 days
- any **unconfirmed** date within 30 days, with the link: "check this today", because the countdown cannot see it
- any option that needs a nomination or a second application
- what you could not open or confirm

Say that this is a first look. End with: "Type /rank and I will check each one against your profile."

## Rules
Never invent an award, link, date or amount. Never list a closed call as open: save it, and list it under "Opens again later".
