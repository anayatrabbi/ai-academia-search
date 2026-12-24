---
description: Write your statement, CV, reference requests and emails for one option
---
# /apply

Input `$ARGUMENTS`: a number from the last ranking or a name, and optionally one document (`statement`, `cv`, `reference`, `professor`, `plan`).
The agent prepares. **The student submits.** Never log in, fill in, pay or send for them.

## 1. Prepare
Find the option with `python tools/opportunities.py show`. If its folder has no `guide.json`, or that guide is over 14 days old, do /guide first.
Read `profile/profile.md`, the guide, `documents.md` and `plain-language.md`. Have the official document rules read again, as
`web-research.md` says: length, questions, format, AI policy. Keep a copy with `tracker.py rules` as /guide does.

**The AI rule comes first. Settle it before writing anything**, and tell the student in its own words what it says.
- Forbidden: no draft text at all. Give an outline, questions, and feedback on their own writing.
- Allowed with a condition (for example a declaration): say the condition and add it to the checklist.
- Silent or allowed: say so.
- The rules cannot be opened: ask the student to paste them. Without them, say that the AI rule is **not checked** and that some
  programmes forbid AI-written text, and offer an outline and questions. Write a full draft only if the student still asks for it.

**List every question the call asks**, numbered, in its own words, including ones hidden in a sentence such as "tell us how".
No questions in the call: say so.

List which documents this application needs and which exist: `python tools/plan_data.py show --key <key>` gives the saved steps,
papers and referees. Ask which to start with; suggest the slowest (usually the reference request).

If the guide has an eligibility result of "You do not meet this", say so before writing anything and ask whether to continue.

## 2. Ask before writing
For a statement, ask up to five questions the profile cannot answer: what started the interest, the project they are proudest of and
their own part in it, why this programme, the plan after, anything the reader may question. Wait for the answers. Save new facts to the
profile under "Facts confirmed later".

## 3. Draft
Follow `documents.md`. Save Markdown in `documents/applications/<key>/`. Mark a missing fact as `[ADD: what is needed]`; the PDF tool
refuses to print while one remains.

## 4. Review with fresh eyes
1. `python tools/copy_check.py --key <key>` finds five or more words in a row taken from the saved rules. Rewrite each in the
   student's own words. Exit 2 means copying was **not checked**: say so.
2. Send the drafts, the official rules, the numbered questions and the relevant profile facts to the `application-reviewer` agent.
3. For each entry in `changes`, apply it if it is true. Reject any that adds a fact the student has not confirmed. Each
   `unsupported` claim is removed, or asked about and kept only after they confirm it.
4. **Review the final text again.** After all corrections, run `copy_check.py` again and send the new text to a fresh
   `application-reviewer`. Corrections can add new mistakes. Stop after this second review and tell the student what is still open.

Show the student the questions as a list, each **answered** (and where) or **missing**. A missing question is never filled with an
invented answer: ask them.

## 5. Build
`python tools/report.py doc --in <file>.md --max-words N --max-pages N`, using the official limits. Open the PDF with `Read` and look at
every page. Fix cut-off lines, a heading alone at the page end, or a last page with two lines.

## 6. Save and show
Only what the student has said: a paper they have finished, `python tools/plan_data.py paper --name "<name as listed>" --status ready`;
a referee, `python tools/plan_data.py referee --name "..." --role "..." --key <key> --status to_ask` (`asked` only after they sent
the request themselves). A draft you wrote is not ready until they say so.

Then show:
- the files, with word and page counts against the limits
- a checklist of the official rules: met or not met
- sentences the student must check because only they know if they are true
- what is still missing before submission

Say: "Read it aloud and change what does not sound like you. An interviewer may ask about any line."
Then: "When you have submitted it, type /outcome <name> submitted."
