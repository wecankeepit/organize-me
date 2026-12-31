"""Which files are suggested for no cloud until the person says so: what stays closed, what looks like records about other people, and papers about identity, tax, bank and insurance.

A copy in a cloud goes to another company, and nobody can take it back for sure. So keys, passwords, messages, records about patients, pupils, clients or employees, and all that the person closed
need their second copy on a drive that is kept elsewhere. That Claude may read a folder doesn't mean that a cloud may have it: the person's word about clouds is a separate one, for a
folder and all in it. Papers of the last kind stay open to Claude; papers.py knows them. The nearest word counts. Copies of one file have one answer, and in doubt it is no.
Files are judged by their names, their folders and by what was read. In a file that nobody has read, such records can be missed.
"""
import json
import re

from . import closed, cloudlook, others, papers, records, several
from .work import Refused

FREE, KEYS, MAIL, PEOPLE, CLOSED, OTHERS, SAID, PAPERS, DOUBTED = range(9)
YES, NO = "yes", "no"
# In a folder's name these mean other people's work. The other words of others.py, such as "reviews" or "internal", are only a reason to look first.
_PEOPLE = re.compile("(?i)" + others._EDGE % (r"patients?|students?|pupils?|clients?|applicants?|candidates?|personnel|human resources|hr|employees?|payroll|confidential|"
                     r"medical records?|health records?|patienten|mitarbeiter|clientes|alumnos|empleados|\u00e9l\u00e8ves|employ\u00e9s"))
_IN_NAME = re.compile(r"(?i)patient|mrn|(?:record|note|report|chart|histor|case|summar|dictation)")          # quick: all that records.named finds has one of these


def _why(secret):
    return FREE if not secret else PEOPLE if secret in records.KINDS else MAIL if secret in ("mail database", "message database") else KEYS


def _rows(db, sql):
    return db.execute(sql).fetchall()


def _folders(db, work):
    """{folder number: why} for all folders with a reason of their own or from one above."""
    said = closed.allowed(work)
    held, opened, looked = closed.Rules(db, work).folders(), set(), {}
    with closed.readings(work) as kept:
        if kept and several.has(kept, "trusted"):       # records that may be read are still records
            opened = {tuple(r) for r in _rows(kept, "SELECT root_id, folder FROM trusted")}
        if kept and several.has(kept, "looked_over"):
            looked = {(r[0], r[1]): r[2] for r in _rows(kept, "SELECT root_id, folder, answer FROM looked_over")}
    out, known, who = {}, {}, {}
    for id, up, root, path, name, secret in _rows(db, "SELECT id, parent_id, root_id, path, name, secret FROM dirs ORDER BY depth, id"):
        who[id] = said.get((root, path), who.get(up))
        answer = looked.get((root, path))
        why = _why(secret) or (PEOPLE if (root, path) in opened else OTHERS if answer == "hold" else FREE)
        if not why and answer != "go" and path and (_PEOPLE.search(others._name(name)) or records.named(name)):
            why = PEOPLE
        why = why or known.get(up, FREE)
        if why:
            known[id] = why
        if why or id in held or who[id] == "computer":          # not handed down: the person may have opened a folder further down again
            out[id] = why or CLOSED
    return out


def _of_look(db, labelled, why):
    """Adds what is doubtful by its name: the folders that Claude named, with all below them, and applications, contracts and budgets, which papers.asked() knows. `labelled.cloud_doubts` says why and where."""
    held, answers, freed_folders, loose, inside, about = cloudlook.held(db), cloudlook.Answers(db), cloudlook.freed(db), {}, {}, {}
    for id, up, root, path, name in _rows(db, "SELECT id, parent_id, root_id, path, name FROM dirs ORDER BY depth, id"):
        found, own = inside.get(up) if (root, path) not in freed_folders else None, held.get((root, path))
        if not found and own:
            if own[1]:
                loose[id] = own[0], (root, path)
            else:
                found = own[0], (root, path)
        if found:
            inside[id] = found
        kind = papers.asked(name, True) if path else ""
        about[id] = (kind, (root, path)) if kind else about.get(up) or ("", (root, path))
    places = {id: (root, path) for id, root, path in _rows(db, "SELECT id, root_id, path FROM dirs")}
    at, doubts, freed, by_name = {id: i for i, id in enumerate(labelled.ids)}, {}, set(), []
    for id, folder in db.execute("SELECT id, dir_id FROM files"):
        i = at.get(id)
        if i is None or why[i]:
            continue
        found = inside.get(folder) or loose.get(folder)
        if not found and not labelled.bundled[i]:
            kind, place = papers.asked(labelled.names[i]), places.get(folder)
            if about[folder][0] and (kind == about[folder][0] or not kind and papers.document(labelled.names[i], about[folder][0])):
                kind, place = about[folder]
            found = (kind, place) if kind else None
            if kind and answers.free(kind, *place):
                freed.add((labelled.sets[i], kind))
                found = None
            elif kind:
                by_name.append(i)
        if found:
            doubts[i] = found
    for i in by_name:          # a yes for one copy holds for the others with the same kind of name
        if labelled.sets[i] and (labelled.sets[i], doubts[i][0]) in freed:
            del doubts[i]
    for i in doubts:
        why[i] = DOUBTED
    of_set = {}
    for i, found in doubts.items():
        of_set.setdefault(labelled.sets[i], found)
    for i, s in enumerate(labelled.sets):
        if s in of_set and s and not why[i]:
            why[i], doubts[i] = DOUBTED, of_set[s]
    labelled.cloud_doubts = doubts


def _of_papers(db, work, labelled, why):
    """Adds the papers about identity, tax, bank and insurance among the files that have no reason yet. Files in a photo library or an app are left out."""
    signed = {}
    for id, up, path, name in _rows(db, "SELECT id, parent_id, path, name FROM dirs ORDER BY depth, id"):
        inside = max(signed.get(up, 0), papers.folder(name) if path else 0)
        if inside:
            signed[id] = inside
    said, first = {}, set()
    with closed.readings(work) as kept:
        if kept and several.has(kept, "known"):
            said = {r[0]: papers.told(json.loads(r[1])) for r in kept.execute("SELECT file_id, facts FROM known")}
        if kept and several.has(kept, "opened"):
            first = {r[0] for r in kept.execute("SELECT file_id, text FROM opened WHERE text IS NOT NULL") if papers.read(r[1])}
    at = {id: i for i, id in enumerate(labelled.ids)}
    for id, folder in db.execute("SELECT id, dir_id FROM files"):
        i = at.get(id)
        if i is None or why[i] or labelled.bundled[i]:
            continue
        name, told = labelled.names[i], said.get(id)
        if told or told is None and (id in first or papers.file(name, signed.get(folder, 0))):
            why[i] = PAPERS
    marked = {s for s, w in zip(labelled.sets, why) if s and w == PAPERS}
    for i, s in enumerate(labelled.sets):
        if s in marked and not why[i]:
            why[i] = PAPERS


def words(db, labelled, roots):
    """[(value of the facet "where", "yes" or "no")]: what the person said about clouds. `roots` gives each root its name on the maps."""
    if not several.has(db, "clouds"):
        return []
    where = labelled.facet("where")
    values = {where.path(v): v for v in range(1, len(where.names))}
    found = ((values.get((roots[r], *(p for p in folder.split("/") if p))), answer) for r, folder, answer in _rows(db, "SELECT root_id, folder, answer FROM clouds") if r in roots)
    return [(v, answer) for v, answer in found if v]


def apply(labelled, db, work, roots):
    """Sets `labelled.private`, a reason for each file that is kept from clouds, and `labelled.cloud_words`. The words are not worked in yet, since the page can change them."""
    folders, why = _folders(db, work), bytearray(len(labelled))
    single = set()
    with closed.readings(work) as kept:
        if kept and several.has(kept, "kept_back"):
            single = {r[0] for r in kept.execute("SELECT file_id FROM kept_back WHERE answer = 'hold'")}
    at = {id: i for i, id in enumerate(labelled.ids)}
    for id, folder, secret in db.execute("SELECT id, dir_id, secret FROM files"):
        i = at.get(id)
        if i is None:
            continue
        name = labelled.names[i]
        why[i] = _why(secret) or folders.get(folder, FREE) or (OTHERS if id in single else PEOPLE if _IN_NAME.search(name) and records.named(name.rpartition(".")[0]) else FREE)
    where, sets = labelled.codes["where"], labelled.sets
    # A photo library or an app is copied as one, and copies of one file are one file.
    for keys in ([v if b else 0 for v, b in zip(where, labelled.bundled)], sets, [v if b else 0 for v, b in zip(where, labelled.bundled)]):
        worst = {}
        for key, w in zip(keys, why):
            if key and w:
                worst[key] = min(w, worst.get(key, w))
        if worst:
            for i, key in enumerate(keys):
                if key in worst and not why[i]:
                    why[i] = worst[key]
    _of_papers(db, work, labelled, why)
    _of_look(db, labelled, why)
    labelled.private, labelled.cloud_words = why, words(db, labelled, roots)
    labelled.cloud_seen = cloudlook.seen(db, labelled, roots)


def held(labelled):
    """For each file the reason why no cloud is suggested for it, or 0, with the person's words worked in. The page does the same, in keeping.js."""
    where = labelled.facet("where")
    if not labelled.cloud_words:
        return labelled.private
    said, given = [""] * len(where.names), dict(labelled.cloud_words)
    for v in range(1, len(said)):           # a folder comes after the one around it
        said[v] = given.get(v) or said[where.parents[v]]
    of_set, out = {}, bytearray(labelled.private)
    for v, s in zip(labelled.codes["where"], labelled.sets):
        if s and said[v] and of_set.get(s) != NO:
            of_set[s] = said[v]
    for i, (v, s) in enumerate(zip(labelled.codes["where"], labelled.sets)):
        word = of_set.get(s) if s else said[v]
        if word:
            out[i] = SAID if word == NO else FREE
    return out


def say(db, folder, answer):
    """Notes the person's word on clouds for a folder and all in it. Returns the paths that this is about."""
    from .reader import listed_at
    if answer not in (YES, NO):
        raise Refused("Say yes or no after --cloud.")
    found = listed_at(db, folder)
    for root, path in found:
        note(db, root, path, answer)
    db.commit()
    return [path or db.execute("SELECT path FROM roots WHERE id = ?", (root,)).fetchone()[0] for root, path in found]


def note(db, root, folder, answer):
    db.execute("DELETE FROM clouds WHERE root_id = ? AND folder = ?", (root, folder))
    if answer:
        db.execute("INSERT INTO clouds VALUES (?, ?, ?)", (root, folder, answer))
