import csv
import os
import shutil
import tempfile
import unittest

from phdapps import bibliography as bib
from phdapps import exports, planning, textlab, writing
from phdapps.schema import ENTITIES
from phdapps.store import Store, ValidationError

TODAY = "2026-11-01"


def program(s, deadline="2026-12-01", **kw):
    data = dict(university="Uni", programme="PhD", deadline=deadline, status="Preparing")
    data.update(kw)
    return s.insert("program", **data)


class TestStore(unittest.TestCase):
    def setUp(self):
        self.s = Store()

    def test_crud_defaults_and_validation(self):
        pid = program(self.s, fee="75.5")
        row = self.s.get("program", pid)
        self.assertEqual((row["degree"], row["priority"], row["fee"]), ("PhD", "Medium", 75.5))
        self.s.update("program", pid, status="Submitted", fit=5)
        self.assertEqual(self.s.get("program", pid)["status"], "Submitted")
        self.assertEqual(self.s.get("program", pid)["university"], "Uni")     # partial update keeps the rest
        with self.assertRaises(ValidationError):
            self.s.insert("program", university="", programme="x")
        with self.assertRaises(ValidationError):
            self.s.insert("program", university="a", programme="b", deadline="1 May")
        with self.assertRaises(ValidationError):
            self.s.insert("program", university="a", programme="b", status="Maybe")
        with self.assertRaises(ValidationError):
            self.s.insert("program", university="a", programme="b", fee="abc")

    def test_cascade_and_set_null(self):
        pid = program(self.s)
        self.s.insert("requirement", program_id=pid, title="Transcript")
        sid = self.s.insert("supervisor", name="A", program_id=pid)
        self.s.delete("program", pid)
        self.assertEqual(self.s.count("requirement"), 0)                       # required ref: deleted with parent
        self.assertIsNone(self.s.get("supervisor", sid)["program_id"])         # optional ref: kept, link cleared

    def test_search_labels(self):
        pid = program(self.s, university="Oxford Example", programme="DPhil")
        self.assertEqual(self.s.label("program", pid), "Oxford Example - DPhil")
        self.assertEqual(len(self.s.search("program", "oxford dphil")), 1)
        self.assertEqual(self.s.search("program", "cambridge"), [])

    def test_document_versions(self):
        d = self.s.insert("document", title="SOP")
        self.assertTrue(self.s.save_document(d, "first"))
        self.assertFalse(self.s.save_document(d, "first"))
        self.s.save_document(d, "second")
        self.s.save_document(d, "third")
        vs = self.s.versions(d)
        self.assertEqual([v["body"] for v in vs], ["second", "first"])
        self.s.restore_version(vs[1]["id"])
        self.assertEqual(self.s.get("document", d)["body"], "first")
        self.assertEqual(self.s.versions(d)[0]["body"], "third")               # restoring loses nothing

    def test_settings_backup_restore(self):
        tmp = tempfile.mkdtemp()
        try:
            exports.load_sample(self.s, TODAY)
            d = self.s.list("document")[0]["id"]
            self.s.save_document(d, "changed")
            before = self.s.dump()
            path = self.s.backup(os.path.join(tmp, "b.json"))
            other = Store(os.path.join(tmp, "other.sqlite3"))
            other.set_setting("full_name", "old")
            program(other)
            other.restore(path)
            after = other.dump()
            for name in ENTITIES:
                self.assertEqual(after[name], before[name], name)
            self.assertEqual(after["document_version"], before["document_version"])
            self.assertEqual(other.get_setting("full_name"), "Sample Student")
            other.close()
            bad = os.path.join(tmp, "bad.json")
            with open(bad, "w") as fh:
                fh.write('{"app": "else"}')
            with self.assertRaises(ValidationError):
                self.s.restore(bad)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_new_columns_added_to_old_database(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "old.sqlite3")
            s = Store(path)
            s.conn.execute("ALTER TABLE task DROP COLUMN notes")
            s.close()
            s = Store(path)
            self.assertIsNotNone(s.get("task", s.insert("task", title="t", notes="n")))
            s.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestPlanning(unittest.TestCase):
    def setUp(self):
        self.s = Store()

    def test_agenda_merges_sources(self):
        p = program(self.s, deadline="2026-11-05")
        self.s.insert("requirement", program_id=p, title="Done", due="2026-11-02", done=1)
        self.s.insert("requirement", program_id=p, title="Open", due="2026-11-03")
        self.s.insert("funding", name="F", deadline="2026-12-20", status="Applied")      # already applied: hidden
        self.s.insert("funding", name="G", deadline="2026-12-21")
        self.s.insert("supervisor", name="S", next_followup="2026-10-30")
        self.s.insert("test", name="IELTS", expires="2027-01-01")
        items = planning.agenda(self.s, TODAY)
        self.assertEqual([i["kind"] for i in items], ["Follow-up", "Checklist", "Deadline", "Funding", "Test expires"])
        self.assertEqual(items[0]["urgency"], "overdue")
        self.assertEqual(items[2]["urgency"], "urgent")
        self.assertEqual(len(planning.agenda(self.s, TODAY, horizon=10, include_overdue=False)), 2)

    def test_month_grid(self):
        weeks = planning.month_grid(2026, 11)
        self.assertEqual(weeks[0][:6], [None] * 6)              # 1 Nov 2026 is a Sunday
        self.assertEqual(weeks[0][6].day, 1)
        self.assertEqual(sum(1 for w in weeks for d in w if d), 30)
        self.assertEqual(sum(1 for w in planning.month_grid(2024, 12) for d in w if d), 31)

    def test_readiness(self):
        p = program(self.s)
        low = planning.readiness(self.s, p)
        self.assertEqual(low["score"], 0)
        self.assertIn("No referees assigned", low["missing"])
        self.s.insert("requirement", program_id=p, title="Form", done=1)
        self.s.insert("document", title="SOP", kind="Statement of Purpose", program_id=p, body="text")
        self.s.insert("document", title="CV", kind="CV", body="generic cv")
        ref = self.s.insert("referee", name="R")
        lid = self.s.insert("letter", referee_id=ref, program_id=p, status="Requested")
        self.assertEqual(planning.readiness(self.s, p)["score"], 67)
        self.s.update("letter", lid, status="Submitted")
        full = planning.readiness(self.s, p)
        self.assertEqual((full["score"], full["missing"]), (100, []))
        self.s.update("program", p, status="Submitted")
        self.assertEqual(planning.readiness(self.s, p)["score"], 100)

    def test_alerts(self):
        p = program(self.s, deadline="2026-11-10", university="Near")
        program(self.s, deadline="2026-10-20", university="Past")
        ref = self.s.insert("referee", name="Ref")
        self.s.insert("letter", referee_id=ref, program_id=p)
        self.s.insert("test", name="TOEFL iBT", expires="2026-11-05")
        self.s.insert("supervisor", name="Quiet", status="Contacted", next_followup="2026-10-25")
        self.s.insert("funding", name="Grant", deadline="2026-11-08")
        text = " | ".join(a["message"] for a in planning.alerts(self.s, TODAY))
        for needle in ("Past - PhD: deadline passed 12 days", "Near - PhD: 9 days left", "ask Ref for a letter",
                       "TOEFL iBT expires before", "Follow-up with Quiet is 7 days", "Funding Grant closes in 7 days"):
            self.assertIn(needle, text)
        self.assertEqual(planning.alerts(self.s, TODAY)[0]["level"], "danger")

    def test_ranking_pipeline_outcomes(self):
        a = program(self.s, deadline="2026-11-10", fit=5, priority="High", funded=1)
        program(self.s, deadline="2027-05-01", fit=2, priority="Low")
        program(self.s, deadline="2026-01-01")                                    # expired: not ranked
        program(self.s, status="Offer")
        program(self.s, status="Rejected")
        ranked = planning.ranked_applications(self.s, TODAY)
        self.assertEqual(len(ranked), 2)
        self.assertEqual(ranked[0]["program"]["id"], a)
        self.assertEqual(planning.pipeline(self.s)["Preparing"], 3)
        st = planning.outcome_stats(self.s)
        self.assertEqual((st["decided"], st["offers"], st["offer_rate"]), (2, 1, 0.5))

    def test_backward_plan(self):
        plan = planning.backward_plan("2026-12-31", "2026-11-01")
        self.assertEqual(plan[-1], ("2026-12-28", "Submit and keep the confirmation"))
        self.assertEqual(plan[0][0], "2026-11-01")                                  # past steps are clamped
        self.assertEqual([d for d, _ in plan], sorted(d for d, _ in plan))
        p = program(self.s, deadline="2026-12-31")
        self.assertEqual(len(planning.add_backward_plan(self.s, p, "2026-11-01")), len(planning.BACKWARD_PLAN))
        with self.assertRaises(ValueError):
            planning.backward_plan(None)

    def test_phd_plan_and_status(self):
        plan = planning.phd_plan("2027-01-31", 4)
        self.assertEqual(plan[0]["start"], "2027-01-31")
        self.assertEqual(plan[-1]["end"], "2031-01-31")
        self.assertEqual(planning.phd_plan("2027-01-31", 3)[-1]["end"], "2030-01-31")
        self.assertEqual(planning.add_months(__import__("datetime").date(2027, 1, 31), 1).isoformat(), "2027-02-28")
        for m in plan:
            self.s.insert("milestone", **m)
        st = planning.timeline_status(self.s, "2029-01-31")
        self.assertAlmostEqual(st["time"], 0.5, delta=0.01)
        self.assertEqual(st["work"], 0)
        self.assertGreater(len(st["late"]), 0)
        self.assertIsNone(planning.timeline_status(Store()))

    def test_budget_and_logs(self):
        program(self.s, fee=100, currency="USD")
        program(self.s, fee=50, currency="GBP", status="Submitted")
        program(self.s, fee=999, status="Withdrawn")
        self.s.insert("cost", label="Courier", amount=30, currency="EUR", paid=1)
        b = planning.budget(self.s, {"GBP": 1.3}, "USD")
        self.assertEqual(b["totals"], {"USD": 100, "GBP": 50, "EUR": 30})
        self.assertAlmostEqual(b["total_base"], 165)
        self.assertEqual(b["missing_rates"], ["EUR"])
        self.s.insert("log", day="2026-10-31", kind="Reading", minutes=30)
        self.s.insert("log", day="2026-11-01", kind="Writing", minutes=60)
        self.s.insert("log", day="2026-11-01", kind="Reading", minutes=15)
        self.s.insert("log", day="2026-10-29", kind="Coding", minutes=10)
        st = planning.writing_stats(self.s, TODAY, days=30)
        self.assertEqual((st["total"], st["streak"], st["by_kind"]["Reading"]), (115, 2, 45))


BIBTEX = r"""
@comment{ignored}
@string{jdev = "Journal of Development"}
@article{suri2016,
  author = {Suri, Tavneet and Jack, William},
  title = {The long-run {poverty} impacts of mobile money},
  journal = {Science},
  year = 2016,
  volume = {354},
  number = {6317},
  pages = {1288--1292},
  doi = {https://doi.org/10.1126/SCIENCE.aah5309},
  keywords = {mobile money, poverty}
}
@phdthesis{lee2020, author="Lee, Min-Ji", title="Caf{\'e} culture \& cities", school="Example University", year="2020"}
"""
RIS = """TY  - JOUR
AU  - Doe, Jane
AU  - Roe, Richard
TI  - A study of things
JO  - Journal of Things
PY  - 2021/05/01
VL  - 12
IS  - 3
SP  - 10
EP  - 20
DO  - 10.1000/XYZ123
KW  - things
KW  - stuff
ER  -

TY  - BOOK
TI  - No authors here
PB  - Example Press
PY  - 1999
ER  -
"""


class TestBibliography(unittest.TestCase):
    def test_bibtex(self):
        refs = bib.parse_bibtex(BIBTEX)
        self.assertEqual(len(refs), 2)
        a, b = refs
        self.assertEqual(a["title"], "The long-run poverty impacts of mobile money")
        self.assertEqual(a["authors"], "Suri, Tavneet; Jack, William")
        self.assertEqual((a["year"], a["pages"], a["doi"]), (2016, "1288-1292", "10.1126/science.aah5309"))
        self.assertEqual((b["rtype"], b["venue"], b["title"]), ("thesis", "Example University", "Cafe culture & cities"))

    def test_ris(self):
        refs = bib.parse_ris(RIS)
        self.assertEqual(len(refs), 2)
        self.assertEqual((refs[0]["year"], refs[0]["pages"], refs[0]["doi"]), (2021, "10-20", "10.1000/xyz123"))
        self.assertEqual(refs[0]["tags"], "things, stuff")
        self.assertEqual(refs[1]["rtype"], "book")
        self.assertEqual(len(bib.parse_references(RIS)), 2)
        with self.assertRaises(ValueError):
            bib.parse_references("just text")

    def test_roundtrips(self):
        for ref in bib.parse_bibtex(BIBTEX) + bib.parse_ris(RIS):
            back = bib.parse_bibtex(bib.to_bibtex(ref))[0]
            self.assertEqual(back["title"], ref["title"])
            self.assertEqual(back["authors"], ref["authors"])
            self.assertEqual(back["year"], ref["year"])
            again = bib.parse_ris(bib.to_ris(ref))[0]
            self.assertEqual((again["title"], again["year"]), (ref["title"], ref["year"]))

    def test_styles(self):
        r = bib.parse_bibtex(BIBTEX)[0]
        self.assertEqual(bib.format_reference(r, "APA"),
                         "Suri, T., & Jack, W. (2016). The long-run poverty impacts of mobile money. Science, "
                         "354(6317), 1288-1292. https://doi.org/10.1126/science.aah5309")
        self.assertEqual(bib.format_reference(r, "IEEE"),
                         'T. Suri and W. Jack, "The long-run poverty impacts of mobile money," Science, vol. 354, '
                         'no. 6317, pp. 1288-1292, 2016. doi: 10.1126/science.aah5309.')
        self.assertIn("Suri, T. and Jack, W. (2016) 'The long-run", bib.format_reference(r, "Harvard"))
        self.assertIn("Suri T, Jack W. The long-run", bib.format_reference(r, "Vancouver"))
        self.assertEqual(bib.in_text(r), "(Suri & Jack, 2016)")
        with self.assertRaises(ValueError):
            bib.format_reference(r, "Chicago")
        self.assertTrue(bib.bibliography([r, r], "IEEE").startswith("[1] "))

    def test_import_dedupes(self):
        s = Store()
        self.assertEqual(bib.import_references(s, BIBTEX), (2, 0))
        self.assertEqual(bib.import_references(s, BIBTEX), (0, 2))
        near = BIBTEX.replace("The long-run {poverty} impacts", "The long run poverty impacts")
        near = near.replace("doi = {https://doi.org/10.1126/SCIENCE.aah5309},", "")
        self.assertEqual(bib.import_references(s, near), (0, 2))
        self.assertEqual(bib.import_references(s, RIS), (2, 0))
        keys = [r["citekey"] for r in s.list("reference")]
        self.assertEqual(len(keys), len(set(keys)))

    def test_citation_checker(self):
        refs = bib.parse_bibtex(BIBTEX)
        text = ("Prior work (Suri & Jack, 2016; Nobody, 2011) shows this. Others (Smith et al., 2019) disagree, "
                "as seen in 2020 data (see Table 2).")
        self.assertEqual(bib.citations_in_text(text), [("Suri", 2016), ("Nobody", 2011), ("Smith", 2019)])
        res = bib.check_citations(text, refs)
        self.assertEqual(res["missing"], [("Nobody", 2011), ("Smith", 2019)])
        self.assertEqual([r["citekey"] for r in res["unused"]], ["lee2020"])


class TestTextLab(unittest.TestCase):
    def test_counts_and_readability(self):
        text = "The cat sat on the mat. It was happy.\n\nDogs bark loudly at night!"
        r = textlab.analyze(text)
        self.assertEqual((r["words"], r["sentences"], r["paragraphs"]), (14, 3, 2))
        self.assertGreater(r["flesch"], 80)
        self.assertLess(textlab.readability("Interdisciplinary epistemological considerations necessitate "
                                            "methodological reconceptualization.")["flesch"], 0)
        self.assertEqual(textlab.syllables("research"), 2)
        self.assertEqual(textlab.syllables("cat"), 1)
        self.assertIsNone(textlab.readability("")["flesch"])

    def test_issues(self):
        text = ("I have always been passionate about science. I am a team player. I like the the data. "
                "I study labor and modelling behaviour. I analyse colour. [Name of supervisor] will help {{university}}.")
        msgs = " | ".join(m for _, m in textlab.analyze(text, word_limit=10)["issues"])
        for needle in ("over the limit", 'Cliche: "passionate about"', "team player", "start with", "Doubled word",
                       "Mixed spelling", "[Name of supervisor]", "{{university}}"):
            self.assertIn(needle, msgs)

    def test_sections(self):
        missing = textlab.analyze("Background and aim of the method.", "Research Proposal")["section_missing"]
        self.assertIn("timeline", missing)
        self.assertNotIn("background", missing)

    def test_matching(self):
        sups = [{"name": "A", "interests": "mobile money, financial inclusion in rural households"},
                {"name": "B", "interests": "quantum field theory and string cosmology"},
                {"name": "C", "interests": None}]
        res = textlab.match_supervisors("financial inclusion through mobile money for rural households", sups)
        self.assertEqual(res[0]["supervisor"]["name"], "A")
        self.assertGreater(res[0]["score"], 30)
        self.assertEqual(res[1]["score"], 0)
        self.assertIn("mobile money", res[0]["shared"])


class TestWritingAndExports(unittest.TestCase):
    def setUp(self):
        self.s = Store()
        exports.load_sample(self.s, TODAY)

    def test_merge_context(self):
        sup = self.s.list("supervisor", "name='Alex Sample'")[0]
        ctx = writing.context(self.s, supervisor_id=sup["id"])
        self.assertEqual((ctx["surname"], ctx["title"], ctx["university"]), ("Sample", "Prof.", "Sample State University"))
        self.assertEqual(ctx["programme"], "PhD in Development Studies")
        subj, body = writing.EMAILS["First email to a supervisor"]
        out = writing.merge(body, ctx)
        self.assertIn("Dear Prof. Sample,", out)
        self.assertIn("{{year}}", out)                         # unknown fields stay visible
        self.assertIn("{{year}}", writing.unfilled(out))
        self.assertTrue(any(x.startswith("[Name one") for x in writing.unfilled(out)))
        self.assertEqual(writing.surname("Dr. Ana de Souza"), "Souza")

    def test_every_template_merges(self):
        ctx = writing.context(self.s, supervisor_id=self.s.list("supervisor")[0]["id"])
        for name, (subj, body) in writing.EMAILS.items():
            self.assertTrue(writing.merge(subj, ctx))
            self.assertIn("Dear", writing.merge(body, ctx), name)
        for kind in writing.DOCUMENTS:
            self.assertTrue(kind in ("CV", "Cover Letter") or textlab.SECTIONS.get(kind) is not None)

    def test_sample_data_is_consistent(self):
        a = planning.alerts(self.s, TODAY)
        self.assertTrue(a)
        self.assertEqual(len(planning.ranked_applications(self.s, TODAY)), 2)
        self.assertGreater(len(planning.agenda(self.s, TODAY)), 10)

    def test_ics(self):
        ics = exports.to_ics(planning.agenda(self.s, TODAY), "20261101T000000Z")
        self.assertTrue(ics.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertEqual(ics.count("BEGIN:VEVENT"), ics.count("END:VEVENT"))
        self.assertIn("DTSTART;VALUE=DATE:", ics)
        self.assertTrue(all(len(l.encode()) <= 75 for l in ics.split("\r\n")))
        long_title = {"day": "2026-12-01", "kind": "Task", "title": "x, y; " * 40, "source": "task", "id": 1}
        one = exports.to_ics([long_title], "20261101T000000Z")
        unfolded = one.replace("\r\n ", "")
        self.assertIn("x\\, y\\; x\\, y", unfolded)

    def test_csv_and_report(self):
        tmp = tempfile.mkdtemp()
        try:
            path = exports.export_csv(self.s, "letter", os.path.join(tmp, "l.csv"))
            with open(path, encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.reader(fh))
            self.assertEqual(rows[0][:2], ["Referee", "Application"])
            self.assertEqual(rows[1][0], "Jo Reference")
            self.assertTrue(exports.export_ics(self.s, os.path.join(tmp, "c.ics")))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        page = exports.html_report(self.s, TODAY)
        for needle in ("Sample State University", "Application report", "Alerts"):
            self.assertIn(needle, page)


if __name__ == "__main__":
    unittest.main()
