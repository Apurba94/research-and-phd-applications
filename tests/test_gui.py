import os
import shutil
import tempfile
import tkinter as tk
import unittest
import zipfile
from unittest import mock
from xml.dom import minidom

from phdapps import exports, planning
from phdapps.gui import app as gui_app
from phdapps.store import Store


class GuiCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.store = Store(os.path.join(self.dir, "t.sqlite3"))
        exports.load_sample(self.store)
        try:
            self.app = gui_app.App(self.store)
        except tk.TclError as exc:                         # no display available
            self.skipTest(str(exc))
        self.errors = []
        self.app.report_callback_exception = lambda e, v, t: self.errors.append(repr(v))
        self.app.update()

    def tearDown(self):
        self.app.store.close()
        self.app.destroy()
        shutil.rmtree(self.dir, ignore_errors=True)
        self.assertEqual(self.errors, [])

    def test_every_screen_opens_in_both_themes(self):
        for theme in ("Dark", "Light"):
            self.app.set_theme(theme)
            for cls in gui_app.VIEWS:
                self.app.navigate(cls.title)
                self.app.update()
            self.assertEqual(self.app.heading.cget("text"), gui_app.VIEWS[-1].title)
        self.assertEqual(self.store.get_setting("theme"), "Light")

    def test_entity_form_create_edit_delete(self):
        self.app.navigate("Funding")
        v = self.app.views["Funding"].view
        before = self.store.count("funding")
        v.new()
        v.form.inputs["name"].set("New Grant")
        v.form.inputs["deadline"].set("2030-01-15")
        v.form.inputs["amount"].set("1500.5")
        self.assertTrue(v.save())
        self.assertEqual(self.store.count("funding"), before + 1)
        rid = v.current
        self.assertEqual(self.store.get("funding", rid)["amount"], 1500.5)
        self.assertTrue(v.tree.exists(str(rid)))
        v.form.inputs["name"].set("Renamed Grant")
        self.assertTrue(v.form.dirty())
        self.assertTrue(v.commit())
        self.assertEqual(self.store.get("funding", rid)["name"], "Renamed Grant")
        with mock.patch("tkinter.messagebox.askyesno", return_value=True):
            v.delete()
        self.assertIsNone(self.store.get("funding", rid))

    def test_invalid_input_is_refused_and_kept(self):
        self.app.navigate("Funding")
        v = self.app.views["Funding"].view
        rows = self.store.list("funding")
        v.select(rows[0]["id"])
        v.form.inputs["deadline"].set("next week")
        with mock.patch("tkinter.messagebox.showerror") as err:
            self.app.navigate("Dashboard")                 # leaving with a bad date must not lose or corrupt it
        self.assertTrue(err.called)
        self.assertEqual(self.app.current, "Funding")
        self.assertEqual(self.store.get("funding", rows[0]["id"])["deadline"], rows[0]["deadline"])
        self.assertEqual(v.form.inputs["deadline"].get(), "next week")

    def test_reference_field_roundtrip(self):
        self.app.navigate("Tasks and log")
        v = self.app.views["Tasks and log"].tasks
        prog = self.store.list("program")[0]
        v.new()
        v.form.inputs["title"].set("Linked task")
        box, ids = v.form.ref_maps["program_id"]
        label = next(k for k, i in ids.items() if i == prog["id"])
        v.form.inputs["program_id"].set(label)
        self.assertTrue(v.save())
        self.assertEqual(self.store.get("task", v.current)["program_id"], prog["id"])

    def test_checklist_and_backward_plan(self):
        self.app.navigate("Applications")
        view = self.app.views["Applications"]
        pid = self.store.list("program", "status='Researching'")[0]["id"]
        view.view.select(pid)
        n = self.store.count("requirement", "program_id=?", (pid,))
        view.add_plan()
        self.assertEqual(self.store.count("requirement", "program_id=?", (pid,)), n + len(planning.BACKWARD_PLAN))
        view.new_item.set("Upload passport")
        view.add_item()
        iid = next(i for i in view.check.get_children() if view.check.item(i, "values")[1] == "Upload passport")
        view.check.selection_set(iid)
        view.toggle()
        self.assertEqual(self.store.get("requirement", int(iid))["done"], 1)
        self.assertIn("ready", view.score.cget("text"))

    def test_documents_save_history_analysis(self):
        self.app.navigate("Documents")
        view = self.app.views["Documents"]
        doc = view.create("My proposal", "Research Proposal", "100")
        self.assertIn("Methodology", view.text.get("1.0", "end"))
        view.text.delete("1.0", "end")
        view.text.insert("1.0", "I have always been passionate about science.")
        view.analyse()
        self.assertIn("Cliche", view.report.get("1.0", "end"))
        self.app.navigate("Dashboard")                     # leaving saves the editor
        self.assertIn("passionate", self.store.get("document", doc)["body"])
        self.assertEqual(len(self.store.versions(doc)), 1)
        path = os.path.join(self.dir, "out.docx")
        exports.export_document("Line one & more\nLine <two>", path)
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode()
            self.assertIn("[Content_Types].xml", z.namelist())
        self.assertIn("Line one &amp; more", xml)
        minidom.parseString(xml)

    def test_first_record_opens_and_details_save(self):
        self.app.navigate("Funding")
        v = self.app.views["Funding"].view
        self.assertEqual(v.current, self.store.list("funding")[0]["id"])
        self.assertTrue(v.form.inputs["name"].get())
        self.assertFalse(v.form.dirty())
        self.app.navigate("Documents")
        view = self.app.views["Documents"]
        self.assertEqual(view.current, self.store.list("document")[0]["id"])
        self.assertTrue(view.text.get("1.0", "end").strip())

    def test_document_details_link_counts_for_readiness(self):
        self.app.navigate("Documents")
        view = self.app.views["Documents"]
        doc = view.create("Tailored SOP", "Statement of Purpose")
        prog = self.store.list("program", "status='Researching'")[0]["id"]
        self.store.update("document", doc, program_id=prog)
        before = planning.readiness(self.store, prog)
        self.assertNotIn("Document: Statement of Purpose", before["missing"])

    def test_email_merge_and_logging(self):
        sup = self.store.list("supervisor", "name='Robin Example'")[0]
        self.app.navigate("Supervisors")
        view = self.app.views["Supervisors"]
        view.view.select(sup["id"])
        view.draft()
        self.assertEqual(self.app.current, "Emails")
        mail = self.app.views["Emails"]
        self.assertIn("Dear Prof. Example,", mail.body.get("1.0", "end"))
        self.assertIn("Fill in before sending", mail.warn.cget("text"))
        before = self.store.count("message")
        mail.log_sent()
        self.assertEqual(self.store.count("message"), before + 1)
        self.assertEqual(self.store.get("supervisor", sup["id"])["status"], "Contacted")

    def test_library_citation_and_import(self):
        self.app.navigate("Library")
        view = self.app.views["Library"]
        rid = self.store.list("reference")[0]["id"]
        view.view.select(rid)
        self.assertIn("Suri, T., & Jack, W. (2016)", view.cite.get("1.0", "end"))
        view._import("@article{x, title={Another paper}, author={Ada Lovelace}, year=2020, journal={J}}")
        self.assertEqual(self.store.count("reference"), 2)
        with mock.patch("tkinter.messagebox.showerror") as err:
            view._import("nonsense")
        self.assertTrue(err.called)

    def test_links_calendar_timeline_budget(self):
        pid = self.store.list("program")[0]["id"]
        self.app.open_record("program", pid)
        self.assertEqual(self.app.views["Applications"].view.current, pid)
        letter = self.store.list("letter")[0]["id"]
        self.app.open_record("letter", letter)
        self.assertEqual(self.app.current, "Referees")
        self.assertEqual(self.app.views["Referees"].letters.current, letter)
        self.app.navigate("Calendar")
        cal = self.app.views["Calendar"]
        self.app.update()
        for _ in range(3):
            cal.shift(1)
        cal.go_today()
        self.app.navigate("PhD timeline")
        self.app.update()
        self.assertIn("% of the time used", self.app.views["PhD timeline"].summary.cget("text"))
        self.app.navigate("Budget")
        b = self.app.views["Budget"]
        b.rates.set("GBP=1.5")
        b.apply()
        self.assertIn("Total: 265.00 USD", b.summary.cget("text"))      # 80 GBP x 1.5 + 105 + 40 USD
        self.assertEqual(self.store.get_setting("exchange_rates"), "GBP=1.5")

    def test_dashboard_is_clear_with_no_data(self):
        self.app.store.close()
        self.app.destroy()
        self.store = Store(os.path.join(self.dir, "empty.sqlite3"))
        self.app = gui_app.App(self.store)
        self.app.report_callback_exception = lambda e, v, t: self.errors.append(repr(v))
        for cls in gui_app.VIEWS:
            self.app.navigate(cls.title)
            self.app.update()

    def test_quit_saves_open_editor(self):
        self.app.navigate("Documents")
        view = self.app.views["Documents"]
        doc = view.create("Unsaved", "Other")
        view.text.insert("1.0", "typed but never saved")
        path = self.store.path
        self.app.quit_app()
        s = Store(path)
        self.assertEqual(s.get("document", doc)["body"].strip(), "typed but never saved")
        self.store = s
        self.app = gui_app.App(s)                          # for tearDown
        self.app.report_callback_exception = lambda e, v, t: None


if __name__ == "__main__":
    unittest.main()
