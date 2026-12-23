---
description: Practise for a scholarship, admission or visa interview
---
# /interview

Input `$ARGUMENTS`: a number or name from your applications, and optionally `visa`.

1. `python tools/tracker.py list`. Match the application. Read its folder: the guide and the exact documents that were sent. Answers must agree with them.
2. Ask the date, format, length, language and who will be there. Skip what is known.
3. Read `.claude/skills/academic-assistant/interview.md`. Look at the official site for how the interview is run and scored. Mark reports from past candidates as unofficial.
4. Write `documents/applications/<key>/interview.md`: ten likely questions, for each the true story from the profile to use and the point to make; the two hardest
   questions about this student's weak spots; three good questions to ask them; what to do the day before and on the day, step by step, with the
   time in the student's time zone.
5. Offer a practice round and follow the "Practice round" section.
6. Save new true facts to the profile. If the interview is confirmed: `python tools/tracker.py set --key <key> --status interview --note "..."`.
