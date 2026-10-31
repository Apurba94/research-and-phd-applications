"""Theme and shared widgets: scrolling frames, date fields, generic forms and list-and-form entity screens."""
import calendar
import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..exports import export_csv
from ..schema import ENTITIES
from ..store import ValidationError, parse_date, today

PALETTES = {
    "Light": dict(bg="#f4f5f7", panel="#ffffff", ink="#1d2433", muted="#667085", line="#dfe3e8", accent="#2f5fd0",
                  accent_ink="#ffffff", side="#172033", side_ink="#c9d1e0", sel="#dbe6ff", sel_ink="#1d2433",
                  danger="#b42318", warning="#b54708", ok="#067647", info="#475467", track="#e8ebf0"),
    "Dark": dict(bg="#14171d", panel="#1c2029", ink="#e6e9ef", muted="#98a2b3", line="#2f3542", accent="#6d94f2",
                 accent_ink="#10131a", side="#0e1116", side_ink="#aeb7c6", sel="#2c3a5e", sel_ink="#e6e9ef",
                 danger="#f97066", warning="#fdb022", ok="#47cd89", info="#98a2b3", track="#2a2f3a"),
}
FONT, MONO = "Segoe UI", "Consolas"


def ui_scale(root):
    """Display scaling factor: 1.0 at 96 dpi, 1.5 on a 150% display."""
    return max(1.0, root.winfo_fpixels("1i") / 96.0)


def short(text, n):
    text = str(text)
    return text if len(text) <= n else text[:n - 3].rstrip() + "..."


def apply_theme(root, name):
    c = PALETTES[name]
    s = ttk.Style(root)
    s.theme_use("clam")
    root.configure(bg=c["bg"])
    scale = ui_scale(root)
    s.configure(".", background=c["bg"], foreground=c["ink"], fieldbackground=c["panel"], bordercolor=c["line"],
                lightcolor=c["line"], darkcolor=c["line"], font=(FONT, 10), troughcolor=c["track"],
                selectbackground=c["sel"], selectforeground=c["sel_ink"], insertcolor=c["ink"])
    s.configure("TFrame", background=c["bg"])
    s.configure("Panel.TFrame", background=c["panel"])
    s.configure("TLabel", background=c["bg"], foreground=c["ink"])
    s.configure("Panel.TLabel", background=c["panel"], foreground=c["ink"])
    s.configure("Muted.TLabel", background=c["bg"], foreground=c["muted"])
    s.configure("PanelMuted.TLabel", background=c["panel"], foreground=c["muted"], font=(FONT, 9))
    s.configure("Title.TLabel", background=c["bg"], foreground=c["ink"], font=(FONT, 17, "bold"))
    s.configure("Head.TLabel", background=c["panel"], foreground=c["ink"], font=(FONT, 11, "bold"))
    s.configure("Kpi.TLabel", background=c["panel"], foreground=c["ink"], font=(FONT, 20, "bold"))
    for name_, col in (("Danger", "danger"), ("Warning", "warning"), ("Info", "info"), ("Ok", "ok")):
        s.configure(name_ + ".TLabel", background=c["panel"], foreground=c[col])
    s.configure("TButton", background=c["track"], foreground=c["ink"], padding=(10, 5), bordercolor=c["line"],
                focuscolor=c["track"], relief="flat", width=-6)
    s.map("TButton", background=[("active", c["sel"]), ("disabled", c["bg"])],
          foreground=[("disabled", c["muted"])])
    s.configure("Accent.TButton", background=c["accent"], foreground=c["accent_ink"], bordercolor=c["accent"],
                font=(FONT, 10, "bold"))
    s.map("Accent.TButton", background=[("active", c["accent"]), ("disabled", c["line"])])
    s.configure("Nav.TButton", background=c["side"], foreground=c["side_ink"], anchor="w", padding=(16, 8),
                bordercolor=c["side"], relief="flat", focuscolor=c["side"])
    s.map("Nav.TButton", background=[("active", c["sel"])], foreground=[("active", c["sel_ink"])])
    s.configure("NavOn.TButton", background=c["accent"], foreground=c["accent_ink"], anchor="w", padding=(16, 8),
                bordercolor=c["accent"], relief="flat", font=(FONT, 10, "bold"), focuscolor=c["accent"])
    s.map("NavOn.TButton", background=[("active", c["accent"])])
    s.configure("Side.TFrame", background=c["side"])
    s.configure("Side.TLabel", background=c["side"], foreground="#ffffff", font=(FONT, 12, "bold"))
    s.configure("SideMuted.TLabel", background=c["side"], foreground=c["side_ink"], font=(FONT, 8))
    s.configure("TEntry", fieldbackground=c["panel"], foreground=c["ink"], insertcolor=c["ink"], padding=4)
    s.configure("TCombobox", fieldbackground=c["panel"], foreground=c["ink"], background=c["panel"],
                arrowcolor=c["ink"], padding=3)
    s.map("TCombobox", fieldbackground=[("readonly", c["panel"])], foreground=[("readonly", c["ink"])],
          selectbackground=[("readonly", c["panel"])], selectforeground=[("readonly", c["ink"])])
    s.configure("TCheckbutton", background=c["panel"], foreground=c["ink"])
    s.map("TCheckbutton", background=[("active", c["panel"])])
    s.configure("TNotebook", background=c["bg"], bordercolor=c["line"], tabmargins=(0, 0, 0, 0))
    s.configure("TNotebook.Tab", background=c["bg"], foreground=c["muted"], padding=(12, 6), bordercolor=c["line"])
    s.map("TNotebook.Tab", background=[("selected", c["panel"])], foreground=[("selected", c["ink"])])
    s.configure("Treeview", background=c["panel"], fieldbackground=c["panel"], foreground=c["ink"], rowheight=int(26 * scale),
                bordercolor=c["line"], font=(FONT, 10))
    s.map("Treeview", background=[("selected", c["sel"])], foreground=[("selected", c["sel_ink"])])
    s.configure("Treeview.Heading", background=c["bg"], foreground=c["muted"], relief="flat", padding=(6, 5),
                font=(FONT, 9, "bold"))
    s.map("Treeview.Heading", background=[("active", c["line"])])
    s.configure("TPanedwindow", background=c["bg"])
    root.option_add("*TCombobox*Listbox.background", c["panel"])
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))
    root.option_add("*TCombobox*Listbox.foreground", c["ink"])
    root.option_add("*TCombobox*Listbox.selectBackground", c["sel"])
    root.option_add("*TCombobox*Listbox.selectForeground", c["sel_ink"])
    return c


def make_text(parent, colors, height=6, wrap="word", mono=False, **kw):
    """A themed Text widget with a scrollbar, inside its own frame. Returns (frame, text)."""
    frame = ttk.Frame(parent)
    t = tk.Text(frame, height=height, wrap=wrap, undo=True, relief="flat", bd=0, padx=8, pady=6,
                bg=colors["panel"], fg=colors["ink"], insertbackground=colors["ink"], selectbackground=colors["sel"],
                selectforeground=colors["sel_ink"], highlightthickness=1, highlightbackground=colors["line"],
                highlightcolor=colors["accent"], font=(MONO if mono else FONT, 10), **kw)
    sb = ttk.Scrollbar(frame, command=t.yview)
    t.configure(yscrollcommand=sb.set)
    t.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return frame, t


class ScrollFrame(ttk.Frame):
    """A vertically scrolling container: add children to `.body`."""

    def __init__(self, parent, style="TFrame"):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=ttk.Style().lookup(style, "background"))
        self.bar = ttk.Scrollbar(self, command=self.canvas.yview)
        self.body = ttk.Frame(self.canvas, style=style)
        self.win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bar.pack(side="right", fill="y")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _wheel(self, event):
        if self.body.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")


class DatePopup(tk.Toplevel):
    """A small month calendar that writes the picked date into a StringVar."""

    def __init__(self, parent, var, colors):
        super().__init__(parent)
        self.var, self.colors = var, colors
        self.title("Pick a date")
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.configure(bg=colors["panel"])
        d = parse_date(var.get()) or datetime.date.today()
        self.year, self.month = d.year, d.month
        self.grid_frame = ttk.Frame(self, style="Panel.TFrame", padding=8)
        self.grid_frame.pack()
        self.draw()

    def shift(self, n):
        m = self.year * 12 + self.month - 1 + n
        self.year, self.month = m // 12, m % 12 + 1
        self.draw()

    def draw(self):
        for w in self.grid_frame.winfo_children():
            w.destroy()
        f = self.grid_frame
        ttk.Button(f, text="<", width=3, command=lambda: self.shift(-1)).grid(row=0, column=0)
        ttk.Label(f, text="%s %d" % (calendar.month_name[self.month], self.year), style="Head.TLabel",
                  anchor="center").grid(row=0, column=1, columnspan=5, sticky="ew")
        ttk.Button(f, text=">", width=3, command=lambda: self.shift(1)).grid(row=0, column=6)
        for i, name in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")):
            ttk.Label(f, text=name, style="PanelMuted.TLabel", anchor="center").grid(row=1, column=i)
        for r, week in enumerate(calendar.monthcalendar(self.year, self.month), 2):
            for c, day in enumerate(week):
                if day:
                    ttk.Button(f, text=str(day), width=3, command=lambda d=day: self.pick(d)).grid(row=r, column=c)
        ttk.Button(f, text="Clear", command=lambda: self.pick(None)).grid(row=9, column=0, columnspan=7, sticky="ew")

    def pick(self, day):
        self.var.set(datetime.date(self.year, self.month, day).isoformat() if day else "")
        self.destroy()


class Form(ttk.Frame):
    """Inputs for one entity, generated from the schema."""

    def __init__(self, parent, app, entity, skip=()):
        super().__init__(parent, style="Panel.TFrame")
        self.app, self.entity = app, ENTITIES[entity]
        self.scroll = ScrollFrame(self, "Panel.TFrame")
        self.scroll.pack(fill="both", expand=True)
        self.inputs = {}
        self.ref_maps = {}
        self.baseline = {}
        body = self.scroll.body
        body.columnconfigure(0, weight=1)
        row = 0
        for f in self.entity.fields:
            if f.name in skip:
                continue
            label = f.label + (" *" if f.required else "")
            if f.kind == "bool":
                var = tk.IntVar()
                ttk.Checkbutton(body, text=f.label, variable=var).grid(row=row, column=0, sticky="w", padx=12, pady=(8, 0))
                self.inputs[f.name] = var
                row += 1
                continue
            ttk.Label(body, text=label, style="PanelMuted.TLabel").grid(row=row, column=0, sticky="w", padx=12, pady=(8, 0))
            row += 1
            if f.kind == "long":
                frame, t = make_text(body, app.colors, height=5)
                frame.grid(row=row, column=0, sticky="ew", padx=12)
                self.inputs[f.name] = t
            elif f.kind == "date":
                var = tk.StringVar()
                holder = ttk.Frame(body, style="Panel.TFrame")
                holder.grid(row=row, column=0, sticky="ew", padx=12)
                ttk.Entry(holder, textvariable=var).pack(side="left", fill="x", expand=True)
                ttk.Button(holder, text="Pick", width=5,
                           command=lambda v=var: DatePopup(self, v, app.colors)).pack(side="left", padx=(4, 0))
                self.inputs[f.name] = var
            elif f.kind in ("choice", "ref"):
                var = tk.StringVar()
                box = ttk.Combobox(body, textvariable=var, state="readonly", values=f.choices or [])
                box.grid(row=row, column=0, sticky="ew", padx=12)
                self.inputs[f.name] = var
                if f.kind == "ref":
                    self.ref_maps[f.name] = (box, {})
            else:
                var = tk.StringVar()
                ttk.Entry(body, textvariable=var).grid(row=row, column=0, sticky="ew", padx=12)
                self.inputs[f.name] = var
            row += 1
        ttk.Frame(body, height=10, style="Panel.TFrame").grid(row=row, column=0)

    def refresh_refs(self):
        for name, (box, _) in self.ref_maps.items():
            f = self.entity.field(name)
            seen, labels = {}, [""]
            for rid, label in self.app.store.choices(f.ref):
                key = label if label not in seen else "%s (#%d)" % (label, rid)
                seen[key] = rid
                labels.append(key)
            box.configure(values=labels)
            self.ref_maps[name] = (box, seen)

    def _set(self, name, value):
        w = self.inputs[name]
        if isinstance(w, tk.Text):
            w.delete("1.0", "end")
            w.insert("1.0", value or "")
            w.edit_reset()
        elif name in self.ref_maps:
            ids = self.ref_maps[name][1]
            w.set(next((k for k, v in ids.items() if v == value), ""))
        elif isinstance(w, tk.IntVar):
            w.set(1 if value else 0)
        else:
            w.set("" if value is None else ("%g" % value if isinstance(value, float) else value))

    def load(self, row):
        self.refresh_refs()
        for f in self.entity.fields:
            if f.name in self.inputs:
                self._set(f.name, row.get(f.name, f.default) if row else f.default)
        self.baseline = self.read()

    def read(self):
        out = {}
        for name, w in self.inputs.items():
            if isinstance(w, tk.Text):
                out[name] = w.get("1.0", "end-1c")
            elif name in self.ref_maps:
                out[name] = self.ref_maps[name][1].get(w.get())
            else:
                out[name] = w.get()
        return out

    def dirty(self):
        return self.read() != self.baseline


class EntityView(ttk.Frame):
    """Searchable list on the left, form on the right, for any entity in the schema."""

    def __init__(self, parent, app, entity, skip=(), buttons=(), tabs=None, on_select=None, where=None, form_width=380):
        super().__init__(parent)
        self.app, self.name, self.entity = app, entity, ENTITIES[entity]
        self.current, self.where, self.on_select = None, where, on_select
        self.rows = {}
        self._loading = False
        pane = ttk.PanedWindow(self, orient="horizontal")
        pane.pack(fill="both", expand=True)
        left = ttk.Frame(pane)
        right = ttk.Frame(pane, style="Panel.TFrame", width=form_width)
        pane.add(left, weight=3)
        pane.add(right, weight=2)
        pane.bind("<Map>", lambda e: pane.after_idle(lambda: pane.sashpos(0, int(pane.winfo_width() * 0.62))))
        bar = ttk.Frame(left)
        bar.pack(fill="x", pady=(0, 6))
        self.query = tk.StringVar()
        self.query.trace_add("write", lambda *a: self.refresh())
        ttk.Label(bar, text="Search").pack(side="left", padx=(0, 6))
        ttk.Entry(bar, textvariable=self.query, width=22).pack(side="left")
        ttk.Button(bar, text="New", style="Accent.TButton", command=self.new).pack(side="left", padx=(10, 0))
        ttk.Button(bar, text="CSV", command=self.export).pack(side="right")
        for text, cmd in buttons:
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(6, 0))
        cols = self.entity.list_fields()
        holder = ttk.Frame(left)
        holder.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(holder, columns=[f.name for f in cols], show="headings", selectmode="browse")
        for f in cols:
            self.tree.heading(f.name, text=f.label, command=lambda n=f.name: self.sort(n))
            self.tree.column(f.name, width=int((f.width or 14) * 7 * app.scale), minwidth=int(50 * app.scale), anchor="w", stretch=False)
        sb = ttk.Scrollbar(holder, command=self.tree.yview)
        hb = ttk.Scrollbar(holder, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=sb.set, xscrollcommand=hb.set)
        hb.pack(side="bottom", fill="x")
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._selected)
        self.tree.tag_configure("muted", foreground=app.colors["muted"])
        self.tree.tag_configure("danger", foreground=app.colors["danger"])
        self.sort_key, self.sort_rev = None, False
        if tabs:
            nb = ttk.Notebook(right)
            nb.pack(fill="both", expand=True)
            details = ttk.Frame(nb, style="Panel.TFrame")
            nb.add(details, text="Details")
            form_parent = details
            self.extra = tabs(nb, self)
        else:
            form_parent = right
            self.extra = None
        act = ttk.Frame(form_parent, style="Panel.TFrame", padding=8)
        act.pack(side="bottom", fill="x")
        ttk.Button(act, text="Save", style="Accent.TButton", command=self.save).pack(side="left")
        ttk.Button(act, text="Delete", command=self.delete).pack(side="right")
        self.form = Form(form_parent, app, entity, skip)
        self.form.pack(fill="both", expand=True)
        self.form.load(None)
        self.opened = False

    # ---- data ----
    def _rows(self):
        q = self.query.get().strip()
        rows = self.app.store.search(self.name, q) if q else self.app.store.list(self.name)
        if self.where:
            rows = [r for r in rows if self.where(r)]
        if self.sort_key:
            rows.sort(key=lambda r: (r.get(self.sort_key) is None, str(r.get(self.sort_key) or "").lower()),
                      reverse=self.sort_rev)
        return rows

    def _cell(self, f, row):
        v = row.get(f.name)
        if f.kind == "ref":
            return self.app.store.label(f.ref, v)
        if f.kind == "bool":
            return "Yes" if v else ""
        if isinstance(v, float):
            return "%g" % v
        if f.kind == "long":
            return (v or "").replace("\n", " ")[:80]
        return "" if v is None else v

    def tags_for(self, row):
        if row.get("done"):
            return ("muted",)
        if row.get("deadline") and row["deadline"] < today() and row.get("status") in ("Researching", "Preparing"):
            return ("danger",)
        return ()

    def refresh(self):
        keep = self.current
        self._loading = True
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        for r in self._rows():
            self.rows[str(r["id"])] = r
            self.tree.insert("", "end", iid=str(r["id"]), values=[self._cell(f, r) for f in self.entity.list_fields()],
                             tags=self.tags_for(r))
        if keep is not None and str(keep) in self.rows:
            self.tree.selection_set(str(keep))
        self._loading = False
        self.form.refresh_refs()
        if not self.opened:                      # show the first record instead of an empty form
            self.opened = True
            first = next(iter(self.rows), None)
            if first is not None and self.current is None:
                self._loading = True
                self.tree.selection_set(first)
                self._loading = False
                self._show(int(first))

    def sort(self, name):
        self.sort_rev = self.sort_key == name and not self.sort_rev
        self.sort_key = name
        self.refresh()

    def select(self, rid):
        self.query.set("")
        self.refresh()
        if str(rid) in self.rows:
            self.tree.selection_set(str(rid))
            self.tree.see(str(rid))
            self._show(rid)

    def _selected(self, _event=None):
        if self._loading:
            return
        sel = self.tree.selection()
        if not sel or int(sel[0]) == self.current:
            return
        if not self.commit():
            self._loading = True
            if self.current is not None:
                self.tree.selection_set(str(self.current))
            self._loading = False
            return
        self._show(int(sel[0]))

    def _show(self, rid):
        self.current = rid
        row = self.app.store.get(self.name, rid)
        self.form.load(row)
        if self.on_select:
            self.on_select(row)

    def commit(self):
        """Save pending edits before moving on; returns False when they are invalid."""
        if not self.form.dirty():
            return True
        return self.save(quiet=True)

    def new(self):
        if not self.commit():
            return
        self.current = None
        self.tree.selection_set(())
        self.form.load(None)
        if self.on_select:
            self.on_select(None)

    def save(self, quiet=False):
        data = self.form.read()
        try:
            if self.current is None:
                self.current = self.app.store.insert(self.name, **data)
            else:
                self.app.store.update(self.name, self.current, **data)
        except ValidationError as exc:
            messagebox.showerror("Please check this entry", str(exc), parent=self)
            return False
        self.form.baseline = self.form.read()
        self.refresh()
        if self.current is not None and not quiet:
            self.tree.selection_set(str(self.current))
            self.app.status("%s saved" % self.entity.label)
        if self.on_select and not quiet:
            self.on_select(self.app.store.get(self.name, self.current))
        return True

    def delete(self):
        if self.current is None:
            return
        label = self.app.store.label(self.name, self.current)
        if messagebox.askyesno("Delete", "Delete %s?\n\n%s\n\nThis cannot be undone." % (self.entity.label.lower(), label),
                               parent=self):
            self.app.store.delete(self.name, self.current)
            self.current = None
            self.form.load(None)
            self.refresh()
            if self.on_select:
                self.on_select(None)
            self.app.status("Deleted")

    def export(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", initialfile=self.entity.plural + ".csv",
                                            filetypes=[("CSV", "*.csv")])
        if path:
            export_csv(self.app.store, self.name, path)
            self.app.status("Exported to " + path)


class Tile(ttk.Frame):
    def __init__(self, parent, label, value, note="", style="Kpi.TLabel"):
        super().__init__(parent, style="Panel.TFrame", padding=12)
        ttk.Label(self, text=label, style="PanelMuted.TLabel").pack(anchor="w")
        ttk.Label(self, text=value, style=style).pack(anchor="w")
        if note:
            ttk.Label(self, text=short(note, 28), style="PanelMuted.TLabel").pack(anchor="w")


def bar(parent, fraction, colors, width=120, height=8, color=None):
    scale = ui_scale(parent)
    width, height = int(width * scale), int(height * scale)
    c = tk.Canvas(parent, width=width, height=height, bg=colors["panel"], highlightthickness=0, bd=0)
    c.create_rectangle(0, 0, width, height, fill=colors["track"], width=0)
    f = max(0.0, min(1.0, fraction))
    c.create_rectangle(0, 0, width * f, height, width=0,
                       fill=color or (colors["ok"] if f >= 0.7 else colors["warning"] if f >= 0.4 else colors["danger"]))
    return c
