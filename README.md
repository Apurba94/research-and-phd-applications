# Research and PhD Applications

A private Windows desktop program for running PhD applications and the research around them. It
replaces the spreadsheet, the folder of drafts and the sticky notes with one application that knows
what is due, what is missing and where your time should go.

Everything stays on your computer in one SQLite file. The app has no account, no cloud and no
telemetry, and it never sends email.

**Run it:** download the `.exe` from the [Releases page](https://github.com/Apurba94/research-and-phd-applications/releases/latest) and double-click it. It needs no installation and no Python. If you build from source, it lands in `dist\`.

## What is inside

| Screen | What it does |
|---|---|
| **Dashboard** | Active applications, next deadline, what needs attention now, a ranking of where to spend your time (fit, priority, funding, time pressure), the next three weeks, pipeline |
| **Applications** | Every programme with status, deadline, fit, fee; a checklist per application; a readiness score that shows exactly what is missing; a 12-week plan counted back from the deadline |
| **Supervisors** | Contact tracking, follow-up dates, correspondence log, and offline matching of your interests against theirs (TF-IDF) |
| **Funding** | Scholarships and grants with amounts, deadlines and eligibility |
| **Referees** | Who writes which letter for which application, with status and due dates |
| **Emails** | Seven templates (first contact, follow-up, reference request, offers...) filled from your data, with a warning for anything still blank. Copy, open in your mail app, or log as sent |
| **Documents** | Statement, proposal, CV and cover-letter editor with templates, automatic version history, Word export and a live writing check |
| **Library** | References with BibTeX and RIS import/export, duplicate detection, APA, IEEE, Harvard and Vancouver formatting, and a check of the citations in your drafts |
| **Calendar** | All deadlines from every screen on one month view, with `.ics` export for Google, Outlook or Apple Calendar |
| **PhD timeline** | Gantt chart, generated plan for 2 to 8 years, progress against time used |
| **Tasks and log** | To-do list and research log with hours and streaks |
| **Budget** | Fees and costs across currencies, using exchange rates you enter |
| **Profile and data** | Your details, test scores with expiry warnings, JSON backup and restore, printable report, light and dark themes |

The writing check reports word limits, reading ease, cliches ("passionate about", "since my
childhood"), sentences that all start with "I", overlong sentences, passive voice, repeated and
doubled words, mixed British and American spelling, unfilled placeholders, and missing sections
for the document type.

The app warns you early about, for example, a referee not yet asked three weeks before a deadline, a
language test that expires before a deadline, an application that is close and not ready, an overdue
follow-up, and a funding deadline you are about to miss.

## Using it

1. Open **Profile and data**, fill in your profile, and add test scores.
2. To look around first, choose *Load sample data* on an empty database (the records are fictional),
   or start the program with `--demo`, which uses a temporary database and leaves your data alone.
3. Add applications, then supervisors, referees and funding. Everything else builds on these.

Your data is in `%APPDATA%\ResearchPhDApplications\data.sqlite3`. **Back up to a file** writes a
single JSON file containing everything, including document history.

Command-line options: `--demo`, `--data FILE`, `--open SCREEN`, `--theme Light|Dark`, `--selftest`.

## From source

```bash
python -m phdapps                              # run from source (Python 3.9+, standard library only)
python -m unittest discover -s tests -t .      # 42 tests, including GUI tests on a real window
python build_exe.py                            # builds dist/Research and PhD Applications.exe
```

`build_exe.py` makes a private `.venv`, installs PyInstaller there and draws the icon. The running
program uses only the standard library (Tkinter, SQLite).

## Layout

```
phdapps/schema.py         data model: tables, validation and forms all derive from it
phdapps/store.py          SQLite storage, document versions, backup and restore
phdapps/planning.py       agenda, readiness, alerts, ranking, schedules, budget
phdapps/bibliography.py   BibTeX, RIS, citation styles, duplicates, citation checker
phdapps/textlab.py        writing analysis and supervisor matching
phdapps/writing.py        email and document templates, merge fields
phdapps/exports.py        iCalendar, CSV, Word, HTML report, sample data
phdapps/gui/              the desktop interface
```

## Limits

* The readiness and ranking scores are planning aids built from what you enter, not predictions of
  admission.
* The writing check is rule-based. It catches common problems but does not judge your argument.
* Exchange rates are the ones you type in; nothing is fetched from the internet.
* The app does not read university websites or submit anything for you.
* Windows may show a SmartScreen warning the first time, because the program is not code-signed.

## License

MIT
