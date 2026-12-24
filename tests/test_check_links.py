"""The link checker. No test here uses the network."""
import contextlib
import io
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_links, common  # noqa: E402,E401


def answer(code):
    def ask(url):
        if isinstance(code, Exception):
            raise code
        return code
    return ask


class Links(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def file(self, text, name="a.md"):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def run_tool(self, codes, *files):
        out = io.StringIO()
        with mock.patch.object(check_links, "status", side_effect=lambda url: codes[url]), contextlib.redirect_stdout(out):
            code = check_links.main([str(f) for f in files])
        return code, out.getvalue()

    def test_addresses_are_taken_once_without_the_punctuation_around_them(self):
        path = self.file("See https://a.example/x. Also (https://b.example/y), `https://a.example/x` ; https://c.example/?p=1 (b)\n"
                         "[page](https://d.example/z_(1)) <https://e.example/>.")
        self.assertEqual([url for url, _ in check_links.links([path])],
                         ["https://a.example/x", "https://b.example/y", "https://c.example/?p=1", "https://d.example/z_(1)", "https://e.example/"])

    def test_broken_links_fail_and_say_where(self):
        path = self.file("https://ok.example/\n\nhttps://gone.example/")
        code, said = self.run_tool({"https://ok.example/": "ok", "https://gone.example/": "broken"}, path)
        self.assertEqual(code, 1)
        self.assertIn("broken: https://gone.example/ (a.md line 3)", said)

    def test_a_site_that_refuses_is_not_called_broken_or_fine(self):
        path = self.file("https://shy.example/")
        code, said = self.run_tool({"https://shy.example/": "not checked"}, path)
        self.assertEqual(code, 2)
        self.assertIn("not checked: https://shy.example/", said)

    def test_what_an_answer_means(self):
        cases = {200: "ok", 301: "ok", 404: "broken", 410: "broken", 403: "not checked", 429: "not checked", 500: "not checked"}
        for code, meant in cases.items():
            self.assertEqual(check_links.status("https://a.example/", answer(code)), meant, code)
        self.assertEqual(check_links.status("https://a.example/", answer(urllib.error.URLError("no"))), "not checked")

    def test_only_web_addresses_on_public_hosts_are_asked(self):
        asked = []
        for url in ("file:///etc/passwd", "http://127.0.0.1/", "http://localhost/", "http://10.0.0.1/x", "http://[::1]/", "ftp://a.example/"):
            self.assertEqual(check_links.status(url, asked.append), "not checked", url)
        self.assertEqual(asked, [])

    def test_the_projects_own_lists_are_checked_by_default(self):
        files = [p.name for p in check_links.default_files()]
        self.assertIn("sources.md", files)
        self.assertIn("bangladesh.md", files)
        self.assertGreater(len(check_links.links(check_links.default_files())), 40)

    def test_a_missing_file_is_said(self):
        with self.assertRaises(common.UserError):
            check_links.main([str(self.dir / "no.md")])


if __name__ == "__main__":
    unittest.main()
