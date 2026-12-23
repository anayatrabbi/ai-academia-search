"""Shared data for the screens: the lock, saved ticks, papers, referees, dates and the calendar file."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import common, ics_file, opportunities, plan_data, report, timeline, tracker  # noqa: E402,E401

TODAY = date(2026, 12, 23)
KEY = "ministry_state-award_2027"


def guide(**extra):
    base = json.loads((ROOT / "examples" / "guide.json").read_text(encoding="utf-8"))
    base.update(title="State Award", prepared="2026-12-23", deadline="2027-02-24",
                steps=[{"title": "Ask your referees", "do": ["Write to them."], "done_when": "They said yes.", "finish_by": "2026-12-28"},
                       {"title": "Apply to the programme", "do": ["Fill the form."], "done_when": "You have a receipt.", "finish_by": "2027-01-15"},
                       {"title": "Wait for the result", "do": ["Check email."], "done_when": "You know.", "when": "in spring", "after_deadline": True}],
                documents=[{"name": "Transcript", "how": "Ask your university.", "status": "todo"},
                           {"name": "Motivation letter", "how": "Write it.", "status": "todo"}])
    base.update(extra)
    return base


def saved(**extra):
    return {"title": "State Award", "provider": "Ministry", "country": "Hungary", "kind": "scholarship", "funding": "full", "url": "https://gov.example/award",
            "source_type": "official", "status": "ranked", "checked": "2026-12-22", "deadline": "2027-02-24", "act_by": "2027-01-15",
            "act_by_note": "Apply to the programme", "gates": {g: {"verdict": "PASS", "note": ""} for g in opportunities.GATES}, **extra}


def application(**extra):
    return {**dict.fromkeys(tracker.FIELDS, ""), "key": KEY, "title": "State Award", "status": "preparing", "deadline": "2027-02-24",
            "last_news": "2026-12-01", **extra}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "data"

    def put(self, items=None, rows=None):
        if items is not None:
            opportunities.save(self.data / "opportunities.json", {"items": items, "last_ranking": list(items)})
        if rows is not None:
            tracker.write_rows(self.data / "tracker.csv", rows)

    def put_guide(self, value, key=KEY):
        path = self.root / "documents" / "applications" / key / "guide.json"
        common.write_atomic(path, json.dumps(value))
        return path

    def call(self, *args, today=TODAY, module=plan_data):
        out, err = io.StringIO(), io.StringIO()
        argv = [str(a) for a in args] + (["--root", str(self.root), "--today", today.isoformat()] if module is plan_data else [])
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = common.run(lambda: module.main(argv))
        return code, out.getvalue(), err.getvalue()

    def ok(self, *args, **kw):
        code, out, err = self.call(*args, **kw)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def steps(self):
        return self.ok("show", "--key", KEY)["steps"]


WRITER = """
import contextlib, io, sys, time
sys.path.insert(0, sys.argv[1])
import plan_data, tracker
root, who, count = sys.argv[2], sys.argv[3], int(sys.argv[4])
while time.time() < float(sys.argv[5]): pass
for i in range(count):
    with contextlib.redirect_stdout(io.StringIO()):
        if i % 2:
            tracker.main(["set", "--tracker", root + "/data/tracker.csv", "--key", f"{who}-{i}", "--title", "T", "--status", "preparing"])
        else:
            plan_data.main(["referee", "--name", f"{who}-{i}", "--root", root])
"""


class Lock(Base):
    def test_two_programs_saving_200_changes_lose_none(self):
        start = time.time() + 1
        running = [subprocess.Popen([sys.executable, "-c", WRITER, str(ROOT / "tools"), str(self.root), who, "200", str(start)],
                                    stderr=subprocess.PIPE, text=True) for who in ("a", "b")]
        for process in running:
            _, err = process.communicate(timeout=300)
            self.assertEqual(process.returncode, 0, err)
        self.assertEqual(len(tracker.read_rows(self.data / "tracker.csv")), 200)
        self.assertEqual(len(json.loads((self.data / "referees.json").read_text(encoding="utf-8"))["referees"]), 200)

    def holder(self):
        code = ("import sys, time; sys.path.insert(0, sys.argv[1]); import common\n"
                "with common.locked(sys.argv[2]): print('held', flush=True); time.sleep(60)")
        process = subprocess.Popen([sys.executable, "-c", code, str(ROOT / "tools"), str(self.data / "x.json")], stdout=subprocess.PIPE, text=True)
        self.addCleanup(process.communicate)
        self.addCleanup(process.kill)
        self.assertEqual(process.stdout.readline().strip(), "held")
        return process

    def test_a_held_lock_makes_others_wait_and_a_crash_frees_it(self):
        process = self.holder()
        with self.assertRaises(common.UserError):
            with common.locked(self.data / "y.json", wait=0.3):
                pass
        process.kill()
        process.wait()
        with common.locked(self.data / "y.json", wait=10):
            pass

    def test_the_same_program_may_take_it_twice(self):
        with common.locked(self.data / "x.json"), common.locked(self.data / "y.json", wait=0.3):
            pass


class Saving(Base):
    def test_a_rebuilt_guide_keeps_its_ticks(self):
        path = self.put_guide(guide())
        self.ok("guide", "--in", path)
        ids = [s["id"] for s in self.steps()]
        self.assertEqual(len(set(ids)), 3)
        self.ok("tick", "--key", KEY, "--step", ids[1])
        again = guide(prepared="2026-12-30")
        again["steps"].insert(0, {"title": "Read the call", "do": ["Read."], "done_when": "Read.", "finish_by": "2026-12-27"})
        again["steps"][2] = {**again["steps"][2], "title": "Apply to the master's programme", "id": ids[1]}  # new words, same id
        self.ok("guide", "--in", self.put_guide(again))
        steps = self.steps()
        self.assertEqual([s["id"] for s in steps][1:], ids)
        self.assertEqual([s["done"] for s in steps], [False, False, True, False])

    def test_same_title_keeps_the_tick_without_an_id_and_twins_get_their_own(self):
        twins = guide()
        twins["steps"][1]["title"] = twins["steps"][0]["title"]
        path = self.put_guide(twins)
        self.ok("guide", "--in", path)
        first, second, _ = [s["id"] for s in self.steps()]
        self.assertNotEqual(first, second)
        self.ok("tick", "--key", KEY, "--step", second)
        self.ok("guide", "--in", path)
        self.assertEqual([s["done"] for s in self.steps()], [False, True, False])

    def test_tick_can_be_undone_and_an_unknown_step_is_refused(self):
        self.ok("guide", "--in", self.put_guide(guide()))
        step = self.steps()[0]["id"]
        self.ok("tick", "--key", KEY, "--step", step)
        self.ok("tick", "--key", KEY, "--step", step, "--undo")
        self.assertFalse(self.steps()[0]["done"])
        code, _, err = self.call("tick", "--key", KEY, "--step", "nothing")
        self.assertEqual(code, 1)
        self.assertIn("nothing", err)

    def test_one_paper_appears_once_and_keeps_the_students_status(self):
        self.ok("guide", "--in", self.put_guide(guide()))
        other = guide(documents=[{"name": "transcript", "how": "Same.", "status": "ready"}])
        self.ok("guide", "--in", self.put_guide(other, "other"))
        papers = {p["name"]: p for p in self.ok("show")["papers"]}
        self.assertEqual(sorted(papers), ["Motivation letter", "Transcript"])
        self.assertEqual(sorted(papers["Transcript"]["needed_by"]), sorted([KEY, "other"]))
        self.assertEqual(papers["Transcript"]["status"], "ready")
        self.ok("paper", "--name", "Transcript", "--status", "todo")
        self.ok("guide", "--in", self.put_guide(guide(documents=[])))
        self.ok("guide", "--in", self.put_guide(other, "other"))
        papers = {p["name"]: p for p in self.ok("show")["papers"]}
        self.assertEqual((sorted(papers), papers["Transcript"]["status"], papers["Transcript"]["needed_by"]), (["Transcript"], "todo", ["other"]))

    def test_referees(self):
        self.ok("referee", "--name", "Dr Example", "--role", "thesis supervisor")
        self.ok("referee", "--name", "dr example", "--key", KEY, "--status", "asked")
        (person,) = self.ok("show")["referees"]
        self.assertEqual((person["name"], person["role"]), ("Dr Example", "thesis supervisor"))
        self.assertEqual(person["applications"][KEY], {"status": "asked", "since": "2026-12-23"})
        self.assertEqual(self.call("referee", "--name", "Dr Example", "--status", "asked")[0], 1)

    def test_damaged_data_is_reported_and_never_overwritten(self):
        for name, args in (("progress.json", ["guide"]), ("papers.json", ["paper", "--name", "X", "--status", "ready"]),
                           ("referees.json", ["referee", "--name", "X"])):
            for bad in ("{broken", "[]", '{"other": 1}'):
                common.write_atomic(self.data / name, bad)
                call = ["guide", "--in", self.put_guide(guide())] if args == ["guide"] else args
                code, _, err = self.call(*call)
                self.assertEqual((code, (self.data / name).read_text(encoding="utf-8")), (1, bad), name)
                self.assertIn(name, err)
            (self.data / name).unlink()

    def test_building_a_guide_saves_its_steps(self):
        example = json.loads((ROOT / "examples" / "guide.json").read_text(encoding="utf-8"))
        path = self.put_guide(example)
        self.assertEqual(self.call("guide", "--in", path, module=report)[0], 0)
        self.assertEqual(len(self.steps()), len(example["steps"]))

    def test_a_guide_elsewhere_saves_nothing(self):
        path = self.root / "guide.json"
        path.write_text((ROOT / "examples" / "guide.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(self.call("guide", "--in", path, module=report)[0], 0)
        self.assertFalse(self.data.exists())


class Dates(Base):
    def events(self):
        return timeline.timeline(self.root, TODAY)["events"]

    def test_all_dates_joined_once_and_in_order(self):
        self.put({KEY: saved()}, [application()])
        self.put_guide(guide())
        events = self.events()
        self.assertEqual([(e["date"], e["kind"]) for e in events],
                         [("2026-12-28", "step"), ("2027-01-15", "step"), ("2027-01-15", "act_by"), ("2027-02-24", "deadline")])
        self.assertEqual(events[2]["days_left"], 23)

    def test_the_newest_reading_gives_the_date(self):
        self.put({KEY: saved(checked="2026-12-22")}, [application(deadline="2027-02-01")])
        self.put_guide(guide(deadline="2027-03-01", prepared="2026-12-23"))
        final = lambda: [e["date"] for e in self.events() if e["kind"] == "deadline"]
        self.assertEqual(final(), ["2027-03-01"])
        self.put({KEY: saved(checked="2026-12-30", deadline="2027-03-05")})
        self.assertEqual(final(), ["2027-03-05"])

    def test_what_is_left_out_and_what_is_not_confirmed(self):
        self.put({"new": saved(status="new", checked=None, act_by=None), "shut": saved(status="closed"),
                  "no": saved(gates={"eligibility": {"verdict": "FAIL", "note": "x"}}), "gone": saved()},
                 [application(key="gone", status="rejected")])
        self.assertEqual([(e["key"], e["confirmed"]) for e in self.events()], [("new", False)])

    def test_today(self):
        self.put({KEY: saved()}, [application(), application(key="sent", title="Other", status="submitted", deadline="2026-12-01", last_news="2026-12-01")])
        self.put_guide(guide())
        self.ok("guide", "--in", self.put_guide(guide()))
        self.ok("referee", "--name", "Dr Example", "--key", KEY, "--status", "asked", today=date(2026, 12, 1))
        now = self.ok("today")
        self.assertEqual(now["next"]["what"], "Ask your referees")
        self.assertEqual([e["date"] for e in now["week"]], ["2026-12-28"])
        self.assertEqual(now["missed"], [])
        self.assertEqual(sorted((q["who"], q["days"]) for q in now["quiet"]), [("Dr Example", 22), ("Other", 22)])
        later = self.ok("today", today=date(2027, 1, 2))
        self.assertEqual([(e["date"], e["what"]) for e in later["missed"]], [("2026-12-28", "Ask your referees")])
        self.assertEqual(later["next"]["what"], "Ask your referees")  # late, and still to do
        self.ok("tick", "--key", KEY, "--step", later["missed"][0]["step"])
        ticked = self.ok("today", today=date(2027, 1, 2))
        self.assertEqual((ticked["missed"], ticked["next"]["what"]), ([], "Apply to the programme"))
        closed = self.ok("today", today=date(2027, 3, 1))
        self.assertIn(("2027-02-24", "deadline"), [(e["date"], e["kind"]) for e in closed["missed"]])
        self.assertIsNone(closed["next"])

    def test_an_old_data_folder_still_works(self):
        self.put({KEY: saved()}, [application()])
        self.put_guide(guide())  # written before steps had ids; never synced
        now = self.ok("today")
        self.assertEqual(now["next"]["what"], "Ask your referees")
        self.assertEqual(self.ok("show")["papers"], [])
        self.ok("tick", "--key", KEY, "--step", now["next"]["step"])
        self.assertEqual(self.ok("today")["next"]["what"], "Apply to the programme")

    def test_empty_folder_and_broken_guide(self):
        now = self.ok("today")
        self.assertEqual((now["next"], now["week"], now["missed"], now["quiet"], now["next_date"]), (None, [], [], [], None))
        self.put({KEY: saved()}, [application()])
        common.write_atomic(self.root / "documents" / "applications" / KEY / "guide.json", "{broken")
        self.assertEqual(len(self.ok("timeline")["problems"]), 1)
        self.assertEqual(len(self.ok("timeline")["events"]), 2)


class Calendar(Base):
    def test_calendar_file(self):
        self.put({KEY: saved(title="Award; with, a \\ and\na very long name " + "বৃত্তি " * 20)}, [])
        out = self.root / "reports" / "plan.ics"
        self.assertEqual(self.call("calendar")[0], 0)
        raw = out.read_bytes()
        self.assertTrue(raw.startswith(b"BEGIN:VCALENDAR\r\n") and raw.endswith(b"END:VCALENDAR\r\n"))
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        self.assertTrue(all(len(line) <= 75 for line in raw.split(b"\r\n")))
        text = raw.replace(b"\r\n ", b"").decode("utf-8")
        self.assertEqual(text.count("BEGIN:VEVENT"), 2)
        self.assertIn("DTSTART;VALUE=DATE:20270115\r\nDTEND;VALUE=DATE:20270116", text)
        self.assertIn("Award\\; with\\, a \\\\ and\\na very long name", text)
        self.assertEqual(ics_file.render([], TODAY).count("VEVENT"), 0)

    def test_same_event_keeps_its_id_and_only_ics_files_are_written(self):
        self.put({KEY: saved()}, [])
        events = timeline.timeline(self.root, TODAY)["events"]
        uids = lambda day: [l for l in ics_file.render(events, day).split("\r\n") if l.startswith("UID:")]
        self.assertEqual(uids(TODAY), uids(date(2027, 1, 1)))
        self.assertEqual(self.call("calendar", "--out", self.root / "x.py")[0], 1)


class Reviewed(Base):
    """One test for each fault the reviewer found."""

    def test_next_uses_the_same_deadline_as_the_timeline(self):
        self.put({KEY: saved(deadline="2027-03-01", checked="2026-12-30", act_by=None)}, [application(deadline="2027-01-10")])
        self.put_guide(guide(deadline="2027-01-10"))
        self.assertEqual(self.ok("today", today=date(2027, 1, 20))["next"]["what"], "Ask your referees")

    def test_late_steps_after_the_deadline_are_missed(self):
        value = guide()
        value["steps"][2]["finish_by"] = "2027-04-01"
        self.put(rows=[application(status="admitted")])
        self.put_guide(value)
        self.assertEqual([e["what"] for e in self.ok("today", today=date(2027, 4, 5))["missed"]], ["Wait for the result"])

    def test_an_id_written_in_the_guide_keeps_its_tick(self):
        value = guide()
        value["steps"][0]["id"] = "ask_refs"
        self.ok("guide", "--in", self.put_guide(value))
        self.ok("tick", "--key", KEY, "--step", self.steps()[0]["id"])
        value["steps"][0]["title"] = "Ask two people"
        self.ok("guide", "--in", self.put_guide(value))
        self.assertTrue(self.steps()[0]["done"])

    def test_odd_guides_do_not_crash(self):
        self.put(rows=[application()])
        for odd in ({"steps": 5}, {"steps": ["x"]}, [], {"steps": [], "facts": 5}, {"steps": [], "documents": [{"how": "x"}, "y"]},
                    {"steps": [{"title": "A", "finish_by": 20270105}, {"title": "B", "finish_by": "2027-01-05"}]},
                    {"steps": [{"title": "A", "finish_by": "mid January", "id": 7}], "documents": 5}):
            self.put_guide(odd)
            for command in (["today"], ["timeline"], ["calendar"], ["show", "--key", KEY], ["tick", "--key", KEY, "--step", "a"]):
                code, _, err = self.call(*command)
                self.assertNotIn("Traceback", err, (odd, command))
                self.assertIn(code, (0, 1), (odd, command))
        self.put_guide({"steps": [{"title": "Fresh", "finish_by": "mid January"}]})
        self.assertIsNone(self.ok("today")["next"]["date"])

    def test_damaged_entries_are_reported_not_crashed_on(self):
        for name, content in (("progress", {"applications": {KEY: {"steps": [{"title": "x"}]}}}), ("papers", {"papers": {"p": {"name": "p"}}}),
                              ("referees", {"referees": {"r": {"name": "r"}}})):
            common.write_atomic(self.data / f"{name}.json", json.dumps(content))
            self.put_guide(guide())
            code, _, err = self.call("show", "--key", KEY)
            self.assertEqual(code, 1, name)
            self.assertIn(f"{name}.json", err)
            (self.data / f"{name}.json").unlink()

    def test_a_different_date_in_the_tracker_is_shown_too(self):
        self.put({KEY: saved(act_by=None)}, [application(deadline="2027-04-15")])
        found = [(e["date"], e["confirmed"]) for e in timeline.timeline(self.root, TODAY)["events"]]
        self.assertEqual(found, [("2027-02-24", True), ("2027-04-15", False)])

    def test_only_the_deadline_fact_confirms_the_deadline(self):
        self.put_guide(guide(facts=[{"label": "Deadline", "status": "unverified"}, {"label": "Nomination deadline", "status": "verified"}]))
        self.assertEqual([e["confirmed"] for e in timeline.timeline(self.root, TODAY)["events"] if e["kind"] == "deadline"], [False])

    def test_a_corrected_guide_takes_ready_back(self):
        for status in ("ready", "todo"):
            self.ok("guide", "--in", self.put_guide(guide(documents=[{"name": "Passport", "how": "x", "status": status}])))
        self.assertEqual(self.ok("show")["papers"][0]["status"], "todo")

    def test_every_calendar_entry_has_its_own_id(self):
        value = guide()
        value["steps"][0]["title"] = "Deadline"
        self.put_guide(value)
        ids = [l for l in ics_file.render(timeline.timeline(self.root, TODAY)["events"], TODAY).split("\r\n") if l.startswith("UID:")]
        self.assertEqual(len(ids), len(set(ids)))


class Words(unittest.TestCase):
    def test_shared_word_list(self):
        words = json.loads((ROOT / "tools" / "words.json").read_text(encoding="utf-8"))["words"]
        terms = [w["term"].casefold() for w in words]
        self.assertEqual(len(terms), len(set(terms)))
        self.assertIn("nomination", terms)
        self.assertTrue(all(len(w["meaning"].split()) <= report.LONG_SENTENCE for w in words))


if __name__ == "__main__":
    unittest.main()
