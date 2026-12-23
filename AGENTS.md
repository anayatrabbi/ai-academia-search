# For other AI agents (Codex, Gemini CLI, Cursor and similar)

Read [CLAUDE.md](CLAUDE.md) first. It holds the rules for this project. The workflows are plain Markdown in
[.claude/commands/](.claude/commands/): when the student types `/search` or asks for the same thing in words, follow that file.
Reference files are in [.claude/skills/academic-assistant/](.claude/skills/academic-assistant/).

If your tool has no sub-agents, do the work of `.claude/agents/*.md` yourself, one item at a time.
The permission rules in `.claude/settings.json` apply only in Claude Code. In other tools, ask before running anything outside `tools/`.
