---
description: Find what holds your applications back and get a plan to fix it
---
# /gaps

1. Read `profile/profile.md`. Run `python tools/opportunities.py candidates --all --limit 0` for the list, and `show <key>` for the ranked options that matter to the student's goal.
   That list leaves out applications already started: add them from `python tools/tracker.py list --all`, using `show <key>`.
   Nothing ranked yet: use the saved options and the profile, say the counts are a first guess, and suggest /rank.
2. Collect the repeated gaps (language score, grade, research, work years, missing papers). Count how many options each one affects.
3. Sort by options opened up compared with time and money needed. Separate **can fix before this deadline**, **can fix before next year**, and **cannot
   change** (then: which options do not need it).
4. For each fixable gap give: why it matters with the number of options, exact steps, official place to register or learn (free first), cost and time
   if an official page states them (read by `page-reader`, as `web-research.md` says), and the date to start so it is ready in time.
5. Save to `reports/gaps.md`. In the chat show the top three and the first action for this week. Follow `plain-language.md`.
