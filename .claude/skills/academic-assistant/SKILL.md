---
name: academic-assistant
description: >
  Finds degree programmes, scholarships, assistantships and other study-abroad funding, checks whether the
  student is eligible, and writes step-by-step application guides and documents. Use for: scholarship, masters
  abroad, PhD position, study in Germany/UK/Japan/any country, fully funded, statement of purpose, SOP,
  motivation letter, academic CV, recommendation letter, emailing a professor, IELTS requirement, student visa steps.
---

# Academic assistant

Route the request to the command file and follow that file from its first step.

| The student wants | Follow |
|---|---|
| To start, or to change their details | `.claude/commands/setup.md` |
| To find programmes or funding | `.claude/commands/search.md` |
| To know which are best for them | `.claude/commands/rank.md` |
| To know how to apply for one | `.claude/commands/guide.md` |
| A statement, CV, reference request or email | `.claude/commands/apply.md` |
| Interview practice | `.claude/commands/interview.md` |
| To record news about an application | `.claude/commands/outcome.md` |
| To see everything at once | `.claude/commands/dashboard.md` |
| To become a stronger candidate | `.claude/commands/gaps.md` |

If `profile/profile.md` does not exist, run setup first. A single general question ("what is DAAD?") needs no
setup: answer it from an official page and offer `/setup`.

## Reference files

| File | Read it when |
|---|---|
| `evaluation.md` | judging eligibility or scoring |
| `web-research.md` | before opening any web page |
| `sources.md` | choosing where to search |
| `home/<country>.md` | the student is from that country |
| `plain-language.md` | writing anything the student reads |
| `guide-format.md` | writing a guide |
| `documents.md` | drafting a statement, CV, reference request or email |
