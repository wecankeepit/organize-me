"""
Writes the map: one HTML file that holds the page, its program and every file's labels, so that it
opens with a double-click, needs no server and sends nothing anywhere.
"""

import base64
import datetime
import gzip
import json
import os
import sys
from array import array

from .. import names, reform, repeats, speed
from ..aside import Aside, VAGUE
from ..facets.labels import NO_DAY, WHOSE_NAMES
from ..facets.words import KIND_NAMES
from ..reader import count_known
from . import depths
from .suggest import dates, suggest

HERE = os.path.dirname(os.path.abspath(__file__))


def _read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()


def _smallest(codes, count):
    """The codes in the narrowest kind of number that holds them, and the name JavaScript gives it."""
    if count <= 1 << 8:
        return array("B", codes), "Uint8Array"
    if count <= 1 << 16:
        return array("H", codes), "Uint16Array"
    return array("I", codes), "Uint32Array"


def _packed(data):
    if isinstance(data, array):
        if sys.byteorder == "big":
            data = array(data.typecode, data)
            data.byteswap()
        data = data.tobytes()
    return base64.b64encode(gzip.compress(data, 6, mtime=0)).decode("ascii")


def _block(id, data):
    return f'<script type="application/octet-stream" id="{id}">{_packed(data)}</script>\n'


def _lines(texts):
    return "\n".join(texts).encode("utf-8", "replace")


# The parts of the gallery: the maps that answer what everybody asks of their files, whatever these are about; the ways to arrange them that were imagined for this person; and
# what else can be said about copies.
EVERYONE, WAYS, COPIES = "everyone", "ways", "copies"


def _fair(labelled, path):
    """Bytes for a box's size, or the number of files where a few large ones, such as videos, would fill the map."""
    f, depth = labelled.facet(path[0][0]), path[0][1]
    size = {}
    for i, code in enumerate(labelled.codes[f.id]):
        if labelled.whose[i] != 2 and not labelled.rank[i]:
            size[f.path(code)[:depth] if code else ()] = size.get(f.path(code)[:depth] if code else (), 0) + labelled.size[i]
    return "files" if size and max(size.values()) > 0.6 * sum(size.values()) else "size"


def gallery(labelled):
    """
    The maps to show, each with a title, a motto and a description. telling.js draws the pictures, and writes the words for a path that nobody named. First those that are the
    same for everyone, then the ways that Claude named or, when there are none, the best that the program found, then more about copies.
    """
    there = {f.id for f in labelled.facets}
    ways = [{**{k: v for k, v in m.items() if k != "only"}, **({"in": [{"f": m["only"], "d": 1, "not": [0]}]} if m.get("only") else {})} for m in labelled.maps if not m.get("inside") and all(id in there for id, _ in m["path"])]
    ways = ways or [{"name": "", "motto": "", "says": "", "path": s["path"], "size": _fair(labelled, s["path"])} for s in suggest(labelled, 6)]
    everyone = [{"name": "Where they are now", "motto": "Nothing has moved. This is today, seen from above.", "says": "Every file in the folder it is in today, on every drive. The large boxes are what takes up the room.",
                 "path": [("where", 2)], "size": "size", "now": True}]
    finished, copies = _from_places(labelled, there, {id for m in ways for id, _ in m["path"]})
    if labelled.keeping:
        everyone.append({"name": "Originals, backup, selection", "motto": "After a fire or a theft, what would be left?",
                         "says": "Every file of yours in two places, and your best work once more in a small selection. Copies that don't exist yet are gray.", "path": [("where", 1)], "size": "size", "keeping": True})
    if labelled.speed:
        everyone.append({"name": "Fast, middle and slow storage", "motto": "Is what you use most within the fastest reach?",
                         "says": "Each file is in the speed of storage it probably needs, from the drive beside the processor to spinning disks. Its color says whether it is there today.",
                         "path": [(speed.PACE, 2), (speed.NOW, 2)], "size": "size"})
    better = reform.future(labelled)
    if better["drives"]:
        everyone.append({"name": "Drives in a better format", "motto": "How much room do your drives’ formats cost you?",
                         "says": "Drives that would gain from another format, with the same files on them. Dashed is the room won. Formatting erases a drive, so copy and check its files first.",
                         "path": [("where", 2)], "size": "size", "reformat": True, "future": better})
    return [{**m, "part": part} for part, some in ((EVERYONE, everyone), (WAYS, ways + finished), (COPIES, copies)) for m in some]


def _from_places(labelled, there, used):
    """The map of finished work, and those about copies, for every person who has versions of something or copies in more than one place, unless Claude made one of its own."""
    ways, out = [], []
    if {"role", "work"} <= there and "role" not in used:
        none = lambda f: [0, *(c["codes"][f] for c in labelled.aside.collections if f in c["codes"])] if labelled.aside else [0]  # noqa: E731
        middle = _middle(labelled)
        ways.append({"name": "Finished and in progress", "motto": "What is done, and the drafts it took to get there.", "says": "Final versions apart from the drafts behind them. Files without other versions are left out.",
                     "path": [("role", 1), *middle, ("work", 1)], "size": "files", "in": [{"f": "work", "d": 1, "not": none("work")}]})
    if repeats.TIMES in there and repeats.TIMES not in used:
        out.append({"name": "Number of copies", "motto": "The same thing, over and over.", "says": "How many times the same content is here, whatever the files are called. Every copy takes its room. The colors say how sure it is.",
                    "path": [(repeats.TIMES, 2), ("kind", 1)], "size": "size", "times": True})
    if "kept" in there and "kept" not in used:
        out.append({"name": "Where copies are kept", "motto": "In one place, or in several?", "says": "Which files are in one of the listed places only, and which are in more than one.", "path": [("kept", 1), ("kind", 1)], "size": "size"})
    if {"role", "work"} <= there and "role" not in used:
        role = labelled.facet("role")
        kept = {c for c in range(1, len(role.names)) if role.names[c] in ("Only in a backup", "In an archive")}
        if kept & set(labelled.codes["role"]):
            out.append({"name": "Only in a backup or an archive", "motto": "Look here before you clear out an old drive.", "says": "Files that have no copy or other version anywhere else on these maps.",
                        "path": [("role", 1), ("when", 1), ("kind", 1)], "size": "files", "in": [{"f": "role", "d": 1, "not": sorted({*none("role"), *range(len(role.names))} - kept)}]})
    return ways, out


MANY = 40           # boxes side by side that still show their names


def _middle(labelled):
    """
    What stands between the roles and the works, because a person can have thousands of works: a subject that sorts most of them into a fair number of boxes,
    or the year. Groups that are still too large are divided again, by the next best subject and then by year.
    """
    shut = {c["codes"]["work"] for c in labelled.aside.collections if "work" in c["codes"]} if labelled.aside else set()
    rows, found = [i for i, c in enumerate(labelled.codes["work"]) if c and c not in shut], []
    for id in labelled.own:
        if id in ("role", "work", "kept"):
            continue
        f, codes, counts = labelled.facet(id), labelled.codes[id], {}
        for i in rows:
            v = codes[i]
            while v and f.parents[v]:
                v = f.parents[v]
            counts[v] = counts.get(v, 0) + 1
        share = 1 - counts.pop(0, 0) / max(1, len(rows))
        if len(counts) >= 4:
            found.append((share, id, len(counts) <= MANY and max(counts.values()) <= len(rows) / 2))
    found.sort(key=lambda x: -x[0])
    first = next((id for share, id, fair in found if fair and share >= 0.6), None)
    if not first:
        return [("when", dates(labelled))]
    second = next((id for share, id, _ in found if id != first and share >= 0.4), None)
    return [(first, 1), *([(second, 1, MANY)] if second else []), ("when", 1, MANY)]


def counted(labelled, given):
    """Lines on how much is known about the files the person keeps, copies counted once and without the parts of apps."""
    kept = [i for i in range(len(labelled)) if labelled.whose[i] != 2 and not labelled.rank[i] and not labelled.bundled[i]]
    named = sum(1 for i in kept if any(g[i] for g in given.values()))
    return ["What is known about the %s files you keep, copies counted once" % format(len(kept), ","), *(line.strip() for line in count_known(labelled.facts[i] or {} for i in kept)(len(kept))),
            "%s have a suggested name." % format(named, ",")]


def _depths(labelled):
    """What the page says about folders at any depth: those whose inside could be arranged differently, and how far each has come."""
    got = depths.find(labelled)
    read = depths.next_to_read(labelled, got)
    for x in got["found"]:
        x["path"] = [{"f": f, "d": d} for f, d in x["path"]]
    where = labelled.facet("where")
    return {**got, "subjects": [id for id in labelled.own if id not in depths.NOT_SUBJECTS], "next": [{"folder": "/".join(where.path(x["v"])), "v": x["v"], "only": x["only"]} for x in read]}


def build(labelled, title="Your files, many ways", note="", invented=False):
    """The whole page as text. `note` is a line under the title. `invented` puts a banner on top, so that nobody takes an example for their own files."""
    blocks, facets = [], []
    aside = labelled.aside or Aside(len(labelled))
    for f in labelled.facets:
        codes, kind = _smallest(labelled.codes[f.id], len(f.names))
        blocks.append(_block(f"code-{f.id}", codes))
        blocks.append(_block(f"values-{f.id}", json.dumps({"names": f.names, "parents": f.parents}, ensure_ascii=False, separators=(",", ":")).encode()))
        facets.append({"id": f.id, "name": f.name, "asks": f.asks, "array": kind, "own": f.id in labelled.own,
                       "collected": [c["codes"][f.id] for c in aside.collections if f.id in c["codes"]]})
    copies = array("H", (min(c, 65535) for c in labelled.copies))
    for id, column in (("size", labelled.size), ("day", labelled.day), ("whose", labelled.whose), ("bundled", labelled.bundled), ("copies", copies), ("sets", labelled.sets), ("rank", labelled.rank), ("part", aside.part), ("shut", aside.shut)):
        blocks.append(_block(id, column))
    blocks.append(_block("names", "\n".join(labelled.names).encode("utf-8", "replace")))
    blocks.append(_block("beside", labelled.beside or array("i", bytes(4 * len(labelled)))))
    if labelled.why:
        blocks.append(_block("why", labelled.why))
    # For the description of a chosen map: 1 for what no list may name, such as keys and saved logins, 4 more if that is an email, and 2 for a file that is only in the cloud.
    # Mail is the person's own: only an email that is closed for another reason than being mail, such as passwords in its name, is left out.
    email = {c for c, name in enumerate(labelled.facet("kind").names) if name == KIND_NAMES["email"]}
    email |= {c for c, up in enumerate(labelled.facet("kind").parents) if up in email}
    blocks.append(_block("care", array("B", ((5 if kind in email else 1) if labelled.secret[i] and not (kind in email and i in labelled.mail) else 2 if i in labelled.online else 0 for i, kind in enumerate(labelled.codes["kind"])))))
    # Why a file is suggested for no cloud, or 0: offline.py. The person's own words about folders are apart, because the page can change them.
    blocks.append(_block("private", array("B", labelled.private or bytes(len(labelled)))))
    keeping = None
    if labelled.keeping:
        k = labelled.keeping
        spots, kind = _smallest(k["spots"], len(k["names"]))
        for id, column in (("kept-files", k["files"]), ("kept-spots", spots), ("kept-states", k["states"]), ("kept-tree", json.dumps({"names": k["names"], "parents": k["parents"]}, ensure_ascii=False, separators=(",", ":")).encode())):
            blocks.append(_block(id, column))
        keeping = {"array": kind} | {x: k[x] for x in ("sections", "added", "addedDisk", "home", "drives", "clouds", "on", "homes", "second", "offline", "target", "without", "waiting", "spare", "full", "rooms", "unsure", "picks")} | {"whys": list(k["whys"].items()), "words": [list(w) for w in labelled.cloud_words], "seen": labelled.cloud_seen}
    systems, known = [], []
    if labelled.facts:
        # What the page says about one file, and its name in each system. One line for each file, empty where nothing is known.
        blocks.append(_block("facts", _lines(json.dumps(f, ensure_ascii=False, separators=(",", ":")) if f else "" for f in labelled.facts)))
        given = names.suggest(labelled)
        known = counted(labelled, given)
        systems = [{"id": id, "name": name, "says": says} for id, name, says in names.SYSTEMS]
        # The names of one file stand side by side, because they are nearly the same words and so take little room together.
        blocks.append(_block("named", _lines("\t".join(n or "" for n in some) for some in zip(*(given[s["id"]] for s in systems)))))
    about = {
        "systems": systems,
        "why": labelled.why_texts,
        "files": len(labelled),
        "title": title,
        "note": note,
        "invented": invented,
        "known": known,
        "noDay": NO_DAY,
        "facets": facets,
        "aside": {k: getattr(aside, k) for k in ("parts", "groups", "doubtful", "marks", "roots", "inventory", "compared")} | {
            "vague": sorted(VAGUE), "collections": [{k: c[k] for k in ("name", "files", "places")} for c in aside.collections]},
        "addresses": labelled.addresses,
        "made": datetime.date.today().isoformat(),
        "listed": labelled.listed,
        "pieces": labelled.pieces,
        "broken": list(labelled.broken.items()),
        "computers": labelled.computers,
        "keeping": keeping,
        "drives": [{k: v for k, v in d.items() if k not in ("pool", "ids", "kind")} for d in labelled.drives],
        "speed": labelled.speed,
        "copies": repeats.SAYS,
        "downloadable": WHOSE_NAMES[2],
        "coverage": labelled.coverage,
        "depths": _depths(labelled),
        "owned": labelled.owned,
        "maps": [{**m, "path": [{"f": s[0], "d": s[1]} | ({"over": s[2]} if len(s) > 2 else {}) for s in m["path"]]} for m in gallery(labelled)],
    }
    page = _read("page.html")
    parts = {
        "{{style}}": _read("page.css"),
        "{{about}}": json.dumps(about, ensure_ascii=False).replace("<", "\\u003c"),
        "{{blocks}}": "".join(blocks),
        "{{engine}}": _read("engine.js"),
        "{{aside}}": _read("aside.js"),
        "{{space}}": _read("space.js"),
        "{{speed}}": _read("speed.js"),
        "{{works}}": _read("works.js"),
        "{{telling}}": _read("telling.js"),
        "{{keeping}}": _read("keeping.js"),
        "{{depths}}": _read("depths.js"),
        "{{handover}}": _read("handover.js"),
        "{{page}}": _read("page.js"),
    }
    out = []
    while page:
        found = min(((page.find(k), k) for k in parts if k in page), default=None)
        if not found:
            out.append(page)
            break
        out += [page[: found[0]], parts[found[1]]]
        page = page[found[0] + len(found[1]) :]
    return "".join(out)


def write(labelled, path, **options):
    partial = f"{path}.partial"
    with open(partial, "w", encoding="utf-8", newline="\n") as f:
        f.write(build(labelled, **options))
    os.replace(partial, path)
