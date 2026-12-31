"""List names, sizes and dates, once. No file is opened, and nothing is written in the scanned folder.

Folders are read one after another. A folder counts as done only when all of it is saved, and a folder that was
interrupted goes on after the names already saved, so a stop costs almost nothing.
"""
import os
import re
import socket
import stat
import time
import unicodedata

from . import clock, closed, cloud, disks, drives, inventory, media, naming, power, refresh, space
from .work import Refused, Stopped

DATALESS = 0x40000000                         # macOS: the contents are only in the cloud
WINDOWS_CLOUD = 0x400000 | 0x40000 | 0x1000   # Windows: recall on data access, recall on open, offline
JUNCTION = 0xA0000003


def cloud_only(info):
    return bool(getattr(info, "st_flags", 0) & DATALESS or getattr(info, "st_file_attributes", 0) & WINDOWS_CLOUD)


def is_link(info):
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == JUNCTION


def disk_path(root_path, path, raw_path=None, name=None, raw_name=None):
    """Where a saved row is on this computer."""
    inside = os.fsdecode(raw_path) if raw_path else path
    full = os.path.join(root_path, *inside.split("/")) if inside else root_path
    if name is not None:
        full = os.path.join(full, os.fsdecode(raw_name) if raw_name else name)
    if os.name == "nt" and not full.startswith("\\\\"):
        full = "\\\\?\\" + full  # allows long paths
    return full


def is_inside(path, folder):
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:  # different drives on Windows
        return False


def fold(name):
    """A name for comparing: a Mac and Windows take capitals and small letters as the same, and a Mac may write an accent as a sign of its own."""
    return unicodedata.normalize("NFC", name).casefold()


def same_folder(one, two):
    if drives.plain(one) == drives.plain(two):
        return True
    try:
        return os.path.samefile(one, two)
    except OSError:
        return False


def way_down(folder, path):
    """The names that lead from a folder down to a path, [] for the folder itself, or None when the path is not inside."""
    names, at = [], os.path.realpath(path)
    while not same_folder(at, folder):
        above, name = os.path.split(at)
        if above == at:
            return None
        names.insert(0, name)
        at = above
    return names


def saved_folder(db, root, names):
    """The deepest folder on this way that is in the list, and whether that is the last one."""
    at = db.execute("SELECT * FROM dirs WHERE root_id = ? AND parent_id IS NULL", (root["id"],)).fetchone()
    for name in names:
        name = inventory.text_of(name)[0]
        inside = db.execute("SELECT * FROM dirs WHERE parent_id = ? AND name = ?", (at["id"], name)).fetchone() or next(
            (d for d in db.execute("SELECT * FROM dirs WHERE parent_id = ?", (at["id"],)) if fold(d["name"]) == fold(name)), None)
        if not inside:
            return at, False
        at = inside
    return at, True


def covering(db, path):
    """The listed folder that already holds this one, or None. A folder that was left out or is new in there gets a list of its own."""
    around = []
    for root in own_roots(db):
        names = way_down(root["path"], path)
        if names is not None:
            around.append((len(names), root, names))
    if not around:
        return None
    _, root, names = min(around, key=lambda a: a[0])
    if not names:
        return root
    folder, found = saved_folder(db, root, names)
    if folder["state"] == "failed" or folder["state"] == "skipped" and folder["why"] not in (drives.CLOUD, drives.AGAIN) or folder["state"] == "done" and not found:
        if found:
            db.execute("UPDATE dirs SET state = 'skipped', why = ? WHERE id = ?", (drives.OWN, folder["id"]))
        return None
    return root


def own_roots(db):
    """The listed folders of this computer."""
    return db.execute("SELECT * FROM roots WHERE id NOT IN (SELECT root_id FROM joined) ORDER BY id").fetchall()


def unplugged(db):
    """The numbers of this computer's folders that can't be reached now."""
    return {r["id"] for r in own_roots(db) if not still_there(db, r)}


def still_there(db, root):
    """False when the drive went away. An unplugged drive can leave an empty folder behind, so look for known names."""
    if not os.path.isdir(root["path"]):
        return False
    known = [disk_path(root["path"], r[0], r[1]) for r in db.execute(
        "SELECT path, raw_path FROM dirs WHERE root_id = ? AND depth = 1 LIMIT 3", (root["id"],))]
    known += [disk_path(root["path"], "", None, r[0], r[1]) for r in db.execute(
        "SELECT f.name, f.raw_name FROM files f JOIN dirs d ON d.id = f.dir_id "
        "WHERE d.root_id = ? AND d.depth = 0 LIMIT 3", (root["id"],))]
    if not known or any(os.path.lexists(p) for p in known):
        return True
    names = {r[0] for r in db.execute("SELECT name FROM dirs WHERE root_id = ? AND depth = 1 UNION ALL SELECT f.name FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.root_id = ? AND d.depth = 0", (root["id"],) * 2)}
    try:
        return any(inventory.text_of(n)[0] in names for n in os.listdir(root["path"]))        # these three may have been deleted
    except OSError:
        return False


def need_drive(db, root):
    if not still_there(db, root):
        raise Stopped("%s is not reachable. Connect the drive and run the same command again." % root["path"])


def check_place(work, folder, inside_ok=False):
    """Refuse before anything is written, the work folder included."""
    if is_inside(work, folder) and not inside_ok:
        raise Refused("The work folder is inside the folder to scan, and organize-me writes nothing there. Choose another "
                      "work folder. If it has to lie inside, add --work-inside: the work folder is left out of the list.")


def this_computer():
    return re.sub(r"\.(local|lan|home|fritz\.box)$", "", socket.gethostname(), flags=re.I) or "this computer"


def add_root(db, work, folder, label=None, inside_ok=False, computer=None):
    """Adds a folder to the list, or returns the listed one that already holds it. A folder around listed ones is added without them."""
    if os.name == "nt" and len(folder) == 2 and folder[1] == ":":
        folder += "\\"         # "C:" alone means the folder one happens to be in
    path = os.path.abspath(os.path.expanduser(folder))
    known = db.execute("SELECT * FROM roots WHERE path = ?", (path,)).fetchone()
    if known:
        return known
    if not os.path.isdir(path):
        raise Refused("There is no folder at %s." % path)
    check_place(work, path, inside_ok)
    around = covering(db, path)
    if around:
        return around
    if computer:            # folders that were added before the computer had a name
        db.execute("UPDATE roots SET computer = ? WHERE computer = ? AND id NOT IN (SELECT root_id FROM joined)", (computer, this_computer()))
    else:
        before = own_roots(db)
        computer = before[-1]["computer"] if before else this_computer()
    name = label or os.path.basename(path.rstrip("/\\")) or path.rstrip("\\") or path
    root_id = db.execute("INSERT INTO roots (path, label, computer, started) VALUES (?, ?, ?, ?)",
                         (path, inventory.text_of(name)[0], computer, time.time())).lastrowid
    secret, bundle = inventory.folder_facts(name, path.replace("\\", "/"))
    new = db.execute("INSERT INTO dirs (root_id, name, path, depth, state, secret, bundle_kind) VALUES (?, ?, '', 0, 'pending', ?, ?)",
                     (root_id, inventory.text_of(name)[0], secret, bundle)).lastrowid
    if bundle:
        db.execute("UPDATE dirs SET bundle_id = id WHERE id = ?", (new,))
    db.commit()
    return db.execute("SELECT * FROM roots WHERE id = ?", (root_id,)).fetchone()


def scan(job, root, retry=False, list_folder=os.scandir):
    """Go on until every folder of this root is listed."""
    db = job.db
    if retry:
        db.execute("UPDATE dirs SET state = 'pending', why = NULL WHERE root_id = ? AND state = 'failed'", (root["id"],))
        db.execute("UPDATE roots SET finished = NULL WHERE id = ? AND EXISTS "
                   "(SELECT 1 FROM dirs WHERE root_id = ? AND state = 'pending')", (root["id"], root["id"]))
        root = db.execute("SELECT * FROM roots WHERE id = ?", (root["id"],)).fetchone()
    if job.settings["cloud_names"] == "yes":
        again = db.execute("UPDATE dirs SET state = 'pending', why = NULL WHERE root_id = ? AND state = 'skipped' AND why = ?", (root["id"], drives.CLOUD)).rowcount
        if again:
            db.execute("UPDATE roots SET finished = NULL WHERE id = ?", (root["id"],))
            root = db.execute("SELECT * FROM roots WHERE id = ?", (root["id"],)).fetchone()
    if root["finished"]:
        return
    job.uses_drive = True
    job.check("Starting")
    closed.listing(db)
    need_drive(db, root)
    places = drives.Places(root["path"])
    places.work, places.cloud = drives.plain(job.work), job.settings["cloud_names"] == "yes"
    places.hidden = cloud.hides_state(root["path"])
    for other in own_roots(db):
        if other["id"] != root["id"] and way_down(root["path"], other["path"]):
            places.own.setdefault(fold(os.path.basename(os.path.realpath(other["path"]))), []).append(other["path"])
    count = db.execute("SELECT COUNT(*) FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.root_id = ?", (root["id"],)).fetchone()[0]
    count = refresh.go_on(job, root, places, count, list_folder)
    while True:
        # The newest folder first keeps the drive in one area and the waiting list short.
        folder = db.execute("SELECT * FROM dirs WHERE root_id = ? AND state = 'pending' ORDER BY id DESC LIMIT 1", (root["id"],)).fetchone()
        if folder is None:
            break
        count = _list(job, root, folder, places, count, list_folder)
    refresh.settle(job, root)
    db.execute("UPDATE roots SET finished = ? WHERE id = ?", (time.time(), root["id"]))
    clock.keep(db)
    disks.keep(db)
    space.keep(db, root["id"])
    media.keep(db)
    power.keep(db)
    db.commit()
    job.say("Listed %s files in %s." % (format(count, ","), root["label"]))


def _list(job, root, folder, places, count, list_folder):
    db, here = job.db, disk_path(root["path"], folder["path"], folder["raw_path"])
    known = {r[0] for r in db.execute("SELECT name FROM files WHERE dir_id = ?", (folder["id"],))}
    try:
        with list_folder(here) as entries:
            for entry in entries:
                name, raw = inventory.text_of(entry.name)
                if name not in known:
                    count += _add(db, root, folder, entry, name, raw, places)
                if count % 64 == 0 or job.asked:
                    job.check("%s files listed, now in %s" % (format(count, ","), folder["path"] or root["label"]))
    except OSError as error:
        need_drive(db, root)
        db.execute("UPDATE dirs SET state = 'failed', why = ? WHERE id = ?", (error.strerror or str(error), folder["id"]))
    else:
        db.execute("UPDATE dirs SET state = 'done' WHERE id = ?", (folder["id"],))
    job.check("%s files listed, now in %s" % (format(count, ","), folder["path"] or root["label"]))
    return count


def kind_and_size(name, info):
    kind = naming.kind_of(name)
    if info and is_link(info):
        kind = "link"
    elif info and not stat.S_ISREG(info.st_mode):
        kind = "special"
    return kind, info.st_size if info and info.st_size < 2 ** 63 else None


def not_here(name, info, places):
    """Whether the contents of a file are only in the cloud, as far as can be told."""
    icloud = name.startswith(".") and name.endswith(".icloud")          # how older Macs mark a file that is only in iCloud
    return icloud or places.hidden or cloud.is_pointer(name) or bool(info and cloud_only(info))


def _add(db, root, folder, entry, name, raw, places):
    """Save one name. Returns 1 for a file and 0 for a folder."""
    try:
        info = entry.stat(follow_symlinks=False)
    except FileNotFoundError:
        need_drive(db, root)
        return 0  # it went away while the folder was being listed
    except OSError:
        need_drive(db, root)
        info = None
    mode = info.st_mode if info else 0
    if info and stat.S_ISDIR(mode) and not is_link(info):
        path = folder["path"] + "/" + name if folder["path"] else name
        raw_path = None
        if raw or folder["raw_path"]:
            above = folder["raw_path"] or os.fsencode(folder["path"])
            raw_path = (above + b"/" if above else b"") + os.fsencode(entry.name)
        secret, bundle = inventory.folder_facts(name, root["path"] + "/" + path, folder)
        state, why = "pending", None
        why = places.why_not(entry.path, info)
        if cloud_only(info) and not places.cloud:
            why = drives.CLOUD          # listing it would fetch its names
        elif os.path.normcase(entry.name) == os.path.basename(places.work) and drives.plain(entry.path) == places.work:
            why = drives.WORK
        elif any(same_folder(entry.path, own) for own in places.own.get(fold(entry.name), ())):
            why = drives.OWN
        if why:
            state = "skipped"
        new = db.execute(
            "INSERT OR IGNORE INTO dirs (root_id, parent_id, name, path, raw_path, depth, modified, state, why, secret, bundle_id, bundle_kind) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (root["id"], folder["id"], name, path, raw_path, folder["depth"] + 1, info.st_mtime, state, why, secret, folder["bundle_id"], bundle))
        if new.rowcount and bundle and not folder["bundle_id"]:
            db.execute("UPDATE dirs SET bundle_id = id WHERE id = ?", (new.lastrowid,))
        return 0
    kind, size = kind_and_size(name, info)
    created = getattr(info, "st_birthtime", None) or (info.st_ctime if info and os.name == "nt" else None)
    shared = "%x:%x" % (info.st_dev, info.st_ino) if info and info.st_nlink > 1 and kind != "link" else None
    db.execute("INSERT OR IGNORE INTO files (dir_id, name, raw_name, ext, kind, size, modified, created, secret, cloud, sidecar, hard_link) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (folder["id"], name, raw, naming.extension(name), kind, size, info.st_mtime if info else None, created,
                naming.secret_file(name, size), int(not_here(name, info, places)), int(naming.is_sidecar(name)), shared))
    return 1
