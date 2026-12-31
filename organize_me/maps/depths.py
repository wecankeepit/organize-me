"""
Folders at any depth whose inside could be arranged differently, while everything around them stays as it is.

A person's top folders can be in good order and one folder five levels down not. So every folder is looked at by itself, by signs that anybody can check: very many
loose files, several subjects side by side, drafts beside finished versions, the same files twice, a folder for each single file. A folder is named only when one of the signs is there and
another arrangement would divide its files well. All others are left alone.

This grows from the bottom up. At first there are only names, dates and copies. Each pass over contents (docs/understanding.md) adds subjects, and with them folders are found
that no name gave away. When one project or event turns out to lie in several folders, the folder around them is named too. For each it is said what the arrangement rests
on, so none has to be complete, and `next` says where more reading would help most.
"""
import re
from bisect import bisect_right
from collections import Counter, defaultdict

from ..chosen import APART
from ..facets.labels import NO_DAY
from ..facets.words import folder_date, plain, readings
from ..names import _EMPTY
from ..reader import LOOKED
from .suggest import score_path

CROWDED = 100       # loose files in one folder that are many. A level more costs as much time as about 21 more files; docs/principles.md
MIXED = 30          # loose files, before several subjects among them are worth folders
DRAFTS = 10         # drafts beside finished versions
TWICE = 10          # files that are here once more, and at least a fifth of the folder
SINGLE, NEARLY = 30, 0.8        # so many folders, nearly all with one file or none
EVENT = 300         # photos of one event, or files of one day, that a person can still look through
BETTER = 0.2        # by so much another arrangement has to divide the files better than today's folders, on a scale from 0 to 1
WELL = 0.5          # and loose files at least this well
SPREAD = 3          # projects or events that lie in several folders of the same folder
MOST_GROUPS = 40    # that still show their names
WHOLE = 300         # folders that are looked at with all that is in them, the largest first
MOST = 200          # folders on the page
TOGETHER = ("project", "event")     # what one looks for in one place. People and kinds of papers are in many places in the best order too
PART = 0.4          # of a folder that isn't mostly photos, sorted by a subject, says more than all of it sorted by date
FAIR = 0.3          # and the least score of such a subject, instead of WELL
LOOK, TOKENS = 50, 1400         # a first look into a folder: so many files, at so many tokens each in a packet of 50 (measured, docs/understanding.md)
PICTURES, A_PICTURE = 64, 600   # and the same for photos on contact sheets
BY_HAND = re.compile(r"(?<![^\W_])(wall ?papers?|desktop (?:backgrounds?|pictures?)|backgrounds|lock ?screens?|screen ?savers?|(?:photo ?|picture ?|family ?)?albums?|foto ?alb(?:um|en)|slide ?shows?|playlists?|best of|hintergr(?:ü|ue)nde|"
                     r"hintergrundbilder|bildschirmhintergr(?:ü|ue)nde|favoriten|lieblings\w+|fonds? d['\u2019 ]?[ée]crans?|favoris|diaporamas?|fondos? de pantalla|favorit[oi]s?|papel de parede|sfondi)(?![^\W_])", re.I)
SMALL_WORDS = set("from with for about into over your his her our und der die das von mit für les des une pour avec sur los las del por con para dos das".split())
READABLE = ("Documents", "Spreadsheets", "Presentations", "Email", "Books", "Web pages", "Data", "Code")
SHARED = ("shared", "series")       # sources of a fact that only go by the files around it. reader.LOOKED has those that mean a look into the file
ENOUGH = 3          # files looked into, before a subject from contents can arrange a folder
SUBJECTS = ("project", "person", "place", "event", "type")
NOT_SUBJECTS = ("role", "work", "kept", "times", "pace", "speed", "fit", "format", "when", "kind", "where", "whose")


class _Folders:
    """The person's own files by the folder they lie in, without what organize-me never takes apart."""

    def __init__(self, labelled):
        self.labelled, where = labelled, labelled.facet("where")
        self.where, self.up, n = where, where.parents, len(where.names)
        phones = {c["name"] for c in (labelled.coverage or {}).get("computers", ()) if c.get("phone")}
        shut = set(labelled.pieces)
        self.closed, self.depth = bytearray(n), [0] * n
        for v in range(1, n):          # a folder always comes after the one it lies in
            self.depth[v] = self.depth[self.up[v]] + 1
            self.closed[v] = self.closed[self.up[v]] or v in shut or not self.up[v] and labelled.computers.get(where.names[v]) in phones
        places = labelled.codes["where"]
        for v in {places[i] for i, b in enumerate(labelled.bundled) if b}:
            self.closed[v] = 1
        self.own, self.spare, self.all = [0] * n, [0] * n, [0] * n
        self.inside = defaultdict(list)
        for i in self.files():
            self.own[places[i]] += 1
            self.spare[places[i]] += labelled.rank[i] > 0
        self.all, self.spares = self.own[:], self.spare[:]
        for v in range(n - 1, 0, -1):
            if self.all[v]:
                self.all[self.up[v]] += self.all[v]
                self.spares[self.up[v]] += self.spares[v]
                self.inside[self.up[v]].append(v)

    def files(self):
        labelled, places = self.labelled, self.labelled.codes["where"]
        for i, w in enumerate(labelled.whose):
            if w != 2 and not self.closed[places[i]] and not labelled.secret[i]:
                yield i

    def above(self, v):
        while v:
            yield v
            v = self.up[v]

    def shared(self, a, b):
        """The deepest folder that holds both."""
        while a != b:
            if self.depth[a] >= self.depth[b]:
                a = self.up[a]
            else:
                b = self.up[b]
        return a


def _at(facet):
    """For a facet, its values from the top: at(code, depth)."""
    lines = {}

    def at(code, depth):
        if code not in lines:
            line, v = [], code
            while v:
                line.append(v)
                v = facet.parents[v]
            lines[code] = line[::-1]
        line = lines[code]
        return line[min(depth, len(line)) - 1] if line else 0
    return at


class _Dividing:
    def __init__(self, labelled):
        self.labelled = labelled
        self.subjects = [id for id in labelled.own if id not in NOT_SUBJECTS]
        self.facets = {id: labelled.facet(id) for id in (*self.subjects, "when", "kind", *(["role"] if "role" in labelled.codes else []))}
        self.at = {id: _at(f) for id, f in self.facets.items()}
        kind = labelled.facet("kind")
        self.pictures = {code for code in range(1, len(kind.names)) if kind.path(code)[0] in ("Photos", "Videos")}
        self.beside = {}               # {file: all that belong together with it, the one that leads first}, under the one that leads; beside.py
        for i, back in enumerate(labelled.beside or ()):
            if back:
                self.beside.setdefault(i - back, [i - back]).append(i)
        self.readable = {code for code in range(1, len(kind.names)) if kind.path(code)[0] in READABLE}
        self.known = {}

    def by_hand(self, v, rows):
        """
        Whether somebody chose these files one by one, as for an album, for wallpapers or for a portfolio. The folder's name or that of one around it says so, or the photos themselves do:
        from many days, hardly two of one day, and under names of many kinds, which no camera leaves behind.
        """
        where, u = self.labelled.facet("where"), v
        while where.parents[u]:
            if BY_HAND.search(where.names[u]) or APART.match(where.names[u]):
                return True
            u = where.parents[u]
        rows = self.items(rows)
        if len(rows) >= EVENT or not self.photos(rows):
            return False
        days = {self.labelled.day[i] for i in rows} - {NO_DAY}
        forms = Counter(re.sub(r"\d+", "0", self.labelled.names[i]) for i in rows)
        return len(days) >= 0.6 * len(rows) and len(forms) >= 5 and max(forms.values()) <= 0.5 * len(rows)

    def look(self, rows):
        """What a first look into these files would take: {"files": that can be opened and weren't yet, "first": how many of them at first, "tokens": about, "with": the command}, or None."""
        labelled, kinds, photos = self.labelled, self.labelled.codes["kind"], self.photos(rows)
        some = self.pictures if photos else self.readable
        left = [i for i in rows if kinds[i] in some and i not in labelled.away and not labelled.rank[i] and not (labelled.beside and labelled.beside[i])
                and not (labelled.facts and labelled.facts[i] and any(x[2] in LOOKED for x in labelled.facts[i].values()))]
        if len(left) < MIXED / 2:
            return None
        most, each = (PICTURES, A_PICTURE) if photos else (LOOK, TOKENS)
        first = min(most, len(left))
        return {"files": len(left), "first": first, "tokens": max(1, round(first * each / 10000)) * 10000, "with": "pictures" if photos else "next"}

    def words(self, rows, most=8):
        """The words that several names in this folder have and most don't: subjects, perhaps, that no facet has yet."""
        rows, held = self.items(rows), Counter()
        for i in rows:
            name = self.labelled.names[i].rpartition(".")[0] or self.labelled.names[i]
            held.update({w for w in readings(name)[-1] if len(w) > 2 and not any(c.isdigit() for c in w) and w not in _EMPTY and w not in SMALL_WORDS})
        return [(w, n) for w, n in held.most_common(60) if max(3, 0.05 * len(rows)) <= n <= 0.6 * len(rows)][:most]

    def items(self, rows):
        """The files without those that only belong to another one, such as the edits of a photo."""
        beside = self.labelled.beside
        return [i for i in rows if not beside[i]] if beside else rows

    def photos(self, rows):
        kinds = self.labelled.codes["kind"]
        return sum(kinds[i] in self.pictures for i in rows) > 0.5 * len(rows)

    def settled(self, v, rows):
        """Whether this folder is one event or one day already, and small enough: its name says a month or a day, or nearly all of its photos were taken within a month."""
        rows = self.items(rows)
        if len(rows) >= EVENT:
            return False
        named = folder_date(self.labelled.facet("where").names[v], self.labelled.last_year)
        if named and named[1]:
            return True
        days = sorted(self.labelled.day[i] for i in rows if self.labelled.day[i] != NO_DAY)
        most = max((bisect_right(days, d + 31) - k for k, d in enumerate(days)), default=0)
        return self.photos(rows) and most >= 0.9 * len(rows)

    def about_several(self, id, rows):
        """Whether many of these files name more than one value, as photos of several people do. Then no single folder is right for them."""
        f, facts = self.facets[id], self.labelled.facts
        if id not in self.known:
            self.known[id] = {plain(f.names[c]): c for c in range(1, len(f.names))}
        names, both, some = self.known[id], 0, rows[::len(rows) // 1000 + 1]
        for i in some:
            said = facts[i] if facts and facts[i] else {}
            words = re.findall(r"[^\W_]+", plain(" ".join([self.labelled.names[i], *(str(said[k][0]) for k in ("title", "description") if k in said)])))
            found = {names[t] for n in (1, 2, 3) for t in (" ".join(words[k:k + n]) for k in range(len(words) - n + 1)) if t in names}
            both += len(found - {f.parents[c] for c in found}) > 1
        return both > 0.1 * len(some)

    def today(self, v, rows):
        """How well the folders in this one divide its files, on the scale of fair()."""
        up, places, kid = self.labelled.facet("where").parents, self.labelled.codes["where"], {v: 0}
        for i in rows:
            way, u = [], places[i]
            while u not in kid:
                way.append(u)
                u = up[u]
            for w in reversed(way):
                kid[w] = kid[u] or w
                u = w
        return score_path(Counter((kid[places[i]],) for i in rows), (0,))["score"]

    def said(self, id, rows):
        """The value of each file, and one for all files that belong together: that of the first that has one."""
        out = self._own(id, rows)
        some = [(k, i) for k, i in enumerate(rows) if i in self.beside]
        at = {i: k for k, i in enumerate(rows)} if some else {}
        for _, i in some:
            here = [at[j] for j in self.beside[i] if j in at]
            value = next((out[j] for j in here if out[j]), 0)
            for j in here:
                out[j] = value
        return out

    def _own(self, id, rows):
        """
        What each file says by itself. What was only shared with it by files around it follows today's folders, so an arrangement made of it would repeat them. It counts
        only where a few files of these were looked into for the same question.
        """
        codes, facts = self.labelled.codes[id], self.labelled.facts
        if id not in SUBJECTS or not facts:
            return [codes[i] for i in rows]
        sources = [(facts[i] or {}).get(id, (0, 0, ""))[2] for i in rows]
        if len({self.labelled.sets[i] or -i for i, s in zip(rows, sources) if s in LOOKED}) >= ENOUGH:
            return [codes[i] for i in rows]
        return [0 if s in SHARED else codes[i] for i, s in zip(rows, sources)]

    def groups(self, id, rows):
        """How a facet divides these files, at each level that does, from the top: (depth, Counter of values)."""
        at, counts = self.at[id], Counter(self.said(id, rows))
        for depth in (1, 2, 3):
            out = Counter()
            for code, n in counts.items():
                out[at(code, depth)] += n
            if len(out) - (0 in out) > 1:
                yield depth, out

    def fair(self, id, rows, less=False):
        """
        How a facet divides these files when it does so well: (score, depth, Counter of values). Most are sorted, no group is nearly all, and the groups are neither tiny nor too many.
        With `less`, a subject may also leave more files unsorted, because they stay where they are. A subject may have levels, such as "Garden/Pond": where nearly all files
        are about the garden, the level below it divides them.
        """
        for depth, out in self.groups(id, rows):
            got = self._fair(id, rows, less, depth, out)
            if got or id not in self.subjects:
                return got
        return None

    def _fair(self, id, rows, less, depth, out):
        if id == "when" and (depth > 1 and len(rows) < EVENT or len(out) - (0 in out) < 3):         # the months of one year help only where there are very many files
            return None
        if id in self.subjects and (self.photos(rows) and len(rows) < EVENT and (id == "person" or self.facets[id].asks.lower().startswith("who")) or self.about_several(id, rows)):
            return None
        done, n = sum(out.values()) - out[0], len(out) - (0 in out)
        largest = max(c for v, c in out.items() if v)
        less = less and id in self.subjects
        if done < (PART if less else 0.5) * len(rows) or largest > 0.85 * done or n > MOST_GROUPS or done < (3 if less else 4) * n:
            return None
        score = score_path(Counter({(v,): c for v, c in out.items()}), (0,))["score"]
        return score, depth, out

    def _step(self, id, depth, rows):
        """The step as the page counts it: levels below the value that all files share. With an unsorted file they share none."""
        return id, depth - self.shared(id, rows, depth - 1)

    def shared(self, id, rows, most=3):
        """How many levels of a facet are the same for all of these files."""
        codes, at = {self.labelled.codes[id][i] for i in rows}, self.at[id]
        return next((d for d in range(most, 0, -1) if 0 not in codes and len({at(c, d) for c in codes}) == 1), 0)

    def path(self, rows, first=None, but=()):
        """
        The best way to arrange these files, one or two facets deep, or None. A date sorts every file and says nothing of what it is about. So among papers and other work any subject that
        divides them comes before the dates, and among photos one that does about as well.
        """
        found, photos = [], self.photos(rows)
        for id in self.facets if first is None else (first,):
            if id in but or id == "kind" or id == "role" and first != "role":         # by kind, one subject would lie in several folders
                continue
            got = self.fair(id, rows, not photos)
            if got:
                found.append((got[0] + (0.15 if id in self.subjects else 0), id, got[1], got[2]))
        if not found:
            return None
        if not photos:
            found = [x for x in found if x[1] in self.subjects] or found
        _, id, depth, out = max(found, key=lambda x: x[0])
        path, largest = [self._step(id, depth, rows)], max(c for v, c in out.items() if v)
        if largest > CROWDED:          # one more level only where a group would still be a crowd
            value = next(v for v, c in out.items() if v and c == largest)
            codes, at = self.labelled.codes[id], self.at[id]
            rest = self.path([i for i in rows if at(codes[i], depth) == value], but=(*but, id, "role"))
            if rest:
                path.append(rest[0])
        return path


def _count(n, one, many=None):
    return "%s %s" % (format(n, ","), one if n == 1 else many or one + "s")


def basis(labelled, rows, subjects):
    """What is known of these files and from where: how many were looked into, how many were told something by files like them, and of how many only names tell the subject."""
    read = told = named = 0
    counted = set()
    for i in rows:
        facts = labelled.facts[i] if labelled.facts else None
        if labelled.sets[i]:           # copies borrow what the one that was read says
            facts = None if labelled.sets[i] in counted else facts
            counted.add(labelled.sets[i])
        sources = {v[2] for k, v in facts.items() if k in SUBJECTS or k in ("title", "description")} if facts else ()
        if any(s in LOOKED for s in sources):
            read += 1
        elif sources:
            told += 1
        elif any(labelled.codes[id][i] for id in subjects):
            named += 1
    return {"read": read, "told": told, "named": named}


def rests(b, files):
    """In one word: "contents", "some" of it, "names", or "nothing" yet beyond dates and kinds."""
    if b["read"] and b["read"] + b["told"] >= 0.5 * files and (b["read"] >= 3 or b["read"] >= 0.5 * files):
        return "contents"
    return "some" if b["read"] else "names" if b["named"] + b["told"] >= 0.2 * files else "nothing"


def _subjects_there(divide, rows):
    """The facet that shows several subjects among loose files, and what to say of it."""
    best = None
    for id in divide.subjects:
        got = divide.fair(id, rows)
        if not got:
            continue
        some = [(v, c) for v, c in got[2].most_common() if v and c >= 0.1 * len(rows)]
        if len(some) >= 3 and (not best or got[0] > best[0]):
            f = divide.facets[id]
            best = got[0], id, "They are about several things: %s." % ", ".join("%s (%s)" % (f.names[v], format(c, ",")) for v, c in some[:4])
    return best


def _twice(folders):
    """{folder: files in it whose content is in it already}, each at the deepest folder that holds both."""
    labelled, places = folders.labelled, folders.labelled.codes["where"]
    seen, out = defaultdict(list), Counter()
    for i in folders.files():
        s = labelled.sets[i]
        if s:
            if seen[s]:
                deepest = max((folders.shared(places[i], v) for v in seen[s]), key=folders.depth.__getitem__)
                out[deepest] += 1
            if len(seen[s]) < 5 and places[i] not in seen[s]:
                seen[s].append(places[i])
    out.pop(0, None)
    return out


def _spread(folders, divide):
    """{folder: {(facet, value): folders in it that have files of this project or event}}, at the deepest folder that holds them. Only for those that a look into files found."""
    labelled, places, out = folders.labelled, folders.labelled.codes["where"], defaultdict(dict)
    for id in TOGETHER:
        if id not in divide.subjects:
            continue
        held, looked = defaultdict(Counter), set()
        for i in folders.files():
            source = (labelled.facts and labelled.facts[i] or {}).get(id, (0, 0, ""))[2]
            if labelled.codes[id][i] and not labelled.rank[i] and source not in SHARED:
                held[labelled.codes[id][i]][places[i]] += 1
                if source in LOOKED:
                    looked.add(labelled.codes[id][i])
        for value in looked:           # names alone would only repeat that folders have names; this grows out of what was found in files
            at = held[value]
            parts, counts = defaultdict(set), defaultdict(Counter)
            for v, n in at.items():
                if n < 2:
                    continue
                parts[v].add(v)
                counts[v][v] += n
                for u in folders.above(v):
                    parts[folders.up[u]].add(u)
                    counts[folders.up[u]][u] += n
            for v, some in parts.items():
                rest = sum(counts[v].values()) - max(counts[v].values())         # a stray file or two is no reason to move all others
                if v and len(some) > 1 and rest >= 3 and rest >= 0.1 * sum(counts[v].values()):
                    out[v][id, value] = len(some)
    return out


def find(labelled):
    """
    {"looked": folders with files of the person's own, "stay": their files that no suggestion touches, "found": [...]}. Each of `found` has the folder's code `v`, whether it is about
    its loose files `only`, the reasons `why`, the `path` of an arrangement, `files`, what it rests on, and `words` when Claude named it in facets.json.
    """
    folders, divide = _Folders(labelled), _Dividing(labelled)
    places, where = labelled.codes["where"], folders.where
    loose = {v: [] for v in range(1, len(folders.own)) if folders.own[v] >= MIXED and folders.spare[v] <= 0.5 * folders.own[v]}
    for i in folders.files():
        if places[i] in loose:
            loose[places[i]].append(i)
    found, still, moving = {}, [], set()

    def add(v, only, rows, why, path, words=None):
        if words is None and not (path and better(v, only, rows, path)):         # something is wrong there, and nothing known yet that would divide it well
            if not only:
                return
            still.append({"v": v, "only": only, "why": why, "files": len(rows), "basis": basis(labelled, rows, divide.subjects)})
            return
        b = basis(labelled, rows, divide.subjects)
        first = path[0][0]
        sorted_ = {i for i, value in zip(rows, divide.said(first, rows)) if value}
        moving.update(sorted_)
        # Among papers a date is only what could be told so far, and the page says so.
        dates = first == "when" and not words and not divide.photos(rows)
        months = any(id == "when" for id, *_ in path) and divide.shared("when", rows)          # all of one year, so the first step makes months
        found[v, only] = {**({"dates": True} if dates else {}), **({"months": True} if months else {}), "v": v, "only": only, "why": why, "path": path, "files": len(rows), "sorted": len(sorted_), "bytes": sum(labelled.size[i] for i in rows), "basis": b, "rests": rests(b, len(rows)), **({"words": words} if words else {})}

    def better(v, only, rows, path):
        """Whether an arrangement is clearly better than today's folders. Fewer and better: in doubt a folder is left alone."""
        if only and folders.depth[v] == 1 and path[0][0] == "when" and not divide.photos(rows):         # what gathers at the top of a drive has nothing in common, and years don't help
            return False
        if path[1:] == [("where", 1)]:         # what lies in several folders comes together, and the rest stays
            return True
        subject = path[0][0] in divide.subjects and not divide.photos(rows)
        got = divide.fair(path[0][0], rows, subject)
        return bool(got) and got[0] >= ((FAIR if subject else WELL) if only else divide.today(v, rows) + (BETTER / 2 if subject else BETTER))

    twice = _twice(folders)
    role = divide.facets.get("role")
    for v, rows in loose.items():
        why, first, items = [], None, len(divide.items(rows))
        if items < MIXED or divide.settled(v, rows) or divide.by_hand(v, rows):
            continue
        if items >= CROWDED:
            why.append("%s lie loose in it." % _count(len(rows), "file"))
        subjects = _subjects_there(divide, rows)
        if subjects:
            why.append(subjects[2])
            first = subjects[1]
        if role:
            states = Counter(role.names[labelled.codes["role"][i]] for i in rows)
            drafts, done = states["Working version"], states["Final version"] + states["Latest version"]
            if drafts >= DRAFTS and done and drafts + done >= 0.3 * len(rows):
                why.append("%s lie beside %s." % (_count(drafts, "draft"), _count(done, "finished version")))
                first = first or "role"
        again = Counter(labelled.sets[i] for i in rows if labelled.sets[i])
        more = sum(again.values()) - len(again)
        if more >= TWICE and more >= 0.2 * len(rows):
            why.append("%s in it once more." % _count(more, "file is", "files are"))
        if why:
            add(v, True, rows, why, divide.path(rows, first) or divide.path(rows))

    # Folders with all that is in them, and never a whole listed folder: that is what the other maps are for.
    spread, wide = _spread(folders, divide), {}
    for v in range(1, len(folders.all)):
        if folders.depth[v] < 2 or folders.closed[v] or folders.all[v] < 20 or folders.spares[v] > 0.5 * folders.all[v]:
            continue
        why, first, kids = [], None, folders.inside.get(v, ())
        single = sum(folders.all[k] <= 1 for k in kids)
        if len(kids) >= SINGLE and single >= NEARLY * len(kids):
            why.append("%s of the %s in it hold a single file." % (format(single, ","), _count(len(kids), "folder")))
        if twice[v] >= TWICE and twice[v] >= 0.2 * folders.all[v] and folders.own[v] < folders.all[v]:
            why.append("%s in it once more, in another folder." % _count(twice[v], "file is", "files are"))
        some = spread.get(v, {})
        for id in TOGETHER:
            values = [value for f, value in some if f == id]
            if len(values) >= SPREAD:
                names = sorted((divide.facets[id].names[value] for value in values), key=str.casefold)
                why.append("%s in more than one of its folders: %s%s." % (_count(len(values), id + " lies", id + "s lie"), ", ".join(names[:4]), " and others" if len(names) > 4 else ""))
                first = first or id
        if why:
            wide[v] = why, first
    named = [_named(m, where) for m in labelled.maps if m.get("inside")]
    chosen = set(sorted(wide, key=lambda v: -folders.all[v])[:WHOLE]) | {v for v, _ in named if v}
    rows_in, line = defaultdict(list), {}
    for i in folders.files() if chosen else ():
        v = places[i]
        if v not in line:
            line[v] = [u for u in folders.above(v) if u in chosen]
        for u in line[v]:
            rows_in[u].append(i)
    for v in sorted(chosen & wide.keys()):
        why, first = wide[v]
        if divide.by_hand(v, rows_in[v]) or not first and divide.settled(v, rows_in[v]):
            continue
        # What belongs to a project comes together, with today's folders inside. The rest of a wide folder stays as it is.
        if first:
            depth = next((d for d, _ in divide.groups(first, rows_in[v])), 1)
            path = [divide._step(first, depth, rows_in[v]), ("where", 1)]
        add(v, False, rows_in[v], why, path if first else divide.path(rows_in[v]))
    for v, m in named:
        path = [s for s in m["path"] if s[0] in labelled.codes]
        if v and path and not folders.closed[v]:
            rows = [i for i in rows_in[v] if places[i] == v] if m.get("loose") else rows_in[v]
            before = found.get((v, bool(m.get("loose"))), {})
            add(v, bool(m.get("loose")), rows, before.get("why", []), path, {k: m[k] for k in ("name", "motto", "says")})

    for x in (*found.values(), *still):
        rows = loose[x["v"]] if x["only"] and x["v"] in loose else rows_in[x["v"]]
        if labelled.away and all(i in labelled.away for i in rows):         # nobody can look into these from here
            x["away"] = True
        elif x.get("dates") or "path" not in x:
            x["look"] = divide.look(rows)
        if (x.get("dates") or "path" not in x) and not divide.photos(rows):
            x["said"] = divide.words(rows)
    out = sorted(found.values(), key=lambda x: ("words" not in x, "dates" in x, -x["files"], x["v"]))
    for x in still:
        x["rests"] = rests(x["basis"], x["files"])
    still.sort(key=lambda x: (-x["files"], x["v"]))
    return {"looked": sum(1 for v in range(1, len(folders.own)) if folders.own[v]), "stay": sum(folders.own) - len(moving), "files": sum(folders.own), "count": len(out), "found": out[:MOST], "open": still[:MOST]}


def _named(m, where):
    """The folder that a map of facets.json is for, or None when it isn't on the list."""
    return next((v for v in range(1, len(where.names)) if "/".join(where.path(v)) == m["inside"].replace("\\", "/").strip("/")), None), m


SAYS = {"contents": "what is in them", "some": "a few of its files were looked into", "names": "names, folders and dates", "nothing": "only dates and kinds are known"}


def text(labelled):
    """For fit.md: the folders found, and those where reading would tell most."""
    got, where = find(labelled), labelled.facet("where")
    lines = ["# Folders whose inside could be arranged differently", "",
             "%s with files of the person's own, and %s of %s can stay where they are. A folder is named here only for a sign, never because another order is possible." % (_count(got["looked"], "folder"), format(got["stay"], ","), _count(got["files"], "file")), ""]
    for x in got["found"][:25]:
        path = ", ".join("%s:%d" % s if s[1] > 1 else s[0] for s in x["path"])
        lines.append("- %s%s: %s %s Suggested: %s. Known: %s." % ("/".join(where.path(x["v"])), ", only its loose files" if x["only"] else "", _count(x["files"], "file") + ".", " ".join(x["why"]), path + (", for now, because only dates could be told" if x.get("dates") else ""), SAYS[x["rests"]]))
    if not got["found"]:
        lines.append("- none stands out")
    if got["open"]:
        lines += ["", "These have a sign too, but nothing is known yet that would divide them:", ""]
        lines += ["- %s: %s%s" % ("/".join(where.path(x["v"])), " ".join(x["why"]), " Its files can't be opened from here." if x.get("away") else "") for x in got["open"][:15]]
    missing = [_named(m, where)[1]["inside"] for m in labelled.maps if m.get("inside") and _named(m, where)[0] is None]
    lines += ["- %s is named under maps and isn't on the list. Write the folder as it stands here, from the name of the listed folder on." % p for p in missing]
    said = [x for x in got["found"] + got["open"] if x.get("said")][:15]
    if said:
        lines += ["", "Words that several names have in folders without a subject so far. Where they are about something, add them to a facet first, because that costs nothing:", ""]
        lines += ["- %s: %s" % ("/".join(where.path(x["v"])), ", ".join("%s (%s)" % (w, format(n, ",")) for w, n in x["said"])) for x in said]
    read = next_to_read(labelled, got)
    if read:
        lines += ["", "Worth looking into next, because names tell little there. Ask `gates --inside` first what that would take. After `learn`, `check` and `maps` show what came of it.", ""]
        lines += ['- %s, of which %s looked into%s: `gates --inside "%s"`, then `%s --inside "%s"`' % (_count(x["files"], "file"), _count(x["basis"]["read"], "was", "were"), ". A first look at %d takes about %s tokens" % (x["look"]["first"], format(x["look"]["tokens"], ",")) if x.get("look") else "", "/".join(where.path(x["v"])), x["with"], "/".join(where.path(x["v"]))) for x in read]
    return "\n".join(lines) + "\n"


def next_to_read(labelled, got, most=8):
    """The folders where looking into files would change most: many that can be opened, of which neither names nor readings tell a subject. `with` is the command."""
    places, kinds, photos = labelled.codes["where"], labelled.codes["kind"], set()
    f = labelled.facet("kind")
    for code in range(1, len(f.names)):
        if f.path(code)[0] == "Photos":
            photos.add(code)
    want = {x["v"]: x for x in reversed(got["open"] + got["found"]) if x["only"] and x["rests"] != "contents"}
    here, shown = Counter(), Counter()
    for i, v in enumerate(places):
        if v in want and i not in labelled.away and labelled.whose[i] != 2 and not labelled.secret[i] and not labelled.rank[i]:
            here[v] += 1
            shown[v] += kinds[i] in photos
    out = []
    for v, x in want.items():
        if x.get("look", 1) is None:            # drawings, for example, tell a reader nothing
            continue
        b = x["basis"]
        # Where a subject from the names divides the files well already, reading adds little.
        left = here[v] - b["read"] - b["told"] - (1 if x.get("path") and x["path"][0][0] in labelled.own and x["path"][0][0] not in NOT_SUBJECTS else 0.9) * b["named"]
        if left >= MIXED / 2:
            out.append((-left, v, {**x, "with": "pictures" if shown[v] > 0.5 * here[v] else "next"}))
    return [x for _, _, x in sorted(out, key=lambda y: y[:2])[:most]]
