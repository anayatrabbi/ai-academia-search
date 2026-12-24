---
description: Delete your personal data from this folder
---
# /reset

Input `$ARGUMENTS`: `profile`, `search`, `documents` or `all`. If empty, ask.

| Part | Files |
|---|---|
| `profile` | `profile/profile.md`, `profile/setup-draft.md` (answers kept from a `/setup` that was stopped) |
| `search` | `data/opportunities.json`, `data/tracker.csv`, `data/progress.json`, `data/papers.json`, `data/referees.json` (ticked steps, papers, referees), everything in `reports/` except `.gitkeep` |
| `documents` | everything in `documents/` except `README.md` and `.gitkeep` files |

1. List the exact files that exist, with sizes. Say that this cannot be undone and offer to copy them to another folder first.
2. Wait for a clear yes to that list. "OK" to an earlier question does not count.
3. Delete only the listed files. Never use a wildcard above these folders, and never touch the template, `.git` or any other file.
   Copies of sent files and rules are marked read-only; delete them too, if they are on the list.
4. Remove application folders that are now empty: their names show what the student applied for.
5. List what is left, to confirm.
