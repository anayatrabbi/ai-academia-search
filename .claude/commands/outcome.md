---
description: Record what happened (submitted, interview, result) and get the next step
---
# /outcome

Input `$ARGUMENTS`: a name and what happened, or nothing to see the list.

1. `python tools/tracker.py list` (add `--all` to include finished ones). Nothing open: say so and list the finished ones. Without input, show the open applications: being prepared (days left), sent (days without news). Ask which one changed.
2. Record it: `python tools/tracker.py set --key <key> --status <status> --note "<short fact>"`.
   Open: `preparing submitted interview waitlisted admitted awarded`. Finished: `accepted rejected declined withdrawn no_response`.
   For `submitted`, add `--submitted <date>` if it was not today. For news that changes nothing, use `--news`.
   If they finished a step or a paper, or a referee moved on, record it too:
   `python tools/plan_data.py show --key <key>` lists them, then `tick --key <key> --step <id>`, `paper --name "..." --status ready`
   or `referee --name "..." --key <key> --status <to_ask|asked|agreed|sent|declined>`.
3. Say what to do now, as short steps (`python tools/plan_data.py today` shows missed dates and who has not answered):
   - **submitted**: save the confirmation and copies of all files; when results are expected; what else is due (references, nomination, second application).
   - **interview**: offer /interview.
   - **admitted or awarded**: read the offer with them. List what must be accepted by when, what is not paid, conditions, visa steps from the
     official government page. Compare offers in a table if there is more than one. They decide.
   - **waitlisted**: what to send, if the rules allow it, and a plan B from the shortlist.
   - **rejected**: be kind and short. Write down any feedback. Name one thing to improve and the next open option. Do not guess the reason.
4. **Quiet applications**: if the official result date has passed by 14 days or more, offer to draft one short polite email. Before that date, do not.
   Never send it yourself.
5. If three or more results are recorded (`list --all`), point out a pattern only if there really is one, and suggest a change to the search or profile.
