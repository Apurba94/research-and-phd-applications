"""Exports: iCalendar, CSV, a printable HTML report and sample data for a first look at the app."""
import csv
import datetime
import html
import zipfile
from xml.sax.saxutils import escape as xml_escape

from . import planning
from .schema import ENTITIES
from .store import today


def _ics_escape(text):
    return str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line):
    """RFC 5545: lines over 75 octets continue on the next line, indented by one space."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > 74:
            out.append(cur)
            cur, size = " ", 1
        cur += ch
        size += n
    return "\r\n".join(out + [cur])


def to_ics(items, stamp=None):
    """All-day calendar events from agenda items, with a reminder 7 days before."""
    stamp = stamp or datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Research and PhD Applications//EN", "CALSCALE:GREGORIAN"]
    for it in items:
        day = it["day"].replace("-", "")
        end = (datetime.date.fromisoformat(it["day"]) + datetime.timedelta(days=1)).strftime("%Y%m%d")
        lines += ["BEGIN:VEVENT", "UID:%s-%s-%s@research-phd-applications" % (it["source"], it["id"], day),
                  "DTSTAMP:%s" % stamp, "DTSTART;VALUE=DATE:%s" % day, "DTEND;VALUE=DATE:%s" % end,
                  "SUMMARY:%s" % _ics_escape("%s: %s" % (it["kind"], it["title"])),
                  "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:%s" % _ics_escape(it["title"]), "TRIGGER:-P7D",
                  "END:VALARM", "END:VEVENT"]
    return "\r\n".join(_fold(l) for l in lines + ["END:VCALENDAR"]) + "\r\n"


def export_ics(store, path):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(to_ics(planning.agenda(store, include_overdue=False)))
    return path


def export_csv(store, entity, path):
    e = ENTITIES[entity]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow([f.label for f in e.fields])
        for row in store.list(entity):
            w.writerow([store.label(f.ref, row[f.name]) if f.kind == "ref" else
                        ("" if row[f.name] is None else row[f.name]) for f in e.fields])
    return path


def export_document(text, path):
    """Write text as .docx (a minimal valid Word file, stdlib only) or as plain text for any other extension."""
    if not path.lower().endswith(".docx"):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path
    paras = "".join('<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % xml_escape(line)
                    for line in text.split("\n"))
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org'
                '/wordprocessingml/2006/main"><w:body>%s<w:sectPr/></w:body></w:document>' % paras)
    types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/'
             '2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType='
             '"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", document)
    return path


def html_report(store, ref=None):
    ref = ref or today()
    esc = html.escape
    profile = store.profile()
    rows = []
    for x in planning.ranked_applications(store, ref):
        p = x["program"]
        rows.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d%%</td><td>%s</td></tr>" % (
            esc(p["university"]), esc(p["programme"]), esc(p["deadline"] or "-"),
            "-" if x["days"] is None else "%d" % x["days"], x["ready"], esc(p["status"])))
    alert_rows = "".join("<li class='%s'>%s</li>" % (a["level"], esc(a["message"])) for a in planning.alerts(store, ref))
    agenda_rows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (esc(i["day"]), esc(i["kind"]), esc(i["title"]))
                          for i in planning.agenda(store, ref, horizon=60, include_overdue=False))
    pipe = "".join("<li>%s: %d</li>" % (esc(k), v) for k, v in planning.pipeline(store).items() if v)
    return ("<!doctype html><html><head><meta charset='utf-8'><title>Application report</title><style>"
            "body{font-family:Segoe UI,sans-serif;max-width:900px;margin:2em auto;color:#222}"
            "table{border-collapse:collapse;width:100%%}td,th{border-bottom:1px solid #ddd;padding:6px;text-align:left}"
            ".danger{color:#b42318}.warning{color:#b54708}.info{color:#475467}</style></head><body>"
            "<h1>Application report</h1><p>%s, %s</p><h2>Alerts</h2><ul>%s</ul><h2>Pipeline</h2><ul>%s</ul>"
            "<h2>Active applications</h2><table><tr><th>University</th><th>Programme</th><th>Deadline</th><th>Days</th>"
            "<th>Ready</th><th>Status</th></tr>%s</table><h2>Next 60 days</h2><table><tr><th>Date</th><th>Type</th>"
            "<th>Item</th></tr>%s</table></body></html>" % (
                esc(profile.get("full_name", "")), esc(ref), alert_rows or "<li>None</li>", pipe or "<li>None</li>",
                "".join(rows), agenda_rows))


def load_sample(store, ref=None):
    """Clearly fictional demonstration records so that every screen can be explored before real data exists."""
    base = datetime.date.fromisoformat(ref or today())

    def day(n):
        return (base + datetime.timedelta(days=n)).isoformat()
    for k, v in {"full_name": "Sample Student", "email": "student@example.org", "degree": "MSc", "field": "Sociology",
                 "institution": "Example University", "topic": "Mobile money and household resilience",
                 "interests": "mobile money, household resilience, development economics, field experiments",
                 "base_currency": "USD"}.items():
        store.set_setting(k, v)
    a = store.insert("program", university="Sample State University", programme="PhD in Development Studies",
                     country="UK", deadline=day(18), status="Preparing", priority="High", fit=5, funded=1, fee=80,
                     currency="GBP", department="Global Development")
    b = store.insert("program", university="Example Institute of Technology", programme="PhD in Public Policy",
                     country="USA", deadline=day(52), status="Researching", priority="Medium", fit=4, fee=105)
    c = store.insert("program", university="Demo Graduate School", programme="Doctoral Programme in Economics",
                     country="Germany", deadline=day(-20), status="Submitted", priority="Medium", fit=3,
                     submitted_on=day(-25))
    planning.add_backward_plan(store, a, ref)
    s1 = store.insert("supervisor", name="Alex Sample", university="Sample State University", email="a.sample@example.org",
                      status="Contacted", last_contact=day(-9), next_followup=day(-1), program_id=a,
                      interests="mobile money, financial inclusion, field experiments in East Africa")
    store.insert("supervisor", name="Robin Example", university="Example Institute of Technology", program_id=b,
                 interests="public policy evaluation, social protection, cash transfers, household surveys")
    store.insert("supervisor", name="Sam Demo", university="Demo Graduate School",
                 interests="macroeconomic forecasting, monetary policy, time series")
    store.insert("message", supervisor_id=s1, day=day(-9), direction="Sent", subject="Prospective PhD student")
    r1 = store.insert("referee", name="Jo Reference", institution="Example University", email="j.reference@example.org",
                      relationship="MSc thesis supervisor")
    r2 = store.insert("referee", name="Lee Mentor", institution="Example University", relationship="Lecturer")
    store.insert("letter", referee_id=r1, program_id=a, status="Promised", requested_on=day(-12), due=day(14))
    store.insert("letter", referee_id=r2, program_id=a, status="Not requested", due=day(14))
    store.insert("funding", name="Sample Doctoral Scholarship", provider="Example Foundation", amount=25000, years=3,
                 deadline=day(10), status="Preparing", program_id=a)
    store.insert("test", name="IELTS", score="7.5", taken=day(-500), expires=day(230))
    store.insert("document", title="Master statement", kind="Statement of Purpose", word_limit=800, updated=day(-3),
                 body="I have always wanted to study mobile money. My MSc thesis analysed 2,400 households and found "
                      "that access changed savings behaviour. I want to test why, and whether the effect survives "
                      "shocks, in a field experiment at your centre.")
    store.insert("document", title="Academic CV", kind="CV", body="Sample Student\nEducation\nMSc, Example University",
                 updated=day(-3))
    store.insert("reference", citekey="suri2016long", title="The long-run poverty and gender impacts of mobile money",
                 authors="Suri, Tavneet; Jack, William", year=2016, venue="Science", volume="354", issue="6317",
                 pages="1288-1292", doi="10.1126/science.aah5309", status="Read", tags="mobile money, poverty")
    store.insert("task", title="Ask Lee Mentor for a reference letter", due=day(1), priority="High", program_id=a)
    store.insert("cost", label="Transcript courier", amount=40, program_id=a)
    store.insert("log", day=day(-1), kind="Writing", minutes=90, notes="Revised the proposal background")
    store.insert("log", day=day(0), kind="Reading", minutes=45, notes="Read two papers on mobile money")
    for m in planning.phd_plan(day(300), 4):
        store.insert("milestone", **m)
