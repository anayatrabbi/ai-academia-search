# Improvement plan

Written 23 December 2026 by comparing this project with ai-job-search (commit `4ca04e7`).
The build order, with screens added, is in [docs/BUILD-PLAN.md](docs/BUILD-PLAN.md).
The aim is to take what makes the original dependable, not to copy its size. Work from top to bottom.

## Where we stand

| Original part | Ours today | Gap | Plan |
|---|---|---|---|
| Separate agent that reads web pages | Only used when ranking more than 4 options | **Large** | 2 |
| Settings and command checks (`security_guards`, `lint_skills`) | Basic document tests | **Large** for a public project | 3 |
| `apply`: draft, review, fix, check again | Draft, one review, fix | Medium | 4 |
| Requirement coverage and "echo" checks | Truth check and a general quality test | Medium | 4 |
| `apply` and `outcome`: copy of the posting and of what was sent | Status and notes only | **Large** | 5 |
| Follow-up limits, lessons fed back into the profile | One polite email, simple pattern check | Medium | 5 |
| PDF text and layout checks | Page and word limits, then a look by eye | Medium | 6 |
| `setup`: file inventory, conflict check, confirm each change | Short version of the same idea | Medium | 7 |
| `expand`: find skills in public profiles and syllabuses | Part of setup, only from files | Small | 7 |
| `interview`: earlier feedback, stage by stage | One general pack | Small | 8 |
| `html-report`: success rates by stage | Deadlines and lists | Small | 8 |
| Job portal programs, `add-portal` | List of official sources, `/add-source` | Different on purpose | 9 |
| SETUP, SECURITY, CONTRIBUTING, changelog, versions | README only | Medium before promotion | 10 |

Already ahead of the original: the step-by-step guide, early dates and nominations, the private profile file, and simple installation.

## Stage A: make it safe and proven (before telling people to use it)

### 1. Run the whole journey with a test student
In a fresh Claude session, run `/setup`, `/search`, `/rank`, `/guide`, `/apply`, `/outcome`, `/dashboard`, then `/reset`.
Use an invented student. Write down every confusing question, wrong fact and failed step, and fix them.
**Done when:** the journey finishes twice, with two different students and countries, with no manual repair.

### 2. Add a separate page-reading agent
Create `.claude/agents/page-reader.md`. It opens pages, runs `page_guard.py` and returns only the facts, quotes and links.
It cannot edit files and never receives personal details. `/search`, `/rank`, `/guide` and `/add-source` use it for every outside page.
Today those pages are read in the main session, which can also change files.
**Done when:** a test page with a hidden instruction is reported and not followed, in all four commands.

### 3. Guard the public project
Add `tools/check_project.py`: the approved command list in `settings.json` may not grow unnoticed, the private folders stay ignored by
git, no personal data file is tracked, and every command and agent file is complete. Run it on every push.
Update the GitHub Actions versions, which now give a warning about old Node.js.
**Done when:** a deliberately bad change makes the check fail.

## Stage B: make the results stronger

### 4. Improve `/apply`
- List every question and rule in the call. Mark each one as answered, or honestly missing.
- The reviewer returns exact corrections: old text, new text, reason.
- Check for copied phrases: five or more words in a row from the call or the university's website.
- Check the final text again after the corrections, not only the first draft.
- Learn the student's natural style from something they wrote earlier, if they share it.

**Done when:** a draft with one invented fact, one copied phrase and one missed question has all three caught.

### 5. Keep proof and learn from results
- `/guide` saves a dated text copy of the official rules in the application folder. Rebuilding a guide shows what changed.
- `/outcome` saves an untouched copy of what was sent, plus stages, feedback and result.
- At most two follow-up emails for each application. The student sends them.
- Confirmed lessons go into the profile, after the student agrees.

**Done when:** `/interview` can use the exact documents that were sent, even if the drafts changed later.

### 6. Check PDFs properly
Add `tools/check_pdf.py`: text can be selected and read, contact details appear, page limit, file size limit, and no nearly empty last page.
The text check may use the optional `pypdf` package. Without it, the tool says what it could not check.
**Done when:** Bangla and English samples pass and a broken sample fails.

## Stage C: make it fit more students

### 7. Better `/setup`
- Show which files were found and what was read from each.
- Show conflicts, such as two different graduation dates, one at a time.
- Show every change before saving, and let the student stop and continue later.
- Optional: read a public GitHub or Google Scholar page the student gives.

**Done when:** a folder with two conflicting papers gives one clear question and saves nothing before a yes.

### 8. Help through the long wait
- Referees: who was asked, who agreed, and who has sent the letter, for each application.
- One list of papers across all applications, so a transcript is ordered once.
- A calendar file with every deadline and early date.
- Interview packs that use feedback from earlier stages.

**Done when:** the dashboard answers "what must I do this week?" for three applications at once.

### 9. More countries and languages
- Add home-country notes one at a time, each checked on official pages. Suggested first: India, Pakistan, Nepal, Nigeria.
- Test full reports in Bangla with a native reader.
- Recheck every link in `sources.md` with a small script, and mark the date.

**Done when:** each new country has completed journey 1 with an invented student.

## Stage D: release well

### 10. Prepare for other people
Add an installation guide for beginners with pictures, `SECURITY.md`, `CONTRIBUTING.md`, issue forms, a changelog and version numbers.
Add a way to see that a newer version exists. State clearly which Claude plan is needed and what it costs, from the official page.
**Done when:** someone who has never used a terminal installs it and gets a first guide without help.

## Leave out on purpose

| Original part | Why not |
|---|---|
| LaTeX templates and fonts | Hard to install, and most calls accept a simple PDF |
| Bun job portal programs | Scholarships are spread over official pages, not a few boards |
| Salary tools | Not useful here. Funding is checked instead |
| Notion sync and the story tool | Little value for students, more private data shared |
| Gmail sync | Perhaps later. It needs access to private email |
