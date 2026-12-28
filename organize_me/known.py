"""Is a file published? Its fingerprint tells, without a word to anyone about what the person has.

A public list of published files is downloaded once: CIRCL hashlookup's Bloom filter, about 1 GB, free under CC BY 4.0. It holds the SHA-1
fingerprints of some 300 million files: NIST's National Software Reference Library, common Windows builds and several Linux systems. Files are looked
up in that copy, on this computer. Whoever serves the list learns that somebody downloaded it and nothing else.

A fingerprint means reading a file whole, so few files are read, through gates. First those that look most personal: a match there changes most.
Then a few picked by chance from each folder of 100 files or more. Only where the answers differ are the folders inside checked too.
Lists hold programs and systems, hardly any pictures or music. So of a large folder of those, some files picked by chance are also looked into for signs: the
details that a camera writes point to the person's own, an album, a DOI or an ISBN to a publisher. These signs change no answer. The maps page shows them, and
files with a camera's details go to the top of the ones to look at.

A file on the list is proven. One that is not on it may still be published, because no list holds everything, so that changes nothing.
"""
import hashlib
import math
import mmap
import os
import random
import sqlite3
import struct
import urllib.error
import urllib.request
from array import array
from pathlib import Path

from . import closed, inventory
from .scan import disk_path, need_drive
from .work import Refused, folder_size

URL = "https://cra.circl.lu/hashlookup/hashlookup-full.bloom"
FILE_NAME = "published.bloom"
SMALLEST, LARGEST = 1024, 16 * 1000 * 1000       # tiny files match by accident; large ones cost too much to read
LEAST = 100                                     # a folder with fewer files is not worth three readings
STRONG = 0.85
MADE_BY_PEOPLE = ("photo", "video", "audio", "document", "sheet", "slides", "design", "email", "contacts", "archive")
LISTED = ("listed", "Its fingerprint is on a public list of published files.")
COPY = ("listed copy", "It is a copy, by name, size and date, of a file on a public list of published files.")
BACKED = ("backed", "Nearly all files checked around it are on a public list of published files.")


class Published:
    """The list on disk, in the format of DCSO's bloom library. It is never loaded whole."""

    PRIME, STEP = 18446744073709551557, 18446744073709550147

    def __init__(self, path):
        with open(path, "rb") as file:
            head = file.read(48)
            if len(head) < 48:
                raise ValueError("The list of published files is damaged. Run `known get` again.")
            version, self.capacity, self.wrong, self.hashes, self.bits, self.count = struct.unpack("<QQdQQQ", head)
            if version & 0xFF != 1 or not 1 <= self.hashes <= 64 or not self.bits or os.fstat(file.fileno()).st_size < 48 + (self.bits + 63) // 64 * 8:
                raise ValueError("The list of published files is damaged or not finished. Run `known get` again.")
            self.map = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
        luck = random.Random(5)
        if sum(("%040X" % luck.getrandbits(160)) in self for _ in range(4000)) > 4000 * max(0.005, 10 * self.wrong):
            self.close()
            raise ValueError("The list of published files answers yes to made-up fingerprints, so it can't be trusted.")

    def __contains__(self, fingerprint):
        value = 14695981039346656037
        for byte in fingerprint.encode("ascii"):        # FNV-1
            value = value * 1099511628211 & 0xFFFFFFFFFFFFFFFF ^ byte
        value %= self.PRIME
        for _ in range(self.hashes):
            value = (value * self.STEP & 0xFFFFFFFFFFFFFFFF) % self.PRIME
            at = value % self.bits
            if not self.map[48 + (at >> 3)] >> (at & 7) & 1:
                return False
        return True

    def close(self):
        self.map.close()


def write_list(path, fingerprints, wrong=0.0001):
    """A small list of one's own, in the same format. The tests and the invented examples use it."""
    n = max(len(fingerprints), 1) + 10
    bits = math.ceil(-n * math.log(wrong) / math.log(2) ** 2)
    hashes = math.ceil(math.log(2) * bits / n)
    data = bytearray((bits + 63) // 64 * 8)
    for f in fingerprints:
        value = 14695981039346656037
        for byte in f.encode("ascii"):
            value = value * 1099511628211 & 0xFFFFFFFFFFFFFFFF ^ byte
        value %= Published.PRIME
        for _ in range(hashes):
            value = (value * Published.STEP & 0xFFFFFFFFFFFFFFFF) % Published.PRIME
            data[value % bits >> 3] |= 1 << (value % bits & 7)
    Path(path).write_bytes(struct.pack("<QQdQQQ", 1, n, wrong, hashes, bits, len(fingerprints)) + bytes(data))


def get(job, url=URL):
    """Downloads the list into the work folder. It goes on where it stopped, and stays within the folder's limit."""
    job.uses_drive = False
    path, part = job.work / FILE_NAME, job.work / (FILE_NAME + ".partial")
    row = job.db.execute("SELECT value FROM meta WHERE key = 'list.version'").fetchone()
    have = part.stat().st_size if part.exists() and row else 0
    ask = urllib.request.Request(url, headers={"User-Agent": "organize-me"})
    if have:
        ask.add_header("Range", "bytes=%d-" % have)
        ask.add_header("If-Range", row[0])      # a newer list starts again
    try:
        answer = urllib.request.urlopen(ask, timeout=60)
    except urllib.error.HTTPError as error:
        if error.code != 416:
            raise Refused("The list could not be downloaded: %s" % error)
        job.db.execute("DELETE FROM meta WHERE key = 'list.version'")
        raise Refused("The list on the server has changed. Run `known get` again.")
    except (urllib.error.URLError, OSError) as error:
        raise Refused("The list could not be downloaded: %s" % error)
    with answer:
        if getattr(answer, "status", None) != 206:
            have = 0
        version = answer.headers.get("ETag") or ""
        size = have + int(answer.headers.get("Content-Length") or 0)
        others = folder_size(job.work) - (part.stat().st_size if part.exists() else 0)
        if others + size > job.limit * 0.95:
            raise Refused("The list takes %.1f GB, and the work folder may hold %s GB. Allow more with --max-gb." % (size / 1e9, job.settings["max_gb"]))
        if version and not version.startswith("W/"):
            job.db.execute("INSERT OR REPLACE INTO meta VALUES ('list.version', ?)", (version,))
        else:
            job.db.execute("DELETE FROM meta WHERE key = 'list.version'")
        with open(part, "ab" if have else "wb") as file:
            try:
                while True:
                    job.check("%.0f of %.0f MB of the list of published files" % (have / 1e6, size / 1e6))
                    piece = answer.read(1 << 20)
                    if not piece:
                        break
                    file.write(piece)
                    have += len(piece)
            except OSError as error:
                raise Refused("The download broke off (%s). Run the same command to go on." % error)
    if have < size:
        raise Refused("The download broke off. Run the same command to go on.")
    Published(part).close()
    os.replace(part, path)
    job.db.execute("DELETE FROM meta WHERE key = 'list.version'")
    job.say("The list of published files is here: %.0f MB." % (have / 1e6))


# ---------------------------------------------------------------- which files to read

def needed(count, people=False):
    """How many files to read of so many. When all 20 of 20 picked by chance are listed, at least 85% of the files are, in 95 of 100 cases."""
    if people:
        return 5 if count < 300 else 10 if count < 1000 else 20
    return 3 if count < 300 else 5 if count < 3000 else 10 if count < 30000 else 20


class Unit:
    """Files of one folder that were set aside for one reason, or that no rule could place."""

    def __init__(self, folder, group, start, end, whole):
        self.folder, self.group, self.start, self.end, self.whole = folder, group, start, end, whole
        self.count = self.read = self.listed = self.camera = 0
        self.ask, self.state = [], ""


class Units:
    """The files that a check could say something about, and what the checks so far say. Made from the rules' own answers."""

    def __init__(self, db, work):
        self.db = db
        closed.recognise(db)
        self.learn()
        inside, self.dirs = {}, {}
        for d in db.execute("SELECT id, parent_id, root_id, path, secret FROM dirs ORDER BY id"):
            inside.setdefault(d["parent_id"], []).append(d["id"])
            self.dirs[d["id"]] = d
        by_person = closed.Rules(db, work).folders()
        self.shut = {i: bool(d["secret"]) or i in by_person for i, d in self.dirs.items()}           # folders whose files stay closed
        order, todo = [], list(reversed(inside.get(None, [])))
        while todo:
            order.append(todo.pop())
            todo += reversed(inside.get(order[-1], []))
        self.inside = inside
        place = {d: n for n, d in enumerate(order)}
        self.groups, codes = [None], {}         # (reason, sure, made by people)
        found = array("q"), array("I"), array("H"), array("B"), array("q")
        for r in db.execute("SELECT f.id, f.dir_id, f.size, f.kind, f.cloud, f.secret, s.answer, s.confidence, s.reason_id, n.rule FROM files f "
                            "JOIN sorted s ON s.file_id = f.id JOIN reasons n ON n.id = s.reason_id WHERE f.sidecar = 0 ORDER BY f.id"):
            code, people = 0, r["kind"] in MADE_BY_PEOPLE
            sure = r["confidence"] if r["answer"] == "theirs" else 0
            if r["answer"] != "mine" and r["rule"] not in ("person", "collected", "computer", "link", "trash", "invented") and not (people and sure >= STRONG):
                key = (r["reason_id"], sure, people)
                code = codes.get(key)
                if code is None:
                    code = codes[key] = min(len(self.groups), 65535)
                    if code == len(self.groups):
                        self.groups.append(key)
            can = code and not (r["secret"] or r["cloud"] or self.shut[r["dir_id"]]) and SMALLEST <= (r["size"] or 0) <= LARGEST
            for column, value in zip(found, (r["id"], place[r["dir_id"]], code, bool(can), r["reason_id"])):
                column.append(value)
        at = sorted(range(len(found[0])), key=found[1].__getitem__)
        self.ids, folders, self.code, self.can, self.why = (array(c.typecode, (c[i] for i in at)) for c in found)
        # Where the files of each folder begin and end, and with those of the folders inside.
        own = {}
        for n, f in enumerate(folders):
            own.setdefault(f, [n, n])[1] = n + 1
        self.own, self.span, next_ = {}, {}, len(folders)
        for f in range(len(order) - 1, -1, -1):
            first = own.get(f, [next_, next_])
            self.own[order[f]], next_ = first, first[0]
        for f in range(len(order) - 1, -1, -1):
            d = order[f]
            kids = inside.get(d, [])
            self.span[d] = [self.own[d][0], self.span[kids[-1]][1] if kids else self.own[d][1]]
        # How many files of each group a folder holds, with everything inside it.
        self.tally = {}
        for d in reversed(order):
            sums = {}
            for n in range(*self.own[d]):
                sums[self.code[n]] = sums.get(self.code[n], 0) + 1
            for k in inside.get(d, []):
                for c, count in self.tally[k].items():
                    sums[c] = sums.get(c, 0) + count
            self.tally[d] = sums
        self.key = lambda n: (self.ids[n] * 2654435761 & 0xFFFFFFFF, self.ids[n])     # an order by chance that stays the same

    def learn(self):
        """file -> (on the list, its sign); the first is empty when it could not be read."""
        self.proofs = {r["file_id"]: (r["listed"], r["sign"]) for r in self.db.execute("SELECT file_id, listed, sign FROM proofs")}

    def members(self, unit):
        return [n for n in range(unit.start, unit.end) if self.code[n] == unit.group]

    def _judge(self, unit):
        members = self.members(unit)
        unit.count = len(members)
        people = self.groups[unit.group][2]
        want = needed(unit.count, people)
        order = sorted((n for n in members if self.can[n] and self.proofs.get(self.ids[n], (0,))[0] is not None), key=self.key)[:want]
        done = [self.proofs[self.ids[n]] for n in order if self.ids[n] in self.proofs]
        unit.read, unit.listed, unit.camera = len(done), sum(d[0] for d in done), sum(d[1] == "camera" for d in done)
        waiting = [self.ids[n] for n in order if self.ids[n] not in self.proofs]
        if len(order) < 3:
            unit.state = "too few that can be read"
        elif len(done) < 3:
            unit.state, unit.ask = "open", waiting[:3 - len(done)]
        elif waiting and (unit.listed or people or unit.count >= 1000):
            unit.state, unit.ask = "open", waiting
        elif people:
            unit.state = "mixed" if 0 < unit.camera < unit.read else "looked into"
        elif not unit.listed:
            unit.state = "none listed"
        else:
            unit.state = "backed" if unit.listed >= 0.9 * unit.read else "mixed"
        return unit

    def _start(self, d, group):
        """The outermost folders that hold almost nothing but this group."""
        here = self.tally[d].get(group, 0)
        if here < LEAST:
            return
        if self.dirs[d]["parent_id"] is not None and here >= 0.95 * sum(self.tally[d].values()):
            yield Unit(d, group, *self.span[d], True)
            return
        if sum(self.code[n] == group for n in range(*self.own[d])) >= LEAST:
            yield Unit(d, group, *self.own[d], False)
        for k in self.inside.get(d, []):
            yield from self._start(k, group)

    def all(self):
        """Every unit with what is known of it. Where some of a folder's files are listed and others not, the folders inside speak for themselves."""
        todo = [u for d in self.inside.get(None, []) for c in range(1, len(self.groups)) for u in self._start(d, c)]
        while todo:
            unit = self._judge(todo.pop())
            if unit.state == "mixed" and unit.whole:
                todo += [Unit(k, unit.group, *self.span[k], True) for k in self.inside.get(unit.folder, []) if self.tally[k].get(unit.group, 0) >= LEAST]
                if sum(self.code[n] == unit.group for n in range(*self.own[unit.folder])) >= LEAST:
                    todo.append(Unit(unit.folder, unit.group, *self.own[unit.folder], False))
            yield unit


def apply(db, units):
    """Puts what the list proved over the answers of the rules. A file that a rule calls the person's is never changed."""
    listed, copy, backed = (inventory.reason_id(db, *r) for r in (LISTED, COPY, BACKED))
    # The files that only stand near listed ones come first, so that a proof can take their place.
    near = [units.ids[n] for u in units.all() if u.state == "backed" and not units.groups[u.group][2] and units.groups[u.group][1] < STRONG for n in units.members(u)]
    db.executemany("UPDATE sorted SET answer = 'theirs', confidence = 0.9, reason_id = ? WHERE file_id = ?", ((backed, i) for i in near))
    may = "answer != 'mine' AND reason_id NOT IN (SELECT id FROM reasons WHERE rule IN ('person', 'collected', 'trash'))"
    same = ("SELECT c.file_id FROM copies c WHERE c.copy_group IN (SELECT o.copy_group FROM copies o JOIN proofs p ON p.file_id = o.file_id WHERE p.listed = 1%s)%s")
    db.execute("UPDATE sorted SET answer = 'theirs', confidence = 0.9, reason_id = ? WHERE %s AND file_id IN (%s)" % (may, same % ("", "")), (copy,))
    db.execute("UPDATE sorted SET answer = 'theirs', confidence = 1, reason_id = ? WHERE %s AND (file_id IN (SELECT file_id FROM proofs WHERE listed = 1) OR file_id IN (%s))"
               % (may, same % (" AND o.evidence = 'whole'", " AND c.evidence = 'whole'")), (listed,))


# ---------------------------------------------------------------- reading them

def _fingerprint(job, path, size):
    from .read import check_file, open_quietly
    check_file(path, size)
    total, found = 0, hashlib.sha1()
    with os.fdopen(open_quietly(path), "rb", buffering=0) as file:
        while True:
            job.check()
            piece = file.read(1 << 20)
            if not piece:
                break
            total += len(piece)
            found.update(piece)
    if total != size:
        raise ValueError("Changed since it was listed")
    return found.hexdigest().upper()


def _sign_in(path, r):
    """What a picture, sound or paper says about where it is from. Only the kind of sign is kept."""
    from .contents import look_inside
    if r["kind"] not in ("photo", "audio", "document"):
        return ""
    try:
        marks, _ = look_inside(path, r["size"], r["ext"])
    except ValueError:
        return ""
    return "camera" if marks.get("camera") else "publisher" if any(marks.get(m) for m in ("album", "doi", "isbn")) else ""


def _read(job, ids, published, units):
    db, job.uses_drive = job.db, True
    chosen = set(ids)
    was = {i: why for i, why in zip(units.ids, units.why) if i in chosen}
    for at, i in enumerate(sorted(ids)):         # in the order of the scan, so the drive moves little
        job.check("%d of %d files compared with the list of published files" % (at, len(ids)))
        r = db.execute("SELECT f.name, f.raw_name, f.size, f.ext, f.kind, d.path, d.raw_path, d.root_id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.id = ?", (i,)).fetchone()
        root = db.execute("SELECT * FROM roots WHERE id = ?", (r["root_id"],)).fetchone()
        found = listed = failed = sign = None
        try:
            path = disk_path(root["path"], r["path"], r["raw_path"], r["name"], r["raw_name"])
            found = _fingerprint(job, path, r["size"])
            listed, sign = int(found in published), _sign_in(path, r)
        except (OSError, ValueError) as error:
            need_drive(db, root)
            failed = getattr(error, "strerror", None) or str(error)
        db.execute("INSERT OR REPLACE INTO proofs VALUES (?, ?, ?, ?, ?, ?)", (i, found, listed, failed, sign, was.get(i)))
    job.uses_drive = False


def _doubtful(db, units):
    """The set-aside files that look most personal, as the maps page shows them: a match there says that they aren't."""
    from . import aside
    signs = aside.Signs()
    folder = {}
    own = {r[0] for r in db.execute("SELECT DISTINCT c.copy_group FROM copies c JOIN sorted s ON s.file_id = c.file_id WHERE s.answer != 'theirs'")}
    for r in db.execute("SELECT f.id, f.name, f.ext, f.kind, f.size, f.dir_id, f.cloud, COALESCE(f.secret, d.secret) AS secret, d.path, s.confidence, n.rule, c.copy_group FROM files f "
                        "JOIN dirs d ON d.id = f.dir_id JOIN sorted s ON s.file_id = f.id JOIN reasons n ON n.id = s.reason_id LEFT JOIN copies c ON c.file_id = f.id "
                        "WHERE s.answer = 'theirs' AND f.sidecar = 0 AND n.rule NOT IN ('person', 'collected')"):
        if units.proofs.get(r["id"], (0,))[0] == 1:
            continue
        if r["copy_group"] not in own and not r["secret"] and not r["cloud"] and SMALLEST <= (r["size"] or 0) <= LARGEST:
            signs.add(r, r["rule"], r["confidence"], r["id"])
            folder[r["id"]] = r["dir_id"]
    return [d["row"] for d in signs.worst() if d["row"] not in units.proofs and not units.shut[folder[d["row"]]]]


def check(job, count, most_mb):
    """Reads up to `count` files, or so many megabytes, and stops where one more reading would change nothing."""
    from .sorter import sort_files
    path = job.work / FILE_NAME
    if not path.exists():
        raise Refused("The list of published files is not here yet. `known get` downloads it once, about 1 GB.")
    published = Published(path)
    try:
        db = job.db
        for r in db.execute("SELECT file_id, sha1 FROM proofs WHERE sha1 IS NOT NULL").fetchall():       # a newer list may know more
            db.execute("UPDATE proofs SET listed = ? WHERE file_id = ?", (int(r["sha1"] in published), r["file_id"]))
        units = sort_files(job, units=True)
        size = lambda i: db.execute("SELECT size FROM files WHERE id = ?", (i,)).fetchone()[0]  # noqa: E731
        read = used = 0
        try:
            while read < count and used < most_mb * 1e6:
                asks = _doubtful(db, units) + [i for u in sorted((u for u in units.all() if u.ask), key=lambda u: (units.groups[u.group][1] >= STRONG, -u.count)) for i in u.ask]
                chosen = []
                for i in dict.fromkeys(asks):
                    if read + len(chosen) < count and used < most_mb * 1e6 and i not in units.proofs:
                        chosen.append(i)
                        used += size(i)
                if not chosen:
                    break
                _read(job, chosen, published, units)
                read += len(chosen)
                units.learn()
        finally:
            left = [u for u in units.all() if u.ask]
            sort_files(job)
        total, hits = db.execute("SELECT COUNT(*), COALESCE(SUM(listed), 0) FROM proofs WHERE listed IS NOT NULL").fetchone()
        job.say("Read %d files, %.0f MB. Of %s read so far, %s are on the public list of published files." % (read, used / 1e6, format(total, ","), format(hits, ",")))
        job.say("%d groups of files are left to check. Run it again to go on." % len(left) if left else "The gate is reached: more reading would change nothing.")
        return read
    finally:
        published.close()
