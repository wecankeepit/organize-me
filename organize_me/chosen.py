"""Which files belong in a curated selection: final products of a lot of work, and what was published or praised.

Code gathers the clues that names, folders, dates, versions and readings give, and says for each file why it stands out. Claude then judges the list, and the person has the
last word. A folder's name is one clue among several, and says less the more files lie there. A small good selection is better than a full one.
"""
import json
import math
import re

from . import inventory
from .versions import FINAL, LATEST, ROLE, WORK, WORKING
from .work import Refused

THEIRS = 2
ENOUGH, SOME, ONE = 3.0, 2.0, 1.5       # points for a place in the selection, for one with fewer signs, and for the list that Claude judges
LEAST, MOST, SHARE = 5, 100, 0.01       # a small part of the person's own files, within bounds
ONE_FOLDER = 24                         # the most from one folder
LISTED = 150
PRAISED_GROUP, WORK_GROUP, APART_GROUP, FEWER_GROUP = "Published or praised", "A lot of work behind it", "Set apart by you", "Fewer signs, but the best found"
APART = re.compile(r"^\W*_?((my|our|selected|collected) )?(publications?|published( works?| papers)?|portfolio|best( of\b.*| ones| photos| pictures)?|the best\b.*|favou?rites?( photos| pictures)?|selected( works?| photos| pictures| papers)?"
                   r"|selections?|curated\b.*|highlights?|keepers|top picks|starred|showcase|greatest hits)([ _-]*\d{4}([ _-]\d{2,4})?)?$", re.I)
# In a cloud drive, a folder called "public" shows things to others. On a computer it is only the folder that all its users share.
PUBLIC = re.compile(r"(?<![^\W_])public(?![^\W_])(?![ _-]*(health|library|libraries|schools?|policy|policies|transport|records?|domain|relations|sector|speaking|administration|law|finance|works|holidays?|notary|liability))", re.I)
# Below a folder that was set apart, these hold what the chosen things were made from, or what was thrown away.
NOT_CHOSEN = re.compile(r"trash|recycle|deleted|(?<![a-z])(raws?|originals?|sources?|src|old|older|drafts?|unsorted|unused|rejects?|rejected|misc|web|internet|downloads?|downloaded|references?|refs|library|libraries|photos? library|material|templates?|assets|temp|tmp|cache|others?)(?![a-z])"
                        r"|\.(photoslibrary|photolibrary|aplibrary|lrdata|lrcat|imovielibrary|fcpbundle)$", re.I)
TRASH = re.compile(r"^(\$recycle\.bin|recycle[rd]|\.?trash(es|-\d+)?|deleted( files| items)?|to (be )?deleted?)$", re.I)
RAW = {"cr2", "cr3", "nef", "arw", "dng", "orf", "rw2", "raf", "srw", "pef", "raw"}
_WORD = r"(?<![^\W_])(%s)(?![^\W_])"
PRAISED = re.compile(_WORD % r"award(ed|s)?|award[ -]winning|prizes?|winning|shortlist(ed)?|finalists?|honou?rable mention|laureate|acclaimed|exhibit(ion|ed)?|exhibitions|juried|best in show", re.I)
PUBLISHED = re.compile(_WORD % r"published|publications?|in print|as printed|reprints?|offprints?|camera[ -]ready|press[ -]ready|print[ -]ready|galleys?|(1st|2nd|3rd|first|second|third) edition", re.I)
PAPERWORK = re.compile(_WORD % r"letters?|certificates?|applications?|forms?|invitations?|receipts?|invoices?|rules|guidelines|entry|nominations?|notes?|contracts?|programs?|programmes?|schedules?|lists?|flyers?|tickets?|reviews?|rejections?|submission"
                       r"|budgets?|lease|tax(es)?|resume|r\u00e9sum\u00e9|cv|curriculum|vitae|bio|syllabus|agenda|minutes|meetings?|timesheet|orders?|quotes?|insurance|estimates?|statements?|recommendations?|references|homework|assignments?|exams?|quiz|template|instructions|manual|menu", re.I)
FINISHED_WORK = re.compile(_WORD % r"thesis|dissertation|book|novel|monograph|journal article|article|paper|manuscript|screenplay|score|album|film|documentary|portfolio|exhibition catalogue?|patent", re.I)
THESIS = re.compile(_WORD % r"thesis|dissertation|doctoral|habilitation(sschrift)?|doktorarbeit|diplomarbeit|masterarbeit|tesis|tese|th\u00e8se", re.I)
OF_A_THESIS = re.compile(_WORD % r"proposal|prospectus|defen[cs]e|committee|outline|draft|chapters?|ch ?\d+|figures?|tables?|references|bibliography|formats?|formatting|guide|ideas?|comments?|abstract|title page|acknowledge?ments?|appendix|slides|part|timeline|advice|how to", re.I)
FILM_PROJECTS = {"imovieproj", "fcpxml", "prproj", "aep", "veg", "wlmp", "mswmm", "drp", "kdenlive", "camproj"}
FILM_FOLDERS = re.compile(r"\.(imovielibrary|imovieproject|rcproject|fcpbundle|fcpproject)$", re.I)
FILMS = re.compile(r"^((my|our|own|short|finished|home|family|student) )?(films?|movies?|documentar(y|ies))( (exports?|exported|finished|final))?$|^(imovie|final cut|premiere).*|^(exports?|exported|finished) (films?|movies?|videos?)$", re.I)
CAMERA_LIKE = re.compile(r"^\W*(img|dsc[nf]?|mvi|vid|mov|gopr|g[hx]\d\d|pxl|sam|cimg|clip|dji|wp|screen|zoom|whatsapp|video|movie|untitled|trim|fullsize)[ _-]?\w{0,3}[ _.-]*\d", re.I)
# "Hollis 2012 Ash glazes.pdf", "Hollis and Marsh, 2012.pdf", "Hollis et al. (2012).pdf"
AUTHOR = re.compile(r"^([^\W\d_][^\W\d_'\u2019]{2,})(?:[ _,.&-]+[^\W\d_'\u2019.]+){0,4}?[ _,.(-]*(?:19|20)\d\d(?!\d)")
NOBODY = {"family", "admin", "administrator", "public", "default", "owner", "user", "users", "guest", "shared", "home", "computer", "desktop", "laptop", "student", "office", "test"}
_ACCOUNT = re.compile(r"(?:^|/)(?:users|home|documents and settings)/([^/]+)(?:/|$)", re.I)
EDITED = re.compile(r"[ _-](edit(ed)?|retouched|final|print|framed|enlarged)\d*$", re.I)
KINDS = {"Documents", "Presentations", "Design", "Photos", "Videos", "Sound", "Books"}
TEXTS = {"Documents", "Books"}


def _span(days):
    years = days / 365.25
    return "%d years" % round(years) if years >= 1.75 else "a year" if years >= 0.9 else "%d months" % max(2, round(days / 30.4))


def few(count):
    """How much a folder's name says about each file in it. A name for hundreds of files tells what they are, and not that each is among the best."""
    return 1 if count <= 40 else 0.5 if count <= 150 else 0


def accounts(paths):
    """The names that people have on their computers, by the folders that these keep for them: a sign of who the person is."""
    found = {m[1].lower() for p in paths for m in _ACCOUNT.finditer(p)}
    return {"".join(c for c in n if c.isalpha()) for n in found} - NOBODY - {""}


class Clues:
    """The clues for files, each a number of points with words for people. Points below zero have no words: they speak against a file."""

    def __init__(self, labelled, places):
        self.labelled, self.places = labelled, places
        from .facets.labels import NO_DAY
        self.no_day = NO_DAY
        self.works, kinds, where = {}, labelled.facet("kind"), labelled.codes["where"]
        paths = [kinds.path(c) if c else ("", "") for c in range(len(kinds.names))]
        self.kind, self.ext = [p[0] for p in paths], [p[1].lstrip(".").lower() if len(p) > 1 else "" for p in paths]
        self.role = labelled.facet(ROLE).names if ROLE in labelled.codes else None
        if WORK in labelled.codes:
            for i, w in enumerate(labelled.codes[WORK]):
                if w and not labelled.rank[i] and labelled.whose[i] < THEIRS:
                    self.works.setdefault(w, []).append(i)
        self.other = next((n for n, t in enumerate(labelled.why_texts) if t == "The final version in another format."), -1)
        self.kept = [n for n, t in enumerate(labelled.why_texts) if t.startswith("It is the one version kept in ")]
        self.accounts = accounts(places.path)
        # Only the folders that the clues ask about are looked at file by file.
        parents, names = places.where.parents, places.where.names
        self.trash = bytearray(len(names))
        for v in range(1, len(names)):
            self.trash[v] = self.trash[parents[v]] or bool(TRASH.match(names[v]))
        self.count, authors, self.projects = [0] * len(names), {}, {self._plain(names[v].rpartition(".")[0]) for v in range(1, len(names)) if FILM_FOLDERS.search(names[v])}
        films = {c for c, e in enumerate(self.ext) if e in FILM_PROJECTS}
        texts = {c for c, k in enumerate(self.kind) if k in TEXTS}
        for i, code in enumerate(labelled.codes["kind"]):
            v = where[i]
            self.count[v] += 1
            if code in films:
                self.projects.add(self._plain(labelled.names[i].rpartition(".")[0]))
            elif code in texts:
                by = AUTHOR.match(labelled.names[i])
                if by:
                    for at in {v, places.picked[v]} - {0}:
                        some = authors.setdefault(at, {})
                        some[by[1].lower()] = some.get(by[1].lower(), 0) + 1
        self.projects.discard("")
        self.inside = list(self.count)
        for v in range(len(names) - 1, 0, -1):
            self.inside[parents[v]] += self.inside[v]
        # Files named after many authors are a library. Where one name leads most of them, the folder is that person's.
        self.library = {v for v, some in authors.items() if len(some) >= 4 and sum(some.values()) >= 5 and max(some.values()) * 2 < sum(some.values())}
        self.words = {}

    @staticmethod
    def _plain(name):
        return re.sub(r"[\W_]+", " ", name).strip().lower()

    def work(self, i):
        return self.labelled.codes[WORK][i] if self.works else 0

    def other_format(self, i):
        return bool(self.labelled.why) and self.labelled.why[i] == self.other

    def said(self, v):
        """(praised, published): how much the folder's own name says so, and the one around it by half."""
        if v not in self.words:
            out = []
            for sign in (PRAISED, PUBLISHED):
                own = 0
                for at, share in ((v, 1), (self.places.where.parents[v], 0.5)):
                    name = self.places.where.names[at] if at else ""
                    if name and sign.search(name) and not PAPERWORK.search(name):
                        own = max(own, share * few(self.inside[at]))
                out.append(own)
            self.words[v] = out
        return self.words[v]

    def by(self, i):
        """1 when the person's own name leads the file's name, -1 when another author's does, with a year or among a library of such names."""
        name, v = self.labelled.names[i], self.labelled.codes["where"][i]
        for word in re.findall(r"[^\W\d_]{4,}", name.rpartition(".")[0])[:4]:
            if any(a.startswith(word.lower()) or a.endswith(word.lower()) for a in self.accounts):
                return 1
        found = AUTHOR.match(name)
        return -1 if found and (v in self.library or self.places.picked[v] in self.library or re.search(r"(?<![a-z])et al(?![a-z])", name, re.I)) else 0

    def of(self, rows):
        """[(points, words, sort)] for a content with these copies. Sort is "praise", "product", "work", "apart" or "final"."""
        out, own, where = [], self.labelled, self.labelled.codes["where"]
        i = rows[0]
        kind = self.kind[own.codes["kind"][i]]
        names = [own.names[r].rpartition(".")[0] or own.names[r] for r in rows]
        role = self.role[own.codes[ROLE][i]] if self.role else ""
        by = max((self.by(r) for r in rows), key=abs) if kind in TEXTS else 0
        paperwork = all(PAPERWORK.search(n) for n in names)
        if role == FINAL:
            out.append((1.25, "it is the final version", "final"))
        elif role == LATEST:
            out.append((0.5, "it is the newest version", "work"))
        elif role == WORKING:
            out.append((-2, "", "against"))
        if by < 0:
            out.append((-2, "", "against"))
        if paperwork:
            out.append((-1.5, "", "against"))
        if own.why and own.why[i] in self.kept:
            out.append((1, "of all versions you keep only this one in %s" % own.why_texts[own.why[i]][len("It is the one version kept in "):].split(". ")[0].rstrip("."), "apart"))
        versions = self.works.get(self.work(i), ())
        if len(versions) > 1:
            out.append((min(2, math.log2(len(versions)) * 0.6), "%d other %s behind it" % (len(versions) - 1, "version lies" if len(versions) == 2 else "versions lie"), "work"))
            days = [own.day[r] for r in versions if own.day[r] != self.no_day]
            span = max(days) - min(days) if days else 0
            if span >= 60 and len(versions) > 2:            # two dates can be one evening's work and a later copy
                out.append((min(1.5, 0.5 + span / 900), "worked on over %s" % _span(span), "work"))
        if not paperwork and by >= 0:
            said = [self.said(where[r]) for r in rows]
            for n, (sign, points, text) in enumerate(((PRAISED, 3, "its name or folder speaks of an award or an exhibition"), (PUBLISHED, 1.5, "its name or folder says that it was published"))):
                share = max([1 if any(sign.search(x) for x in names) else 0, *(s[n] for s in said)])
                if share:
                    out.append((points * share, text, "praise"))
        if by > 0 and any(AUTHOR.match(n) for n in names):
            out.append((1.5, "it is named after you as its author", "product"))
        apart = max((r for r in rows if self.places.picked[where[r]]), key=lambda r: few(self.inside[self.places.picked[where[r]]]), default=None)
        if apart is not None and by >= 0:
            v = self.places.picked[where[apart]]
            share = 1 if by > 0 else 0 if v in self.library else few(self.inside[v])
            if share:
                out.append((1.5 * share, "it lies in \u201c%s\u201d" % self.places.where.names[v], "apart"))
                if len(rows) > 1 and any(not self.places.picked[where[r]] for r in rows):
                    out.append((1.5 * share, "you put a copy there beside the one in its old folder", "apart"))
        if kind in TEXTS and by >= 0 and not any(OF_A_THESIS.search(n) for n in names):
            if any(THESIS.search(n) for n in names):
                out.append((3, "it is called a thesis", "product"))
        if kind == "Videos":
            title = self._plain(names[0])
            if title in self.projects:
                out.append((2.5, "a film project of the same name lies among your files", "product"))
            if len(re.findall(r"[^\W\d_]{3,}", title)) >= 2 and not CAMERA_LIKE.match(names[0]):
                out.append((0.75, "it has a title of its own", "work"))
                if any(FILMS.match(self.places.where.names[where[r]]) for r in rows):
                    out.append((1.25, "it lies among finished films", "product"))
        if any(EDITED.search(n) for n in names) and kind in ("Photos", "Videos", "Sound"):
            out.append((1, "its name says that it was edited or printed", "work"))
        facts = own.facts[i] if own.facts else None
        if facts and "type" in facts and FINISHED_WORK.search(facts["type"][0]) and by >= 0:
            out.append((2 if facts["type"][2] in ("read", "seen") else 1, "a reader called it a %s" % facts["type"][0], "product"))
        return out


def rank(labelled, places, contents):
    """[(points, row, rows, clues)], best first, one entry for each piece of work. `contents` holds (row, its copies) of files that aren't generally downloadable."""
    clues, best = Clues(labelled, places), {}
    where = labelled.codes["where"]
    for first, rows in contents:
        code = labelled.codes["kind"][first]
        if labelled.secret[first] or labelled.bundled[first] or not labelled.size[first] and not labelled.names[first].endswith((".gdoc", ".gsheet", ".gslides")) or clues.kind[code] not in KINDS or clues.ext[code] in RAW:
            continue
        if all(clues.trash[where[r]] for r in rows):
            continue
        if clues.kind[code] not in ("Documents", "Presentations", "Design") and not any(labelled.whose[r] == 0 for r in rows):     # a picture, film or book that may be anybody's
            continue
        found = clues.of([first, *(r for r in rows if r != first)])
        points = sum(p for p, _, _ in found)
        if points < ONE:
            continue
        work = clues.work(first)
        entry = points, first, rows, found
        key = work or ("alone", first)
        order = lambda e: (e[0], not clues.other_format(e[1]), labelled.day[e[1]], -e[1])  # noqa: E731
        if key not in best or order(entry) > order(best[key]):
            best[key] = entry
    return sorted(best.values(), key=lambda e: (-e[0], -labelled.day[e[1]], e[1]))


def words(found):
    text = "; ".join(w for p, w, _ in sorted(found, key=lambda c: -c[0]) if p > 0)
    return text[:1].upper() + text[1:] + "."


def _group(found):
    sorts = {s for p, _, s in found if p > 0}
    return PRAISED_GROUP if "praise" in sorts else WORK_GROUP if sorts & {"product", "work"} or "apart" not in sorts else APART_GROUP


def suggest(ranked, own, there, folder=lambda i: i):
    """[(row, group)]: those with enough signs, or the best few when there are hardly any. `own` counts the person's files, `there` what the selection has already, `folder` gives a row's folder."""
    room, out, held = max(24, min(MOST, round(SHARE * own))) - there, [], {}
    for points, i, _, found in ranked:
        v = folder(i)
        if len(out) < room and points >= ENOUGH and any(p > 0 and s != "work" for p, _, s in found) and held.get(v, 0) < ONE_FOLDER:
            held[v] = held.get(v, 0) + 1
            out.append((i, _group(found)))
    if len(out) + there < LEAST:
        have = {i for i, _ in out}
        out += [(i, FEWER_GROUP) for points, i, _, found in ranked if points >= SOME and i not in have][:LEAST - len(out) - there]
    return out


# ---------- Claude judges ----------


def listing(labelled, after=0):
    """The list for Claude: the files with the most signs, as lines of JSON. Returns it with the number of files that follow."""
    out, ranked = [], labelled.keeping["ranked"]
    for points, i, there in ranked[after:after + LISTED]:
        out.append(json.dumps({"file": labelled.ids[i], "name": labelled.names[i], "folder": "/".join(labelled.facet("where").path(labelled.codes["where"][i])), "clues": labelled.keeping["whys"].get(i, ""),
                               "points": round(points, 1), "now": "in" if i in there else "out"}, ensure_ascii=False))
    return "\n".join(out), max(0, len(ranked) - after - LISTED)


def take(db, lines):
    """Takes in Claude's answers: {"file": 12, "answer": "in" or "out", "reason": "one sentence"}. What the person chose stays. Returns how many were saved."""
    rows = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            a = json.loads(line)
            if a["answer"] not in ("in", "out") or not isinstance(a.get("reason", ""), str):
                raise ValueError
            place = db.execute("SELECT d.root_id, d.path, f.name FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.id = ?", (int(a["file"]),)).fetchone()
            rows.append((*tuple(place), a["answer"], "claude", a.get("reason", "")[:300]))
        except (ValueError, KeyError, TypeError):
            raise Refused("Line %d can't be used. It needs the number of a listed file and the answer in or out. Nothing was saved." % number)
    saved = 0
    for row in rows:
        saved += db.execute("INSERT INTO picks VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (root_id, folder, name) DO UPDATE SET answer = excluded.answer, reason = excluded.reason WHERE who = 'claude'", row).rowcount
    db.commit()
    return saved
