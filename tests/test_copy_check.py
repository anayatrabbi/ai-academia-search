"""Words copied from the saved rules into a draft: five or more in a row."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import common, copy_check  # noqa: E402,E401

KEY = "institute_invented-award_2027"
RULES = "We look for applicants who show strong leadership in their local community.\nExplain your goals in one page."


class CopyCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "documents" / "applications" / KEY
        self.folder.mkdir(parents=True)

    def rules(self, text=RULES, name="page.txt"):
        path = self.root / name
        path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        history = self.folder / "rules" / "0000abcd"
        history.mkdir(parents=True, exist_ok=True)
        (history / name).write_bytes(path.read_bytes())

    def draft(self, text, name="statement.md"):
        (self.folder / name).write_text(text, encoding="utf-8")

    def run_tool(self, *args):
        out = io.StringIO()
        with mock.patch.object(copy_check, "ROOT", self.root), contextlib.redirect_stdout(out):
            code = copy_check.main(["--key", KEY, *args])
        return code, out.getvalue()

    def test_five_words_in_a_row_are_found_with_the_line(self):
        self.rules()
        self.draft("I like maths.\n\nI am one of the applicants who **show strong leadership**, in their local\ncommunity and beyond.\n")
        code, said = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn('statement.md line 3: "applicants who show strong leadership, in their local community"', said)

    def test_four_words_are_not_a_copy(self):
        self.rules()
        self.draft("I show strong leadership in my village. My goals fit one page.")
        code, said = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("No copied phrase", said)

    def test_headings_that_repeat_a_question_are_allowed(self):
        self.rules()
        self.draft("## Explain your goals in one page\nI want to study robots.")
        self.assertEqual(self.run_tool()[0], 0)

    def test_every_draft_is_checked_but_not_the_kept_copies(self):
        self.rules()
        self.draft("Fine words only.")
        self.draft("We look for applicants who show this.", "cv.md")
        (self.folder / "sent" / "d").mkdir(parents=True)
        (self.folder / "sent" / "d" / "old.md").write_text(RULES, encoding="utf-8")
        code, said = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("cv.md line 1", said)
        self.assertNotIn("old.md", said)

    def test_bangla_words_are_counted_as_whole_words(self):
        self.rules("আমি বাংলাদেশ থেকে পড়তে চাই। অন্য কিছু।")
        self.draft("আমি বাংলাদেশ থেকে পড়তে চাই")
        self.assertEqual(self.run_tool()[0], 1)
        self.draft("আমি বাংলাদেশ থেকে পড়তে")
        self.assertEqual(self.run_tool()[0], 0)

    def test_no_saved_rules_is_never_called_clean(self):
        self.draft("Anything.")
        code, said = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("NOT checked", said)
        self.rules(b"%PDF-1.4 x", "call.pdf")
        code, said = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("PDF", said)

    def test_a_pdf_beside_a_page_is_said(self):
        self.rules()
        self.rules(b"%PDF-1.4 x", "call.pdf")
        self.draft("Own words.")
        code, said = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("1 PDF", said)

    def test_only_drafts_in_the_application_folder_can_be_named(self):
        self.rules()
        for name in ("../../../x.md", str(Path(__file__)), "missing.md"):
            with mock.patch.object(copy_check, "ROOT", self.root), self.assertRaises(common.UserError, msg=name):
                copy_check.main(["--key", KEY, "--draft", name])
        with mock.patch.object(copy_check, "ROOT", self.root), self.assertRaises(common.UserError):
            copy_check.main(["--key", "../x"])


if __name__ == "__main__":
    unittest.main()
