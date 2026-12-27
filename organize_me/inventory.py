"""The inventory: one SQLite file that describes files and never holds their contents.

INVENTORY.md explains the format. Other programs should read the view `inventory`.
"""
import os
import sqlite3
from pathlib import Path

FORMAT = 1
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
  state TEXT NOT NULL,            -- pending, done, skipped, failed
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
  cloud INTEGER NOT NULL DEFAULT 0,    -- 1: only a placeholder is here, opening it would download it
  sidecar INTEGER NOT NULL DEFAULT 0,  -- 1: a Mac '._' file that belongs to the file beside it
  hard_link TEXT,                 -- same text on two rows: one file under two names
  UNIQUE (dir_id, name)
);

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
  answer TEXT NOT NULL,
  confidence REAL NOT NULL,
  reason TEXT NOT NULL,
  who TEXT NOT NULL,              -- claude or person
  UNIQUE (root_id, folder, names, who)
);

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
