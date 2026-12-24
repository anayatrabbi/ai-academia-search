# Screen plan

Open [ui-mockup.html](ui-mockup.html) in a browser while you read. It is a drawing you can click, with an invented student. Nothing is saved.

## Who it is for
A student who has never used a terminal, may read English as a second language, may use an old laptop, and is worried about missing a date.
The screen must answer three questions without reading a manual:

1. **What is this?** Every term is explained where it appears.
2. **When?** One timeline for everything.
3. **What can I do now?** One next step, and one page with everything possible.

## The main decision: what kind of app

| | A. App on the student's computer | B. Website |
|---|---|---|
| Private data | Stays on their computer | You store it and must protect it |
| Cost to you | None | Hosting, and AI use for every student |
| Needs accounts and passwords | No | Yes |
| Student must install | Python and Claude Code | Nothing |
| New technology | None, Python only | Server, database, login, payments |

**Choice for this plan: A.** It uses the same data files and can be built now. If many students want it but cannot install it, plan B
as a separate project. The screens can stay the same.

## How it works
- `tools/app.py` starts a small server on this computer only and opens the browser.
- Start it by double-clicking `start.bat` on Windows or `start.command` on a Mac. No typing.
- The screen saves simple things itself: finished steps, status, papers, referees.
- When the AI is needed, a button copies the exact command to paste into Claude Code. The app says so in plain words.
- Pages update when Claude has changed the data.

Later, maybe: a button that runs Claude directly. It needs its own safety design, so it is not in this plan.

## Screens

| Screen | Answers | Shows | The student can |
|---|---|---|---|
| **Today** | What do I do now? | One next step, this week, dates that cannot be missed, who has not answered | Tick a step, open the guide |
| **Options** | What did it find? | Match, what it pays, next date, status, options that could not be checked | Start one, filter, search again |
| **Guide** | How do I apply to this one? | Can I apply, pays and does not pay, steps, papers, sources | Tick steps, change status, get help writing |
| **Timeline** | When is everything? | One line for each option with early and final dates, then a dated list | Save all dates to a calendar |
| **Papers and people** | What do I need, from whom? | Each paper once with the applications that need it, and referees | Change a status, write a reminder |
| **What can I do?** | What is possible? | Every command in normal words, and all terms explained | Copy a command, search words |
| **About me** | What does it know? | Goal, studies, tests, money, what is missing | Copy the command to correct it |

## Empty and difficult moments
Each needs a designed screen, not a blank page.

| Moment | Say |
|---|---|
| First start | "Start here: tell it about you." One button |
| No options yet | "Nothing found yet. Next: search." |
| Nothing left this week | "You are up to date. Next date: ..." |
| A date was missed | What happened, whether it can still be saved, and the next option |
| An official page could not be opened | The link, and "Please check this yourself" |
| Data is damaged | What is safe, and how to go back. Never delete it |
| Rejected | Kind and short, then one next option |

## Rules for every screen
- One main button on each screen. Other buttons are quieter.
- Dates always show the day, the days left, and the time in the student's own time zone when a time is known.
- Colour never carries meaning alone. There is always a word or a shape.
- Never show the match number without "not your chance of winning" one click away.
- Each fact shows "Checked" with the date and link, or "Not confirmed".
- Short sentences. No technical words such as key, JSON, state or agent.
- Works at 360 pixels wide, with keyboard only, with a screen reader, and at 200% zoom. Follow WCAG 2.2 AA.
- All text in one language file, so Bangla can be added without touching the code.
- Works without the internet. No outside fonts, scripts or tracking.

## Data the screens need

| Need | Today | Change |
|---|---|---|
| Finished steps | Kept only in one browser | New `data/progress.json` |
| Papers across applications | Inside each guide | New `data/papers.json`, filled from the guides |
| Referees | In the profile text | New `data/referees.json` |
| Dates | In options, tracker and guides | One function, `timeline()`, that joins them. No second copy of a date |
| Words explained | In each guide | One shared list, stored with the project because it is not private |

## Safety of the app
- Listens only on `127.0.0.1` and checks the `Host` header, so other computers and other websites cannot use it.
- Reading private data and every change need a secret made at start. The address carries a code that is traded for it once.
- Serves only a fixed list of screens and the student's own reports. Never any path typed in the address.
- Changes go through the same Python checks the AI uses. It cannot run commands.
- All text is escaped. A strict content security policy blocks outside code.
- Saving uses a lock, because Claude and the app may save at the same time.

## How we know it is usable
Ask five students who have not seen it. Give each task without help:
1. What should you do first today?
2. What is the earliest date for the Swedish scholarship, and what is due then?
3. Which papers do you still need?
4. What does "nomination" mean?
5. You submitted an application. Tell the app.

**Pass:** at least four of five students finish each task in under a minute. Fix whatever they stop at, then ask two more.
