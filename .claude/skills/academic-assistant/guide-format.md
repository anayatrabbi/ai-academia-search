# Guide format

Write `documents/applications/<key>/guide.json`, then run
`python tools/report.py guide --in documents/applications/<key>/guide.json`.
The tool refuses a guide with missing parts and lists what to fix. Fix the content; never fill a gap with a guess.
`examples/guide.json` shows the shape. Its facts belong to that one
award: never copy them into another guide.

```json
{
  "title": "", "provider": "", "country": "", "language": "en",
  "prepared": "YYYY-MM-DD (today)",
  "deadline": "YYYY-MM-DD or null", "deadline_note": "exact time and time zone, or how to find the date",
  "summary": "2 or 3 sentences: what it is, what it pays, who it is for",
  "verdict": "One sentence: can you apply, and what decides it",
  "facts": [{"label": "", "value": "", "status": "verified | unverified | estimate", "source_url": "page that states it"}],
  "eligibility": [{"requirement": "", "you": "", "status": "met | fixable | unclear | not_met", "action": "needed unless met"}],
  "steps": [{"title": "", "why": "", "do": ["one action", "next action"], "need": "", "cost": "", "takes": "",
             "link": "https://", "finish_by": "YYYY-MM-DD", "when": "only if there is no date",
             "warning": "", "done_when": "", "after_deadline": false}],
  "documents": [{"name": "", "how": "", "status": "ready | todo | optional"}],
  "costs": [{"item": "", "amount": "", "who_pays": ""}],
  "watch_out": [""], "ask_them": [""],
  "glossary": [{"term": "", "meaning": ""}],
  "sources": [{"title": "", "url": "", "checked": "YYYY-MM-DD"}]
}
```

## Rules
- **Steps cover the whole way**, not only the form: confirm the rules, home-country papers, tests, referees, writing,
  the application, any second application or nomination, interview, result, visa, travel. Steps after the deadline get
  `"after_deadline": true`.
- **Order by date.** Slow things first: referees, transcripts, attestation, tests, passport.
- **Set `finish_by` earlier than the real deadline.** Plan to submit at least 3 days early, because sites fail on the last day.
  If time is short, say honestly which step is most likely to fail.
- **`verified` means a reader agent opened the official page today** and quoted it saying so. Anything else is `unverified` or `estimate`.
- **`checked` is the day that page was opened.** A page nobody could open gets `"checked": null`, and the guide says "not opened".
- **Facts must include** the deadline (label it `Deadline`), what is paid, what is not paid, who can apply, and language rule.
- **`ask_them`** holds questions the student can copy into an email.
- `watch_out` includes scams that fit this case: agents asking for money for a free application, "guaranteed" awards.
