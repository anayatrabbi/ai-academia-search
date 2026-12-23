"""State, tracker, grade and report behaviour, through the real command lines."""
import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import common, grade, opportunities, report, tracker  # noqa: E402,E401

TODAY = "2026-12-23"


def item(**extra):
    return {"title": "State Award", "provider": "Ministry", "country": "Hungary", "kind": "scholarship", "levels": ["master"], "funding": "full",
            "deadline": "2027-01-15", "intake": "2027", "url": "https://gov.example/award", "source_type": "official", "recurring": True, "fit": "high", **extra}


def scored(key, **extra):
    ok = {"verdict": "PASS", "note": ""}
    return {"key": key, "status": "scored", "official_url": "https://gov.example/award", "deadline": None,
            "gates": {"eligibility": ok, "timing": ok, "funding": ok},
            "scores": {"academic": 80, "funding": 90, "alignment": 70, "feasibility": 50}, "strengths": ["a"], "gaps": ["b"], **extra}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.paths = ["--state", str(self.dir / "o.json"), "--tracker", str(self.dir / "t.csv"), "--today", TODAY]

    def call(self, module, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = common.run(lambda: module.main([str(a) for a in args]))
        return code, out.getvalue(), err.getvalue()

    def opp(self, command, *args, data=None, today=None):
        paths = self.paths[:-1] + [today or TODAY]
        extra = []
        if data is not None:
            path = self.dir / "in.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            extra = ["--results", path]
        code, out, err = self.call(opportunities, command, *args, *extra, *paths)
        return code, json.loads(out) if out else err

    def add(self, **extra):
        return self.opp("add", data=[item(**extra)])[1]["added"][0]["key"]


class Opportunities(Base):
    def test_same_page_is_saved_once_but_next_year_is_new(self):
        self.add()
        _, again = self.opp("add", data=[item(title="State Award 2027", url="https://www.gov.example/award/?utm_source=x#top")])
        self.assertEqual((again["added"], len(again["already_saved"])), ([], 1))
        self.assertEqual(len(self.opp("add", data=[item(intake="2028", deadline=None)])[1]["added"]), 1)

    def test_distinct_awards_on_one_page_are_kept(self):
        self.add()
        self.assertEqual(len(self.opp("add", data=[item(title="Travel Grant", distinct=True)])[1]["added"]), 1)

    def test_official_page_replaces_an_aggregator(self):
        key = self.add(source_type="aggregator", url="https://blog.example/x", deadline="2027-01-11")
        self.opp("add", data=[item(deadline="2027-01-18")])
        saved = self.opp("show", key)[1]
        self.assertEqual((saved["deadline"], saved["source_type"]), ("2027-01-18", "official"))

    def test_bad_entries_are_reported_and_good_ones_kept(self):
        code, out = self.opp("add", data=[item(deadline="mid January"), item(url="javascript:alert(1)"), "x", item()])
        self.assertEqual((code, len(out["invalid"]), len(out["added"])), (1, 3, 1))

    def test_passed_deadline_is_stored_closed(self):
        self.assertEqual(self.opp("add", data=[item(deadline="2026-12-01")])[1]["added"][0]["status"], "closed")

    def test_non_latin_titles_do_not_collide(self):
        self.assertNotEqual(opportunities.make_key(item(title="বৃত্তি এক")), opportunities.make_key(item(title="বৃত্তি দুই")))

    def test_score_is_weighted_and_ranked(self):
        key = self.add()
        _, out = self.opp("score", data=[scored(key)])
        self.assertEqual((out["ranked"][0]["score"], out["ranked"][0]["verdict"], out["ranked"][0]["days_left"]), (76, "Strong match", 23))
        self.assertEqual(self.opp("show", "1")[1]["key"], key)
        self.assertEqual(self.opp("candidates")[1]["eligible"], 0)

    def test_failed_gate_excludes_and_must_be_explained(self):
        key = self.add()
        bad = scored(key)
        bad["gates"] = {**bad["gates"], "eligibility": {"verdict": "FAIL", "note": ""}}
        code, out = self.opp("score", data=[bad])
        self.assertEqual((code, len(out["errors"])), (1, 1))
        bad["gates"]["eligibility"]["note"] = "Only for citizens of X"
        _, out = self.opp("score", data=[bad])
        self.assertEqual((len(out["ranked"]), len(out["excluded"])), (0, 1))

    def test_missing_deadline_does_not_erase_a_known_one(self):
        key = self.add()
        self.opp("score", data=[scored(key, deadline=None)])
        self.assertEqual(self.opp("show", key)[1]["deadline"], "2027-01-15")

    def test_unreachable_is_retried_then_left_for_the_student_never_closed(self):
        key = self.add()
        down = {"key": key, "status": "unreachable", "reason": "site offline"}
        for expected in ("unreachable", "unreachable", "check_manually"):
            self.assertEqual(self.opp("score", data=[down])[1]["unreachable"][0]["status"], expected)

    def test_all_brings_back_options_that_could_not_be_read(self):
        # Three bad connections must not remove an option for good.
        key = self.add()
        for _ in range(3):
            self.opp("score", data=[{"key": key, "status": "unreachable", "reason": "site offline"}])
        self.assertEqual(self.opp("candidates")[1]["eligible"], 0)
        self.assertEqual([c["key"] for c in self.opp("candidates", "--all")[1]["candidates"]], [key])

    def test_sweep_closes_warns_and_remembers_yearly_awards(self):
        self.add()
        self.assertEqual(self.opp("sweep", today="2026-12-25")[1]["closing_soon"][0]["days_left"], 21)
        self.assertEqual(self.opp("sweep", today="2027-01-15")[1]["newly_closed"], [])
        out = self.opp("sweep", today="2027-01-16")[1]
        self.assertEqual((len(out["newly_closed"]), len(out["watch_next_year"])), (1, 1))

    def test_earlier_required_date_drives_the_countdown(self):
        extra = {"deadline": "2027-02-24", "act_by": "2027-01-10", "act_by_note": "Apply for the master"}
        key = self.add(**extra)
        self.assertEqual(self.opp("sweep")[1]["closing_soon"][0]["what"], "Apply for the master")
        row = self.opp("score", data=[scored(key)])[1]["ranked"][0]
        self.assertEqual((row["days_left"], row["urgent"]), (18, True))
        self.call(report, "shortlist", "--out", self.dir / "s.html", *self.paths)
        self.assertIn("Apply for the master", (self.dir / "s.html").read_text(encoding="utf-8"))
        self.assertEqual(self.opp("sweep", today="2027-01-20")[1]["newly_closed"], [])  # the student may have done it
        self.assertEqual(self.opp("add", data=[item(**{**extra, "act_by": "2027-03-01"})])[0], 1)

    def test_applications_in_progress_are_not_ranked_again(self):
        key = self.add()
        self.call(tracker, "set", "--key", key, "--title", "x", "--status", "preparing", *self.paths[2:])
        self.assertEqual(self.opp("candidates", "--all")[1]["eligible"], 0)

    def test_broken_state_file_is_not_overwritten(self):
        (self.dir / "o.json").write_text("{broken", encoding="utf-8")
        code, message = self.opp("add", data=[item()])
        self.assertEqual((code, (self.dir / "o.json").read_text()), (1, "{broken"))
        self.assertIn("cannot read", message)


class Tracker(Base):
    def set(self, *args, today=TODAY):
        return self.call(tracker, "set", "--key", "k", *args, "--tracker", self.dir / "t.csv", "--today", today)

    def rows(self, *args, today=TODAY):
        return json.loads(self.call(tracker, "list", *args, "--tracker", self.dir / "t.csv", "--today", today)[1])

    def test_life_of_an_application(self):
        self.set("--title", "Award", "--status", "preparing", "--deadline", "2027-01-15", "--note", "ask referee")
        self.assertEqual(self.rows()[0]["days_left"], 23)
        self.set("--status", "submitted", today="2027-01-10")
        row = self.rows(today="2027-01-30")[0]
        self.assertEqual((row["submitted"], row["days_quiet"], row["days_left"]), ("2027-01-10", 20, None))
        self.set("--status", "rejected")
        self.assertEqual((self.rows(), len(self.rows("--all"))), ([], 1))

    def test_spreadsheet_formula_is_neutralised(self):
        self.set("--title", "=HYPERLINK(1)", "--status", "preparing")
        self.assertTrue(self.rows()[0]["title"].startswith("'="))

    def test_new_row_needs_title_and_real_date(self):
        self.assertEqual(self.set("--status", "preparing")[0], 1)
        self.assertEqual(self.set("--title", "x", "--status", "preparing", "--deadline", "soon")[0], 1)
        self.assertFalse((self.dir / "t.csv").exists())


class Grade(unittest.TestCase):
    def test_formula(self):
        self.assertEqual(grade.german_grade(4.0, 4.0, 2.0), 1.0)
        self.assertEqual(grade.german_grade(2.0, 4.0, 2.0), 4.0)
        self.assertEqual(grade.german_grade(3.45, 4.0, 2.0), 1.8)
        self.assertEqual(grade.german_grade(1.0, 1.0, 4.0), 1.0)

    def test_impossible_input(self):
        for args in ((4.5, 4.0, 2.0), (3, 4, 4), (float("nan"), 4, 2)):
            with self.assertRaises(common.UserError):
                grade.german_grade(*args)


class Guide(Base):
    def setUp(self):
        super().setUp()
        self.guide = json.loads((ROOT / "examples" / "guide.json").read_text(encoding="utf-8"))

    def errors(self, change):
        g = copy.deepcopy(self.guide)
        change(g)
        return " ".join(report.check_guide(g)[0])

    def test_example_is_valid_plain_and_up_to_date(self):
        self.assertEqual(report.check_guide(self.guide), ([], []))
        self.assertEqual((ROOT / "examples" / "guide.html").read_text(encoding="utf-8"), report.render_guide(self.guide))

    def test_vague_or_unsafe_guides_are_refused(self):
        cases = {
            "done_when": lambda g: g["steps"][0].pop("done_when"),
            "do must list": lambda g: g["steps"][0].update(do=[]),
            "needs source_url": lambda g: next(f for f in g["facts"] if f["status"] == "verified").pop("source_url"),
            "after the deadline": lambda g: g["steps"][0].update(finish_by="2027-03-01"),
            "earlier than the step before": lambda g: g["steps"][1].update(finish_by=g["prepared"]) or g["steps"][0].update(finish_by="2026-12-30"),
            "already passed": lambda g: g.update(deadline="2026-01-15"),
            "needs an action": lambda g: next(x for x in g["eligibility"] if x["status"] != "met").pop("action"),
            "not a web address": lambda g: g["steps"][0].update(link="javascript:alert(1)"),
            "deadline_note": lambda g: (g.update(deadline=None), g.pop("deadline_note", None)),
        }
        for expected, change in cases.items():
            with self.subTest(expected):
                self.assertIn(expected, self.errors(change))

    def test_long_instruction_is_flagged(self):
        self.guide["steps"][0]["do"] = ["word " * 40]
        self.assertIn("split this long sentence", report.check_guide(self.guide)[1][0])

    def test_a_source_nobody_opened_is_shown_as_not_opened(self):
        # The tool used to demand a date, so a page nobody had read showed as "checked today".
        self.guide["sources"].append({"title": "Full call", "url": "https://gov.example/call", "checked": None})
        self.assertEqual(report.check_guide(self.guide)[0], [])
        self.assertIn('Full call</a> <span class="warn small">not opened', report.render_guide(self.guide))

    def test_a_fact_from_an_unopened_source_cannot_be_verified(self):
        def change(g):
            fact = next(f for f in g["facts"] if f["status"] == "verified")
            g["sources"].append({"title": "Full call", "url": fact["source_url"], "checked": None})
            g["sources"] = [s for s in g["sources"] if s["url"] != fact["source_url"] or s["checked"] is None]
        self.assertIn("was not opened", self.errors(change))

    def test_a_source_must_say_whether_it_was_opened(self):
        self.assertIn("needs title, url and checked", self.errors(lambda g: g["sources"][0].pop("checked")))

    def test_text_is_escaped(self):
        self.guide["title"] = "<script>alert(1)</script>"
        self.assertNotIn("<script>alert", report.render_guide(self.guide))


class Pages(Base):
    def test_shortlist_numbers_match_the_guide_command(self):
        a, b = self.add(), self.add(title="Second", url="https://gov.example/2")
        self.opp("score", data=[scored(a), scored(b, official_url="https://gov.example/2")])
        self.opp("score", data=[{"key": self.opp("show", "1")[1]["key"], "status": "closed", "reason": "closed early"}])
        out = self.dir / "s.html"
        self.assertEqual(self.call(report, "shortlist", "--out", out, *self.paths)[0], 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("/guide 2", text)
        self.assertNotIn("/guide 1<", text)

    def test_dashboard_empty_and_full(self):
        out = self.dir / "d.html"
        self.call(report, "dashboard", "--out", out, *self.paths)
        self.assertIn("Nothing saved yet", out.read_text(encoding="utf-8"))
        key = self.add()
        self.opp("score", data=[scored(key)])
        self.call(report, "dashboard", "--out", out, *self.paths)
        self.assertIn("Good options not started", out.read_text(encoding="utf-8"))
        self.call(tracker, "set", "--key", key, "--title", "State Award", "--status", "preparing", "--deadline", "2027-01-15", *self.paths[2:])
        self.call(report, "dashboard", "--out", out, *self.paths)
        self.assertIn("Work on this next", out.read_text(encoding="utf-8"))

    def test_dashboard_keeps_the_earlier_date_after_starting(self):
        early, other = self.add(), self.add(title="Second", url="https://gov.example/2")
        self.opp("score", data=[scored(early, deadline="2027-02-24", act_by="2027-01-10", act_by_note="Apply to the university"),
                                scored(other, official_url="https://gov.example/2", deadline="2027-01-20")])
        for key, title, day in ((early, "Early one", "2027-02-24"), (other, "Later one", "2027-01-20")):
            self.call(tracker, "set", "--key", key, "--title", title, "--status", "preparing", "--deadline", day, *self.paths[2:])
        out = self.dir / "d.html"
        self.call(report, "dashboard", "--out", out, *self.paths)
        top = out.read_text(encoding="utf-8").split("<h2>")[0]
        self.assertIn("Early one", top)
        self.assertIn("10 January 2027", top)
        self.assertNotIn('small">, ', out.read_text(encoding="utf-8"))

    def test_dashboard_lists_saved_options_nobody_has_checked(self):
        out = self.dir / "d.html"
        self.add()
        key = self.add(title="Offline Award", url="https://gov.example/3", deadline=None, deadline_note="Seen in a search: 4 January")
        for _ in range(3):
            self.opp("score", data=[{"key": key, "status": "unreachable", "reason": "site offline"}])
        self.call(report, "dashboard", "--out", out, *self.paths)
        text = out.read_text(encoding="utf-8")
        for expected in ("Saved, not checked yet", "State Award", "Offline Award", "Seen in a search: 4 January"):
            self.assertIn(expected, text)

    def test_dashboard_keeps_the_unconfirmed_date_note_after_starting(self):
        key = self.add(deadline=None, deadline_note="Seen in a search: 4 January")
        self.call(tracker, "set", "--key", key, "--title", "State Award", "--status", "preparing", *self.paths[2:])
        out = self.dir / "d.html"
        self.call(report, "dashboard", "--out", out, *self.paths)
        self.assertIn("Seen in a search: 4 January", out.read_text(encoding="utf-8"))

    def test_document_limits_and_placeholders(self):
        path = self.dir / "s.md"
        path.write_text("# Name\nDhaka  \nBangladesh\n\n- one\n- **two** & three\n", encoding="utf-8")
        with mock.patch.object(report, "find_browser", return_value=None):
            code, out, _ = self.call(report, "doc", "--in", path)
            self.assertEqual(code, 0)
            self.assertIn("words: 7", out)
            self.assertIn("pdf: not made", out)
            html = path.with_suffix(".html").read_text(encoding="utf-8")
            self.assertIn("<p>Dhaka<br>Bangladesh</p>", html)
            self.assertIn("<li><strong>two</strong> &amp; three</li>", html)
            self.assertEqual(self.call(report, "doc", "--in", path, "--max-words", 3)[0], 1)
            path.write_text("I studied [ADD: thesis title].", encoding="utf-8")
            self.assertIn("[ADD: thesis title]", self.call(report, "doc", "--in", path)[2])


if __name__ == "__main__":
    unittest.main()
