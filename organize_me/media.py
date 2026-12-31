"""What kind of drive each listed folder lies on, how it is connected, and so how fast it is: solid or spinning, inside the computer, on a cable or on the network.

The system is asked first. Many boxes for external drives don't pass on what is inside, so a system can say nothing, and Linux then calls the drive spinning. Such an answer is
not believed. `speed` settles it by the time that a few tiny reads take, because a spinning disk has to turn to each of them, or by asking the person, whose answer wins.
"""
import os
import plistlib
import random
import re
import subprocess
import sys
import time

from . import closed, disks
from .work import Refused

SOLID, SPINS = "solid", "spins"
INSIDE, CABLE, THUNDERBOLT, SLOW_CABLE, CARD, NETWORK = "inside", "usb", "thunderbolt", "slow usb", "card", "network"
NVME = "nvme"                           # inside the computer, on its fastest path
FAST, MIDDLE, SLOW, CLOUD, PHONE, UNKNOWN = "Fast storage", "Middle storage", "Slow storage", "In the cloud", "On a phone", "Speed not known"
SAID, MEASURED, PERSON = "system", "measured", "person"
OWN = re.compile(r"^(/$|/(Users|home|root|System|Library|Applications)(/|$)|C:)", re.I)      # places on the drive that the computer starts from
ANSWERS = {"ssd": SOLID, "disk": SPINS}


# ---------- what the system says: (solid, spins or "", how it is connected or "") ----------


def _up(at, name, sys_at):
    """The nearest file of this name in the folders around a device in /sys."""
    while len(at) > len(sys_at):
        text = disks._text(os.path.join(at, name))
        if text:
            return text
        at = os.path.dirname(at)
    return ""


def _linux(path, sys_at="/sys", mountinfo="/proc/self/mountinfo"):
    device, line = disks.device_of(path, sys_at, mountinfo)
    if not device:
        return "", NETWORK if disks._server(line.partition(" - ")[2].split(" ")[1] if line else "") else ""
    found = [_linux_disk(d, os.path.realpath(sys_at)) for d in sorted(disks._whole(device))]
    return next((x for x in found if x[0] == SPINS), None) or next((x for x in found if not x[0]), found[0])        # several disks are as fast as the slowest


def _linux_disk(disk, sys_at):
    name = os.path.basename(disk)
    if re.match(r"(loop|ram|zram|vd|xvd|dm-|md)", name) or "/virtio" in disk:       # a virtual machine doesn't know what is under it
        return "", ""
    turns = disks._text(os.path.join(disk, "queue", "rotational"))
    if name.startswith("nvme"):
        return SOLID, THUNDERBOLT if _up(disk, "removable", sys_at) == "removable" else NVME
    if name.startswith("mmcblk"):
        return SOLID, CARD if disks._text(os.path.join(disk, "device", "type")) == "SD" else INSIDE
    if "/usb" not in disk:
        return {"0": SOLID, "1": SPINS}.get(turns, ""), INSIDE
    speed = _up(disk, "speed", sys_at)
    link = SLOW_CABLE if re.match(r"[\d.]+$", speed) and float(speed) <= 480 else CABLE
    if turns == "0":
        return SOLID, link
    # "1" is also what Linux says when the drive told it nothing. Only a page that names a number of turns proves a spinning disk.
    try:
        with open(os.path.join(disk, "device", "vpd_pgb1"), "rb") as f:
            page = f.read(6)
    except OSError:
        page = b""
    return SPINS if len(page) == 6 and 0x401 <= int.from_bytes(page[4:6], "big") <= 0xFFFE else "", link


def _mac(path, ask=disks._ask):
    lines = ask("df", "-P", path).decode("utf-8", "replace").splitlines()
    device = lines[-1].split(" ")[0] if len(lines) > 1 else ""
    if not device.startswith("/dev/"):
        return "", NETWORK if disks._server(device) else ""

    def info(what):
        try:
            return plistlib.loads(ask("diskutil", "info", "-plist", what))
        except Exception:           # it says nothing, or no plist
            return {}

    volume = info(device)
    stores = [s.get("APFSPhysicalStore") for s in volume.get("APFSPhysicalStores") or ()]
    found = []
    for part in filter(None, stores or [device]):
        whole = (info(part) if stores else volume).get("ParentWholeDisk")
        about = info(whole) if whole else {}
        bus = about.get("BusProtocol") or ""
        if not about or bus == "Disk Image" or about.get("VirtualOrPhysical") == "Virtual":
            return "", ""
        inside = about.get("Internal")
        link = {"USB": CABLE, "Thunderbolt": THUNDERBOLT, "Secure Digital": CARD, "FireWire": SLOW_CABLE}.get(bus) or (NVME if bus in ("Apple Fabric", "PCI-Express", "PCI") else INSIDE if inside else CABLE)
        if link == NVME and not inside:
            link = THUNDERBOLT
        solid = about.get("SolidState")
        found.append((SOLID if solid or link in (NVME, CARD) else SPINS if solid is False else "", link))
    return next((x for x in found if x[0] == SPINS), None) or next((x for x in found if not x[0]), found[0] if found else ("", ""))


WINDOWS = ("$n = (Get-Partition -DriveLetter %s -ErrorAction SilentlyContinue | Get-Disk).Number; "
           "if ($n -ne $null) { $n | ForEach-Object { $d = [string]$_; Get-PhysicalDisk | Where-Object { $_.DeviceId -eq $d } | ForEach-Object { '{0};{1};{2}' -f $_.MediaType, $_.BusType, $_.SpindleSpeed } } } "
           "else { 'net ' + (Get-PSDrive %s).DisplayRoot }")
BUSES = {"nvme": NVME, "usb": CABLE, "sd": CARD, "1394": SLOW_CABLE, "sata": INSIDE, "ata": INSIDE, "raid": INSIDE, "sas": INSIDE, "scsi": INSIDE, "mmc": INSIDE, "iscsi": NETWORK}
EVERY_TURN = 0xFFFFFFFF                 # it spins, and nobody knows how fast


def _windows(path, ask=disks._ask):
    path = re.sub(r"^\\\\\?\\(UNC\\)?", lambda m: "\\\\" if m[1] else "", path)
    if path.startswith("\\\\"):
        return "", NETWORK
    if not re.match(r"^[A-Za-z]:", path):
        return "", ""
    said = ask("powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS % (path[0], path[0])).decode("utf-8", "replace").split("\n")
    said = [x.strip() for x in said if x.strip()]
    if said and said[0].startswith("net"):
        return "", NETWORK if disks._server(said[0][3:].strip()) else ""
    found = []
    for one in said:
        kind, _, rest = one.partition(";")
        bus, _, turns = rest.partition(";")
        link = BUSES.get(bus.lower(), "")
        spins = turns.isdigit() and (0 < int(turns) < EVERY_TURN or int(turns) == EVERY_TURN and kind == "HDD")
        found.append((SOLID if kind in ("SSD", "SCM") or link in (NVME, CARD) or bus.lower() == "mmc" else SPINS if kind == "HDD" or spins else "", link))
    return next((x for x in found if x[0] == SPINS), None) or next((x for x in found if not x[0]), found[0] if found else ("", ""))


def of(path, system=sys.platform):
    try:
        return (_windows if system == "win32" else _mac if system == "darwin" else _linux)(path)
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError, IndexError):
        return "", ""


# ---------- what is kept ----------


def keep(db, of=of, again=False):
    """Notes the kind of drive under each folder and drive of this computer that can be reached. What was measured or said by the person stays. `db` is open for writing."""
    asked = {}
    from . import listed
    # The plain list of whole drives, when it was made on this computer, names drives that can be asked too.
    for id, path, how in db.execute("SELECT r.id, COALESCE(j.path, r.path), m.how FROM roots r LEFT JOIN joined j ON j.root_id = r.id LEFT JOIN media m ON m.root_id = r.id "
                                    "WHERE r.finished IS NOT NULL AND (j.root_id IS NULL OR j.source = ?)", (listed.own_source(),)).fetchall():
        if how and not again or not os.path.isdir(path):
            continue
        key = os.path.splitdrive(path)[0] or path
        if key not in asked:
            asked[key] = of(path)
        kind, link = asked[key]
        if how in (MEASURED, PERSON):
            db.execute("UPDATE media SET link = ? WHERE root_id = ?", (link, id))
        else:
            db.execute("INSERT OR REPLACE INTO media VALUES (?, ?, ?, ?)", (id, kind, link, SAID))
    db.commit()


def tiers(db):
    """{folder number: (its tier, solid or spins or "", how it is connected, who said so)} for all listed folders, also those of other computers and cloud drives."""
    from . import several
    clouds, away = several.closed_here(db, phones=False), several.closed_here(db)
    known = {r[0]: tuple(r)[1:] for r in db.execute("SELECT root_id, kind, link, how FROM media")} if several.has(db, "media") else {}
    roots = db.execute("SELECT id, computer, path FROM roots").fetchall()
    fastest = {r[1] for r in roots if known.get(r[0], ("", ""))[:2] == (SOLID, NVME)}
    out = {}
    for id, computer, path in roots:
        kind, link, how = known.get(id, ("", "", ""))
        out[id] = (CLOUD if id in clouds else PHONE if id in away else tier(kind, link, computer in fastest), kind, link, how)
    return out


def tier(kind, link, has_nvme=False):
    """The network and an old cable are as slow as a spinning disk, whatever is at their other end."""
    if kind == SPINS or link in (NETWORK, SLOW_CABLE):
        return SLOW
    if kind != SOLID:
        return UNKNOWN
    return FAST if link == NVME or link == INSIDE and not has_nvme else MIDDLE


# ---------- drives of which the system says nothing ----------

PIECE, SPOTS, LEAST = 4096, 24, 10
QUICK, TURNING = 0.0015, 0.003          # seconds. Half a turn of the fastest usual disk takes 4 ms, and a solid one answers in well under 1.


def judge(times):
    """What the times of small reads far apart say. Some can come from the computer's memory, so a third of slow ones is enough for a spinning disk."""
    if len(times) < LEAST:
        return ""
    slow = sum(t >= TURNING for t in times) / len(times)
    return SPINS if slow >= 1 / 3 else SOLID if slow <= 0.1 and sorted(times)[len(times) // 2] <= QUICK else ""


def _spots(db, root, shut, luck):
    """Files to read tiny pieces of, the largest ones, without any that must stay closed or lies only in the cloud: [(path on this computer, size)]."""
    from . import scan
    rows = db.execute("SELECT d.path, d.raw_path, f.name, f.raw_name, f.size, d.id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.root_id = ? AND f.cloud = 0 AND f.secret IS NULL AND d.secret IS NULL "
                      "AND f.kind NOT IN ('link', 'special') AND f.size > ? ORDER BY f.size DESC LIMIT 400", (root["id"], 64 * PIECE)).fetchall()
    some = [(scan.disk_path(root["path"], r[0], r[1], r[2], r[3]), r[4]) for r in rows if r[5] not in shut]
    luck.shuffle(some)
    return some


def one_read(path, size, at, clock=time.perf_counter):
    """Seconds that a read of 4 KB at a place in a file took. What is there is not looked at or kept."""
    from .read import check_file, open_quietly
    check_file(path, size)
    with os.fdopen(open_quietly(path), "rb", buffering=0) as f:
        if sys.platform == "darwin":
            import fcntl
            fcntl.fcntl(f, fcntl.F_NOCACHE, 1)
        elif hasattr(os, "posix_fadvise"):
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_RANDOM)
        f.seek(at)
        start = clock()
        f.read(PIECE)
        return clock() - start


def measure(db, root, shut=(), luck=None):
    """The times of a few reads at places far apart on the drive of a listed folder."""
    luck = luck or random.Random()
    files, times = _spots(db, root, shut, luck), []
    for n in range(SPOTS if files else 0):
        path, size = files[n % len(files)]
        try:
            times.append(one_read(path, size, luck.randrange(size // PIECE) * PIECE))
        except (OSError, ValueError):       # closed, gone or changed since
            continue
    return times


def _same_drive(db, id):
    disk = db.execute("SELECT disk FROM disks WHERE root_id = ?", (id,)).fetchone()
    return [r[0] for r in db.execute("SELECT root_id FROM disks WHERE disk = ?", (disk[0],))] if disk else [id]


def _save(db, id, kind, how):
    for one in {id, *_same_drive(db, id)}:
        db.execute("INSERT INTO media VALUES (?, ?, '', ?) ON CONFLICT (root_id) DO UPDATE SET kind = excluded.kind, how = excluded.how", (one, kind, how))
    db.commit()


def settle(job):
    """Asks the system again, then measures the drives of this computer that it says nothing of."""
    from . import scan
    db = job.db
    disks.keep(db)
    keep(db, again=True)
    shut, done = closed.Rules(db, job.work).folders(), set()
    for root in scan.own_roots(db):
        kind, link, _ = db.execute("SELECT kind, link, how FROM media WHERE root_id = ?", (root["id"],)).fetchone() or ("", "", "")
        if kind or link == NETWORK or root["id"] in done or not os.path.isdir(root["path"]):
            continue
        job.uses_drive = True
        job.check("Timing a few small reads on %s" % root["label"])
        found = judge(measure(db, root, shut))
        if found:
            _save(db, root["id"], found, MEASURED)
            done.update(_same_drive(db, root["id"]))


def tell(db, name, answer):
    """The person's own word on the drive under a listed folder, which wins."""
    wanted = os.path.normcase(os.path.abspath(os.path.expanduser(name)))
    found = [r["id"] for r in db.execute("SELECT id, label, path FROM roots") if name in (r["label"], r["path"]) or os.path.normcase(r["path"]) == wanted]
    if not found:
        raise Refused("%s is not in the list. Name a listed folder on that drive, by its path or its short name." % name)
    if len(found) > 1:
        raise Refused("Several listed folders are called %s. Name one by its path." % name)
    _save(db, found[0], ANSWERS[answer], PERSON)


LINKS = {NVME: "inside the computer, on its fastest path", INSIDE: "inside the computer", CABLE: "on a USB cable", SLOW_CABLE: "on an old, slow cable", THUNDERBOLT: "on a Thunderbolt cable", CARD: "a memory card", NETWORK: "on the network"}


def words(kind, link, how=""):
    """'Solid (SSD), on a USB cable. Measured.'"""
    what = {SOLID: "Solid (SSD or flash)", SPINS: "Spinning disk"}.get(kind) or ("Network storage" if link == NETWORK else "The computer doesn’t say whether it is solid or spins")
    where = LINKS.get(link) if link != NETWORK or kind else None
    return what + (", " + where if where else "") + ("." if how not in (MEASURED, PERSON) else ". Found by timing a few small reads." if how == MEASURED else ". You said so.")


def state(db):
    """Lines for Claude: each folder with its tier, and what to ask."""
    lines, open_ = [], []
    labels = {r["id"]: "%s (%s)" % (r["label"], r["path"]) for r in db.execute("SELECT id, label, path FROM roots")}
    for id, (where, kind, link, how) in tiers(db).items():
        lines.append("%s: %s. %s" % (labels[id], where, "" if where in (CLOUD, PHONE) else words(kind, link, how)))
        if where == UNKNOWN:
            open_.append(labels[id])
    if open_:
        lines.append("Not known: %s. Ask the person once whether each is an SSD or a spinning hard disk, then `speed FOLDER --is ssd` or `--is disk`. If they don't know, leave it: the map says so." % ", ".join(open_))
    return [line.rstrip() for line in lines]
