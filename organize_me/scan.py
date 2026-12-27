"""List names, sizes and dates, once. No file is opened, and nothing is written in the scanned folder.

Folders are read one after another. A folder counts as done only when all of it is saved, and a folder that was
interrupted goes on after the names already saved, so a stop costs almost nothing.
"""
import os
import socket
import stat
import time

from . import inventory, naming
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


def still_there(db, root):
    """False when the drive went away. An unplugged drive can leave an empty folder behind, so look for known names."""
    if not os.path.isdir(root["path"]):
        return False
    known = [disk_path(root["path"], r[0], r[1]) for r in db.execute(
        "SELECT path, raw_path FROM dirs WHERE root_id = ? AND depth = 1 LIMIT 3", (root["id"],))]
    known += [disk_path(root["path"], "", None, r[0], r[1]) for r in db.execute(
        "SELECT f.name, f.raw_name FROM files f JOIN dirs d ON d.id = f.dir_id "
        "WHERE d.root_id = ? AND d.depth = 0 LIMIT 3", (root["id"],))]
    return not known or any(os.path.lexists(p) for p in known)


def need_drive(db, root):
    if not still_there(db, root):
        raise Stopped("%s is not reachable. Connect the drive and run the same command again." % root["path"])


def check_place(work, folder, inside_ok=False):
    """Refuse before anything is written, the work folder included."""
    if is_inside(work, folder) and not inside_ok:
        raise Refused("The work folder is inside the folder to scan, and organize-me writes nothing there. Choose another "
                      "work folder. If you scan your whole home folder, add --work-inside: the work folder is left out of the list.")


def add_root(db, work, folder, label=None, inside_ok=False):
    path = os.path.abspath(os.path.expanduser(folder))
    known = db.execute("SELECT * FROM roots WHERE path = ?", (path,)).fetchone()
    if known:
        return known
    if not os.path.isdir(path):
        raise Refused("There is no folder at %s." % path)
    check_place(work, path, inside_ok)
    for other in db.execute("SELECT path FROM roots"):
        if is_inside(path, other[0]) or is_inside(other[0], path):
            raise Refused("%s overlaps %s, which is already in this inventory." % (path, other[0]))
    name = label or os.path.basename(path.rstrip("/\\")) or path
    root_id = db.execute("INSERT INTO roots (path, label, computer, started) VALUES (?, ?, ?, ?)",
                         (path, inventory.text_of(name)[0], socket.gethostname(), time.time())).lastrowid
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
    if root["finished"]:
        return
    job.uses_drive = True
    job.check("Starting")
    need_drive(db, root)
    device = os.lstat(root["path"]).st_dev
    work = os.path.realpath(job.work)
    count = db.execute("SELECT COUNT(*) FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.root_id = ?", (root["id"],)).fetchone()[0]
    while True:
        # The newest folder first keeps the drive in one area and the waiting list short.
        folder = db.execute("SELECT * FROM dirs WHERE root_id = ? AND state = 'pending' ORDER BY id DESC LIMIT 1", (root["id"],)).fetchone()
        if folder is None:
            break
        count = _list(job, root, folder, device, work, count, list_folder)
    db.execute("UPDATE roots SET finished = ? WHERE id = ?", (time.time(), root["id"]))
    db.commit()
    job.say("Listed %s files in %s." % (format(count, ","), root["label"]))


def _list(job, root, folder, device, work, count, list_folder):
    db, here = job.db, disk_path(root["path"], folder["path"], folder["raw_path"])
    known = {r[0] for r in db.execute("SELECT name FROM files WHERE dir_id = ?", (folder["id"],))}
    try:
        with list_folder(here) as entries:
            for entry in entries:
                name, raw = inventory.text_of(entry.name)
                if name not in known:
                    count += _add(db, root, folder, entry, name, raw, device, work)
                if count % 64 == 0 or job.asked:
                    job.check("%s files listed, now in %s" % (format(count, ","), folder["path"] or root["label"]))
    except OSError as error:
        need_drive(db, root)
        db.execute("UPDATE dirs SET state = 'failed', why = ? WHERE id = ?", (error.strerror or str(error), folder["id"]))
    else:
        db.execute("UPDATE dirs SET state = 'done' WHERE id = ?", (folder["id"],))
    job.check("%s files listed, now in %s" % (format(count, ","), folder["path"] or root["label"]))
    return count


def _add(db, root, folder, entry, name, raw, device, work):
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
        if cloud_only(info):
            state, why = "skipped", "Only in the cloud"
        elif os.name != "nt" and info.st_dev != device:
            state, why = "skipped", "On another drive"
        elif os.path.realpath(entry.path) == work:
            state, why = "skipped", "organize-me's own work folder"
        new = db.execute(
            "INSERT OR IGNORE INTO dirs (root_id, parent_id, name, path, raw_path, depth, modified, state, why, secret, bundle_id, bundle_kind) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (root["id"], folder["id"], name, path, raw_path, folder["depth"] + 1, info.st_mtime, state, why, secret, folder["bundle_id"], bundle))
        if new.rowcount and bundle and not folder["bundle_id"]:
            db.execute("UPDATE dirs SET bundle_id = id WHERE id = ?", (new.lastrowid,))
        return 0
    kind = naming.kind_of(name)
    if info and is_link(info):
        kind = "link"
    elif info and not stat.S_ISREG(mode):
        kind = "special"
    size = info.st_size if info and info.st_size < 2 ** 63 else None
    created = getattr(info, "st_birthtime", None) or (info.st_ctime if info and os.name == "nt" else None)
    shared = "%x:%x" % (info.st_dev, info.st_ino) if info and info.st_nlink > 1 and kind != "link" else None
    icloud = name.startswith(".") and name.endswith(".icloud")  # how older Macs mark a file that is only in iCloud
    db.execute("INSERT OR IGNORE INTO files (dir_id, name, raw_name, ext, kind, size, modified, created, secret, cloud, sidecar, hard_link) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (folder["id"], name, raw, naming.extension(name), kind, size, info.st_mtime if info else None, created,
                naming.secret_file(name), int(icloud or bool(info and cloud_only(info))), int(naming.is_sidecar(name)), shared))
    return 1
