"""Drives as they could be in a better format: how much room that would win, what else, which of the person's computers could use them, and where their files could wait.

This only imagines. Formatting a drive erases it, so the page says what has to be true first. What a format costs in room is worked out from the listed files, so what isn't listed may win more.
Speed is promised only where a source shows it:
- a Mac can't clean up (Trim) an SSD in exFAT, and writing can then slow down, from about 500 to 100 MB/s in one case: https://eclecticlight.co/2025/11/13/does-that-ssd-trim-and-why-is-it-important/
  It does so by itself with APFS on NVMe drives, over Thunderbolt for example, but not on every drive with a USB cable. So this is said of Thunderbolt drives only.
- looking through a million files took 3 to 20 times longer in APFS than in Mac OS Extended on a spinning disk: https://bombich.com/blog/2019/09/12/analysis-apfs-enumeration-performance-on-rotational-hard-drives
  So a spinning disk that only Macs use gets Mac OS Extended. Nobody is told to leave APFS for that alone, because it has other advantages.
Usual sizes of blocks: https://mskb.pkisolutions.com/kb/140365 (4 KB for NTFS up to 16 TB, 128 KB for exFAT from 32 GB on; other systems may choose far larger ones).
"""
import re

from . import formats, media, space
from .formats import LINUX, MAC, WINDOWS

SMALL_BLOCK, SHARED_BLOCK = 4096, 128 * 1024
ALL, KINDS_OF = (WINDOWS, MAC, LINUX), {WINDOWS: "Windows computers", MAC: "Macs", LINUX: "Linux computers"}
EXFAT, FAT32, NTFS, APFS, EXTENDED, EXT4 = "exFAT", "FAT32", "NTFS", "APFS", "Mac OS Extended (HFS+)", "ext4"
SHARE, LEAST = 0.02, 5 * 10**9            # of a drive's room, and bytes: less is not worth the work
NEARLY = 0.8                              # of the room that a format for fewer computers would win: then the one that all can use comes first
STICK = 64 * 10**9                        # smaller ones in FAT32 are often meant for a car, a printer or a camera


def system_of(path):
    """Mac, Windows or Linux, from how a computer writes its folders, or None."""
    path = path.replace("\\", "/")
    if re.match(r"^([A-Za-z]:|//)", path):
        return WINDOWS
    return MAC if re.match(r"^/(Users|Volumes|System|Library|Applications|private)(/|$)", path) else LINUX if re.match(r"^/(home|mnt|media|run|srv|opt|root|data|var|usr)(/|$)", path) else None


def _systems(db):
    """{computer: its system} for all computers on the maps."""
    out = {}
    for computer, path in db.execute("SELECT computer, path FROM roots WHERE id NOT IN (SELECT root_id FROM joined)"):
        out[computer] = out.get(computer) or system_of(path)
    for computer, path in db.execute("SELECT r.computer, j.path FROM joined j JOIN roots r ON r.id = j.root_id WHERE j.source NOT LIKE 'cloud:%' AND j.source NOT LIKE 'phone:%'"):
        out[computer] = out.get(computer) or system_of(path)
    # A whole drive is listed as "/" on a Mac and on Linux. What it is formatted as tells them apart.
    for computer, kind in db.execute("SELECT r.computer, m.kind FROM roots r JOIN joined j ON j.root_id = r.id JOIN room m ON m.root_id = r.id WHERE j.path = '/'"):
        out[computer] = out.get(computer) or next(iter(formats.KINDS.get(formats.name_of(kind), ((), 0, (None,)))[2]), None)
    return out


def best_for(systems, spins):
    """(format, bytes in a block) that all these systems can write, with small blocks where that is possible."""
    if systems == {MAC}:
        return EXTENDED if spins else APFS, SMALL_BLOCK
    if WINDOWS in systems and MAC not in systems:
        return NTFS, SMALL_BLOCK
    if systems == {LINUX}:
        return EXT4, SMALL_BLOCK
    return EXFAT, SHARED_BLOCK


def _lost(db, ids, block, name):
    folders = bool(space.FOLDERS_TAKE_BLOCKS.fullmatch(name))
    return sum(taken - listed for listed, taken in (space._taken(db, id, block, folders) for id in ids))


def _waiting(d, drives, known):
    """Where the files could wait while the drive is erased: another drive with room for all that is in use here, or several together."""
    used, disk = d["total"] - d["free"], d["pool"].rpartition(", ")[0]
    others = sorted(((o["free"], o["name"]) for o in drives if o is not d and "total" in o and known[o["ids"][0]][0] != media.PHONE and o["pool"].rpartition(", ")[0] != disk), reverse=True)
    others = [(free, name) for free, name in others if free > 0]
    if others and others[0][0] >= used:
        # The smallest one that is large enough, so that the large ones stay free.
        return {"need": used, "on": [min(o for o in others if o[0] >= used)[1]], "short": 0}
    some, left = [], used
    for free, name in others:
        if left > 0:
            some.append(name)
            left -= free
    return {"need": used, "on": some if left <= 0 else [], "short": max(0, left)}


def _option(db, d, systems, everyone, kind, link, best=None):
    """What formatting the drive for these systems would bring, or None when that is nothing."""
    today = d["format"]
    # What can use FAT32 can nearly always use exFAT too, also a television or another person's computer.
    name, block = (EXFAT, min(SHARED_BLOCK, d["block"])) if today == FAT32 else best or best_for(systems, kind == media.SPINS)
    if name == today and block >= d["block"]:
        return None
    lost = _lost(db, d["ids"], block, name) if name != today or block != d["block"] else d["lost"]
    room = max(0, d["lost"] - lost)
    gains = []
    if room >= max(LEAST, SHARE * d["total"]):
        gains.append("room")
    if formats.largest(today) and not formats.largest(name) and d["total"] >= STICK:
        gains.append("large files")
    if any(s in formats.KINDS[today][3] for s in systems):
        gains.append("writing")
    if name == APFS and today in (EXFAT, FAT32) and kind == media.SOLID and link == media.THUNDERBOLT:
        gains.append("speed")
    if not gains:
        return None
    return {"to": name, "as": "%s with smaller blocks" % name if name == today else name, "for": "every kind of computer" if for_all(name) else formats._list(KINDS_OF[s] for s in formats.KINDS[name][2]), "sorts": gains, "then": "%s, in blocks of %s" % (name, block_size(block)), "lost": lost, "room": room if "room" in gains else 0, "short": {"large files": "larger files fit", "writing": "more computers can write", "speed": "writes faster"}.get(gains[0], ""),
            "gains": _gains(d, name, gains, room, kind, [c for c, s in everyone.items() if s in formats.KINDS[today][3] and s in systems]), "computers": _computers(name, today, everyone)}


def block_size(n):
    return "%d MB" % (n >> 20) if n >= 1 << 20 else "%d KB" % (n >> 10) if n >= 1024 else "%d bytes" % n


def amount(n):
    return "%.1f TB" % (n / 1e12) if n >= 1e12 else "%.0f GB" % (n / 1e9) if n >= 1e10 else "%.1f GB" % (n / 1e9)


def _gains(d, name, gains, room, kind, readers):
    """Sentences for people."""
    out = []
    if "room" in gains:
        out.append("About %s more room, because files would no longer fill whole blocks of %s." % (amount(room), block_size(d["block"])))
    if "large files" in gains:
        out.append("Files of 4 GB and more would fit on it.")
    if "writing" in gains:
        out.append("%s could write to it, and not only read it." % formats._list(readers))
    if "speed" in gains:
        out.append("Writing would probably stay faster: a Mac can clean up this kind of SSD in APFS, and not in %s." % d["format"])
    elif kind == media.SPINS:
        out.append("Don’t expect it to be much faster: the disk spins as it did before.")
    if name == EXTENDED:
        out.append("APFS is Apple’s newer format, but on a spinning disk, looking through very many files can take much longer in it.")
    return out


def for_all(name):
    return name in formats.KINDS and set(ALL) <= set(formats.KINDS[name][2])


def _computers(name, today, everyone):
    """Which of the person's computers can use a format, and then which kinds of computer in general, because drives travel."""
    if for_all(name):
        return "Every Mac, Windows and Linux computer can read and write it."
    writes, reads = formats.KINDS[name][2:4]
    how = lambda s: "writes" if s in writes else "reads" if s in reads else ""  # noqa: E731
    mine = {c: how(s) for c, s in everyone.items() if s}
    others = {KINDS_OF[s]: how(s) for s in ALL if s not in everyone.values()}
    some = [("writes", "%s can read and write it."), ("reads", "%s can only read it."), ("", "%s can’t read it without extra software.")]
    out = [text % formats._list(c for c, x in can.items() if x == what) for can in (mine, {c: x for c, x in others.items() if x != "writes"}) for what, text in some if what in can.values()]
    return " ".join(out + (["Today every kind of computer can use this drive."] if for_all(today) else []))


def _room_for(w):
    if not w["need"]:
        return "It is empty, so nothing has to wait elsewhere."
    if w["short"]:
        some = w["need"] - w["short"]
        return "%s are in use there, and %s. A drive that isn’t listed was not counted, and may have room." % (amount(w["need"]), "the other drives on these maps have room for only %s of it" % amount(some) if some else "no other drive on these maps has room")
    return "The %s in use there would fit on %s in the meantime%s." % (amount(w["need"]), formats._list(w["on"]), ", spread over them" if len(w["on"]) > 1 else "")


def apply(labelled, db):
    """Puts `better` on each drive that would gain from another format: {now, options, room, unsure}, in sentences. The first option is one that all of the person's computers can use, and any other computer too where that costs little. Call it after speed.apply."""
    known, everyone = media.tiers(db), _systems(db)
    owner = dict(db.execute("SELECT id, computer FROM roots").fetchall())
    starts = {id for id, path in db.execute("SELECT r.id, COALESCE(j.path, r.path) FROM roots r LEFT JOIN joined j ON j.root_id = r.id") if media.OWN.match(path)}
    for d in labelled.drives:
        _, kind, link, _ = known[d["ids"][0]]
        own = everyone.get(owner[d["ids"][0]])
        # A computer's own drive holds its system, and memory cards belong to cameras.
        if "total" not in d or d["format"] not in formats.KINDS or link in (media.CARD, media.NETWORK) or known[d["ids"][0]][0] in (media.PHONE, media.CLOUD) or d["name"] in everyone or starts & set(d["ids"]) or not own:
            continue
        options = [_option(db, d, some, everyone, kind, link) for some in ([set(filter(None, everyone.values()))] + ([{own}] if len(set(filter(None, everyone.values()))) > 1 else []))]
        options = [o for k, o in enumerate(options) if o and all(o["to"] != p["to"] for p in options[:k] if p)]
        # A format for one computer only is worth telling when it brings clearly more.
        if len(options) == 2 and not (set(options[1]["gains"]) - set(options[0]["gains"]) or options[1]["room"] - options[0]["room"] >= max(LEAST, SHARE * d["total"])):
            options.pop()
        # A drive on a cable may meet another kind of computer one day, also when none is on the maps.
        shared = _option(db, d, set(ALL), everyone, kind, link, (EXFAT, SHARED_BLOCK)) if link != media.INSIDE and options and not any(for_all(o["to"]) for o in options) else None
        if shared:
            first = for_all(d["format"]) and set(options[0]["sorts"]) <= set(shared["sorts"]) and shared["room"] >= NEARLY * options[0]["room"]
            options.insert(0 if first else len(options), shared)
        for o in options:
            del o["sorts"]
        if options:
            d["better"] = {"now": "%s, in blocks of %s" % (d["format"], block_size(d["block"])), "options": options, "room": _room_for(_waiting(d, labelled.drives, known)),
                           "unsure": "The room is worked out from the sizes of the listed files. %sNothing here was tried on the drive." % ("What isn’t listed was not counted. " if d["other"] else "")}


def future(labelled):
    """The same for the description of a future that the person chooses: one entry for each drive with a suggestion, in plain sentences."""
    return {"drives": [{"name": d["name"], "now": d["better"]["now"], "then": o["then"], "gains": " ".join(o["gains"] + [o["computers"]]), "erases": True, "room": d["better"]["room"], "unsure": d["better"]["unsure"]}
                       for d in labelled.drives if "better" in d for o in d["better"]["options"][:1]]}
