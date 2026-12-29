"""List one folder again: drop what is gone, add what is new, and keep all that is known of the rest.

Only the named folder is compared with the disk, so a slow drive has little to do. No file is opened for it. A stop loses nothing: the folders that
wait are marked "again" in the list, and `refresh` or `run` goes on with them. Until all of them are compared nothing is dropped, so what
moved from one of them to another is found at the end and keeps what is known of it.
"""
import os
import stat

from . import closed, inventory
from .work import Refused

TABLES = ("sorted", "copies", "reads", "looked", "proofs", "taken", "brought")          # about files, in the list
CONTENT = ("opened", "readings", "traces", "judged", "seen", "outlines", "twins")         # in the readings: as true of a copy as of the file itself
HOURS = 14 * 3600


def begin(job, folder, flat=False):
    """Marks what has to be compared, and returns the listed folder around it. `flat`: only what lies directly in this folder."""
    from . import scan
    db, path = job.db, os.path.abspath(os.path.expanduser(folder))
    around = [(len(names), root["id"], names, root) for root in scan.own_roots(db) for names in (scan.way_down(root["path"], path),) if names is not None]
    if not around:
        raise Refused("%s is not in the list. Use `run` to add it." % path)
    _, _, names, root = min(around, key=lambda a: a[:2])
    scan.need_drive(db, root)
    at, found = scan.saved_folder(db, root, names)
    if at["state"] == "skipped":
        raise Refused("%s was left out of the list: %s." % (at["path"] or root["path"], at["why"]))
    while at["parent_id"] and not os.path.lexists(scan.disk_path(root["path"], at["path"], at["raw_path"])):
        at, found = db.execute("SELECT * FROM dirs WHERE id = ?", (at["parent_id"],)).fetchone(), False
    if not found:                # it is gone, or new, and only the folder around it can tell
        flat = True
        job.say("%s is %s. So the folder around it is compared, without opening the listed folders in it: %s" % (path, "not in the list yet" if os.path.lexists(path) else "not on the disk any more", at["path"] or root["path"]))
    asked = "refresh.of %d %d" % (at["id"], flat)
    if db.execute("SELECT 1 FROM meta WHERE key = ?", (asked,)).fetchone():
        job.say("Going on where it was stopped.")           # and not from the start, or a slow drive would never come to the end
        return root
    db.execute("INSERT INTO meta VALUES (?, '')", (asked,))
    db.execute("INSERT OR IGNORE INTO meta SELECT 'refresh.from', COALESCE(MAX(id), 0) FROM files")
    if flat:
        db.execute("UPDATE dirs SET state = 'again', why = NULL WHERE id = ? AND state IN ('done', 'failed')", (at["id"],))
    else:
        db.execute("WITH RECURSIVE below(id) AS (SELECT ? UNION ALL SELECT d.id FROM dirs d JOIN below b ON d.parent_id = b.id) "
                   "UPDATE dirs SET state = 'again', why = NULL WHERE state IN ('done', 'failed') AND id IN (SELECT id FROM below)", (at["id"],))
    db.execute("UPDATE roots SET finished = NULL WHERE id = ?", (root["id"],))
    db.commit()
    return db.execute("SELECT * FROM roots WHERE id = ?", (root["id"],)).fetchone()


def go_on(job, root, places, count, list_folder):
    """Compares every folder that waits for it. New folders are left to the usual listing."""
    db = job.db
    for (id,) in db.execute("SELECT id FROM dirs WHERE root_id = ? AND state = 'again' ORDER BY path", (root["id"],)).fetchall():
        folder = db.execute("SELECT * FROM dirs WHERE id = ?", (id,)).fetchone()
        if folder["state"] == "again":             # and not gone with a folder around it
            count = _compare(job, root, folder, places, count, list_folder)
    return count


def _compare(job, root, folder, places, count, list_folder):
    from . import scan
    db = job.db
    files = {r["name"]: r for r in db.execute("SELECT id, name, kind, size, modified FROM files WHERE dir_id = ?", (folder["id"],))}
    dirs = {r["name"]: r["id"] for r in db.execute("SELECT id, name FROM dirs WHERE parent_id = ?", (folder["id"],))}
    before = len(files)
    say = lambda: job.check("%s files listed, comparing %s" % (format(count, ","), folder["path"] or root["label"]))  # noqa: E731
    try:
        with list_folder(scan.disk_path(root["path"], folder["path"], folder["raw_path"])) as entries:
            for n, entry in enumerate(entries):
                name, raw = inventory.text_of(entry.name)
                try:
                    info = entry.stat(follow_symlinks=False)
                except FileNotFoundError:
                    continue
                except OSError:
                    info = None
                if info is None and (name in files or name in dirs):       # it is there, and nothing more can be told
                    files.pop(name, None)
                    dirs.pop(name, None)
                elif info and stat.S_ISDIR(info.st_mode) and not scan.is_link(info) and name in dirs:
                    db.execute("UPDATE dirs SET modified = ? WHERE id = ?", (info.st_mtime, dirs.pop(name)))
                elif name in files and not (info and stat.S_ISDIR(info.st_mode) and not scan.is_link(info)):
                    _same_or_changed(db, files.pop(name), name, info, places)
                else:
                    count += scan._add(db, root, folder, entry, name, raw, places)
                if n % 64 == 0 or job.asked:
                    say()
    except OSError as error:
        scan.need_drive(db, root)
        db.execute("UPDATE dirs SET state = 'failed', why = ? WHERE id = ?", (error.strerror or str(error), folder["id"]))       # what was known of it stays
    else:
        if files or dirs:
            scan.need_drive(db, root)
        count -= len(files) if before else 0
        db.executemany("INSERT OR REPLACE INTO relisted VALUES (?, 'gone')", [(r["id"],) for r in files.values()])
        for id in dirs.values():
            db.execute("WITH RECURSIVE below(id) AS (SELECT ? UNION ALL SELECT d.id FROM dirs d JOIN below b ON d.parent_id = b.id) UPDATE dirs SET state = 'gone' WHERE id IN (SELECT id FROM below)", (id,))
        db.execute("UPDATE dirs SET state = 'done' WHERE id = ?", (folder["id"],))
    say()
    return count


def _same_or_changed(db, was, name, info, places):
    from . import scan
    kind, size = scan.kind_and_size(name, info)
    apart = abs((was["modified"] or 0) - info.st_mtime)
    shifted = apart <= HOURS and min(apart % 3600, 3600 - apart % 3600) <= 2       # some drives keep local time, and tell another one in summer
    if kind == was["kind"] and size == was["size"] and (apart <= 2 or shifted):
        away = int(scan.not_here(name, info, places))
        db.execute("UPDATE files SET cloud = ? WHERE id = ? AND cloud != ?", (away, was["id"], away))
        return
    db.execute("UPDATE files SET kind = ?, size = ?, modified = ? WHERE id = ?", (kind, size, info.st_mtime, was["id"]))
    db.execute("INSERT OR REPLACE INTO relisted VALUES (?, 'changed')", (was["id"],))


def settle(job, root):
    """When all is compared: finds what only moved, hands what was read to a copy that is left, and drops the rest."""
    db = job.db
    start = db.execute("SELECT value FROM meta WHERE key = 'refresh.from'").fetchone()
    if not start:
        return
    if db.execute("SELECT 1 FROM dirs WHERE root_id = ? AND state = 'again' LIMIT 1", (root["id"],)).fetchone():
        return
    db.execute("INSERT OR REPLACE INTO relisted SELECT f.id, 'gone' FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.root_id = ? AND d.state = 'gone'", (root["id"],))
    new = db.execute("SELECT f.id, f.dir_id, f.name, f.size, f.modified FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.id > ? AND d.root_id = ? AND d.state != 'gone'", (int(start[0]), root["id"])).fetchall()
    moved = _moved(db, new, root["id"])
    db.commit()
    what = {r[0]: r[1] for r in db.execute("SELECT r.file_id, r.what FROM relisted r JOIN files f ON f.id = r.file_id JOIN dirs d ON d.id = f.dir_id WHERE d.root_id = ?", (root["id"],))}
    if what:
        job.check("Dropping what is gone")
        _hand_over(job, set(what))
        closed.forget(job, set(what), why="Some of these files are gone or have changed since. Make this anew.\n")          # the readings first: a stop here does no harm, since the list still knows what to drop
        ids = [(i,) for i in what]
        for table in TABLES:
            db.executemany("DELETE FROM %s WHERE file_id = ?" % table, ids)
        db.executemany("DELETE FROM matched WHERE file_id = ?", ids)
        db.execute("CREATE TEMP TABLE IF NOT EXISTS leaving (id INTEGER PRIMARY KEY)")
        db.executemany("INSERT OR IGNORE INTO leaving VALUES (?)", ids)
        db.execute("DELETE FROM matched WHERE same_as IN (SELECT id FROM leaving)")
        db.execute("DELETE FROM leaving")
        db.executemany("DELETE FROM files WHERE id = ?", [(i,) for i, w in what.items() if w == "gone"])
        db.executemany("DELETE FROM relisted WHERE file_id = ?", ids)
    db.execute("DELETE FROM dirs WHERE root_id = ? AND state = 'gone'", (root["id"],))
    if not db.execute("SELECT 1 FROM dirs WHERE state IN ('again', 'gone') LIMIT 1").fetchone():       # else another listed folder waits
        db.execute("DELETE FROM meta WHERE key = 'refresh.from' OR key LIKE 'refresh.of %'")
    db.commit()
    gone = sum(w == "gone" for w in what.values())
    job.say("Compared with the disk: %s files are gone, %s are new, %s have changed and %s only moved. What was known of all others is kept." % tuple(format(n, ",") for n in (gone, len(new) - moved, len(what) - gone, moved)))


def _moved(db, new, root):
    """A file that is gone here and new there, with the same name, size and date, is the same one if no other fits. It keeps its number, and so all that is known of it."""
    key = lambda r: (r["name"], r["size"], round(r["modified"] or 0))  # noqa: E731
    before, after = {}, {}
    for rows, found in ((db.execute("SELECT f.id, f.name, f.size, f.modified FROM relisted r JOIN files f ON f.id = r.file_id JOIN dirs d ON d.id = f.dir_id WHERE r.what = 'gone' AND f.size > 0 AND d.root_id = ?", (root,)).fetchall(), before), (new, after)):
        for r in rows:
            found.setdefault(key(r), []).append(r)
    count = 0
    for k, old in before.items():
        if len(old) == len(after.get(k, ())) == 1:
            there = after[k][0]
            db.execute("DELETE FROM files WHERE id = ?", (there["id"],))
            db.execute("UPDATE files SET dir_id = ? WHERE id = ?", (there["dir_id"], old[0]["id"]))
            db.execute("DELETE FROM relisted WHERE file_id = ?", (old[0]["id"],))
            count += 1
    return count


def _hand_over(job, leaving):
    """Copies are read once. If the one that was read goes, another one takes over what was read, unless it lies where nothing may be read."""
    from . import reader
    db, heirs = job.db, {}
    shut = closed.Rules(db, job.work).folders()
    for r in db.execute("SELECT c.file_id, c.copy_group, f.dir_id, f.secret, d.secret AS closed FROM copies c JOIN files f ON f.id = c.file_id JOIN dirs d ON d.id = f.dir_id ORDER BY c.file_id"):
        if r["file_id"] not in leaving and not r["secret"] and not r["closed"] and r["dir_id"] not in shut:
            heirs.setdefault(r["copy_group"], r["file_id"])
    pairs = [(heirs[r["copy_group"]], r["file_id"]) for r in db.execute("SELECT file_id, copy_group FROM copies ORDER BY file_id") if r["file_id"] in leaving and r["copy_group"] in heirs]
    if not pairs:
        return
    if (job.work / reader.FILE_NAME).exists():
        readings = reader.connect(job.work)
        try:
            there = {r[0] for r in readings.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            for table in CONTENT:
                if table in there:
                    readings.executemany("UPDATE OR IGNORE %s SET file_id = ? WHERE file_id = ?" % table, pairs)
            if "twins" in there:
                readings.executemany("UPDATE twins SET lead = ? WHERE lead = ?", pairs)
            readings.commit()
        finally:
            readings.close()
        for to, was in pairs:
            page = job.work / "pictures" / ("page-%d.png" % was)
            if page.exists() and not page.with_name("page-%d.png" % to).exists():
                page.replace(page.with_name("page-%d.png" % to))
    db.executemany("UPDATE OR IGNORE taken SET file_id = ? WHERE file_id = ?", pairs)
