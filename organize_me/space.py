"""How much room each drive has, how much of it is free, and what takes up the rest, so that the maps can draw a drive as large as it is.

A drive is one place with free space of its own: a volume, or several that share their free space, as on a Mac. Its room is split in four parts that add up to all of it:
listed files, what is lost because a file always takes up whole blocks, what is in use but not listed, and free space.
Only the system is asked, each time a folder has been listed or maps are made. Nothing on the drive is read.
"""
import datetime
import os
import plistlib
import re
import subprocess
import sys
import time

from . import cloud, disks

TOP = re.compile(r"^(/|[A-Za-z]:/?|/(Volumes|mnt|media/[^/]+|run/media/[^/]+)/[^/]+/?)$")
FOLDERS_TAKE_BLOCKS = re.compile(r"exfat|fat|msdos|ext[234]", re.I)       # elsewhere small folders lie in the drive's own tables
UNITS = {"": 1, "K": 1 << 10, "M": 1 << 20, "G": 1 << 30}


# ---------- what the system says: (what tells this free space from others, file system, bytes in all, bytes free, bytes in a block) ----------


def _statvfs(path):
    """What is kept back for the system, as on many Linux drives, doesn't count as free."""
    s = os.statvfs(path)
    return s.f_blocks * s.f_frsize, s.f_bavail * s.f_frsize, s.f_frsize


def _linux(path, sys_at="/sys", mountinfo="/proc/self/mountinfo"):
    total, free, block = _statvfs(path)
    device, line = disks.device_of(path, sys_at, mountinfo)
    kind = line.partition(" - ")[2].split(" ")[0]
    if not device:
        return "%d" % total, kind, total, free, block
    device = os.path.realpath(device)
    part = disks._text(os.path.join(device, "dm", "uuid")) or disks._text(os.path.join(device, "partition"))
    return part, kind, total, free, block


def _mac(path, ask=disks._ask, block_of=lambda path: os.statvfs(path).f_frsize):
    """`df` counts for a volume what is free in all the volumes that share its room, and how large they are together."""
    lines = ask("df", "-P", path).decode("utf-8", "replace").splitlines()
    unit = re.search(r"(\d+)([KMG]?)-blocks", lines[0]) if lines else None
    said = re.match(r"^(.*?)\s+(\d+)\s+(\d+)\s+(-?\d+)\s+\d+%", lines[-1]) if len(lines) > 1 else None
    if not unit or not said:
        return None
    unit = int(unit[1]) * UNITS[unit[2]]
    total, free = int(said[2]) * unit, max(0, int(said[4]) * unit)

    def info(what):
        try:
            return plistlib.loads(ask("diskutil", "info", "-plist", what))
        except Exception:           # it says nothing, or no plist
            return {}

    if not said[1].startswith("/dev/"):
        return "%d" % total, "", total, free, block_of(path)
    volume = info(said[1])
    stores = sorted(filter(None, (s.get("APFSPhysicalStore") for s in volume.get("APFSPhysicalStores") or ())))
    part = " ".join(info(s).get("DiskUUID") or s for s in stores) or volume.get("VolumeUUID") or volume.get("DiskUUID") or said[1]
    return part, volume.get("FilesystemType") or "", total, free, volume.get("VolumeAllocationBlockSize") or block_of(path)


def _windows(path):
    import ctypes
    plain = re.sub(r"^\\\\\?\\(UNC\\)?", lambda m: "\\\\" if m[1] else "", path)
    top = os.path.splitdrive(plain)[0] + "\\"
    ask = ctypes.windll.kernel32
    number = ctypes.c_ulong * 4
    n, serial, kind = number(), ctypes.c_ulong(), ctypes.create_unicode_buffer(261)
    mine, total, free = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
    if not ask.GetDiskFreeSpaceExW(ctypes.c_wchar_p(top), ctypes.byref(mine), ctypes.byref(total), ctypes.byref(free)):
        return None
    ask.GetDiskFreeSpaceW(ctypes.c_wchar_p(top), *(ctypes.byref(n, 4 * i) for i in range(4)))
    ask.GetVolumeInformationW(ctypes.c_wchar_p(top), None, 0, ctypes.byref(serial), None, None, kind, 261)
    return "%08X" % serial.value if not top.startswith("\\\\") else "%d" % total.value, kind.value, total.value, mine.value, n[0] * n[1]


def of(path, system=sys.platform):
    try:
        return (_windows if system == "win32" else _mac if system == "darwin" else _linux)(path)
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return None


# ---------- what is kept ----------


def keep(db, only=None, of=of):
    """
    Notes the room of the drive under each of this computer's folders that can be reached, or of folder number `only`, and how much of it the listed files take.
    A folder whose disk is not known is left out, because what lies on no disk of its own, such as a disk image, has no free space of its own either. `db` is open for writing.
    """
    asked = {}
    for id, path, disk in db.execute("SELECT r.id, r.path, d.disk FROM roots r JOIN disks d ON d.root_id = r.id WHERE r.finished IS NOT NULL AND r.id NOT IN (SELECT root_id FROM joined) AND ? IN (r.id, 0)", (only or 0,)).fetchall():
        key = os.path.splitdrive(path)[0] or path
        if key not in asked:
            asked[key] = of(path) if os.path.isdir(path) else None
        said = asked[key]
        if not said or said[2] <= 0:
            continue
        part, kind, total, free, block = said
        listed, taken = _taken(db, id, max(1, block), bool(FOLDERS_TAKE_BLOCKS.fullmatch(kind)))
        db.execute("INSERT OR REPLACE INTO room (root_id, pool, kind, total, free, block, listed, taken, measured) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (id, "%s, %s" % (disk, part), kind.lower(), total, min(free, total), block, listed, taken, time.time()))
    db.commit()


def recount(db, root):
    """Adds up again what the listed files of a folder take, after some came or went without a new measurement."""
    row = db.execute("SELECT block, kind FROM room WHERE root_id = ?", (root,)).fetchone()
    if row:
        db.execute("UPDATE room SET listed = ?, taken = ? WHERE root_id = ?", (*_taken(db, root, max(1, row[0]), bool(FOLDERS_TAKE_BLOCKS.fullmatch(row[1]))), root))


def _taken(db, root, block, folders):
    """(bytes in the listed files, bytes that they take up in whole blocks). A placeholder of a file in the cloud takes nothing, one file under two names counts once,
    and the small files that a Mac writes beside others count only as taken, because the maps don't show them."""
    inside = "FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.root_id = %d AND f.cloud != 1 AND f.size > 0 AND f.kind != 'link'" % root
    up = "(f.size + %d) / %d * %d" % (block - 1, block, block)
    listed, taken = db.execute("SELECT COALESCE(SUM(l), 0), COALESCE(SUM(t), 0) FROM (SELECT SUM(CASE f.sidecar WHEN 0 THEN f.size ELSE 0 END) AS l, SUM(%s) AS t %s AND f.hard_link IS NULL "
                               "UNION ALL SELECT SUM(l), SUM(t) FROM (SELECT f.size AS l, %s AS t %s AND f.hard_link IS NOT NULL GROUP BY f.hard_link))" % (up, inside, up, inside)).fetchone()
    if folders:
        taken += block * db.execute("SELECT COUNT(*) FROM dirs WHERE root_id = ?", (root,)).fetchone()[0]
    return listed, taken


# ---------- what the maps draw ----------


def drives(db, found):
    """
    The drives under the listed folders, for the maps. `found` is several.shown_as(db). Each is a dict: `name`, `roots` (names of folders on the maps), `ids` (their numbers), `top` (the one listed folder is the top of the drive) and, where the room is known,
    `total`, `free`, `block`, `lost`, `other` (in use, but not listed), `pool`, `kind` (the file system, as the system calls it) and `day` (when it was measured, in the time of that computer or of this one).
    """
    from .versions import _drive
    computers = dict(db.execute("SELECT id, computer FROM roots").fetchall())
    has = lambda table: db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone()  # noqa: E731
    connected = {r[0] for r in db.execute("SELECT root_id FROM joined WHERE source LIKE ?", (cloud.SOURCE + "%",))} if has("joined") else set()
    known = {r["root_id"]: dict(r) for r in db.execute("SELECT * FROM room")} if has("room") else {}
    pools = {}
    for id, (name, path, _) in found.items():
        address = path.replace("\\", "/")
        volume = computers[id] if id in connected else (id not in known and cloud.service(address)) or _drive(address, computers[id])
        key = known[id]["pool"] if id in known else (computers[id], volume)
        pools.setdefault(key, []).append((id, name, volume, bool(TOP.match(address))))
    out, names = [], set()
    for key, some in pools.items():
        name = " and ".join(dict.fromkeys(s[2] for s in some))
        if name in names:
            name = "%s (%s)" % (name, some[0][1])
        names.add(name)
        one = {"name": name, "roots": [s[1] for s in some], "ids": [s[0] for s in some], "top": len(some) == 1 and some[0][3]}
        rooms = [known[s[0]] for s in some if s[0] in known]
        if rooms:
            # A volume can have a limit of its own, which a Mac gives as its size. The one without a limit speaks for the drive, in its newest measurement.
            last = max(rooms, key=lambda r: (r["total"], r["measured"]))
            used = last["total"] - last["free"]
            listed, taken = sum(r["listed"] for r in rooms), sum(r["taken"] for r in rooms)
            # Files with holes, packed ones and such that share their blocks take less than their size, so the parts never add up to more than is in use.
            lost = max(0, min(taken, used) - listed)
            one.update(total=last["total"], free=last["free"], block=last["block"], lost=lost, other=max(0, used - max(taken, listed)), pool=last["pool"], kind=last["kind"],
                       day=datetime.datetime.fromtimestamp(last["measured"]).strftime("%Y-%m-%d"))
        out.append(one)
    return out


def own(db, roots):
    """The bytes of the listed files that count towards a cloud drive's plan. What others shared, and what a team keeps, counts with them."""
    out = "".join(" AND d.path != '%s' AND d.path NOT LIKE '%s/%%'" % (name, name) for name in (cloud.OTHERS, cloud.SHARED_DRIVES))
    return db.execute("SELECT COALESCE(SUM(f.size), 0) FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.root_id IN (%s)%s" % (",".join(str(int(r)) for r in roots), out)).fetchone()[0]


def add_plans(db, drives):
    """
    Gives a cloud drive the room that the person said it has (`power.plan`): `total`, `other`, `free`, `lost`, `block` and `day` as above, `cloud`, and `own`, the bytes of the listed files that count.
    When only the size was said, there is no `free` but `unclear`, the bytes that are in use or free.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'plans'").fetchone():
        return
    plans = {r["root_id"]: dict(r) for r in db.execute("SELECT * FROM plans")}
    for d in drives:
        said = next((plans[i] for i in d["ids"] if i in plans), None)
        if not said or "total" in d:
            continue
        mine, used = own(db, d["ids"]), said.get("used")
        d.update(cloud=True, total=said["bytes"], own=mine, block=1, lost=0, other=max(0, (used or 0) - mine))
        if said.get("said"):
            d["day"] = datetime.datetime.fromtimestamp(said["said"]).strftime("%Y-%m-%d")
        d["unclear" if used is None else "free"] = max(0, said["bytes"] - max(mine, used or 0))
