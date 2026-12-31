"""Cloud drives such as Google Drive: which folders belong to one, and how the list of one gets here without its app.

With the app of the service on the computer, the cloud drive is a folder and is listed like any other. Without it, Claude asks its Google Drive connector for
the list, page by page, and `cloud` takes the answers in as they came. Files of such a list have no contents here, so they are marked like those of
another computer (`cloud = 2`), and no step opens them.
"""
import datetime
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

from . import inventory, naming, several
from .work import Refused

GOOGLE = "Google Drive"
SOURCE = "cloud:"               # as several.CLOUD, which may not be loaded yet here
MY_DRIVE = {"my drive", "mi unidad", "mon drive", "meine ablage", "il mio drive", "meu drive", "o meu disco", "mijn drive", "min enhet", "mit drev", "min disk", "m\u00f3j dysk", "\u30de\u30a4\u30c9\u30e9\u30a4\u30d6"}
SHORTCUTS = ".shortcut-targets-by-id"       # Google's app keeps this folder beside "My Drive"
AT_HOME = (("onedrive", "OneDrive"), ("dropbox", "Dropbox"), ("google drive", GOOGLE), ("icloud drive", "iCloud Drive"), ("iclouddrive", "iCloud Drive"))
SERVICES = (("googledrive", GOOGLE), ("onedrive", "OneDrive"), ("dropbox", "Dropbox"), ("box", "Box"))
POINTERS = {"gdoc", "gsheet", "gslides", "gdraw", "gform", "gmap", "gsite", "gscript", "gjam", "gvid", "gtable"}
HOME = re.compile(r"^(?:/Users/[^/]+|/home/[^/]+|[A-Za-z]:/Users/[^/]+)/([^/]+)", re.I)


def service(path):
    """The cloud drive that a folder belongs to, by its address on the computer, or None. An old copy of such a folder on another drive is not one."""
    path = path.replace("\\", "/")
    low = path.lower()
    found = re.search(r"/library/cloudstorage/([^/]+)", low)
    if found:
        return next((name for start, name in SERVICES if found[1].startswith(start)), None)
    if re.search(r"/library/mobile documents(/|$)", low):
        return "iCloud Drive"
    if low.startswith("/volumes/googledrive"):
        return GOOGLE
    top = re.match(r"^[a-z]:/([^/]+)", low)
    if top and _of_google(top[1]):
        return GOOGLE
    found = HOME.match(path)
    if found:
        name = found[1].lower()
        if _of_google(name):
            return GOOGLE
        return next((shown for start, shown in AT_HOME if re.match(re.escape(start) + r"($| ?[-(])", name)), None)
    return None


def _of_google(name):
    """"My Drive", also with the account behind it, as Google's app writes it when there are two."""
    return re.sub(r" \([^()]*\)$", "", name) in MY_DRIVE | {"shared drives"}


def is_pointer(path):
    """A Google Doc on a computer is only a note that says where it is on the web, and whose account it is in."""
    return naming.extension(re.split(r"[\\/]", str(path))[-1]) in POINTERS


def hides_state(path, system=os.name):
    """
    Whether this folder lies on the drive that Google's app shows on Windows. Windows then doesn't say which files are only in the cloud, so all count as
    such: opening one could download it. A Mac says so for each file, and files that the app mirrors lie on the computer's own disk.
    """
    if system != "nt":
        return False
    path = str(path)
    at = os.path.abspath(path[4:] if path.startswith("\\\\?\\") and not path.startswith("\\\\?\\UNC\\") else path)
    while at not in _known:
        above = os.path.dirname(at)
        if _top_of_google(at):
            _known[at] = True
        elif above == at:
            _known[at] = False
        else:
            _known[at] = hides_state(above, system)
    return _known[at]


_known = {}


def _top_of_google(folder):
    if _label(folder) == "google drive":
        return True
    try:
        inside = {n.lower() for n in os.listdir(folder)} if os.path.isdir(os.path.join(folder, SHORTCUTS)) else ()
    except OSError:
        return False
    return any(_of_google(n) for n in inside)


def _label(folder):
    """The name of the drive that this folder is the top of, on Windows."""
    if sys.platform != "win32" or os.path.dirname(folder) != folder:
        return ""
    import ctypes
    name = ctypes.create_unicode_buffer(261)
    ctypes.windll.kernel32.GetVolumeInformationW(ctypes.c_wchar_p(folder), name, 261, None, None, None, None, 0)
    return name.value.lower()


# ---------- the list of a drive, from a connector ----------

FOLDER = "application/vnd.google-apps.folder"
SHORTCUT = "application/vnd.google-apps.shortcut"
OWN_KINDS = {"document": "gdoc", "spreadsheet": "gsheet", "presentation": "gslides", "drawing": "gdraw", "form": "gform"}      # as Google's app names them on a computer
MINE, SHARED_DRIVES, OTHERS = "My Drive", "Shared drives", "Shared with me"
OUTSIDE = "Outside My Drive"        # the person's own files in folders that aren't on the list, mostly folders of others
ENDINGS = {"application/pdf": "pdf", "application/msword": "doc", "application/vnd.ms-excel": "xls", "application/vnd.ms-powerpoint": "ppt", "application/rtf": "rtf", "text/rtf": "rtf",
           "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
           "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx", "application/vnd.oasis.opendocument.text": "odt", "application/epub+zip": "epub",
           "application/zip": "zip", "application/x-zip-compressed": "zip", "text/plain": "txt", "text/csv": "csv", "text/html": "html",
           "image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/tiff": "tif", "image/heif": "heic", "image/heic": "heic", "image/webp": "webp",
           "video/mp4": "mp4", "video/quicktime": "mov", "video/x-msvideo": "avi", "audio/mpeg": "mp3", "audio/mp4": "m4a", "audio/x-m4a": "m4a", "audio/wav": "wav", "audio/x-wav": "wav"}


def items(answer):
    """(files, token of the next page or None) from an answer as the connector gave it, however it was wrapped."""
    found, tokens = [], []

    def walk(x):
        if isinstance(x, str):
            if x.lstrip()[:1] in ("{", "["):
                try:
                    walk(json.loads(x))
                except ValueError:
                    pass
        elif isinstance(x, list):
            for part in x:
                walk(part)
        elif isinstance(x, dict):
            if isinstance(x.get("id"), str) and isinstance(x.get("mimeType"), str) and isinstance(x.get("title", x.get("name")), str):
                found.append(x)
                return
            if isinstance(x.get("nextPageToken"), str) and x["nextPageToken"]:
                tokens.append(x["nextPageToken"])
            for part in x.values():
                if not isinstance(part, str) or part.lstrip()[:1] in ("{", "["):
                    walk(part)

    walk(answer)
    return found, tokens[-1] if tokens else None


def _facts(x):
    """What is kept of one file: nothing of its contents, and nobody's address. `by` only tells owners apart, until the list is whole."""
    parents = x.get("parents") or []
    size = x.get("fileSize", x.get("size"))
    owner = x.get("owner") or x.get("owners")
    return {"id": x["id"], "by": hashlib.sha256(json.dumps(owner, sort_keys=True).lower().encode()).hexdigest()[:12] if owner else None, "ending": x.get("fileExtension"), "name": x.get("title", x.get("name")), "type": x["mimeType"], "parent": x.get("parentId") or (parents[0] if parents else None),
            "size": int(size) if str(size or "").isdigit() else None, "modified": _seconds(x.get("modifiedTime")), "created": _seconds(x.get("createdTime")),
            "drive": x.get("sharedDriveId") or x.get("driveId"), "shared": bool(x.get("sharedWithMeTime")), "trashed": bool(x.get("trashed"))}


def _seconds(text):
    try:
        return datetime.datetime.fromisoformat(re.sub(r"(\.\d+)?Z$", "+00:00", text)).timestamp()
    except (TypeError, ValueError):
        return None


def take(job, paths, name=None, part=False):
    """
    Keeps the pages of a list. After the last one, the list joins the others and takes the place of an older one of the same drive.
    Returns (files so far, token of the next page or None, name of the drive, what else would ask for the next page). With `part`, what is there is taken for the whole.
    """
    job.uses_drive = False
    name = name or GOOGLE
    waiting = job.work / ("cloud-%s.partial" % (re.sub(r"[^\w-]+", "-", name).strip("-").lower() or "drive"))
    token, kept, found = None, [], []
    for path in paths:
        try:
            answer = json.loads(Path(path).read_text("utf-8-sig"))
        except OSError as error:
            raise Refused("%s can't be read: %s." % (path, error.strerror or error)) from None
        except ValueError:
            raise Refused("%s is not a whole answer of the connector: it is not valid JSON. Nothing of it was kept." % path) from None
        found, token = items(answer)
        if not found and not token and not isinstance(answer, (list, dict)):
            raise Refused("%s holds no list of files." % path)
        kept += [_facts(x) for x in found]
    if kept:
        with open(waiting, "a", encoding="utf-8") as out:
            out.writelines(json.dumps(f, ensure_ascii=False) + "\n" for f in kept)
    known = {}
    if waiting.exists():
        for line in waiting.read_text("utf-8").splitlines():
            f = json.loads(line)
            if f["id"] not in known or (f["modified"] or 0) >= (known[f["id"]]["modified"] or 0):       # pages can repeat a file
                known[f["id"]] = f
    count = sum(f["type"] != FOLDER for f in known.values())
    if token and not part:
        return count, token, name, _go_on(found)
    if not count:
        raise Refused("There are no files in these answers. The list of %s was left as it is." % name)
    built = job.work / "cloud-list.partial"
    open(built, "wb").close()
    try:
        build(built, known, name)
        _, count = several._take_in(job, built, None, name, SOURCE + hashlib.sha256(name.encode()).hexdigest()[:16])
    finally:
        open(built, "wb").close()               # emptied and not deleted, because some shared folders refuse that
    open(waiting, "wb").close()
    return count, None, name, None


def _go_on(found):
    """The condition that asks for the files after this page, when they came in the order of their change. It is short, where tokens are long, and names the last file again."""
    times = [x.get("modifiedTime") for x in found]
    if len(times) < 2 or not all(isinstance(t, str) for t in times) or times[0] == times[-1] or times not in (sorted(times), sorted(times, reverse=True)):
        return None
    return "modifiedTime %s '%s'" % (">=" if times[0] < times[-1] else "<=", times[-1])


def build(path, known, name):
    """An inventory of its own from the files of a list: {id: facts}."""
    db = inventory.connect(path, write=True)
    now = time.time()
    root = db.execute("INSERT INTO roots (path, label, computer, started, finished) VALUES ('/', ?, ?, ?, ?)", (name, name, now, now)).lastrowid
    known = {i: f for i, f in known.items() if not f["trashed"]}
    lost = {}           # folders that hold listed files and aren't listed themselves. The one that holds the most of the person's own is the top of their drive.
    for f in known.values():
        if f["parent"] and f["parent"] not in known and not f["drive"] and not f["shared"]:
            lost[f["parent"]] = lost.get(f["parent"], 0) + 1
    top = max(sorted(lost), key=lambda k: (k.startswith("0A"), lost[k])) if lost else None       # Google's numbers for the top of a drive begin so
    owners = [f["by"] for f in known.values() if f["parent"] == top and top and f.get("by")]          # only the person's own files lie directly in there
    me = max(sorted(set(owners)), key=owners.count) if owners else None
    folders, taken = {}, set()

    def folder(key, name, parent):
        if key not in folders:
            up = folders.get(parent)
            name = _free(taken, up["id"] if up else 0, name)
            place = "%s/%s" % (up["path"], name) if up and up["path"] else name if up else ""
            secret, bundle = inventory.folder_facts(name, place, up)
            new = db.execute("INSERT INTO dirs (root_id, parent_id, name, path, depth, state, secret, bundle_kind) VALUES (?, ?, ?, ?, ?, 'done', ?, ?)",
                             (root, up and up["id"], name, place, up["depth"] + 1 if up else 0, secret, bundle)).lastrowid
            bundle_id = up and up["bundle_id"] or (new if bundle else None)
            db.execute("UPDATE dirs SET bundle_id = ? WHERE id = ?", (bundle_id, new))
            folders[key] = {"id": new, "path": place, "depth": up["depth"] + 1 if up else 0, "secret": secret, "bundle_kind": bundle, "bundle_id": bundle_id}
        return key

    folder("", name, None)

    def around(f):
        """The key of the folder that holds this file, made with all those around it."""
        own, way, seen = bool(me) and f.get("by") == me, [], {f["id"]}
        while f["parent"] in known and f["parent"] not in seen and known[f["parent"]]["type"] == FOLDER:
            f = known[f["parent"]]
            seen.add(f["id"])
            way.append(f)
        if f["drive"]:
            at = folder("drive " + f["drive"], _name(known.get(f["drive"], {}).get("name") or "Shared drive %s" % f["drive"][-4:]), folder("drives", SHARED_DRIVES, ""))
        elif f["parent"] == top and top:
            at = folder("mine", MINE, "")
        else:
            at = folder("outside", OUTSIDE, "") if own else folder("others", OTHERS, "")
        box = at
        for f in reversed(way):
            at = folder((box, f["id"]), _name(f["name"]), at)
        return at

    for f in sorted(known.values(), key=lambda f: (f["name"], f["id"])):
        if f["type"] in (FOLDER, SHORTCUT):         # a shortcut only points to a file that is listed by itself
            continue
        up = folders[around(f)]
        said = _name(f["name"])
        kind = f["type"].rpartition("application/vnd.google-apps.")[2] if f["type"].startswith("application/vnd.google-apps.") else None
        if kind:
            said += "." + OWN_KINDS.get(kind, "g" + re.sub(r"\W", "", kind))
        else:
            said = _ended(said, f)
        said = _free(taken, up["id"], said)
        db.execute("INSERT INTO files (dir_id, name, ext, kind, size, modified, created, secret, sidecar) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (up["id"], said, naming.extension(said), naming.kind_of(said), f["size"], f["modified"], f["created"], naming.secret_file(said, f["size"]), int(naming.is_sidecar(said))))
    db.commit()
    db.close()


def _name(text):
    """The name as Google's app would write it on a computer, so that copies are found by name."""
    return inventory.text_of(re.sub(r"[/\x00-\x1f]", "_", text))[0].strip() or "Untitled"


def _ended(name, f):
    """The name with the ending that says what the file is, when its title has none that does. In Google Drive a title needs no ending."""
    if naming.kind_of(name) != "other" or f["type"] == "text/plain" and naming.extension(name):
        return name
    given = str(f.get("ending") or "").lower()
    ending = given if naming.kind_of("a." + given) != "other" else ENDINGS.get(f["type"])
    return "%s.%s" % (name, ending) if ending else name


def _free(taken, folder, name):
    """Google Drive allows two files of one name in one folder. A list of folders and files doesn't."""
    stem, dot, end = name.rpartition(".")
    number, free = 1, name
    while (folder, free) in taken:
        free = "%s (%d)%s%s" % (stem or end, number, dot if stem else "", end if stem else "")
        number += 1
    taken.add((folder, free))
    return free
