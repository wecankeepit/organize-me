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

from .. import names
from ..aside import Aside, VAGUE
from ..facets.labels import NO_DAY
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
    today = {"name": "Where they are now", "says": "The folders as they are today, to compare with the others.", "path": [("where", 2)], "size": "size", "now": True}
    return [*maps, today]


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
        "coverage": labelled.coverage,
        "maps": [{**m, "path": [{"f": id, "d": d} for id, d in m["path"]]} for m in gallery(labelled)],
    }
    page = _read("page.html")
    parts = {
        "{{style}}": _read("page.css"),
        "{{about}}": json.dumps(about, ensure_ascii=False).replace("<", "\\u003c"),
        "{{blocks}}": "".join(blocks),
        "{{engine}}": _read("engine.js"),
        "{{aside}}": _read("aside.js"),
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
