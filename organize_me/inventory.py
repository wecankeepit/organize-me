"""The inventory: one SQLite file that describes files and never holds their contents.

INVENTORY.md explains the format. Other programs should read the view `inventory`.
"""
import os
import sqlite3
from pathlib import Path

FORMAT = 1
OLD_PLAN = "CAST(bytes * CASE WHEN bytes < 1e12 THEN 1.073741824 ELSE 1.099511627776 END AS INTEGER)"      # the first version took a GB of a plan for 1,000,000,000 bytes
FILE_NAME = "files.inventory.sqlite"  # .gitignore already refuses this name

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS roots (
  id INTEGER PRIMARY KEY,
  path TEXT NOT NULL UNIQUE,      -- the folder as this computer names it
  label TEXT NOT NULL,            -- a short name for people
  computer TEXT NOT NULL,
  started REAL NOT NULL,
  finished REAL                   -- empty until every folder has been listed
);

CREATE TABLE IF NOT EXISTS dirs (
  id INTEGER PRIMARY KEY,
  root_id INTEGER NOT NULL REFERENCES roots(id),
  parent_id INTEGER REFERENCES dirs(id),   -- empty for the root folder itself
  name TEXT NOT NULL,
  path TEXT NOT NULL,             -- from the root, with '/', and '' for the root itself
  raw_path BLOB,                  -- only when the path is not valid Unicode
  depth INTEGER NOT NULL,
  modified REAL,
  state TEXT NOT NULL,            -- pending, done, skipped, failed; and while folders are listed again: again, gone
  why TEXT,                       -- for skipped and failed
  secret TEXT,                    -- why nothing in here may be opened
  bundle_id INTEGER,              -- the outermost folder around this one that people see as one item
  bundle_kind TEXT,
  UNIQUE (parent_id, name)
);
CREATE INDEX IF NOT EXISTS dirs_pending ON dirs (root_id, id) WHERE state = 'pending';

CREATE TABLE IF NOT EXISTS files (
  id INTEGER PRIMARY KEY,
  dir_id INTEGER NOT NULL REFERENCES dirs(id),
  name TEXT NOT NULL,
  raw_name BLOB,                  -- only when the name is not valid Unicode
  ext TEXT NOT NULL,
  kind TEXT NOT NULL,
  size INTEGER,                   -- bytes; empty if it could not be read
  modified REAL,                  -- seconds since 1970, UTC
  created REAL,                   -- empty where the computer does not keep it
  secret TEXT,                    -- why it may not be opened
  cloud INTEGER NOT NULL DEFAULT 0,    -- 1: only a placeholder is here, opening it would download it; 2: on another computer
  sidecar INTEGER NOT NULL DEFAULT 0,  -- 1: a Mac '._' file that belongs to the file beside it
  hard_link TEXT,                 -- same text on two rows: one file under two names
  UNIQUE (dir_id, name)
);

-- While folders are listed again: files that are gone or changed since. Empty at the end; refresh.py explains it.
CREATE TABLE IF NOT EXISTS relisted (file_id INTEGER PRIMARY KEY, what TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS reasons (id INTEGER PRIMARY KEY, rule TEXT NOT NULL, text TEXT NOT NULL, UNIQUE (rule, text));

CREATE TABLE IF NOT EXISTS sorted (
  file_id INTEGER PRIMARY KEY REFERENCES files(id),
  answer TEXT NOT NULL,           -- mine, theirs, unsure
  confidence REAL NOT NULL,       -- 0 to 1
  reason_id INTEGER NOT NULL REFERENCES reasons(id)
);

CREATE TABLE IF NOT EXISTS copies (
  file_id INTEGER PRIMARY KEY REFERENCES files(id),
  copy_group INTEGER NOT NULL,    -- the smallest file id in the group
  evidence TEXT NOT NULL          -- name, order, parts, whole
);
CREATE INDEX IF NOT EXISTS copies_group ON copies (copy_group);

-- What the few files that were opened said. A row without an answer is still waiting to be read.
CREATE TABLE IF NOT EXISTS reads (file_id INTEGER PRIMARY KEY REFERENCES files(id), hash BLOB, whole INTEGER, failed TEXT);
-- Two files found to be the same by their place in a row of equal sizes.
CREATE TABLE IF NOT EXISTS matched (file_id INTEGER NOT NULL, same_as INTEGER NOT NULL, PRIMARY KEY (file_id, same_as)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS looked (file_id INTEGER PRIMARY KEY REFERENCES files(id), found TEXT NOT NULL);

-- Answers from Claude or the person. They hold for a folder and everything in it.
CREATE TABLE IF NOT EXISTS answers (
  id INTEGER PRIMARY KEY,
  root_id INTEGER NOT NULL REFERENCES roots(id),
  folder TEXT NOT NULL,
  names TEXT NOT NULL,            -- a pattern such as *.pdf, or * for every name
  answer TEXT NOT NULL,           -- mine, theirs, unsure, or collected: from elsewhere, but chosen and kept by the person
  confidence REAL NOT NULL,
  reason TEXT NOT NULL,
  who TEXT NOT NULL,              -- claude or person
  UNIQUE (root_id, folder, names, who)
);

-- What the person marked in the maps page; marks.py explains it. An empty column, and 0 for the root, mean any.
CREATE TABLE IF NOT EXISTS marks (
  root_id INTEGER NOT NULL,
  folder TEXT NOT NULL,
  deep INTEGER NOT NULL,          -- 1: also for every folder inside
  name TEXT NOT NULL,
  ext TEXT NOT NULL,
  rule TEXT NOT NULL,             -- only what was set aside by this rule, with this text
  text TEXT NOT NULL,
  answer TEXT NOT NULL,           -- mine, theirs, collected
  PRIMARY KEY (root_id, folder, deep, name, ext, rule, text)
) WITHOUT ROWID;

-- Files that were read whole and looked up in the public list of published files; known.py explains it.
CREATE TABLE IF NOT EXISTS proofs (
  file_id INTEGER PRIMARY KEY REFERENCES files(id),
  sha1 TEXT,                      -- so that a newer list needs no second reading
  listed INTEGER,                 -- 1 or 0; empty if it could not be read
  failed TEXT,
  sign TEXT,                      -- camera: it holds a camera's details; publisher: an album, a DOI or an ISBN; empty: neither
  was INTEGER REFERENCES reasons(id)   -- why it had been set aside, or was unsure, by the rules alone
);

-- Listed folders of other computers, taken in from their own lists; several.py explains it.
CREATE TABLE IF NOT EXISTS joined (
  root_id INTEGER PRIMARY KEY REFERENCES roots(id),
  source TEXT NOT NULL,           -- the same text: from the same list
  source_root INTEGER NOT NULL,
  path TEXT NOT NULL,             -- the folder as that computer names it
  taken REAL NOT NULL
);
-- What was learned on the other computer about its files.
CREATE TABLE IF NOT EXISTS clocks (root_id INTEGER PRIMARY KEY REFERENCES roots(id), jumps TEXT NOT NULL);    -- the time zone of the computer it lies on; see clock.py
-- When a photo was taken, as its camera wrote it; '' where it wrote nothing, empty where the file could not be read. `camera` is 2 if
-- the photo names the model of its camera, 1 if perhaps only the maker (older lists), 0 if not, and empty in rows from before this was noted. taken.py explains it.
CREATE TABLE IF NOT EXISTS taken (file_id INTEGER PRIMARY KEY REFERENCES files(id), made TEXT, failed TEXT, camera INTEGER);
CREATE TABLE IF NOT EXISTS brought (file_id INTEGER PRIMARY KEY REFERENCES files(id), facts TEXT NOT NULL);

-- Folders closed in an earlier list of this computer, by their real paths; closed.py explains it.
CREATE TABLE IF NOT EXISTS shut (path TEXT PRIMARY KEY) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS disks (root_id INTEGER PRIMARY KEY REFERENCES roots(id), disk TEXT NOT NULL);     -- what the disk under it says of itself; see disks.py
-- The room of the drive that a listed folder lies on, in bytes; space.py explains it.
CREATE TABLE IF NOT EXISTS room (
  root_id INTEGER PRIMARY KEY REFERENCES roots(id),
  pool TEXT NOT NULL,             -- the same text: folders that share one free space
  kind TEXT NOT NULL,             -- the file system, such as exfat
  total INTEGER NOT NULL,
  free INTEGER NOT NULL,
  block INTEGER NOT NULL,         -- a file takes up whole blocks of this size
  listed INTEGER NOT NULL,        -- in the listed files of this folder
  taken INTEGER NOT NULL,         -- what those take up in whole blocks
  measured REAL NOT NULL          -- seconds since 1970, UTC
);

-- The processors and graphics of the computer that a listed folder is on; power.py explains it.
CREATE TABLE IF NOT EXISTS machines (root_id INTEGER PRIMARY KEY REFERENCES roots(id), facts TEXT NOT NULL);
-- The room in a cloud drive that the person pays for or gets, in bytes, as they said.
CREATE TABLE IF NOT EXISTS plans (
  root_id INTEGER PRIMARY KEY REFERENCES roots(id),
  bytes INTEGER NOT NULL,
  used INTEGER,                   -- in use in all, with mail, photos and what else counts; empty if they didn't say
  said REAL                       -- when, in seconds since 1970, UTC
);

-- Where the drive under a listed folder is, as the person said: here, or elsewhere, so that a fire here would leave it. Without a row it is here, and a cloud drive elsewhere.
CREATE TABLE IF NOT EXISTS homes (root_id INTEGER PRIMARY KEY REFERENCES roots(id), place TEXT NOT NULL);

-- Folders whose names Claude looked over before a copy in a cloud was suggested: go, or hold for a doubtful one (loose: only the files directly in it, free: an ordinary one inside), which waits for the person's word in `clouds`; cloudlook.py explains it.
CREATE TABLE IF NOT EXISTS cloud_looks (root_id INTEGER REFERENCES roots(id), folder TEXT, answer TEXT NOT NULL, why TEXT, kind TEXT, PRIMARY KEY (root_id, folder)) WITHOUT ROWID;
-- What the person said about a whole kind of doubtful things: yes for a folder that they were asked about, or no for all of the kind, with root 0 and no folder.
CREATE TABLE IF NOT EXISTS cloud_kinds (kind TEXT, root_id INTEGER, folder TEXT, answer TEXT NOT NULL, PRIMARY KEY (kind, root_id, folder)) WITHOUT ROWID;

-- What the person said about copies in a cloud, for a folder and all in it: yes or no. Without a row, offline.py says which files are kept from clouds.
CREATE TABLE IF NOT EXISTS clouds (root_id INTEGER REFERENCES roots(id), folder TEXT, answer TEXT NOT NULL, PRIMARY KEY (root_id, folder)) WITHOUT ROWID;

-- What kind of drive a listed folder lies on; media.py explains it.
CREATE TABLE IF NOT EXISTS media (
  root_id INTEGER PRIMARY KEY REFERENCES roots(id),
  kind TEXT NOT NULL,             -- solid, spins, or '' when nobody knows
  link TEXT NOT NULL,             -- nvme, inside, thunderbolt, usb, slow usb, card, network, or ''
  how TEXT NOT NULL               -- who says so: system, measured, person
);

-- Files that Claude or the person put into the curated selection, or took out of it.
CREATE TABLE IF NOT EXISTS picks (
  root_id INTEGER NOT NULL,
  folder TEXT NOT NULL,
  name TEXT NOT NULL,
  answer TEXT NOT NULL,           -- in, out
  who TEXT NOT NULL,              -- claude or person
  reason TEXT NOT NULL,
  PRIMARY KEY (root_id, folder, name)
) WITHOUT ROWID;

-- What the person said about places that aren't linked; covered.py explains it.
CREATE TABLE IF NOT EXISTS places (
  computer TEXT NOT NULL,
  place TEXT NOT NULL,            -- in the person's words, or a folder
  state TEXT NOT NULL,            -- later, out
  source TEXT NOT NULL,           -- as in joined; '' when it was said here
  PRIMARY KEY (computer, place)
) WITHOUT ROWID;

CREATE VIEW IF NOT EXISTS inventory AS
SELECT f.id, r.id AS root_id, r.label AS root, r.computer,
       CASE WHEN d.path = '' THEN f.name ELSE d.path || '/' || f.name END AS path,
       d.path AS folder, f.dir_id, f.name, f.ext, f.kind, f.size, f.modified, f.created,
       COALESCE(f.secret, d.secret) AS secret, f.cloud, f.sidecar, f.hard_link,
       d.bundle_id, b.path AS bundle, d.bundle_kind,
       COALESCE(s.answer, 'unsure') AS answer, COALESCE(s.confidence, 0) AS confidence,
       n.rule, n.text AS reason, c.copy_group, c.evidence AS copy_evidence
FROM files f
JOIN dirs d ON d.id = f.dir_id
JOIN roots r ON r.id = d.root_id
LEFT JOIN dirs b ON b.id = d.bundle_id
LEFT JOIN sorted s ON s.file_id = f.id
LEFT JOIN reasons n ON n.id = s.reason_id
LEFT JOIN copies c ON c.file_id = f.id;
"""


def connect(path, write=False):
    """Open an inventory. Reading never changes it; only one program should write at a time."""
    path = Path(path)
    if path.is_dir():
        path = path / FILE_NAME
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(path), timeout=60)
        # TRUNCATE never deletes a file, which some shared folders refuse, and needs no shared memory, unlike WAL.
        db.execute("PRAGMA journal_mode = TRUNCATE")
        db.executescript(SCHEMA)
        if "camera" not in {r[1] for r in db.execute("PRAGMA table_info(taken)")}:           # a list from before
            db.execute("ALTER TABLE taken ADD COLUMN camera INTEGER")
        if "kind" not in {r[1] for r in db.execute("PRAGMA table_info(cloud_looks)")}:
            db.execute("ALTER TABLE cloud_looks ADD COLUMN kind TEXT")
        if "used" not in {r[1] for r in db.execute("PRAGMA table_info(plans)")}:
            for column in ("used INTEGER", "said REAL"):
                db.execute("ALTER TABLE plans ADD COLUMN %s" % column)
            db.execute("UPDATE plans SET bytes = %s" % OLD_PLAN)
        db.execute("INSERT OR IGNORE INTO meta VALUES ('format', ?)", (str(FORMAT),))
        db.commit()
    else:
        if not path.exists():
            raise FileNotFoundError("There is no inventory at %s yet." % path)
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=60)
    db.execute("PRAGMA temp_store = MEMORY")  # never spill onto another disk
    db.row_factory = sqlite3.Row
    found = db.execute("SELECT value FROM meta WHERE key = 'format'").fetchone()[0]
    if int(found) != FORMAT:
        db.close()
        raise ValueError("This inventory has format %s and this program reads format %d." % (found, FORMAT))
    return db


def text_of(name):
    """A name as storable text, plus its raw bytes when the text cannot hold it exactly."""
    try:
        name.encode("utf-8")
        return name, None
    except UnicodeEncodeError:
        raw = os.fsencode(name)
        return raw.decode("utf-8", "backslashreplace"), raw


def reason_id(db, rule, text):
    db.execute("INSERT OR IGNORE INTO reasons (rule, text) VALUES (?, ?)", (rule, text))
    return db.execute("SELECT id FROM reasons WHERE rule = ? AND text = ?", (rule, text)).fetchone()[0]


def folder_facts(name, path, parent=None):
    """(secret, bundle kind) for a folder. A parent's answers hold for everything below it."""
    from . import naming
    secret = (parent["secret"] if parent else None) or naming.secret_dir(path)
    bundle = (parent["bundle_kind"] if parent else None) or naming.bundle_kind(name)
    return secret, bundle
