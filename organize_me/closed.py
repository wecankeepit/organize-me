"""What stays closed: folders that the person closed with `allow FOLDER --who nobody`, keys and password stores, and what browsers keep.

Each step leaves these files out when it chooses. Behind that stands one guard: read.py asks it before any file of the person's is opened, so that
a step that forgets to leave them out is refused. The guard goes by where a file lies, not by what the step says about it.
"""
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from . import inventory, keys, naming, records

PROFILE, MAIL = "browser profile", "mail database"
SAME = " COLLATE NOCASE" if os.name == "nt" else ""        # names on Windows
KNOWN = "2"             # raise this when more kinds are known, so that older lists are looked through again

# What Chromium leaves in a profile, also inside game launchers, chat programs and others that show web pages.
CHROMIUM = {"local storage", "session storage", "gpucache", "code cache", "login data", "web data", "visited links", "secure preferences", "network persistent state",
            "transportsecurity", "shared_proto_db", "localprefs.json", "dawncache", "dawngraphitecache", "dawnwebgpucache", "local state", "service worker", "extension state"}
COMMON = {"cookies", "history", "indexeddb", "preferences", "network", "cache", "blob_storage", "databases", "top sites", "favicons", "default"}      # these count beside two of the others
FIREFOX = {"places.sqlite", "cookies.sqlite", "key4.db", "key3.db", "cert9.db", "logins.json", "formhistory.sqlite", "permissions.sqlite"}
THUNDERBIRD = {"imapmail", "global-messages-db.sqlite", "abook.sqlite"}
WEBKIT = {"localstorage", "indexeddb", "serviceworkers", "networkcache", "cachestorage", "resourceloadstatistics", "mediakeys"}
SAFARI = {"bookmarks.plist", "lastsession.plist", "topsites.plist", "history.db"}
SIGNS = CHROMIUM | COMMON | FIREFOX | THUNDERBIRD | WEBKIT | SAFARI | {"prefs.js", "webcachev01.dat"}


class Closed(ValueError):
    """This file stays closed."""


def profile(name, held):
    """Why a folder of this name that holds these names (all in small letters) is a browser's or a mail program's own, or None."""
    if len(held & CHROMIUM) >= 2 and len(held & (CHROMIUM | COMMON)) >= 3 or "local state" in held and "default" in held:
        return PROFILE
    if "prefs.js" in held and held & (FIREFOX | THUNDERBIRD):
        return MAIL if held & THUNDERBIRD else PROFILE
    if len(held & FIREFOX) >= 2 or "webcachev01.dat" in held or name in ("websitedata", "websitedatastore") and len(held & WEBKIT) >= 2 or "history.db" in held and len(held & SAFARI) >= 2:
        return PROFILE
    return None


def recognise(db):
    """
    Marks what stays closed: files by name, browser profiles by what lies in them, and what was closed by hand in an earlier list. It only adds marks and
    never takes one away. Does nothing when no folder was listed since the last time. Returns how many profiles it found.
    """
    if db.execute("SELECT 1 FROM meta WHERE key = 'profiles' AND value = ?", (KNOWN,)).fetchone():
        return 0
    found = [(why, r[0]) for r in db.execute("SELECT id, name, size FROM files WHERE secret IS NULL") for why in (naming.secret_file(r[1], r[2]),) if why]
    db.executemany("UPDATE files SET secret = ? WHERE id = ?", found)
    _mark_shut(db)
    signs, held = sorted(SIGNS), {}
    marks = ",".join("?" * len(signs))
    for rows in (db.execute("SELECT dir_id, lower(name) FROM files WHERE lower(name) IN (%s)" % marks, signs),
                 db.execute("SELECT parent_id, lower(name) FROM dirs WHERE parent_id IS NOT NULL AND lower(name) IN (%s)" % marks, signs)):
        for folder, name in rows:
            held.setdefault(folder, set()).add(name)
    count = 0
    for folder in sorted(f for f, names in held.items() if len(names) > 1):       # the outer ones have the smaller numbers
        name, secret, above, holds = db.execute("SELECT d.name, d.secret, d.parent_id, EXISTS (SELECT 1 FROM files f WHERE f.dir_id = d.parent_id AND lower(f.name) = 'local state') "
                                                "FROM dirs d WHERE d.id = ?", (folder,)).fetchone()
        why = None if secret else profile(name.lower(), held[folder])
        if why:
            db.execute("WITH RECURSIVE below(id) AS (SELECT ? UNION ALL SELECT d.id FROM dirs d JOIN below b ON d.parent_id = b.id) "
                       "UPDATE dirs SET secret = ? WHERE secret IS NULL AND id IN (SELECT id FROM below)", (above if holds else folder, why))
            count += 1
    db.execute("INSERT OR REPLACE INTO meta VALUES ('profiles', ?)", (KNOWN,))
    db.commit()
    return count


def _mark_shut(db):
    """Files that were closed one by one in an earlier list. Folders are left to Rules."""
    roots = [(r["id"], _plain(os.path.realpath(r["path"]))) for r in _own_roots(db)]
    for path in _shut(db):
        for root, real in roots:
            if _inside(path, real) and path != real:
                folder, _, name = os.path.relpath(path, real).replace(os.sep, "/").rpartition("/")
                db.execute("UPDATE files SET secret = 'closed before' WHERE secret IS NULL AND name = ?%s AND dir_id IN (SELECT id FROM dirs WHERE root_id = ? AND path = ?%s)" % (SAME, SAME), (name, root, folder))


def listing(db):
    """Call when folders or files are added to the list, so that profiles are looked for again."""
    db.execute("DELETE FROM meta WHERE key = 'profiles'")
    if guard:
        guard.forget()


@contextmanager
def readings(work):
    """The database with what was read, for looking only, or None if nothing was read yet."""
    path = Path(work) / "files.readings.sqlite"
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=60) if path.exists() else None
    try:
        yield db
    finally:
        if db:
            db.close()


def allowed(work):
    """{(root, folder): who may read}, as the person allowed it."""
    path = Path(work) / "files.readings.sqlite"
    if not path.exists():
        return {}
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=60)
    try:
        return {(r, f): who for r, f, who in db.execute("SELECT root_id, folder, who FROM allowed")}
    except sqlite3.OperationalError:
        return {}
    finally:
        db.close()


def _plain(path):
    """A path in one way of writing, without asking the disk."""
    path = str(path)
    if path.startswith("\\\\?\\") and not path.startswith("\\\\?\\UNC\\"):
        path = path[4:]
    return os.path.normcase(os.path.normpath(path))


def _place(root, folder):
    return os.path.join(root, *folder.split("/")) if folder else root


def _inside(path, folder):
    return path == folder or path.startswith(folder if folder.endswith(os.sep) else folder + os.sep)


def _own_roots(db):
    return db.execute("SELECT id, path FROM roots WHERE id NOT IN (SELECT root_id FROM joined)").fetchall()


def _shut(db):
    """What was closed in earlier lists. An older program made no such table."""
    return {r[0] for r in db.execute("SELECT path FROM shut")} if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'shut'").fetchone() else set()


class Rules:
    """What the person closed, for all listed folders. The word on the nearest folder counts, also across folders that are linked one inside the other."""

    def __init__(self, db, work):
        self.db = db
        self.roots = {r["id"]: (_plain(r["path"]), _plain(os.path.realpath(r["path"]))) for r in _own_roots(db)}
        self.said = {p: True for p in _shut(db)}
        self.others = {}            # folders of other computers
        for (root, folder), who in allowed(work).items():
            if root in self.roots:
                self.said[self.real(root, folder)] = who == "nobody"
            else:
                self.others[root, folder] = who == "nobody"
        self.known = {}

    def real(self, root, folder):
        return os.path.normcase(_place(self.roots[root][1], folder))

    def at(self, path):
        """Whether a folder on this computer was closed, by its real path."""
        way = []
        while path not in self.known:
            way.append(path)
            above = os.path.dirname(path)
            if path in self.said or above == path:
                self.known[path] = self.said.get(path, False)
                break
            path = above
        for p in way:
            self.known[p] = self.known[path]
        return self.known[path]

    def folder(self, root, folder):
        if root in self.roots:
            return self.at(self.real(root, folder))
        while (root, folder) not in self.others and folder:
            folder = folder.rpartition("/")[0]
        return self.others.get((root, folder), False)

    def folders(self):
        """The numbers of all closed folders."""
        if not self.others and not any(self.said.values()):
            return set()
        return {d["id"] for d in self.db.execute("SELECT id, root_id, path FROM dirs") if self.folder(d["root_id"], d["path"])}


def by_person(job):
    """The numbers of the folders that the person closed. Browser profiles are marked in the list on the way."""
    found = recognise(job.db)
    if found:
        job.say("Recognised %d browser profiles by what they hold. They stay closed." % found)
    return Rules(job.db, job.work).folders()


def may(secret, ext):
    """Whether a file that is secret for this reason may be opened. A mail archive is looked into only to say what it is."""
    from .contents import MAIL_ARCHIVES
    return not secret or secret == MAIL and ext in MAIL_ARCHIVES | {"eml", "emlx"}


# ---------------------------------------------------------------- what was kept before a file became secret

ABOUT = ("reads", "looked", "proofs", "taken", "brought")                 # in the list
READ = ("opened", "readings", "known", "traces", "judged", "seen", "checks", "doubted", "drawn", "outlines", "twins", "kept_back", "in_refused")       # in the readings
PACKETS = ("to-read.txt", "to-look-over.txt", "to-look-over-for-cloud.txt", "doubtful-for-cloud.txt", "to-see.txt", "to-compare.txt", "to-describe.jsonl")


def drop(job, readings=None):
    """Deletes from the work folder what was kept of files that are secret by now: pages, readings, fingerprints, pictures. `readings` is their database if it is open. Returns how many files."""
    db = job.db
    people = {r[0] for r in db.execute("SELECT f.id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.secret IN %s OR d.secret IN %s" % (records.LISTED, records.LISTED))}
    secret = {r["id"] for r in db.execute("SELECT f.id, f.ext, f.secret, d.secret AS closed FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.secret IS NOT NULL OR d.secret IS NOT NULL")
              if not (may(r["secret"], r["ext"]) and may(r["closed"], r["ext"]))}
    if not secret:
        return 0
    gone, about = forget(job, secret, readings), 0
    if gone:
        about = len(gone & people)
        if about:
            job.say("What was kept of %d files that look like records about people, or lie among them, is deleted. Use `share`, and `maps` to make the maps anew." % about)
        gone -= people
    if gone:
        job.say("%d files count as keys, saved logins or the like by now. What was kept of them is deleted. Use `share` if files were read, and `maps` to make the maps anew." % len(gone))
    return len(gone) + about


def forget(job, files, readings=None, why="Some of these files stay closed by now. Make this anew.\n"):
    """Deletes from the work folder what was kept of these files, by their numbers. Returns the numbers of those of which there was something."""
    from . import reader
    db, own, gone = job.db, None, set()
    if readings is None and (job.work / reader.FILE_NAME).exists():
        readings = own = reader.connect(job.work)
    try:
        db.execute("PRAGMA secure_delete = ON")
        for base, tables in ((db, ABOUT), (readings, READ)):
            for table in tables if base else ():
                if base.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone():
                    ids = {r[0] for r in base.execute("SELECT DISTINCT file_id FROM %s" % table)} & files
                    if table == "known":           # that a file is a health record may be known, and nothing else about it
                        ids -= {r[0] for r in base.execute("SELECT file_id, facts FROM known") if r[0] in ids and set(json.loads(r[1])) == {"type"}}
                    base.executemany("DELETE FROM %s WHERE file_id = ?" % table, [(i,) for i in ids])
                    gone |= ids
        if readings:
            for r in readings.execute("SELECT number, before FROM batches").fetchall():        # for `undo`
                before = json.loads(r["before"])
                left = {k: v for k, v in before.items() if k.startswith("puzzles ") or int(k.partition(" ")[2]) not in files}
                if len(left) < len(before):
                    readings.execute("UPDATE batches SET before = ? WHERE number = ?", (json.dumps(left), r["number"]))
            for r in readings.execute("SELECT number, shown FROM puzzles").fetchall():         # what they said rests on all files shown
                if files.intersection(json.loads(r["shown"])):
                    readings.execute("DELETE FROM puzzles WHERE number = ?", (r["number"],))
    finally:
        if own:
            own.commit()
            own.close()
    if gone:
        for i in gone:
            page = job.work / "pictures" / ("page-%d.png" % i)
            if page.exists():
                page.unlink()
        for name in PACKETS:            # made for a reader. One without these files stays
            packet = job.work / name
            if packet.exists() and gone.intersection(map(int, re.findall(r'"id": (\d+)', re.split(r"\n(?:Items|Folders):\n", packet.read_text("utf-8", "replace"))[-1]))):
                packet.write_text(why, "utf-8")
    return gone


# ---------------------------------------------------------------- the guard

guard = None            # there is one while a job runs


class Guard:
    def __init__(self, db, work):
        self.db, self.work = db, Path(work)
        self.looked, self.found = set(), 0
        self.forget()

    def forget(self):
        """The rules may have changed."""
        self.rules = None

    def _load(self):
        recognise(self.db)
        self.ids = {}
        self.rules = Rules(self.db, self.work)
        self.own = _plain(os.path.realpath(self.work))
        self.roots = sorted(((r["id"],) + self.rules.roots[r["id"]] for r in _own_roots(self.db)), key=lambda r: -len(r[1]))
        self.secret = {self.rules.real(d["root_id"], d["path"]): d["secret"] for d in self.db.execute(
            "SELECT root_id, path, secret FROM dirs WHERE secret IS NOT NULL") if d["root_id"] in self.rules.roots}

    def check(self, path):
        """Raises Closed if this file must not be opened."""
        if self.rules is None:
            self._load()
        path, name = _plain(os.path.abspath(path)), os.path.basename(path)
        for _, listed, real in self.roots:
            if _inside(path, listed):
                path = os.path.normpath(os.path.join(real, os.path.relpath(path, listed)))
                break
        else:
            path = _plain(os.path.realpath(path))
        if _inside(path, self.own):
            return                  # organize-me's own small pictures
        if not any(_inside(path, real) for _, _, real in self.roots):
            raise Closed("Not in the list, so it is not opened")
        folder = os.path.dirname(path)
        if self.rules.at(path):
            raise Closed("In a folder that the person closed")
        if not may(self.secret.get(folder), naming.extension(name)) or not may(naming.secret_file(name), naming.extension(name)):
            raise Closed("Never opened")
        row = self._row(path)
        if row and not may(row["secret"], naming.extension(name)):
            raise Closed("Never opened")
        return row

    def _row(self, path):
        """The file's own row in the list, by its real path."""
        folder, name = os.path.split(path)
        if folder not in self.ids:
            self.ids[folder] = [r["id"] for root, _, real in self.roots if _inside(folder, real)
                                for r in self.db.execute("SELECT id FROM dirs WHERE root_id = ? AND path = ?" + SAME, (root, "" if folder == real else os.path.relpath(folder, real).replace(os.sep, "/")))]
        rows = [r for d in self.ids[folder] for r in self.db.execute("SELECT id, secret, ext FROM files WHERE dir_id = ? AND name = ?" + SAME, (d, inventory.text_of(name)[0]))]
        return next((r for r in rows if r["secret"]), rows[0] if rows else None)

    def asks(self, path):
        """Whether the first bytes of this file are still to be looked at."""
        row = self.check(path)
        return bool(row) and not row["secret"] and row["id"] not in self.looked

    def told(self, path, head):
        """Judges a file by its first bytes. One that turns out to be a key or a saved login is marked in the list and stays closed from now on."""
        row = self.check(path)
        self.looked.add(row["id"])
        why = keys.tells(head, row["ext"])
        if why:
            self.db.execute("UPDATE files SET secret = ? WHERE id = ? AND secret IS NULL", (why, row["id"]))
            self.found += 1
            raise Closed("Never opened")


def check(path):
    if guard:
        guard.check(path)


# ---------------------------------------------------------------- a new list

def _of(work):
    """The real paths of what was closed in another work folder on this computer: by the person, or by hand in the list itself."""
    db = inventory.connect(work)
    try:
        roots = {r["id"]: _plain(os.path.realpath(r["path"])) for r in _own_roots(db)}
        found = _shut(db)
        for d in db.execute("SELECT d.root_id, d.path FROM dirs d LEFT JOIN dirs a ON a.id = d.parent_id WHERE d.secret IS NOT NULL AND a.secret IS NULL"):
            if d["root_id"] in roots and not naming.secret_dir(_place(roots[d["root_id"]], d["path"])):
                found.add(os.path.normcase(_place(roots[d["root_id"]], d["path"])))
        for f in db.execute("SELECT f.name, f.size, d.root_id, d.path FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.secret IS NOT NULL AND d.secret IS NULL"):
            if f["root_id"] in roots and not naming.secret_file(f["name"], f["size"]):       # by hand, or by its first bytes
                found.add(os.path.normcase(os.path.join(_place(roots[f["root_id"]], f["path"]), f["name"])))
        for (root, folder), who in allowed(work).items():
            if root in roots:
                at = os.path.normcase(_place(roots[root], folder))
                found.add(at) if who == "nobody" else found.discard(at)
        return found
    finally:
        db.close()


def carry(job, older=None):
    """Keeps closed in a new list what is closed in the lists of the work folders beside this one, and in `older`. Returns how many folders."""
    here = job.work.resolve()
    beside = [Path(older)] if older else []
    try:
        beside += [p for p in [here.parent, *here.parent.iterdir()] if p != here and (p / inventory.FILE_NAME).is_file()]
    except OSError:
        pass
    before = job.db.execute("SELECT COUNT(*) FROM shut").fetchone()[0]
    for work in beside:
        try:
            job.db.executemany("INSERT OR IGNORE INTO shut VALUES (?)", [(p,) for p in sorted(_of(work))])
        except (OSError, ValueError, sqlite3.Error) as error:
            if older and work == Path(older):
                raise
            job.say("The list in %s could not be read, so what was closed there is not known here: %s" % (work, error))
    count = job.db.execute("SELECT COUNT(*) FROM shut").fetchone()[0] - before
    job.db.commit()
    if guard:
        guard.forget()
    if count:
        job.say("%d folders and files that were closed in an earlier list stay closed here." % count)
    return count
