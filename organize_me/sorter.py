"""Mine or theirs? "Theirs" means: you could get this file again from somewhere else.

This looks at names, sizes and dates in the inventory and never touches the drive. What the rules cannot tell stays
`unsure`, and questions.py hands it to Claude folder by folder.
"""
import fnmatch
import json
import re
from collections import namedtuple

from . import closed, cloud, inventory, known, marks, naming, records, worktrees
from .installers import Installers
from .projects import Projects

Verdict = namedtuple("Verdict", "answer confidence rule text final")


def says(answer, confidence, rule, text, final=False):
    return Verdict(answer, confidence, rule, text, final)


# ---------------------------------------------------------------- folders
PACKAGES = set("node_modules bower_components site-packages dist-packages __pycache__ .venv venv virtualenv pods .gradle .m2 "
               ".cargo .rustup .npm .yarn .pnpm-store .nuget .gem .cocoapods .pub-cache .conda anaconda3 miniconda3 anaconda "
               "miniconda .tox .eggs .terraform cellar deriveddata".split())
MAYBE_PACKAGES = {"pods", "cellar"}          # a person may have a folder of this name
CACHES = {"caches", "cache", "temporary internet files", "content.ie5", "inetcache", "code cache", "gpucache", ".cache",
          "webkitcache", "shadercache", "cacheddata"}
TRASH = {"$recycle.bin", "recycler", "recycled", ".trash", ".trashes", "trash", ".trash-1000"}
SYSTEM_DUST = {".spotlight-v100", ".fseventsd", ".temporaryitems", ".documentrevisions-v100", "system volume information",
               "__macosx", ".appledouble", "lost+found", "$windows.~bt", "$windows.~ws", "$winreagent", "$sysreset", "$getcurrent", "perflogs",
               "config.msi", "msocache", "onedrivetemp"}
GAMES = {"steamapps", "xboxgames", "epic games", "gog games", "riot games", "battle.net"}
# Where a Mac keeps what is shared through iCloud, OneDrive, Google Drive and Dropbox: the person's own folders, inside a folder for programs.
SHARED_FOLDERS = {"mobile documents", "cloudstorage"}
APP_DATA = {"appdata", "local settings", "application data", "application support", "group containers", ".config", ".local", ".var"}
UNIX = {"bin", "sbin", "lib", "lib64", "usr", "etc", "var", "opt", "system", "boot", "private", "proc", "sys", "nix", "snap"}
PERSONAL_DATA = {"addressbook": "contacts", "calendars": "calendars", "notes": "notes", "sticky notes": "notes", "messages": "messages",
                 "mobilesync": "phone backup", "favorites": "bookmarks", "voicememos": "voice memos", "signatures": "signatures"}
DOWNLOADED_SOURCE = re.compile(r"(-master|-main|-trunk|[-_]v?\d+\.\d+(\.\d+)*([-_.]?(src|source|rc\d+|beta\d*))?)$", re.I)
SOURCE_MARKS = {"license", "license.txt", "license.md", "copying", "readme", "readme.md", "readme.txt", "setup.py", "package.json",
                "makefile", "configure", "cmakelists.txt", "pom.xml", "cargo.toml", "go.mod"}
HINTS = {"downloads": "downloads", "download": "downloads", "my received files": "downloads",
         "itunes media": "music", "itunes music": "music", "music": "music", "my music": "music",
         "musik": "music", "musique": "music", "m\u00fasica": "music", "musica": "music", "muziek": "music",
         "t\u00e9l\u00e9chargements": "downloads", "descargas": "downloads", "transfer\u00eancias": "downloads", "scaricati": "downloads",
         "bilder": "camera", "fotos": "camera", "im\u00e1genes": "camera", "imagens": "camera", "immagini": "camera", "afbeeldingen": "camera",
         "movies": "films", "films": "films", "filme": "films", "tv shows": "films", "tv": "films",
         "books": "books", "ebooks": "books", "calibre library": "books",
         "dcim": "camera", "camera": "camera", "camera uploads": "camera", "my pictures": "camera"}
BUNDLE_WORDS = {"photo": "photo library", "video": "film project", "design": "design project", "document": "document",
                "sheet": "spreadsheet", "slides": "presentation", "data": "personal database"}


PROGRAMS = ("unpacked installer", "program folder")
OWN_FOLDERS = {"my documents", "my files", "photos", "pictures", "letters", "backup", "backups"}


class Folders:
    """The verdict and hints each folder passes to everything below it."""

    def __init__(self, db, me=()):
        self.db, self.me = db, {m.lower() for m in me}
        self.children, self.marks, self.remotes, self.told = {}, {}, {}, {}
        wanted = sorted(UNIX | {"system32", "syswow64", ".git", "application support", "preferences", "caches", "contents"})
        for parent, name in db.execute("SELECT parent_id, LOWER(name) FROM dirs WHERE LOWER(name) IN (%s)" % ",".join("?" * len(wanted)), wanted):
            self.children.setdefault(parent, set()).add(name)
        wanted = sorted(SOURCE_MARKS)
        for folder, name in db.execute("SELECT dir_id, LOWER(name) FROM files WHERE LOWER(name) IN (%s)" % ",".join("?" * len(wanted)), wanted):
            self.marks.setdefault(folder, set()).add(name)
        for folder, found in db.execute("SELECT d.parent_id, l.found FROM looked l JOIN files f ON f.id = l.file_id "
                                        "JOIN dirs d ON d.id = f.dir_id WHERE d.name = '.git' AND f.name = 'config'"):
            self.remotes[folder] = json.loads(found)
        for a in db.execute("SELECT * FROM answers ORDER BY who = 'person', id"):
            self.told.setdefault((a["root_id"], a["folder"]), []).append(a)
        self.others = {r[0] for r in db.execute("SELECT d.id FROM dirs d JOIN joined j ON j.root_id = d.root_id WHERE d.depth = 1 AND d.name = ? AND j.source LIKE ?", (cloud.OTHERS, cloud.SOURCE + "%"))}
        self.seen = {}
        self.copies = worktrees.Copies(db)
        projects = Projects(db)
        self.built, self.installers = projects.built, Installers(db, projects.inside)

    def _own(self, d, above):
        low = d["name"].lower()
        inside = self.children.get(d["id"], ())
        if d["id"] in self.others:
            return says("unsure", 0.5, "shared", "Someone else shared it with you. It lies in their drive, not in yours.")
        if low in TRASH:
            return says("unsure", 0.5, "trash", "It was put in the trash.", True)
        if low in SYSTEM_DUST:
            return says("theirs", 0.97, "computer", "A computer keeps this folder for itself.", True)
        if low in PACKAGES:
            return says("theirs", 0.97, "packages", "A package tool downloaded this and can do so again.", True)
        if d["id"] in self.built:
            return says("theirs", 0.93, "build output", "The tools of the software project around it wrote this, and can do so again.", True)
        if d["bundle_id"] == d["id"]:
            if d["bundle_kind"] == "program":
                return says("theirs", 0.93, "app", "Part of an app.", True)
            if low == ".git":
                return above  # the project around it already has its verdict
            if d["bundle_kind"] in BUNDLE_WORDS:
                return says("mine", 0.9, "bundle", "Part of a %s." % BUNDLE_WORDS[d["bundle_kind"]])
        if (low in ("windows", "winnt") and {"system32", "syswow64"} & set(inside)) or low in ("program files", "program files (x86)", "programdata"):
            return says("theirs", 0.96, "system", "Part of Windows or of a program installed on it.", True)
        if low in UNIX and len(self.children.get(d["parent_id"], set()) & UNIX) >= 4:
            return says("theirs", 0.93, "system", "Part of a computer's own system.", True)
        if d["secret"] and d["secret"] not in records.KINDS and not (above and above.rule == "personal data"):
            if d["secret"] == "browser profile":
                return says("mine", 0.7, "personal data", "A browser's own memory of you. It was not opened.")
            return says("mine", 0.93, "personal data", "Part of your %s. It was not opened." % d["secret"])
        if low in GAMES:
            return says("theirs", 0.9, "app", "A game that its shop can install again.")
        in_apps = above and above.rule in ("app data", "personal data")
        if low in CACHES and above:
            return says("theirs", 0.93, "cache", "A program keeps this for speed and makes it again.", True)
        if in_apps and low in PERSONAL_DATA:
            return says("mine", 0.9, "personal data", "Your %s." % PERSONAL_DATA[low])
        if low in APP_DATA or (low == "library" and {"application support", "preferences", "caches"} & set(inside)):
            return above if in_apps else says("theirs", 0.7, "app data", "Settings and data that a program keeps for itself.")
        if ".git" in inside:
            return self._project(d)
        if DOWNLOADED_SOURCE.search(d["name"]) and self.marks.get(d["id"]):
            return says("theirs", 0.88, "source download", "A downloaded copy of a published project.")
        return self._program(d)

    def _program(self, d):
        if d["id"] in self.installers.unpacked:
            return says("theirs", 0.9, "unpacked installer", "Part of an installer: the setup program and its parts lie in this folder.")
        if d["id"] in self.installers.installed:
            return says("theirs", 0.88, "program folder", "Part of a program: it and its libraries lie in this folder.")
        return None

    def _project(self, d):
        found = self.remotes.get(d["id"])
        if found is None or "failed" in found:
            return says("unsure", 0.5, "git", "A code project. Where it came from is not known yet.")
        if not found["remotes"]:
            return says("mine", 0.88, "git", "A code project that was never connected to another copy.")
        for remote in found["remotes"]:
            if self.me & {part.lower() for part in remote.split("/")}:
                return says("mine", 0.93, "git", "Your code project, also at %s." % remote)
        return says("unsure", 0.5, "git", "A code project connected to %s. Is that you?" % found["remotes"][0])

    def add(self, d):
        """(verdict or None, hints, answers given by Claude or the person)"""
        above, hints, told = self.seen.get(d["parent_id"], (None, frozenset(), ()))
        verdict = above if above and above.final else (self._own(d, above) or above)
        if above and above.rule == "app data" and d["name"].lower() in SHARED_FOLDERS:
            verdict = None
        hint = HINTS.get(d["name"].lower())
        if above and above.rule in PROGRAMS and (hint or d["name"].lower() in OWN_FOLDERS):         # a disc of photos has a setup program too
            verdict = None
        if hint and hint not in hints:
            hints = hints | {hint}
        low = d["name"].lower()
        tools = ("packages", "build output", *PROGRAMS)
        starts = verdict is not None and verdict.rule in tools and not (above and above.rule in tools) and low not in MAYBE_PACKAGES
        if self.copies.add(d) or starts:
            told = ()       # an answer for the project around it isn't about what a tool put inside; one for this folder, or below, is
        mine = self.told.get((d["root_id"], d["path"]))
        if mine:
            told = told + tuple(mine)
        self.seen[d["id"]] = (verdict, hints, told)


# ---------------------------------------------------------------- files
CAMERA = re.compile(r"^(IMG|DSC|DSCN|DSCF|PXL|MVI|VID|MOV|GOPR|G[HX]\d\d|SAM|CIMG|HPIM|DJI|WP|PICT|_MG|_DSC)[_-]?\d{3,}|^\d{3}_\d{4}\.|^P\d{7}\.|^(19|20)\d{6}[_-]\d{6}|"
                    r"^Photo (19|20)?\d\d-|^(19|20)\d\d-\d\d-\d\d \d\d[.-]\d\d", re.I)
NUMBERED = re.compile(r"^\d{1,10}( copy|[ _]?\(\d+\)|[_-]\d)?\.\w+$", re.I)
CHAT = re.compile(r"^(IMG|VID|AUD|PTT)-\d{8}-WA\d+|^WhatsApp |^signal-\d{4}", re.I)
SCREEN = re.compile(r"^(screen ?shot|screenshot|bildschirmfoto|captura)", re.I)
SCAN = re.compile(r"^(scan|scanned|img_scan|scn|epson|slide)(?![a-z])", re.I)
VOICE = re.compile(r"^(new )?recording|voice ?memo|^memo\b|interview", re.I)
# "Movies" is where every Mac keeps the person's own videos too, so a clip or a cut in there is not a published film.
OWN_VIDEO = re.compile(r"(?<![^\W_])(clips?|cut|rough|take|scene|footage|export|edit(ed)?|final|draft|test|trim(med)?|untitled|my|our)(?![^\W\d_])", re.I)
RELEASE = re.compile(r"\b(2160p|1080p|720p|480p|x26[45]|h\.?26[45]|blu-?ray|b[rd]rip|web-?(dl|rip)|hdtv|dvdrip|xvid)\b|\bS\d\dE\d\d\b", re.I)
PAPER = re.compile(r"^1-s2\.0-|^nihms[-\d]|^\d{4}\.\d{4,5}(v\d+)?\.pdf$|^10\.\d{4}|^s\d{5}-\d{3}", re.I)
GENERAL = re.compile(r"\b(manual|user'?s? guide|quick ?start|data ?sheet|handbook|instructions|brochure|catalogue?|blank)\b", re.I)
TRACK = re.compile(r"^(\d-)?\d{1,2}[ ._-]+\S")
PRIVATE = re.compile(
    r"(?<![a-z])(resume|r\u00e9sum\u00e9|cv|curriculum vitae|cover letter|invoices?|receipts?|statements?|bank|tax(es)?|1040|1099|w-?2|pay ?(slip|stub)|"
    r"lease|mortgage|deed|contract|will and|power of attorney|birth cert\w*|marriage cert\w*|passport|visa|permit|licen[cs]e scan|insurance|claim|"
    r"medical|medications?|prescription|lab results?|vet records?|diagnosis|letter (to|from)|budget|diary|journal entry|minutes|homework|"
    r"signed|quotation|payroll|timesheets?|boarding pass|itinerary|booking|tickets?|reservation|guest list|speech|thesis|essay|draft|my|our|family)(?![a-z])", re.I)
PRIVATE_FOLDER = re.compile(r"(?<![a-z])(invoices?|receipts?|statements?|bank|tax(es)?|contracts?|payslips?|insurance|medical|homework|letters)(?![a-z])", re.I)
# The same in German, French, Spanish, Portuguese, Italian and Dutch, for the papers that most people have.
PRIVATE_ELSEWHERE = re.compile(
    r"(?<!be)(?<!ver)rechnung|(?<!er)zeugnis|vertrag(?!smuster)|(?<!r\u00fcck)versicherung|kontoausz|(?<![a-z])("
    r"steuer(?!ung|ger|el)|einkommens?steuer|lohn(abrechnung|zettel)|gehalts|krankenkasse|lebenslauf|bewerbung|(?<!new )(?<!old )testament|patientenverf|vollmacht|geburtsurkunde|protokoll|tagebuch|hausaufgabe|"
    r"factur(?!al)|imp[o\u00f4]ts?(?![a-z])|avis d.imposition|relev[e\u00e9]s? d|bulletin de (paie|salaire)|contrat|assurance|bail(?![a-z])|quittance|ordonnance|lettre|devoirs|"
    r"impuesto|declaraci[o\u00f3]n de la renta|n[o\u00f3]mina(?![a-z])|recibo|seguro(?![a-z])|curr[i\u00ed]culo?(?![a-z])|deberes|"
    r"fatura|imposto(?![a-z])|extrac?to(?![a-z])|fattur|imposte(?![a-z])|busta paga|ricevut|bolletta|assicurazione|"
    r"belasting|loonstrook|huurcontract|rekening|verzekering)", re.I)
GENERAL_ELSEWHERE = re.compile(r"handbuch|anleitung|vorlage(?![a-z])|formular(?![a-z])|mode d.emploi|notice d|manuel d|manual de|instrucciones|instru[c\u00e7][o\u00f5]es|istruzioni|manuale|handleiding", re.I)
SOFTWARE_TEXT = re.compile(r"^(readme|licen[cs]e|copying|changelog|changes|notice|authors|install|eula|release ?notes)\b", re.I)
EDITABLE = {"doc", "docx", "docm", "odt", "rtf", "txt", "md", "pages", "wpd", "wps", "tex", "gdoc"}
FROM_CAMERA_RAW = {"cr2", "cr3", "nef", "arw", "dng", "orf", "rw2", "raf", "srw", "pef", "heic", "heif"}
MAIL_HOSTS = ("mail.", "outlook.", "webmail.")
SHARED_HOSTS = ("docs.google", "drive.google", "googleusercontent", "dropbox", "icloud", "onedrive", "sharepoint", "wetransfer", "box.com", "slack")


def _own_among_programs(name, words, kind, ext, media):
    """Whether a file in the folder of a program or installer looks like one that the person put there. The other rules then judge it."""
    if kind in ("email", "contacts") or media and (CAMERA.search(name) or CHAT.search(name)):
        return True
    if SOFTWARE_TEXT.search(name) or GENERAL.search(words):
        return False
    return ext in EDITABLE - {"txt", "md", "rtf"} or kind in ("sheet", "slides") or kind == "document" and bool(PRIVATE.search(words))


def judge(f, verdict, hints, notes=None):
    """The rules for one file, strongest first."""
    name, kind, ext = f["name"], f["kind"], f["ext"]
    size = f["size"] or 0
    words = name.replace("_", " ")
    if naming.is_dust(name):
        return says("theirs", 0.97, "computer", "A computer wrote this beside your files.")
    if kind in ("link", "special"):
        return says("theirs", 0.8, "link", "Only a pointer to something else.")
    if verdict and verdict.final:
        return verdict
    if f["secret"] in records.KINDS:
        return says("mine", 0.93, "about people", "It looks like a record about a patient, pupil, client or employee, or lies among such, so it stays closed until you decide.")
    if f["secret"]:
        return says("mine", 0.93, "secret", "It holds keys, passwords, cookies or mail, so it stays closed.")
    media = kind in ("photo", "video")
    if verdict and not (verdict.rule in PROGRAMS and _own_among_programs(name, words, kind, ext, media)):
        return verdict
    if RELEASE.search(name.replace(".", " ")) and kind in ("video", "archive", "data", "audio"):
        return says("theirs", 0.95, "release name", "Named like a published film or show.")
    if media and CHAT.search(name):
        return says("mine", 0.8, "chat", "Someone sent this in a chat.")
    if media and CAMERA.search(name):
        return says("mine", 0.78 if "downloads" in hints else 0.95, "camera", "Named the way a camera or phone does.")
    if ext in FROM_CAMERA_RAW:
        return says("mine", 0.93, "camera", "A kind of photo that only cameras make.")
    if media and NUMBERED.match(name) and "dcim" not in f["path_low"]:
        return says("unsure", 0.5, "numbered", "Its name is only a number, as saved, sorted and scanned pictures often have.")
    if kind == "photo" and SCREEN.search(name):
        return says("mine", 0.8, "screenshot", "A picture of your own screen.")
    if kind in ("photo", "document") and SCAN.search(name) and ext not in EDITABLE:
        return says("mine", 0.87, "scan", "Named the way a scanner does.")
    if kind == "audio" and VOICE.search(words):
        return says("mine", 0.9, "recording", "Named like a voice recording.")
    if kind in ("email", "contacts"):
        return says("mine", 0.92, "mail", "Mail, contacts or a calendar.")
    if kind == "installer":
        return says("theirs", 0.93, "installer", "Installs a program.")
    if kind in ("program", "font"):
        return says("theirs", 0.9, "program part", "A font or a part of a program.")
    if kind == "ebook":
        return says("theirs", 0.88, "book", "A published book.")
    if kind == "disk-image":
        return says("theirs", 0.7, "disk image", "A copy of a disc, most often a program.")
    general = GENERAL.search(words) or GENERAL_ELSEWHERE.search(words)
    if ext == "pdf" and PAPER.search(name):
        return says("theirs", 0.92, "paper", "Named the way a journal names its articles.")
    papers = kind in ("document", "sheet", "slides", "archive") or ext in ("jpg", "jpeg", "png", "tif", "tiff")
    if papers and (PRIVATE.search(words) or PRIVATE_ELSEWHERE.search(words)) and not general:
        return says("mine", 0.85, "private words", "Its name is about your own life.")
    folder = f["folder"].replace("_", " ")         # of "Invoices/2021" the first part says it
    if papers and ext != "png" and (PRIVATE_FOLDER.search(folder) or PRIVATE_ELSEWHERE.search(folder)) and not general:
        return says("mine", 0.75, "private folder", "Its folder is about your own life.")
    if notes and notes.get("downloaded"):
        hosts = notes.get("hosts") or []
        if any(m in h for h in hosts for m in MAIL_HOSTS):
            return says("mine", 0.75, "download mark", "It came to you by mail.")
        if hosts and not any(s in h for h in hosts for s in SHARED_HOSTS):
            return says("theirs", 0.75, "download mark", "Downloaded from %s." % hosts[-1])
    if SOFTWARE_TEXT.search(name) and kind in ("document", "other", "web"):
        return says("theirs", 0.65, "program text", "The kind of text that comes with a program.")
    if ext == "pdf" and general:
        return says("theirs", 0.8, "manual", "A manual or a form that was published.")
    if kind == "audio":
        if ext in ("amr", "caf", "opus") or (ext in ("wav", "aif", "aiff") and not TRACK.search(name)):
            return says("mine", 0.72, "own sound", "A format used more for recording than for selling music.")
        if TRACK.search(name) or "itunes media" in f["path_low"]:
            return says("theirs", 0.86, "music", "Named like a track of a published album.")
        return says("unsure", 0.5, "sound", "Music or a recording: the name does not say.")
    if "downloads" in hints:
        return says("unsure", 0.5, "downloads", "It is among downloads, and the name does not say more.")
    if kind == "video":
        if "films" in hints and (ext == "mov" or OWN_VIDEO.search(words)):
            return says("mine", 0.72, "own video", "It is in a folder of films, but named like a video that somebody made.")
        if "films" in hints:
            return says("theirs", 0.8, "film", "It is in a folder of films.")
        if ext in ("mkv", "flv", "rmvb"):
            return says("unsure", 0.5, "video", "Published films often have this format.")
        return says("mine", 0.72, "own video", "A video that is not named like a published one.")
    if kind == "design":
        return says("mine", 0.8, "own work", "A working file of a design program.")
    if ext in EDITABLE:
        return says("mine", 0.8, "own work", "A document made for writing in.")
    if kind in ("sheet", "slides"):
        return says("mine", 0.8, "own work", "A sheet or presentation made for working in.")
    if ext == "pdf" and "books" in hints:
        return says("theirs", 0.75, "book", "It is in a folder of books.")
    if kind == "photo":
        if "camera" in hints:
            return says("mine", 0.82, "own photo", "It is in a folder of photos.")
        if ext in ("jpg", "jpeg", "tif", "tiff") and size >= 300000:
            return says("mine", 0.7, "own photo", "A photo that is not named like a downloaded one.")
        return says("unsure", 0.5, "picture", "A picture: the name does not say whose.")
    return says("unsure", 0.5, "no sign", "Neither the name nor the folder says.")


def neighbors(judged):
    """In a folder of mostly private papers, a file that says nothing is likely one of them."""
    known = [v for f, v in judged if v.answer != "unsure" and v.rule not in ("computer", "link")]
    if len(known) >= 3 and all(v.answer == "mine" for v in known) and len(known) * 2 >= sum(v.rule != "computer" for _, v in judged):
        verdict = says("mine", 0.66, "neighbors", "The files beside it are yours.")
        return [(f, verdict if v.answer == "unsure" and v.rule in ("no sign", "picture", "sound") else v) for f, v in judged]
    return judged


def sort_files(job, me=None, units=False):
    """Sorts every file. With `units`, also returns what known.py needs to choose files to look up."""
    db = job.db
    job.uses_drive = False
    if me:
        db.execute("INSERT OR REPLACE INTO meta VALUES ('me', ?)", (json.dumps(sorted(set(me))),))
    row = db.execute("SELECT value FROM meta WHERE key = 'me'").fetchone()
    job.check("Reading the folders")
    closed.by_person(job)
    closed.drop(job)
    folders = Folders(db, json.loads(row[0]) if row else ())
    reasons, count, batch = {}, 0, []

    def save(judged):
        for f, v in judged:
            key = (v.rule, v.text)
            if key not in reasons:
                reasons[key] = inventory.reason_id(db, *key)
            batch.append((f["id"], v.answer, v.confidence, reasons[key]))

    for d in db.execute("SELECT * FROM dirs ORDER BY id").fetchall():  # a folder's number is above its parent's
        folders.add(d)
        verdict, hints, told = folders.seen[d["id"]]
        named = next((p for p in reversed(d["path"].split("/")) if any(c.isalpha() for c in p)), d["name"])
        files = [dict(f, secret=f["secret"] or d["secret"], path_low=d["path"].lower(), folder=named) for f in db.execute(
            "SELECT id, name, ext, kind, size, modified, secret, sidecar FROM files WHERE dir_id = ?", (d["id"],))]
        if not files:
            continue
        notes = {}
        for name, found in db.execute("SELECT f.name, l.found FROM files f JOIN looked l ON l.file_id = f.id WHERE f.dir_id = ? AND f.sidecar = 1", (d["id"],)):
            notes[name[2:]] = json.loads(found)
        judged = neighbors([(f, judge(f, verdict, hints, notes.get(f["name"]))) for f in files])
        if d["id"] in folders.copies.inside and not (verdict and verdict.final):
            compared = folders.copies.compare(d, files)
            judged = [(f, v if v.rule == "computer" else says(*compared[f["id"]])) for f, v in judged]
        if told:
            by_person = [a for a in told if a["who"] == "person"]          # what the listing shows of an installer or program is surer than what Claude was asked about a folder
            judged = [(f, v if v.rule == "computer" else _told(f, by_person if v.rule in PROGRAMS else told) or v) for f, v in judged]
        save(judged)
        count += len(files)
        if len(batch) > 5000:
            _write(db, batch)
            job.check("%s files sorted" % format(count, ","))
    _write(db, batch)
    _own_books(db)
    _use_copies(db)
    idle = marks.apply(db)          # first, because a mark for a whole group names the reason that the rules gave
    found = known.Units(db, job.work) if units or db.execute("SELECT 1 FROM proofs WHERE listed = 1").fetchone() else None
    if found:
        known.apply(db, found)
        again = [tuple(m) for m in marks.apply(db, again=True)]
        idle = [m for m in idle if tuple(m) in again]
    db.commit()
    totals = dict(db.execute("SELECT answer, COUNT(*) FROM sorted GROUP BY answer").fetchall())
    job.say("Sorted %s files: %s" % (format(count, ","), ", ".join("%s %s" % (format(totals.get(a, 0), ","), a) for a in ("mine", "theirs", "unsure"))))
    lines = folders.copies.summary()
    if lines != job.told:           # `run` sorts more than once
        job.told = lines
        for line in lines:
            job.say(line)
    if idle:        # a new answer of Claude's, say, has replaced the one that the person marked
        job.say("Some of the person's marks (%d) have no files: the reason they were made for is gone, or more exact marks cover the same files. Mark the files again, or use `answer --by person`:" % len(idle))
        for m in idle[:10]:
            job.say("  %s: %s, %s" % (m["answer"], m["folder"] or "all drives", " ".join(filter(None, (m["name"], m["rule"], m["text"])))))
    return found


def _told(f, told):
    if f["sidecar"]:
        return None
    for a in sorted(reversed(told), key=lambda a: a["who"] != "person"):  # the person first, then the nearest folder
        if fnmatch.fnmatchcase(f["name"].lower(), a["names"].lower()):
            if a["answer"] == "collected":      # each item is from elsewhere, so none needs reading; the choice is the person's
                return says("theirs", max(0.9, a["confidence"]), "collected", a["reason"])
            return says(a["answer"], a["confidence"], a["who"], a["reason"])
    return None


def _write(db, batch):
    db.executemany(
        "INSERT INTO sorted VALUES (?, ?, ?, ?) ON CONFLICT (file_id) DO UPDATE SET answer = excluded.answer, "
        "confidence = excluded.confidence, reason_id = excluded.reason_id WHERE answer != excluded.answer "
        "OR confidence != excluded.confidence OR reason_id != excluded.reason_id", batch)
    batch.clear()


# What a copy may be judged by. These rules and answers are about the file itself. The second ones only know the folder, and a program's folder can hold
# a picture or paper of the person's, so they speak only for kinds that people don't make. No rule counts how many copies there are:
# the person's own photo may be on each of their computers and in the cloud.
BOOK_SOURCES = ("doc", "docx", "odt", "rtf", "pages", "tex", "wpd", "wps", "indd", "md", "gdoc")
KNOWS_FILE = ("installer", "program part", "release name", "music", "book", "paper", "manual", "download mark", "claude", "person", "collected")
KNOWS_FOLDER = ("system", "app", "packages", "source download", *PROGRAMS)
MADE_BY_PEOPLE = ("photo", "video", "audio", "document", "sheet", "slides", "design", "email", "contacts", "archive")


def _own_books(db):
    """What lies among books or looks like one is the person's own when the text that it was made from is theirs too."""
    from .versions import Name          # versions.py uses the labels, which use much else
    books = db.execute("SELECT f.id, f.dir_id, f.name FROM files f JOIN sorted s ON s.file_id = f.id JOIN reasons r ON r.id = s.reason_id "
                       "WHERE r.rule = 'book' AND f.ext IN ('pdf', 'epub')").fetchall()
    if not books:
        return
    named = {}
    for id, folder, name in books:
        name = Name(name)
        if name.key:
            named.setdefault((None if name.strong else folder, name.key), []).append(id)
    found = set()
    for folder, name in db.execute("SELECT f.dir_id, f.name FROM files f JOIN sorted s ON s.file_id = f.id WHERE s.answer = 'mine' AND f.ext IN (%s)" % ",".join("?" * len(BOOK_SOURCES)), BOOK_SOURCES):
        name = Name(name)
        found.update(named.get((None if name.strong else folder, name.key), ()))
    reason = inventory.reason_id(db, "own book", "You have the text that it was made from.")
    db.executemany("UPDATE sorted SET answer = 'mine', confidence = 0.8, reason_id = ? WHERE file_id = ?", [(reason, id) for id in sorted(found)])


def _use_copies(db):
    """A file nobody can place gets the answer of its copies, when those agree."""
    listed = lambda words: "(%s)" % ", ".join("'%s'" % w for w in words)  # noqa: E731
    fits = {"mine": "1", "theirs": "(r.rule IN %s OR r.rule IN %s AND f.kind NOT IN %s)" % (listed(KNOWS_FILE), listed(KNOWS_FOLDER), listed(MADE_BY_PEOPLE))}
    for answer, text in (("theirs", "It is a copy of a file you could get again."), ("mine", "It is a copy of a file of yours.")):
        other = "mine" if answer == "theirs" else "theirs"
        reason = inventory.reason_id(db, "copy", text)
        db.execute(
            "UPDATE sorted SET answer = ?, confidence = 0.7, reason_id = ? WHERE answer = 'unsure' "
            "AND reason_id NOT IN (SELECT id FROM reasons WHERE rule IN ('claude', 'person', 'trash', 'working copy')) AND file_id IN ("
            "SELECT file_id FROM copies WHERE copy_group IN (SELECT c.copy_group FROM copies c JOIN sorted s ON s.file_id = c.file_id "
            "JOIN reasons r ON r.id = s.reason_id JOIN files f ON f.id = c.file_id "
            "GROUP BY c.copy_group HAVING SUM(s.answer = ? AND s.confidence >= 0.75 AND " + fits[answer] + ") > 0 AND SUM(s.answer = ?) = 0))",
            (answer, reason, answer, other))
