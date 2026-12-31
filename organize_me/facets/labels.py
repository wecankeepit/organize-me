"""
Labels every file of an inventory: the person's own facets, and four that every map has (when,
kind, where it is now, whose). The result is held as columns, one number per file and facet, so
a few million files fit in memory, and is saved beside the inventory, never in the files.
"""

import datetime
import json
import os
import sqlite3
from array import array
from collections import Counter
from itertools import groupby

from .. import aside, beside, clock, covered, several, taken
from ..clock import UTC
from ..closed import MAIL
from ..inventory import connect
from . import facts
from .rules import Facet
from .words import KIND_NAMES, day_number, earliest, folder_date, looks_copied, made_on

NO_DAY = -(2**31)
WHOSE = ("mine", "unsure", "theirs")
WHOSE_NAMES = ("Yours", "Not sure", "Generally downloadable")
# In doubt a file of a kind that people make stays with the person's own, as "not sure". These rules only know its surroundings or its format, and an answer
# or another rule says itself how sure it is.
DOUBTFUL, DOUBT = ("app data", "disk image", "program text", "book"), 0.8
LITTLE = 0.6
MONTHS = "January February March April May June July August September October November December".split()

COLUMNS = "id, root_id, root, folder, name, ext, kind, size, modified, secret, hard_link, bundle, answer, copy_group"


class Labelled:
    """The columns: one entry per file, in the inventory's order."""

    def __init__(self, facets, last_year):
        self.last_year = last_year
        self.ids = array("q")
        self.size = array("d")
        self.day = array("i")
        self.whose = array("B")
        self.bundled = array("B")
        self.secret = array("B")
        self.copies = array("I")
        # Copies share a set, numbered from 1 (0: no copies). In a set, rank 0 is the one to show for all.
        self.sets = array("I")
        self.rank = array("H")
        self.second = array("B")      # 1: another name of a file that is here already, on the same disk
        self.drives = []              # the drives under the listed folders with their room; space.py
        self.speed = None             # what the maps say about the speeds of storage; speed.py
        self.owned = None             # what the person owns and rents, in a line; power.py
        self.private = b""            # why a file is suggested for no cloud, or 0; offline.py
        self.cloud_seen = []          # folders whose names were looked over for that; cloudlook.py
        self.cloud_doubts = {}        # file: (kind, folder) for what the person is asked about; cloudlook.py
        self.cloud_words = []         # what the person said about clouds, by folder
        self.keeping = None           # originals, backup and curated selection
        self.names = []
        self.broken = {}              # names with a line break in them, which `names` shows with a space
        self.mail = set()             # files that are closed for no other reason than being mail
        self.online = set()           # files of which only a placeholder is here
        self.away = set()             # files that can't be opened from here: placeholders, those of other computers, and those of a cloud drive's list
        self.beside = None            # for each file how far before it the one lies that it belongs to; beside.py
        self.pieces = []              # folders that have to stay in one piece, as codes of `where`: software projects, saved websites and collections
        self.listed = {}              # for each folder on the maps, the day of its list
        self.addresses = {}
        self.computers = {}    # for folders on other computers
        self.coverage = None   # which folders the maps cover, and which not yet
        self.facets = [Facet("when", "When", "When was it made?"), Facet("kind", "Kind", "What kind of file is it?")]
        self.facets += facets.facets
        self.facets += [Facet("whose", "Whose", "Could you get it again?"), Facet("where", "Where it is now", "Which folder holds it today?")]
        self.codes = {f.id: array("I") for f in self.facets}
        self.maps = facets.maps
        self.own = [f.id for f in facets.facets]
        self.aside = None      # what was set aside as available elsewhere
        self.why, self.why_texts = None, []         # the reason for each file's role
        self.facts = None      # what was learned from contents, when something was

    def __len__(self):
        return len(self.ids)

    def blank(self):
        """A column in which no file is sorted."""
        return array("I", bytes(4 * len(self.ids)))

    def facet(self, id):
        return next(f for f in self.facets if f.id == id)


class _FolderDates:
    """The date that a file's folders give it: the closest one that has a date."""

    def __init__(self, last_year):
        self.last_year, self.known = last_year, {"": None}

    def __call__(self, folder):
        if folder not in self.known:
            above, _, name = folder.rpartition("/")
            self.known[folder] = folder_date(name, self.last_year) or self(above)
        return self.known[folder]


def copy_dates(rows, last_year, clocks=None):
    """
    The earliest date that any copy of a file has, for each copy_group. Copies made in one go often
    carry the day they were made, so one copy with the true date corrects all the others.
    """
    dates, folder_dates = {}, _FolderDates(last_year)
    for row in rows:
        group = row["copy_group"]
        if group is not None:
            made = made_on(row["name"], folder_dates(row["folder"] or ""), row["modified"], last_year, (clocks or {}).get(row["root_id"], UTC))
            dates[group] = earliest(dates.get(group), made)
    return dates


def label(rows, facets, last_year=None, roots=None, dates=None, clocks=None):
    """
    Labels files. `rows` gives dicts or sqlite3 rows with COLUMNS, in any order, and `dates` is
    copy_dates() of the same rows. `roots` gives each root_id a name of its own, and `clocks` its clock. Only names, folders,
    sizes and dates are used: no file is opened.
    """
    last_year = last_year or datetime.date.today().year
    dates, folder_dates = dates or {}, _FolderDates(last_year)
    out = Labelled(facets, last_year)
    when, kinds, whose, where = (out.facet(x) for x in ("when", "kind", "whose", "where"))
    for name in WHOSE_NAMES:
        whose.code((name,))
    own_codes = [out.codes[id] for id in out.own]
    folders, groups, copies, linked = {}, array("q"), Counter(), {}
    weak, refused, own_dates, backup, lost = array("Q"), array("Q"), array("q"), array("B"), set()

    def folder_of(root, folder, parts):
        key = (root, folder)
        got = folders.get(key)
        if got is None:
            if parts:
                above = folder_of(root, "/".join(parts[:-1]), parts[:-1])
                got = facets.folder(parts, above[0]), where.code((*where.path(above[1]), parts[-1])), above[2] or looks_copied(parts[-1])
            else:
                got = facets.folder((), None), where.code((root,)), False
            folders[key] = got
        return got

    for row in rows:
        name, folder, root = row["name"], row["folder"] or "", (roots or {}).get(row["root_id"], row["root"])
        rules, place, in_backup = folder_of(root, folder, tuple(p for p in folder.split("/") if p))
        bundle = row["bundle"]
        if bundle:
            # Inside a photo library and the like, the folders are the program's, not the person's.
            place = folder_of(root, bundle, tuple(p for p in bundle.split("/") if p))[1]
        copy = row["copy_group"]
        own = made_on(name, folder_dates(folder), row["modified"], last_year, (clocks or {}).get(row["root_id"], UTC))
        made = own if copy is None else dates.get(copy) or own
        day = None
        if made:
            day = day_number(made[0], made[1] or 1, made[2] or 1)
            year = (str(made[0]),)
            out.codes["when"].append(when.code((*year, MONTHS[made[1] - 1]) if made[1] else year))
        else:
            out.codes["when"].append(0)
        kind, ext = row["kind"], row["ext"]
        group = KIND_NAMES.get(kind, "Other kinds")
        out.codes["kind"].append(kinds.code((group, "." + ext) if ext else (group,)))
        out.codes["where"].append(place)
        answer = WHOSE.index(row["answer"]) if row["answer"] in WHOSE else 1
        out.codes["whose"].append(answer + 1)
        codes, last_resort, kept_away = facets.file(name, kind, day, rules)
        for column, code in zip(own_codes, codes):
            column.append(code)
        weak.append(last_resort)
        refused.append(kept_away)
        own_dates.append(own[0] * 10000 + (own[1] or 13) * 100 + (own[2] or 32) if own else 10**8)
        backup.append(in_backup)
        out.ids.append(row["id"])
        size, link = row["size"] or 0, row["hard_link"]
        if link:
            # One file under two names takes its space once, under the name that is most the person's own.
            at, now = linked.get(link), len(out.size)
            if at is None:
                linked[link] = now
            elif out.whose[at] <= answer:
                size = 0
                lost.add(now)
            else:
                out.size[at], linked[link] = 0, now
                lost.add(at)
        out.size.append(size)
        out.bundled.append(1 if bundle else 0)
        out.day.append(NO_DAY if day is None else day)
        out.whose.append(answer)
        out.secret.append(1 if row["secret"] else 0)
        if row["secret"] == MAIL:
            out.mail.add(len(out.names))
        if "\n" in name:
            out.broken[len(out.names)] = name
        out.names.append(name.replace("\n", " "))
        groups.append(-1 if copy is None else copy)
        if copy is not None:
            copies[copy] += 1
    out.copies.extend(1 if g < 0 else copies[g] for g in groups)
    out.sets.extend(0 for _ in groups)
    out.rank.extend(0 for _ in groups)
    out.second.extend(1 if i in lost else 0 for i in range(len(groups)))
    copied = sorted((i for i, g in enumerate(groups) if g >= 0 and copies[g] > 1), key=groups.__getitem__)
    for number, (_, members) in enumerate(groupby(copied, key=groups.__getitem__), 1):
        # The copy to show is the one most the person's own, outside backups, with the earliest date.
        members = sorted(members, key=lambda i: (out.whose[i], i in lost, backup[i], own_dates[i], i))
        for rank, i in enumerate(members):
            out.sets[i], out.rank[i] = number, min(rank, 65535)
        _share(members, own_codes, weak, refused)
    return out


def _share(members, columns, weak, refused):
    """
    Gives copies each other's labels. A label from a name or folder fills a facet that another copy has
    blank, or answered only by kind or date. Copies in two people's folders each keep their own,
    and one that a `not` kept away from a value stays as it is.
    """
    for f, column in enumerate(columns):
        found = {column[i] for i in members}
        if len(found) < 2:
            continue
        bit = 1 << f
        best = next((column[i] for i in members if column[i] and not weak[i] & bit), 0) or next(column[i] for i in members if column[i])
        for i in members:
            if (not column[i] or weak[i] & bit) and not refused[i] & bit:
                column[i] = best


def _versions(out, db, found, work):
    """The role of each file, the work it is a version of, and the places that have a copy of it."""
    from .. import closed, keeping, offline, power, reform, repeats, space, speed, versions          # it uses the facets, so it can't be loaded before them
    computers = dict(db.execute("SELECT id, computer FROM roots").fetchall())
    listed, no_way_in = several.closed_here(db, phones=False), several.closed_here(db)
    clouds, on = {name: computers[id] for id, (name, _, _) in found.items() if id in listed}, {name: computers[id] for id, (name, _, _) in found.items()}
    versions.apply(out, clouds, on,
                   {r[0]: (r[1], r[2]) for r in db.execute("SELECT file_id, hash, whole FROM reads WHERE hash IS NOT NULL")})
    # Google gives no fingerprints, so a copy there is one by name and size at best.
    likely = {r[0] for r in db.execute("SELECT file_id FROM copies WHERE evidence = 'likely'")}
    for id in listed:
        likely.update(r[0] for r in db.execute("SELECT f.id FROM files f JOIN dirs d ON d.id = f.dir_id JOIN copies c ON c.file_id = f.id WHERE d.root_id = ?", (id,)))
    repeats.apply(out, db, likely, closed.Rules(db, work).folders(), no_way_in)
    known = {found[r[0]][0]: r[1] for r in db.execute("SELECT root_id, disk FROM disks") if r[0] in found} if several.has(db, "disks") else {}
    picks = {r[0]: tuple(r)[1:] for r in db.execute("SELECT f.id, p.answer, p.who, p.reason FROM picks p JOIN dirs d ON d.root_id = p.root_id AND d.path = p.folder JOIN files f ON f.dir_id = d.id AND f.name = p.name")} if several.has(db, "picks") else {}
    out.drives = space.drives(db, found)
    speed.apply(out, db, clouds, on, found)
    out.owned = power.total(db, found, out.drives, keeping.drives_of(out, clouds, on, known)[0])
    reform.apply(out, db)
    space.add_plans(db, out.drives)         # after these two, which are about drives that a person can put files on or format
    homes = {found[r[0]][0]: r[1] for r in db.execute("SELECT root_id, place FROM homes") if r[0] in found} if several.has(db, "homes") else {}
    offline.apply(out, db, work, {id: name for id, (name, _, _) in found.items()})
    return lambda: keeping.apply(out, clouds, on, known, likely, picks, out.drives, homes, {computers[id] for id in no_way_in - listed})


def _in_one_piece(out, db, roots):
    """What somebody has to know who would arrange the files anew: folders whose files only work together or were chosen together, files that aren't really here, and the day of each list."""
    from ..projects import Projects
    inside = Projects(db).inside
    tops = [(r["root_id"], r["path"]) for r in db.execute("SELECT id, parent_id, root_id, path FROM dirs") if r["id"] in inside and r["parent_id"] not in inside]
    tops += [(p["root"], p["folder"]) for c in out.aside.collections for p in c["places"]]
    where = out.facet("where")
    codes = {where.path(c): c for c in range(1, len(where.names))}
    found = (codes.get((roots[root], *(p for p in path.split("/") if p))) for root, path in tops)
    out.pieces = {c for c in found if c}
    out.pieces.update(beside.sites(out.names, out.codes["where"], where.parents, where.names))
    inside = bytearray(len(where.names))
    for v in range(1, len(where.names)):          # one that lies inside another is part of it
        if inside[where.parents[v]]:
            out.pieces.discard(v)
        inside[v] = inside[where.parents[v]] or v in out.pieces
    out.pieces = sorted(out.pieces)
    away = dict(db.execute("SELECT id, cloud FROM files WHERE cloud != 0"))
    out.away = {i for i, id in enumerate(out.ids) if id in away} if away else set()
    out.online = {i for i in out.away if away[out.ids[i]] == 1}
    out.listed = {roots[r[0]]: datetime.datetime.fromtimestamp(r[1]).strftime("%Y-%m-%d") for r in db.execute("SELECT id, finished FROM roots WHERE finished IS NOT NULL") if r[0] in roots}


def label_inventory(path, facets):
    """Labels every file of an inventory, except the '._name' files a Mac writes on some drives."""
    db = connect(path)
    try:
        from ..known import MADE_BY_PEOPLE as known_kinds
        found = several.shown_as(db)
        roots = {id: name for id, (name, _, _) in found.items()}
        last_year = datetime.date.today().year
        clocks = clock.of_roots(db)
        dates = copy_dates(db.execute("SELECT copy_group, root_id, name, folder, modified FROM inventory WHERE sidecar = 0 AND copy_group IS NOT NULL"), last_year, clocks)
        listed = lambda some: ", ".join("'%s'" % x for x in some)  # noqa: E731
        answer = "CASE WHEN answer = 'theirs' AND rule NOT IN ('copy', 'person', 'collected') AND (confidence < %s OR confidence < %s AND rule IN (%s)) AND kind IN (%s) THEN 'unsure' ELSE answer END AS answer" % (
            LITTLE, DOUBT, listed(DOUBTFUL), listed((*known_kinds, "ebook")))
        out = label(db.execute(f"SELECT {COLUMNS.replace('answer', answer)} FROM inventory WHERE sidecar = 0"), facets, last_year, roots, dates, clocks)
        out.beside = beside.leads([out.broken.get(i, name) for i, name in enumerate(out.names)], out.codes["where"])
        out.addresses = {name: path for name, path, _ in found.values()}
        out.computers = {name: computer for name, _, computer in found.values() if computer}
        out.coverage = covered.coverage(db)
        work = path if os.path.isdir(path) else os.path.dirname(path)
        known, camera = facts.load(work), taken.Taken(db, last_year)
        if known or camera.days:
            told = {r[0] for r in db.execute("SELECT s.file_id FROM sorted s JOIN reasons n ON n.id = s.reason_id WHERE n.rule = 'person'")}
            facts.apply(out, known, facets, told, camera)
        lay_out = _versions(out, db, found, work)
        aside.apply(out, db, roots, work)           # it may put more files on the maps
        lay_out()
        _in_one_piece(out, db, roots)
        return out
    finally:
        db.close()


def save(labelled, path):
    """Writes the labels to a SQLite file of their own: one row per file, one column per facet."""
    partial = f"{path}.partial"
    if os.path.exists(partial):
        os.remove(partial)
    db = sqlite3.connect(partial)
    ids = [f.id for f in labelled.facets]
    db.execute("CREATE TABLE facet (id TEXT PRIMARY KEY, name TEXT, asks TEXT)")
    db.execute("CREATE TABLE value (facet TEXT, code INTEGER, path TEXT, PRIMARY KEY (facet, code)) WITHOUT ROWID")
    columns = ", ".join(f'"{id}" INTEGER' for id in ids)
    db.execute(f"CREATE TABLE label (file_id INTEGER PRIMARY KEY, day INTEGER, {columns})")
    for f in labelled.facets:
        db.execute("INSERT INTO facet VALUES (?, ?, ?)", (f.id, f.name, f.asks))
        db.executemany("INSERT INTO value VALUES (?, ?, ?)", ((f.id, c, json.dumps(f.path(c), ensure_ascii=False)) for c in range(len(f.names))))
    marks = ", ".join("?" * (len(ids) + 2))
    days = (None if d == NO_DAY else d for d in labelled.day)
    db.executemany(f"INSERT INTO label VALUES ({marks})", zip(labelled.ids, days, *(labelled.codes[id] for id in ids)))
    db.commit()
    db.close()
    os.replace(partial, path)


# ---------- what the labels leave out ----------


def coverage(labelled, include_theirs=False):
    """For each of the person's own facets: files and bytes sorted, of the files that count."""
    out = []
    for id in labelled.own:
        codes = labelled.codes[id]
        files = done = 0
        size = size_done = 0.0
        for i, w in enumerate(labelled.whose):
            if w == 2 and not include_theirs:
                continue
            files += 1
            size += labelled.size[i]
            if codes[i]:
                done += 1
                size_done += labelled.size[i]
        out.append({"id": id, "files": files, "sorted": done, "bytes": size, "bytes_sorted": size_done})
    return out


def gaps(labelled, id, most=25, include_theirs=False):
    """
    The folders whose files a facet left unsorted, largest first, each as exact as is useful: a
    folder is named instead of the ones inside it when no single one of those holds most of it.
    """
    where = labelled.facet("where")
    places, codes = labelled.codes["where"], labelled.codes[id]
    files = array("q", bytes(8 * len(where.names)))
    size = array("d", bytes(8 * len(where.names)))
    for i, w in enumerate(labelled.whose):
        if codes[i] == 0 and (w != 2 or include_theirs):
            files[places[i]] += 1
            size[places[i]] += labelled.size[i]
    inside = {}
    for v in range(len(where.names) - 1, 0, -1):
        if files[v]:
            p = where.parents[v]
            files[p] += files[v]
            size[p] += size[v]
            inside.setdefault(p, []).append(v)
    out, todo = [], list(inside.get(0, ()))
    while todo and len(out) + len(todo) < most:
        todo.sort(key=lambda v: files[v])
        v = todo.pop()
        kids = inside.get(v, ())
        if kids and len(out) + len(todo) + len(kids) <= most:
            todo += kids
            if files[v] > sum(files[k] for k in kids):
                out.append((v, files[v] - sum(files[k] for k in kids), size[v] - sum(size[k] for k in kids)))
        else:
            out.append((v, files[v], size[v]))
    out += [(v, files[v], size[v]) for v in todo]
    out.sort(key=lambda x: -x[1])
    return [("/".join(where.path(v)), n, s) for v, n, s in out]

