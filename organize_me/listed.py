"""The plain list: how names, sizes and dates get here from anything that can list files.

A plain list is `files.jsonl` in a zip, one JSON object on each line. It says only what a folder says about its files. What the names mean, such as which
files are keys and stay closed, is worked out here, so that every source goes by the same rules. LISTS.md explains the format.

A list joins like that of another computer, also when it was made on this one. So no file on it is ever opened. Contents are read only in folders that the person
linked, which are listed by `run`; such a folder counts there and is left out of the plain list.
"""
import hashlib
import io
import json
import math
import time
import zipfile
from pathlib import Path

from . import cloud, covered, drives, inventory, media, naming, power, several, space
from .work import Refused

NAME = "files.jsonl"
FORMAT, VERSION = "organize-me list", 1
SOURCE = "list:"                                # how `joined.source` begins for the list of a computer
FOLDER = "organize-me lists"                    # in the user folder: where a program can put its lists
THIS = "this computer.json"                     # beside them: the number that tells this computer from others
WHY = {"other drive": drives.OTHER, "again": drives.AGAIN, "cloud": drives.CLOUD}
MANY = 5000
LONGEST = 1 << 20                               # characters in a line


def build(path, lines, check=lambda progress=None: None):
    """Makes an inventory of its own from the lines of a plain list. Returns (the first line, how many files)."""
    db = inventory.connect(path, write=True)
    try:
        return _build(db, lines, check)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as error:
        raise Refused("This list has a line that organize-me doesn't understand (%s: %s). Nothing was changed." % (type(error).__name__, error)) from None
    finally:
        db.close()


def _build(db, lines, check):
    lines = iter(lines)
    head = json.loads(next(lines, "") or "{}")
    if head.get("format") != FORMAT:
        raise Refused("This is not a list of organize-me.")
    if head.get("version") != VERSION:
        raise Refused("This list was made by a newer program. Get the newest organize-me and join it again.")
    computer = _text(head.get("computer")) or "A computer"
    made = _number(head.get("made")) or time.time()
    jumps = head.get("jumps")
    sources, folders, files, count, end = {}, {}, [], 0, None

    def save():
        db.executemany("INSERT OR IGNORE INTO files (dir_id, name, ext, kind, size, modified, created, secret, cloud, sidecar, hard_link) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", files)
        files.clear()
        check("Taking in the list of %s, %s files" % (computer, format(count, ",")))

    for line in lines:
        if not line.strip():
            continue
        x = json.loads(line)
        if "file" in x:
            up, name = folders[x["in"]], _name(x["file"])
            size = x.get("size")
            size = size if isinstance(size, int) and 0 <= size < 2 ** 63 else None
            kind = "link" if x.get("link") else "special" if x.get("special") else naming.kind_of(name)
            files.append((up[0], name, naming.extension(name), kind, size, _number(x.get("modified")), _number(x.get("created")), naming.secret_file(name, size),
                          int(bool(x.get("cloud"))), int(naming.is_sidecar(name)), _text(x.get("hard")) or None))
            count += 1
            if len(files) >= MANY:
                save()
        elif "dir" in x:
            source = sources[x["source"]]
            up = folders[x["in"]] if x["in"] else None
            name = _name(x["name"]) if up else source["label"]
            place = "%s/%s" % (up[1], name) if up and up[1] else name if up else ""
            parent = up and {"secret": up[3], "bundle_kind": up[4]}
            secret, bundle = inventory.folder_facts(name, source["path"].replace("\\", "/") + "/" + place, parent)
            state, why = x.get("state", "done"), _text(x.get("why")) or None
            if state not in ("done", "skipped", "failed"):
                raise ValueError("state %s" % state)
            new = db.execute("INSERT OR IGNORE INTO dirs (root_id, parent_id, name, path, depth, modified, state, why, secret, bundle_kind) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                             (source["root"], up and up[0], name, place, up[2] + 1 if up else 0, _number(x.get("modified")), state, WHY.get(why, why), secret, bundle))
            if new.rowcount:
                number = new.lastrowid
            else:                       # two folders whose names differ only in what can't be written
                number = db.execute("SELECT id FROM dirs WHERE parent_id = ? AND name = ?", (up[0], name)).fetchone()[0]
            bundle_id = up and up[5] or (number if bundle else None)
            if bundle_id:
                db.execute("UPDATE dirs SET bundle_id = ? WHERE id = ?", (bundle_id, number))
            folders[x["dir"]] = (number, place, up[2] + 1 if up else 0, secret, bundle, bundle_id)
        elif "failed" in x:             # said after the folder, once it could not be read
            db.execute("UPDATE dirs SET state = 'failed', why = ? WHERE id = ?", (_text(x.get("why")) or "It could not be read", folders[x["failed"]][0]))
        elif "source" in x:
            place = _text(x["path"])
            # The number goes by the place, so that a newer list takes the place of the older one, also when it holds other drives as well.
            root = int(hashlib.sha256((_text(x.get("id")) or place).encode()).hexdigest()[:13], 16)
            db.execute("INSERT INTO roots (id, path, label, computer, started, finished) VALUES (?, ?, ?, ?, ?, ?)", (root, place, _text(x.get("name")) or place, computer, made, made))
            sources[x["source"]] = {"root": root, "path": place.rstrip("/\\"), "label": _text(x.get("name")) or place, "disk": _text(x.get("disk")), "room": x.get("room"), "network": x.get("kind") == "network"}
        elif x.get("end"):
            end = x
            break
        else:
            raise ValueError("a line of an unknown kind")
    save()
    if not end or end.get("files") != count:
        raise Refused("This list is not whole. Make it again.")
    for s in sources.values():
        power.note(db, s["root"], head.get("machine"))
        if s["disk"]:
            db.execute("INSERT INTO disks VALUES (?, ?)", (s["root"], s["disk"]))
        if s["network"]:
            db.execute("INSERT INTO media VALUES (?, '', ?, ?)", (s["root"], media.NETWORK, media.SAID))
        if jumps:
            db.execute("INSERT INTO clocks VALUES (?, ?)", (s["root"], json.dumps([[int(at), int(ahead)] for at, ahead in jumps])))
        room = s["room"]
        if room and s["disk"] and int(room["total"]) > 0:
            block, kind = max(1, int(room.get("block") or 1)), _text(room.get("fs")).lower()
            db.execute("INSERT INTO room (root_id, pool, kind, total, free, block, listed, taken, measured) VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?)",
                       (s["root"], "%s, %s" % (s["disk"], _text(room.get("pool"))), kind, int(room["total"]), min(int(room["free"]), int(room["total"])), block, made))
            space.recount(db, s["root"])
    db.commit()
    return head, count


def take(job, path, computer=None):
    """Takes in a zip with a plain list. Returns (computer, files), or (computer, None) when a newer one of that computer is here already."""
    built = job.work / "plain-list.partial"
    open(built, "wb").close()
    try:
        with zipfile.ZipFile(path) as packed, packed.open(NAME) as raw:
            head, _ = build(built, _lines(io.TextIOWrapper(raw, "utf-8", errors="replace")), job.check)
        who = _text(head.get("id")) or _text(head.get("host")) or _text(head.get("computer"))
        if not who:
            raise Refused("This list doesn't say which computer it is of.")
        who = SOURCE + hashlib.sha256(who.encode()).hexdigest()[:16]
        newer = job.db.execute("SELECT r.computer FROM joined j JOIN roots r ON r.id = j.root_id WHERE j.source = ? AND r.finished > ?", (who, _number(head.get("made")) or 0)).fetchone()
        if newer:
            return newer[0], None
        own = job.db.execute("SELECT computer FROM roots WHERE id NOT IN (SELECT root_id FROM joined) ORDER BY id DESC").fetchone()
        if not computer and own and who == own_source():
            computer = own[0]                   # one computer, whose linked folders are here already
        found = several._take_in(job, built, None, computer, who)
        apart(job.db)
        for drive in head.get("also") or ():
            if drive == cloud.GOOGLE and not job.db.execute("SELECT 1 FROM joined j JOIN roots r ON r.id = j.root_id WHERE r.label = ? UNION SELECT 1 FROM places WHERE LOWER(place) = LOWER(?)", (drive, drive)).fetchone():
                covered.say(job.db, [drive], drive)
                job.say("The person also wants %s on the maps, and its list is not here yet. docs/steps.md says how to get it." % drive)
        return found
    finally:
        open(built, "wb").close()               # emptied and not deleted, because some shared folders refuse that


def _lines(file):
    while True:
        line = file.readline(LONGEST)
        if not line:
            return
        if len(line) >= LONGEST:
            raise Refused("This is not a list of organize-me.")
        yield line


def lists_in(folder):
    """The lists in a folder, such as "organize-me lists"."""
    return sorted(str(p) for p in Path(folder).glob("list-of-*.zip"))


# ---------- this computer's plain list beside its linked folders ----------


def own_source(home=None):
    """How the plain list of this computer is named among the joined ones, or None when none was made here."""
    try:
        said = json.loads((Path(home or Path.home()) / FOLDER / THIS).read_text("utf-8"))["id"]
        return SOURCE + hashlib.sha256(said.encode()).hexdigest()[:16]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def apart(db, home=None):
    """
    A folder that is linked and also lies on a drive in this computer's plain list would count twice, as its own copy. The linked one stays, because its files can be opened.
    Returns how many files left the plain list.
    """
    from . import scan
    who = own_source(home)
    lists = db.execute("SELECT root_id, path FROM joined WHERE source = ?", (who,)).fetchall() if who else ()
    gone = 0
    if lists:       # one computer has one name on the maps
        name = db.execute("SELECT computer FROM roots WHERE id = ?", (lists[0][0],)).fetchone()[0]
        db.execute("UPDATE roots SET computer = ? WHERE computer = ? AND id NOT IN (SELECT root_id FROM joined)", (name, scan.this_computer()))
    for root, top in lists:
        for own in scan.own_roots(db):
            names = scan.way_down(top, own["path"])
            if names is None:
                names = [] if scan.way_down(own["path"], top) is not None else None       # the linked folder holds the whole drive
            if names is None:
                continue
            at = db.execute("SELECT id, path, state, why FROM dirs WHERE root_id = ? AND parent_id IS NULL", (root,)).fetchone()
            for name in names:
                at = at and next((d for d in db.execute("SELECT id, name, path, state, why FROM dirs WHERE parent_id = ?", (at["id"],)) if scan.fold(d["name"]) == scan.fold(name)), None)
            if not at or at["why"] == drives.OWN:
                continue
            below = "WITH RECURSIVE below(id) AS (SELECT %d UNION ALL SELECT d.id FROM dirs d JOIN below b ON d.parent_id = b.id) " % at["id"]
            for table in several.ABOUT_FILES:
                db.execute(below + "DELETE FROM %s WHERE file_id IN (SELECT id FROM files WHERE dir_id IN (SELECT id FROM below))" % table)
            gone += db.execute(below + "DELETE FROM files WHERE dir_id IN (SELECT id FROM below)").rowcount
            db.execute(below + "DELETE FROM dirs WHERE id IN (SELECT id FROM below) AND id != %d" % at["id"])
            db.execute("UPDATE dirs SET state = 'skipped', why = ? WHERE id = ?", (drives.OWN, at["id"]))
            space.recount(db, root)
    db.commit()
    return gone


# ---------- what a line may hold ----------


def _text(x):
    if x is None:
        return ""
    if not isinstance(x, str):
        raise TypeError("text expected")
    return inventory.text_of(x)[0]


def _name(x):
    """A name can't hold what parts the names in a path."""
    name = _text(x).replace("/", "_").replace("\x00", "_")
    if not name:
        raise ValueError("a name is missing")
    return name


def _number(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None
