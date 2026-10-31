"""Reference management: BibTeX and RIS import/export, DOI handling, duplicates, citation styles, and a
checker that compares the citations in a text with the library."""
import re
from difflib import SequenceMatcher

RIS_TYPES = {"JOUR": "article", "BOOK": "book", "CHAP": "incollection", "CONF": "inproceedings", "CPAPER": "inproceedings",
             "THES": "thesis", "RPRT": "report", "GEN": "misc", "ELEC": "misc"}
RIS_BACK = {"article": "JOUR", "book": "BOOK", "incollection": "CHAP", "inproceedings": "CONF", "thesis": "THES",
            "report": "RPRT", "misc": "GEN"}
BIB_TYPES = {"phdthesis": "thesis", "mastersthesis": "thesis", "techreport": "report", "conference": "inproceedings",
             "inbook": "incollection", "online": "misc", "unpublished": "misc"}


def _strip_braces(text):
    text = re.sub(r"\\[`'\"^~=.]\{?([A-Za-z])\}?", r"\1", text)      # accents: \'e -> e
    text = re.sub(r"\\&", "&", text)
    return re.sub(r"\s+", " ", text.replace("{", "").replace("}", "")).strip()


def _entries(text):
    """Yield (type, key, body) for each BibTeX entry, matching braces so nested {} are safe."""
    pos = 0
    while True:
        m = re.compile(r"@(\w+)\s*([{(])").search(text, pos)
        if not m:
            return
        kind = m.group(1).lower()
        depth, i = 1, m.end()
        opener, closer = m.group(2), "}" if m.group(2) == "{" else ")"
        while i < len(text) and depth:
            if text[i] == opener:
                depth += 1
            elif text[i] == closer:
                depth -= 1
            i += 1
        pos = i
        if kind in ("comment", "preamble", "string"):
            continue
        body = text[m.end():i - 1]
        key, _, rest = body.partition(",")
        yield kind, key.strip(), rest


def _fields(body):
    out = {}
    i, n = 0, len(body)
    while i < n:
        m = re.compile(r"\s*,?\s*([\w-]+)\s*=\s*").match(body, i)
        if not m:
            break
        name = m.group(1).lower()
        i = m.end()
        if i >= n:
            break
        if body[i] == "{":
            depth, j = 1, i + 1
            while j < n and depth:
                depth += {"{": 1, "}": -1}.get(body[j], 0)
                j += 1
            value = body[i + 1:j - 1]
            i = j
        elif body[i] == '"':
            j = i + 1
            depth = 0
            while j < n and (body[j] != '"' or depth):
                depth += {"{": 1, "}": -1}.get(body[j], 0)
                j += 1
            value = body[i + 1:j]
            i = j + 1
        else:
            j = i
            while j < n and body[j] not in ",\n":
                j += 1
            value = body[i:j].strip()
            i = j
        out[name] = _strip_braces(value)
    return out


def split_authors(text):
    if not text:
        return []
    return [a.strip() for a in re.split(r"\s+and\s+|;", text) if a.strip()]


def parse_bibtex(text):
    refs = []
    for kind, key, body in _entries(text):
        f = _fields(body)
        if not f.get("title"):
            continue
        year = re.search(r"\d{4}", f.get("year", "") or f.get("date", ""))
        refs.append({"citekey": key, "rtype": BIB_TYPES.get(kind, kind if kind in RIS_BACK else "misc"),
                     "title": f["title"], "authors": "; ".join(split_authors(f.get("author", f.get("editor", "")))),
                     "year": int(year.group()) if year else None,
                     "venue": f.get("journal") or f.get("booktitle") or f.get("school") or f.get("institution"),
                     "volume": f.get("volume"), "issue": f.get("number"), "pages": (f.get("pages") or "").replace("--", "-") or None,
                     "publisher": f.get("publisher"), "doi": normalize_doi(f.get("doi")), "url": f.get("url"),
                     "abstract": f.get("abstract"), "tags": f.get("keywords")})
    return refs


def parse_ris(text):
    refs, cur, authors, spage = [], None, [], None
    for line in text.splitlines():
        m = re.match(r"^([A-Z][A-Z0-9])\s{2}-\s?(.*)$", line.strip())
        if not m:
            continue
        tag, value = m.group(1), m.group(2).strip()
        if tag == "TY":
            cur, authors, spage = {"rtype": RIS_TYPES.get(value, "misc")}, [], None
        elif cur is None:
            continue
        elif tag == "ER":
            cur["authors"] = "; ".join(authors)
            if cur.get("title"):
                refs.append(cur)
            cur = None
        elif tag in ("AU", "A1"):
            authors.append(value)
        elif tag in ("TI", "T1"):
            cur["title"] = value
        elif tag in ("JO", "JF", "T2", "BT"):
            cur.setdefault("venue", value)
        elif tag in ("PY", "Y1", "DA"):
            y = re.search(r"\d{4}", value)
            if y:
                cur.setdefault("year", int(y.group()))
        elif tag == "VL":
            cur["volume"] = value
        elif tag == "IS":
            cur["issue"] = value
        elif tag == "SP":
            spage = value
            cur["pages"] = value
        elif tag == "EP" and spage:
            cur["pages"] = "%s-%s" % (spage, value)
        elif tag == "DO":
            cur["doi"] = normalize_doi(value)
        elif tag == "UR":
            cur["url"] = value
        elif tag == "AB":
            cur["abstract"] = value
        elif tag == "PB":
            cur["publisher"] = value
        elif tag == "KW":
            cur["tags"] = ", ".join(filter(None, [cur.get("tags"), value]))
    return refs


def parse_references(text):
    """Detect the format of pasted or loaded reference data."""
    if re.search(r"^\s*@\w+\s*[{(]", text, re.M):
        return parse_bibtex(text)
    if re.search(r"^TY\s{2}-", text, re.M):
        return parse_ris(text)
    raise ValueError("this does not look like BibTeX or RIS")


def normalize_doi(doi):
    if not doi:
        return None
    m = re.search(r"10\.\d{4,9}/\S+", doi)
    return m.group().rstrip(".,;)").lower() if m else None


def _family(author):
    a = author.strip()
    if "," in a:
        return a.split(",", 1)[0].strip()
    return a.split()[-1] if a else ""


def _initials(author):
    a = author.strip()
    given = a.split(",", 1)[1] if "," in a else " ".join(a.split()[:-1])
    return " ".join(p[0].upper() + "." for p in re.split(r"[\s.-]+", given) if p)


def _author_parts(ref):
    return [a.strip() for a in (ref.get("authors") or "").split(";") if a.strip()]


def make_citekey(ref, taken=()):
    authors = _author_parts(ref)
    base = re.sub(r"\W", "", _family(authors[0])).lower() if authors else "anon"
    first = next((w for w in re.findall(r"[A-Za-z]+", ref.get("title") or "") if len(w) > 3), "")
    key = "%s%s%s" % (base, ref.get("year") or "nd", first.lower())
    out, n = key, 1
    while out in taken:
        n += 1
        out = "%s%s" % (key, chr(96 + n))
    return out


def to_bibtex(ref):
    kind = ref.get("rtype") or "misc"
    if kind == "thesis":
        kind = "phdthesis"
    elif kind == "report":
        kind = "techreport"
    venue_field = {"article": "journal", "inproceedings": "booktitle", "incollection": "booktitle",
                   "phdthesis": "school", "techreport": "institution"}.get(kind, "howpublished")
    pairs = [("author", " and ".join(_author_parts(ref))), ("title", ref.get("title")), (venue_field, ref.get("venue")),
             ("year", ref.get("year")), ("volume", ref.get("volume")), ("number", ref.get("issue")),
             ("pages", (ref.get("pages") or "").replace("-", "--") or None), ("publisher", ref.get("publisher")),
             ("doi", ref.get("doi")), ("url", ref.get("url"))]
    body = ",\n".join("  %s = {%s}" % (k, v) for k, v in pairs if v not in (None, ""))
    return "@%s{%s,\n%s\n}" % (kind, ref.get("citekey") or make_citekey(ref), body)


def to_ris(ref):
    lines = ["TY  - %s" % RIS_BACK.get(ref.get("rtype"), "GEN")]
    lines += ["AU  - %s" % a for a in _author_parts(ref)]
    for tag, key in (("TI", "title"), ("JO", "venue"), ("PY", "year"), ("VL", "volume"), ("IS", "issue"),
                     ("PB", "publisher"), ("DO", "doi"), ("UR", "url"), ("AB", "abstract")):
        if ref.get(key):
            lines.append("%s  - %s" % (tag, ref[key]))
    if ref.get("pages"):
        sp, _, ep = ref["pages"].partition("-")
        lines.append("SP  - %s" % sp)
        if ep:
            lines.append("EP  - %s" % ep)
    return "\n".join(lines + ["ER  - "])


def _names_apa(authors):
    names = ["%s, %s" % (_family(a), _initials(a)) if _initials(a) else _family(a) for a in authors]
    if len(names) > 20:
        return ", ".join(names[:19]) + ", ... " + names[-1]
    if len(names) > 1:
        return ", ".join(names[:-1]) + ", & " + names[-1]
    return names[0] if names else ""


def format_reference(ref, style="APA"):
    """A plain-text reference entry in APA 7, IEEE, Harvard or Vancouver style."""
    authors = _author_parts(ref)
    title, venue = (ref.get("title") or "").rstrip("."), ref.get("venue")
    year, vol, iss, pages = ref.get("year") or "n.d.", ref.get("volume"), ref.get("issue"), ref.get("pages")
    doi = "https://doi.org/%s" % ref["doi"] if ref.get("doi") else ref.get("url")
    if style == "APA":
        out = "%s (%s). %s." % (_names_apa(authors) or "Anonymous", year, title)
        if venue:
            out += " %s" % venue
            if vol:
                out += ", %s%s" % (vol, "(%s)" % iss if iss else "")
            if pages:
                out += ", %s" % pages
            out += "."
        elif ref.get("publisher"):
            out += " %s." % ref["publisher"]
        return out + (" %s" % doi if doi else "")
    if style == "IEEE":
        names = ["%s %s" % (_initials(a), _family(a)) if _initials(a) else _family(a) for a in authors]
        who = ", ".join(names[:-1]) + (" and " if len(names) > 1 else "") + names[-1] if names else "Anonymous"
        out = '%s, "%s,"' % (who, title)
        if venue:
            out += " %s" % venue
        if vol:
            out += ", vol. %s" % vol
        if iss:
            out += ", no. %s" % iss
        if pages:
            out += ", pp. %s" % pages
        return out + ", %s." % year + (" doi: %s." % ref["doi"] if ref.get("doi") else "")
    if style == "Harvard":
        names = ["%s, %s" % (_family(a), _initials(a).replace(" ", "")) for a in authors]
        who = (", ".join(names[:-1]) + " and " + names[-1]) if len(names) > 1 else (names[0] if names else "Anonymous")
        out = "%s (%s) '%s'" % (who, year, title)
        if venue:
            out += ", %s" % venue
        if vol:
            out += ", %s%s" % (vol, "(%s)" % iss if iss else "")
        if pages:
            out += ", pp. %s" % pages
        return out + "." + (" doi:%s." % ref["doi"] if ref.get("doi") else "")
    if style == "Vancouver":
        names = ["%s %s" % (_family(a), _initials(a).replace(" ", "").replace(".", "")) for a in authors]
        if len(names) > 6:
            names = names[:6] + ["et al"]
        out = "%s. %s." % (", ".join(names) or "Anonymous", title)
        if venue:
            out += " %s. %s" % (venue, year)
            if vol:
                out += ";%s%s" % (vol, "(%s)" % iss if iss else "")
            if pages:
                out += ":%s" % pages
            out += "."
        return out
    raise ValueError("unknown style %r" % style)


STYLES = ("APA", "IEEE", "Harvard", "Vancouver")


def in_text(ref, style="APA"):
    a = _author_parts(ref)
    fam = [_family(x) for x in a]
    year = ref.get("year") or "n.d."
    if not fam:
        return "(Anonymous, %s)" % year
    who = fam[0] if len(fam) == 1 else ("%s & %s" % (fam[0], fam[1]) if len(fam) == 2 else fam[0] + " et al.")
    return "(%s, %s)" % (who, year)


def bibliography(refs, style="APA"):
    if style in ("IEEE", "Vancouver"):
        return "\n".join("[%d] %s" % (i, format_reference(r, style)) for i, r in enumerate(refs, 1))
    return "\n".join(sorted((format_reference(r, style) for r in refs), key=str.lower))


def _title_key(title):
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def find_duplicate(ref, existing, threshold=0.92):
    """An existing reference with the same DOI or a near-identical title and matching year."""
    doi = normalize_doi(ref.get("doi"))
    t = _title_key(ref.get("title"))
    for e in existing:
        if doi and normalize_doi(e.get("doi")) == doi:
            return e
        if ref.get("year") and e.get("year") and ref["year"] != e["year"]:
            continue
        if t and SequenceMatcher(None, t, _title_key(e.get("title"))).ratio() >= threshold:
            return e
    return None


def import_references(store, text):
    """Add references, skipping duplicates. Returns (added, skipped)."""
    refs = parse_references(text)
    existing = store.list("reference")
    keys = {e["citekey"] for e in existing}
    added = skipped = 0
    for r in refs:
        if find_duplicate(r, existing):
            skipped += 1
            continue
        if not r.get("citekey") or r["citekey"] in keys:
            r["citekey"] = make_citekey(r, keys)
        keys.add(r["citekey"])
        r = {k: v for k, v in r.items() if v is not None}
        rid = store.insert("reference", **r)
        existing.append(store.get("reference", rid))
        added += 1
    return added, skipped


_CITE = re.compile(r"\(([^()]*?\b(?:19|20)\d{2}[a-z]?[^()]*)\)")
_ONE = re.compile(r"([A-Z][\w'’-]+)(?:\s+(?:et al\.?|(?:and|&)\s+[A-Z][\w'’-]+))?,?\s+((?:19|20)\d{2})")


def citations_in_text(text):
    """Author-year citations such as (Smith, 2020; Lee & Park, 2019) as (family name, year) pairs."""
    found = []
    for m in _CITE.finditer(text):
        for part in m.group(1).split(";"):
            c = _ONE.search(part)
            if c:
                found.append((c.group(1), int(c.group(2))))
    return found


def check_citations(text, refs):
    """Which in-text citations are missing from the library, and which library items are never cited."""
    cited = citations_in_text(text)
    index = {}
    for r in refs:
        for a in _author_parts(r)[:1]:
            index.setdefault((_family(a).lower(), r.get("year")), []).append(r)
    missing = sorted({c for c in cited if (c[0].lower(), c[1]) not in index})
    used = set()
    for name, year in cited:
        for r in index.get((name.lower(), year), []):
            used.add(r.get("id") or id(r))
    unused = [r for r in refs if (r.get("id") or id(r)) not in used]
    return {"cited": cited, "missing": missing, "unused": unused}
