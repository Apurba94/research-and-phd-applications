"""Main window: sidebar navigation, status bar, record links, theme switching and safe shutdown."""
import os
import sys
import tkinter as tk
from tkinter import messagebox, ttk

from .. import APP_NAME, __version__
from ..store import Store, default_path
from . import views_apply as va
from . import views_research as vr
from .widgets import PALETTES, apply_theme, ui_scale

VIEWS = [va.Dashboard, va.Applications, va.Supervisors, va.Funding, va.Referees, va.Emails, vr.Documents, vr.Library,
         vr.Calendar, vr.Timeline, vr.Tasks, vr.Budget, vr.Profile]
SOURCE_VIEW = {"program": "Applications", "requirement": "Applications", "supervisor": "Supervisors", "funding": "Funding",
               "letter": "Referees", "task": "Tasks and log", "test": "Profile and data", "milestone": "PhD timeline"}


def asset(name):
    """Files bundled into the .exe live in sys._MEIPASS; from source they are next to the package."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return os.path.join(base, "assets", name)


class App(tk.Tk):
    def __init__(self, store, start="Dashboard", theme=None):
        super().__init__()
        self.store = store
        self.title(APP_NAME)
        self.scale = ui_scale(self)
        w = min(int(1320 * self.scale), int(self.winfo_screenwidth() * 0.94))
        h = min(int(860 * self.scale), int(self.winfo_screenheight() * 0.88))
        self.geometry("%dx%d+%d+%d" % (w, h, (self.winfo_screenwidth() - w) // 2, (self.winfo_screenheight() - h) // 3))
        self.minsize(int(1040 * self.scale), int(640 * self.scale))
        self._set_icon()
        self.theme = theme if theme in PALETTES else store.get_setting("theme", "Light")
        self.colors = apply_theme(self, self.theme)
        self._build()
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.report_callback_exception = self._callback_error
        self.navigate(start)

    def _set_icon(self):
        try:
            self._icon = tk.PhotoImage(file=asset("app.png"))
            self.iconphoto(True, self._icon)
        except tk.TclError:
            pass                                      # cosmetic: never stop the program over a missing icon

    def _build(self):
        self.side = ttk.Frame(self, style="Side.TFrame", width=int(196 * self.scale))
        self.side.pack(side="left", fill="y")
        self.side.pack_propagate(False)
        ttk.Label(self.side, text="Research and\nPhD Applications", style="Side.TLabel").pack(anchor="w", padx=16, pady=(18, 16))
        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True)
        self.heading = ttk.Label(main, text="", style="Title.TLabel")
        self.heading.pack(anchor="w", padx=18, pady=(14, 8))
        self.holder = ttk.Frame(main)
        self.holder.pack(fill="both", expand=True, padx=18)
        self.status_var = tk.StringVar(value="Ready. All data stays on this computer.")
        ttk.Label(main, textvariable=self.status_var, style="Muted.TLabel").pack(anchor="w", padx=18, pady=6)
        self.views, self.nav = {}, {}
        for cls in VIEWS:
            btn = ttk.Button(self.side, text=cls.title, style="Nav.TButton", command=lambda t=cls.title: self.navigate(t))
            btn.pack(fill="x")
            self.nav[cls.title] = btn
        ttk.Label(self.side, text="Version %s" % __version__, style="SideMuted.TLabel").pack(side="bottom", anchor="w", padx=16, pady=10)
        self.current = None

    def view(self, title):
        """Screens are created when first opened, so the program starts quickly."""
        if title not in self.views:
            cls = next(c for c in VIEWS if c.title == title)
            self.views[title] = cls(self.holder, self)
        return self.views[title]

    def navigate(self, title):
        if self.current and self.current in self.views:
            cur = self.views[self.current]
            if hasattr(cur, "commit") and cur.commit() is False:
                return                                # invalid entry: stay and let the user fix it
            cur.pack_forget()
        view = self.view(title)
        view.pack(fill="both", expand=True)
        self.current = title
        self.heading.configure(text=title)
        for name, btn in self.nav.items():
            btn.configure(style="NavOn.TButton" if name == title else "Nav.TButton")
        view.refresh()

    def open_record(self, source, rid):
        if source not in SOURCE_VIEW:
            return
        title = SOURCE_VIEW[source]
        if source == "requirement":
            rid = self.store.get("requirement", rid)["program_id"]
        self.navigate(title)
        view = self.views[title]
        target = {"letter": getattr(view, "letters", None), "task": getattr(view, "tasks", None),
                  "test": getattr(view, "tests", None)}.get(source) or view.view
        target.select(rid)

    def status(self, text):
        self.status_var.set(text)

    def commit_all(self):
        return all(v.commit() is not False for v in self.views.values() if hasattr(v, "commit"))

    def reset_selection(self):
        """After a restore, forget open records that may no longer exist and rebuild all screens."""
        for v in list(self.views.values()):
            v.destroy()
        self.views, self.current = {}, None
        self.navigate("Profile and data")

    def set_theme(self, name):
        if not self.commit_all():
            return
        self.store.set_setting("theme", name)
        self.theme = name
        self.colors = apply_theme(self, name)
        keep = self.current
        for v in list(self.views.values()):
            v.destroy()
        self.views, self.current = {}, None
        self.navigate(keep)

    def _callback_error(self, exc, val, tb):
        import traceback
        text = "".join(traceback.format_exception(exc, val, tb))
        if sys.stderr:                  # None in the windowed .exe
            sys.stderr.write(text)
        self.last_error = text
        messagebox.showerror(APP_NAME, "Something went wrong, but your saved data is safe.\n\n%s" % val, parent=self)

    def quit_app(self):
        if not self.commit_all() and not messagebox.askyesno(
                APP_NAME, "Some changes could not be saved. Quit anyway?", parent=self):
            return
        self.store.close()
        self.destroy()


def dpi_aware():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def run(path=None, start="Dashboard", theme=None):
    dpi_aware()
    App(Store(path or default_path()), start, theme).mainloop()
    return 0
