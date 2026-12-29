"""The invented life of make.py with some of its files on a second disk, and a few chosen ones in a Google Drive, to try the map of originals, backup and curated selection.

    python3 examples/invented/drives.py private/drives
    cp examples/invented/facets.json private/drives/
    python3 -m organize_me maps --work private/drives --title "Example: an invented life on three drives" --invented

With make.py alone there is one disk and nothing chosen, so the same map shows the second drive and the selection only as suggestions.
"""
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent.parent), str(Path(__file__).resolve().parent)]
import make  # noqa: E402
from organize_me import inventory, naming  # noqa: E402

SPARE, CLOUD = "SPARE DISK", "Google Drive"


def places(path):
    """Where else a file of the old drive is kept: [(drive, path there)]."""
    top, _, rest = path.partition("/")
    out = []
    if top == "Documents" and not rest.startswith(("kids", "school", "School")) or top == "Pictures" and rest.startswith(("Wren", "2003", "2004", "Honeymoon", "Agnes", "scans")):
        out.append((SPARE, "Copy of old drive/" + path))
    name = path.rpartition("/")[2]
    if path.startswith("Pictures/Oaxaca") and "/raw/" not in path and naming.kind_of(name) == "photo" and int("0" + "".join(c for c in name if c.isdigit())[-4:]) % 9 == 0:
        out.append((CLOUD, "My Drive/Portfolio/Oaxaca/" + name))
    if path.startswith("Documents/writing/") and "REALLY" in name:
        out.append((CLOUD, "My Drive/Portfolio/" + name))
    if path.startswith("Pictures/Moving to Lisbon/") and not naming.is_sidecar(name):
        out.append((CLOUD, "My Drive/Lisbon photos/" + name))
    return out


def build(work, more=()):
    """`more` holds further files: (drive, path, size, day in seconds, "mine" or "theirs")."""
    path = make.make_inventory(work)
    db = inventory.connect(path, write=True)
    now = time.time()
    roots, folders = {}, {}
    for name, address, computer in ((SPARE, "/Volumes/SPARE DISK", "invented"), (CLOUD, "Google Drive", CLOUD)):
        roots[name] = db.execute("INSERT INTO roots (path, label, computer, started, finished) VALUES (?, ?, ?, ?, ?)", (address, name, computer, now, now)).lastrowid
    db.execute("INSERT INTO joined VALUES (?, 'cloud:invented', 1, '/', ?)", (roots[CLOUD], now))
    first = db.execute("SELECT MIN(id) FROM roots").fetchone()[0]
    db.executemany("INSERT INTO disks VALUES (?, ?)", [(first, "invented disk 1"), (roots[SPARE], "invented disk 2")])

    def folder(root, path):
        if (root, path) not in folders:
            up, _, name = path.rpartition("/")
            above = folder(root, up) if path else None
            depth = path.count("/") + 1 if path else 0
            folders[root, path] = db.execute("INSERT INTO dirs (root_id, parent_id, name, path, depth, state) VALUES (?, ?, ?, ?, ?, 'done')", (roots[root], above, name or root, path, depth)).lastrowid
        return folders[root, path]

    def put(root, path, size, day, answer):
        up, _, name = path.rpartition("/")
        new = db.execute("INSERT OR IGNORE INTO files (dir_id, name, ext, kind, size, modified, cloud) VALUES (?, ?, ?, ?, ?, ?, ?)", (folder(root, up), name, naming.extension(name), naming.kind_of(name), size, day, 2 if root == CLOUD else 0))
        if not new.rowcount:
            return None
        db.execute("INSERT INTO sorted VALUES (?, ?, 1, ?)", (new.lastrowid, answer, inventory.reason_id(db, "invented", "Known, because this file was invented.")))
        return new.lastrowid

    for row in db.execute("SELECT i.*, s.answer AS truth FROM inventory i JOIN sorted s ON s.file_id = i.id WHERE i.sidecar = 0 AND i.root_id = ?", (first,)).fetchall():
        for root, to in places(row["path"]):
            new = put(root, to, row["size"], row["modified"], row["truth"])
            if new:
                group = row["copy_group"] or row["id"]
                db.execute("INSERT OR IGNORE INTO copies VALUES (?, ?, ?)", (row["id"], group, "likely" if root == CLOUD else "whole"))
                db.execute("INSERT INTO copies VALUES (?, ?, ?)", (new, group, "likely" if root == CLOUD else "whole"))
    for n in range(1, 25):
        put(SPARE, "Slides from the attic/slide %02d.tif" % n, 61000000 + n * 1013, 1262347200 + n * 90, "mine")
    # Work with a lot behind it, a prize, and an evening's work that is called final too.
    for n in range(1, 9):
        put(SPARE, "Kiln Songs/drafts/kiln songs draft %d.docx" % n, 180000 + n * 7001, 1420070400 + n * 12600000, "mine")
    put(SPARE, "Kiln Songs/Published/Kiln Songs final.pdf", 5200417, 1530403200, "mine")
    put(SPARE, "Exhibitions/Lisbon ceramics prize 2018, shortlisted/blue bowl.jpg", 7400323, 1527811200, "mine")
    put(SPARE, "Exhibitions/Lisbon ceramics prize 2018, shortlisted/entry form.pdf", 120411, 1525132800, "mine")
    put(SPARE, "bake sale poster final.pdf", 300119, 1525132800, "mine")
    for one in more:
        put(*one)
    db.commit()
    db.close()
    return path


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print("Written to", build(sys.argv[1]))
