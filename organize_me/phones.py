"""Phones and tablets on the cable, listed like one more computer: names, folders, sizes and dates. Nothing is copied off, opened or changed on them.

What a phone shows depends on the phone and on the computer:
- iPhone and iPad: photos and videos, books, recordings, and the documents of apps that share theirs, through Apple's own service (iphone.py).
- Android: everything in its shared storage and on its memory card. Best through Google's `adb`, where it is there and the person allowed it. Without it, through the
  view that Windows Explorer has, or the folder that a Linux desktop shows. A Mac has nothing of its own for that.
What the phone keeps for its apps and its system is never shown, so the maps say so, and draw it as room in use.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import iphone, listed, power, several
from .iphone import Silent
from .work import Refused

SOURCE = several.PHONE
IPHONE, ANDROID = "iPhone", "Android"
APP_FILES = "Files that apps keep for themselves"
CLOSED = "Phones don't show these to a computer: messages, mail, passwords, and what most apps save. They are part of the room in use"
APPS_OWN = "Working files of apps, which hold hardly anything that you made"
ANDROID_OWN = ("Android/data", "Android/obb")
CARD = "Memory card"
ALLOW = "Unlock the phone and tap Allow when it asks about USB debugging."
ADB_SAYS = {"offline": "Unplug the phone, plug it in again and unlock it.",
            "no permissions": "This Linux computer doesn't let you talk to the phone yet: install its rules for Android phones (android-sdk-platform-tools-common on Debian and Ubuntu, android-udev on Arch), then plug the phone in again."}
SHARE_FILES = "Unlock the phone, open the message about USB in its notifications, and choose File transfer."
GET_APPLE = "This computer can't talk to an iPhone yet: %s."
APPLE = {"win32": "install Apple Devices from the Microsoft Store and open it once", "darwin": "restart the Mac, because its own service for that doesn't answer"}
ADB_PORT = 5037
UNREAD = "Could not be read ("


class Phone:
    """A phone that was found. `do` is what the person has to do before it can be listed, or None."""

    def __init__(self, kind, name, number, how, at, do=None):
        self.kind, self.name, self.do = kind, name, do
        self.id = hashlib.sha256(number.lower().encode()).hexdigest()[:16]         # the phone's own number is not kept
        self.how, self.at = how, at


# ---------- Google's adb ----------

LISTING = ("find %s -name .thumbnails -prune -o \\( -path '*/Android/data' -o -path '*/Android/obb' \\) -prune -exec stat -c '//own %%n' {} + -o -type f -exec stat -c '//%%s %%Y %%n' {} +")
FILE = re.compile(r"^//(?:own|(\d+) (-?\d+)) (/.*)$", re.S)


def adb_program(work=None):
    """Where `adb` is: on the path, where Android's own tools put it, or unpacked in the work folder."""
    name, home = "adb.exe" if os.name == "nt" else "adb", Path.home()
    places = [Path(work) / "platform-tools"] if work else []
    places += [home / "Library/Android/sdk/platform-tools", home / "Android/Sdk/platform-tools", Path(os.environ.get("LOCALAPPDATA") or home) / "Android/Sdk/platform-tools"]
    return shutil.which("adb") or next((str(p / name) for p in places if (p / name).is_file()), None)


class Adb:
    """The program `adb`. It leaves a helper running, which is stopped at the end unless it ran before."""

    def __init__(self, program):
        self.program = program
        try:
            socket.create_connection(("127.0.0.1", ADB_PORT), 1).close()
            self.ran = True
        except OSError:
            self.ran = False

    def ask(self, *what, wait=30):
        try:
            done = subprocess.run([self.program, *what], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=wait)
        except (OSError, subprocess.SubprocessError):
            return ""
        return done.stdout.decode("utf-8", "surrogateescape").replace("\r\n", "\n")

    def close(self):
        if not self.ran:
            self.ask("kill-server")

    def find(self):
        out = []
        for line in self.ask("devices", "-l").splitlines()[1:]:
            said = re.match(r"^(\S+)\s+(device|unauthorized|offline|authorizing|no permissions)\b(.*)$", line)
            if not said or said[1].startswith("emulator-"):
                continue
            serial, state = said[1], said[2]
            model = re.search(r"\bmodel:(\S+)", said[3])
            name = self.ask("-s", serial, "shell", "settings get global device_name").strip() if state == "device" else ""
            name = name if name and name != "null" else model[1].replace("_", " ") if model else "Android phone"
            out.append(Phone(ANDROID, name, serial, self, serial, None if state == "device" else ADB_SAYS.get(state, ALLOW)))
        return out

    def storages(self, serial):
        """[(name or None for the phone's own, folder)]"""
        cards = [n for n in self.ask("-s", serial, "shell", "ls /storage").split() if re.match(r"^[0-9A-F]{4}-[0-9A-F]{4}$", n, re.I)]
        return [(None, "/sdcard")] + [(CARD if len(cards) == 1 else "%s %s" % (CARD, c), "/storage/" + c) for c in cards]

    def machine(self, serial):
        """The phone's processor. Android names its graphics only to its own programs."""
        clocks = self.ask("-s", serial, "shell", "cat /sys/devices/system/cpu/cpu[0-9]*/cpufreq/cpuinfo_max_freq").split()
        cores = [int(c) * 1000 for c in clocks if c.isdigit()]
        name = " ".join(self.ask("-s", serial, "shell", "getprop ro.soc.manufacturer; getprop ro.soc.model").split()) or "Android phone"
        return {"cpus": [{"name": name, "cores": [{"count": cores.count(hz), "hz": hz} for hz in sorted(set(cores), reverse=True)]}], "gpus": [{"name": "Graphics of " + name}]}

    def room(self, serial, top):
        said = self.ask("-s", serial, "shell", "stat -f -c '%%b %%a %%S' %s/" % top).split()
        return (int(said[0]) * int(said[2]), int(said[1]) * int(said[2]), int(said[2])) if len(said) == 3 and all(s.isdigit() for s in said) else None

    def walk(self, serial, top):
        errors = []

        def listen():
            with run.stderr:
                errors.extend(run.stderr.read().decode("utf-8", "replace").splitlines())

        run = subprocess.Popen([self.program, "-s", serial, "shell", LISTING % (top + "/")], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        aside = threading.Thread(target=listen, daemon=True)
        aside.start()
        try:
            waiting = ""
            for line in run.stdout:
                line = line.decode("utf-8", "surrogateescape").replace("\r\n", "\n")
                if line.startswith("//") and waiting:           # a name can hold a line break, so a file ends where the next one begins
                    yield from _of_adb(waiting, top)
                    waiting = ""
                waiting += line
            yield from _of_adb(waiting, top)
            code = run.wait(30)
            aside.join(5)
        finally:
            if run.poll() is None:
                run.kill()
            run.stdout.close()
            run.wait()
        for line in errors:
            said = re.match(r"^find: '?(%s/.*?)'?: (Permission denied)" % re.escape(top), line)
            if said:
                yield "not listed", said[1][len(top):].replace("//", "/"), "Could not be read (%s)" % said[2]
        if code == 255 or any(re.search(r"device .*(not found|offline)|no devices|error: closed", e) for e in errors):
            raise Silent("The phone stopped answering. Check the cable and try again.")


def _of_adb(text, top):
    said = FILE.match(text[:-1] if text.endswith("\n") else text)
    if said and said[3].startswith(top + "/"):
        path = "/" + said[3][len(top):].lstrip("/")
        if not said[1]:
            yield "not listed", path, APPS_OWN
            return
        yield "file", path, int(said[1]), float(said[2]) if int(said[2]) > 0 else None, None


# ---------- the view that Windows Explorer has ----------

EXPLORER = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$only = $env:ORGANIZE_ME_PHONE
$shell = New-Object -ComObject Shell.Application
function Say($x) { [Console]::Out.WriteLine((ConvertTo-Json -Compress $x)) }
function Seconds($d) { if ($d -is [datetime] -and $d.Year -gt 1970) { [long]($d.ToUniversalTime() - [datetime]'1970-01-01').TotalSeconds } else { $null } }
function Walk($folder, $path) {
  foreach ($i in $folder.Items()) {
    $at = "$path/$($i.Name)"
    if ($i.IsFolder -and -not ($i.ExtendedProperty('System.Size') -gt 0)) {
      if ($path -match '/Android$' -and ($i.Name -eq 'data' -or $i.Name -eq 'obb')) { Say @{ own = $at }; continue }
      if ($i.Name -eq '.thumbnails') { continue }
      Walk $i.GetFolder $at
    } else {
      $name = $i.ExtendedProperty('System.FileName'); if ($name) { $at = "$path/$name" }
      Say @{ path = $at; size = [long]$i.ExtendedProperty('System.Size'); changed = (Seconds $i.ModifyDate); made = (Seconds $i.ExtendedProperty('System.DateCreated')) }
    }
  }
}
foreach ($d in $shell.NameSpace(17).Items()) {
  if ($d.IsFileSystem -or -not $d.IsFolder -or $d.Path -notmatch 'usb#|wpdbusenum') { continue }
  $tops = @($d.GetFolder.Items())
  if (-not $only) { Say @{ name = $d.Name; at = $d.Path; tops = $tops.Count }; continue }
  if ($d.Path -ne $only) { continue }
  foreach ($t in $tops) {
    Say @{ top = $t.Name; total = [long]$t.ExtendedProperty('System.Capacity'); free = [long]$t.ExtendedProperty('System.FreeSpace') }
    Walk $t.GetFolder ''
  }
  Say @{ end = $true }
}
"""


class Explorer:
    """What Windows itself shows of a phone, asked through PowerShell, which every Windows has. It only lists."""

    def _lines(self, only=""):
        script = base64.b64encode(EXPLORER.encode("utf-16-le")).decode()
        run = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", script], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=dict(os.environ, ORGANIZE_ME_PHONE=only))
        try:
            for line in run.stdout:
                if line.strip().startswith(b"{"):
                    yield json.loads(line.decode("utf-8", "replace"))
        finally:
            if run.poll() is None:
                run.kill()
            run.stdout.close()
            run.wait()

    def find(self):
        out = []
        try:
            for d in self._lines():
                serial = re.search(r"usb#[^#]*#([^#]+)#", d["at"], re.I)
                kind = IPHONE if re.search(r"iphone|ipad|vid_05ac", d["name"] + d["at"], re.I) else ANDROID
                out.append(Phone(kind, d["name"], serial[1] if serial else d["at"], self, d["at"], None if d["tops"] else UNLOCKED if kind == IPHONE else SHARE_FILES))
        except (OSError, ValueError, KeyError):
            pass
        return out

    def storages(self, at):
        """The lines come one storage after another, so they are read once and handed out by storage."""
        self.found, ended = [], False
        for d in self._lines(at):
            if "top" in d:
                self.found.append((d["top"], (d["total"], d["free"], 4096) if d["total"] else None, []))
            elif "path" in d:
                self.found[-1][2].append(("file", d["path"], d["size"], d["changed"], d["made"]))
            elif "own" in d:
                self.found[-1][2].append(("not listed", d["own"], APPS_OWN))
            ended = ended or "end" in d
        if not ended:
            raise Silent("The phone stopped answering. Check the cable and try again.")
        return _own_first([(top, number) for number, (top, _, files) in enumerate(self.found)], lambda n: any(re.match(r"/(DCIM|Android)/", f[1]) for f in self.found[n][2]))

    def room(self, at, number):
        return self.found[number][1]

    def walk(self, at, number):
        yield from self.found[number][2]


UNLOCKED = "Unlock the phone, and tap Allow or Trust if it asks."


def _own_first(tops, has_camera):
    """[(name or None for the phone's own storage, address)]. The phone's own is the one with the camera's folder, or the first."""
    if not tops:
        raise Silent(SHARE_FILES)
    own = next((t for t in tops if has_camera(t[1])), tops[0])
    return [(None, own[1])] + [(name, at) for name, at in tops if at != own[1]]


# ---------- the folder that a Linux desktop shows ----------


class Mounted:
    """A phone that the Linux desktop shows as a folder."""

    def __init__(self, base=None):
        self.base = Path(base or "/run/user/%d/gvfs" % (os.getuid() if hasattr(os, "getuid") else 0))

    def find(self):
        out = []
        try:
            some = sorted(p for p in self.base.iterdir() if p.name.startswith("mtp:host="))
        except OSError:
            return out
        for p in some:
            said = re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m[1], 16)), p.name[len("mtp:host="):])
            name, _, serial = said.rpartition("_")
            try:
                shown = any(p.iterdir())
            except OSError:
                shown = False
            out.append(Phone(ANDROID, name.replace("_", " ").strip() or said, serial or said, self, p, None if shown else SHARE_FILES))
        return out

    def storages(self, at):
        return _own_first([(p.name, p) for p in sorted(at.iterdir()) if p.is_dir()], lambda p: (p / "DCIM").is_dir() or (p / "Android").is_dir())

    def room(self, at, top):
        try:
            s = os.statvfs(top)
        except OSError:
            return None
        return (s.f_blocks * s.f_frsize, s.f_bavail * s.f_frsize, s.f_frsize) if s.f_blocks else None

    def walk(self, at, top):
        failed = []
        for folder, inside, names in os.walk(top, onerror=failed.append):
            path = folder[len(str(top)):]
            inside[:] = sorted(n for n in inside if n != ".thumbnails" and "%s/%s" % (path, n) not in ["/" + a for a in ANDROID_OWN])
            for name in sorted(names):
                try:
                    info = os.lstat(os.path.join(folder, name))
                except OSError:
                    continue
                yield "file", "%s/%s" % (path, name), info.st_size, info.st_mtime if info.st_mtime > 0 else None, None
        for error in failed:
            yield "not listed", str(error.filename)[len(str(top)):], "Could not be read (%s)" % error.strerror
        if not at.exists():
            raise Silent("The phone stopped answering. Check the cable and try again.")
        for folder in ANDROID_OWN:
            if (Path(top) / folder).is_dir():
                yield "not listed", "/" + folder, APPS_OWN


# ---------- an iPhone ----------


class Apple:
    """An iPhone or iPad, through iphone.py."""

    def find(self):
        out = []
        for number, serial in iphone.attached() or []:
            name, do = "iPhone", None
            try:
                with iphone.Phone(number, serial) as phone:
                    name = phone.name()
                    phone.open()
            except Silent as problem:
                do = str(problem)
            except OSError:
                do = iphone.UNLOCK
            out.append(Phone(IPHONE, name, serial, self, (number, serial), do))
        return out

    def storages(self, at):
        return [(None, at)]

    def room(self, at, top):
        with iphone.Phone(*at) as phone:
            phone.open()
            return phone.files().room()

    def machine(self, at):
        with iphone.Phone(*at) as phone:
            return power.iphone(phone.model())

    def walk(self, at, top, tell=lambda text: None):
        with iphone.Phone(*at) as phone:
            phone.open()
            for found in iphone.walk(phone, tell):
                if found[0] != "only in iCloud":
                    yield found
                elif found[1]:
                    yield "not listed", "/About %s photos and videos" % format(found[1], ","), "Only in iCloud: the phone keeps a small picture of each, without its file"
                elif found[1] is None:
                    yield "not listed", "/Photos that are only in iCloud", "The phone doesn't say whether there are any"


# ---------- finding them, and taking one in ----------


def find(work=None, system=sys.platform):
    """The phones on the cable, one entry for each, by the best way in. Second, what keeps this computer from seeing a kind of phone, if anything."""
    found, missing = Apple().find(), []
    if not found and iphone.attached() is None:
        missing.append(GET_APPLE % APPLE.get(system, "install usbmuxd, for example with your system's program for software"))
    program = adb_program(work)
    if program:
        found += Adb(program).find()
    else:
        missing.append("There is no adb here, Google's program for Android phones." + (" A Mac can't list an Android phone without it." if system == "darwin" else " An Android phone is listed through this computer's own view of it instead."))
    more = Explorer().find() if system == "win32" else Mounted().find() if system.startswith("linux") else []
    for phone in more:          # the computer's own view counts where no better way shows a phone of this kind that is ready
        better = [p for p in found if p.kind == phone.kind]
        if not better or not phone.do and all(p.do for p in better):
            found = [p for p in found if p.kind != phone.kind or p.how is phone.how] + [phone]
    return found, missing


def close(found):
    for how in {p.how for p in found}:
        if hasattr(how, "close"):
            how.close()


def take(job, phone, name=None):
    """Lists one phone and lets the list join the others, in place of an older one of the same phone. Returns (its name on the maps, files). Stopping leaves the older list as it was."""
    if phone.do:
        raise Refused("%s: %s" % (phone.name, phone.do))
    job.uses_drive = False
    built = job.work / "phone-list.partial"
    open(built, "wb").close()
    try:
        if not listed.build(built, lines(phone, name or phone.name), job.check)[1]:
            raise Refused("%s shows no files. %s" % (phone.name, UNLOCKED if phone.kind == IPHONE else SHARE_FILES))
        return several._take_in(job, built, None, None, SOURCE + phone.id)
    except (OSError, Silent, ValueError) as problem:
        raise Refused("%s could not be listed to the end, so its older list, if there is one, was left as it was. %s" % (phone.name, problem)) from None
    finally:
        open(built, "wb").close()           # emptied and not deleted, because some shared folders refuse that


def lines(phone, name):
    """What the phone shows, as the lines of a plain list (LISTS.md): one source for its own storage, and one for each memory card."""
    say = json.dumps
    head = {"format": listed.FORMAT, "version": listed.VERSION, "by": "phones", "id": phone.id, "computer": name, "made": time.time()}
    if hasattr(phone.how, "machine"):           # the views of Windows and Linux don't tell
        try:
            head["machine"] = phone.how.machine(phone.at)
        except (OSError, Silent, ValueError):
            pass
    yield say(head)
    number = files = 0
    for source, (label, top) in enumerate(phone.how.storages(phone.at), 1):
        room = phone.how.room(phone.at, top)
        about = {"source": source, "path": "/" + label if label else "/", "name": label or name, "kind": "phone", "disk": "phone " + phone.id}        # a card is lost together with its phone
        if room:
            about["room"] = {"pool": label or "own", "fs": "phone", "total": room[0], "free": room[1], "block": room[2]}
        yield say(about)
        number += 1
        yield say({"dir": number, "in": 0, "name": "", "source": source})
        folders = {"": number}

        def new(path, **more):
            """The lines for a folder and those around it that weren't named yet."""
            nonlocal number
            above, _, last = path.rpartition("/")
            if above not in folders:
                yield from new(above)
            number += 1
            folders[path] = number
            yield say(dict({"dir": number, "in": folders[above], "name": last, "source": source}, **more))

        for found in phone.how.walk(phone.at, top):
            if found[0] == "not listed":
                path, why = found[1].rstrip("/"), found[2]
                failed = why.startswith(UNREAD)
                if failed:
                    why = why[len(UNREAD):-1]
                    if path not in folders:
                        yield from new(path)
                    yield say({"failed": folders[path], "why": why})
                elif path not in folders:
                    yield from new(path, state="skipped", why=why)
                continue
            path, _, last = found[1].rpartition("/")
            if path not in folders:
                yield from new(path)
            files += 1
            yield say({"file": last, "in": folders[path], "size": found[2], "modified": found[3], "created": found[4]})
        if not label and "/" + APP_FILES not in folders:
            yield from new("/" + APP_FILES, state="skipped", why=CLOSED)
    yield say({"end": True, "files": files})
