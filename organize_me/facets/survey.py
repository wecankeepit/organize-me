"""
The survey: a few pages of text that show Claude what a person's files are about, so that it can
propose facets that fit this person. It is made from names, folders, sizes and dates alone.

It leaves out files that are available elsewhere, and the names of files marked as secret.
"""

import random
import re
from array import array
from collections import Counter, defaultdict

from .labels import NO_DAY, coverage, gaps
from .words import date_of, has_no_spaces, readings

# Words that say nothing about a person: grammar, cameras, computers and file housekeeping.
DULL = set(
    """a an and are as at be by for from in into is it its my new no not of off on or our out the this to up us was we with your
    img dsc dscn dscf pict pic pics image images photo photos picture pictures video videos movie movies mov mvi vid pano screenshot
    screen shot scan scans scanned file files folder folders document documents doc docs untitled copy copies final draft version ver
    old misc stuff temp tmp backup backups bak data desktop downloads download users user library home volume disk drive mac pc
    windows application applications support program programs system cache caches preferences thumbs previews masters originals
    original modified resources contents src lib bin build dist test tests index main readme page pages item items
    jpg jpeg png gif pdf txt html htm css js xml json am pm de la le el und der die""".split()
)

_NUMBER = re.compile(r"\d+")


def human(size):
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if size < 1000 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "bytes" or size >= 10 else f"{size:.1f} {unit}"
        size /= 1000


def _count(n, thing):
    return f"{n:,} {thing}" if n == 1 else f"{n:,} {thing}s"


class _Tally:
    __slots__ = ("files", "size", "first", "last", "kinds")

    def __init__(self):
        self.files, self.size, self.first, self.last, self.kinds = 0, 0.0, None, None, Counter()

    def add(self, size, year, kind):
        self.files += 1
        self.size += size
        self.kinds[kind] += 1
        if year:
            self.first = year if self.first is None or year < self.first else self.first
            self.last = year if self.last is None or year > self.last else self.last

    def join(self, other):
        self.files += other.files
        self.size += other.size
        self.kinds.update(other.kinds)
        for y in (other.first, other.last):
            if y:
                self.first = y if self.first is None or y < self.first else self.first
                self.last = y if self.last is None or y > self.last else self.last

    def __str__(self):
        years = "no dates" if self.first is None else str(self.first) if self.first == self.last else f"{self.first} to {self.last}"
        kinds = ", ".join(k for k, _ in self.kinds.most_common(2))
        return f"{_count(self.files, 'file')}, {human(self.size)}, {years}, {kinds}"


def survey(labelled, folders=220, phrases=160, samples=70, seed=1):
    """The survey as text. The numbers set how many lines each part may have."""
    n = len(labelled)
    where, places = labelled.facet("where"), labelled.codes["where"]
    kinds, kind_codes = labelled.facet("kind"), labelled.codes["kind"]
    top_kind = [kinds.path(c)[0] if c else "Other kinds" for c in range(len(kinds.names))]
    year_of = {}

    def year(i):
        day = labelled.day[i]
        if day == NO_DAY:
            return None
        got = year_of.get(day)
        if got is None:
            got = year_of[day] = date_of(day).year
        return got

    whose = [_Tally() for _ in range(4)]
    own = array("q")
    by_kind, by_year, by_place = defaultdict(_Tally), defaultdict(_Tally), defaultdict(_Tally)
    for i in range(n):
        w, size, y, k = labelled.whose[i], labelled.size[i], year(i), top_kind[kind_codes[i]]
        whose[w].add(size, y, k)
        if w == 2:
            continue
        own.append(i)
        by_kind[k].add(size, y, k)
        by_year[y].add(size, y, k)
        by_place[places[i]].add(size, y, k)

    out = ["# Survey of these files", ""]
    out.append("Made from names, folders, sizes and dates. No file was opened. Everything below is about the files that are the person's or not sure.")
    out += ["", "## How much there is", ""]
    out += [f"- {name}: {t}" for name, t in zip(("Yours", "Not sure", "Generally downloadable (left out below)", "Collected by you"), whose) if t.files]
    out += ["", "## Kinds", ""]
    out += [f"- {k}: {_count(t.files, 'file')}, {human(t.size)}" for k, t in sorted(by_kind.items(), key=lambda x: -x[1].files)]
    out += ["", "## Years", ""]
    out += [f"- {y or 'No date'}: {t}" for y, t in sorted(by_year.items(), key=lambda x: x[0] or 0)]

    out += ["", "## Folders", "", "The largest folders are opened first. A number counts everything inside.", ""]
    out += _outline(where, dict(by_place), folders)

    out += ["", "## Words in names", "", "Words and phrases from folder and file names, by how many folders use them. Files, years and an example follow.", ""]
    out += _phrases(labelled, own, where, places, year, phrases)

    out += ["", "## A sample", "", "Folders picked by chance, with a few of their files.", ""]
    out += _sample(labelled, own, where, places, samples, random.Random(seed))
    return "\n".join(out) + "\n"


def _outline(where, tallies, most):
    inside = defaultdict(list)
    for v in range(len(where.names) - 1, 0, -1):
        if v in tallies:
            p = where.parents[v]
            inside[p].append(v)
            tallies.setdefault(p, _Tally()).join(tallies[v])
    shown, todo, series = {0}, list(inside[0]), defaultdict(list)
    while todo and len(shown) <= most:
        todo.sort(key=lambda v: tallies[v].files)
        v = todo.pop()
        shown.add(v)
        # Folders whose names differ only in their numbers, such as one a year, share one line.
        shapes = defaultdict(list)
        for k in inside[v]:
            shapes[_NUMBER.sub("#", where.names[k])].append(k)
        for alike in shapes.values():
            if len(alike) > 3:
                series[v].append(sorted(alike, key=lambda k: where.names[k]))
            else:
                todo += alike
    lines = []

    def write(v, depth, prefix=""):
        kids = sorted((k for k in inside[v] if k in shown), key=lambda k: -tallies[k].files)
        # A folder that holds only one folder is written on that folder's line.
        if len(kids) == 1 == len(inside[v]) and tallies[kids[0]].files == tallies[v].files:
            return write(kids[0], depth, f"{prefix}{where.names[v]}/")
        lines.append(f"{'  ' * depth}- {prefix}{where.names[v]}/ ({tallies[v]})")
        for k in kids:
            write(k, depth + 1)
        for alike in series[v]:
            total = _Tally()
            for k in alike:
                total.join(tallies[k])
            within = Counter(where.names[k] for a in alike for k in inside[a])
            each = f"; in them: {', '.join(n for n, _ in within.most_common(5))}" if within else ""
            lines.append(f"{'  ' * (depth + 1)}- {len(alike)} folders from {where.names[alike[0]]}/ to {where.names[alike[-1]]}/ ({total}{each})")
        told = {k for alike in series[v] for k in alike}
        hidden = [k for k in inside[v] if k not in shown and k not in told]
        if hidden:
            names = ", ".join(where.names[k] for k in sorted(hidden, key=lambda k: -tallies[k].files)[:6])
            more = f" and {len(hidden) - 6:,} more" if len(hidden) > 6 else ""
            lines.append(f"{'  ' * (depth + 1)}- also: {names}{more} ({_count(sum(tallies[k].files for k in hidden), 'file')})")

    for v in sorted((k for k in inside[0] if k in shown), key=lambda k: -tallies[k].files):
        write(v, 0)
    return lines


def _candidates(name):
    """The phrases of one to three words in a name that could mean something."""
    if has_no_spaces(name):
        return {name}
    found = set()
    for tokens in readings(name):
        for size in (1, 2, 3):
            for i in range(len(tokens) - size + 1):
                part = tokens[i : i + size]
                if part[0] in DULL or part[-1] in DULL or len(part[0]) < 2 or part[0].isdigit() or part[-1].isdigit():
                    continue
                found.add(" ".join(part))
    return found


def _phrases(labelled, own, where, places, year, most):
    below, first, last = Counter(), {}, {}
    folders, example = Counter(), {}
    in_folder = {}

    def folder_phrases(v):
        got = in_folder.get(v)
        if got is None:
            if not where.parents[v]:
                got = frozenset()
            else:
                mine = _candidates(where.names[v])
                for p in mine:
                    folders[p] += 1
                    example.setdefault(p, "/".join(where.path(v)[1:]))
                got = folder_phrases(where.parents[v]) | mine
            in_folder[v] = got
        return got

    seen_in = set()
    for i in own:
        v = places[i]
        spoken = folder_phrases(v)
        if not labelled.secret[i]:
            stem = labelled.names[i].rpartition(".")[0] or labelled.names[i]
            fresh = _candidates(stem) - spoken
            for p in fresh:
                if (v, p) not in seen_in:
                    seen_in.add((v, p))
                    folders[p] += 1
                    example.setdefault(p, "/".join((*where.path(v)[1:], labelled.names[i])))
            spoken = spoken | fresh
        y = year(i)
        for p in spoken:
            below[p] += 1
            if y:
                first[p] = min(first.get(p, y), y)
                last[p] = max(last.get(p, y), y)
    # A phrase in many separate folders says more than one in a single folder with many files.
    ranked = sorted((p for p in below if below[p] > 1), key=lambda p: (-(folders[p] * min(below[p], 400) ** 0.5), p))
    lines, told = [], set()
    for p in ranked:
        if len(lines) >= most:
            break
        # "Maya" and "Maya recital" in the same files: the first one told is enough.
        if any(below[p] == below[q] and (p in q or q in p) for q in told):
            continue
        told.add(p)
        years = "" if p not in first else f", {first[p]}" if first[p] == last[p] else f", {first[p]} to {last[p]}"
        lines.append(f"- {p}: {_count(folders[p], 'folder')}, {_count(below[p], 'file')}{years}. {example[p]}")
    return lines


def _sample(labelled, own, where, places, most, rng):
    held = defaultdict(list)
    for i in own:
        kept = held[places[i]]
        if not labelled.secret[i] and len(kept) < 12:
            kept.append(i)
    choice = sorted(v for v in held if held[v])
    rng.shuffle(choice)
    lines = []
    for v in sorted(choice[:most], key=where.path):
        names = [labelled.names[i] for i in rng.sample(held[v], min(4, len(held[v])))]
        lines.append(f"- {'/'.join(where.path(v)[1:]) or where.names[v]}/ : {'; '.join(names)}")
    return lines


def report(labelled, most=25):
    """How well the facets fit: what each one sorted, its values, and the folders it left out."""
    out = ["# How the facets fit", ""]
    for c in coverage(labelled):
        facet, codes = labelled.facet(c["id"]), labelled.codes[c["id"]]
        share = c["sorted"] / c["files"] if c["files"] else 0
        share_bytes = c["bytes_sorted"] / c["bytes"] if c["bytes"] else 0
        out += [f"## {facet.name}: {share:.0%} of files, {share_bytes:.0%} of bytes", ""]
        counts = Counter(codes[i] for i in range(len(labelled)) if labelled.whose[i] != 2)
        for code in range(1, len(facet.names)):
            inside = sum(k for v, k in counts.items() if code in _lineage(facet, v))
            note = " (no files: the rule may be wrong)" if not inside else ""
            out.append(f"- {' / '.join(facet.path(code))}: {inside:,}{note}")
        out += ["", "Not sorted, by folder:", ""]
        out += [f"- {path}: {_count(files, 'file')}, {human(size)}" for path, files, size in gaps(labelled, c["id"], most)] or ["- nothing"]
        out.append("")
    return "\n".join(out)


def _lineage(facet, code):
    while code:
        yield code
        code = facet.parents[code]

