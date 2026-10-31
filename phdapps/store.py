"""SQLite persistence with validation, version history for documents, backup and restore."""
import datetime
import json
import os
import sqlite3

from .schema import ENTITIES

TYPES = {"text": "TEXT", "long": "TEXT", "date": "TEXT", "choice": "TEXT", "number": "REAL", "int": "INTEGER",
         "bool": "INTEGER", "ref": "INTEGER"}
SCHEMA_VERSION = 1


class ValidationError(Exception):
    pass


def today():
    return datetime.date.today().isoformat()


def parse_date(text):
    try:
        return datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def default_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "ResearchPhDApplications")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "data.sqlite3")


class Store:
    def __init__(self, path=":memory:"):
        self.path = path
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create()

    def _create(self):
        for e in ENTITIES.values():
            cols = ["id INTEGER PRIMARY KEY"]
            for f in e.fields:
                col = "%s %s" % (f.name, TYPES[f.kind])
                if f.kind == "ref":
                    action = "CASCADE" if f.required else "SET NULL"
                    col += " REFERENCES %s(id) ON DELETE %s" % (f.ref, action)
                cols.append(col)
            self.conn.execute('CREATE TABLE IF NOT EXISTS "%s" (%s)' % (e.name, ", ".join(cols)))
            have = {r["name"] for r in self.conn.execute('PRAGMA table_info("%s")' % e.name)}
            for f in e.fields:                     # forward-compatible: new fields appear in old databases
                if f.name not in have:
                    self.conn.execute('ALTER TABLE "%s" ADD COLUMN %s %s' % (e.name, f.name, TYPES[f.kind]))
        self.conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        self.conn.execute("CREATE TABLE IF NOT EXISTS document_version (id INTEGER PRIMARY KEY, "
                          "document_id INTEGER NOT NULL REFERENCES document(id) ON DELETE CASCADE, "
                          "saved_at TEXT NOT NULL, note TEXT, body TEXT)")
        self.conn.execute("INSERT OR IGNORE INTO settings VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        self.conn.commit()

    def close(self):
        self.conn.commit()
        self.conn.close()

    # ---- settings ----
    def get_setting(self, key, default=""):
        r = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r and r["value"] is not None else default

    def set_setting(self, key, value):
        self.conn.execute("INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          (key, value))
        self.conn.commit()

    def profile(self):
        return {r["key"]: r["value"] for r in self.conn.execute("SELECT key, value FROM settings")}

    # ---- generic CRUD ----
    def clean(self, entity, data, partial=False):
        e = ENTITIES[entity]
        out = {}
        for f in e.fields:
            if f.name not in data:
                if partial:
                    continue
                value = f.default
            else:
                value = data[f.name]
            if f.kind == "bool" and value in (None, ""):
                value = 0
            if isinstance(value, str):
                value = value.strip() if f.kind != "long" else value
            if value == "":
                value = None
            if value is None:
                if f.required:
                    raise ValidationError("%s is required" % f.label)
                out[f.name] = None
                continue
            try:
                if f.kind == "date":
                    if parse_date(str(value)) is None:
                        raise ValidationError("%s must be a date as YYYY-MM-DD" % f.label)
                    value = parse_date(str(value)).isoformat()
                elif f.kind == "number":
                    value = float(value)
                elif f.kind in ("int", "ref"):
                    value = int(float(value))
                elif f.kind == "bool":
                    value = 1 if value in (1, True, "1", "true", "True", "yes") else 0
                elif f.kind == "choice" and value not in f.choices:
                    raise ValidationError("%s must be one of: %s" % (f.label, ", ".join(f.choices)))
            except (TypeError, ValueError):
                raise ValidationError("%s has an invalid value: %r" % (f.label, value))
            out[f.name] = value
        return out

    def insert(self, entity, **data):
        row = self.clean(entity, data)
        keys = list(row)
        cur = self.conn.execute('INSERT INTO "%s" (%s) VALUES (%s)' % (entity, ", ".join(keys),
                                                                      ", ".join("?" * len(keys))),
                                [row[k] for k in keys])
        self.conn.commit()
        return cur.lastrowid

    def update(self, entity, rid, **data):
        row = self.clean(entity, data, partial=True)
        if not row:
            return
        self.conn.execute('UPDATE "%s" SET %s WHERE id=?' % (entity, ", ".join("%s=?" % k for k in row)),
                          list(row.values()) + [rid])
        self.conn.commit()

    def delete(self, entity, rid):
        self.conn.execute('DELETE FROM "%s" WHERE id=?' % entity, (rid,))
        self.conn.commit()

    def get(self, entity, rid):
        r = self.conn.execute('SELECT * FROM "%s" WHERE id=?' % entity, (rid,)).fetchone()
        return dict(r) if r else None

    def list(self, entity, where=None, params=(), order=None):
        sql = 'SELECT * FROM "%s"' % entity
        if where:
            sql += " WHERE " + where
        sql += " ORDER BY " + (order or ENTITIES[entity].order)
        return [dict(r) for r in self.conn.execute(sql, params)]

    def count(self, entity, where=None, params=()):
        sql = 'SELECT COUNT(*) FROM "%s"' % entity + (" WHERE " + where if where else "")
        return self.conn.execute(sql, params).fetchone()[0]

    def search(self, entity, text):
        """Case-insensitive search across the text columns of an entity."""
        e = ENTITIES[entity]
        cols = [f.name for f in e.fields if f.kind in ("text", "long", "choice")]
        rows = self.list(entity)
        words = text.lower().split()
        return [r for r in rows
                if all(any(w in str(r.get(c) or "").lower() for c in cols) for w in words)]

    def label(self, entity, rid):
        """Short human label for a row, used by reference fields."""
        r = self.get(entity, rid) if rid else None
        if not r:
            return ""
        if entity == "program":
            return "%s - %s" % (r["university"], r["programme"])
        return str(r.get(ENTITIES[entity].title_field) or "#%d" % rid)

    def choices(self, entity):
        return [(r["id"], self.label(entity, r["id"])) for r in self.list(entity)]

    # ---- documents with version history ----
    def save_document(self, doc_id, body, note=None):
        """Store new text; the previous text is kept as a version (no-op when unchanged)."""
        cur = self.get("document", doc_id)
        if cur is None:
            raise ValidationError("document no longer exists")
        if (cur["body"] or "") == body:
            return False
        if cur["body"]:
            self.conn.execute("INSERT INTO document_version (document_id, saved_at, note, body) VALUES (?,?,?,?)",
                              (doc_id, datetime.datetime.now().isoformat(timespec="seconds"), note, cur["body"]))
        self.conn.execute("UPDATE document SET body=?, updated=? WHERE id=?", (body, today(), doc_id))
        self.conn.commit()
        return True

    def versions(self, doc_id):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM document_version WHERE document_id=? ORDER BY id DESC", (doc_id,))]

    def restore_version(self, version_id):
        v = self.conn.execute("SELECT * FROM document_version WHERE id=?", (version_id,)).fetchone()
        if v is None:
            raise ValidationError("version not found")
        self.save_document(v["document_id"], v["body"], "before restore")
        return v["document_id"]

    # ---- backup ----
    def dump(self):
        data = {"app": "Research and PhD Applications", "schema": SCHEMA_VERSION,
                "settings": self.profile(), "document_version": [
                    dict(r) for r in self.conn.execute("SELECT * FROM document_version")]}
        for name in ENTITIES:
            data[name] = [dict(r) for r in self.conn.execute('SELECT * FROM "%s"' % name)]
        return data

    def backup(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.dump(), fh, indent=1, ensure_ascii=False)
        return path

    def restore(self, path):
        """Replace everything with a JSON backup, inside one transaction."""
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if data.get("app") != "Research and PhD Applications":
            raise ValidationError("not a backup of this application")
        # parents before children so that foreign keys hold while inserting
        order = ["program", "supervisor", "referee", "document", "reference", "milestone", "test", "funding",
                 "requirement", "message", "letter", "task", "log", "cost"]
        with self.conn:
            self.conn.execute("PRAGMA defer_foreign_keys = ON")
            self.conn.execute("DELETE FROM document_version")
            for name in reversed(order):
                self.conn.execute('DELETE FROM "%s"' % name)
            self.conn.execute("DELETE FROM settings")
            for name in order:
                for row in data.get(name, []):
                    keys = [k for k in row if k == "id" or k in {f.name for f in ENTITIES[name].fields}]
                    self.conn.execute('INSERT INTO "%s" (%s) VALUES (%s)' % (name, ", ".join(keys),
                                                                            ", ".join("?" * len(keys))),
                                      [row[k] for k in keys])
            for row in data.get("document_version", []):
                self.conn.execute("INSERT INTO document_version (id, document_id, saved_at, note, body) "
                                  "VALUES (?,?,?,?,?)", (row["id"], row["document_id"], row["saved_at"],
                                                         row.get("note"), row.get("body")))
            for k, v in data.get("settings", {}).items():
                self.conn.execute("INSERT INTO settings VALUES (?, ?)", (k, v))
