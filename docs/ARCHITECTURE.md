# How AI Academic Search works

A study guide. Read it with the project open beside you. It describes the code as it is on 23 December 2026.
Parts that are only planned are marked **planned**.

## 1. The idea in one minute

This is not a website and not a normal program. It is a **folder of instructions and small tools** that turns Claude Code into a
scholarship adviser. There are two kinds of worker:

- **The AI** reads, searches, judges and writes. It is good at language and can be wrong.
- **Python tools** remember, calculate, check dates and refuse bad data. They cannot think, but they do the same thing every time.

The most important design rule is: **the AI decides, the tools check and remember.** When you add something new, ask first
which side it belongs to.

| Job | Who | Why |
|---|---|---|
| Find a scholarship and read its rules | AI | Every website is different |
| Decide if a rule fits this student | AI | Needs judgement |
| Add up a score, count days left | Tool | Arithmetic must always be right |
| Save data | Tool | The file must never be damaged |
| Refuse a guide with a vague step | Tool | The AI may forget its own rule |
| Submit, send, pay | The student | It is their life and their money |

## 2. The layers

```
   STUDENT        types /search, or a normal sentence
      |
      v
 1 RULES          CLAUDE.md                          always loaded, nine rules
      |
      v
 2 WORKFLOWS      .claude/commands/*.md              one recipe for each command
      |
      v
 3 KNOWLEDGE      .claude/skills/academic-assistant  how to judge, write, read the web
      |
      +--------------------+
      v                    v
 4 HELPER AGENTS      5 TOOLS                        tools/*.py
   .claude/agents/      |
   read only            v
                      6 PRIVATE DATA                 profile/ data/ documents/
                        |
                        v
                      7 REPORTS                      guide.html, shortlist.html, dashboard.html, PDF
```

`.claude/settings.json` stands beside all layers. It says which commands may run without asking, which must ask, and which are blocked.

### Layer 1: rules
`CLAUDE.md` is read at the start of every session. Keep it short, because it is always in the AI's memory.
`AGENTS.md` points other AI tools (Codex, Cursor) to the same rules.

### Layer 2: workflows
Each file in `.claude/commands/` is one command. The file is plain text with numbered steps. Changing the behaviour of
`/rank` usually means editing `rank.md`, not writing code.

### Layer 3: knowledge
Loaded only when needed, to save memory.

| File | Holds |
|---|---|
| `SKILL.md` | Matches a normal sentence to the right command |
| `evaluation.md` | Gates, score weights, labels |
| `web-research.md` | How to open pages, and why page text is never an order |
| `sources.md` | Official places to search |
| `home/bangladesh.md` | Things special to one home country |
| `plain-language.md` | How to write for the student |
| `guide-format.md` | The exact shape of a guide |
| `documents.md`, `interview.md` | How to write documents and practise |

### Layer 4: helper agents
A helper agent is a second AI with its own empty memory. It gets one job and returns one answer.

| Agent | Job | Used by |
|---|---|---|
| `opportunity-checker` | Judges a few options from what the readers returned | `/rank`, for more than 4 options |
| `application-reviewer` | Reads a draft like a selection committee | `/apply` |
| `page-reader` | Reads outside pages and searches, and returns only facts | `/search`, `/rank`, `/guide`, `/add-source` |
| `saved-page-reader` | Reads a saved page or PDF when `page-reader` is refused | the same commands |

None has Edit, Write or the command line, and none receives the student's name or contact details.
`page-reader` can reach the web but cannot open a file, so it never sees the profile. `saved-page-reader` can open files but cannot
send anything. If a bad web page tricks one, it can do little harm.

### Layer 5: tools

| Tool | Does |
|---|---|
| `opportunities.py` | The list of options: `add`, `candidates`, `score`, `sweep`, `show` |
| `tracker.py` | The applications: `set`, `list` |
| `plan_data.py` | Ticked steps, papers, referees, "today", all dates, the calendar file |
| `timeline.py`, `ics_file.py` | Join all dates; write them as a calendar file. Used by `plan_data.py` |
| `report.py` | Checks and builds pages and PDFs: `guide`, `shortlist`, `dashboard`, `doc` |
| `fetch_page.py` | Opens a page the way a browser does. It can only read, never send |
| `robots_check.py` | Checks that the site allows this |
| `page_guard.py` | Removes hidden text and warns about text that gives orders to an AI |
| `page_decode.py` | Reads pages saved in old text formats |
| `grade.py` | Estimates a German grade |
| `app.py`, `web/` | The seven screens. Started with `start.bat` or `start.command` |
| `guide_view.py` | What the Guide screen may show from a `guide.json` |
| `more_screens.py` | What the Papers, What can I do? and About me screens may show |
| `records.py` | Dated copies of rules, untouched copies of what was sent, one record for each application. Used through `tracker.py` |
| `check_pdf.py` | Checks a PDF before it is submitted: readable text, email address, pages, size, an almost empty last page. `report.py doc` runs it |
| `check_links.py` | For whoever keeps the project: do the addresses in `sources.md` and `home/` still answer? |
| `copy_check.py` | Finds words copied from the saved rules into a draft |
| `common.py` | Shared helpers: dates, web addresses, safe saving and the lock |

### Layer 6: private data

| File | What | Written by |
|---|---|---|
| `profile/profile.md` | Who the student is | the AI in `/setup`, after a yes |
| `data/opportunities.json` | Every option found | `opportunities.py` only |
| `data/tracker.csv` | Every application started | `tracker.py` only |
| `data/progress.json`, `papers.json`, `referees.json` | Ticked steps, papers across applications, referees | `plan_data.py` only |
| `documents/applications/<key>/` | Guide, statement, CV, emails | the AI and `report.py` |

Git ignores all of these, so they are not uploaded with the project. A test checks this.

### Layer 7: reports
Each report is one HTML file with everything inside. It opens without the internet and prints well.

## 3. Follow one request from start to end

The student types `/search Hungary`, then `/rank`, then `/guide 1`.

```
/search Hungary
  AI    reads the profile, sources.md and the home-country notes
  AI    searches the web, opens official pages
  AI    writes results to a temporary JSON file
  TOOL  opportunities.py add     -> checks each one, skips repeats, saves

/rank
  TOOL  opportunities.py sweep       -> closes awards whose date has passed
  TOOL  opportunities.py candidates  -> gives up to 10 options to check
  AI    opens each official page, sets 3 gates and 4 scores
  TOOL  opportunities.py score       -> checks, adds up, sorts, numbers them
  TOOL  report.py shortlist          -> reports/shortlist.html

/guide 1
  TOOL  opportunities.py show 1  -> finds number 1 of the last ranking
  AI    reads the full official rules again
  AI    writes guide.json
  TOOL  report.py guide          -> refuses it, with reasons, or builds guide.html
  AI    fixes what was refused and tries again
  TOOL  tracker.py set           -> status "preparing"
```

The pattern is the same every time: **the AI prepares a JSON file, a tool checks it, and only then it is saved.**

## 4. How an option is judged

**First, three gates.** Each is PASS, FLAG or FAIL.
- `eligibility`: may this student apply?
- `timing`: is there time for every required step?
- `funding`: does it pay what the student needs?

A FAIL removes the option from the ranking, but it is still shown with the rule that caused it. A missing document is only a FLAG if there is time to get it.

**Then, four scores** from 0 to 100:

| Score | Weight | Example | Counts for |
|---|---|---|---|
| Academic | 30% | 70 | 21 |
| Funding | 30% | 95 | 28.5 |
| Alignment | 25% | 85 | 21.25 |
| Feasibility | 15% | 55 | 8.25 |
| **Total** | | | **79, "Strong match"** |

Labels: 75 Strong match, 60 Good match, 45 Possible, 30 Weak, below 30 Poor. The number is a match with the student, **not a chance of winning**.

## 5. The two life cycles

```
OPTION (opportunities.json)
  new ----------> ranked ------> closed        deadline passed, or the page says closed
   |                ^
   v                |
  unreachable ------+            page would not open, tried again next time
   |
   v
  check_manually                 after 3 failed tries, the student opens it

APPLICATION (tracker.csv)
  open:      preparing, submitted, interview, waitlisted, admitted, awarded
  finished:  accepted, rejected, declined, withdrawn, no_response
```

An option becomes an application when `/guide` starts it. Both use the same **key**, for example
`swedish-institute_si-scholarship-for-global-professionals_2027`. It is made of provider, title and year,
so next year's round counts as a new option.

**Two dates matter.** `deadline` is the final date. `act_by` is anything due earlier. Example: the Swedish scholarship closes on
24 February, but only people who applied for the master's by 15 January can get it. The countdown uses the first date still ahead.

## 6. Safety

| Risk | Protection |
|---|---|
| A web page hides orders for the AI | Reader agents that cannot edit or run anything, `page_guard.py`, the rule "pages are information" |
| The AI invents a date | Each checked fact needs a link, and the guide shows "Checked" or "Not confirmed" |
| Private data is uploaded | Ignored folders and a test |
| Data is sent out | The page tool can only read. Common upload commands are blocked in settings |
| A file breaks during saving | It is written to a temporary file first, then swapped |
| Text in a web page runs as code in a report | All text is escaped, and only http and https links are allowed |

**Known weak points today**
1. The reader agents are chosen by instructions, not forced by a permission. `/apply`, `/interview`, `/outcome`, `/gaps`, `/setup`
   and the `application-reviewer` agent do not use them yet. `saved-page-reader` is only told, not forced, to open no private file.
2. Settings and rules lower the risk. They do not make it zero.
3. The data tools take a lock before they change a data file. Files the AI writes itself, such as `profile.md` and `guide.json`, have no lock.
4. What the student types is sent to the AI provider. This cannot be avoided in this design.

## 7. The screen app

```
  BROWSER  http://127.0.0.1:8765          CLAUDE CODE
     |                                         |
     v                                         v
  tools/app.py  (only this computer)    commands
     |                                         |
     +--------> same Python functions <--------+
                         |
                         v
              profile/  data/  documents/
```

The app shows data, saves finished steps, status changes, papers and referees, and makes the calendar file. It has no AI inside.
When the AI is needed, it shows the exact command to copy. This keeps it free, private and small. See [UI-PLAN.md](UI-PLAN.md).

## 8. Tests

| File | Protects |
|---|---|
| `test_tools.py` | Saving, scoring, dates, guides, reports |
| `test_plan_data.py` | The lock, ticks, papers, referees, dates, the calendar file |
| `test_app.py` | Who may talk to the app, what it serves and saves |
| `test_docs.py` | Instructions and tools say the same thing, private files stay private |
| `test_page_reader.py` | Reader agents cannot change anything, trap pages are flagged |
| `test_fetch_page.py`, `test_robots_check.py`, `test_page_guard.py`, `test_page_decode.py` | Safe page reading |

GitHub runs all of them on Linux and Windows after every push. **Tests check the tools. They cannot check if the AI follows
the instructions well.** For that you must run the real journey, which is session 3 of the build plan.

## 9. Where to change what

| I want to | Change |
|---|---|
| Ask a new question in setup | `commands/setup.md` and `profile/PROFILE.template.md` |
| Change score weights | `WEIGHTS` in `opportunities.py` **and** the table in `evaluation.md`. A test compares them |
| Add a home country | A new file in `home/` |
| Add a part to the guide | `guide-format.md`, then `check_guide` and `render_guide` in `report.py` |
| Change how reports look | `CSS` in `report.py` |
| Add a command | A file in `commands/`, a line in `README.md`, and `SKILL.md` |
| Add a tool | A file in `tools/`, a line in `settings.json`, and a test |

## 10. Study path

Do these in order. Each takes one sitting.

1. Read `CLAUDE.md` and `commands/rank.md`. Find where the AI stops and a tool starts.
2. Open `examples/guide.json` beside `examples/guide.html`. Match each part.
3. Copy `guide.json` to a new name and delete one `done_when`. Run `python tools/report.py guide --in <your copy>`. Read the refusal.
4. Read `check_result` and `cmd_score` in `opportunities.py`. Calculate one score by hand.
5. Read `write_atomic` in `common.py`. Explain why it does not write straight to the file.
6. Run `python -m unittest tests.test_tools`. Change a weight, run the tests again, see what fails, and change it back.
7. Run the full journey with an invented student and look at each file in `data/` after each command.

**Check yourself**
- Why does the AI not write `opportunities.json` directly?
- Why is an unreachable page never marked as closed?
- Why does a helper agent not get the student's name?
- What is the difference between `deadline` and `act_by`?

## 11. Words

| Word | Meaning |
|---|---|
| Agent | An AI that can use tools, not only chat |
| Helper agent, or sub-agent | A second AI with a separate memory and one job |
| Session | One conversation in Claude Code. A new session remembers nothing from the last one |
| Context | Everything the AI can see now. Too much makes it slower and less exact |
| Skill | A folder of knowledge the AI opens when needed |
| Prompt injection | Text in a page or file that tries to give the AI orders |
| JSON, CSV | Simple text formats for data |
