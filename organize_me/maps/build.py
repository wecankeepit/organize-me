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

from ..facets.labels import NO_DAY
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


def _named(labelled, path):
    names = [labelled.facet(id).name for id, _ in path]
    return names[0] + "".join(f", then {n[0].lower() + n[1:]}" for n in names[1:])


def gallery(labelled):
    """The maps to show: the ones Claude named or, when there are none, the best the program found."""
    maps = labelled.maps or [{"name": _named(labelled, s["path"]), "says": "", "path": s["path"], "size": "size"} for s in suggest(labelled, 6)]
    today = {"name": "Where they are now", "says": "The folders as they are today, to compare with the others.", "path": [("where", 2)], "size": "size", "now": True}
    return [*maps, today]


def build(labelled, title="Your files, many ways", note=""):
    """The whole page as text. `note` is a line under the title, such as "Invented files"."""
    blocks, facets = [], []
    for f in labelled.facets:
        codes, kind = _smallest(labelled.codes[f.id], len(f.names))
        blocks.append(_block(f"code-{f.id}", codes))
        blocks.append(_block(f"values-{f.id}", json.dumps({"names": f.names, "parents": f.parents}, ensure_ascii=False, separators=(",", ":")).encode()))
        facets.append({"id": f.id, "name": f.name, "asks": f.asks, "array": kind, "own": f.id in labelled.own})
    copies = array("H", (min(c, 65535) for c in labelled.copies))
    for id, column in (("size", labelled.size), ("day", labelled.day), ("whose", labelled.whose), ("bundled", labelled.bundled), ("copies", copies), ("sets", labelled.sets), ("rank", labelled.rank)):
        blocks.append(_block(id, column))
    blocks.append(_block("names", "\n".join(labelled.names).encode("utf-8", "replace")))
    about = {
        "files": len(labelled),
        "title": title,
        "note": note,
        "noDay": NO_DAY,
        "facets": facets,
        "addresses": labelled.addresses,
        "maps": [{**m, "path": [{"f": id, "d": d} for id, d in m["path"]]} for m in gallery(labelled)],
    }
    page = _read("page.html")
    parts = {
        "{{style}}": _read("page.css"),
        "{{about}}": json.dumps(about, ensure_ascii=False).replace("<", "\\u003c"),
        "{{blocks}}": "".join(blocks),
        "{{engine}}": _read("engine.js"),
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
