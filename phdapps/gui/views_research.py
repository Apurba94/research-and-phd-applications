"""Screens for research work: documents, library, calendar, PhD timeline, tasks, budget, profile and data."""
import calendar
import datetime
import os
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, simpledialog, ttk

from .. import bibliography as bib
from .. import exports, planning, textlab, writing
from ..schema import PROFILE_FIELDS
from ..store import ValidationError, parse_date, today
from .widgets import PALETTES, EntityView, Form, ScrollFrame, make_text


class Documents(ttk.Frame):
    title = "Documents"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.current = None
        pane = ttk.PanedWindow(self, orient="horizontal")
        pane.pack(fill="both", expand=True)
        left = ttk.Frame(pane)
        mid = ttk.Frame(pane)
        right = ttk.Frame(pane, style="Panel.TFrame", padding=10)
        pane.add(left, weight=2)
        pane.add(mid, weight=5)
        pane.add(right, weight=2)

        def split(_e=None):
            w = pane.winfo_width()
            pane.sashpos(0, int(w * 0.19))
            pane.sashpos(1, int(w * 0.74))
        pane.bind("<Map>", lambda e: pane.after_idle(split))
        row = ttk.Frame(left)
        row.pack(fill="x", pady=(0, 6))
        ttk.Button(row, text="New", style="Accent.TButton", command=self.new).pack(side="left")
        ttk.Button(row, text="Delete", command=self.delete).pack(side="left", padx=4)
        self.tree = ttk.Treeview(left, columns=("title", "kind"), show="headings", selectmode="browse")
        self.tree.heading("title", text="Title")
        self.tree.heading("kind", text="Kind")
        self.tree.column("title", width=int(150 * app.scale))
        self.tree.column("kind", width=int(100 * app.scale))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._selected)
        self.heading = ttk.Label(mid, text="Select or create a document", style="Muted.TLabel")
        self.heading.pack(anchor="w")
        tool = ttk.Frame(mid)
        tool.pack(fill="x", pady=(2, 6))
        ttk.Button(tool, text="Save", style="Accent.TButton", command=self.save).pack(side="left")
        for text, cmd in (("Details", self.details), ("Fill fields", self.fill_fields),
                          ("Check citations", self.citations), ("History", self.history), ("Export", self.export)):
            ttk.Button(tool, text=text, command=cmd).pack(side="left", padx=(4, 0))
        frame, self.text = make_text(mid, app.colors, height=20)
        frame.pack(fill="both", expand=True)
        self.text.bind("<KeyRelease>", self._typed)
        self.text.bind("<Control-s>", lambda e: (self.save(), "break")[1])
        self._job = None
        ttk.Label(right, text="Writing check", style="Head.TLabel").pack(anchor="w")
        self.counts = ttk.Label(right, text="", style="Panel.TLabel", justify="left")
        self.counts.pack(anchor="w", pady=6)
        frame, self.report = make_text(right, app.colors, height=20)
        frame.pack(fill="both", expand=True)
        for tag, col in (("danger", "danger"), ("warning", "warning"), ("info", "info")):
            self.report.tag_configure(tag, foreground=app.colors[col], spacing3=6)
        self.report.configure(state="disabled")

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for d in self.app.store.list("document"):
            self.tree.insert("", "end", iid=str(d["id"]), values=(d["title"], d["kind"]))
        if self.current and self.tree.exists(str(self.current)):
            self.tree.selection_set(str(self.current))
        elif self.current is None and self.tree.get_children():
            first = self.tree.get_children()[0]
            self.tree.selection_set(first)
            self.open(int(first))

    def commit(self):
        return self.save(quiet=True)

    def details(self):
        """Edit title, kind, word limit and the application a document belongs to."""
        if self.current is None:
            return
        self.save(quiet=True)
        win = tk.Toplevel(self)
        win.title("Document details")
        win.geometry("%dx%d" % (420 * self.app.scale, 360 * self.app.scale))
        win.transient(self.winfo_toplevel())
        win.configure(bg=self.app.colors["panel"])
        form = Form(win, self.app, "document", skip=("body", "updated"))
        form.load(self.app.store.get("document", self.current))

        def save():
            try:
                self.app.store.update("document", self.current, **form.read())
            except ValidationError as exc:
                messagebox.showerror("Check this entry", str(exc), parent=win)
                return
            win.destroy()
            self.refresh()
            self.open(self.current)
        ttk.Button(win, text="Save", style="Accent.TButton", command=save).pack(side="bottom", pady=8)
        form.pack(fill="both", expand=True)

    def save(self, quiet=False):
        if self.current is None:
            return True
        if self.app.store.get("document", self.current) is None:
            self.current = None
            return True
        changed = self.app.store.save_document(self.current, self.text.get("1.0", "end-1c"))
        if changed and not quiet:
            self.app.status("Saved. The previous text is kept in History.")
        return True

    def _selected(self, _e=None):
        sel = self.tree.selection()
        if not sel or int(sel[0]) == self.current:
            return
        self.save(quiet=True)
        self.open(int(sel[0]))

    def open(self, doc_id):
        d = self.app.store.get("document", doc_id)
        self.current = doc_id
        self.heading.configure(text="%s  (%s)" % (d["title"], d["kind"]))
        self.text.delete("1.0", "end")
        self.text.insert("1.0", d["body"] or "")
        self.text.edit_reset()
        self.analyse()

    def _typed(self, _e=None):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(500, self.analyse)

    def analyse(self):
        self._job = None
        d = self.app.store.get("document", self.current) if self.current else None
        text = self.text.get("1.0", "end-1c")
        r = textlab.analyze(text, d["kind"] if d else None, d["word_limit"] if d else None)
        limit = " / %d" % d["word_limit"] if d and d["word_limit"] else ""
        prose = r["words"] >= 30 and not (d and d["kind"] == "CV")        # the formulas mean nothing on lists
        ease, grade = (r["flesch"], r["grade"]) if prose else (None, None)
        self.counts.configure(text="Words: %d%s\nSentences: %d\nReading ease: %s\nGrade level: %s" % (
            r["words"], limit, r["sentences"], ease if ease is not None else "-", grade if grade is not None else "-"))
        self.report.configure(state="normal")
        self.report.delete("1.0", "end")
        for level, msg in sorted(r["issues"], key=lambda x: ("danger", "warning", "info").index(x[0])):
            self.report.insert("end", msg + "\n", level)
        if not r["issues"] and text.strip():
            self.report.insert("end", "No issues found.\n", "info")
        self.report.configure(state="disabled")

    def new(self):
        from ..schema import DOC_KINDS
        win = tk.Toplevel(self)
        win.title("New document")
        win.transient(self.winfo_toplevel())
        win.configure(bg=self.app.colors["panel"])
        f = ttk.Frame(win, style="Panel.TFrame", padding=14)
        f.pack()
        title, kind, limit = tk.StringVar(), tk.StringVar(value=DOC_KINDS[0]), tk.StringVar()
        ttk.Label(f, text="Title", style="Panel.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Entry(f, textvariable=title, width=36).grid(row=1, column=0, pady=(0, 8))
        ttk.Label(f, text="Kind", style="Panel.TLabel").grid(row=2, column=0, sticky="w")
        ttk.Combobox(f, textvariable=kind, values=DOC_KINDS, state="readonly").grid(row=3, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(f, text="Word limit (optional)", style="Panel.TLabel").grid(row=4, column=0, sticky="w")
        ttk.Entry(f, textvariable=limit).grid(row=5, column=0, sticky="ew", pady=(0, 10))

        def create():
            try:
                self.create(title.get() or kind.get(), kind.get(), limit.get())
            except ValidationError as exc:
                messagebox.showerror("Check this entry", str(exc), parent=win)
                return
            win.destroy()
        ttk.Button(f, text="Create from template", style="Accent.TButton", command=create).grid(row=6, column=0, sticky="ew")

    def create(self, title, kind, limit=""):
        self.save(quiet=True)
        body = writing.DOCUMENTS.get(kind, "")
        doc = self.app.store.insert("document", title=title, kind=kind, word_limit=limit or None, body=body, updated=today())
        self.refresh()
        self.tree.selection_set(str(doc))
        self.open(doc)
        return doc

    def delete(self):
        if self.current and messagebox.askyesno("Delete", "Delete this document and its history?\nThis cannot be undone.",
                                                parent=self):
            self.app.store.delete("document", self.current)
            self.current = None
            self.text.delete("1.0", "end")
            self.heading.configure(text="Select or create a document")
            self.refresh()

    def export(self):
        if self.current is None:
            return
        d = self.app.store.get("document", self.current)
        path = filedialog.asksaveasfilename(parent=self, initialfile=d["title"], defaultextension=".docx",
                                            filetypes=[("Word document", "*.docx"), ("Text", "*.txt")])
        if path:
            self.save(quiet=True)
            exports.export_document(self.text.get("1.0", "end-1c"), path)
            self.app.status("Exported to " + path)

    def history(self):
        if self.current is None:
            return
        self.save(quiet=True)
        win = tk.Toplevel(self)
        win.title("Version history")
        win.geometry("720x460")
        win.transient(self.winfo_toplevel())
        win.configure(bg=self.app.colors["bg"])
        tree = ttk.Treeview(win, columns=("when", "words"), show="headings", height=7)
        tree.heading("when", text="Saved")
        tree.heading("words", text="Words")
        tree.pack(fill="x", padx=8, pady=8)
        frame, text = make_text(win, self.app.colors, height=12)
        frame.pack(fill="both", expand=True, padx=8)
        versions = {str(v["id"]): v for v in self.app.store.versions(self.current)}
        for iid, v in versions.items():
            tree.insert("", "end", iid=iid, values=(v["saved_at"].replace("T", " "), len(textlab.words(v["body"] or ""))))

        def show(_e=None):
            sel = tree.selection()
            if sel:
                text.delete("1.0", "end")
                text.insert("1.0", versions[sel[0]]["body"] or "")

        def restore():
            sel = tree.selection()
            if sel:
                self.app.store.restore_version(versions[sel[0]]["id"])
                self.open(self.current)
                win.destroy()
                self.app.status("Version restored. The text you replaced is in History.")
        tree.bind("<<TreeviewSelect>>", show)
        ttk.Button(win, text="Restore this version", style="Accent.TButton", command=restore).pack(pady=8)

    def fill_fields(self):
        if self.current is None:
            return
        d = self.app.store.get("document", self.current)
        ctx = writing.context(self.app.store, program_id=d["program_id"])
        body = writing.merge(self.text.get("1.0", "end-1c"), ctx)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", body)
        self.analyse()
        self.app.status("Profile and application details filled in")

    def citations(self):
        res = bib.check_citations(self.text.get("1.0", "end-1c"), self.app.store.list("reference"))
        lines = ["Citations found: %d" % len(res["cited"])]
        lines += ["Not in your library: " + ", ".join("%s %d" % c for c in res["missing"])] if res["missing"] else \
            ["All citations are in your library."]
        lines.append("Library items not cited here: %d" % len(res["unused"]))
        messagebox.showinfo("Citation check", "\n".join(lines), parent=self)


class Library(ttk.Frame):
    title = "Library"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.view = EntityView(self, app, "reference", tabs=self._tabs, on_select=self._show,
                               buttons=[("Import", self.import_file), ("Paste", self.paste), ("Export", self.export_all)])
        self.view.pack(fill="both", expand=True)
        self.commit = self.view.commit

    def _tabs(self, nb, view):
        p = ttk.Frame(nb, style="Panel.TFrame", padding=10)
        nb.add(p, text="Citation")
        self.style_var = tk.StringVar(value=bib.STYLES[0])
        box = ttk.Combobox(p, textvariable=self.style_var, values=bib.STYLES, state="readonly", width=12)
        box.pack(anchor="w")
        box.bind("<<ComboboxSelected>>", lambda e: self._show(self._row()))
        frame, self.cite = make_text(p, self.app.colors, height=9)
        frame.pack(fill="both", expand=True, pady=8)
        row = ttk.Frame(p, style="Panel.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="Copy", command=self.copy).pack(side="left")
        ttk.Button(row, text="Open DOI", command=self.open_doi).pack(side="left", padx=4)
        return None

    def _row(self):
        return self.app.store.get("reference", self.view.current) if self.view.current else None

    def _show(self, row):
        self.cite.delete("1.0", "end")
        if row:
            self.cite.insert("1.0", "%s\n\nIn text: %s\n\nBibTeX:\n%s" % (
                bib.format_reference(row, self.style_var.get()), bib.in_text(row), bib.to_bibtex(row)))

    def copy(self):
        row = self._row()
        if row:
            self.clipboard_clear()
            self.clipboard_append(bib.format_reference(row, self.style_var.get()))
            self.app.status("Reference copied")

    def open_doi(self):
        row = self._row()
        target = "https://doi.org/" + row["doi"] if row and row["doi"] else (row or {}).get("url")
        if target:
            webbrowser.open(target)

    def _import(self, text):
        try:
            added, skipped = bib.import_references(self.app.store, text)
        except (ValueError, ValidationError) as exc:
            messagebox.showerror("Import", str(exc), parent=self)
            return
        self.view.refresh()
        self.app.status("Imported %d, skipped %d duplicate(s)" % (added, skipped))

    def import_file(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("References", "*.bib *.ris *.txt"), ("All files", "*.*")])
        if path:
            with open(path, encoding="utf-8", errors="replace") as fh:
                self._import(fh.read())

    def paste(self):
        win = tk.Toplevel(self)
        win.title("Paste BibTeX or RIS")
        win.geometry("600x380")
        win.transient(self.winfo_toplevel())
        win.configure(bg=self.app.colors["bg"])
        frame, text = make_text(win, self.app.colors, mono=True)
        frame.pack(fill="both", expand=True, padx=8, pady=8)

        def run():
            self._import(text.get("1.0", "end-1c"))
            win.destroy()
        ttk.Button(win, text="Import", style="Accent.TButton", command=run).pack(pady=(0, 8))

    def export_all(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".bib", initialfile="library.bib",
                                            filetypes=[("BibTeX", "*.bib"), ("RIS", "*.ris"), ("Formatted text", "*.txt")])
        if not path:
            return
        refs = self.app.store.list("reference")
        if path.lower().endswith(".ris"):
            text = "\n\n".join(bib.to_ris(r) for r in refs)
        elif path.lower().endswith(".txt"):
            text = bib.bibliography(refs, self.style_var.get())
        else:
            text = "\n\n".join(bib.to_bibtex(r) for r in refs)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        self.app.status("Exported %d references" % len(refs))

    def refresh(self):
        self.view.refresh()


class Calendar(ttk.Frame):
    title = "Calendar"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        d = datetime.date.today()
        self.year, self.month = d.year, d.month
        self.selected = None
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 6))
        ttk.Button(top, text="<", width=3, command=lambda: self.shift(-1)).pack(side="left")
        self.label = ttk.Label(top, text="", font=("Segoe UI", 13, "bold"), width=18, anchor="center")
        self.label.pack(side="left")
        ttk.Button(top, text=">", width=3, command=lambda: self.shift(1)).pack(side="left")
        ttk.Button(top, text="Today", command=self.go_today).pack(side="left", padx=8)
        ttk.Button(top, text="Export .ics", command=self.export).pack(side="right")
        self.canvas = tk.Canvas(self, bg=app.colors["panel"], highlightthickness=0, height=int(400 * app.scale))
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<Button-1>", self.click)
        self.list = ttk.Treeview(self, columns=("day", "kind", "title"), show="headings", height=6)
        for c, t, w in (("day", "Date", 90), ("kind", "Type", 100), ("title", "Item", 640)):
            self.list.heading(c, text=t)
            self.list.column(c, width=int(w * app.scale), stretch=c == "title")
        self.list.pack(fill="x", pady=(6, 0))
        self.items = {}
        self.list.bind("<Double-1>", self.open_item)

    def shift(self, n):
        m = self.year * 12 + self.month - 1 + n
        self.year, self.month = m // 12, m % 12 + 1
        self.selected = None
        self.refresh()

    def go_today(self):
        d = datetime.date.today()
        self.year, self.month, self.selected = d.year, d.month, d
        self.refresh()

    def refresh(self):
        self.label.configure(text="%s %d" % (calendar.month_name[self.month], self.year))
        self.by_day = {}
        for i in planning.agenda(self.app.store):
            self.by_day.setdefault(i["day"], []).append(i)
        self.draw()
        self.show_list()

    def draw(self):
        c, col = self.canvas, self.app.colors
        c.delete("all")
        w, h = max(c.winfo_width(), 300), max(c.winfo_height(), 200)
        weeks = planning.month_grid(self.year, self.month)
        s = self.app.scale
        cw, head = w / 7.0, 24 * s
        ch = (h - head) / len(weeks)
        self.cell = (cw, ch, head, weeks)
        for i, name in enumerate(calendar.day_abbr):
            c.create_text(i * cw + 8, 12, text=name, anchor="w", fill=col["muted"], font=("Segoe UI", 9, "bold"))
        now = datetime.date.today()
        urg = {"overdue": col["danger"], "urgent": col["danger"], "soon": col["warning"], "later": col["accent"]}
        for r, week in enumerate(weeks):
            for k, d in enumerate(week):
                x, y = k * cw, head + r * ch
                fill = col["sel"] if d and d == self.selected else col["panel"]
                c.create_rectangle(x, y, x + cw, y + ch, fill=fill, outline=col["line"])
                if not d:
                    continue
                c.create_text(x + 6, y + 10 * s, text=str(d.day), anchor="w",
                              fill=col["accent"] if d == now else col["ink"],
                              font=("Segoe UI", 10, "bold" if d == now else "normal"))
                entries = self.by_day.get(d.isoformat(), [])
                max_lines = max(0, int((ch - 22 * s) // (15 * s)))
                for n, e in enumerate(entries[:max_lines]):
                    more = len(entries) > max_lines and n == max_lines - 1
                    text = "+%d more" % (len(entries) - n) if more else e["title"]
                    limit = max(4, int(cw / (7 * s)))
                    c.create_text(x + 6, y + (28 + n * 15) * s, text=text[:limit], anchor="w", font=("Segoe UI", 8),
                                  fill=col["muted"] if more else urg.get(e["urgency"], col["ink"]))

    def click(self, event):
        cw, ch, head, weeks = self.cell
        r, k = int((event.y - head) // ch), int(event.x // cw)
        if 0 <= r < len(weeks) and 0 <= k < 7 and weeks[r][k]:
            self.selected = weeks[r][k]
            self.draw()
            self.show_list()

    def show_list(self):
        self.list.delete(*self.list.get_children())
        self.items = {}
        prefix = "%04d-%02d" % (self.year, self.month)
        for day, entries in sorted(self.by_day.items()):
            if (self.selected and day != self.selected.isoformat()) or not day.startswith(prefix):
                continue
            for e in entries:
                iid = self.list.insert("", "end", values=(e["day"], e["kind"], e["title"]))
                self.items[iid] = e

    def open_item(self, _e=None):
        sel = self.list.selection()
        if sel:
            self.app.open_record(self.items[sel[0]]["source"], self.items[sel[0]]["id"])

    def export(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".ics", initialfile="application-deadlines.ics",
                                            filetypes=[("Calendar", "*.ics")])
        if path:
            exports.export_ics(self.app.store, path)
            self.app.status("Calendar exported")


class Timeline(ttk.Frame):
    title = "PhD timeline"
    COLORS = {"Coursework": "#59a14f", "Literature": "#4e79a7", "Proposal": "#f28e2b", "Ethics": "#e15759",
              "Data": "#76b7b2", "Analysis": "#edc948", "Publication": "#b07aa1", "Teaching": "#9c755f",
              "Thesis": "#2f5fd0", "Viva": "#d37295", "Other": "#8a8f98"}

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 6))
        ttk.Button(top, text="Generate a PhD plan", style="Accent.TButton", command=self.generate).pack(side="left")
        self.summary = ttk.Label(top, text="", style="Muted.TLabel")
        self.summary.pack(side="left", padx=10)
        pane = ttk.PanedWindow(self, orient="vertical")
        pane.pack(fill="both", expand=True)
        holder = ttk.Frame(pane)
        self.canvas = tk.Canvas(holder, bg=app.colors["panel"], highlightthickness=0, height=int(210 * app.scale))
        sb = ttk.Scrollbar(holder, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.view = EntityView(pane, app, "milestone", on_select=lambda r: self.draw())
        pane.add(holder, weight=3)
        pane.add(self.view, weight=2)
        self.commit = self.view.commit

    def generate(self):
        start = simpledialog.askstring("PhD plan", "Start date (YYYY-MM-DD):", parent=self,
                                       initialvalue=today())
        if not start:
            return
        if parse_date(start) is None:
            messagebox.showerror("PhD plan", "Use a date such as 2027-09-01", parent=self)
            return
        years = simpledialog.askinteger("PhD plan", "Length in years:", parent=self, initialvalue=4, minvalue=2, maxvalue=8)
        if not years:
            return
        if self.app.store.count("milestone") and not messagebox.askyesno(
                "PhD plan", "Add these milestones to your existing timeline?", parent=self):
            return
        for m in planning.phd_plan(start, years):
            self.app.store.insert("milestone", **m)
        self.refresh()

    def refresh(self):
        self.view.refresh()
        self.draw()

    def draw(self):
        c, col = self.canvas, self.app.colors
        c.delete("all")
        ms = self.app.store.list("milestone")
        st = planning.timeline_status(self.app.store)
        if not ms:
            self.summary.configure(text="")
            c.create_text(20, 30, anchor="w", fill=col["muted"], text="No milestones yet. Generate a plan or add your own below.")
            return
        late = len(st["late"])
        self.summary.configure(text="%d%% of the time used, %d%% of the work done%s" % (
            100 * st["time"], 100 * st["work"], ", %d milestone(s) late" % late if late else ""))
        start, end = parse_date(st["start"]), parse_date(st["end"])
        width = max(c.winfo_width(), 500)
        s = self.app.scale
        label_w, row_h, top = 250 * s, 24 * s, 26 * s
        span = max(1, (end - start).days)

        def px(d):
            return label_w + (d - start).days / span * (width - label_w - 20)
        for y in range(start.year, end.year + 2):
            d = datetime.date(y, 1, 1)
            if start <= d <= end:
                c.create_line(px(d), 18 * s, px(d), top + row_h * len(ms), fill=col["line"])
                c.create_text(px(d) + 3, 10 * s, text=str(y), anchor="w", fill=col["muted"], font=("Segoe UI", 9))
        now = datetime.date.today()
        if start <= now <= end:
            c.create_line(px(now), 18 * s, px(now), top + row_h * len(ms), fill=col["danger"], dash=(4, 3))
        for i, m in enumerate(ms):
            y = top + i * row_h
            a, b = parse_date(m["start"]), parse_date(m["end"])
            c.create_text(8, y + 12 * s, text=m["title"][:36], anchor="w", fill=col["ink"], font=("Segoe UI", 9))
            colour = self.COLORS.get(m["category"], col["accent"])
            x0, x1 = px(a), max(px(b), px(a) + 3)
            c.create_rectangle(x0, y + 5 * s, x1, y + 19 * s, fill=col["track"], outline="")
            c.create_rectangle(x0, y + 5 * s, x0 + (x1 - x0) * (m["progress"] or 0) / 100.0, y + 19 * s, fill=colour, outline="")
            c.create_rectangle(x0, y + 5 * s, x1, y + 19 * s, outline=colour)
        c.configure(scrollregion=(0, 0, width, top + row_h * len(ms) + 8))


class Tasks(ttk.Frame):
    title = "Tasks and log"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        self.tasks = EntityView(nb, app, "task")
        holder = ttk.Frame(nb)
        self.log = EntityView(holder, app, "log", on_select=lambda r: self.stats())
        self.summary = ttk.Label(holder, text="", style="Muted.TLabel")
        self.summary.pack(anchor="w", pady=(0, 6))
        self.log.pack(fill="both", expand=True)
        nb.add(self.tasks, text="Tasks")
        nb.add(holder, text="Research log")

    def stats(self):
        st = planning.writing_stats(self.app.store)
        parts = ", ".join("%s %.1f h" % (k, v / 60.0) for k, v in sorted(st["by_kind"].items()))
        self.summary.configure(text="Last 30 days: %.1f hours%s. Current streak: %d day(s)." % (
            st["total"] / 60.0, " (%s)" % parts if parts else "", st["streak"]))

    def refresh(self):
        self.tasks.refresh()
        self.log.refresh()
        self.stats()

    def commit(self):
        return self.tasks.commit() and self.log.commit()


class Budget(ttk.Frame):
    title = "Budget"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        top = ttk.Frame(self, style="Panel.TFrame", padding=10)
        top.pack(fill="x", pady=(0, 8))
        self.summary = ttk.Label(top, text="", style="Panel.TLabel", justify="left")
        self.summary.pack(side="left")
        rate = ttk.Frame(top, style="Panel.TFrame")
        rate.pack(side="right")
        ttk.Label(rate, text="Your exchange rates, e.g. GBP=1.3, EUR=1.1", style="PanelMuted.TLabel").pack(anchor="w")
        self.rates = tk.StringVar()
        entry = ttk.Entry(rate, textvariable=self.rates, width=32)
        entry.pack(side="left")
        entry.bind("<Return>", lambda e: self.apply())
        ttk.Button(rate, text="Apply", command=self.apply).pack(side="left", padx=(4, 0))
        self.view = EntityView(self, app, "cost", on_select=lambda r: self.calc())
        self.view.pack(fill="both", expand=True)
        self.commit = self.view.commit

    def apply(self):
        self.app.store.set_setting("exchange_rates", self.rates.get())
        self.calc()

    def _parse(self):
        out = {}
        for part in self.rates.get().split(","):
            k, sep, v = part.partition("=")
            try:
                if sep:
                    out[k.strip().upper()] = float(v)
            except ValueError:
                self.app.status("Could not read the rate %r" % part.strip())
        return out

    def calc(self):
        b = planning.budget(self.app.store, self._parse())
        lines = ["Total: %.2f %s   Paid: %.2f %s" % (b["total_base"], b["base"], b["paid_base"], b["base"]),
                 "By currency: " + (", ".join("%.2f %s" % (v, k) for k, v in b["totals"].items()) or "none")]
        if b["missing_rates"]:
            lines.append("Not included, no rate given: " + ", ".join(b["missing_rates"]))
        self.summary.configure(text="\n".join(lines))

    def refresh(self):
        self.rates.set(self.app.store.get_setting("exchange_rates"))
        self.view.refresh()
        self.calc()


class Profile(ttk.Frame):
    title = "Profile and data"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        me = ttk.Frame(nb)
        self.tests = EntityView(nb, app, "test")
        data = ttk.Frame(nb, padding=14)
        nb.add(me, text="My profile")
        nb.add(self.tests, text="Test scores")
        nb.add(data, text="Data and backup")
        scroll = ScrollFrame(me, "Panel.TFrame")
        scroll.pack(fill="both", expand=True)
        body = scroll.body
        body.columnconfigure(0, weight=1)
        self.vars = {}
        r = 0
        for key, label in PROFILE_FIELDS:
            ttk.Label(body, text=label, style="PanelMuted.TLabel").grid(row=r, column=0, sticky="w", padx=14, pady=(8, 0))
            var = tk.StringVar()
            ttk.Entry(body, textvariable=var).grid(row=r + 1, column=0, sticky="ew", padx=14)
            self.vars[key] = var
            r += 2
        ttk.Button(body, text="Save profile", style="Accent.TButton", command=self.save).grid(row=r, column=0, sticky="w", padx=14, pady=12)
        ttk.Label(data, text="Your data stays on this computer:", style="Muted.TLabel").pack(anchor="w")
        ttk.Label(data, text=app.store.path).pack(anchor="w", pady=(0, 12))
        for text, cmd in (("Back up to a file", self.backup), ("Restore from a backup", self.restore),
                          ("Export a printable report", self.report), ("Load sample data", self.sample)):
            ttk.Button(data, text=text, command=cmd, width=28).pack(anchor="w", pady=3)
        ttk.Label(data, text="Appearance", style="Muted.TLabel").pack(anchor="w", pady=(14, 2))
        self.theme = tk.StringVar(value=app.theme)
        box = ttk.Combobox(data, textvariable=self.theme, values=list(PALETTES), state="readonly", width=12)
        box.pack(anchor="w")
        box.bind("<<ComboboxSelected>>", lambda e: self.app.set_theme(self.theme.get()))

    def refresh(self):
        for key, var in self.vars.items():
            var.set(self.app.store.get_setting(key))
        self.tests.refresh()

    def save(self):
        for key, var in self.vars.items():
            self.app.store.set_setting(key, var.get().strip())
        self.app.status("Profile saved")

    def commit(self):
        for key, var in self.vars.items():
            if var.get().strip() != self.app.store.get_setting(key):
                self.app.store.set_setting(key, var.get().strip())
        return self.tests.commit()

    def backup(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json",
                                            initialfile="phd-applications-backup-%s.json" % today(),
                                            filetypes=[("Backup", "*.json")])
        if path:
            self.app.commit_all()
            self.app.store.backup(path)
            self.app.status("Backup written")

    def restore(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Backup", "*.json")])
        if not path or not messagebox.askyesno("Restore", "Replace ALL current data with this backup?\n"
                                               "This cannot be undone. Back up first if unsure.", parent=self):
            return
        try:
            self.app.store.restore(path)
        except (ValidationError, ValueError, KeyError, OSError) as exc:
            messagebox.showerror("Restore failed", str(exc), parent=self)
            return
        self.app.reset_selection()
        self.app.status("Backup restored")
        self.refresh()

    def report(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".html", initialfile="application-report.html",
                                            filetypes=[("Web page", "*.html")])
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(exports.html_report(self.app.store))
            webbrowser.open("file:///" + os.path.abspath(path).replace("\\", "/"))

    def sample(self):
        if messagebox.askyesno("Sample data", "Add fictional sample records so you can explore every screen?\n"
                               "They mix with your own data, so do this before entering real data.", parent=self):
            exports.load_sample(self.app.store)
            self.app.status("Sample data added")
            self.refresh()
