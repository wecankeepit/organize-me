"""What was set aside as available elsewhere, laid out so that a person can judge whether to trust it.

It makes about ten plain groups that say why and how sure, picks the files that would hurt most if the sorter were wrong, and puts each
saved collection into one box. It reads the inventory only. The random check is drawn in the page (maps/aside.js).
"""
import math
import re
import sqlite3
from array import array
from collections import Counter, namedtuple

from . import closed, marks
from .known import MADE_BY_PEOPLE
from .sorter import (CAMERA, CHAT, EDITABLE, FROM_CAMERA_RAW, GENERAL, PRIVATE_FOLDER, SCREEN, SOFTWARE_TEXT, VOICE)

STRONG = 0.85       # the gates (reader.SURELY_THEIRS) never open a file above this, so here a mistake would stay
LEVELS = ("proven", "strong", "guess")
Group = namedtuple("Group", "id name why level")

# rule -> group, for answers that are strong and for those that are a guess
STRONG_GROUPS = {"system": "system", "app": "programs", "program part": "programs", "installer": "programs", "unpacked installer": "programs", "program folder": "programs", "packages": "code", "build output": "code", "source download": "code",
                 "cache": "cache", "working copy": "working", "computer": "dust", "link": "dust", "release name": "published", "music": "published", "book": "published", "paper": "published",
                 "read": "read", "listed": "listed", "listed copy": "backed", "backed": "backed", "invented": "invented"}
GUESS_GROUPS = {"link": "dust", "app data": "appdata", "film": "likely", "book": "likely", "manual": "likely", "program text": "likely", "disk image": "likely",
                "download mark": "downloads", "copy": "copies"}
GROUPS = {g.id: g for g in (
    Group("told", "What you said yourself", "You marked these as generally downloadable.", "proven"),
    Group("listed", "On a public list of published files", "They were compared by their exact contents, on this computer.", "proven"),
    Group("backed", "Beside published files, or copies of them", "Files checked in the same folder are on the public list, or a copy with the same name, size and date is.", "strong"),
    Group("read", "Read, and published elsewhere", "A reader looked inside and found something published.", "strong"),
    Group("system", "Windows, macOS and what is installed on them", "They lie in the folders where a computer keeps its system and its programs.", "strong"),
    Group("programs", "Programs", "They are inside an app or beside a program and its libraries, install one, or are fonts and program parts.", "strong"),
    Group("code", "Code that others published, or that tools wrote", "A programmer's tool downloaded these or built them from a project, or they are a published project with its version in the name.", "strong"),
    Group("working", "Working copies of your projects", "Claude Code made these to work in. Only files that are the same as in the project are here: the others stay on your maps as unsure.", "strong"),
    Group("cache", "Temporary files of programs", "Programs keep these for speed and make them again.", "strong"),
    Group("dust", "Small leftovers of computers", "Computers write these beside your files, or they only point to another file.", "strong"),
    Group("published", "Published music, films, books and articles", "They are named the way publishers and shops name them.", "strong"),
    Group("invented", "Invented files from elsewhere", "Known, because these files were invented.", "proven"),
    Group("appdata", "Settings and data of programs", "They lie where programs keep their own data. Some programs keep your things there too.", "guess"),
    Group("likely", "Probably published", "They look like manuals, texts of programs or discs, or lie in a folder of films or books.", "guess"),
    Group("downloads", "Downloaded from the web", "The computer noted which site they came from. A site can also hand you your own papers.", "guess"),
    Group("copies", "Copies of files like these", "Their own names say nothing, but the same file was recognized elsewhere on your drives.", "guess"),
    Group("claude", "Folders that Claude judged", "Claude went by the names of each folder and its files. Open this to see the folders one by one.", "guess"),
    Group("kept", "Kept together, then left out", "These looked hand-picked, so they were kept on the maps as one box, until you took them off.", "guess"),
    Group("other", "Other files", "Another rule decided. Open the group to see why.", "guess"))}

PLACES = {"backed", "system", "app", "packages", "build output", "working copy", "cache", "app data", "source download", "program part", "unpacked installer", "program folder", "read"}
WRITTEN = (EDITABLE - {"txt", "md", "tex", "rtf"}) | {"xls", "xlsx", "ods", "numbers", "ppt", "pptx", "odp", "key"}
NOT_YOURS = re.compile(r"(?<![a-z])(samples?|templates?|examples?|demos?|defaults?|icons?|stock|clip ?art|tests?|tutorials?|resources|themes?|wallpapers?|help|docs?|thumb(s|nails?)?|previews?|covers?)(?![a-z])", re.I)
# Stricter than the sorter's own signs, because a short list must not be filled with chance hits.
SCANNED = re.compile(r"^(img_?scan|scan(ned)?|scn|epson)[ _-]*\d[\d ()_-]*\.\w+$", re.I)
PAPERS = re.compile(r"(?<![a-z])(resume|r\u00e9sum\u00e9|cv|curriculum vitae|cover letter|invoices?|receipts?|(bank|account) statements?|tax returns?|1040|1099|w-?2|pay ?(slip|stub)|lease|mortgage|contract|"
                    r"power of attorney|birth cert\w*|marriage cert\w*|passport|visa|insurance|medical records?|prescription|lab results?|letter (to|from)|boarding pass|itinerary|guest list)(?![a-z])", re.I)
BOOKISH = re.compile(r"(?<![a-z])(edition|ed|vol(ume)?|press|isbn|publish\w*|history|introduction|handbook|theory|novel|chapter|(19|20)\d\d, )(?![a-z])| - [A-Z]\w+,? [A-Z]")


VAGUE = set("pictures|photos|images|my pictures|documents|my documents|desktop|downloads|download|music|my music|movies|videos|files|data|stuff|misc|other|others|various|old|new|new folder|"
            "untitled folder|temp|tmp|bits|saved|saved pictures|collection|collections|folder|public|home|users|art|web|internet|backup|backups|archive".split("|"))


def _around(folder):
    """A folder and all those around it, the outermost first. '' stands for the drive."""
    parts = folder.split("/") if folder else []
    return ["/".join(parts[:n]) for n in range(len(parts) + 1)]


class Signs:
    """Collects the set-aside files that look like the person's own, those alike in one folder together."""

    def __init__(self):
        self.found, self.held = {}, Counter()

    def add(self, r, rule, sure, row, camera=False):
        if sure < STRONG and r["kind"] in MADE_BY_PEOPLE:
            self.held[r["path"]] += 1
        sign = (5, "It holds the details that a camera writes into a photo") if camera else _sign(r["name"], r["ext"], r["kind"], r["size"] or 0, r["path"], rule)
        if sign:
            alike = self.found.setdefault((r["dir_id"], rule, r["ext"]), [0, None, row, r["path"].rpartition("/")[0]])
            alike[0] += 1
            score = sign[0] + 2 * (1 - sure)
            if alike[1] is None or score > alike[1][0]:
                alike[1:3] = (score, sign[1]), row

    def worst(self, most=20):
        """The files that would hurt most: those that look personal, stand for many others, and were set aside on weak grounds."""
        return _worst(self.found, self.held, most)


KEPT = "Kept together: "                    # the page finds these boxes by this beginning
KEPT_ALL = "Kept together, from elsewhere"


class Aside:
    """For the page: `part` holds one number per file, 0 when it was not set aside; `parts` says what each number stands for."""

    def __init__(self, count):
        self.part = array("I", bytes(4 * count))
        self.shut = array("B", bytes(count))        # opening it would show a secret or download it
        self.parts, self.groups, self.doubtful, self.marks = [], [], [], []
        self.collections, self.roots, self.inventory, self.compared = [], {}, "", False


def _group(rule, sure):
    if rule == "person":
        return "told"
    if rule == "claude":
        return "claude"
    first, second = (STRONG_GROUPS, GUESS_GROUPS) if sure >= STRONG else (GUESS_GROUPS, STRONG_GROUPS)
    return first.get(rule) or ("other" if rule not in second else "likely" if sure < STRONG else second[rule])


def _sign(name, ext, kind, size, folder, rule):
    """(how much this looks like the person's own, in what way), or None."""
    words = name.replace("_", " ")
    media, in_place = kind in ("photo", "video"), rule in PLACES
    if SOFTWARE_TEXT.search(name) or GENERAL.search(words):
        return None
    if media and CHAT.search(name):
        found = 4, "Named like a picture from a chat"
    elif media and CAMERA.search(name) or ext in FROM_CAMERA_RAW:
        found = 4, "Named the way a camera or phone does"
    elif kind in ("email", "contacts"):
        found = 4, "Mail, contacts or a calendar"
    elif kind in ("document", "sheet", "slides") and PAPERS.search(words) and not BOOKISH.search(words):
        found = 3.5, "Its name sounds like papers of your own"
    elif kind == "audio" and VOICE.search(words):
        found = 3, "Named like a voice recording"
    elif kind in ("photo", "document") and ext not in EDITABLE and SCANNED.search(name):
        found = 3, "Named the way a scanner does"
    elif ext in WRITTEN:
        found = 2.5, "A kind of document that people write themselves"
    elif kind == "photo" and SCREEN.search(name):
        found = 2, "Named like a picture of a screen"
    elif kind == "video" and rule in PLACES | {"film", "claude"}:
        found = 2, "A video without the name of a published one"
    elif in_place and ext in ("jpg", "jpeg", "tif", "tiff") and size >= 300000:
        found = 1.5, "A large photo"
    elif kind == "design":
        found = 1.5, "A working file of a design program"
    else:
        return None
    score, says = found
    if PRIVATE_FOLDER.search(folder.replace("_", " ")):
        score += 1
    if NOT_YOURS.search(folder.replace("_", " ").replace("/", " / ")) or NOT_YOURS.search(words):
        score -= 2
    return (score, says) if score > 0 else None


def _collected(labelled, aside, db, rows):
    """Every collection becomes one value in each facet but `where`, the number of copies and what belongs to drives, so that it is one box on each map."""
    if not rows:
        return
    given = {(r["root_id"], r["folder"]) for r in db.execute("SELECT root_id, folder FROM answers WHERE answer = 'collected'")}
    given |= {(m["root"], m["folder"]) for m in aside.marks if m["answer"] == "collected" and m["root"]}
    known, path_of = {}, {}

    def name_of(root, path):
        if (root, path) not in known:
            above = path.rpartition("/")[0]
            known[root, path] = box_name(path, next(n for n, i in aside.roots.items() if i == root)) if (root, path) in given or not path else name_of(root, above)
        return known[root, path]

    def places_of(root, path):
        while (root, path) not in given and path:
            path = path.rpartition("/")[0]
        return root, path

    names, places = {}, {}
    for i, root, path in rows:
        names.setdefault(name_of(root, path), []).append(i)
        places.setdefault(name_of(root, path), set()).add(path_of[root, path] if (root, path) in path_of else path_of.setdefault((root, path), places_of(root, path)))
    theirs = labelled.facet("whose")
    facets = [f for f in labelled.facets if f.id not in ("whose", "where", "times", "pace", "speed", "fit", "format")]
    for name in sorted(names):
        codes = {f.id: f.code((KEPT + name,)) for f in facets}
        for i in names[name]:
            labelled.whose[i] = 3
            labelled.codes["whose"][i] = theirs.code((KEPT_ALL,))
            for id, code in codes.items():
                labelled.codes[id][i] = code
        aside.collections.append({"name": name, "files": len(names[name]), "codes": codes, "places": [{"root": r, "folder": f} for r, f in sorted(places[name])]})


def _checks(db):
    """How many files set aside for each reason were looked up in the public list, and whether they were on it."""
    try:
        return db.execute("SELECT n.rule, n.text, p.listed, p.sign, COUNT(*) FROM proofs p JOIN reasons n ON n.id = p.was WHERE p.listed IS NOT NULL GROUP BY 1, 2, 3, 4").fetchall()
    except sqlite3.OperationalError:        # an inventory from before there were proofs, opened for reading only
        return []


def _with_camera(db):
    try:
        return {r[0] for r in db.execute("SELECT file_id FROM proofs WHERE sign = 'camera' AND listed = 0")}
    except sqlite3.OperationalError:
        return set()


def box_name(folder, root):
    """What a collection's box is called. A folder named like many others, such as "misc", is told apart by the folder around it."""
    parts = [root] + [p for p in folder.split("/") if p]
    name, above = parts[-1], parts[-2] if len(parts) > 1 else ""
    vague = lambda x: x.lower() in VAGUE or not re.search(r"[^\W\d_]{2}", x)  # noqa: E731
    return "%s, in %s" % (name, above) if above and (vague(name) or not vague(above)) else name


def apply(labelled, db, roots, work):
    """Finds what was set aside among the labels, puts collections in one box each, and keeps the rest in `labelled.aside`."""
    aside = labelled.aside = Aside(len(labelled))
    aside.marks, aside.inventory, aside.roots = marks.listed(db), marks.identity(db), {name: id for id, name in roots.items()}
    by_person = closed.Rules(db, work).folders()
    at = {id: i for i, id in enumerate(labelled.ids)}
    camera = _with_camera(db)
    own = {s for i, s in enumerate(labelled.sets) if s and labelled.whose[i] != 2}      # a copy of these is on the maps already
    numbers, counts, sure_of, signs, collected = {}, Counter(), {}, Signs(), []
    for r in db.execute(
            "SELECT f.id, f.name, f.ext, f.kind, f.size, f.cloud, COALESCE(f.secret, d.secret) AS secret, f.dir_id, d.root_id, d.path, s.answer, s.confidence, "
            "n.rule, n.text FROM files f JOIN dirs d ON d.id = f.dir_id LEFT JOIN sorted s ON s.file_id = f.id LEFT JOIN reasons n ON n.id = s.reason_id WHERE f.sidecar = 0"):
        i = at[r["id"]]
        if r["secret"] or r["cloud"] or r["dir_id"] in by_person:
            aside.shut[i] = 1
        rule, text, sure = r["rule"], r["text"], r["confidence"]
        if rule == "collected":
            collected.append((i, r["root_id"], r["path"]))
            aside.part[i] = numbers.setdefault(("kept", "collected", ""), len(numbers) + 1)
            continue
        if labelled.whose[i] != 2:
            continue
        if r["answer"] != "theirs":
            rule, text, sure = "read", "What is in the file says that it was published.", 0.9
        key = (_group(rule, sure), rule, text)
        number = numbers.setdefault(key, len(numbers) + 1)
        aside.part[i] = number
        if not labelled.rank[i]:
            counts[number] += 1
        sure_of[number] = min(sure, sure_of.get(number, 1))
        if rule not in ("person", "listed") and labelled.sets[i] not in own:
            signs.add(r, rule, sure, i, r["id"] in camera)
    _collected(labelled, aside, db, collected)
    rows, checked, told = {}, {}, {}
    for (group, rule, text), number in numbers.items():
        g = GROUPS[group]
        aside.parts.append({"rule": rule, "text": text, "mark": rule not in ("person", "read", "invented")})
        rows.setdefault(group, (g, []))[1].append(number)
    for rule, text, listed, sign, count in _checks(db):
        group = next((g for g, r, t in numbers if (r, t) == (rule, text)), None) or _group(rule, 0.9 if rule in STRONG_GROUPS and rule not in GUESS_GROUPS else 0.5)
        for n in (checked.setdefault(group, [0, 0, 0, 0]), told.setdefault((rule, text), [0, 0, 0, 0])):
            for at, more in enumerate((1, listed, sign == "camera", sign == "publisher")):
                n[at] += count * more
    order = sorted(rows.values(), key=lambda r: -sum(counts[n] for n in r[1]))
    aside.groups = [{"name": g.name, "why": g.why, "level": g.level, "parts": parts, "checked": checked.get(g.id), "kept": g.id == "kept"} for g, parts in order]
    for part in aside.parts:
        part["checked"] = told.get((part["rule"], part["text"]))
    aside.compared = any(checked.values())
    aside.doubtful = signs.worst()
    return labelled


def _worst(signs, held, most):
    ranked = sorted(signs.values(), key=lambda s: (-(s[1][0] + 0.7 * math.log10(s[0])), s[2]))
    inside = Counter()
    for above, count in held.items():
        for a in _around(above):
            inside[a] += count
    all_ = sum(held.values())
    # Twenty files from one folder, or of one sort, would teach nothing new. So a folder may give two, and so may the two folders
    # around it, such as a year around its months. A second round takes a third one where there is room. Any folder further out may give
    # four, or more when it holds much of what people make and the rules guessed about: with a tenth of that, a fifth of the list.
    may = {a: max(4, most * 2 * count // all_) for a, count in inside.items()}
    out, near, kinds, taken = [], Counter(), Counter(), set()
    for limit in (2, 3):
        for at, (count, (_, says), i, above) in enumerate(ranked):
            around = _around(above)
            if at in taken or len(out) == most or kinds[says] >= most * 0.4 or any(
                    near[a] >= (may.get(a, 4) if n < len(around) - 3 or may.get(a, 4) >= most else limit) for n, a in enumerate(around) if a):
                continue
            taken.add(at)
            near.update(around)
            kinds[says] += 1
            out.append((at, {"row": i, "says": says, "alike": count}))
    return [x for _, x in sorted(out, key=lambda o: o[0])]
