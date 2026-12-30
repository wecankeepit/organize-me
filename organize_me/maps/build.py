"""
Writes the map: one HTML file that holds the page, its program and every file's labels, so that it
opens with a double-click, needs no server and sends nothing anywhere.
"""

import base64
import gzip
import json
import os
import sys
from array import array

from .. import names, repeats
from ..aside import Aside, VAGUE
from ..facets.labels import NO_DAY, WHOSE_NAMES
from ..reader import count_known
from .suggest import suggest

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


def _named(labelled, path):
    names = [labelled.facet(id).name for id, _ in path]
    return names[0] + "".join(f", then {n[0].lower() + n[1:]}" for n in names[1:])


def gallery(labelled):
    """The maps to show: the ones Claude named or, when there are none, the best the program found."""
    there = {f.id for f in labelled.facets}
    maps = [m for m in labelled.maps if all(id in there for id, _ in m["path"])] or [{"name": _named(labelled, s["path"]), "says": "", "path": s["path"], "size": "size"} for s in suggest(labelled, 6)]
    # Everyone gets these two, whatever their files are: how things are, and how they would be with nothing kept only once.
    today = {"name": "Where they are now", "says": "Every file in the folder it is in today.", "path": [("where", 2)], "size": "size", "now": True}
    keeping = {"name": "Originals, backup and curated selection", "says": "Every file that you couldn't download again on two drives, and your best work once more. Copies that don't exist yet are gray.", "path": [("where", 1)], "size": "size", "keeping": True}
    return [today, *([keeping] if labelled.keeping else []), *maps, *_from_places(labelled, there, {id for m in maps for id, _ in m["path"]})]


def _from_places(labelled, there, used):
    """Two maps that every person gets who has versions of something, or copies in more than one place, unless Claude made one of its own."""
    out = []
    if {"role", "work"} <= there and "role" not in used:
        none = lambda f: [0, *(c["codes"][f] for c in labelled.aside.collections if f in c["codes"])] if labelled.aside else [0]  # noqa: E731
        middle = _middle(labelled)
        out.append({"name": "Finished and in progress", "says": "Final versions and the drafts behind them. Files without other versions are left out.",
                    "path": [("role", 1), *middle, ("work", 1)], "size": "files", "in": [{"f": "work", "d": 1, "not": none("work")}]})
        role = labelled.facet("role")
        kept = {c for c in range(1, len(role.names)) if role.names[c] in ("Only in a backup", "In an archive")}
        if kept & set(labelled.codes["role"]):
            out.append({"name": "Only in a backup or an archive", "says": "Files that have no copy or other version anywhere else on these maps.",
                        "path": [("role", 1), ("when", 1), ("kind", 1)], "size": "files", "in": [{"f": "role", "d": 1, "not": sorted({*none("role"), *range(len(role.names))} - kept)}]})
    if repeats.TIMES in there and repeats.TIMES not in used:
        out.append({"name": "Number of copies", "says": "How many times the same content is here, whatever the files are called. Every copy is counted and takes its room. The colors say how sure it is.",
                    "path": [(repeats.TIMES, 2), ("kind", 1)], "size": "size", "times": True})
    if "kept" in there and "kept" not in used:
        out.append({"name": "Where copies are kept", "says": "Which files are in one of the listed places only, and which are in several.", "path": [("kept", 1), ("kind", 1)], "size": "size"})
    return out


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
        return [("when", 1)]
    second = next((id for share, id, _ in found if id != first and share >= 0.4), None)
    return [(first, 1), *([(second, 1, MANY)] if second else []), ("when", 1, MANY)]


def counted(labelled, given):
    """Lines on how much is known about the files the person keeps, copies counted once and without the parts of apps."""
    kept = [i for i in range(len(labelled)) if labelled.whose[i] != 2 and not labelled.rank[i] and not labelled.bundled[i]]
    named = sum(1 for i in kept if any(g[i] for g in given.values()))
    return ["What is known about the %s files you keep, copies counted once" % format(len(kept), ","), *(line.strip() for line in count_known(labelled.facts[i] or {} for i in kept)(len(kept))),
            "%s have a suggested name." % format(named, ",")]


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
    if labelled.why:
        blocks.append(_block("why", labelled.why))
    keeping = None
    if labelled.keeping:
        k = labelled.keeping
        spots, kind = _smallest(k["spots"], len(k["names"]))
        for id, column in (("kept-files", k["files"]), ("kept-spots", spots), ("kept-states", k["states"]), ("kept-safe", k["safe"]), ("kept-tree", json.dumps({"names": k["names"], "parents": k["parents"]}, ensure_ascii=False, separators=(",", ":")).encode())):
            blocks.append(_block(id, column))
        keeping = {"array": kind} | {x: k[x] for x in ("sections", "added", "home", "drives", "clouds", "second", "waiting", "spare", "full", "rooms", "unsure", "picks")} | {"whys": list(k["whys"].items())}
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
        "computers": labelled.computers,
        "keeping": keeping,
        "drives": [{k: v for k, v in d.items() if k != "pool"} for d in labelled.drives],
        "copies": repeats.SAYS,
        "downloadable": WHOSE_NAMES[2],
        "coverage": labelled.coverage,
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
        "{{works}}": _read("works.js"),
        "{{keeping}}": _read("keeping.js"),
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
