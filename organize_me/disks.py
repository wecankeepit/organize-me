"""Which disk each listed folder lies on. Two folders, or two parts of one disk, are lost together, so a copy counts as a backup only on another disk.

The answer is kept beside the folder, once, and goes along to other computers. It has to stay the same when a drive is unplugged and comes back, so it goes by
what the disk says of itself and not by the number that the system gives it. Only the system is asked: nothing on the drive is read.
"""
import os
import plistlib
import re
import subprocess
import sys

BETWEEN = "|"           # a folder can lie on several disks that work as one


def _ask(*command):
    done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30)
    return done.stdout if done.returncode == 0 else b""


# ---------- Linux ----------


def _text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def _whole(device):
    """The disks under a device in /sys: a part of a disk leads to the disk, and an encrypted or joined volume to what it is made of."""
    device = os.path.realpath(device)
    under = os.path.join(device, "slaves")
    below = sorted(os.listdir(under)) if os.path.isdir(under) else []
    if below:
        return {d for b in below for d in _whole(os.path.join(under, b))}
    return {os.path.dirname(device) if os.path.exists(os.path.join(device, "partition")) else device}


def device_of(path, sys_at="/sys", mountinfo="/proc/self/mountinfo"):
    """(the device under a folder in /sys, or None; the line on it in the list of what is mounted)."""
    number = os.stat(path).st_dev
    number = "%d:%d" % (os.major(number), os.minor(number))
    line = next((x for x in _text(mountinfo).splitlines() if x.split(" ")[2:3] == [number] and x.partition(" - ")[2].count(" ")), "")
    device = os.path.join(sys_at, "dev", "block", number)
    if not os.path.exists(device):          # some file systems, such as btrfs, give a number of their own
        source = line.partition(" - ")[2].split(" ")[1] if line else ""
        if not source.startswith("/dev/"):
            return None, line
        at = os.stat(source).st_rdev
        device = os.path.join(sys_at, "dev", "block", "%d:%d" % (os.major(at), os.minor(at)))
    return device, line


def _linux(path, sys_at="/sys", mountinfo="/proc/self/mountinfo"):
    device, line = device_of(path, sys_at, mountinfo)
    if not device:
        return _server(line.partition(" - ")[2].split(" ")[1] if line else "")
    found = set()
    for disk in _whole(device):
        name = os.path.basename(disk)
        if re.match(r"(loop|ram|zram)\d", name):        # a disk made of a file, which lies on some other disk
            return ""
        said = next(filter(None, (_text(os.path.join(disk, *p)) for p in (("wwid",), ("device", "wwid"), ("device", "serial"), ("serial",)))), "")
        found.add(said or "%s of %s" % (name, _text(os.path.join(disk, "size"))))
    return BETWEEN.join(sorted(found))


# ---------- Mac ----------


def _mac(path, ask=_ask):
    lines = ask("df", "-P", path).decode("utf-8", "replace").splitlines()
    device = lines[-1].split(" ")[0] if len(lines) > 1 else ""
    if not device.startswith("/dev/"):
        return _server(device)

    def info(what):
        try:
            return plistlib.loads(ask("diskutil", "info", "-plist", what))
        except Exception:           # it says nothing, or no plist
            return {}

    volume = info(device)
    stores = [s.get("APFSPhysicalStore") for s in volume.get("APFSPhysicalStores") or ()]
    found = set()
    for part in filter(None, stores or [device]):
        about = info(part) if stores else volume
        whole = about.get("ParentWholeDisk")
        if not whole or about.get("BusProtocol") == "Disk Image" or about.get("VirtualOrPhysical") == "Virtual":
            return ""
        first = info(whole + "s1")
        said = first.get("DiskUUID") or first.get("VolumeUUID")
        if not said:                # a disk without parts
            disk = info(whole)
            said = disk.get("DiskUUID") or disk.get("VolumeUUID")
        if not said:
            return ""
        found.add(said)
    return BETWEEN.join(sorted(found))


# ---------- Windows ----------

WINDOWS = ("$p = Get-Partition -DriveLetter %s -ErrorAction SilentlyContinue; "
           "if ($p) { ($p | Get-Disk).UniqueId } else { 'net ' + (Get-PSDrive %s).DisplayRoot }")


def _windows(path, ask=_ask):
    path = re.sub(r"^\\\\\?\\(UNC\\)?", lambda m: "\\\\" if m[1] else "", path)
    if path.startswith("\\\\"):
        return _server(path)
    letter = path[:1]
    if not re.match(r"^[A-Za-z]:", path):
        return ""
    said = ask("powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS % (letter, letter)).decode("utf-8", "replace").split("\n")
    said = [x.strip() for x in said if x.strip()]
    if said and said[0].startswith("net"):
        return _server(said[0][3:].strip())
    return BETWEEN.join(sorted(said))


def _server(source):
    """A network folder lies on the disks of its server, which count as one."""
    found = re.match(r"^(?:[\\/]{2}(?:[^@\\/]*@)?([^\\/]+)[\\/]|([\w.-]+):/)", source)
    return "server " + (found[1] or found[2]).lower() if found else ""


# ---------- what is kept ----------


def of(path, system=sys.platform):
    """What tells this folder's disk from others, or "" when the computer doesn't say."""
    try:
        return (_windows if system == "win32" else _mac if system == "darwin" else _linux)(path)
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


def keep(db, of=of):
    """Notes the disk of each of this computer's folders that can be reached and has none yet. `db` is open for writing."""
    asked = {}
    for id, path in db.execute("SELECT id, path FROM roots WHERE id NOT IN (SELECT root_id FROM joined) AND id NOT IN (SELECT root_id FROM disks)").fetchall():
        key = os.path.splitdrive(path)[0] or path       # Windows is slow to answer, so it is asked once for each letter
        if key not in asked and os.path.isdir(path):
            asked[key] = of(path)
        said = asked.get(key)
        if said:
            db.execute("INSERT INTO disks VALUES (?, ?)", (id, said))
    db.commit()


def group(roots, disks):
    """
    Puts folders on drives. `roots` is {folder: (computer, the volume's name)} and `disks` {folder: what its disk says of itself}.
    Returns ({folder: drive's name}, pairs that nobody could tell apart). Volumes of one computer that may be one disk count as one, so that no copy is called safe without a reason.
    """
    above = {r: r for r in roots}

    def top(r):
        while above[r] != r:
            r = above[r]
        return r

    order, unsure = list(roots), []
    for n, r in enumerate(order):
        for other in order[:n]:
            if disks.get(r) and disks.get(other):
                if set(disks[r].split(BETWEEN)) & set(disks[other].split(BETWEEN)):
                    above[top(r)] = top(other)
            elif roots[r] == roots[other]:
                above[top(r)] = top(other)
            elif roots[r][0] == roots[other][0]:
                above[top(r)] = top(other)
                pair = tuple(sorted((roots[r][1], roots[other][1])))
                if pair not in unsure:
                    unsure.append(pair)
    names = {}
    for r in order:
        some = names.setdefault(top(r), [])
        if roots[r][1] not in some:
            some.append(roots[r][1])
    return {r: " and ".join(names[top(r)]) for r in order}, unsure
