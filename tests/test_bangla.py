"""Bangla in the app: the same texts as English, chosen by the report language in the profile.

Whether the Bangla reads well is for a native reader; these tests only see that nothing is missing or broken.
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import common, more_screens, report  # noqa: E402,E401
from test_app import Base  # noqa: E402

WEB = ROOT / "tools" / "web"
EN, BN = (json.loads((WEB / f"{name}.json").read_text(encoding="utf-8")) for name in ("en", "bn"))


def marks(text):
    return sorted(re.findall(r"\{\w+\}", text))


class Words(unittest.TestCase):
    def test_every_text_is_there_with_the_same_places_to_fill(self):
        self.assertEqual(set(EN) - set(BN), set())
        for key in set(EN) - {"_locale"}:
            self.assertEqual(marks(BN[key]), marks(EN[key]), key)
            self.assertTrue(BN[key].strip(), key)

    def test_it_is_written_in_bangla(self):
        latin = [key for key, text in BN.items() if not key.startswith(("_", "find.")) and not re.search(r"[ঀ-৿]", text)]
        self.assertEqual(latin, [])
        self.assertEqual(BN["_locale"], "bn-BD")

    def test_every_command_is_described(self):
        for command in more_screens.commands():
            self.assertIn(f"about.{command['name']}", BN)


class Guide(unittest.TestCase):
    def setUp(self):
        self.en, self.bn = (json.loads((ROOT / "examples" / f"{n}.json").read_text(encoding="utf-8")) for n in ("guide", "guide-bn"))

    def test_the_bangla_guide_has_the_same_dates_links_and_parts(self):
        def same(guide):
            return (guide["prepared"], guide["deadline"], [(s.get("finish_by"), s.get("link"), s.get("after_deadline"), len(s["do"])) for s in guide["steps"]],
                    [(f["status"], f["source_url"]) for f in guide["facts"]], [s["url"] for s in guide["sources"]],
                    [e["status"] for e in guide["eligibility"]], [d["status"] for d in guide["documents"]],
                    [len(guide[n]) for n in ("costs", "watch_out", "ask_them", "glossary")])
        self.assertEqual(same(self.bn), same(self.en))

    def test_it_is_accepted_and_its_page_has_bangla_headings(self):
        errors, warnings = report.check_guide(self.bn)
        self.assertEqual((errors, warnings), ([], []))
        page = report.render_guide(self.bn)
        for english in ("Key facts", "Can you apply?", "What to do, step by step", "Done when:", "You need", "Sources", "Deadline", "steps done",
                        "January", "not opened", "Words explained"):
            self.assertNotIn(f">{english}", page, english)
        for bangla in ("মূল তথ্য", "ধাপে ধাপে কী করবেন", "শেষ তারিখ", "১৫ জানুয়ারি ২০২৭", "ধাপ ১।", "ধাপের মধ্যে"):
            self.assertIn(bangla, page)


class Chosen(Base):
    def language(self, value):
        common.write_atomic(self.root / "profile" / "profile.md", f"## Person\n- **Report language:** {value}\n")
        return self.state()["language"]

    def test_the_profile_chooses(self):
        self.assertEqual(self.state()["language"], "en")
        for value in ("Bangla", "বাংলা", "bn", "Bengali"):
            self.assertEqual(self.language(value), "bn", value)
        for value in ("English", "Hindi", "not given"):
            self.assertEqual(self.language(value), "en", value)

    def test_the_file_is_served(self):
        status, body, _ = self.request("/bn.json", token=False)
        self.assertEqual((status, json.loads(body)["_locale"]), (200, "bn-BD"))


if __name__ == "__main__":
    unittest.main()
