"""One map from several computers. Each lists its own files; `pack` puts its list into one file, and `join` takes that file in on another one.

A list holds names, sizes, dates, answers and what was learned, never a file's contents. Files of a joined list can't be opened here, so they are
marked `cloud = 2` and every step that opens files passes them by. Joining a newer list of the same computer takes the place of the older one,
and files that are still there keep their numbers.
"""
import hashlib
import os
import re
import sqlite3
import time
import zipfile
from pathlib import Path

from . import clock, closed, disks, inventory, marks, media, power, space
from .facets.facts import FILE_NAME as READINGS
from .work import Refused, folder_size

ELSEWHERE = 2
CLOUD = "cloud:"                # how `joined.source` begins for the list of a cloud drive, which belongs to no computer
PHONE = "phone:"                # and for that of a phone, which any computer can list
ABOUT_FILES = ("sorted", "copies", "reads", "looked", "proofs", "brought", "taken")
PIECE = 1 << 20


def pack(job):
    """Writes this computer's own list into one file, small enough to carry, with the lists of cloud drives and phones that are here. Returns its path."""
    own = job.db.execute("SELECT * FROM roots WHERE id NOT IN (SELECT root_id FROM joined)").fetchall()
    drives = job.db.execute("SELECT r.* FROM roots r JOIN joined j ON j.root_id = r.id WHERE j.source LIKE ? OR j.source LIKE ? ORDER BY r.id", (CLOUD + "%", PHONE + "%")).fetchall()
    if not own and not drives:
        raise Refused("There is no list of this computer's own files, a cloud drive or a phone here yet. Use `run` first.")
    left = [r["path"] for r in own if not r["finished"]]
    if left:
        raise Refused("Not everything has been listed yet: %s. Run `run` again first, so that no files are missing from the maps." % ", ".join(left))
    clock.keep(job.db)
    disks.keep(job.db)
    space.keep(job.db)
    power.keep(job.db)
    media.keep(job.db)
    name = "list-of-%s.zip" % (re.sub(r"[^\w-]+", "-", (own or drives)[0]["computer"]).strip("-") or "computer")
    job.db.commit()
    job.uses_drive = False
    with zipfile.ZipFile(job.work / name, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as out:
        for part in (inventory.FILE_NAME, READINGS):
            path = job.work / (part if part == inventory.FILE_NAME else "facts.partial")
            if part == READINGS and not _facts_alone(job.work / READINGS, path):
                continue
            with open(path, "rb") as source, out.open(part, "w", force_zip64=True) as target:
                while True:
                    job.check("Packing the list")
                    piece = source.read(PIECE)
                    if not piece:
                        break
                    target.write(piece)
    return job.work / name


def _facts_alone(readings, path):
    """What was learned about each file, without the texts that were read. False when nothing was."""
    if not readings.exists():
        return False
    source = sqlite3.connect(readings.resolve().as_uri() + "?mode=ro", uri=True, timeout=60)
    try:
        known = source.execute("SELECT file_id, facts FROM known").fetchall()
    except sqlite3.OperationalError:
        known = []
    finally:
        source.close()
    if known:
        open(path, "wb").close()
        target = sqlite3.connect(str(path))
        target.execute("PRAGMA journal_mode = MEMORY")
        target.execute("CREATE TABLE known (file_id INTEGER PRIMARY KEY, facts TEXT)")
        target.executemany("INSERT INTO known VALUES (?, ?)", known)
        target.commit()
        target.close()
    return bool(known)


def join(job, path, computer=None):
    """Takes in a packed list, or the inventory of another work folder. Returns (computer, files)."""
    path = Path(path)
    from . import listed
    if path.is_dir():
        path = path / inventory.FILE_NAME
    if not path.is_file():
        raise Refused("There is no list at %s." % path)
    job.uses_drive = False
    facts = path.parent / READINGS
    unpacked = []
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as packed:
                names = {i.filename: i for i in packed.infolist()}
                if listed.NAME in names:        # from a program or another source that only lists
                    if folder_size(job.work) + 2 * names[listed.NAME].file_size > job.limit * 0.95:
                        raise Refused("With this list the work folder could pass its limit of %s GB. Allow more with --max-gb." % job.settings["max_gb"])
                    return listed.take(job, path, computer)
                if inventory.FILE_NAME not in names:
                    raise Refused("%s is not a list that `pack` made." % path)
                wanted = [names[n] for n in (inventory.FILE_NAME, READINGS) if n in names]
                if folder_size(job.work) + 2 * sum(i.file_size for i in wanted) > job.limit * 0.95:
                    raise Refused("With this list the work folder would pass its limit of %s GB. Allow more with --max-gb." % job.settings["max_gb"])
                for at, info in enumerate(wanted):
                    to = job.work / ("joining-%d.partial" % at)
                    unpacked.append(to)
                    with packed.open(info) as source, open(to, "wb") as target:
                        while True:
                            job.check("Unpacking the list")
                            piece = source.read(PIECE)
                            if not piece:
                                break
                            target.write(piece)
            path, facts = unpacked[0], unpacked[1] if len(unpacked) > 1 else None
        try:
            return _take_in(job, path, facts if facts and facts.exists() else None, computer)
        except sqlite3.DatabaseError as error:
            job.db.rollback()
            raise Refused("This list can't be read: %s. Nothing was changed." % error)
    finally:
        for old in unpacked:
            open(old, "wb").close()         # emptied and not deleted, because some shared folders refuse that


def _take_in(job, path, facts, computer, who=None):
    """`who` names the source, when it is not the computer that made the list."""
    db = job.db
    source = inventory.connect(path)
    try:
        away = {r["root_id"]: r for r in source.execute("SELECT * FROM joined")} if has(source, "joined") else {}
        roots = [dict(r) for r in source.execute("SELECT * FROM roots ORDER BY id") if r["id"] not in away]
        # A cloud drive or a phone has one list, whichever computer it was made on.
        drives = [dict(r, path=away[r["id"]]["path"], at=away[r["id"]]["source_root"], who=away[r["id"]]["source"])
                  for r in source.execute("SELECT * FROM roots ORDER BY id") if r["id"] in away and away[r["id"]]["source"].startswith((CLOUD, PHONE))]
        who = who or (hashlib.sha256(("%r %s" % (roots[0]["started"], roots[0]["path"])).encode()).hexdigest()[:16] if roots else "")
        tables = {t for t in ("proofs", "marks", "places", "clocks", "taken", "disks", "room", "machines", "plans", "media", "picks") if has(source, t)}
        mine = db.execute("SELECT 1 FROM roots").fetchone()
        if not roots + drives or mine and marks.identity(db) == marks.identity(source):
            raise Refused("That is the list of this work folder itself." if roots + drives else "That list is empty.")
    finally:
        source.close()
    db.commit()
    db.execute("ATTACH DATABASE ? AS other", (str(path),))
    if facts:
        db.execute("ATTACH DATABASE ? AS learned", (str(facts),))
    try:
        db.execute("BEGIN")
        closed.listing(db)
        names, files = [], 0
        if roots:
            name = computer or _free_name(db, roots[0]["computer"], who)
            files = sum(_one(job, r, who, name, tables, bool(facts)) for r in roots)
            names.append(name)
            db.execute("DELETE FROM main.places WHERE source = ?", (who,))
        for r in drives:
            here = db.execute("SELECT r.finished FROM main.joined j JOIN main.roots r ON r.id = j.root_id WHERE j.source = ? AND j.source_root = ?", (r["who"], r["at"])).fetchone()
            if here and here[0] and here[0] >= (r["finished"] or 0):
                continue                # the list that is here is as new, or newer
            name_of_drive = _free_name(db, r["computer"], r["who"])
            files += _one(job, r, r["who"], name_of_drive, tables, bool(facts))
            names.append(name_of_drive)
        if roots and "places" in tables:      # what the person said there about folders that aren't linked
            db.execute("INSERT OR IGNORE INTO main.places SELECT CASE computer WHEN ? THEN ? ELSE computer END, place, state, ? FROM other.places WHERE source = ''", (roots[0]["computer"], name, who))
        db.commit()
        return " and ".join(names) or "nothing, because the lists here are as new", files
    except BaseException:
        db.rollback()
        raise
    finally:
        db.execute("DETACH DATABASE other")
        if facts:
            db.execute("DETACH DATABASE learned")


def closed_here(db, phones=True):
    """The numbers of the roots whose files no computer of the person's can open: those of cloud drives, and of phones."""
    return {r[0] for r in db.execute("SELECT root_id FROM joined WHERE source LIKE ? OR source LIKE ?", (CLOUD + "%", (PHONE if phones else CLOUD) + "%"))} if has(db, "joined") else set()


def has(db, table):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone())


def _free_name(db, name, who):
    """Two computers can have one name, and each needs its own on the maps."""
    taken = {r[0] for r in db.execute("SELECT computer FROM roots WHERE id NOT IN (SELECT root_id FROM joined WHERE source = ?)", (who,))}
    before = db.execute("SELECT r.computer FROM joined j JOIN roots r ON r.id = j.root_id WHERE j.source = ?", (who,)).fetchone()
    if before:
        return before[0]
    number, free = 2, name
    while free in taken:
        free, number = "%s %d" % (name, number), number + 1
    return free


def _one(job, r, who, computer, tables, facts):
    """Takes in one listed folder. Everything happens in one step, so a stop leaves the older list as it was."""
    db = job.db
    at = r.get("at", r["id"])
    known = db.execute("SELECT root_id FROM joined WHERE source = ? AND source_root = ?", (who, at)).fetchone()
    # Two Macs both have a folder "/", so the name of the computer goes before it. joined.path has the plain one.
    path = "%s: %s" % (computer, r["path"])
    if known:
        root = known[0]
        db.execute("UPDATE roots SET path = ?, label = ?, computer = ?, started = ?, finished = ? WHERE id = ?", (path, r["label"], computer, r["started"], r["finished"], root))
        db.execute("UPDATE joined SET path = ?, taken = ? WHERE root_id = ?", (r["path"], time.time(), root))
    else:
        root = db.execute("INSERT INTO roots (path, label, computer, started, finished) VALUES (?, ?, ?, ?, ?)", (path, r["label"], computer, r["started"], r["finished"])).lastrowid
        db.execute("INSERT INTO joined VALUES (?, ?, ?, ?, ?)", (root, who, at, r["path"], time.time()))
    for table in ("new_dir", "new_file"):
        db.execute("CREATE TEMP TABLE IF NOT EXISTS %s (theirs INTEGER PRIMARY KEY, ours INTEGER UNIQUE)" % table)
        db.execute("DELETE FROM %s" % table)
    job.check("Joining the folders of %s" % computer)
    # A folder or file that was in the older list keeps its number, because answers and readings point to it.
    after = db.execute("SELECT COALESCE(MAX(id), 0) FROM main.dirs").fetchone()[0]
    db.execute("CREATE TEMP TABLE IF NOT EXISTS old_dir (path TEXT PRIMARY KEY, id INTEGER)")
    db.execute("DELETE FROM old_dir")
    db.execute("INSERT INTO old_dir SELECT path, id FROM main.dirs WHERE root_id = ?", (root,))
    db.execute("INSERT INTO new_dir SELECT d.id, COALESCE(o.id, d.id + ?) FROM other.dirs d LEFT JOIN old_dir o ON o.path = d.path WHERE d.root_id = ?", (after, r["id"]))
    after = db.execute("SELECT COALESCE(MAX(id), 0) FROM main.files").fetchone()[0]
    db.execute("INSERT INTO new_file SELECT f.id, COALESCE(o.id, f.id + ?) FROM other.files f JOIN new_dir d ON d.theirs = f.dir_id "
               "LEFT JOIN main.files o ON o.dir_id = d.ours AND o.name = f.name", (after,))
    job.check()
    here = "SELECT f.id FROM main.files f JOIN main.dirs d ON d.id = f.dir_id WHERE d.root_id = %d" % root
    for table in ABOUT_FILES:
        db.execute("DELETE FROM main.%s WHERE file_id IN (%s)" % (table, here))
    db.execute("DELETE FROM main.files WHERE id IN (%s)" % here)
    db.execute("DELETE FROM main.dirs WHERE root_id = ?", (root,))
    db.execute("INSERT INTO main.dirs (id, root_id, parent_id, name, path, raw_path, depth, modified, state, why, secret, bundle_id, bundle_kind) "
               "SELECT n.ours, ?, p.ours, d.name, d.path, d.raw_path, d.depth, d.modified, CASE d.state WHEN 'pending' THEN 'skipped' ELSE d.state END, d.why, d.secret, b.ours, d.bundle_kind "
               "FROM other.dirs d JOIN new_dir n ON n.theirs = d.id LEFT JOIN new_dir p ON p.theirs = d.parent_id LEFT JOIN new_dir b ON b.theirs = d.bundle_id ORDER BY d.id", (root,))
    job.check("Joining the files of %s" % computer)
    db.execute("INSERT INTO main.files (id, dir_id, name, raw_name, ext, kind, size, modified, created, secret, cloud, sidecar, hard_link) "
               "SELECT n.ours, d.ours, f.name, f.raw_name, f.ext, f.kind, f.size, f.modified, f.created, f.secret, ?, f.sidecar, ? || ':' || f.hard_link "
               "FROM other.files f JOIN new_file n ON n.theirs = f.id JOIN new_dir d ON d.theirs = f.dir_id ORDER BY f.id", (ELSEWHERE, who))
    db.execute("INSERT INTO main.reads SELECT n.ours, t.hash, t.whole, t.failed FROM other.reads t JOIN new_file n ON n.theirs = t.file_id WHERE t.hash IS NOT NULL OR t.failed IS NOT NULL")
    db.execute("INSERT INTO main.looked SELECT n.ours, t.found FROM other.looked t JOIN new_file n ON n.theirs = t.file_id")
    if "proofs" in tables:
        db.execute("INSERT OR IGNORE INTO main.reasons (rule, text) SELECT rule, text FROM other.reasons WHERE id IN (SELECT was FROM other.proofs)")
        db.execute("INSERT INTO main.proofs (file_id, sha1, listed, failed, sign, was) SELECT n.ours, t.sha1, t.listed, t.failed, t.sign, m.id FROM other.proofs t JOIN new_file n ON n.theirs = t.file_id "
                   "LEFT JOIN other.reasons o ON o.id = t.was LEFT JOIN main.reasons m ON m.rule = o.rule AND m.text = o.text")
    db.execute("DELETE FROM main.clocks WHERE root_id = ?", (root,))
    if "clocks" in tables:
        db.execute("INSERT INTO main.clocks SELECT ?, jumps FROM other.clocks WHERE root_id = ?", (root, r["id"]))
    db.execute("DELETE FROM main.disks WHERE root_id = ?", (root,))
    if "disks" in tables:
        db.execute("INSERT INTO main.disks SELECT ?, disk FROM other.disks WHERE root_id = ?", (root, r["id"]))
    db.execute("DELETE FROM main.room WHERE root_id = ?", (root,))
    if "room" in tables:
        db.execute("INSERT INTO main.room SELECT ?, pool, kind, total, free, block, listed, taken, measured FROM other.room WHERE root_id = ?", (root, r["id"]))
    if "machines" in tables:    # an older program's list says nothing, and then what is known stays
        db.execute("INSERT OR REPLACE INTO main.machines SELECT ?, facts FROM other.machines WHERE root_id = ?", (root, r["id"]))
    if "plans" in tables:
        whole = any(c[1] == "used" for c in db.execute("PRAGMA other.table_info(plans)"))
        db.execute("INSERT OR REPLACE INTO main.plans (root_id, bytes, used, said) SELECT ?, %s FROM other.plans o WHERE root_id = ? AND NOT EXISTS (SELECT 1 FROM main.plans m WHERE m.root_id = ? AND COALESCE(m.said, 0) >= COALESCE(%s, 0))"
                   % ("bytes, used, said" if whole else inventory.OLD_PLAN + ", NULL, NULL", "o.said" if whole else "NULL"), (root, r["id"], root))
    if "media" in tables:       # what the person said here of that drive outlives a newer list that knows less
        db.execute("INSERT OR REPLACE INTO main.media SELECT ?, kind, link, how FROM other.media o WHERE root_id = ? AND (kind != '' OR NOT EXISTS (SELECT 1 FROM main.media WHERE root_id = ? AND kind != ''))", (root, r["id"], root))
    if "picks" in tables:
        db.execute("INSERT OR IGNORE INTO main.picks SELECT ?, folder, name, answer, who, reason FROM other.picks WHERE root_id = ?", (root, r["id"]))
    if "taken" in tables:
        db.execute("INSERT INTO main.taken SELECT n.ours, t.made, t.failed, %s FROM other.taken t JOIN new_file n ON n.theirs = t.file_id" % ("t.camera" if any(c[1] == "camera" for c in db.execute("PRAGMA other.table_info(taken)")) else "NULL"))
    if facts:
        db.execute("INSERT INTO main.brought SELECT n.ours, t.facts FROM learned.known t JOIN new_file n ON n.theirs = t.file_id")
    # What was answered here since the last time stands; the other computer's answers fill the rest.
    db.execute("INSERT OR IGNORE INTO main.answers (root_id, folder, names, answer, confidence, reason, who) "
               "SELECT ?, folder, names, answer, confidence, reason, who FROM other.answers WHERE root_id = ? ORDER BY id", (root, r["id"]))
    if "marks" in tables:
        db.execute("INSERT OR IGNORE INTO main.marks SELECT ?, folder, deep, name, ext, rule, text, answer FROM other.marks WHERE root_id = ?", (root, r["id"]))
    return db.execute("SELECT COUNT(*) FROM new_file").fetchone()[0]


def shown_as(db):
    """{root number: (name on the maps, folder, computer or None when it is this one)}, each name different."""
    away = {r["root_id"]: r["path"] for r in db.execute("SELECT root_id, path FROM joined")} if has(db, "joined") else {}
    rows = [dict(r, path=away.get(r["id"], r["path"])) for r in db.execute("SELECT id, label, path, computer FROM roots ORDER BY id")]
    several = len({r["computer"] for r in rows}) > 1
    names, out = set(), {}
    for r in rows:
        name = r["label"]
        whole = re.match(r"^(/|[A-Za-z]:\\?)$", r["path"])
        if several:
            name = r["computer"] if whole and r["path"] in ("/", "C:", "C:\\", "c:\\") else "%s, %s" % (r["computer"], name)
        if name in names or sum(o["label"] == r["label"] and o["computer"] == r["computer"] for o in rows) > 1:
            name = "%s (%s)" % (name, r["path"])
        while name in names:
            name += "'"
        names.add(name)
        out[r["id"]] = (name, r["path"], r["computer"] if r["id"] in away else None)
    return out
