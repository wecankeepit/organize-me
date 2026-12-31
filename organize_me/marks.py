"""What the person marked in the maps page: files, folders and whole groups that are theirs after all.

The page can't write to the work folder, so it saves the marks as a file, and the `marks` command takes them in. A mark says
which files it is for and what they are. The sorter applies the marks after its own rules, each time it runs, so that they also
hold for files listed later. A mark for files alike or for a whole group changes only what was set aside for the same reason.
"""
import json
from pathlib import Path

from . import inventory
from .work import Refused

FORMAT = "organize-me marks"
FILES = "organize-me-marks*.json"      # a browser adds (1) to a second one
ANSWERS = {"mine": ("mine", "person", "You marked it as yours."),
           "theirs": ("theirs", "person", "You marked it as generally downloadable."),
           "collected": ("theirs", "collected", "You keep these together.")}
COPY = "It is a copy of a file you marked as yours."
SCOPE = ("root_id", "folder", "deep", "name", "ext", "rule", "text")


def identity(db):
    """Tells one inventory from another, so that marks made in one person's maps are never taken into other ones."""
    first = db.execute("SELECT started, path FROM roots ORDER BY id LIMIT 1").fetchone()
    return "%.0f %s" % (first[0], first[1]) if first else ""


def find(db, folder=None):
    """The newest saved marks for this inventory among the downloads."""
    folder = Path(folder) if folder else Path.home() / "Downloads"
    for path in sorted(folder.glob(FILES), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            if json.loads(path.read_text("utf-8")).get("inventory") == identity(db):
                return path
        except (ValueError, AttributeError, OSError):
            continue
    raise Refused("There are no marks for these maps in %s. Ask the person to press \"Save for Claude\" in the maps page." % folder)


def _scope(m, roots):
    root, folder = m.get("root") or 0, m.get("folder") or ""
    row = (root, folder, int(bool(m.get("deep"))), m.get("name") or "", m.get("ext") or "", m.get("rule") or "", m.get("text") or "")
    if root and root not in roots or not isinstance(root, int) or not all(isinstance(x, str) for x in (row[1],) + row[3:]):
        raise ValueError("it names an unknown drive or has the wrong form")
    if not (row[3] or row[5]) or (folder or row[3] or row[4]) and not root:
        raise ValueError("it does not say which files it is for")
    return row


def save(db, text):
    """Takes in the marks of a page. Returns (marks saved, marks taken back). Nothing is saved if one of them is wrong."""
    from . import offline           # it opens nothing here, but knows modules that need this one
    try:
        raw = json.JSONDecoder().raw_decode(text[max(text.find("{"), 0):])[0]       # pasted marks begin with a line for Claude
        if raw["format"] != FORMAT:
            raise ValueError
        listed, whose, chosen, homes, clouds = raw["marks"], raw["inventory"], raw.get("selection") or [], raw.get("homes") or [], raw.get("clouds") or []
        roots = {r[0] for r in db.execute("SELECT id FROM roots")}
        rows = []
        for number, m in enumerate(listed, 1):
            try:
                if m["answer"] is not None and m["answer"] not in ANSWERS:
                    raise ValueError("the answer must be mine, theirs, collected or null")
                rows.append((_scope(m, roots), m["answer"]))
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                raise Refused("Mark %d can't be used: %s. Nothing was saved." % (number, error))
        for number, p in enumerate(chosen, 1):
            if not isinstance(p, dict) or p.get("root") not in roots or not isinstance(p.get("folder"), str) or not isinstance(p.get("name"), str) or p.get("answer") not in ("in", "out", None):
                raise Refused("Choice %d for the curated selection can't be used. Nothing was saved." % number)
        for h in homes:
            if not isinstance(h, dict) or h.get("root") not in roots or h.get("place") not in ("here", "elsewhere", None):
                raise Refused("What was said about the place of a drive can't be used. Nothing was saved.")
        for c in clouds:
            if not isinstance(c, dict) or c.get("root") not in roots or not isinstance(c.get("folder"), str) or c.get("answer") not in (offline.YES, offline.NO, None):
                raise Refused("What was said about a cloud for a folder can't be used. Nothing was saved.")
    except (ValueError, KeyError, TypeError):
        raise Refused("This isn't a file of marks from the maps page. Nothing was saved.")
    if whose != identity(db):
        raise Refused("These marks were made in the maps of another inventory. Nothing was saved.")
    same = " AND ".join("%s = ?" % c for c in SCOPE)
    for scope, answer in rows:
        if answer is None:
            db.execute("DELETE FROM marks WHERE " + same, scope)
        else:
            db.execute("INSERT OR REPLACE INTO marks (%s, answer) VALUES (?, ?, ?, ?, ?, ?, ?, ?)" % ", ".join(SCOPE), scope + (answer,))
    for p in chosen:
        db.execute("DELETE FROM picks WHERE root_id = ? AND folder = ? AND name = ?", (p["root"], p["folder"], p["name"]))
        if p["answer"]:
            db.execute("INSERT INTO picks VALUES (?, ?, ?, ?, 'person', '')", (p["root"], p["folder"], p["name"], p["answer"]))
    for h in homes:
        _home(db, h["root"], h["place"])
    for c in clouds:
        offline.note(db, c["root"], c["folder"], c["answer"])
    db.commit()
    answers = [answer for _, answer in rows] + [p["answer"] for p in chosen] + [h["place"] for h in homes] + [c["answer"] for c in clouds]
    back = sum(answer is None for answer in answers)
    return len(answers) - back, back


def _home(db, root, place):
    db.execute("DELETE FROM homes WHERE root_id = ?", (root,))
    if place:
        db.execute("INSERT INTO homes VALUES (?, ?)", (root, place))


def home(db, name, place):
    """Notes in the person's words where a drive is. `name` is that of a listed folder, its drive or its computer, as the maps show it. Returns the folders that this is about."""
    from .versions import _drive
    if place not in ("here", "elsewhere"):
        raise Refused("Say here or elsewhere after the drive's name.")
    wanted, found = {n.strip().lower() for n in (name, *name.split(" and "))}, []
    for r in db.execute("SELECT id, label, path, computer FROM roots").fetchall():
        if wanted & {str(x).lower() for x in (r["label"], r["path"], r["computer"], _drive(r["path"].replace("\\", "/"), r["computer"]))}:
            found.append(r)
    if not found:
        raise Refused("No listed folder, drive or computer is called %s." % name)
    for r in found:
        _home(db, r["id"], place)
    db.commit()
    return [r["path"] for r in found]


def _all(db):
    try:
        return db.execute("SELECT %s, answer FROM marks" % ", ".join(SCOPE)).fetchall()
    except Exception as error:      # an inventory made before there were marks, opened for reading only
        if "no such table" in str(error):
            return []
        raise


def listed(db):
    """The marks as the page writes them."""
    return [{"root": m["root_id"], "folder": m["folder"], "deep": bool(m["deep"]), "name": m["name"], "ext": m["ext"], "rule": m["rule"],
             "text": m["text"], "answer": m["answer"]} for m in _all(db)]


def _exact(m):
    """Marks for one file come first, then files alike in one folder, then the innermost folder, then whole groups."""
    return (not m["name"], m["root_id"] == 0, bool(m["deep"]), -len(m["folder"]))


def folders(db, m):
    """The numbers of the folders a mark is for."""
    where, given = "root_id = ? AND path = ?", [m["root_id"], m["folder"]]
    if m["deep"]:
        where, given = "root_id = ? AND (? = '' OR path = ? OR substr(path, 1, ?) = ?)", [
            m["root_id"], m["folder"], m["folder"], len(m["folder"]) + 1, m["folder"] + "/"]
    return [r[0] for r in db.execute("SELECT id FROM dirs WHERE " + where, given)]


def apply(db, again=False):
    """Puts the marks over the answers of the rules, the most exact mark first. What a mark has decided no other one changes.
    `again`: known.py has given some files a new reason since, and there may be marks for that one too.
    Returns the marks that no file was left for."""
    marks = sorted(_all(db), key=_exact)
    if not marks:
        return []
    db.execute("CREATE TEMP TABLE IF NOT EXISTS marked (id INTEGER PRIMARY KEY)")
    if not again:
        db.execute("DELETE FROM marked")
    idle = []
    for m in marks:
        answer, rule, text = ANSWERS[m["answer"]]
        where, given = ["file_id NOT IN (SELECT id FROM marked)"], []
        for column, value in (("name", m["name"]), ("ext", m["ext"])):
            if value:
                where.append("f.%s = ?" % column)
                given.append(value)
        if m["rule"]:
            where.append("s.answer = 'theirs' AND r.rule = ?" + (" AND r.text = ?" if m["text"] else ""))
            given += [m["rule"]] + ([m["text"]] if m["text"] else [])
        sql = ("SELECT s.file_id FROM sorted s JOIN files f ON f.id = s.file_id JOIN reasons r ON r.id = s.reason_id WHERE f.sidecar = 0 AND "
               + " AND ".join(where))
        if m["root_id"]:
            ids = [r[0] for d in folders(db, m) for r in db.execute(sql + " AND f.dir_id = ?", given + [d])]
        else:
            ids = [r[0] for r in db.execute(sql, given)]
        if not ids:
            idle.append(m)
        reason = inventory.reason_id(db, rule, text)
        db.executemany("UPDATE sorted SET answer = ?, confidence = 1, reason_id = ? WHERE file_id = ?", ((answer, reason, i) for i in ids))
        db.executemany("INSERT INTO marked VALUES (?)", ((i,) for i in ids))
    mine = inventory.reason_id(db, *ANSWERS["mine"][1:])
    db.execute("UPDATE sorted SET answer = 'mine', confidence = 1, reason_id = ? WHERE answer != 'mine' AND file_id NOT IN (SELECT id FROM marked) "
               "AND file_id IN (SELECT file_id FROM copies WHERE copy_group IN (SELECT c.copy_group FROM copies c JOIN sorted s ON s.file_id = c.file_id "
               "WHERE s.reason_id = ?))", (inventory.reason_id(db, "person", COPY), mine))
    return idle
