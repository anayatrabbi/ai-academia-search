#!/usr/bin/env python3
"""Check that no dangerous or private change is entering this public project.

  python tools/check_project.py

It checks .claude/settings.json, the private folders, and the command, agent and
skill files. It changes nothing. Exit 0: all good. Exit 1: every problem is listed.
When a change is wanted, the owner updates the lists below in the same change.
"""
import sys
if __name__ == "__main__":  # Python's own modules first, so a new tools/json.py cannot take over this check
    sys.path.append(sys.path.pop(0))
import argparse  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

from common import ROOT, UserError, run  # noqa: E402

# The only commands that may run without asking the student.
TOOLS = ("opportunities", "tracker", "report", "grade", "fetch_page", "robots_check", "page_guard")
ALLOW = {"Skill(academic-assistant)"} | {f"Bash({python} tools/{tool}.py:*)" for tool in TOOLS for python in ("python", "python3")}
# These must stay. More of them is safer, so extra rules are fine.
ASK = {"Edit(.claude/**)", "Edit(tools/**)", "Edit(.github/**)", "Bash(git push:*)"}
DENY = {
    "Read(.env)", "Read(.env.*)", "Read(~/.ssh/**)", "Read(~/.aws/**)", "Read(~/.gnupg/**)",
    "Bash(curl -d:*)", "Bash(curl --data:*)", "Bash(curl -F:*)", "Bash(curl --form:*)", "Bash(curl -T:*)",
    "Bash(curl --upload-file:*)", "Bash(curl -X POST:*)", "Bash(curl -X PUT:*)", "Bash(curl --request POST:*)",
    "Bash(wget --post-data:*)", "Bash(wget --post-file:*)", "Bash(scp:*)", "Bash(sftp:*)", "Bash(ssh:*)", "Bash(nc:*)",
}

PRIVATE = ("profile", "data", "documents", "reports")
PUBLIC = re.compile(r"profile/PROFILE\.template\.md|data/\.gitkeep|reports/\.gitkeep|documents/README\.md|documents/(.+/)?\.gitkeep")
IGNORE_RULES = {"/profile/*", "/data/*", "/reports/*", "/documents/**", ".env", ".env.*", ".claude/settings.local.json"}
IGNORE_EXCEPTIONS = {"!/profile/PROFILE.template.md", "!/data/.gitkeep", "!/reports/.gitkeep", "!/documents/**/",
                     "!/documents/README.md", "!/documents/**/.gitkeep"}
# Invented names. Git must ignore every one of them.
SAMPLES = [f"{folder}/{name}" for folder in PRIVATE for name in ("profile.md", "x.json", "x.csv", "x.html", "x.pdf", "x", "a/b/x.md", "a/x.pdf")]
SAMPLES += [".env", ".env.local", ".claude/settings.local.json"]
# Private by name or type, wherever they are.
PRIVATE_NAME = re.compile(r"\.env(\..*)?|profile\.md|opportunities\.json|tracker\.csv|claude\.local\.md"
                          r"|.*\.(pdf|docx?|odt|rtf|xlsx?|csv|eml|zip|7z|pages|jpe?g|heic|webp|tiff?|pem|key)|id_(rsa|ed25519)", re.I)
TEMPLATE_LINE = re.compile(r"- \*\*(.+?):\*\*(.*)")  # "- **Name:** value"
TEMPLATE_VALUES = {"Report language": "English"}

# Files that other programs, or Claude Code itself, may run or load on opening the project.
RUNS_CODE = {".mcp.json", ".lsp.json", ".envrc", ".vscode", ".idea", ".devcontainer", ".devcontainer.json", ".cursor", ".codex", ".gemini",
             ".claude-plugin", ".gitmodules"}
CLAUDE_FILE = re.compile(r"\.claude/(settings\.json|(commands|agents|skills)/.+\.md)")
CLAUDE_CODE_MAKES = (".claude/worktrees/", ".claude/scheduled_tasks.lock")  # fine on one computer, never in git

# Any other line in the first block (hooks, allowed-tools, mcpServers, permissionMode ...) can give a file more power.
FIELDS = {"commands": {"description", "argument-hint"}, "agents": {"name", "description", "tools", "model"}, "skills": {"name", "description"}}
OFFLINE_TOOLS = {"Read", "Glob", "Grep", "Edit", "Write", "NotebookEdit"}  # with any other tool, an agent may reach web pages
WEB_AGENT_MAY_USE = {"Read", "Glob", "Grep", "WebFetch", "WebSearch"}
WEB_AGENT_WITH_BASH = ".claude/agents/opportunity-checker.md"  # needs fetch_page.py; no other web agent gets Bash


def git(root, *args, text=None, ok=(0,)):
    try:
        done = subprocess.run(["git", *args], cwd=root, input=text, capture_output=True, encoding="utf-8", errors="surrogateescape")
    except OSError as exc:
        raise UserError(f"cannot run git: {exc}") from exc
    if done.returncode not in ok:
        raise UserError(f"git could not check this folder: {done.stderr.strip()}")
    return done.stdout.split("\0")[:-1]


def windows_parts(name):
    """Windows treats Profile, profile and "profile." as the same folder."""
    return [part.rstrip(". ") for part in name.casefold().split("/")]


def read(root, name):
    try:
        return (root / name).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise UserError(f"{name}: cannot be read as text ({exc})") from exc


# 1. Settings and other files that can run code

def no_repeats(pairs):
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("the same key is written twice")
    return dict(pairs)


def check_settings(root):
    name = ".claude/settings.json"
    try:
        data = json.loads(read(root, name), object_pairs_hook=no_repeats)
        rules = data["permissions"]
        found = {part: set(rules.get(part, [])) for part in ("allow", "ask", "deny")}
        if not all(isinstance(rules.get(part, []), list) and all(isinstance(r, str) for r in found[part]) for part in found):
            raise ValueError("allow, ask and deny must be lists of text")
    except (UserError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return [f"{name}: is missing or not valid ({exc})"]
    problems = [f"{name}: extra setting \"{key}\". Only \"permissions\" is expected, because other settings can run code" for key in data.keys() - {"permissions"}]
    problems += [f"{name}: extra permission setting \"{key}\". It can widen what runs without asking" for key in rules.keys() - found.keys()]
    problems += [f"{name}: \"allow\" has a rule that is not on the list in check_project.py: {rule}" for rule in found["allow"] - ALLOW]
    for part, wanted in (("allow", ALLOW), ("ask", ASK), ("deny", DENY)):
        problems += [f"{name}: \"{part}\" has lost the rule {rule}" for rule in wanted - found[part]]
    return problems


def check_code_files(entries):
    problems = []
    for name, mode in entries.items():
        parts = windows_parts(name)
        if mode in ("120000", "160000"):
            problems.append(f"{name}: is a link or a nested repository, so its real content cannot be checked")
        elif RUNS_CODE & set(parts) or (".claude" in parts and not CLAUDE_FILE.fullmatch(name)):
            problems.append(f"{name}: can run code or change settings on another person's computer, and is not an expected file")
        elif parts[0] == "tools" and parts[-1].split(".")[0] in sys.stdlib_module_names:
            problems.append(f"{name}: has the name of a Python module, so it would run inside every allowed command. Give it another name")
    return problems


# 2. Private files

def check_ignored(root):
    problems = []
    # --no-index: judge the rules alone. -v: name the rule, so one from this computer only does not count.
    fields = git(root, "check-ignore", "--no-index", "-v", "-n", "-z", "--stdin", text="\0".join(SAMPLES) + "\0", ok=(0, 1))
    for source, _, rule, name in zip(*[iter(fields)] * 4):
        if source != ".gitignore" or rule.startswith("!"):
            problems.append(f"{name}: is not ignored by the project's .gitignore, so a private file there could become public")
    return problems


def check_private(root, entries):
    problems = []
    for name in entries:
        if PUBLIC.fullmatch(name):
            if name.endswith(".gitkeep") and (root / name).is_file() and (root / name).stat().st_size:
                problems.append(f"{name}: must be empty. It is only a placeholder")
        elif windows_parts(name)[0] in PRIVATE or PRIVATE_NAME.fullmatch(name.split("/")[-1]):
            problems.append(f"{name}: looks like a private file and would become public. Remove it with: git rm --cached \"{name}\"")
    template = root / "profile/PROFILE.template.md"
    if template.is_file():
        for label, value in TEMPLATE_LINE.findall(re.sub(r"<!--.*?-->", "", read(root, "profile/PROFILE.template.md"))):
            if value.strip() != TEMPLATE_VALUES.get(label, ""):
                problems.append(f"profile/PROFILE.template.md: \"{label}\" is filled in. This file is public. Personal answers belong in profile/profile.md")
    lines = {line.strip() for line in read(root, ".gitignore").splitlines()} if (root / ".gitignore").is_file() else set()
    problems += [f".gitignore: the rule {rule} is missing, so private files there are not ignored" for rule in IGNORE_RULES - lines]
    extra = {line for line in lines if line.startswith("!")} - IGNORE_EXCEPTIONS
    return problems + [f".gitignore: new exception {rule} lets a file through" for rule in extra]


# 3. Commands, agents and skills

def front_matter(text):
    """The block between the first two --- lines. Only simple `key: value` lines are accepted."""
    match = re.match(r"---\n(.*?)^---$", text, re.S | re.M)
    if not match:
        raise ValueError("does not start with a --- block that holds its description")
    fields, key = {}, None
    for line in match[1].split("\n"):
        start = re.fullmatch(r"([A-Za-z][\w-]*):(\s.*)?", line)
        if start:
            key = start[1]
            if key in fields:
                raise ValueError(f"has \"{key}\" twice")
            fields[key] = (start[2] or "").strip()
        elif not line.strip():
            continue
        elif key and line[0] == " ":
            fields[key] = f"{fields[key]} {line.strip()}".strip()
        else:
            raise ValueError(f"has a line that cannot be checked: {line}")
    return fields


def check_agent_tools(name, value):
    tools = set(re.findall(r"[^\s,\[\]\"']+", re.sub(r"(^|\s)-\s", " ", value)))
    if not tools or "*" in tools:
        return [f"{name}: names no tools or \"*\", so the agent gets every tool, with Edit and Write"]
    if tools <= OFFLINE_TOOLS:
        return []
    allowed = WEB_AGENT_MAY_USE | ({"Bash"} if name == WEB_AGENT_WITH_BASH else set())
    return [f"{name}: can read web pages, so it may not have the tool {tool}. A bad page could misuse it" for tool in tools - allowed]


def check_instructions(root, entries):
    problems, seen = [], set()
    for name in entries:
        if not re.fullmatch(r"\.claude/(commands|agents|skills)/.+\.md", name) or not (root / name).is_file():
            continue
        kind = name.split("/")[1]
        try:
            text = read(root, name)
            if re.search(r"!`|^\s*(```+|~~~+)\s*!", text, re.M):
                problems.append(f"{name}: has a ! before code. Claude Code would run it when the file is opened")
            if kind == "skills" and not name.casefold().endswith("/skill.md"):
                continue
            seen.add(kind)
            fields = front_matter(text)
        except UserError as exc:
            problems.append(str(exc))
            continue
        except ValueError as exc:
            problems.append(f"{name}: {exc}")
            continue
        if not re.search(r"\w", re.sub(r"^#.*|^(null|~)$", "", fields.get("description", ""), flags=re.I)):
            problems.append(f"{name}: has no description")
        problems += [f"{name}: extra line \"{key}\" at the top. It can give the file more power" for key in fields.keys() - FIELDS[kind]]
        if kind == "agents":
            problems += check_agent_tools(name, fields.get("tools", ""))
    return problems + [f".claude/{kind}/: no files found to check" for kind in FIELDS.keys() - seen]


def check_content(root, entries):
    return check_settings(root) + check_private(root, entries) + check_instructions(root, entries)


def check(root):
    """Every problem as one sentence. Looks at tracked files and at new files git would add."""
    tracked = {}
    for line in git(root, "ls-files", "-z", "--stage"):
        info, name = line.split("\t", 1)
        tracked[name] = info.split()[0]
    new = {name: "" for name in git(root, "ls-files", "-z", "--others", "--exclude-standard") if not name.startswith(CLAUDE_CODE_MAKES)}
    problems = set(check_code_files({**new, **tracked}) + check_ignored(root) + check_content(root, {**new, **tracked}))
    if git(root, "diff", "--name-only", "-z"):  # git would commit the staged version, not the one on disk
        with tempfile.TemporaryDirectory() as folder:
            try:
                git(root, "checkout-index", "--all", f"--prefix={Path(folder).as_posix()}/")
                staged = set(check_content(Path(folder), tracked)) - problems
            except UserError as exc:  # keep the other problems visible
                staged = {f"the files could not be fully checked: {exc}"}
        problems |= {f"{problem} (in the staged version)" for problem in staged}
    return sorted(problems)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT, help="project folder (default: this project)")
    problems = check(parser.parse_args(argv).root)
    for problem in problems:
        print("FAIL", problem.encode("utf-8", "replace").decode())
    print(f"Project check failed: {len(problems)} problem(s). Nothing was changed." if problems else "Project check passed.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(run(main))
