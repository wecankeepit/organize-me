"""The setup that a person starts themselves: one folder to link in the Claude app that names many others.

Claude Code reads `permissions.additionalDirectories` from the settings file in the folder that a session is opened in, once the person has said that
they trust that folder. This writes such a file. Giving Claude folders is the person's step: Claude must not start this and must not write that file.

It names only folders that the app would probably accept one by one. The app's own rules aren't published, so where this can't tell, a folder is left out with
the reason. It reads names of folders, one level into each folder it may name, and writes three files in the one new folder.
"""
import http.server
import json
import os
import re
import secrets
import stat
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from . import drives, naming, scan

NAME = "organize-me folders"
PROGRAM = Path(__file__).resolve().parent.parent
SYSTEM = {"windows", "windows.old", "program files", "program files (x86)", "programdata", "perflogs", "recovery", "msocache", "$recycle.bin", "$windows.~bt", "$windows.~ws",
          "system volume information", "config.msi", "onedrivetemp", "documents and settings", "system", "library", "applications", "backups.backupdb", "lost+found", "found.000"}
TOPS = {"bin", "boot", "dev", "etc", "lib", "opt", "private", "proc", "root", "run", "sbin", "srv", "sys", "usr", "var"} if os.name != "nt" else set()      # at the top of a Mac or Linux
IN_HOME = {"appdata", "application data", "local settings", "library", "applications", "snap"}
CLAUDE = {"claude", "claude code", "claude-code", "anthropicclaude", "anthropic"}
PLUGGED_KINDS = drives.LOCAL | {"vfat", "msdos", "exfat", "ntfs", "ntfs3", "fuseblk", "hfsplus", "apfs"}
HIDDEN = 0x2 | 0x4                      # Windows: hidden, system
WAIT = 1800                             # seconds without a click before it ends by itself
WISHES = "also on the maps.json"          # cloud drives that the person wants, which no folder can stand for
CLOUD_DRIVES = ("Google Drive",)
START = "When someone says \"organize my files\""
README = """This folder lets the Claude app reach the folders that you chose, without linking each one.

In the Claude app, open this folder in the Code tab with Local chosen, and say "organize my files".
To change the list, start "Choose folders" in the organize-me folder again.
Leaving a folder off the list does not keep Claude from reading it in every mode.
To take everything back, unlink this folder in the app, or delete it. Your files are somewhere else and stay as they are.
"""


class Left(Exception):
    """This folder is not named, for the reason in the message."""


# ---------- which folders may be named ----------

def claude_places(home, environ):
    """Where Claude keeps its own files."""
    places = [os.path.join(home, *p) for p in ((".claude",), ("AppData", "Roaming", "Claude"), ("AppData", "Local", "Claude"), ("AppData", "Local", "AnthropicClaude"), ("AppData", "Local", "Packages"),
                                               ("Library", "Application Support", "Claude"), (".config", "Claude"))]
    places += [os.path.join(environ[k], "Claude") for k in ("APPDATA", "LOCALAPPDATA") if environ.get(k)]
    return places + [environ[k] for k in ("CLAUDE_CONFIG_DIR",) if environ.get(k)]


def check(path, home, environ=os.environ):
    """Raises Left when this folder must not be named. The names of the folders inside it are looked at in `inside`."""
    path = str(path)
    if path.startswith(("\\\\", "//")):
        raise Left("It is on a network")
    if not os.path.isabs(path):
        raise Left("Its place can't be made out")
    name = os.path.basename(os.path.normpath(path)).lower()
    try:
        info = os.lstat(path)
    except OSError:
        raise Left("It is not there now, or can't be looked at") from None
    parts = Path(os.path.realpath(path)).parts[1:]
    if name.startswith(".") or any(p.startswith(".") for p in parts) or getattr(info, "st_file_attributes", 0) & HIDDEN:
        raise Left("It is hidden")
    if scan.is_link(info):
        raise Left("It is a link to another place")
    if not stat.S_ISDIR(info.st_mode):
        raise Left("It is not a folder")
    if not name or os.path.ismount(path) or os.path.dirname(os.path.normpath(path)) == os.path.normpath(path):
        raise Left("It is the top level of a disk")
    if scan.way_down(path, home) is not None:
        raise Left("It is your user folder, or holds it")
    for place in claude_places(home, environ):
        if scan.way_down(path, place) is not None or scan.way_down(place, path) is not None:
            raise Left("It holds Claude's own files")
    if name in CLAUDE:
        raise Left("It may hold Claude's own files")
    way = scan.way_down(home, path)
    # Some systems keep the user folder itself below such a place, for example /home as a link to /var/home.
    if name in SYSTEM or not way and (parts[0].lower() in SYSTEM or parts[0] in TOPS and not _plugged(path)):
        raise Left("It belongs to the system")
    if way and way[0].lower() in IN_HOME:
        raise Left("Programs keep their own files there")
    if name in ("users", "home") or not way and os.path.basename(os.path.dirname(os.path.normpath(path))).lower() in ("users", "home"):
        raise Left("It is a user folder, or holds some")
    at = ""
    for part in parts:
        at += "/" + part
        why = naming.secret_dir(at)
        if why:
            raise Left("It is a %s" % why if why != "keys" else "It holds keys")


def _plugged(path):
    return path.startswith(drives.PLUGGED_IN)


def folders_in(path):
    """The names of the folders directly in here, and of links to folders. No file is looked at."""
    with os.scandir(path) as entries:
        return sorted((e.name for e in entries if e.is_dir()), key=str.lower)


def inside(path):
    """The folders in here that must not be named, so that this folder can't be either."""
    return [n for n in folders_in(path) if n.lower() in CLAUDE or naming.secret_dir(str(path) + "/" + n)]


def rows(folder, group, home, target=None, environ=os.environ, deeper=True):
    """One row for each folder in here: {path, name, group, why}; why is None for a folder that may be named."""
    try:
        names = folders_in(folder)
    except OSError:
        return [{"path": str(folder), "name": os.path.basename(str(folder)) or str(folder), "group": group, "why": "It can't be looked into, so organize-me can't tell"}]
    out, below = [], []
    for name in names:
        path = os.path.join(folder, name)
        if name.startswith((".", "$")) or name.lower() in SYSTEM | IN_HOME or target and scan.same_folder(path, target):
            continue                    # there on every computer, and nobody would expect it here
        row = {"path": path, "name": name, "group": group, "why": None}
        out.append(row)
        try:
            check(path, home, environ)
            shut = inside(path)
        except Left as left:
            row["why"] = str(left)
        except OSError:
            row["why"] = "It can't be looked into, so organize-me can't tell"
        else:
            if shut:
                row["why"] = "It holds %s. %s" % (", ".join("“%s”" % n for n in shut[:3]), "Its other folders are listed by themselves, and loose files in it stay out" if deeper else "Link its other folders by hand")
                if deeper:
                    below += rows(path, "In %s, which is left out itself" % (name if group == "Your user folder" else "%s on %s" % (name, group)), home, target, environ, deeper=False)
    return [r for r in out + below if r["why"] != "It is hidden"]


def other_drives(home):
    """[(name, folder, reason it is left out or None)] for each drive besides the one with the system."""
    if os.name == "nt":
        import ctypes
        kernel, out = ctypes.windll.kernel32, []
        for n in range(26):
            top = "%s:\\" % chr(65 + n)
            kind = kernel.GetDriveTypeW(top) if kernel.GetLogicalDrives() >> n & 1 else 0
            if kind and top[0].upper() != (os.environ.get("SystemDrive") or "C:")[0].upper():
                out.append(("Drive %s" % top[:2], top, None if kind in (2, 3) else "It is on a network" if kind == 4 else "It is a disc or a drive of another kind"))
        return out
    if sys.platform == "darwin":
        told = subprocess.run(["/sbin/mount"], capture_output=True, text=True, errors="replace").stdout
        found = re.findall(r" on (/Volumes/.+?) \(([^)]*)\)", told)
        return [(os.path.basename(where), where, None if "local" in kind.split(", ") else "It is on a network") for where, kind in found]
    with open("/proc/self/mountinfo", encoding="utf-8", errors="surrogateescape") as file:
        table = drives.mounts(file.read())
    return [(os.path.basename(where), where, None if kind in PLUGGED_KINDS else "It is on a network, or of a kind that organize-me doesn't know")
            for where, (_, shown, kind) in sorted(table.items()) if _plugged(where) and not where.startswith("/run/") or where.startswith("/run/media/")]


def candidates(home, more, target, environ=os.environ):
    out = rows(home, "Your user folder", home, target, environ)
    for name, folder, why in more:
        out += [{"path": folder, "name": name, "group": name, "why": why}] if why else rows(folder, name, home, target, environ)
    return out


# ---------- the settings file ----------

def settings_path(target):
    return Path(target) / ".claude" / "settings.json"


def named(target):
    """(everything in the settings file, the folders it names). Raises ValueError when it can't be read."""
    path = settings_path(target)
    if not path.exists():
        return {}, []
    whole = json.loads(path.read_text("utf-8-sig"))
    given = whole.get("permissions", {}) if isinstance(whole, dict) else None
    found = given.get("additionalDirectories", []) if isinstance(given, dict) else None
    if not isinstance(found, list) or not all(isinstance(f, str) for f in found):
        raise ValueError("This settings file has a form that organize-me doesn't know: %s" % path)
    return whole, found


def wishes(target):
    """The cloud drives that the person ticked on the page. It is a wish and gives no access: they connect the drive in Claude themselves."""
    try:
        found = json.loads((Path(target) / WISHES).read_text("utf-8"))["cloud drives"]
        return [d for d in CLOUD_DRIVES if d in found]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def save(target, chosen, agreed=False, program=PROGRAM, drives=()):
    """Writes the settings file, a note and the way to organize-me. Everything else in a settings file that is there stays."""
    whole, before = named(target)
    # organize-me has to be within reach too, because its program is in its own folder.
    folders = list(dict.fromkeys([*chosen, str(program)]))
    if settings_path(target).exists() and not agreed:
        raise PermissionError("There is a settings file already.")
    whole.setdefault("permissions", {})["additionalDirectories"] = folders
    python = "organize_me\\with-python.cmd" if os.name == "nt" else "python3"
    steps = START + ", work from this folder and follow its docs/steps.md:\n\n%s\n\nThe folders to list are the ones that `run --linked` finds: %s -m organize_me run --linked \"%s\"\nDon't change .claude/settings.json here: choosing folders is the person's step.\n"
    wanted = [d for d in CLOUD_DRIVES if d in drives]
    if wanted:
        steps += "They also want %s on the maps. The section \"Google Drive\" in docs/steps.md says how; offer it, and don't ask again whether they want it.\n" % " and ".join(wanted)
    for path, text, ours in ((Path(target) / "READ ME.txt", README, README[:40]), (Path(target) / "CLAUDE.md", steps % (program, python, target), START)):
        if not path.exists() or path.read_text("utf-8", "replace").startswith(ours):    # a file that somebody else wrote stays
            _write(path, text)
    if wanted or (Path(target) / WISHES).exists():
        _write(Path(target) / WISHES, json.dumps({"cloud drives": wanted}, indent=2) + "\n")
    _write(settings_path(target), json.dumps(whole, ensure_ascii=False, indent=2) + "\n")
    return folders


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_text(text, "utf-8")
    os.replace(partial, path)


def linked(target, home=None, environ=os.environ, program=PROGRAM):
    """The folders to list that the person named in this folder: (folders, [(folder, why it is left out)])."""
    if not settings_path(target).exists():
        raise ValueError("There is no .claude/settings.json in %s. The person makes it by starting \"Choose folders\"." % target)
    good, left = [], []
    for name in named(target)[1]:
        path = os.path.abspath(os.path.join(target, os.path.expanduser(name)))
        if scan.same_folder(path, program):
            continue
        try:
            check(path, home or str(Path.home()), environ)
            good.append(path)
        except Left as why:
            left.append((path, str(why)))
    return good, left


# ---------- the page ----------

class Chooser:
    """One page for the person who started this, on this computer alone. Its address holds a secret, so that no other page can press its buttons."""

    def __init__(self, home, more, target, program=PROGRAM, environ=os.environ):
        self.target, self.program = str(target), str(program)
        # organize-me's own folder is always on the list, so it is no choice.
        self.rows = [r for r in candidates(str(home), more, target, environ) if not scan.same_folder(r["path"], self.program)]
        self.trouble, self.before = "", []
        try:
            self.before = named(target)[1]
        except (ValueError, OSError) as error:
            self.trouble = "%s. Nothing can be saved until that file is repaired or moved away." % str(error).rstrip(".")
        self.key, self.ended, self.last = secrets.token_urlsafe(24), threading.Event(), time.time()
        chooser = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def allowed(self, path):
                return self.headers.get("Host") == "127.0.0.1:%d" % chooser.server.server_port and self.path == "/%s%s" % (chooser.key, path)

            def answer(self, code, body, kind="application/json"):
                body = body.encode("utf-8", "replace")
                self.send_response(code)
                for k, v in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY")):
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                chooser.last = time.time()
                self.answer(200, chooser.page(), "text/html") if self.allowed("/") else self.answer(404, "{}")

            def do_POST(self):
                chooser.last = time.time()
                length = int(self.headers.get("Content-Length") or 0)
                if not self.allowed("/save") or length > 1 << 22:
                    return self.answer(404, "{}")
                try:
                    said = json.loads(self.rfile.read(length))
                    self.answer(200, json.dumps({"saved": chooser.save(said["folders"], said.get("agreed") is True, said.get("drives") or ())}))
                    chooser.ended.set()
                except (OSError, ValueError, KeyError, TypeError) as error:
                    self.answer(400, json.dumps({"problem": str(error)}))

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = "http://127.0.0.1:%d/%s/" % (self.server.server_port, self.key)

    def save(self, asked, agreed, drives=()):
        may = {r["path"] for r in self.rows if not r["why"]} | set(self.before)
        if not all(p in may for p in asked):
            raise ValueError("The list has a folder that organize-me doesn't name.")
        return save(self.target, [p for p in asked if p != self.program], agreed, self.program, drives)

    def page(self):
        known = {r["path"] for r in self.rows}
        others = [p for p in self.before if p not in known and p != self.program]
        data = {"rows": self.rows, "before": self.before, "others": others, "exists": settings_path(self.target).exists(), "target": self.target, "program": self.program, "trouble": self.trouble,
                "drives": [{"name": n, "on": n in wishes(self.target)} for n in CLOUD_DRIVES]}
        page = Path(__file__).with_name("choose.html").read_text("utf-8")
        return page.replace("{{data}}", json.dumps(data).replace("<", "\\u003c"))

    def run(self, show=webbrowser.open):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        print("A page has opened in your browser. If not, open this address there:\n\n%s\n\nTo stop without saving, close this window." % self.address, flush=True)
        show(self.address)
        while not self.ended.wait(1) and time.time() - self.last < WAIT:
            pass
        time.sleep(0.5)                 # lets the last answer reach the page
        self.server.shutdown()
        self.server.server_close()
        return self.ended.is_set()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--example"] and len(argv) == 2 and Path(argv[1], "INVENTED.txt").is_file():
        # An invented computer: everything is read and written inside that folder.
        base = Path(argv[1]).resolve()
        chooser = Chooser(base / "home", [(d.name, str(d), None) for d in sorted((base / "drives").iterdir())], base / "home" / NAME, environ={})
    elif argv:
        print("Start this without anything after it.", file=sys.stderr)
        return 1
    elif os.environ.get("CLAUDECODE"):
        print("Claude must not start this: which folders Claude may use is the person's choice. Ask them to double-click \"Choose folders\" in %s." % PROGRAM, file=sys.stderr)
        return 1
    else:
        home = str(Path.home())
        print("Looking at the names of your folders...", flush=True)
        chooser = Chooser(home, other_drives(home), Path(home) / NAME)
    done = chooser.run()
    print("Saved. You can close this window." if done else "Nothing was saved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
