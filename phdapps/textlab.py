"""Writing analysis and supervisor matching. Everything runs offline, on this computer."""
import math
import re
from collections import Counter

STOPWORDS = set("""a about above after again all also am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have having he her here
hers him his how i if in into is it its itself just me more most my myself no nor not now of off on once only or other
our ours out over own same she should so some such than that the their theirs them then there these they this those
through to too under until up very was we were what when where which while who whom why will with would you your
research study studies work using use used based new paper""".split())

CLICHES = ["since my childhood", "since i was a child", "from a young age", "ever since i can remember",
           "passion for", "passionate about", "i have always been", "i have always wanted", "dream of",
           "hard-working", "hardworking", "team player", "think outside the box", "fast learner",
           "quick learner", "highly motivated", "self-motivated", "world-class", "prestigious",
           "esteemed", "state of the art", "cutting-edge", "unique opportunity", "lifelong dream",
           "burning desire", "in today's world", "in this day and age", "it is a well-known fact"]
WEAK = ["very", "really", "quite", "somewhat", "basically", "actually", "literally", "a lot", "things", "stuff",
        "kind of", "sort of", "i think", "i feel", "i believe that", "in order to", "due to the fact that"]
SECTIONS = {
    "Research Proposal": ["title", "background", "literature", "research question", "aim", "objective", "method",
                          "timeline", "significance", "reference"],
    "Statement of Purpose": ["research", "experience", "why", "goal", "supervisor", "programme"],
    "Cover Letter": ["position", "experience", "skills", "contribution"],
}
UK_US = [("analyse", "analyze"), ("behaviour", "behavior"), ("centre", "center"), ("colour", "color"),
         ("favour", "favor"), ("labour", "labor"), ("modelling", "modeling"), ("organise", "organize"),
         ("programme", "program"), ("realise", "realize"), ("recognise", "recognize"), ("utilise", "utilize")]


def words(text):
    return re.findall(r"[A-Za-z][A-Za-z'’-]*", text)


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'(\d])", re.sub(r"\s+", " ", text.strip()))
    return [p for p in parts if words(p)]


def paragraphs(text):
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


def syllables(word):
    w = word.lower()
    w = re.sub(r"[^a-z]", "", w)
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    return max(1, len(re.findall(r"[aeiouy]{1,2}", w)))


def readability(text):
    ws, ss = words(text), sentences(text)
    if not ws or not ss:
        return {"flesch": None, "grade": None, "avg_sentence": 0.0}
    syl = sum(syllables(w) for w in ws)
    wps, spw = len(ws) / len(ss), syl / len(ws)
    return {"flesch": round(206.835 - 1.015 * wps - 84.6 * spw, 1),
            "grade": round(0.39 * wps + 11.8 * spw - 15.59, 1), "avg_sentence": round(wps, 1)}


def phrase_hits(text, phrases):
    low = text.lower()
    hits = []
    for p in phrases:
        n = len(re.findall(r"(?<![a-z])%s(?![a-z])" % re.escape(p), low))
        if n:
            hits.append((p, n))
    return hits


def passive_voice(text):
    return len(re.findall(r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?\w+(?:ed|en)\b", text, re.I))


def repeated_words(text, top=8):
    counts = Counter(w.lower() for w in words(text) if w.lower() not in STOPWORDS and len(w) > 3)
    n = max(1, sum(counts.values()))
    return [(w, c) for w, c in counts.most_common(top) if c >= 3 and c / n >= 0.01]


def i_starts(text):
    ss = sentences(text)
    return sum(1 for s in ss if re.match(r"I\b", s)), len(ss)


def long_sentences(text, limit=35):
    return [s for s in sentences(text) if len(words(s)) > limit]


def spelling_mix(text):
    low = set(w.lower() for w in words(text))
    uk = [a for a, b in UK_US if any(x.startswith(a) for x in low)]
    us = [b for a, b in UK_US if any(x == b or x.startswith(b + "s") or x.startswith(b + "ed") for x in low)]
    return uk, us


def analyze(text, kind=None, word_limit=None):
    """A full report on a piece of application writing: counts, readability, issues with concrete advice."""
    ws = words(text)
    rd = readability(text)
    report = {"words": len(ws), "sentences": len(sentences(text)), "paragraphs": len(paragraphs(text)),
              "characters": len(text), **rd, "issues": [], "section_missing": []}
    add = report["issues"].append
    if word_limit:
        over = len(ws) - word_limit
        if over > 0:
            add(("danger", "%d words over the limit of %d" % (over, word_limit)))
        elif len(ws) < 0.8 * word_limit:
            add(("info", "%d words of the %d allowed: you have room to say more" % (len(ws), word_limit)))
    for p, n in phrase_hits(text, CLICHES):
        add(("warning", 'Cliche: "%s" (x%d). Replace it with a specific example' % (p, n)))
    weak = phrase_hits(text, WEAK)
    if sum(n for _, n in weak) >= 3:
        add(("info", "Weak wording: %s" % ", ".join('"%s" x%d' % h for h in weak)))
    n_i, n_s = i_starts(text)
    if n_s >= 5 and n_i / n_s > 0.4:
        add(("warning", "%d of %d sentences start with \"I\". Vary the openings" % (n_i, n_s)))
    if rd["avg_sentence"] > 28:
        add(("warning", "Average sentence is %.0f words long: split the longest ones" % rd["avg_sentence"]))
    longs = long_sentences(text)
    if longs:
        add(("info", "%d sentence(s) over 35 words, e.g. \"%s...\"" % (len(longs), longs[0][:60])))
    if ws and passive_voice(text) / max(1, n_s) > 0.35:
        add(("info", "Frequent passive voice: state what you did"))
    for w, c in repeated_words(text):
        add(("info", 'Repeated word: "%s" (%d times)' % (w, c)))
    uk, us = spelling_mix(text)
    if uk and us:
        add(("warning", "Mixed spelling: British (%s) and American (%s)" % (", ".join(uk[:3]), ", ".join(us[:3]))))
    for m in re.finditer(r"\b(\w+)\s+\1\b", text, re.I):
        if m.group(1).lower() not in ("that", "had"):
            add(("warning", 'Doubled word: "%s"' % m.group(0)))
    for marker in re.findall(r"\[(?:[A-Z][A-Za-z ]+|TODO[^\]]*)\]|\{\{[^}]+\}\}|\bTODO\b|\bXXX\b", text):
        add(("danger", "Unfilled placeholder: %s" % marker))
    low = text.lower()
    for s in SECTIONS.get(kind, []):
        if s not in low:
            report["section_missing"].append(s)
    if report["section_missing"]:
        add(("warning", "Not covered yet: %s" % ", ".join(report["section_missing"])))
    return report


# ---------------- supervisor matching ----------------
def tokens(text):
    ws = [w.lower().replace("’", "'") for w in words(text or "")]
    ws = [w for w in ws if w not in STOPWORDS and len(w) > 2]
    bigrams = ["%s %s" % (a, b) for a, b in zip(ws, ws[1:])]
    return ws + bigrams


def tfidf_vectors(docs):
    toks = [Counter(tokens(d)) for d in docs]
    df = Counter(t for c in toks for t in c)
    n = len(docs)
    return [{t: (1 + math.log(f)) * (1 + math.log((1 + n) / (1 + df[t]))) for t, f in c.items()} for c in toks]


def cosine(a, b):
    if not a or not b:
        return 0.0
    dot = sum(v * b[t] for t, v in a.items() if t in b)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def match_supervisors(interests, supervisors):
    """Rank supervisors against your interests: [{'supervisor', 'score' 0-100, 'shared'}], best first."""
    docs = [interests] + [" ".join(filter(None, [s.get("interests"), s.get("notes")])) for s in supervisors]
    vecs = tfidf_vectors(docs)
    mine = vecs[0]
    out = []
    for s, v in zip(supervisors, vecs[1:]):
        shared = sorted((t for t in mine if t in v), key=lambda t: (" " not in t, -mine[t] * v[t]))
        out.append({"supervisor": s, "score": round(100 * cosine(mine, v), 1), "shared": shared[:6]})
    return sorted(out, key=lambda x: -x["score"])
