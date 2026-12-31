"""How fast the storage is that each file lies on, and how fast it probably needs to be.

There are three speeds, from the storage beside the processor to spinning disks. media.py says which one a drive has. What a file needs goes by signs in the list: when it
was last changed, what kind of file it is, how large, and what it belongs to. "Last opened" is not used, because it can't be trusted: Windows keeps it only on some computers, a Mac
and Linux note it only now and then, and backups, searches and organize-me itself open files too. Nothing here moves a file.
"""
from . import formats, media, versions
from .facets.rules import Facet
from .media import CLOUD, FAST, MIDDLE, PHONE, SLOW, UNKNOWN
from .projects import Projects

PACE, NOW, FIT, FORMAT = IDS = "pace", "speed", "fit", "format"
TIERS = (FAST, MIDDLE, SLOW)
ORDER = {FAST: 0, MIDDLE: 1, SLOW: 2}
DAY = 86400
LATELY, SOMETIMES, PROJECT = 90, 730, 365          # days
LITTLE = 1000000                                   # bytes
RESERVE = 0.1                                      # of a drive stays free: solid drives slow down when they are full, and computers need some

RIGHT, WAITS, SPARE, AWAY, CARRIED, OPEN = "On the speed it needs", "On slower storage than it needs", "On faster storage than it needs", "In the cloud, as fast as your internet", "On a phone, with storage of its own", "Can’t tell: speed of the drive not known"
FITS = {
    RIGHT: "These can stay where they are.",
    WAITS: "These are used often, or belong to something that is, and opening them takes longer than it could.",
    SPARE: "These would do just as well on slower and cheaper storage. As long as the fast drive has room, they can stay.",
    AWAY: "How fast these open depends on your connection, unless the cloud’s own app keeps a copy on the computer.",
    CARRIED: "A phone is fast by itself, but a computer reaches these only through its cable.",
    OPEN: "The computer doesn’t say what kind of drive this is. Tell Claude whether it is an SSD or a spinning hard disk.",
}

APPS, CODE, MAKING, BASES, RECENT = "Apps and the system", "Software projects in use", "Projects in the making, with what they use", "Databases, catalogs and virtual machines in use", "Changed in the last 3 months"
YEARS, LIBRARY, SMALL, CROWDED = "Changed in the last 2 years", "Photo and music libraries in use", "Small files, which take little room", "Would be on fast storage, but it has no room"
OLD, COPIES, PACKED, NO_DATE, CROWDED_TOO = "Not changed for 2 years", "Backups and further copies", "Archives, disk images and installers", "Nothing says when it was used", "Would be on middle storage, but it has no room"
REASONS = {
    FAST: {APPS: "Programs start and work faster from it.", CODE: "Something in the project was changed in the last year. Projects hold thousands of small files, which slow storage is worst at.",
           MAKING: "A film, song, layout or model that was changed in the last 3 months, and the folder around it.", BASES: "They are read in many small pieces.", RECENT: "What was changed lately is probably still being worked on."},
    MIDDLE: {YEARS: "Not in daily use, but likely to be opened again.", LIBRARY: "Looking through thousands of pictures is slow on a spinning disk.",
             SMALL: "Thousands of small files are slow on a spinning disk, and here they cost hardly any room.", CROWDED: "The files changed most recently went first."},
    SLOW: {OLD: "Pictures, films and other large files play and open well from a spinning disk.", COPIES: "Another copy is the one in use. These are only needed if that one is lost.",
           PACKED: "They are kept, and seldom opened.", NO_DATE: "It has no date that can be believed.", CROWDED_TOO: "The files changed most recently went first."},
}

MACHINES = {"vdi", "vmdk", "vhd", "vhdx", "qcow2", "sparseimage", "sparsebundle"}
OPENED_IN_PIECES = MACHINES | {"db", "sqlite", "sqlite3", "mdb", "accdb", "pst", "ost", "olm", "mbox", "lrcat", "qbw", "dtbase2"}
MAKES = {"prproj", "aep", "fcpxml", "als", "flp", "aup", "aup3", "logicx", "band", "blend", "indd", "skp", "rpp", "cpr", "ptx", "drp", "kdenlive"}          # a project that uses the files around it
HEAPS = {"documents", "desktop", "downloads", "pictures", "movies", "videos", "music", "home", "users"}
APP_RULES = {"system", "app", "app data", "program folder", "unpacked installer", "program part", "program text"}
PLAIN = {"photo", "video", "audio"}                # what a name or camera says of their day is truer than the date of the file


def _seen(db, table):
    return db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone()


class _Dates:
    """When files were last changed, without the days on which many folders were copied in one go: those say when they were copied."""
    MANY, WIDE = 300, 20

    def __init__(self, db, inside, now):
        self.now, self.copied = now, set()
        days = {}
        for root, folder, day, count in db.execute("SELECT d.root_id, d.id, CAST(f.modified / %d AS INTEGER), COUNT(*) FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.sidecar = 0 AND f.modified IS NOT NULL GROUP BY 2, 3" % DAY):
            if folder not in inside:
                some = days.setdefault((root, day), [0, 0])
                some[0] += count
                some[1] += 1
        self.copied = {key for key, (files, folders) in days.items() if files >= self.MANY and folders >= self.WIDE}

    def of(self, root, modified):
        """In seconds, or None where the date says nothing."""
        if not modified or modified <= DAY * 366 or modified > self.now + 2 * DAY or (root, int(modified // DAY)) in self.copied:
            return None
        return modified


def _groups(db, inside, dates):
    """What is used as a whole: ({folder: number of its software project}, {folder: folder of a project in the making}, {group: when something in it was last changed})."""
    top, making, begun, last = {}, {}, set(), {}
    for folder, name, modified in db.execute("SELECT f.dir_id, d.name, f.modified FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.ext IN (%s) AND d.parent_id IS NOT NULL" % ",".join("?" * len(MAKES)), sorted(MAKES)):
        if name.lower() not in HEAPS and modified and dates.now - LATELY * DAY <= modified <= dates.now + 2 * DAY:
            begun.add(folder)
    for id, up in db.execute("SELECT id, parent_id FROM dirs ORDER BY id"):       # a folder's number is above its parent's
        if id in inside:
            top[id] = top.get(up, id)
        if up in making or id in begun:
            making[id] = making.get(up, id)
    for folder, bundle, modified in db.execute("SELECT f.dir_id, d.bundle_id, MAX(CASE WHEN f.modified <= ? THEN f.modified END) FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.sidecar = 0 GROUP BY 1", (dates.now + 2 * DAY,)):
        for group in {top.get(folder), making.get(folder), bundle} - {None}:
            last[group] = max(last.get(group, 0), modified or 0)
    return top, making, last


def _need(row, age, group_age, making, theirs, rule):
    """(tier, reason) for a file by itself. Ages are in days, or None. `group_age` is that of its software project or of the bundle around it."""
    kind, ext, bundle = row["kind"], row["ext"], row["bundle_kind"]
    if row["project"]:
        if group_age is not None and group_age <= PROJECT:
            return FAST, CODE
    elif bundle == "program" or theirs and rule in APP_RULES or kind in ("program", "font") and theirs:
        return FAST, APPS
    elif bundle in ("photo", "audio"):
        return (MIDDLE, LIBRARY) if group_age is not None and group_age <= SOMETIMES else (SLOW, OLD)
    elif bundle:
        age = group_age
        kind = "disk-image" if bundle == "disk-image" else kind
    if ext in OPENED_IN_PIECES and age is not None and age <= LATELY:
        return FAST, BASES
    if kind in ("archive", "disk-image", "installer"):
        return SLOW, PACKED
    if making:
        return FAST, MAKING
    if age is not None and age <= LATELY:
        return FAST, RECENT
    if age is not None and age <= SOMETIMES:
        return MIDDLE, YEARS
    if (row["size"] or 0) < LITTLE:
        return MIDDLE, SMALL
    return SLOW, OLD if age is not None else NO_DATE


def _squeeze(sizes, units, tier, reason, room, down, why):
    """Takes what was changed longest ago off a tier until the rest fits in `room` bytes. A project goes as a whole. `units` is {what goes together: (last change, files)}."""
    size = {u: sum(sizes[i] for i in files) for u, (_, files) in units.items()}
    over = sum(size.values()) - room
    # What is larger than all the room goes first, or it would push out everything else and still not fit.
    for _, (_, files) in sorted(units.items(), key=lambda u: (size[u[0]] <= room, u[1][0], -size[u[0]])):
        if over <= 0:
            return
        for i in files:
            over -= sizes[i]
            tier[i], reason[i] = down, why


def apply(labelled, db, clouds, computers, found):
    """Adds the facets, in place. `clouds` and `computers` are as in versions.apply, and `found` is several.shown_as(db)."""
    known = media.tiers(db)
    root_of = {name: id for id, (name, _, _) in found.items()}
    drive_of, own_kind = {}, {}
    for d in labelled.drives:
        for id in d["ids"]:
            drive_of[id], own_kind[id] = d["name"], d.get("kind", "")
    now = (db.execute("SELECT MAX(finished) FROM roots").fetchone()[0] or 0)
    projects = Projects(db)
    dates = _Dates(db, projects.inside, now)
    top, making, last = _groups(db, projects.inside, dates)
    backup = versions.Folders(labelled, clouds, computers).backup
    at = {id: i for i, id in enumerate(labelled.ids)}
    where, n = labelled.codes["where"], len(labelled)
    tier, reason, lies, root, changed, unit = [None] * n, [None] * n, [None] * n, [0] * n, [0.0] * n, [None] * n
    bundles = dict(db.execute("SELECT id, bundle_kind FROM dirs WHERE bundle_kind IS NOT NULL").fetchall())

    # The earliest day on which any copy was changed: a change makes a new content, so the later dates come from copying.
    rows, first = [], {}
    for r in db.execute("SELECT f.id, f.dir_id, f.kind, f.ext, f.size, f.modified, f.cloud, d.root_id, d.bundle_id, n.rule FROM files f JOIN dirs d ON d.id = f.dir_id "
                        "LEFT JOIN sorted s ON s.file_id = f.id LEFT JOIN reasons n ON n.id = s.reason_id WHERE f.sidecar = 0"):
        i = at[r["id"]]
        root[i] = r["root_id"]
        lies[i] = CLOUD if r["cloud"] == 1 else known[r["root_id"]][0]
        if r["size"] is None or r["kind"] in ("link", "special"):
            continue
        when, s = dates.of(r["root_id"], r["modified"]), labelled.sets[i]
        if r["kind"] in PLAIN and labelled.day[i] > 0:
            when = min(when or float("inf"), (labelled.day[i] + 1) * DAY)
        rows.append((i, r["dir_id"], r["bundle_id"], when, r["rule"], r["kind"], r["ext"], r["size"]))
        if s and when:
            first[s] = min(first.get(s, when), when)
    age_of = lambda when: None if not when else max(0.0, (now - when) / DAY)  # noqa: E731
    for i, folder, bundle, when, rule, kind, ext, size in rows:
        when = first.get(labelled.sets[i], when)
        group = top.get(folder) or bundle
        row = {"kind": kind, "ext": ext, "size": size, "project": folder in top, "bundle_kind": bundles.get(bundle)}
        tier[i], reason[i] = _need(row, age_of(when), age_of(last.get(group)), folder in making, labelled.whose[i] == 2, rule)
        if backup[where[i]]:
            tier[i], reason[i] = SLOW, COPIES
        group = top.get(folder) or making.get(folder) or bundle
        unit[i], changed[i] = ("group", group) if group else ("file", i), last.get(group, 0) if group else when or 0

    def together():
        """A photo's film, edits and raw file need what the photo needs, or a faster drive would get only one of them."""
        for i, back in enumerate(labelled.beside or ()):
            if back and tier[i] and tier[i - back]:
                tier[i], reason[i], unit[i] = tier[i - back], reason[i - back], unit[i - back]

    together()
    computer = {id: computers.get(name, "") for name, id in root_of.items()}
    _copies(labelled, tier, reason, lies, {i: computer[root[i]] for i in range(n) if labelled.sets[i]}, backup)
    together()
    _fit_in(labelled, tier, reason, unit, changed, root, computer, known)
    _facets(labelled, tier, reason, lies, root, drive_of, own_kind, known)
    labelled.speed = {"now": NOW, "tiers": _tiers(labelled, known), "away": _not_listed(db), "fits": FITS, "reasons": {k: v for some in REASONS.values() for k, v in some.items()}, "formats": {name: formats.says(name) for name in labelled.facet(FORMAT).names if name}}


def _copies(labelled, tier, reason, lies, computer, backup):
    """On each computer one copy is in use, the one on the fastest storage. A copy in the cloud is only that where no computer has one."""
    where, best = labelled.codes["where"], {}
    rank = lambda i: (ORDER.get(lies[i], 3), labelled.rank[i])  # noqa: E731
    for i, c in computer.items():
        if tier[i] and not backup[where[i]] and lies[i] != CLOUD:
            s = labelled.sets[i]
            if (s, c) not in best or rank(i) < rank(best[s, c]):
                best[s, c] = i
    at_hand, used = {s for s, _ in best}, set(best.values())
    for i in computer:
        if tier[i] and i not in used and (lies[i] != CLOUD or labelled.sets[i] in at_hand):
            tier[i], reason[i] = SLOW, COPIES


def _fit_in(labelled, tier, reason, unit, changed, root, computer, known):
    """The fast drives of a computer hold only so much. Apps stay in any case."""
    rooms = {}
    for d in labelled.drives:
        if "total" in d:
            where = known[d["ids"][0]][0]
            key = computer[d["ids"][0]], where
            rooms[key] = rooms.get(key, 0) + max(0, d["total"] * (1 - RESERVE) - d["other"] - d["lost"])
    for here, below, why in ((FAST, MIDDLE, CROWDED), (MIDDLE, SLOW, CROWDED_TOO)):
        some, fixed = {}, {}
        for i, t in enumerate(tier):
            if t != here or not labelled.size[i]:
                continue
            c = computer[root[i]]
            if (c, here) not in rooms:
                continue
            if reason[i] == APPS:
                fixed[c] = fixed.get(c, 0) + labelled.size[i]
            else:
                when, files = some.setdefault(c, {}).setdefault(unit[i], (changed[i], []))
                files.append(i)
        for c, units in some.items():
            _squeeze(labelled.size, units, tier, reason, max(0, rooms[c, here] - fixed.get(c, 0)), below, why)


def _state(needs, lies):
    if lies == CLOUD:
        return RIGHT if needs == SLOW else AWAY
    if lies == PHONE:
        return CARRIED
    if lies == UNKNOWN:
        return RIGHT if needs == SLOW else OPEN
    return RIGHT if needs == lies else WAITS if ORDER[needs] < ORDER[lies] else SPARE


def _facets(labelled, tier, reason, lies, root, drive_of, own_kind, known):
    pace, speed = Facet(PACE, "Speed it needs", "How fast should its storage be?"), Facet(NOW, "Speed now", "How fast is the storage it lies on?")
    fit, form = Facet(FIT, "Right speed", "Is it on storage as fast as it needs?"), Facet(FORMAT, "File system", "Which format does its drive have?")
    columns = {f.id: labelled.blank() for f in (pace, speed, fit, form)}
    for t in TIERS:             # always in this order, so that the page can tell them apart
        pace.code((t,))
        speed.code((t,))
    for state in FITS:
        fit.code((state,))
    names = {id: formats.name_of(own_kind.get(id), k[2] == media.NETWORK, k[0] == CLOUD) for id, k in known.items()}
    for i, t in enumerate(tier):
        r = root[i]
        columns[NOW][i] = speed.code((lies[i], drive_of.get(r, "")))
        columns[FORMAT][i] = form.code((names[r],))
        if t:
            columns[PACE][i] = pace.code((t, reason[i]))
            columns[FIT][i] = fit.code((_state(t, lies[i]),))
    before = next(k for k, f in enumerate(labelled.facets) if f.id == "whose")
    labelled.facets[before:before] = [pace, speed, fit, form]
    labelled.codes.update(columns)


def _not_listed(db):
    """Computers of which the drive that they start from isn't on the maps, so that nobody is told that they have no such storage. Other drives can be missing too, and nothing here knows of them."""
    listed = {}
    for computer, path in db.execute("SELECT r.computer, COALESCE(j.path, r.path) FROM roots r LEFT JOIN joined j ON j.root_id = r.id WHERE COALESCE(j.source, '') NOT LIKE 'cloud:%' AND COALESCE(j.source, '') NOT LIKE 'phone:%'"):
        listed[computer] = listed.get(computer, False) or bool(media.OWN.match(path))
    return sorted(c for c, own in listed.items() if c and not own)


def _tiers(labelled, known):
    """For the page: the drives of each speed. [{name, drives: [{name, says, total, free}]}]"""
    out = {t: [] for t in (*TIERS, CLOUD, PHONE, UNKNOWN)}
    for d in labelled.drives:
        id = d["ids"][0]
        where, kind, link, how = known[id]
        d["format"] = formats.name_of(d.get("kind"), link == media.NETWORK, where == CLOUD)
        out[where].append({"name": d["name"], "says": "" if where in (CLOUD, PHONE) else media.words(kind, link, how), **{k: d[k] for k in ("total", "free") if k in d}})
    return [{"name": t, "drives": some} for t, some in out.items() if some or t in TIERS]
