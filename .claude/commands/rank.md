---
description: Check every saved option against your profile and put the best first
---
# /rank

Input `$ARGUMENTS`: nothing (up to 10 unchecked options), words to filter by, `--all` (check everything again), `--limit N`.

## 1. Choose
Run `python tools/opportunities.py sweep`, then
`python tools/opportunities.py candidates --limit 10` (add `--all` or `--focus "<words>"`).
Nothing eligible: say so, show what is closing soon, offer /search, stop. If saved options were set aside after failed
reads, say that too and offer `/rank --all`.
Read `profile/profile.md`, `evaluation.md` and `web-research.md`.

## 2. Read, then judge
Never open an outside page in this session. Send the options to `page-reader` agents, about 4 to each, at the same time. Give each
agent only: name, provider, address and year of each option, the citizenship, degree and subject, and these questions: who can apply,
the deadline and time zone, anything due earlier, opening date, what it pays, the extra step, whether the call is closed.
A page it cannot open: follow the next steps in `web-research.md`. **Never give a reader the profile.**

Then judge. For up to 4 options, do it yourself from the reader results. For more, send groups of about 4 to `opportunity-checker`
agents at the same time. Give each: the option list from step 1, the full text of `evaluation.md`, the reader results for those
options, the citizenship, and **only** the profile facts needed to judge (degree, subject, grade and scale, tests, work years,
funding need, goal, limits). Leave out name, email, phone and referees.

Each option comes back as:
```json
{"key": "copied exactly", "status": "scored|closed|unreachable", "reason": "needed for closed and unreachable",
 "official_url": "", "deadline": "YYYY-MM-DD or null", "deadline_note": "",
 "act_by": "YYYY-MM-DD or null: anything due before the deadline", "act_by_note": "", "opens": null, "extra_step": "",
 "funding": "full|partial|tuition_only|none|unknown", "funding_note": "",
 "gates": {"eligibility": {"verdict": "PASS|FLAG|FAIL", "note": ""}, "timing": {}, "funding": {}},
 "scores": {"academic": 0, "funding": 0, "alignment": 0, "feasibility": 0},
 "strengths": ["up to 3"], "gaps": ["up to 3, each with what to do"], "guard": "the reader's warnings in one line, or empty"}
```
`closed` needs proof on the page. A page that will not open is `unreachable`, never closed.
Notes, strengths and gaps are read by the student: follow `plain-language.md`.

## 3. Confirm the top results yourself
For the best three, send a fresh `page-reader` to the official page again and ask for the deadline, any earlier date, and who can apply.
Correct the JSON if it differs. Report every warning a reader returned.

## 4. Save and build the report
Write all results to one temporary JSON file, then
`python tools/opportunities.py score --results <file>` and `python tools/report.py shortlist`.
If `errors` is not empty, fix and run those again. Never hide an option that failed to save.

**Nothing in `ranked`** (no page could be read, or all closed or excluded): do not run the shortlist. There are no numbers, so
show sections 4 and 5 below, any unconfirmed date that is close, and end with: "Open these links yourself, or try /rank again
later. For steps on one now, type /guide and its name." An option that failed three times is set aside; `/rank --all` brings it back.

## 5. Show
With a ranking:

1. **My advice** in two or three sentences: which one to three to work on, and why. Weigh deadline and effort, not only score.
2. The ranked table from the tool: number, name, match, funding, deadline and days left, main gap.
3. For the top three: why it fits, what is missing, the extra step.
4. **Not possible now**: each excluded option with the quoted rule.
5. **Could not check**: with the link to open by hand.
6. The path of `reports/shortlist.html`.

Say that the score is a match, not a chance of winning. End with: "Type /guide 1 for the full steps."
