"""What the rules could not sort, folder by folder, for Claude to answer without opening a file."""
import json
import re

from .work import Refused


def shape(name):
    """roll01 and roll02 are both roll#."""
    return re.sub(r"\d+", "#", name)


def questions(db, limit=40, root_id=None):
    """
    The folders with the most unsure files. A folder whose files are all unsure speaks for everything inside it, and
    folders side by side whose names differ only in a number are one question.
    """
    dirs = {d["id"]: d for d in db.execute("SELECT id, root_id, parent_id, path, name FROM dirs")}
    unsure, other, size = {}, {}, {}
    for dir_id, answer, count, total in db.execute(
            "SELECT f.dir_id, COALESCE(s.answer, 'unsure'), COUNT(*), SUM(f.size) FROM files f LEFT JOIN sorted s ON s.file_id = f.id "
            "LEFT JOIN reasons r ON r.id = s.reason_id WHERE COALESCE(r.rule, '') != 'computer' GROUP BY 1, 2"):
        if answer == "unsure":
            unsure[dir_id], size[dir_id] = count, total or 0
        else:
            other[dir_id] = other.get(dir_id, 0) + count
    all_unsure, all_other, all_size = dict(unsure), dict(other), dict(size)
    for i in sorted(dirs, reverse=True):  # children come after their parents
        up = dirs[i]["parent_id"]
        if up:
            for table in (all_unsure, all_other, all_size):
                if table.get(i):
                    table[up] = table.get(up, 0) + table[i]
    alike = {}
    for i, d in dirs.items():
        if root_id and d["root_id"] != root_id:
            continue
        up = d["parent_id"]
        if all_unsure.get(i) and not all_other.get(i):
            if up is None or all_other.get(up):
                key = (up, shape(d["name"]), True) if up and "#" not in d["name"] else (i,)
                alike.setdefault(key, []).append((all_unsure[i], all_size.get(i, 0), i, True))
        elif unsure.get(i):
            alike.setdefault((i,), []).append((unsure[i], size[i], i, False))
    found = sorted(alike.values(), key=lambda q: (-sum(x[0] for x in q), -sum(x[1] for x in q), q[0][2]))
    result, asked = [], {}  # asked: folder -> its question
    for some in found[:limit]:
        d, whole = dirs[some[0][2]], some[0][3]
        together = len(some) > 1
        path = d["path"]
        if together:
            above = path.rpartition("/")[0]
            path = (above + "/" if above else "") + shape(d["name"])
        q = {"root": d["root_id"], "folder": path,
             "covers": "everything inside" if whole else "only the unsure files directly in it",
             "files": sum(x[0] for x in some), "bytes": sum(x[1] for x in some), "endings": {}, "names": [], "why": {}}
        if together:
            q["folders"] = len(some)
        result.append(q)
        for x in some:
            asked[x[2]] = (q, whole)
    for i in sorted(dirs):  # a folder inside a question that covers everything belongs to it
        up = asked.get(dirs[i]["parent_id"])
        if i not in asked and up and up[1]:
            asked[i] = up
    # One pass over the unsure files answers all questions at once.
    each = {}
    for name, ext, dir_id, text in db.execute(
            "SELECT f.name, f.ext, f.dir_id, r.text FROM files f JOIN dirs d ON d.id = f.dir_id LEFT JOIN sorted s ON s.file_id = f.id "
            "LEFT JOIN reasons r ON r.id = s.reason_id WHERE COALESCE(s.answer, 'unsure') = 'unsure' AND COALESCE(f.secret, d.secret) IS NULL "
            "ORDER BY f.id"):
        if dir_id not in asked:
            continue
        q = asked[dir_id][0]
        q["endings"][ext or "none"] = q["endings"].get(ext or "none", 0) + 1
        if text:
            q["why"][text] = q["why"].get(text, 0) + 1
        if len(q["names"]) < 12 and each.get(dir_id, 0) < (4 if "folders" in q else 12):
            each[dir_id] = each.get(dir_id, 0) + 1
            q["names"].append(name)
    for q in result:
        q["endings"] = dict(sorted(q["endings"].items(), key=lambda e: -e[1])[:8])
        q["why"] = sorted(q["why"], key=lambda text: -q["why"][text])[:3]
    return {"unsure_files": sum(unsure.values()), "folders": len(found), "questions": result}


def _folders_named(db, root, path):
    """The folder, or the folders side by side that a question named together, such as photos/roll#."""
    if db.execute("SELECT 1 FROM dirs WHERE root_id = ? AND path = ?", (root, path)).fetchone():
        return [path]
    above, _, name = path.rpartition("/")
    if "#" not in name:
        return []
    return [r["path"] for r in db.execute(
        "SELECT d.path, d.name FROM dirs d JOIN dirs p ON p.id = d.parent_id WHERE p.root_id = ? AND p.path = ?", (root, above))
        if shape(r["name"]) == name]


def divided(counts):
    """Has a folder been sorted into the person's own files and others, both in some number? {answer: files}"""
    own, other = counts.get("mine", 0), counts.get("theirs", 0)
    return min(own, other) >= 20 and min(own, other) >= 0.02 * (own + other)


def _is_divided(db, root, folder):
    """Counts only the files that lie directly in the folder: folders inside it may well differ from each other."""
    return divided(dict(db.execute("SELECT s.answer, COUNT(*) FROM sorted s JOIN files f ON f.id = s.file_id JOIN dirs d ON d.id = f.dir_id "
                                   "WHERE d.root_id = ? AND d.path = ? GROUP BY 1", (root, folder)).fetchall()))


def add_answers(db, lines, who="claude"):
    """Each line is JSON: folder, answer, reason, and if wanted root, names (*.pdf) and confidence."""
    if who not in ("claude", "person"):
        raise Refused("Answers come from claude or person.")
    roots = [r[0] for r in db.execute("SELECT id FROM roots")]
    rows = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            a = json.loads(line)
            root = a.get("root") or (roots[0] if len(roots) == 1 else None)
            confidence = float(a.get("confidence", 1.0 if who == "person" else 0.8))
            row = (root, a["folder"].strip("/"), a.get("names") or "*", a["answer"], confidence, a.get("reason", "") if a["answer"] == "forget" else a["reason"], who)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise Refused("Line %d could not be read (%s). Nothing was saved." % (number, error))
        if row[3] not in ("mine", "theirs", "unsure", "collected", "forget") or not 0 <= confidence <= 1:
            raise Refused("Line %d needs an answer of mine, theirs, unsure, collected or forget and a confidence of 0 to 1. Nothing was saved." % number)
        folders = _folders_named(db, root, row[1])
        if not folders:
            raise Refused("Line %d names a folder that is not in the inventory: %s. Nothing was saved." % (number, row[1]))
        if who == "claude" and row[2] == "*" and row[3] not in ("unsure", "forget"):
            for folder in folders:
                if _is_divided(db, root, folder):
                    raise Refused("Line %d gives one answer for a mixed folder that is already sorted into the person's own files and others: %s. Say with names, "
                                  "such as 01*.jpg, which files it is about. Nothing was saved." % (number, folder or "the top folder"))
        rows += [(root, folder) + row[2:] for folder in folders]
    # "forget" takes back an earlier answer for the same folder and names, so that the rules decide again.
    db.executemany("DELETE FROM answers WHERE root_id = ? AND folder = ? AND names = ? AND who = ?", [r[:3] + r[-1:] for r in rows if r[3] == "forget"])
    db.executemany("INSERT OR REPLACE INTO answers (root_id, folder, names, answer, confidence, reason, who) VALUES (?, ?, ?, ?, ?, ?, ?)", [r for r in rows if r[3] != "forget"])
    db.commit()
    return len(rows)
