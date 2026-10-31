"""Screens for the application process: dashboard, applications, supervisors, funding, referees, emails."""
import datetime
import tkinter as tk
import urllib.parse
import webbrowser
from tkinter import messagebox, ttk

from .. import planning, textlab, writing
from ..store import ValidationError, today
from .widgets import EntityView, ScrollFrame, Tile, bar, make_text, short


def _clear(w):
    for c in w.winfo_children():
        c.destroy()


class Dashboard(ttk.Frame):
    title = "Dashboard"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.scroll = ScrollFrame(self)
        self.scroll.pack(fill="both", expand=True)

    def _panel(self, parent, title):
        p = ttk.Frame(parent, style="Panel.TFrame", padding=12)
        ttk.Label(p, text=title, style="Head.TLabel").pack(anchor="w", pady=(0, 8))
        return p

    def refresh(self):
        body = self.scroll.body
        _clear(body)
        s, ref = self.app.store, today()
        ranked = planning.ranked_applications(s, ref)
        items = planning.agenda(s, ref, horizon=7)
        upcoming = planning.agenda(s, ref, horizon=21, include_overdue=False)
        next_dl = next((i for i in planning.agenda(s, ref, include_overdue=False) if i["kind"] == "Deadline"), None)
        stats = planning.outcome_stats(s)
        logged = planning.writing_stats(s, ref, 7)
        tiles = ttk.Frame(body)
        tiles.pack(fill="x", pady=(0, 10))
        data = [("Active applications", str(len(ranked)), "%d in total" % stats["total"]),
                ("Next deadline", "%d days" % next_dl["days"] if next_dl else "-",
                 next_dl["title"] if next_dl else "nothing scheduled"),
                ("Due within a week", str(len(items)), "including overdue items"),
                ("Offers", str(stats["offers"]), "of %d decisions" % stats["decided"]),
                ("Research time, 7 days", "%.1f h" % (logged["total"] / 60.0), "streak %d day(s)" % logged["streak"])]
        for i, (a, b, c) in enumerate(data):
            Tile(tiles, a, b, c).grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            tiles.columnconfigure(i, weight=1, uniform="t")
        cols = ttk.Frame(body)
        cols.pack(fill="both", expand=True)
        cols.columnconfigure(0, weight=3, uniform="c")
        cols.columnconfigure(1, weight=2, uniform="c")
        left, right = ttk.Frame(cols), ttk.Frame(cols)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right.grid(row=0, column=1, sticky="nsew")
        al = self._panel(left, "Needs attention")
        al.pack(fill="x", pady=(0, 8))
        rows = planning.alerts(s, ref)
        if not rows:
            ttk.Label(al, text="Nothing urgent.", style="PanelMuted.TLabel").pack(anchor="w")
        labels = []
        for a in rows[:9]:
            style = {"danger": "Danger.TLabel", "warning": "Warning.TLabel"}.get(a["level"], "Info.TLabel")
            lab = ttk.Label(al, text=a["message"], style=style, cursor="hand2")
            lab.pack(anchor="w", pady=1)
            lab.bind("<Button-1>", lambda e, a=a: self.app.open_record(a["source"], a["id"]))
            labels.append(lab)
        al.bind("<Configure>", lambda e: [l.configure(wraplength=e.width - 30) for l in labels])
        if len(rows) > 9:
            ttk.Label(al, text="and %d more" % (len(rows) - 9), style="PanelMuted.TLabel").pack(anchor="w")
        pr = self._panel(left, "Where to spend your time")
        pr.pack(fill="x", pady=(0, 8))
        if not ranked:
            ttk.Label(pr, text="Add applications to see them ranked by fit, funding and time pressure.",
                      style="PanelMuted.TLabel").pack(anchor="w")
        for x in ranked[:7]:
            p = x["program"]
            row = ttk.Frame(pr, style="Panel.TFrame")
            row.pack(fill="x", pady=2)
            row.columnconfigure(0, weight=1)
            lab = ttk.Label(row, text=short("%s - %s" % (p["university"], p["programme"]), 46), style="Panel.TLabel", cursor="hand2")
            lab.grid(row=0, column=0, sticky="w")
            lab.bind("<Button-1>", lambda e, p=p: self.app.open_record("program", p["id"]))
            ttk.Label(row, text="%s days" % x["days"] if x["days"] is not None else "no date",
                      style="PanelMuted.TLabel", width=9).grid(row=0, column=1)
            bar(row, x["ready"] / 100.0, self.app.colors).grid(row=0, column=2, padx=6)
            ttk.Label(row, text="%d%%" % x["ready"], style="PanelMuted.TLabel", width=5).grid(row=0, column=3)
        up = self._panel(right, "Next three weeks")
        up.pack(fill="x", pady=(0, 8))
        if not upcoming:
            ttk.Label(up, text="Nothing scheduled.", style="PanelMuted.TLabel").pack(anchor="w")
        for i in upcoming[:12]:
            row = ttk.Frame(up, style="Panel.TFrame")
            row.pack(fill="x", pady=1)
            ttk.Label(row, text=i["day"][5:], style="PanelMuted.TLabel", width=6).pack(side="left")
            lab = ttk.Label(row, text=short("%s: %s" % (i["kind"], i["title"]), 44), style="Panel.TLabel", cursor="hand2")
            lab.pack(side="left")
            lab.bind("<Button-1>", lambda e, i=i: self.app.open_record(i["source"], i["id"]))
        pipe = self._panel(right, "Pipeline")
        pipe.pack(fill="x")
        counts = {k: v for k, v in planning.pipeline(s).items() if v}
        top = max(counts.values(), default=1)
        if not counts:
            ttk.Label(pipe, text="No applications yet.", style="PanelMuted.TLabel").pack(anchor="w")
        for k, v in counts.items():
            row = ttk.Frame(pipe, style="Panel.TFrame")
            row.pack(fill="x", pady=1)
            ttk.Label(row, text=k, style="Panel.TLabel", width=16).pack(side="left")
            bar(row, v / top, self.app.colors, width=150, color=self.app.colors["accent"]).pack(side="left", padx=6)
            ttk.Label(row, text=str(v), style="Panel.TLabel").pack(side="left")


class Applications(ttk.Frame):
    title = "Applications"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.view = EntityView(self, app, "program", tabs=self._tabs, on_select=self._selected)
        self.view.pack(fill="both", expand=True)

    def _tabs(self, nb, view):
        ck = ttk.Frame(nb, style="Panel.TFrame", padding=8)
        rd = ttk.Frame(nb, style="Panel.TFrame", padding=10)
        nb.add(ck, text="Checklist")
        nb.add(rd, text="Readiness")
        self.check = ttk.Treeview(ck, columns=("done", "item", "due"), show="headings", height=12)
        for c, w, t in (("done", 44, "Done"), ("item", 240, "Item"), ("due", 84, "Due")):
            self.check.heading(c, text=t)
            self.check.column(c, width=int(w * self.app.scale), stretch=c == "item")
        self.check.pack(fill="both", expand=True)
        self.check.bind("<Double-1>", lambda e: self.toggle())
        add = ttk.Frame(ck, style="Panel.TFrame")
        add.pack(fill="x", pady=(6, 0))
        self.new_item = tk.StringVar()
        entry = ttk.Entry(add, textvariable=self.new_item)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda e: self.add_item())
        ttk.Button(add, text="Add", command=self.add_item).pack(side="left", padx=(4, 0))
        row = ttk.Frame(ck, style="Panel.TFrame")
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="Tick / untick", command=self.toggle).pack(side="left")
        ttk.Button(row, text="Remove", command=self.remove_item).pack(side="left", padx=4)
        ttk.Button(row, text="Add 12-week plan", command=self.add_plan).pack(side="right")
        self.score = ttk.Label(rd, text="", style="Kpi.TLabel")
        self.score.pack(anchor="w")
        frame, self.detail = make_text(rd, self.app.colors, height=14)
        frame.pack(fill="both", expand=True, pady=(8, 0))
        self.detail.configure(state="disabled")
        return None

    def _selected(self, row):
        self.check.delete(*self.check.get_children())
        self.score.configure(text="")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if row and row.get("id"):
            for r in self.app.store.list("requirement", "program_id=?", (row["id"],)):
                self.check.insert("", "end", iid=str(r["id"]), values=("Yes" if r["done"] else "", r["title"], r["due"] or ""))
            rd = planning.readiness(self.app.store, row["id"])
            self.score.configure(text="%d%% ready" % rd["score"])
            lines = ["%s: %g of %d" % p for p in rd["parts"]]
            if rd["missing"]:
                lines += ["", "Still to do:"] + ["  - " + m for m in rd["missing"]]
            self.detail.insert("1.0", "\n".join(lines))
        self.detail.configure(state="disabled")

    def _reload(self):
        self._selected(self.app.store.get("program", self.view.current) if self.view.current else None)

    def add_item(self):
        title = self.new_item.get().strip()
        if not title or self.view.current is None:
            self.app.status("Select or save an application first" if title else "Type an item first")
            return
        self.app.store.insert("requirement", program_id=self.view.current, title=title)
        self.new_item.set("")
        self._reload()

    def toggle(self):
        for iid in self.check.selection():
            r = self.app.store.get("requirement", int(iid))
            self.app.store.update("requirement", int(iid), done=0 if r["done"] else 1)
        self._reload()

    def remove_item(self):
        for iid in self.check.selection():
            self.app.store.delete("requirement", int(iid))
        self._reload()

    def add_plan(self):
        if self.view.current is None:
            return
        try:
            n = len(planning.add_backward_plan(self.app.store, self.view.current))
        except ValueError as exc:
            messagebox.showerror("No deadline", str(exc), parent=self)
            return
        self.app.status("Added %d dated steps" % n)
        self._reload()

    def refresh(self):
        self.view.refresh()
        self._reload()

    def commit(self):
        return self.view.commit()


class Supervisors(ttk.Frame):
    title = "Supervisors"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        self.nb = nb
        self.view = EntityView(nb, app, "supervisor", buttons=[("Draft email", self.draft), ("Log contact", self.log)])
        self.messages = EntityView(nb, app, "message")
        match = ttk.Frame(nb, padding=10)
        nb.add(self.view, text="Supervisors")
        nb.add(self.messages, text="Correspondence")
        nb.add(match, text="Match to my interests")
        ttk.Label(match, text="Your research interests").pack(anchor="w")
        frame, self.interests = make_text(match, app.colors, height=4)
        frame.pack(fill="x", pady=(2, 6))
        ttk.Button(match, text="Rank supervisors", style="Accent.TButton", command=self.rank).pack(anchor="w")
        self.result = ttk.Treeview(match, columns=("score", "name", "univ", "shared"), show="headings")
        for c, t, w in (("score", "Match", 60), ("name", "Name", 170), ("univ", "University", 200),
                        ("shared", "Shared topics", 420)):
            self.result.heading(c, text=t)
            self.result.column(c, width=int(w * app.scale), stretch=c == "shared")
        self.result.pack(fill="both", expand=True, pady=(8, 0))

    def rank(self):
        rows = textlab.match_supervisors(self.interests.get("1.0", "end-1c"), self.app.store.list("supervisor"))
        self.result.delete(*self.result.get_children())
        for r in rows:
            s = r["supervisor"]
            self.result.insert("", "end", values=("%.0f" % r["score"], s["name"], s["university"] or "", ", ".join(r["shared"])))

    def draft(self):
        if self.view.current is None:
            self.app.status("Select a supervisor first")
            return
        self.app.navigate("Emails")
        self.app.views["Emails"].prefill(supervisor_id=self.view.current)

    def log(self):
        """Record that an email went out and schedule the follow-up."""
        if self.view.current is None:
            return
        next_day = (datetime.date.today() + datetime.timedelta(days=10)).isoformat()
        self.app.store.update("supervisor", self.view.current, status="Contacted", last_contact=today(), next_followup=next_day)
        self.view.form.load(self.app.store.get("supervisor", self.view.current))
        self.view.refresh()
        self.app.status("Contact logged, follow-up set for " + next_day)

    def refresh(self):
        self.view.refresh()
        self.messages.refresh()
        if not self.interests.get("1.0", "end-1c").strip():
            self.interests.insert("1.0", self.app.store.get_setting("interests"))
        self.rank()

    def commit(self):
        return self.view.commit() and self.messages.commit()


class Funding(ttk.Frame):
    title = "Funding"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.view = EntityView(self, app, "funding")
        self.view.pack(fill="both", expand=True)
        self.refresh, self.commit = self.view.refresh, self.view.commit


class Referees(ttk.Frame):
    title = "Referees"

    def __init__(self, parent, app):
        super().__init__(parent)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        self.letters = EntityView(nb, app, "letter")
        self.view = EntityView(nb, app, "referee")
        nb.add(self.letters, text="Reference letters")
        nb.add(self.view, text="Referees")

    def refresh(self):
        self.view.refresh()
        self.letters.refresh()

    def commit(self):
        return self.view.commit() and self.letters.commit()


class Emails(ttk.Frame):
    title = "Emails"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        top = ttk.Frame(self)
        top.pack(fill="x")
        self.template = tk.StringVar(value=next(iter(writing.EMAILS)))
        self.sup, self.ref, self.prog = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.maps = {}
        self.boxes = {}
        for col, (label, var, width) in enumerate((("Template", self.template, 28), ("Supervisor", self.sup, 20),
                                                   ("Referee", self.ref, 18), ("Application", self.prog, 30))):
            ttk.Label(top, text=label, style="Muted.TLabel").grid(row=0, column=col, sticky="w", padx=(0, 8))
            box = ttk.Combobox(top, textvariable=var, state="readonly", width=width)
            box.grid(row=1, column=col, sticky="w", padx=(0, 8))
            box.bind("<<ComboboxSelected>>", lambda e: self.fill())
            self.boxes[label] = box
        self.boxes["Template"].configure(values=list(writing.EMAILS))
        ttk.Label(self, text="Subject", style="Muted.TLabel").pack(anchor="w", pady=(10, 0))
        self.subject = tk.StringVar()
        ttk.Entry(self, textvariable=self.subject).pack(fill="x")
        ttk.Label(self, text="Message", style="Muted.TLabel").pack(anchor="w", pady=(8, 0))
        frame, self.body = make_text(self, app.colors, height=18)
        frame.pack(fill="both", expand=True)
        self.warn = ttk.Label(self, text="", style="Muted.TLabel", wraplength=int(1000 * app.scale))
        self.warn.pack(anchor="w", pady=4)
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Button(row, text="Copy to clipboard", style="Accent.TButton", command=self.copy).pack(side="left")
        ttk.Button(row, text="Open in mail app", command=self.mailto).pack(side="left", padx=6)
        ttk.Button(row, text="Log as sent", command=self.log_sent).pack(side="left")

    def refresh(self):
        for label, entity in (("Supervisor", "supervisor"), ("Referee", "referee"), ("Application", "program")):
            pairs = self.app.store.choices(entity)
            self.maps[label] = {name: rid for rid, name in pairs}
            self.boxes[label].configure(values=[""] + [n for _, n in pairs])
        self.fill()

    def prefill(self, supervisor_id=None, referee_id=None, program_id=None):
        self.sup.set(self.app.store.label("supervisor", supervisor_id))
        self.ref.set(self.app.store.label("referee", referee_id))
        self.prog.set(self.app.store.label("program", program_id))
        self.fill()

    def fill(self):
        subject, body = writing.EMAILS[self.template.get()]
        ctx = writing.context(self.app.store, self.maps.get("Supervisor", {}).get(self.sup.get()),
                              self.maps.get("Application", {}).get(self.prog.get()),
                              self.maps.get("Referee", {}).get(self.ref.get()))
        self.subject.set(writing.merge(subject, ctx))
        self.body.delete("1.0", "end")
        self.body.insert("1.0", writing.merge(body, ctx))
        self.check()

    def check(self):
        left = writing.unfilled(self.subject.get() + "\n" + self.body.get("1.0", "end-1c"))
        self.warn.configure(text="Fill in before sending: " + "  ".join(left) if left else "Nothing left to fill in.")

    def copy(self):
        self.check()
        self.clipboard_clear()
        self.clipboard_append("Subject: %s\n\n%s" % (self.subject.get(), self.body.get("1.0", "end-1c")))
        self.app.status("Copied. Nothing is ever sent by this app.")

    def mailto(self):
        rid = self.maps.get("Supervisor", {}).get(self.sup.get())
        to = (self.app.store.get("supervisor", rid) or {}).get("email", "") if rid else ""
        query = urllib.parse.urlencode({"subject": self.subject.get(), "body": self.body.get("1.0", "end-1c")},
                                       quote_via=urllib.parse.quote)
        webbrowser.open("mailto:%s?%s" % (to or "", query))

    def log_sent(self):
        rid = self.maps.get("Supervisor", {}).get(self.sup.get())
        if not rid:
            self.app.status("Choose a supervisor to log this message against")
            return
        try:
            self.app.store.insert("message", supervisor_id=rid, day=today(), direction="Sent",
                                  subject=self.subject.get(), body=self.body.get("1.0", "end-1c"))
        except ValidationError as exc:
            messagebox.showerror("Could not log", str(exc), parent=self)
            return
        next_day = (datetime.date.today() + datetime.timedelta(days=10)).isoformat()
        self.app.store.update("supervisor", rid, status="Contacted", last_contact=today(), next_followup=next_day)
        self.app.status("Logged. Follow-up set for " + next_day)
