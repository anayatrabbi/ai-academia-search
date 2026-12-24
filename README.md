# AI Academic Search

**Find a degree and the money to pay for it, then apply step by step.**

Tell it where you are from, what you studied, and where you want to go. It searches official sources for programmes, scholarships,
assistantships and tuition-free options, checks whether *you* can apply, and writes a guide you can follow without an adviser.

> "I am from Bangladesh. I have a BSc in Computer Science, 3.45 out of 4.00. I want a fully paid master in Europe."

It works for any home country, study country and degree level. It runs on your own computer inside
[Claude Code](https://claude.com/claude-code), and other AI coding agents can use it through [AGENTS.md](AGENTS.md).

## What you get

| Report | What it tells you |
|---|---|
| **Shortlist** | Your options, best first: what is paid, the deadline, why it fits, what is missing |
| **Step-by-step guide** | What to do, in what order, by which date, what it costs, and how you know each step is done |
| **Documents** | Statement, academic CV, reference requests and emails, from your true facts, as PDF |
| **Dashboard** | Every deadline and application on one page |

See a real one: download [examples/guide.html](examples/guide.html) and open it in your browser. It was made for an invented student from real official pages.

## Start in 10 minutes

You need [Claude Code](https://claude.com/claude-code) (a paid Claude plan or API credit) and [Python 3.10+](https://www.python.org/downloads/). Nothing else to
install. Edge or Chrome is used to make PDFs.

1. Get the project: click **Code → Download ZIP** and unzip it, or
   ```
   git clone https://github.com/anayatrabbi/ai-academia-search
   ```
2. Open a terminal in that folder and type `claude`.
3. Type `/setup` and answer the questions. "Skip" and "I don't know" are fine.
4. Type `/search`, then `/rank`, then `/guide 1`.

You can also just write normally: "Which scholarships in Japan can I still apply for?"

## Commands

| Type | To |
|---|---|
| `/setup` | Tell it about you, or change something |
| `/search` | Find options. Add words to narrow: `/search Germany`, `/search phd`, `/search tuition-free` |
| `/rank` | Check each option against your profile and compare them |
| `/guide 1` | Get the full steps for option 1 |
| `/apply 1` | Write the documents for option 1 |
| `/interview` | Prepare and practise |
| `/outcome` | Record what happened and get the next step |
| `/dashboard` | See everything on one page |
| `/gaps` | Learn what would make you a stronger candidate |
| `/add-source` | Add an official site it does not know |
| `/reset` | Delete your personal data |

## See it on a screen

Double-click `start.bat` (Windows) or `start.command` (Mac). Your browser opens with what to do today, your options, each guide
a timeline of every date, your papers and referees, everything
you can do, and what it knows about you. You can tick steps, record your status and save the dates to your calendar.
It runs only on your computer. Keep the small window open while you use it. If you close the browser tab, close that window too
and start again: the address works only once.

## Why you can check its answers

- **Official pages only for facts.** Blogs are used to discover names, never for dates or amounts. Each fact links to its page and says "Checked" or "Not confirmed".
- **Rules before scores.** Citizenship, grade and dates are checked first, with the rule quoted.
- **It looks for the hidden step**, such as a home-ministry nomination or a second application.
- **Vague guides are refused.** A program checks every guide: each step needs an action, a time and a way to know it is finished, and no step may fall after the deadline.
- **It never invents your story**, and it leaves submitting, sending and paying to you.

It can still be wrong. **Open the official page yourself before you pay or submit.** A score is a match with your profile, not a chance of winning. This is not legal or visa advice.

## Your privacy

Your profile, documents and reports stay in folders that git ignores, so they are not uploaded if you share the project. What you type and the files the agent reads are
sent to the AI provider you use, under its terms. Do not store passport scans or bank papers here. `/reset` deletes your data.

## For contributors

The most useful help: home-country notes ([home/](.claude/skills/academic-assistant/home/)) and official links ([sources.md](.claude/skills/academic-assistant/sources.md)).
Run the tests with `python -m unittest discover -s tests`. Never include a real student's data.

## Credits

Built from the ideas and parts of the code of [ai-job-search](https://github.com/ai-job-search-dev/ai-job-search) by Mads Lorentzen and contributors (MIT). See [NOTICE.md](NOTICE.md).
Independent project, not affiliated with Anthropic, any university or any scholarship body. Free to use under the [MIT licence](LICENSE).
