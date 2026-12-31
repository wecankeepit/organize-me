"""What the maps cover and what they don't yet, from the linked folders and the person's own words alone.

Nothing outside the listed folders is looked at to find out what is missing. So this names the usual folders beside the linked ones without knowing
whether they are there, and keeps what the person said is still to come (`later`) or stays out (`out`).
"""
import re

from . import drives, scan, several

HOME = re.compile(r"^(?:([A-Za-z]:\\Users\\[^\\]+\\)(?:OneDrive[^\\]*\\)?|(/Users/[^/]+/)|(/home/[^/]+/))([^\\/]+)[\\/]?$", re.I)
USUAL = [("Documents", "Pictures", "Desktop", "Videos", "Music", "Downloads"), ("Documents", "Pictures", "Desktop", "Movies", "Music", "Downloads"),
         ("Documents", "Pictures", "Desktop", "Videos", "Music", "Downloads")]
GAPS = {drives.CLOUD: "Only in the cloud, so not listed", drives.OTHER: "On another drive, so not listed here"}
QUIET = (drives.AGAIN, drives.WORK, drives.OWN)       # left out, but nothing is missing because of it
STAYS_OUT = ("Loose files that lie directly in the user folder or at the top of a drive, outside every folder there.",
             "The folders that the Claude app doesn't accept, such as its own.")
LIMIT = "organize-me knows only the folders that were linked. It doesn't look for others, so this list can miss some."


def say(db, places, computer=None, state="later"):
    """Keeps what the person said about places that aren't linked. `done` takes a place off the list."""
    own = db.execute("SELECT computer FROM roots WHERE id NOT IN (SELECT root_id FROM joined) ORDER BY id DESC LIMIT 1").fetchone()
    computer = _known_name(db, computer) if computer else own[0] if own else scan.this_computer()
    for place in places:
        db.execute("DELETE FROM places WHERE computer = ? AND LOWER(place) = LOWER(?)", (computer, place))
        if state != "done":
            db.execute("INSERT INTO places VALUES (?, ?, ?, '')", (computer, place, state))
    db.commit()


def _known_name(db, computer):
    """The name as it is on the maps, however the person wrote it."""
    names = [r[0] for r in db.execute("SELECT computer FROM roots UNION SELECT computer FROM places")]
    return next((n for n in names if scan.fold(n) == scan.fold(computer)), computer)


def _last(path):
    return scan.fold(re.split(r"[\\/]", path.rstrip("\\/"))[-1])


def coverage(db):
    """One entry for each computer, this one first: its folders, gaps inside them, usual folders not linked, and what the person said."""
    out = {}
    away = {r[0]: r[1] for r in db.execute("SELECT root_id, path FROM joined")} if several.has(db, "joined") else {}

    phones = several.closed_here(db) - several.closed_here(db, phones=False)

    def entry(name):
        return out.setdefault(name, {"name": name, "here": False, "folders": [], "gaps": [], "usual": [], "later": [], "out": [], "phone": False})

    for r in sorted(db.execute("SELECT * FROM roots").fetchall(), key=lambda r: (r["id"] in away, r["id"])):
        files, size = db.execute("SELECT COUNT(*), COALESCE(SUM(f.size), 0) FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.root_id = ? AND f.sidecar = 0", (r["id"],)).fetchone()
        here = entry(r["computer"])
        here["here"] |= r["id"] not in away
        here["phone"] |= r["id"] in phones
        here["folders"].append({"name": r["label"], "path": away.get(r["id"], r["path"]), "files": files, "bytes": size, "finished": bool(r["finished"])})
        for state, why, count in db.execute("SELECT state, why, COUNT(*) FROM dirs WHERE root_id = ? AND (state = 'failed' OR state = 'skipped' AND why IS NOT NULL) "
                                            "GROUP BY 1, 2 ORDER BY 3 DESC", (r["id"],)).fetchall():
            if state == "failed" or why not in QUIET:
                some = [d[0] or r["label"] for d in db.execute("SELECT path FROM dirs WHERE root_id = ? AND state = ? AND why IS ? ORDER BY depth, id LIMIT 3", (r["id"], state, why))]
                here["gaps"].append({"folder": r["label"], "why": "Could not be read (%s)" % why if state == "failed" else GAPS.get(why, why), "count": count, "some": some})
    if several.has(db, "places"):
        for p in db.execute("SELECT computer, place, state FROM places ORDER BY place"):
            here = entry(p["computer"])
            # A folder that has been linked since then is no longer missing.
            if p["state"] == "out" or not any(scan.fold(p["place"]) in (scan.fold(f["path"].rstrip("\\/")), scan.fold(f["name"])) for f in here["folders"]):
                here[p["state"]].append(p["place"])
    for here in out.values():
        homes = [m for m in (HOME.match(f["path"]) for f in here["folders"]) if m]
        system = next((i for i in range(3) if homes and homes[0].group(i + 1)), None)
        # Nothing is missing beside the linked folders when the user folder itself, or one around it, is listed.
        if homes and not any(scan.fold(homes[0].group(system + 1)).startswith(scan.fold(f["path"].rstrip("\\/") + homes[0].group(system + 1)[-1])) for f in here["folders"]):
            known = {scan.fold(m.group(4)) for m in homes} | {_last(p) for p in here["later"] + here["out"]}
            here["usual"] = [n for n in USUAL[system] if scan.fold(n) not in known]
    return {"computers": list(out.values()), "stays": STAYS_OUT, "limit": LIMIT}


def text(found):
    lines = []
    for c in found["computers"]:
        lines.append("%s%s" % (c["name"], ", this computer" if c["here"] and len(found["computers"]) > 1 else ""))
        for f in c["folders"]:
            lines.append("  Covered: %s (%s), %s files, %.1f GB%s" % (f["name"], f["path"], format(f["files"], ","), f["bytes"] / 1e9, "" if f["finished"] else ", not finished"))
        if not c["folders"]:
            lines.append("  Nothing is covered yet.")
        for g in c["gaps"]:
            more = " and %s more" % format(g["count"] - len(g["some"]), ",") if g["count"] > len(g["some"]) else ""
            lines.append("  Not covered, in %s: %s%s. %s." % (g["folder"], ", ".join(g["some"]), more, g["why"]))
        lines += ["  Not covered yet: %s" % p for p in c["later"]]
        if c["usual"]:
            lines.append("  Not linked, if they are there: %s" % ", ".join(c["usual"]))
        lines += ["  Left out, as the person said: %s" % p for p in c["out"]]
    return "\n".join(lines + ["Always left out:"] + ["  " + s for s in found["stays"]] + [found["limit"]])
