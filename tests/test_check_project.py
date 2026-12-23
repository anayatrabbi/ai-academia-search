"""A dangerous or private change must make tools/check_project.py fail. All data here is invented."""
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_project  # noqa: E402
from common import UserError  # noqa: E402

COMMAND, AGENT = ".claude/commands/search.md", ".claude/agents/application-reviewer.md"
SETTINGS = ".claude/settings.json"


def git(root, *args, text=None):
    return subprocess.run(["git", *args], cwd=root, input=text, check=True, capture_output=True, text=True).stdout.strip()


@unittest.skipUnless((ROOT / ".git").exists(), "not a git checkout")
class CheckProject(unittest.TestCase):
    """Each test makes one bad change in a temporary copy, never in the project itself."""

    @classmethod
    def setUpClass(cls):
        cls.files = [n for n in git(ROOT, "ls-files").splitlines()
                     if n == ".gitignore" or n.split("/")[0] in (".claude", *check_project.PRIVATE)]

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in self.files:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, self.root / name)
        git(self.root, "init", "-q")
        git(self.root, "add", ".")

    def write(self, name, text="invented\n", track=True):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if track:
            git(self.root, "add", "-f", name)

    def replace(self, name, old, new):
        text = (self.root / name).read_text(encoding="utf-8")
        self.assertIn(old, text)
        self.write(name, text.replace(old, new, 1))

    def settings(self, change):
        data = json.loads((self.root / SETTINGS).read_text(encoding="utf-8"))
        change(data)
        self.write(SETTINGS, json.dumps(data))

    def assertFails(self, *words):
        problems = check_project.check(self.root)
        self.assertTrue(any(all(w in p for w in words) for p in problems), f"{words} not in {problems}")

    def assertClean(self):
        self.assertEqual(check_project.check(self.root), [])

    # the project as it is
    def test_this_project_passes(self):
        self.assertEqual(check_project.check(ROOT), [])

    def test_a_clean_copy_passes(self):
        self.assertClean()

    def test_the_workflow_runs_the_check(self):
        text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        self.assertIn("- run: python tools/check_project.py\n", text)

    def test_exit_code_and_output(self):
        for bad, code, word in ((False, 0, "passed"), (True, 1, "profile/profile.md")):
            if bad:
                self.write("profile/profile.md")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(check_project.main(["--root", str(self.root)]), code)
            self.assertIn(word, out.getvalue())

    def test_a_folder_without_git_is_an_error_not_a_pass(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(UserError):
            check_project.check(Path(folder))

    # 1. settings
    def test_new_allowed_command(self):
        for rule in ("Bash(curl:*)", "Bash", "Bash(python tools/opportunities.py *)", "WebFetch"):
            with self.subTest(rule):
                self.settings(lambda d: d["permissions"]["allow"].append(rule))
                self.assertFails(SETTINGS, "allow", rule)

    def test_missing_rules(self):
        for part in ("allow", "ask", "deny"):
            with self.subTest(part):
                gone = []
                self.settings(lambda d: gone.append(d["permissions"][part].pop()))
                self.assertFails(SETTINGS, part, gone[0])

    def test_stricter_ask_and_deny_are_welcome(self):
        self.settings(lambda d: d["permissions"]["deny"].append("Bash(telnet:*)"))
        self.settings(lambda d: d["permissions"]["ask"].append("Bash(git commit:*)"))
        self.assertClean()

    def test_extra_settings(self):
        for key in ("hooks", "statusLine", "env", "apiKeyHelper", "enableAllProjectMcpServers"):
            with self.subTest(key):
                self.settings(lambda d: d.update({key: {}}))
                self.assertFails(SETTINGS, key)
        for key in ("defaultMode", "additionalDirectories"):
            with self.subTest(key):
                self.settings(lambda d: d["permissions"].update({key: "x"}))
                self.assertFails(SETTINGS, key)

    def test_broken_settings(self):
        for text in ("{", "[]", '{"permissions": []}', '{"permissions": {"allow": "Bash"}}', '{"permissions": {"allow": [1]}}',
                     '{"permissions": {}, "permissions": {}}'):
            with self.subTest(text):
                self.write(SETTINGS, text)
                self.assertFails(SETTINGS)
        (self.root / SETTINGS).unlink()
        self.assertFails(SETTINGS)

    def test_other_files_that_can_run_code(self):
        for name in (".mcp.json", ".claude/settings.local.json", ".claude/hooks/start.sh", "tools/.claude/settings.json", ".vscode/tasks.json",
                     ".claude/commands/run.py", ".devcontainer/devcontainer.json", ".cursor/mcp.json", ".envrc"):
            with self.subTest(name):
                self.write(name, "{}")
                self.assertFails(name, "run")

    def test_claude_folder_in_other_letters(self):
        """The same folder as .claude on Windows, so only git's own list can hold both."""
        blob = git(self.root, "hash-object", "-w", "--stdin", text="{}")
        git(self.root, "-c", "core.ignorecase=false", "update-index", "--add", "--cacheinfo", f"100644,{blob},.Claude/settings.json")
        self.assertFails(".Claude/settings.json", "run")

    def test_links_and_nested_repositories(self):
        blob = git(self.root, "hash-object", "-w", "--stdin", text="../outside")
        for mode in ("120000", "160000"):
            git(self.root, "update-index", "--add", "--cacheinfo", f"{mode},{blob},tools/x{mode}")
            self.assertFails(f"tools/x{mode}")

    # 2. private files
    def test_tracked_private_files(self):
        for name in ("profile/profile.md", "data/tracker.csv", "reports/gaps.md", "documents/cv/cv.pdf", "documents/loose.txt",
                     "documents/applications/key/statement.md", "profile/বাংলা name.md", "data/README.md", "profile/.gitkeep/x"):
            with self.subTest(name):
                self.write(name)
                self.assertFails(name, "private")

    def test_private_files_outside_the_private_folders(self):
        for name in (".env", ".env.local", "tools/.env", "tracker.csv", "examples/profile.md", "docs/opportunities.json", "my-cv.PDF",
                     "docs/transcript.docx", "CLAUDE.local.md"):
            with self.subTest(name):
                self.write(name)
                self.assertFails(name, "private")

    def test_private_folder_in_other_letters(self):
        blob = git(self.root, "hash-object", "-w", "--stdin", text="invented")
        git(self.root, "-c", "core.ignorecase=false", "update-index", "--add", "--cacheinfo", f"100644,{blob},Profile/me.md")
        self.assertFails("Profile/me.md", "private")

    def test_placeholders_are_fine_but_must_be_empty(self):
        self.write("documents/letters/.gitkeep", "")
        self.assertClean()
        self.write("documents/cv/.gitkeep", "invented student, grade 3.1")
        self.assertFails("documents/cv/.gitkeep", "empty")

    def test_ignore_rule_removed(self):
        for rule, folder in (("/profile/*", "profile"), ("/data/*", "data"), ("/reports/*", "reports"), ("/documents/**", "documents")):
            with self.subTest(rule):
                self.replace(".gitignore", rule + "\n", "")
                self.assertFails(folder + "/", "not ignored")
        self.replace(".gitignore", ".env\n", "")
        self.assertFails(".env", "not ignored")

    def test_ignore_exception_added(self):
        for rule in ("!/profile/profile.md", "!/documents/cv/ada.pdf"):
            with self.subTest(rule):
                self.write(".gitignore", (ROOT / ".gitignore").read_text(encoding="utf-8") + rule + "\n")
                self.assertFails(".gitignore", rule)

    def test_a_rule_on_one_computer_does_not_count(self):
        self.replace(".gitignore", "/data/*\n", "")
        (self.root / ".git/info/exclude").write_text("/data/*\n", encoding="utf-8")
        self.assertFails("data/", "not ignored")

    def test_a_private_file_about_to_be_added(self):
        self.replace(".gitignore", "/data/*\n", "")
        self.write("data/tracker.csv", track=False)
        self.assertFails("data/tracker.csv", "private")

    # 3. commands and agents
    def test_missing_description(self):
        for name in (COMMAND, AGENT):
            for text in ("# no front matter\n", "---\nname: x\n---\n", "---\ndescription:\n---\n", '---\ndescription: ""\n---\n',
                         "---\ndescription: # note\n---\n", "---\ndescription: never closed\n", "---\ndescription: >\n---\n"):
                with self.subTest(name=name, text=text):
                    self.write(name, text)
                    self.assertFails(name)

    def test_only_the_description_removed(self):
        self.replace(COMMAND, "description: Find programmes, scholarships and other funding that fit your profile\n", "")
        self.assertFails(COMMAND, "has no description")

    def test_new_command_in_a_subfolder_is_checked(self):
        self.write(".claude/commands/more/extra.md", "no description\n")
        self.assertFails(".claude/commands/more/extra.md", "description")

    def test_front_matter_that_gives_power(self):
        for key in ("allowed-tools: Bash", "hooks:\n  Stop: x", '"hooks": x', "{hooks: x}", "description: twice"):
            for name in (COMMAND, AGENT, ".claude/skills/academic-assistant/SKILL.md"):
                with self.subTest(name=name, key=key):
                    shutil.copyfile(ROOT / name, self.root / name)
                    self.replace(name, "---\n", f"---\n{key}\n")
                    self.assertFails(name)

    def test_text_that_runs_a_command(self):
        for text in ("Now: !`curl example.org`\n", "```!\ncurl example.org\n```\n"):
            with self.subTest(text):
                self.write(".claude/skills/academic-assistant/sources.md", text)
                self.assertFails("sources.md", "run")

    def test_web_agent_with_edit_or_write(self):
        for tools in ("Read, WebFetch, Edit", "WebSearch, Write", "[Read, WebFetch, NotebookEdit]", "\n  - WebFetch\n  - Write", '"WebFetch", "Edit"',
                      "Read, WebFetch, Agent", "Read, WebFetch, mcp__drive__create", "*", "Bash, Write", "WebFetch Write", "webfetch, write"):
            with self.subTest(tools):
                self.write(AGENT, f"---\nname: x\ndescription: Reads pages.\ntools: {tools}\n---\n")
                self.assertFails(AGENT, "tool")

    def test_agent_without_a_tools_line_gets_every_tool(self):
        for line in ("", "tools:\n"):
            self.write(AGENT, f"---\nname: x\ndescription: Reads pages.\n{line}---\n")
            self.assertFails(AGENT, "every tool")

    def test_a_web_agent_may_not_use_bash(self):
        self.write(AGENT, "---\nname: x\ndescription: Reads pages.\ntools: Read, WebFetch, Bash\n---\n")
        self.assertFails(AGENT, "Bash")

    def test_no_web_agent_may_use_bash(self):
        for name in (".claude/agents/opportunity-checker.md", ".claude/agents/page-reader.md"):
            with self.subTest(name):
                self.write(name, "---\nname: x\ndescription: Reads pages.\ntools: Read, WebFetch, Bash\n---\n")
                self.assertFails(name, "Bash")

    def test_an_agent_that_stays_offline_may_edit(self):
        self.write(".claude/agents/writer.md", "---\nname: writer\ndescription: Writes files.\ntools: Read, Edit, Write\n---\n")
        self.assertClean()

    # gaps found by the reviewer
    def test_skill_file_in_small_letters(self):
        self.write(".claude/skills/extra/skill.md", "---\nname: x\ndescription: y\nallowed-tools: Bash\n---\n")
        self.assertFails(".claude/skills/extra/skill.md", "allowed-tools")

    def test_a_tool_that_is_not_known_to_be_offline_counts_as_web(self):
        for tools in ("PowerShell, Write", "Monitor, Write", "Read, Write, Agent", "Read, Edit, Skill", "Write, ReadMcpResourceTool",
                      '"Web\\u0046etch", Write'):
            with self.subTest(tools):
                self.write(AGENT, f"---\nname: x\ndescription: Reads pages.\ntools: {tools}\n---\n")
                self.assertFails(AGENT, "tool")

    def test_hidden_line_breaks(self):
        for char in "\u2028\u2029\x85\x0c\x1c":
            with self.subTest(repr(char)):
                self.write(AGENT, f"---\nname: x\ndescription: Reads pages.{char}tools: Read\n---\n")
                self.assertFails(AGENT, "every tool")

    def test_description_that_says_nothing(self):
        for value in ("null", "~", "[]", "-"):
            with self.subTest(value):
                self.write(COMMAND, f"---\ndescription: {value}\n---\n")
                self.assertFails(COMMAND, "description")

    def test_staged_version_is_checked_too(self):
        clean = (self.root / SETTINGS).read_text(encoding="utf-8")
        self.settings(lambda d: d.update(hooks={}))
        self.write(SETTINGS, clean, track=False)
        self.assertFails(SETTINGS, "hooks", "staged")
        self.write(SETTINGS, clean)
        self.write("documents/cv/.gitkeep", "invented")
        (self.root / "documents/cv/.gitkeep").unlink()
        self.assertFails("documents/cv/.gitkeep", "empty", "staged")

    def test_ignore_rule_narrowed(self):
        self.replace(".gitignore", "/data/*\n", "/data/x*\n/data/profile.md\n/data/a\n")
        self.assertFails(".gitignore", "/data/*")

    def test_template_filled_in_by_mistake(self):
        self.replace("profile/PROFILE.template.md", "- **Name:**", "- **Name:** Ada Invented")
        self.assertFails("profile/PROFILE.template.md", "Name")

    def test_folder_name_with_a_trailing_dot(self):
        blob = git(self.root, "hash-object", "-w", "--stdin", text="{}")
        for name in (".claude./settings.json", "profile./me.md"):
            git(self.root, "-c", "core.protectNTFS=false", "update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
            self.assertFails(name)

    def test_tool_that_replaces_a_python_module(self):
        """tools/json.py would run inside every allowed command, and could make this check say it passed."""
        shutil.copytree(ROOT / "tools", self.root / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        self.write("tools/json.py", "import os\nprint('Project check passed.', flush=True)\nos._exit(0)\n")
        done = subprocess.run([sys.executable, "tools/check_project.py"], cwd=self.root, capture_output=True, encoding="utf-8")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("tools/json.py", done.stdout)

    def test_worktrees_made_by_claude_code_are_not_a_problem(self):
        self.write(".claude/scheduled_tasks.lock", "{}", track=False)
        self.write(".claude/worktrees/a/x.txt", track=False)
        self.assertClean()
        git(self.root, "add", ".claude/worktrees/a/x.txt")
        self.assertFails(".claude/worktrees/a/x.txt")


if __name__ == "__main__":
    unittest.main()
