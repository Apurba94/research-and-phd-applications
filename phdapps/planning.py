"""Deadlines, agenda, application readiness and risk alerts, ranking, schedules and budgets."""
import datetime

from .schema import ACTIVE_STATUS, CLOSED_STATUS, ENTITIES
from .store import parse_date, today as _today

SUBMITTED = ("Submitted", "Under review", "Interview", "Offer", "Accepted")
LETTER_LEAD_DAYS = 21
ALERT_ORDER = {"danger": 0, "warning": 1, "info": 2}


def _days(n):
    return "1 day" if n == 1 else "%d days" % n


def days_until(day, ref=None):
    d = parse_date(day)
    return (d - parse_date(ref or _today())).days if d else None


def urgency(days):
    if days is None:
        return "none"
    if days < 0:
        return "overdue"
    if days <= 7:
        return "urgent"
    if days <= 30:
        return "soon"
    return "later"


def agenda(store, ref=None, horizon=None, include_overdue=True):
    """Every dated obligation in one list: dicts with day, days, kind, title, urgency, source, id."""
    ref = ref or _today()
    items = []

    def add(day, kind, title, source, rid):
        d = days_until(day, ref)
        if d is None or (d < 0 and not include_overdue) or (horizon is not None and d > horizon):
            return
        items.append({"day": day, "days": d, "kind": kind, "title": title, "urgency": urgency(d), "source": source,
                      "id": rid})
    for p in store.list("program"):
        if p["status"] in ACTIVE_STATUS:
            add(p["deadline"], "Deadline", "%s - %s" % (p["university"], p["programme"]), "program", p["id"])
    for r in store.list("requirement", "done=0"):
        add(r["due"], "Checklist", "%s (%s)" % (r["title"], store.label("program", r["program_id"])), "requirement",
            r["id"])
    for f in store.list("funding"):
        if f["status"] in ("Researching", "Preparing"):
            add(f["deadline"], "Funding", f["name"], "funding", f["id"])
    for s in store.list("supervisor"):
        if s["status"] not in ("Declined",):
            add(s["next_followup"], "Follow-up", s["name"], "supervisor", s["id"])
    for l in store.list("letter"):
        if l["status"] != "Submitted":
            add(l["due"], "Letter", "%s for %s" % (store.label("referee", l["referee_id"]),
                                                   store.label("program", l["program_id"])), "letter", l["id"])
    for t in store.list("task", "done=0"):
        add(t["due"], "Task", t["title"], "task", t["id"])
    for t in store.list("test"):
        add(t["expires"], "Test expires", "%s %s" % (t["name"], t["score"] or ""), "test", t["id"])
    for m in store.list("milestone"):
        if (m["progress"] or 0) < 100:
            add(m["end"], "Milestone", m["title"], "milestone", m["id"])
    return sorted(items, key=lambda i: (i["day"], i["kind"], i["title"]))


def month_grid(year, month):
    """Weeks (Monday first) of date objects or None for the days outside the month."""
    first = datetime.date(year, month, 1)
    nxt = datetime.date(year + month // 12, month % 12 + 1, 1)
    weeks, week = [], [None] * first.weekday()
    d = first
    while d < nxt:
        week.append(d)
        if len(week) == 7:
            weeks.append(week)
            week = []
        d += datetime.timedelta(days=1)
    if week:
        weeks.append(week + [None] * (7 - len(week)))
    return weeks


# ---------------- readiness ----------------
def readiness(store, program_id, ref=None):
    """0-100 score and the breakdown of what is finished and missing for one application."""
    p = store.get("program", program_id)
    if p["status"] in SUBMITTED:
        return {"score": 100, "parts": [("Submitted", 1, 1)], "missing": []}
    parts, missing = [], []
    reqs = store.list("requirement", "program_id=?", (program_id,))
    if reqs:
        done = sum(1 for r in reqs if r["done"])
        parts.append(("Checklist", done, len(reqs)))
        missing += ["Checklist: " + r["title"] for r in reqs if not r["done"]]
    letters = store.list("letter", "program_id=?", (program_id,))
    if letters:
        done = sum(1 for l in letters if l["status"] == "Submitted")
        parts.append(("Reference letters", done, len(letters)))
        missing += ["Letter from " + store.label("referee", l["referee_id"]) for l in letters
                    if l["status"] != "Submitted"]
    else:
        parts.append(("Reference letters", 0, 1))
        missing.append("No referees assigned")
    docs = store.list("document", "program_id=? AND body IS NOT NULL AND TRIM(body) != ''", (program_id,))
    kinds = {d["kind"] for d in docs}
    needed = ["Statement of Purpose", "CV"]
    have = sum(1 for k in needed if k in kinds or _generic_doc(store, k))
    parts.append(("Core documents", have, len(needed)))
    missing += ["Document: " + k for k in needed if k not in kinds and not _generic_doc(store, k)]
    sup = store.list("supervisor", "program_id=?", (program_id,))
    if sup:
        pos = any(s["status"] in ("Replied", "Positive", "Meeting scheduled") for s in sup)
        parts.append(("Supervisor contact", 1 if pos else 0, 1))
        if not pos:
            missing.append("No supervisor response yet")
    done = sum(x[1] / x[2] for x in parts)
    return {"score": int(round(100 * done / len(parts))), "parts": parts, "missing": missing}


def _generic_doc(store, kind):
    return store.count("document", "kind=? AND program_id IS NULL AND TRIM(COALESCE(body, '')) != ''", (kind,)) > 0


def alerts(store, ref=None):
    """Problems worth attention, most severe first: dicts with level, message, source, id."""
    ref = ref or _today()
    out = []

    def add(level, message, source=None, rid=None):
        out.append({"level": level, "message": message, "source": source, "id": rid})
    tests = store.list("test")
    for p in store.list("program"):
        label = "%s - %s" % (p["university"], p["programme"])
        d = days_until(p["deadline"], ref)
        if p["status"] in ACTIVE_STATUS and d is not None:
            if d < 0:
                add("danger", "%s: deadline passed %s ago and it is not submitted" % (label, _days(-d)), "program",
                    p["id"])
            else:
                score = readiness(store, p["id"], ref)["score"]
                if d <= 14 and score < 70:
                    add("danger", "%s: %s left, only %d%% ready" % (label, _days(d), score), "program", p["id"])
                elif d <= 30 and score < 40:
                    add("warning", "%s: %s left, only %d%% ready" % (label, _days(d), score), "program", p["id"])
                for l in store.list("letter", "program_id=?", (p["id"],)):
                    if l["status"] == "Not requested" and d <= LETTER_LEAD_DAYS:
                        add("danger", "%s: ask %s for a letter now, %s left" % (
                            label, store.label("referee", l["referee_id"]), _days(d)), "letter", l["id"])
                for t in tests:
                    if t["expires"] and p["deadline"] > t["expires"]:
                        add("warning", "%s: your %s expires before this deadline" % (label, t["name"]), "test", t["id"])
        if p["status"] == "Offer" and p["decision_on"] and days_until(p["decision_on"], ref) is not None \
                and days_until(p["decision_on"], ref) <= 7:
            add("warning", "%s: decide on the offer by %s" % (label, p["decision_on"]), "program", p["id"])
    for s in store.list("supervisor"):
        d = days_until(s["next_followup"], ref)
        if d is not None and d < 0 and s["status"] in ("Contacted", "No reply"):
            add("warning", "Follow-up with %s is %s overdue" % (s["name"], _days(-d)), "supervisor", s["id"])
        if s["status"] == "Contacted" and not s["next_followup"] and days_until(s["last_contact"], ref) is not None \
                and days_until(s["last_contact"], ref) <= -14:
            add("info", "%s has not replied for %d days" % (s["name"], -days_until(s["last_contact"], ref)),
                "supervisor", s["id"])
    for f in store.list("funding"):
        d = days_until(f["deadline"], ref)
        if d is not None and 0 <= d <= 14 and f["status"] in ("Researching", "Preparing"):
            add("warning", "Funding %s closes in %s" % (f["name"], _days(d)), "funding", f["id"])
    for t in store.list("task", "done=0 AND priority='High'"):
        d = days_until(t["due"], ref)
        if d is not None and d < 0:
            add("warning", "High-priority task overdue: %s" % t["title"], "task", t["id"])
    return sorted(out, key=lambda a: ALERT_ORDER[a["level"]])


def ranked_applications(store, ref=None):
    """Active applications, best use of your time first: fit, priority, funding and time pressure."""
    ref = ref or _today()
    out = []
    for p in store.list("program"):
        if p["status"] not in ACTIVE_STATUS:
            continue
        d = days_until(p["deadline"], ref)
        if d is not None and d < 0:
            continue
        score = 12.0 * (p["fit"] or 3)
        score += {"High": 20, "Medium": 10, "Low": 0}.get(p["priority"], 10)
        score += 15 if p["funded"] else 0
        if d is not None:
            score += max(0.0, 25.0 - d / 3.0)
        ready = readiness(store, p["id"], ref)["score"]
        out.append({"program": p, "score": round(score, 1), "days": d, "ready": ready})
    return sorted(out, key=lambda x: -x["score"])


def pipeline(store):
    counts = {s: 0 for s in ENTITIES["program"].field("status").choices}
    for p in store.list("program"):
        counts[p["status"]] += 1
    return counts


def outcome_stats(store):
    rows = store.list("program")
    decided = [p for p in rows if p["status"] in ("Offer", "Accepted", "Rejected")]
    offers = sum(1 for p in decided if p["status"] != "Rejected")
    return {"total": len(rows), "submitted": sum(1 for p in rows if p["status"] in SUBMITTED + ("Rejected",)),
            "decided": len(decided), "offers": offers,
            "offer_rate": offers / len(decided) if decided else None,
            "open": sum(1 for p in rows if p["status"] not in CLOSED_STATUS)}


# ---------------- schedule generators ----------------
BACKWARD_PLAN = [
    (84, "Shortlist supervisors and read their recent papers"),
    (77, "Send first emails to potential supervisors"),
    (70, "Draft the research proposal"),
    (63, "Ask referees and share your CV and proposal with them"),
    (56, "Draft the statement of purpose"),
    (42, "Get feedback on the proposal and statement"),
    (28, "Order transcripts and certified translations"),
    (21, "Send referees the submission links"),
    (14, "Tailor documents to this programme"),
    (7, "Proofread everything and complete the online form"),
    (3, "Submit and keep the confirmation"),
]


def backward_plan(deadline, ref=None):
    """(due date, task) pairs counted back from a deadline; steps already in the past are clamped to `ref`."""
    d = parse_date(deadline)
    if d is None:
        raise ValueError("a deadline is needed to plan backwards")
    start = parse_date(ref or _today())
    return [(max(d - datetime.timedelta(days=n), start).isoformat(), t) for n, t in BACKWARD_PLAN]


def add_backward_plan(store, program_id, ref=None):
    p = store.get("program", program_id)
    plan = backward_plan(p["deadline"], ref)
    return [store.insert("requirement", program_id=program_id, title=t, due=d) for d, t in plan]


PHD_PLAN = [
    # (start month, length in months, title, category)
    (0, 3, "Induction and supervision agreement", "Other"),
    (0, 9, "Systematic literature review", "Literature"),
    (2, 8, "Research training and coursework", "Coursework"),
    (6, 6, "Full research proposal and methodology", "Proposal"),
    (10, 3, "Ethics approval", "Ethics"),
    (12, 1, "First-year progression review", "Proposal"),
    (12, 12, "Data collection / main study 1", "Data"),
    (20, 8, "Analysis of study 1", "Analysis"),
    (24, 6, "First journal paper", "Publication"),
    (24, 12, "Main study 2", "Data"),
    (30, 2, "Conference presentation", "Publication"),
    (34, 6, "Second journal paper", "Publication"),
    (36, 10, "Thesis writing", "Thesis"),
    (45, 2, "Thesis revision with supervisors", "Thesis"),
    (47, 1, "Submission and viva preparation", "Viva"),
]


def add_months(day, months):
    y = day.year + (day.month - 1 + months) // 12
    m = (day.month - 1 + months) % 12 + 1
    nxt = datetime.date(y + m // 12, m % 12 + 1, 1)
    return datetime.date(y, m, min(day.day, (nxt - datetime.timedelta(days=1)).day))


def phd_plan(start, years=4):
    """Standard PhD milestones scaled to `years`; returns dicts ready for the milestone entity."""
    s = parse_date(start)
    if s is None:
        raise ValueError("start must be YYYY-MM-DD")
    scale = years * 12 / 48.0
    out = []
    for m0, length, title, cat in PHD_PLAN:
        a = add_months(s, int(round(m0 * scale)))
        b = add_months(s, int(round((m0 + length) * scale)))
        out.append({"title": title, "category": cat, "start": a.isoformat(),
                    "end": max(b, a + datetime.timedelta(days=1)).isoformat(), "progress": 0})
    return out


def timeline_status(store, ref=None):
    """Overall time and work progress of the PhD plan."""
    ms = store.list("milestone")
    if not ms:
        return None
    ref_d = parse_date(ref or _today())
    start = min(parse_date(m["start"]) for m in ms)
    end = max(parse_date(m["end"]) for m in ms)
    span = max(1, (end - start).days)
    weights = [max(1, (parse_date(m["end"]) - parse_date(m["start"])).days) for m in ms]
    work = sum(w * (m["progress"] or 0) for w, m in zip(weights, ms)) / (100.0 * sum(weights))
    time_used = min(1.0, max(0.0, (ref_d - start).days / span))
    late = [m for m in ms if parse_date(m["end"]) < ref_d and (m["progress"] or 0) < 100]
    return {"start": start.isoformat(), "end": end.isoformat(), "time": time_used, "work": work, "late": late}


# ---------------- budget ----------------
def budget(store, rates=None, base=None):
    """Totals per currency, and in the base currency when rates {CUR: units of base per 1 CUR} are given."""
    rates = rates or {}
    base = base or store.get_setting("base_currency") or "USD"
    totals, paid = {}, {}
    missing = set()

    def add(cur, amount, is_paid):
        cur = (cur or base).upper()
        totals[cur] = totals.get(cur, 0.0) + amount
        if is_paid:
            paid[cur] = paid.get(cur, 0.0) + amount
    for p in store.list("program"):
        if p["fee"] and p["status"] != "Withdrawn":
            add(p["currency"], p["fee"], p["status"] in SUBMITTED + ("Rejected",))
    for c in store.list("cost"):
        add(c["currency"], c["amount"], c["paid"])

    def convert(d):
        total = 0.0
        for cur, amount in d.items():
            if cur == base:
                total += amount
            elif cur in rates:
                total += amount * rates[cur]
            else:
                missing.add(cur)
        return total
    return {"base": base, "totals": totals, "paid": paid, "total_base": convert(totals), "paid_base": convert(paid),
            "missing_rates": sorted(missing)}


def writing_stats(store, ref=None, days=30):
    """Minutes per activity and per day over the last `days` days, with the current daily streak."""
    ref_d = parse_date(ref or _today())
    since = (ref_d - datetime.timedelta(days=days - 1)).isoformat()
    by_kind, by_day = {}, {}
    logged = set()
    for row in store.list("log"):
        logged.add(row["day"])
        if since <= row["day"] <= ref_d.isoformat():
            m = row["minutes"] or 0
            by_kind[row["kind"]] = by_kind.get(row["kind"], 0) + m
            by_day[row["day"]] = by_day.get(row["day"], 0) + m
    streak = 0
    d = ref_d if ref_d.isoformat() in logged else ref_d - datetime.timedelta(days=1)
    while d.isoformat() in logged:
        streak += 1
        d -= datetime.timedelta(days=1)
    return {"by_kind": by_kind, "by_day": by_day, "total": sum(by_kind.values()), "streak": streak}
