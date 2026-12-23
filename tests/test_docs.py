"""The instructions and the tools must agree, and nothing personal may be tracked."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import opportunities, tracker  # noqa: E402,E401

SKILL = ROOT / ".claude" / "skills" / "academic-assistant"
DOCS = [ROOT / "CLAUDE.md", ROOT / "README.md", ROOT / "AGENTS.md", *ROOT.glob(".claude/**/*.md")]


def read(path):
    return path.read_text(encoding="utf-8")


class Docs(unittest.TestCase):
    def test_weights_and_labels_match_the_tool(self):
        text = read(SKILL / "evaluation.md")
        self.assertEqual({k: int(v) for k, v in re.findall(r"\| `(\w+)` \| (\d+)% \|", text)}, opportunities.WEIGHTS)
        self.assertEqual(sum(opportunities.WEIGHTS.values()), 100)
        for floor, name in opportunities.BANDS:
            self.assertRegex(text, rf"\| (below 30|{floor}\+|{floor} to \d+) \| {name} \|")

    def test_documented_values_exist_in_the_tools(self):
        search, outcome = read(ROOT / ".claude/commands/search.md"), read(ROOT / ".claude/commands/outcome.md")
        self.assertIn("|".join(opportunities.KINDS), search)
        self.assertIn("|".join(opportunities.FUNDING), search)
        self.assertIn("`" + " ".join(tracker.OPEN) + "`", outcome)
        self.assertIn("`" + " ".join(tracker.FINAL) + "`", outcome)

    def test_mentioned_files_and_commands_exist(self):
        commands = {p.stem for p in (ROOT / ".claude/commands").glob("*.md")}
        for doc in DOCS:
            text = read(doc)
            for name in re.findall(r"tools/\w+\.py", text):
                self.assertTrue((ROOT / name).exists(), f"{doc.name}: {name}")
            for name in re.findall(r"\]\((?!http|#)([^)]+)\)", text):
                self.assertTrue((doc.parent / name).exists(), f"{doc.name}: {name}")
            for name in re.findall(r"(?<![\w/.<>])/([a-z]+(?:-[a-z]+)*)(?![\w/.-])", text):
                self.assertIn(name, commands, f"{doc}: /{name}")
        for name in commands:
            self.assertIn(f"`/{name}", read(ROOT / "README.md"))
            self.assertTrue(read(ROOT / f".claude/commands/{name}.md").startswith("---\ndescription: "))

    def test_settings_are_valid_and_cover_every_tool(self):
        allow = " ".join(json.loads(read(ROOT / ".claude/settings.json"))["permissions"]["allow"])
        for doc in DOCS:
            for name in re.findall(r"python (tools/\w+\.py)", read(doc)):
                self.assertIn(f"Bash(python {name}:*)", allow)

    @unittest.skipUnless((ROOT / ".git").exists(), "not a git checkout")
    def test_personal_files_are_ignored(self):
        private = ["profile/profile.md", "data/opportunities.json", "data/tracker.csv", "reports/shortlist.html", "documents/transcripts/a.pdf",
                   "documents/applications/key/statement.md", "documents/loose.pdf", ".env"]
        public = ["profile/PROFILE.template.md", "documents/README.md", "documents/cv/.gitkeep", "examples/guide.json"]
        done = subprocess.run(["git", "check-ignore", "--no-index", *private, *public], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(done.stdout.split(), private)


if __name__ == "__main__":
    unittest.main()
