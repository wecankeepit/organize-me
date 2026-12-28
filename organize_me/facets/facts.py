"""Brings what was learned from contents into the labels: who, what, where, which event, when, and whose.

What a file itself says, to a reader or by its words, beats what its name or folder suggests. What only files like it say fills blanks. The
person's own answers beat both.
"""
import json
import sqlite3
from pathlib import Path

from .. import inventory
from .rules import Facet
from .words import date_of, day_number, plain

FILE_NAME = "files.readings.sqlite"
# The facets that contents can fill. A facet with the same id in facets.json takes these values in.
FROM_CONTENTS = (("project", "Project", "Which undertaking does it belong to?"), ("person", "Person", "Who is it about or from?"),
                 ("place", "Place", "Which town is it about?"), ("event", "Event", "Which trip, wedding or birthday?"), ("type", "Type", "What would you call it?"))
MONTHS = "January February March April May June July August September October November December".split()


def load(folder):
    """{file id: {field: [value, how sure, "read", "seen", "together", "alike", "shared" and others]}}, or {} when no contents have been read."""
    path, known = Path(folder) / FILE_NAME, _brought(Path(folder) / inventory.FILE_NAME)
    if not path.exists():
        return known
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=60)
    try:
        known.update((i, json.loads(facts)) for i, facts in db.execute("SELECT file_id, facts FROM known"))
        return known
    except sqlite3.OperationalError:
        return known
    finally:
        db.close()


def _brought(path):
    """What other computers had learned about their files."""
    if not path.exists():
        return {}
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=60)
    try:
        return {i: json.loads(facts) for i, facts in db.execute("SELECT file_id, facts FROM brought")}
    except sqlite3.OperationalError:
        return {}
    finally:
        db.close()


def apply(labelled, known, rules, told_by_person=frozenset(), camera=None):
    """Adds the facts to the labels, in place, and keeps them in `labelled.facts`, one entry for each file or None. `camera` is a taken.Taken, with the days of photos."""
    labelled.facts = [known.get(i) for i in labelled.ids]
    first = {}
    for i, facts in enumerate(labelled.facts):       # copies have the same contents, and only one of them was read
        if facts and labelled.sets[i]:
            first[labelled.sets[i]] = facts
    for i, s in enumerate(labelled.sets):
        if s and labelled.facts[i] is None:
            labelled.facts[i] = first.get(s)
    if camera:              # only now: a photo that has a day already would borrow nothing from the copy that was read
        labelled.facts = [camera.dated(id, facts) for id, facts in zip(labelled.ids, labelled.facts)]
    given = {f.id: at for at, f in enumerate(rules.facets)}
    before = next(at for at, f in enumerate(labelled.facets) if f.id == "whose")
    for id, name, asks in FROM_CONTENTS:
        values = {facts[id][0] for facts in labelled.facts if facts and id in facts}
        if not values:
            continue
        if id in given:
            facet = labelled.facet(id)
        else:
            facet = Facet(id, name, asks)
            labelled.facets.insert(before, facet)
            before += 1
            labelled.codes[id] = labelled.blank()
            labelled.own.append(id)
        code_of = {v: _code(facet, v, rules, given.get(id)) for v in sorted(values)}
        column = labelled.codes[id]
        for i, facts in enumerate(labelled.facts):
            if facts and id in facts and (not column[i] or facts[id][2] in ("read", "alike", "seen")):
                column[i] = code_of[facts[id][0]]
    when, whose = labelled.facet("when"), labelled.codes["whose"]
    for i, facts in enumerate(labelled.facts):
        if not facts:
            continue
        date = facts.get("date")
        if date:
            y, m, d = (list(map(int, date[0].split("-"))) + [0, 0])[:3]
            day = day_number(y, m or 1, d or 1)
            if day is not None and y <= labelled.last_year:
                labelled.day[i] = day
                labelled.codes["when"][i] = when.code((str(y), MONTHS[m - 1]) if m else (str(y),))
        home = facts.get("home")
        # A small picture is weaker proof than a text, so what only looks published stays with the person if the sorter gave it to them.
        proven = home and (home[2] == "read" or home[2] == "seen" and (home[0] == "here" or labelled.whose[i] == 1))
        if proven and labelled.ids[i] not in told_by_person:
            answer = 2 if home[0] == "elsewhere" else 0
            labelled.whose[i], whose[i] = answer, answer + 1
    return labelled


def _code(facet, value, rules, index):
    """The facet's own value that means this, by its rules or its name. Otherwise a new one."""
    if index is not None:
        found = rules.meaning(value, index)
        if found:
            return found
    for code in range(1, len(facet.names)):
        if plain(facet.names[code]) == plain(value):
            return code
    return facet.code((value,))


def date_text(labelled, i):
    """The date as it goes into a name: 2014-03-12, 2014-03 or 2014, as much as is known."""
    code = labelled.codes["when"][i]
    if not code:
        return ""
    facts = labelled.facts[i] if labelled.facts else None
    if facts and "date" in facts:
        return facts["date"][0]
    path = labelled.facet("when").path(code)
    if not path[0].isdigit():
        return ""        # a saved collection, which has no date of its own
    if len(path) == 1:
        return path[0]
    day = date_of(labelled.day[i])
    return "%04d-%02d" % (day.year, day.month) + ("-%02d" % day.day if day.day > 1 else "")
