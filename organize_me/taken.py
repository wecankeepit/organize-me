"""When a photo was taken, as its camera wrote it into the file. Copying, exporting and importing change a file's own date, and sometimes its name, but not this one.

Code reads the start of each photo once, without a model. The date then wins over the file's date, its folder's and the day of an import in its name. It is distrusted
where no camera is named beside it, since a website or a program that exports pictures writes the day of the export there, where the camera's clock was plainly never set, and where the name or folder says that the photo shows something older, such as a paper print.
"""
import calendar
import datetime
import io
import re

from . import clock, contents
from .facets.words import IMPORTED, date_in, day_number, folder_date, made_on
from .scan import disk_path, need_drive

START = 200 * 1024            # bytes from the start of a photo. Cameras write their details there
FIRST = 1995                  # hardly anyone had a digital camera before
KINDS = set("jpg jpeg jpe heic heif avif tif tiff dng cr2 cr3 nef arw orf rw2 pef srw raw".split())
_MADE = re.compile(r"(\d{4})[:-](\d\d)[:-](\d\d)[ T](\d\d):(\d\d):(\d\d)")


MODEL = 2                     # in the column `camera`: the photo names the model of its camera. 1 is from when the maker's name was enough, which a website may write


def _noted(db):
    return any(r[1] == "camera" for r in db.execute("PRAGMA table_info(taken)"))


def _sure(db):
    """Which rows count, for the database: a list from before the camera was noted keeps its dates until `taken` runs again."""
    return "(camera = %d OR camera IS NULL)" % MODEL if _noted(db) else "1"


def in_photo(path, size):
    """('2010-06-24 22:30:00' from inside a photo or '', whether it names the camera's model). Without a model there is no date. Raises OSError or ValueError when it can't be read."""
    with contents.Limited(path, size) as file:
        data = file.read(START)
    try:
        made, maker, model = contents.moment_taken(io.BytesIO(data))
    except (ValueError, LookupError, TypeError, ArithmeticError, contents.struct.error):       # details that a program has damaged
        return "", False
    found = _MADE.match(made)
    if not re.search(r"\w", model) or contents.SCANNER.search(maker + " " + model):             # a scanner writes the day of the scan, and a website that of the export, some with their own name as the maker
        return "", False
    if not found:
        return "", True
    try:
        return datetime.datetime(*map(int, found.groups())).isoformat(" "), True
    except ValueError:
        return "", True             # 0000:00:00 is what a camera without a clock writes


def waiting(db, ids):
    """Those of the files that are photos and have not been looked into, in the order they lie on the drive."""
    done = {r[0] for r in db.execute("SELECT file_id FROM taken WHERE camera IN (0, %d) OR failed IS NOT NULL OR camera IS NULL AND made = ''" % MODEL)}          # a date from before the model was noted is looked at again
    rows = db.execute("SELECT id, dir_id FROM files WHERE kind = 'photo' AND ext IN (%s)" % ",".join("?" * len(KINDS)), sorted(KINDS))
    ids = set(ids) - done
    return [r["id"] for r in sorted((r for r in rows if r["id"] in ids), key=lambda r: (r["dir_id"], r["id"]))]


def read(job, ids, count=None):
    """Look into up to `count` of the photos `ids`. It can stop at any time and go on. Returns how many were opened."""
    some = waiting(job.db, ids)[:count]
    roots = {r["id"]: r for r in job.db.execute("SELECT * FROM roots")}
    job.uses_drive = True
    for n, id in enumerate(some, 1):
        job.check("Reading the date in photo %s of %s" % (format(n, ","), format(len(some), ",")))
        r = job.db.execute("SELECT f.name, f.raw_name, f.size, d.path, d.raw_path, d.root_id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.id = ?", (id,)).fetchone()
        root, made, camera, failed = roots[r["root_id"]], None, None, None
        try:
            made, camera = in_photo(disk_path(root["path"], r["path"], r["raw_path"], r["name"], r["raw_name"]), r["size"])
        except (OSError, ValueError) as error:
            need_drive(job.db, root)             # a drive that was unplugged is not a photo that can't be read
            failed = getattr(error, "strerror", None) or str(error)
        job.db.execute("INSERT OR REPLACE INTO taken VALUES (?, ?, ?, ?)", (id, made, failed, camera and MODEL))
    job.uses_drive = False
    job.db.commit()
    return len(some)


def believable(day, others, last_year, near=()):
    """
    Whether the camera's day can stand. `others` holds, for each copy of the photo, the date in its name or None, whether that is the day of an import, the date of its
    folder, and the day of its file. `near` holds the days of other photos in its folder, as numbers.
    """
    year, month, dated = day
    if not FIRST <= year <= last_year:
        return False
    number = day_number(*day)
    if (month, dated) == (1, 1):              # where a clock starts that was never set. It was New Year's Day if other photos around it say so, or, without any near it, the file's own date
        closest = min((abs(number - n) for n in near), default=0)
        if closest > 366 or not (near and closest <= 2 or any(m and abs(number - day_number(m.year, m.month, m.day)) <= 1 for *_, m in others)):
            return False
    for named, imported, foldered, modified in others:
        if modified and modified.year >= FIRST and number > day_number(modified.year, modified.month, modified.day) + 1:       # a day more, for a camera on a journey
            return False
        if named and not imported and named[0] < year or foldered and foldered[0] < FIRST:                     # a photo of an old print
            return False
        if month == 1 and dated <= 15 and any(d and d[0] > year for d in (None if imported else named, foldered)):      # it was never set, and ran on for some days
            return False
    return True


class Taken:
    """The days that can stand, as (year, month, day) for each file, copies included. `moments` puts photos of one day in order, and `doubted` counts the others."""

    def __init__(self, db, last_year=None):
        self.days, self.moments, self.doubted, self.moved = {}, {}, 0, 0
        last_year = last_year or datetime.date.today().year
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'taken'").fetchone():
            return
        made = {r[0]: r[1] for r in db.execute("SELECT file_id, made FROM taken WHERE made != '' AND %s" % _sure(db))}
        if not made:
            return
        group = {r[0]: r[1] for r in db.execute("SELECT file_id, copy_group FROM copies")}
        said, copies = {}, {}
        for id, text in made.items():
            said.setdefault(group.get(id, -id), text)
        clocks, folders = clock.of_roots(db), {}
        for r in db.execute("SELECT f.id, f.dir_id, f.name, f.modified, d.root_id, d.path FROM files f JOIN dirs d ON d.id = f.dir_id WHERE f.kind = 'photo' AND f.sidecar = 0"):
            key = group.get(r["id"], -r["id"])
            if key in said:
                if r["path"] not in folders:
                    folders[r["path"]] = next((d for d in (folder_date(x, last_year) for x in reversed(r["path"].split("/"))) if d), None)
                copies.setdefault(key, []).append((r["id"], r["name"], folders[r["path"]], r["modified"], clocks[r["root_id"]], r["dir_id"]))
        days = {key: (int(text[:4]), int(text[5:7]), int(text[8:10])) for key, text in said.items()}
        around = {}               # the days of the photos in each folder, but not 1 January itself, which is in question
        for key, all in copies.items():
            if days[key][1:] != (1, 1):
                for _, _, _, _, _, place in all:
                    around.setdefault(place, set()).add(day_number(*days[key]))
        for key, all in copies.items():
            text, day = said[key], days[key]
            near = set().union(*(around.get(x[5], ()) for x in all)) if day[1:] == (1, 1) else ()
            if not believable(day, [(date_in(name, last_year), IMPORTED.match(name), foldered, there.day(modified)) for _, name, foldered, modified, there, _ in all], last_year, near):
                self.doubted += 1
                continue
            for id, name, foldered, modified, there, _ in all:
                self.days[id] = day
                self.moments[id] = there.moment(calendar.timegm(datetime.datetime.fromisoformat(text).timetuple()))
                before = made_on(name, foldered, modified, last_year, there)
                self.moved += bool(before and before[2] and abs(day_number(*before) - day_number(*day)) >= 2)

    def dated(self, id, facts):
        """The facts of a file with its day added. A reader who dates what the picture shows to an earlier year keeps that."""
        day = self.days.get(id)
        if not day or facts and "date" in facts and int(facts["date"][0][:4]) < day[0]:
            return facts
        return dict(facts or {}, date=["%04d-%02d-%02d" % day, 0.95, "taken"])


def with_camera(db):
    """The photos that name their camera, copies included. A date from before this was noted counts as a sign of one."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'taken'").fetchone():
        return set()
    found = {r[0] for r in db.execute("SELECT file_id FROM taken WHERE %s AND (camera IS NOT NULL OR made != '')" % _sure(db) if _noted(db) else "SELECT file_id FROM taken WHERE made != ''")}
    group = dict(db.execute("SELECT file_id, copy_group FROM copies"))
    groups = {group[i] for i in found if i in group}
    return found | {i for i, g in group.items() if g in groups}


def overrule(db, file_id):
    """Somebody corrected the date of this photo, so the camera's no longer counts, in no copy of it."""
    db.execute("UPDATE taken SET made = '' WHERE file_id = ? OR file_id IN (SELECT c.file_id FROM copies c JOIN copies o ON o.copy_group = c.copy_group WHERE o.file_id = ?)", (file_id, file_id))


def state(db):
    """Lines on what the pass has found so far."""
    opened, dated, failed = db.execute("SELECT COUNT(*), COALESCE(SUM(made != '' AND %s), 0), COUNT(failed) FROM taken" % _sure(db)).fetchone()
    found, n = Taken(db), lambda x: format(x, ",")
    return ["%s photos were looked into. %s hold the day they were taken, and %s could not be read." % (n(opened), n(dated), n(failed)),
            "  %s of these days are not used: the camera's clock was never set, or the name or folder says that the photo shows something older." % n(found.doubted),
            "  With copies, %s photos have their day from the camera. For %s it is two days or more from the day they had before." % (n(len(found.days)), n(found.moved))]
