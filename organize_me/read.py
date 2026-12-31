"""Opens a person's files to compare them and to see where they came from. Only this file and contents.py open any.

It opens few, reads little, and only when names don't say enough."""
import hashlib
import json
import os
import re
import stat

from . import closed, cloud, flat, inventory, keys, projects, several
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
    The files in a cloud drive or on a phone that are copies by name and size alone. A cloud drive often keeps the day of the upload, a photo from a phone often gets the day when it came to the
    computer, and nothing on either can be opened to compare.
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


def _alike_in_kind(states):
    """Of (files, one of them, state), those that could be the same as another one. A copy can have another ending, but hardly another kind, unless its name says nothing."""
    if any(r["kind"] == "other" for _, r, _ in states):
        return states if len(states) > 1 else []
    count = {}
    for _, r, _ in states:
        count[r["kind"]] = count.get(r["kind"], 0) + 1
    return [s for s in states if count[s[1]["kind"]] > 1]


def _apart(clusters, read):
    """The same clusters, but where files of one were opened and differ, each content is one of its own, and so is each file that wasn't opened."""
    for c in clusters:
        if len({read[r["id"]] for r in c if r["id"] in read}) < 2:
            yield c
            continue
        parts = {}
        for r in c:
            parts.setdefault(read.get(r["id"], r["id"]), []).append(r)
        yield from parts.values()


def _waiting(clusters, read, failed, shut, drives):
    """
    [(files, one of them, "read", "open" or "away")] for the contents of one size that are worth comparing, so that no copy of the person's files is missed: also small ones, those with another ending, and those that share a size with a file on
    another computer. That one can only be opened there, so the fingerprints meet when its list comes back. Small files that are generally downloadable are left
    out, because thousands of them share each size, and so is a size that only such files have. What could not be read once is not tried again.
    """
    if all(r["answer"] == "theirs" for c in clusters for r in c):
        return []
    clusters = list(_apart(clusters, read))
    small = clusters[0][0]["size"] < WORTH_OPENING
    states = []
    for c in clusters:
        if small and all(r["answer"] == "theirs" for r in c):
            continue
        done = next((r for r in c if r["id"] in read), None)
        if not done and any(r["id"] in failed for r in c):
            continue
        here = None if done else _to_open(c, shut)
        away = None if done or here else next((r for r in c if r["cloud"] == 2 and not r["secret"] and r["root_id"] not in drives), None)
        if done or here or away:
            states.append((c, done or here or away, "read" if done else "open" if here else "away"))
    return _alike_in_kind(states)


def to_settle(db, shut, drives):
    """The numbers of files whose number of copies `copies --every` could still change, here or on the computer they are on: those worth opening, and those they would be compared with."""
    twin, out = _twins(db), set()
    read, failed = _what_was_read(db)
    for group in _groups(db):
        states = _waiting(_join_twins(_same_name(group), twin), read, failed, shut, drives)
        left = [s for s in states if s[2] != "read"]
        for s in states if left else ():
            if s[2] != "read" or any("other" in (s[1]["kind"], o[1]["kind"]) or s[1]["kind"] == o[1]["kind"] for o in left):
                out.update(r["id"] for r in s[0])
    return out


def _what_was_read(db):
    """({file: fingerprint}, the files that could not be read)"""
    return {r[0]: r[1] for r in db.execute("SELECT file_id, hash FROM reads WHERE hash IS NOT NULL")}, {r[0] for r in db.execute("SELECT file_id FROM reads WHERE failed IS NOT NULL")}


def _drives(db):
    return several.closed_here(db)


def find_copies(job, names_only=False, every=False, only_count=False):
    """
    Copies, from names first. Opens a file only if another of the same size and ending has a different name or date, and none with `names_only`.
    `every` looks further, as _waiting says, and with `only_count` it says what that would take and opens nothing.
    """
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
    more, drives = [], _drives(db)
    read, failed = _what_was_read(db) if every else ({}, ())
    for group in _groups(db):
        job.check()
        clusters = _join_twins(_same_name(group), twin)
        if every:
            more += [(r["id"], r["size"], r["root_id"]) for _, r, state in _waiting(clusters, read, failed, shut, drives) if state == "open"]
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
    if only_count:
        return _tell(job, more)
    db.executemany("INSERT OR IGNORE INTO reads (file_id) VALUES (?)", waiting + [m[:1] for m in more])
    db.commit()
    if names_only:
        left = db.execute("SELECT COUNT(*) FROM reads WHERE hash IS NULL AND failed IS NULL").fetchone()[0]
        job.say("No file was opened. `run` without --names-only would open up to %s files, to compare them with others of the same size." % format(left, ","))
    else:
        _read_waiting(job)
    _save_groups(job)


def _tell(job, more):
    """What looking further would take. On an old disk each file costs a few movements of its arm, so the number of files counts more than their size."""
    found = {}
    for _, size, root in more:
        files, bytes_ = found.get(root, (0, 0))
        found[root] = files + 1, bytes_ + min(size, 3 * PIECE)
    if not found:
        job.say("Nothing is left to compare. No file was opened.")
    for r in job.db.execute("SELECT id, path FROM roots ORDER BY id").fetchall():
        if r["id"] in found:
            files, bytes_ = found[r["id"]]
            job.say("%s: %s files to open, %.1f GB to read. About %s on an old hard disk, %s on a fast one." % (r["path"], format(files, ","), bytes_ / 1e9, _long(files / 15 + bytes_ / 60e6), _long(files / 400 + bytes_ / 400e6)))
    if found:
        job.say("No file was opened. The times are guesses. `copies --every` without --estimate does it, and can stop and go on.")


def _long(seconds):
    return "%.0f hours" % (seconds / 3600) if seconds >= 5400 else "%.0f minutes" % (seconds / 60) if seconds >= 90 else "a minute"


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


def _join(group, found, twin, drives):
    """
    [(file, its group, evidence)] for files of one size. They are joined by what is in them, then by a name and date, a place in a numbered row, or a likely copy in a
    cloud drive. What is in them wins: two that were opened and differ are never one, whatever else speaks for it. Where a sign holds for files that differ, it says
    nothing about those that weren't opened either.
    """
    hash = {i: h for i, (h, _) in found.items()}
    named = _same_name(group)
    likely = _likely(group, named, drives)
    signs = {}
    for number, cluster in enumerate(named):
        for r in cluster:
            i = r["id"]
            for strength, key in ((0, hash.get(i)), (1, r["hard_link"]), (2, number), (3, twin.get(i)), (4, r["name"].lower() if i in likely else None)):
                if key is not None:
                    signs.setdefault((strength, key), []).append(i)
    above, holds, by = {r["id"]: r["id"] for r in group}, dict(hash), {}

    def top(i):
        while above[i] != i:
            above[i] = i = above[above[i]]
        return i

    for (strength, _), files in sorted(signs.items(), key=lambda s: s[0][0]):
        if len({holds[top(i)] for i in files if top(i) in holds}) > 1:
            continue
        for i in files:
            one, two = sorted((top(files[0]), top(i)))
            if one != two:
                above[two] = one
                if two in holds:
                    holds[one] = holds[two]
        if len(files) > 1:
            for i in files:
                by.setdefault(i, strength)
    return [(i, top(i), ("whole" if found[i][1] else "parts") if by[i] == 0 else ("", "whole", "name", "order", "likely")[by[i]]) for i in above if i in by]


def _save_groups(job):
    """Write all groups in one step, so a reader sees the old ones or the new ones."""
    db = job.db
    rows, twin = [], _twins(db)
    drives = _drives(db)
    for group in _groups(db):
        job.check()
        found, ids = {}, [r["id"] for r in group]
        for at in range(0, len(ids), 500):
            some = ids[at:at + 500]
            for r in db.execute("SELECT file_id, hash, whole FROM reads WHERE hash IS NOT NULL AND file_id IN (%s)" % ",".join("?" * len(some)), some):
                found[r["file_id"]] = (r["hash"], r["whole"])
        rows += _join(group, found, twin, drives)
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
