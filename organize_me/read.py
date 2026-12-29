"""Opens a person's files to compare them and to see where they came from. Only this file and contents.py open any.

It opens few, reads little, and only when names don't say enough."""
import hashlib
import json
import os
import re
import stat

from . import closed, cloud, flat, inventory, keys, projects
from .scan import cloud_only, disk_path, is_link, need_drive, unplugged

PIECE = 64 * 1024
SMALL = 4096          # below this, equal sizes mean little, so the folder's name must match as well
WORTH_OPENING = 16384
OF_PEOPLE = {"photo", "video", "audio", "document", "sheet", "slides", "design", "ebook", "archive"}
SAME_SIZE = {"bmp", "wav", "aif", "aiff", "raw", "tif", "tiff", "dv", "ppm", "npy", "iso", "img"}       # their size follows from their length, not from what is in them
HOST = re.compile(rb"https?://([A-Za-z0-9.-]+)")
GIT_URL = re.compile(r"^\s*url\s*=\s*(\S+)", re.M)


def open_quietly(path):
    """Open for reading, without even marking the file as read where the computer allows that. Every file of the person's is opened here, or by a program after check_file."""
    closed.check(path)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    if hasattr(os, "O_NOATIME"):
        try:
            return os.open(path, flags | os.O_NOATIME)
        except PermissionError:
            pass  # only the owner may ask for that
    return os.open(path, flags)


def check_file(path, size):
    """Refuse what must not be opened: links, devices, files that are only in the cloud, files that have changed, and all that stays closed."""
    closed.check(path)
    info = os.lstat(path)
    if is_link(info) or not stat.S_ISREG(info.st_mode) or cloud_only(info) or cloud.is_pointer(path) or cloud.hides_state(os.path.dirname(path)):
        raise ValueError("Not a file that can be opened here")
    if info.st_size != size:
        raise ValueError("Changed since it was listed")
    if closed.guard and closed.guard.asks(path):
        with os.fdopen(open_quietly(path), "rb", buffering=0) as file:
            closed.guard.told(path, file.read(keys.HEAD))


def pieces(path, size):
    """The start, middle and end of a file, or all of it when it is small. Returns (bytes, read everything)."""
    check_file(path, size)
    with os.fdopen(open_quietly(path), "rb", buffering=0) as file:
        whole = size <= 3 * PIECE
        found = []
        for start, length in [(0, size)] if whole else [(0, PIECE), (size // 2, PIECE), (size - PIECE, PIECE)]:
            file.seek(start)
            while length > 0:
                part = file.read(length)
                if not part:
                    raise ValueError("Changed since it was listed")
                found.append(part)
                length -= len(part)
    return b"".join(found), whole


def _groups(db):
    """Files of the same size, one size at a time. Never yields a size that only one file has."""
    group = []
    for row in db.execute(
            "SELECT f.id, f.size, f.name, f.ext, f.kind, f.modified, f.hard_link, f.cloud, f.dir_id, d.root_id, COALESCE(f.secret, d.secret) AS secret, "
            "CASE WHEN f.size < %d THEN d.name ELSE '' END AS folder, COALESCE(s.answer, 'unsure') AS answer "
            "FROM files f JOIN dirs d ON d.id = f.dir_id LEFT JOIN sorted s ON s.file_id = f.id "
            "WHERE f.size > 0 AND f.sidecar = 0 AND f.kind NOT IN ('link', 'special') ORDER BY f.size" % SMALL):
        if group and group[0]["size"] != row["size"]:
            if len(group) > 1:
                yield group
            group = []
        group.append(row)
    if len(group) > 1:
        yield group


def _same_name(group):
    """Split same-size files into those that also share a name and a date (exFAT keeps dates to 2 seconds)."""
    clusters, last = [], None
    for row in sorted(group, key=lambda r: (r["name"].lower(), r["folder"].lower(), r["modified"] or 0)):
        key = (row["name"].lower(), row["folder"].lower())
        if last and last[0] == key and row["modified"] is not None and last[1] is not None and row["modified"] - last[1] <= 2:
            clusters[-1].append(row)
        else:
            clusters.append([row])
        last = (key, row["modified"])
    return clusters


def _likely(group, named, drives):
    """
    The files in a cloud drive that are copies by name and size alone. Such a drive often keeps the day of the upload, and nothing there can be opened to compare.
    It holds only for what people make, and only where one single file here fits. Sizes that programs fill up to whole blocks, as old Word files have, say too little.
    """
    size = group[0]["size"]
    if not drives or size < WORTH_OPENING or size % 512 == 0 or not any(r["root_id"] in drives for r in group):
        return set()
    by_name = {}
    for cluster in named:
        if cluster[0]["kind"] in OF_PEOPLE and cluster[0]["ext"] not in SAME_SIZE:
            by_name.setdefault(cluster[0]["name"].lower(), []).append(cluster)
    out = set()
    for clusters in by_name.values():
        here = [c for c in clusters if any(r["root_id"] not in drives for r in c)]
        if len(clusters) > 1 and len(here) == 1:
            out |= {r["id"] for c in clusters for r in c}
    return out


def _twins(db):
    """File number -> the smallest number among the files that flat.py found to be the same."""
    above = {}

    def top(i):
        while above.setdefault(i, i) != i:
            above[i] = above[above[i]]
            i = above[i]
        return i

    for one, two in db.execute("SELECT file_id, same_as FROM matched"):
        one, two = top(one), top(two)
        above[max(one, two)] = min(one, two)
    return {i: top(i) for i in above}


def _join_twins(clusters, twin):
    """Join clusters that hold the same file, so that one of them is enough to open."""
    if not twin:
        return clusters
    joined, home = [], {}
    for cluster in clusters:
        tops = {twin[r["id"]] for r in cluster if r["id"] in twin}
        homes = []
        for t in tops:
            if t in home and not any(home[t] is h for h in homes):
                homes.append(home[t])
        if homes:
            first = homes[0]
            first += cluster
            for other in homes[1:]:
                first += other
                joined = [c for c in joined if c is not other]
                for t in [t for t, h in home.items() if h is other]:
                    home[t] = first
        else:
            first = list(cluster)
            joined.append(first)
        for t in tops:
            home[t] = first
    return joined


def _to_open(cluster, shut):
    """The one file of a cluster to open, or None when all of them must stay closed."""
    for row in cluster:
        if not row["secret"] and not row["cloud"] and row["dir_id"] not in shut:
            return row
    return None


def find_copies(job, names_only=False):
    """Copies, from names first. Opens a file only if another of the same size and ending has a different name or date, and none with `names_only`."""
    db = job.db
    job.uses_drive = False
    job.check("Comparing sizes and names")
    db.execute("CREATE INDEX IF NOT EXISTS files_size ON files (size)")
    same = flat.find(job)
    db.commit()
    db.execute("DELETE FROM matched")
    db.executemany("INSERT INTO matched VALUES (?, ?)", sorted(same))
    # Answers may have changed since the last time, so what is still waiting is chosen again. What was read stays.
    db.execute("DELETE FROM reads WHERE hash IS NULL AND failed IS NULL")
    db.commit()
    twin = _twins(db)
    waiting, shut = [], closed.by_person(job)
    for group in _groups(db):
        job.check()
        clusters = _join_twins(_same_name(group), twin)
        if len(clusters) < 2 or group[0]["size"] < WORTH_OPENING or all(r["answer"] == "theirs" for r in group):
            continue
        some_unsure = any(r["answer"] == "unsure" for r in group)
        chosen = [_to_open(c, shut) for c in clusters if some_unsure or any(r["answer"] != "theirs" for r in c)]
        by_ending = {}  # a renamed copy keeps its ending, so .jpg is never compared with .pdf
        for r in chosen:
            if r:
                by_ending.setdefault(r["ext"], []).append((r["id"],))
        for same in by_ending.values():
            if len(same) > 1:
                waiting += same
    db.executemany("INSERT OR IGNORE INTO reads (file_id) VALUES (?)", waiting)
    db.commit()
    if names_only:
        left = db.execute("SELECT COUNT(*) FROM reads WHERE hash IS NULL AND failed IS NULL").fetchone()[0]
        job.say("No file was opened. `run` without --names-only would open up to %s files, to compare them with others of the same size." % format(left, ","))
    else:
        _read_waiting(job)
    _save_groups(job)


def _read_waiting(job):
    db = job.db
    away = unplugged(db)
    waiting = ("FROM reads r JOIN files f ON f.id = r.file_id JOIN dirs d ON d.id = f.dir_id WHERE r.hash IS NULL AND r.failed IS NULL AND d.root_id %s IN (%s)")
    here, there = (waiting % (word, ",".join(map(str, away))) for word in ("NOT", ""))
    job.missed.update(r[0] for r in db.execute("SELECT DISTINCT d.root_id " + there))
    left = db.execute("SELECT COUNT(*) " + here).fetchone()[0]
    total, last = left, -1
    job.uses_drive = True
    while left:
        job.check("%s of %s files left to compare" % (format(left, ","), format(total, ",")))
        row = db.execute(  # in the order of the scan, so the drive moves little
            "SELECT f.id, f.size, f.name, f.raw_name, d.path, d.raw_path, d.root_id " + here + " AND r.file_id > ? ORDER BY r.file_id LIMIT 1", (last,)).fetchone()
        if row is None:
            break
        root = db.execute("SELECT * FROM roots WHERE id = ?", (row["root_id"],)).fetchone()
        found, whole, failed = None, None, None
        try:
            data, whole = pieces(disk_path(root["path"], row["path"], row["raw_path"], row["name"], row["raw_name"]), row["size"])
            if data.count(data[:1]) == len(data):
                failed = "Nothing but one repeated byte, so it cannot be compared"
            else:
                found = hashlib.sha256(data).digest()[:16]
        except (OSError, ValueError) as error:
            need_drive(db, root)
            failed = getattr(error, "strerror", None) or str(error)
        db.execute("UPDATE reads SET hash = ?, whole = ?, failed = ? WHERE file_id = ?", (found, whole, failed, row["id"]))
        last, left = row["id"], left - 1
    db.commit()


def _save_groups(job):
    """Write all groups in one step, so a reader sees the old ones or the new ones."""
    db = job.db
    rows, twin = [], _twins(db)
    drives = {r[0] for r in db.execute("SELECT root_id FROM joined WHERE source LIKE ?", (cloud.SOURCE + "%",))}
    for group in _groups(db):
        job.check()
        found, ids = {}, [r["id"] for r in group]
        for at in range(0, len(ids), 500):
            some = ids[at:at + 500]
            for r in db.execute("SELECT file_id, hash, whole FROM reads WHERE hash IS NOT NULL AND file_id IN (%s)" % ",".join("?" * len(some)), some):
                found[r["file_id"]] = (r["hash"], r["whole"])
        # Join files that share a name and date, a fingerprint, or a place on the disk.
        above = {i: i for i in ids}

        def top(i):
            while above[i] != i:
                above[i] = above[above[i]]
                i = above[i]
            return i

        first_with, times = {}, {}
        named = _same_name(group)
        likely = _likely(group, named, drives)
        for number, cluster in enumerate(named):
            for r in cluster:
                keys = [("name", number)]
                if r["id"] in found:
                    keys.append(("hash", found[r["id"]][0]))
                if r["id"] in twin:
                    keys.append(("order", twin[r["id"]]))
                if r["hard_link"]:
                    keys.append(("link", r["hard_link"]))
                if r["id"] in likely:
                    keys.append(("likely", r["name"].lower()))
                for key in keys:
                    times[key] = times.get(key, 0) + 1
                    one, two = top(first_with.setdefault(key, r["id"])), top(r["id"])
                    above[max(one, two)] = min(one, two)
        sizes = {}
        for i in ids:
            sizes[top(i)] = sizes.get(top(i), 0) + 1
        name_of = {r["id"]: number for number, cluster in enumerate(named) for r in cluster}
        for r in group:
            if sizes[top(r["id"])] < 2:
                continue
            alone = times[("name", name_of[r["id"]])] < 2
            evidence = "order" if r["id"] in twin and alone else "likely" if r["id"] in likely and alone else "name"
            if r["id"] in found and times[("hash", found[r["id"]][0])] > 1:
                evidence = "whole" if found[r["id"]][1] else "parts"
            elif r["hard_link"] and times[("link", r["hard_link"])] > 1:
                evidence = "whole"
            rows.append((r["id"], top(r["id"]), evidence))
    db.commit()
    db.execute("DELETE FROM copies")
    db.executemany("INSERT INTO copies VALUES (?, ?, ?)", rows)
    db.commit()
    job.say("Found %s files that have copies." % format(len(rows), ","))


def git_owner(url):
    """'host/owner/project' from any git address, without a name or password that may be inside it."""
    url = re.sub(r"^[a-z+]+://", "", url)
    url = url.rpartition("@")[2].replace(":", "/", 1)
    return re.sub(r"\.git/?$", "", url).strip("/")


def look(job):
    """Open the few small files that tell where something came from: git settings, and a Mac's notes on downloads."""
    db, shut = job.db, closed.by_person(job)
    job.uses_drive = True
    todo = [r[0] for r in db.execute(
        "SELECT f.id, f.dir_id FROM files f JOIN dirs d ON d.id = f.dir_id LEFT JOIN sorted s ON s.file_id = f.id "
        "LEFT JOIN looked l ON l.file_id = f.id "
        "WHERE l.file_id IS NULL AND (f.name = 'config' AND f.size < 65536 AND d.name = '.git' OR f.name = '.git' AND f.size < 4096 OR "
        "f.name = 'index' AND f.size < 100000000 AND (d.name = '.git' OR d.path LIKE '%.git/worktrees/%' OR d.path LIKE '%.git/modules/%')) AND f.cloud = 0 "
        "AND f.kind != 'link' AND (COALESCE(s.answer, '') != 'theirs' OR f.name = '.git') AND d.secret IS NULL") if r[1] not in shut]
    todo += [r[0] for r in db.execute(
        "SELECT f.id, f.dir_id FROM files o JOIN sorted s ON s.file_id = o.id AND s.answer = 'unsure' "
        "JOIN dirs d ON d.id = o.dir_id JOIN files f ON f.dir_id = o.dir_id AND f.name = '._' || o.name "
        "LEFT JOIN looked l ON l.file_id = f.id "
        "WHERE l.file_id IS NULL AND f.sidecar = 1 AND f.cloud = 0 AND f.kind != 'link' AND o.sidecar = 0 "
        "AND f.secret IS NULL AND d.secret IS NULL") if r[1] not in shut]
    todo.sort()
    away = unplugged(db)
    if away:
        lies = {i: db.execute("SELECT d.root_id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.id = ?", (i,)).fetchone()[0] for i in todo}
        job.missed.update(away & set(lies.values()))
        todo = [i for i in todo if lies[i] not in away]
    for at, file_id in enumerate(todo):
        job.check("%s of %s small notes left to read" % (format(len(todo) - at, ","), format(len(todo), ",")))
        row = db.execute("SELECT f.name, f.raw_name, f.size, f.sidecar, d.path, d.raw_path, d.root_id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.id = ?", (file_id,)).fetchone()
        root = db.execute("SELECT * FROM roots WHERE id = ?", (row["root_id"],)).fetchone()
        found = {}
        try:
            path = disk_path(root["path"], row["path"], row["raw_path"], row["name"], row["raw_name"])
            if row["name"] == "index":
                check_file(path, row["size"])
                with os.fdopen(open_quietly(path), "rb") as file:
                    found = {"tracked": projects.tracked(file.read())}
                db.execute("INSERT OR REPLACE INTO looked VALUES (?, ?)", (file_id, json.dumps(found)))
                continue
            data, _ = pieces(path, row["size"])
            if row["name"] == ".git":
                way = re.match(rb"gitdir: *([^\r\n]+)", data)
                found = {"gitdir": way[1].decode("utf-8", "replace").strip()} if way else {}
            elif row["sidecar"]:
                hosts = HOST.findall(data) if b"kMDItemWhereFroms" in data else []
                found = {"downloaded": bool(hosts) or b"com.apple.quarantine" in data,
                         "hosts": sorted({h.decode().lower().rstrip("._-") for h in hosts})}
            else:
                found = {"remotes": sorted({git_owner(u) for u in GIT_URL.findall(data.decode("utf-8", "replace"))})}
        except (OSError, ValueError, IndexError) as error:
            need_drive(db, root)
            found = {"failed": getattr(error, "strerror", None) or str(error)}
        db.execute("INSERT OR REPLACE INTO looked VALUES (?, ?)", (file_id, json.dumps(found)))
    db.commit()
    job.say("Read %s small notes about where files came from." % format(len(todo), ","))
