"""Entry point. --demo opens a throw-away database with sample data; --selftest checks every screen and exits."""
import argparse
import os
import sys
import tempfile


def selftest():
    """Open every screen on a temporary database. Exit code 0 means the program works on this machine."""
    from .exports import load_sample
    from .gui.app import VIEWS, App
    from .store import Store
    folder = tempfile.mkdtemp(prefix="phdapps-selftest-")
    store = Store(os.path.join(folder, "selftest.sqlite3"))
    load_sample(store)
    app = App(store)
    errors = []
    app.report_callback_exception = lambda exc, val, tb: errors.append(repr(val))
    app.update()
    for cls in VIEWS:
        app.navigate(cls.title)
        app.update()
    app.store.close()
    app.destroy()
    if errors:
        raise SystemExit("selftest failed: %s" % errors[0])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="Research and PhD Applications")
    ap.add_argument("--data", help="use this database file")
    ap.add_argument("--demo", action="store_true", help="open a temporary copy filled with sample data")
    ap.add_argument("--selftest", action="store_true", help="open every screen, then exit")
    ap.add_argument("--open", default="Dashboard", help="screen to show first")
    ap.add_argument("--theme", choices=["Light", "Dark"], help="colour theme for this run")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    from .gui.app import run
    path = args.data
    if args.demo:
        from .exports import load_sample
        from .store import Store
        path = os.path.join(tempfile.mkdtemp(prefix="phdapps-demo-"), "demo.sqlite3")
        s = Store(path)
        load_sample(s)
        s.close()
    return run(path, args.open, args.theme)


if __name__ == "__main__":
    sys.exit(main())
