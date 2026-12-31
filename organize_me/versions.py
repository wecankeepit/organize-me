"""Which files are versions of one piece of work, which of them is the final one, and in which places copies are kept.

It goes by names, folders, dates and places alone. Where a copy is kept says something: when one version of a manuscript lies in Google Drive and nine others
don't, somebody chose that one. A gap is better than a guess, so most files get no role, and each role comes with its reason.
"""
import re
from array import array
from collections import Counter

from . import cloud
from .facets.rules import Facet
from .facets.words import CAMEL, SAVED, _DAY, _MONTH, _YEAR, has_no_spaces, plain

ROLE, WORK, KEPT = "role", "work", "kept"
FINAL, LATEST, WORKING, BACKUP, ARCHIVE = "Final version", "Latest version", "Working version", "Only in a backup", "In an archive"
BACKUPS = "Backups"
KINDS = {"Documents", "Spreadsheets", "Presentations", "Design"}
SORTS = {"Spreadsheets": "sheet", "Presentations": "slides", "Design": "design"}

FINALS = {"final", "finals", "finished", "definitive", "definitivo", "definitiva", "endfassung", "definitief", "endgultig", "fertig", "finale", "definitif", "definitieve"}
FINALS_AT_END = {"published", "accepted", "submitted", "signed", "approved", "ready"}           # "approved colours list" is none
NOT_FINAL_BEFORE = {"exam", "exams", "examination", "notice", "fantasy", "project", "projects", "grade", "grades", "paper", "essay", "year", "assignment", "score", "scores", "bill", "payment", "invoice",
                    "destination", "round", "rounds", "match", "game", "test", "quiz", "salary", "expense", "expenses", "account", "accounts"}
NOT_FINAL_AFTER = {"quarter", "quarters", "semi", "cup", "world", "league"}
DRAFTS = {"draft", "drafts", "borrador", "rascunho", "entwurf", "brouillon", "bozza", "wip", "concept"}
DRAFTS_AT_END = {"comments", "commented", "edits", "edited", "corrections", "corrected", "reviewed", "markup", "redline", "tracked", "changes", "notes"}
ORDINALS = {"first", "second", "third", "fourth", "fifth", "rough", "early", "1st", "2nd", "3rd", "last", "very"}
NUMBERED = {"v", "ver", "vers", "version", "versao", "rev", "revision", "r"}
SMALL = {"the", "a", "an", "of", "and", "for", "to", "in", "on", "my", "o", "os", "as", "de", "da", "do", "la", "le", "el", "der", "die", "das", "with", "by"}
# Words that many different files have in their names, so that they don't tell one work from another.
GENERAL = set("""letter letters note notes report reports meeting budget resume cv paper papers essay manuscript chapter chapters section appendix introduction abstract summary outline plan plans list
    table tables figure figures document documents file files data text page pages part book story poem poems article talk slides presentation poster proposal application form thesis dissertation assignment homework
    cover title contents references bibliography review response answers questions schedule calendar agenda minutes invoice receipt statement contract lease recipe recipes menu label labels untitled new old copy
    scan image photo picture drawing sketch logo flyer template sample example test tests project work personal misc january february march april may june july august september october november december""".split())
SERIES = {"invoice", "invoices", "receipt", "receipts", "statement", "statements", "payslip", "paystub", "bill", "bills", "ticket", "tickets", "minutes", "agenda", "newsletter", "newsletters", "timesheet", "order", "quote", "factura",
          "fatura", "rechnung"}             # each is a thing of its own, however alike the names are

BACKED_UP = re.compile(r"back ?up|(?<![a-z])bak(?![a-z])|snapshot|time ?machine|" + SAVED, re.I)
ARCHIVED = re.compile(r"^(the )?(archives?|archived|attic|inactive|retired|(old|older|past|finished|closed)( stuff| files| work| projects| documents| papers| things)?)([ _-]*(\d{4}([ _-]\d{2,4})?)?)$|(?<![a-z])archived?$", re.I)
FOR_DRAFTS = re.compile(r"^(drafts?|(old|older|previous|earlier) (versions?|drafts?)|versions?|superseded|working( files| copies| drafts)?|wip|borradores|rascunhos|entw\u00fcrfe)$", re.I)
FOR_FINALS = re.compile(r"^(finals?|final (versions?|drafts?|files)|finished|published|submitted|as published)$", re.I)
SMALL_FILE = 4096                       # below this, files of one general name can have one size by chance
TITLED = re.compile(r"\.(docx?|xlsx?|pptx?|odt|ods|odp|rtf)$", re.I)          # a Google Doc made from a Word file can keep ".docx" in its title
SOON = 2            # days between a file and the one made from it

_TOKEN = re.compile(r"[^\W\d_]+|\d+")


class Name:
    """What a file's name says: the words that name the work, and which version of it this is."""
    __slots__ = ("bare", "key", "sign", "number", "title", "strong")

    def __init__(self, name):
        stem, dot, end = name.rpartition(".")
        stem = stem if dot and stem.strip(".") and len(end) <= 14 and " " not in end else name
        if end.lower() in cloud.POINTERS:
            stem = TITLED.sub("", stem) or stem
        spans = [(m.start(), m.end()) for m in _TOKEN.finditer(stem)]
        cuts = [m.start() for m in CAMEL.finditer(stem)]
        parts = []
        for a, b in spans:
            for c in [c for c in cuts if a < c < b] + [b]:
                parts.append((plain(stem[a:c]), a, c))
                a = c
        words, drop = [p[0] for p in parts], set()
        self.sign, self.number = None, ()
        signs = set()
        copy = re.search(r"(?i)(?:[ _-]+copy(?:[ _]?\(?\d+\)?)?|[ _]?\(\d{1,3}\)|^copy of )", stem)
        copied = {i for i, (_, a, b) in enumerate(parts) if copy and a >= copy.start() and b <= copy.end()} if copy and (copy.end() == len(stem) or copy.start() == 0) else set()

        def digits(i):
            """The numbers that follow word i, such as the 2 and 1 of "v2.1"."""
            out = []
            while i + 1 < len(words) and words[i + 1].isdigit() and len(words[i + 1]) <= 3 and i + 1 not in copied and re.fullmatch(r"[ ._-]{0,2}" if not out else r"\.", stem[parts[i][2]:parts[i + 1][1]]):
                i += 1
                out.append(i)
            return out

        for i, w in enumerate(words):
            if i in drop or i in copied:
                continue
            after, before = words[i + 1] if i + 1 < len(words) else "", words[i - 1] if i else ""
            follow = digits(i)
            letter = w in ("rev", "revision") and not follow and i + 1 < len(words) and len(after) == 1 and "a" <= after <= "z"        # drawings go by "rev A", "rev B"
            if letter:
                signs.add("numbered")
                drop.add(i + 1)
                self.number = (ord(after) - 96,)
            elif w in NUMBERED and follow:
                signs.add("numbered")
            elif w in FINALS and after not in NOT_FINAL_BEFORE and before not in NOT_FINAL_AFTER and (w != "finals" or not after):
                signs.add("final")
                if after == "version":
                    drop.add(i + 1)
            elif w in DRAFTS and (w != "concept" or not after):
                signs.add("draft")
                if before in ORDINALS:
                    drop.add(i - 1)
            else:
                continue
            drop |= {i, *follow}
            if follow:
                self.number = tuple(int(words[n]) for n in follow)
        # These words say something only at the end, after everything that names the work.
        for i in range(len(words) - 1, 0, -1):
            if i in drop or i in copied or words[i].isdigit():
                continue
            if words[i] in FINALS_AT_END and (words[i] != "ready" or words[i - 1] == "camera"):
                signs.add("final")
                drop |= {i} | ({i - 1} if words[i] == "ready" else set())
            elif words[i] in DRAFTS_AT_END and (words[i] not in ("notes", "changes") or signs):
                signs.add("draft")
                drop.add(i)
            else:
                break
        self.sign = "final" if "final" in signs else "draft" if "draft" in signs else "numbered" if signs else None
        if signs:           # the day of a version doesn't name the work; a year alone may, as in "budget 2019 final"
            for m in [*_DAY.finditer(stem), *_MONTH.finditer(stem)]:
                drop |= {i for i, (_, a, b) in enumerate(parts) if a >= m.start() and b <= m.end()}
        kept = [i for i in range(len(parts)) if i not in drop]
        own = [words[i] for i in kept if i not in copied]
        telling = [w for w in own if len(w) > 2 and not w.isdigit() and w not in GENERAL and w not in SMALL]
        self.strong = len(set(telling)) >= 2 or has_no_spaces(stem) and len("".join(own)) >= 4
        if set(own) & SERIES:
            self.strong = False
        if not self.strong:         # "scan (2).pdf" is another scan, and no other version of the first
            own = [words[i] for i in kept]
        self.key = tuple(w for w in own if w not in SMALL)
        self.bare = " ".join(words)
        self.title = " ".join(stem[parts[i][1]:parts[i][2]] for i in kept if i not in copied) or stem


def _tells(title):
    """Whether a title has a word that says anything about the work."""
    return any(len(w) > 2 and w not in GENERAL and w not in SMALL for w in (plain(m[0]) for m in re.finditer(r"[^\W\d_]+", title)))


def _day_of(labelled, i):
    from .facets.labels import NO_DAY
    return None if labelled.day[i] == NO_DAY else labelled.day[i]


class Folders:
    """What each folder of today says: the place it is in, and whether it is for drafts, for finished work, a backup or an archive."""

    def __init__(self, labelled, clouds, computers):
        where = labelled.facet("where")
        count = len(where.names)
        self.place, self.path = [""] * count, [""] * count
        self.backup, self.archive, self.sign, self.project = bytearray(count), bytearray(count), [None] * count, array("I", bytes(4 * count))
        self.names, self.above, self.clouds, self.year = where.names, where.parents, set(), [None] * count
        for v in range(1, count):
            up, name = where.parents[v], where.names[v]
            if not up:
                address = labelled.addresses.get(name, name).replace("\\", "/")
                self.path[v] = address.rstrip("/")
                self.place[v] = clouds.get(name) or cloud.service(address) or _drive(address, computers.get(name, "This computer"))
                if clouds.get(name) or cloud.service(address):
                    self.clouds.add(self.place[v])
                self.backup[v] = any(BACKED_UP.search(p) for p in address.split("/"))
                if self.backup[v] and self.place[v] not in self.clouds:
                    self.place[v] = BACKUPS
                self.project[v] = v
                continue
            self.path[v] = "%s/%s" % (self.path[up], name) if len(self.path[up]) < 400 else self.path[up]
            found = None if self.place[up] in self.clouds else cloud.service(self.path[v])
            if found:
                self.clouds.add(found)
            self.place[v] = found or self.place[up]
            self.backup[v] = self.backup[up] or bool(BACKED_UP.search(name))
            if self.backup[v] and self.place[v] not in self.clouds:
                self.place[v] = BACKUPS
            self.archive[v] = self.archive[up] or bool(ARCHIVED.search(name))
            year = _YEAR.search(name)
            self.year[v] = year[0] if year and not BACKED_UP.search(name) and not name.lower().startswith("old ") else self.year[up]
            sign = "draft" if FOR_DRAFTS.match(name) else "final" if FOR_FINALS.match(name) else None
            self.sign[v] = sign
            # Drafts lie in a folder inside the one of their work, and so do backups and finished ones.
            self.project[v] = self.project[up] if sign or BACKED_UP.search(name) or ARCHIVED.search(name) else v

    def scope(self, v):
        """What tells "chapter 1.docx" in here from the ones in other folders: a folder's telling name, or the folder itself."""
        at = self.project[v]
        name = Name(self.names[at])
        return ("named", name.key) if name.strong else ("folder", at)


def _drive(address, computer):
    """A drive that is not the computer's own is a place of its own, because a copy there outlives the computer."""
    found = re.match(r"^/(?:Volumes|mnt|media/[^/]+|run/media/[^/]+)/([^/]+)", address)
    if found:
        return found[1]
    found = re.match(r"^([A-Za-z]:)", address)
    return "%s, drive %s" % (computer, found[1].upper()) if found and found[1].upper() != "C:" else computer


class Unit:
    """One content: a file with all its copies."""
    __slots__ = ("rows", "name", "sign", "number", "day", "places", "outside", "ext", "sort", "scope", "archived", "year", "project")


def apply(labelled, clouds=None, computers=None, reads=None):
    """Adds the facets for role, work and place to the labels, in place. `reads` has the hash of each file that was opened, by its number. `clouds` names the cloud drive of roots that came from a connector, `computers` the computer of each root."""
    folders = Folders(labelled, clouds or {}, computers or {})
    places = labelled.codes["where"]
    _kept(labelled, folders, places)
    units = _units(labelled, folders, places, reads or {})
    families, alone = _families(units, _side_by_side(units, folders))
    role, work = Facet(ROLE, "Role", "Is it finished, in progress, or only kept?"), Facet(WORK, "Work", "Which piece of work is it a version of?")
    roles, works, why = labelled.blank(), labelled.blank(), array("B", bytes(len(labelled)))
    texts = [""]

    def give(unit, name, reason):
        if reason not in texts:
            texts.append(reason)
        code, n = role.code((name,)) if name else 0, min(texts.index(reason), 255)
        for i in unit.rows:
            roles[i], why[i] = code, n

    names = Counter()
    for family in families:
        title = _judge(family, folders, give)
        if not _tells(title):           # "1" or a date alone is told apart by the folder it lies in
            title = "%s, %s" % (folders.names[family[0].project], title)
        names[title] += 1
        code = work.code((title if names[title] == 1 else "%s (%d)" % (title, names[title]),))
        for u in family:
            for i in u.rows:
                works[i] = code
    for u in alone:
        _single(u, give)
    for facet, column in ((role, roles), (work, works)):
        if len(facet.names) > 1:
            _add(labelled, facet, column)
    labelled.why, labelled.why_texts = why, texts
    return labelled


def _add(labelled, facet, column):
    """A facet of this name that Claude or the person wrote wins, and what was found here fills its gaps."""
    if any(f.id == facet.id for f in labelled.facets):
        own, codes = labelled.facet(facet.id), labelled.codes[facet.id]
        to = [0] + [next((c for c in range(1, len(own.names)) if plain(own.names[c]) == plain(n)), None) or own.code((n,)) for n in facet.names[1:]]
        for i, c in enumerate(column):
            if c and not codes[i]:
                codes[i] = to[c]
        return
    labelled.facets.insert(next(at for at, f in enumerate(labelled.facets) if f.id == "whose"), facet)
    labelled.codes[facet.id] = column


def _kept(labelled, folders, places):
    """The places in which each file has a copy. Copies all get the same answer, so that a map that counts them once still shows it."""
    names = {folders.place[v] for v in set(places)}
    if len(names) < 2:
        return
    of_set = {}
    for i, s in enumerate(labelled.sets):
        if s:
            of_set.setdefault(s, set()).add(folders.place[places[i]])
    facet, column, codes = Facet(KEPT, "Kept in", "Which of these places have a copy of it?"), labelled.blank(), {}
    for i, s in enumerate(labelled.sets):
        found = frozenset(of_set[s]) if s else folders.place[places[i]]
        if found not in codes:
            some = sorted(found, key=lambda p: (p == BACKUPS, p not in folders.clouds, p)) if s else [found]
            codes[found] = facet.code(("%s only" % some[0] if len(some) == 1 else "%s and %s" % (", ".join(some[:-1]), some[-1].replace(BACKUPS, "backups")) if len(some) < 4 else "%d places" % len(some),))
        column[i] = codes[found]
    _add(labelled, facet, column)


def _same(labelled, rows, reads):
    """
    {row: the row that stands for its content}. Copies are one content, and so are files of one name and one size, unless those that were opened
    differ. That is too little to call them copies, but enough not to call one a draft and the other finished.
    """
    above = {}

    def top(i):
        while above.get(i, i) != i:
            above[i] = i = above.get(above[i], above[i])
        return i

    sets, alike = {}, {}
    for i in rows:
        if labelled.sets[i]:
            above[top(i)] = top(sets.setdefault(labelled.sets[i], i))
        if labelled.size[i] > 0:
            alike.setdefault((labelled.names[i].lower(), labelled.size[i]), []).append(i)
    for (name, size), some in alike.items():
        if len(some) < 2 or size < SMALL_FILE and not Name(name).strong:
            continue
        found = {}
        for i in some:
            hash, whole = reads.get(labelled.ids[i], (None, None))
            if hash is not None:
                found.setdefault(bool(whole), set()).add(hash)
        if all(len(hashes) == 1 for hashes in found.values()):
            for i in some[1:]:
                above[top(i)] = top(some[0])
    return {i: top(i) for i in rows}


def _units(labelled, folders, places, reads):
    kinds, by_kind = labelled.facet("kind"), {}
    ends, found, sets = {}, [], {}
    for code in range(1, len(kinds.names)):
        path = kinds.path(code)
        if path[0] in KINDS:
            by_kind[code] = SORTS.get(path[0], "text")
            ends[code] = path[1][1:] if len(path) > 1 else ""
    # "~$plan.docx" is what Office writes while a file is open, "._plan.docx" what a Mac writes beside it. Neither is a version of anything.
    rows = [i for i, code in enumerate(labelled.codes["kind"]) if code in by_kind and labelled.whose[i] <= 1 and not labelled.bundled[i] and labelled.names[i][:1] not in ("~", ".")]
    same = _same(labelled, rows, reads)
    for i in rows:
        code, s = labelled.codes["kind"][i], same[i]
        u = sets.get(s)
        name = Name(labelled.names[i])
        v = places[i]
        if u is None:
            u = Unit()
            u.rows, u.name, u.sign, u.number, u.day, u.places, u.outside, u.archived = [], name, None, (), _day_of(labelled, i), set(), False, True
            u.ext, u.sort, u.scope = ends[code], by_kind[code], folders.scope(v)
            u.year, u.project = folders.year[v], folders.project[v]
            found.append(u)
            sets[s] = u
        sign = name.sign or folders.sign[v]
        if sign == "final" or u.sign is None:           # one copy that is called final says it for all of them
            u.sign = sign
        u.number = max(u.number, name.number)
        if name.strong and not u.name.strong:
            u.name = name
        u.rows.append(i)
        u.places.add(folders.place[v])
        u.outside |= not folders.backup[v]
        u.archived &= bool(folders.archive[v])
    return found


def _side_by_side(units, folders):
    """
    Pairs of folders that hold files of the same names because they are for two people, classes or clients, such as "Iris" and "Otis": side by side, with at least three such
    names and no word in common. A folder and its older copy, such as "Plans" and "Plans old", have one.
    """
    named, shared = {}, Counter()
    for u in units:
        if u.project and not u.sign and not u.number:
            named.setdefault((u.name.bare, u.ext), set()).add(u.project)
    for some in named.values():
        if 2 <= len(some) <= 20:
            shared.update((a, b) for a in some for b in some if a < b and folders.above[a] == folders.above[b])
    words = lambda v: set(_TOKEN.findall(plain(folders.names[v])))  # noqa: E731
    return {pair for pair, n in shared.items() if n >= 3 and folders.above[pair[0]] and not words(pair[0]) & words(pair[1])}


def _families(units, beside=frozenset()):
    groups, alone, families = {}, [], []
    for u in units:
        groups.setdefault((None if u.name.strong else u.scope, u.name.key), []).append(u)
    for group in groups.values():
        sorts = {u.sort for u in group if u.ext != "pdf"}
        if len(sorts) > 1:          # a budget as a sheet and a text with the same name are two works; what was printed from one goes with the text
            parts = {}
            for u in group:
                parts.setdefault("text" if u.ext == "pdf" and "text" in sorts else min(sorts) if u.ext == "pdf" else u.sort, []).append(u)
        else:
            parts = {"": group}
        for some in parts.values():
            (families if _is_family(some, beside) else alone).append(some)
    return families, [u for some in alone for u in some]


def _is_family(some, beside=frozenset()):
    if len(some) < 2 or not some[0].name.key and not any(u.sign for u in some):
        return False
    signed = sum(bool(u.sign or u.number) for u in some)
    if len(some) > 40 and signed * 2 < len(some):           # a row of alike files, and no versions
        return False
    if not signed and _repeats(some):
        return False
    if not signed and len({u.name.bare for u in some}) == 1 and any((a.project, b.project) in beside for a in some for b in some):
        return False
    exported = any(u.ext == "pdf" for u in some) and any(u.ext != "pdf" for u in some) and len({u.name.bare for u in some}) == 1
    series = set(some[0].name.key) & SERIES
    return bool(signed) or exported or some[0].name.strong and not series


def _repeats(some):
    """Whether the same name comes again in the folder of each year or of each person: a reading list of every school year is no version of the last one."""
    seen, folders = {}, {}
    for u in some:
        key = u.name.bare, u.ext
        seen.setdefault(key, set()).add(u.year)
        folders.setdefault(key, set()).add(u.project)
    return any(len(years - {None}) > 1 for years in seen.values()) or any(len(f) > 2 for f in folders.values())


def _judge(family, folders, give):
    """Gives each version its role. Returns the name of the work."""
    # A Google Doc with the name of a Word file is often that file, converted, with the day of the conversion. It says nothing about the others.
    named = {u.name.bare for u in family if u.ext != "pdf" and u.ext not in cloud.POINTERS}
    twins = [u for u in family if u.ext in cloud.POINTERS and u.name.bare in named]
    for u in twins:
        if u.sign in ("final", "draft"):
            _single(u, give)
        else:
            give(u, None, "It has the name of another file here that isn't a Google Doc. It may be the same text, converted, or newer work, so it has no role.")
    family = [u for u in family if u not in twins]
    if len(family) == 1:
        give(family[0], None, "Nothing says whether it is finished.")
        _single(family[0], give)
        return family[0].name.title
    chosen_in = None
    for place in sorted(folders.clouds):
        there = [u for u in family if place in u.places]
        if there and len({u.name.bare for u in there}) == 1 and any(place not in u.places for u in family) and not any(u.sign in ("draft", "numbered") or u.ext in cloud.POINTERS and not u.sign for u in there):
            chosen_in = chosen_in or (place, there)
    newest = max((u.day for u in family if u.ext != "pdf" and u.day is not None), default=None)
    editable = any(u.ext != "pdf" for u in family)

    def grounds(u):
        printed = editable and u.ext == "pdf" and u.sign is None and u.day is not None and newest is not None and u.day >= newest - 30
        return (bool(chosen_in) and u in chosen_in[1], u.sign == "final", printed)

    order = lambda u: (grounds(u), u.number, u.day if u.day is not None else -10**6, u.ext == "pdf")  # noqa: E731
    best = max(family, key=order)
    if not any(grounds(best)):
        numbered = [u for u in family if u.number]
        # Numbers tell the order better than dates, which copying resets, but only where every version has one.
        best = max(family, key=lambda u: (u.number if len(numbered) == len(family) else (), u.day if u.day is not None else -10**6, u.number))
        give(best, LATEST, "The newest of its versions. Nothing says that it is finished.")
        for u in family:
            if u is best:
                continue
            if u.ext != best.ext and u.name.bare == best.name.bare and None not in (u.day, best.day) and abs(u.day - best.day) <= SOON:
                give(u, LATEST, "The newest version in another format.")         # a drawing and its PDF
            else:
                give(u, WORKING, "There is a newer version.")
        return best.name.title
    chosen, called, printed = grounds(best)
    if chosen:
        said = "It is the one version kept in %s%s." % (chosen_in[0], ". Its name or folder also says that it is finished" if called else "")
    else:
        later = any(u is not best and u.day is not None and best.day is not None and u.day > best.day + SOON for u in family)
        said = "Its name or folder says that it is finished." if called else "It is a PDF made near the end of the work. Another version was saved a little later." if later else "It is a PDF made when the work was done."
    give(best, FINAL, said)
    sources = [u for u in family if u is not best and u.ext != best.ext]
    signed = max((u for u in sources if u.sign == "final"), key=order, default=None)
    for u in family:
        if u is best:
            continue
        in_time = u.day is None or best.day is None or u.day <= best.day + SOON
        if u in sources and in_time and (u.name.bare == best.name.bare or u is signed):
            give(u, FINAL, "The final version in another format.")
        elif u.day is not None and best.day is not None and u.day > best.day + SOON:
            give(u, WORKING, "It is newer than the final version, so work may have gone on." if chosen or called else "It was saved a little after the PDF that counts as final, so there may be small changes since.")
        else:
            give(u, WORKING, "There is a final version.")
    return best.name.title


def _single(u, give):
    if u.sign == "final":
        give(u, FINAL, "Its name or folder says that it is finished.")
    elif u.sign == "draft":
        give(u, WORKING, "Its name or folder says that it is a draft.")
    elif not u.outside:
        give(u, BACKUP, "Every copy that was found lies in a backup.")
    elif u.archived:
        give(u, ARCHIVE, "It lies in a folder for things that are done with.")
