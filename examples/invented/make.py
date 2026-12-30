"""Turn files.tsv into something to work on. Nothing is written outside the folder you name.

    python3 examples/invented/make.py inventory private/invented     # an inventory, with the true answers in it
    python3 examples/invented/make.py files /tmp/nell                # the files themselves, to scan

The files have their full sizes but take almost no space: they are holes with a few real bytes at each end.
"""
import csv
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent.parent), str(HERE)]

from organize_me import inventory, naming, space  # noqa: E402
from sparse import sparse  # noqa: E402


def rows():
    with open(HERE / "files.tsv", newline="", encoding="utf-8") as lines:
        for row in csv.DictReader(lines, delimiter="\t"):
            row["size"] = int(row["size"])
            row["modified"] = datetime.strptime(row["modified"], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
            yield row


def make_files(folder):
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit("%s is not empty, so nothing was written." % folder)
    for row in rows():
        path = folder / row["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        mark = ("%s invented " % row["content"]).encode()
        with open(path, "wb") as out:
            sparse(out)
            out.write(mark[:row["size"]])
            if row["size"] > 2 * len(mark):
                out.seek(row["size"] - len(mark))
                out.write(mark)
            out.truncate(row["size"])
        os.utime(path, (row["modified"], row["modified"]))


def room(db, root, disk, total, used_by_others, block):
    """Gives a listed folder an invented disk of `total` bytes, on which files that aren't listed take `used_by_others`."""
    db.execute("INSERT OR REPLACE INTO disks VALUES (?, ?)", (root, disk))
    listed, taken = space._taken(db, root, block, True)
    free = (total - taken - used_by_others) // block * block
    db.execute("INSERT OR REPLACE INTO room VALUES (?, ?, 'exfat', ?, ?, ?, ?, ?, ?)", (root, disk + ", 1", total, free, block, listed, taken, time.time()))


def make_inventory(work):
    path = Path(work) / inventory.FILE_NAME
    if path.exists():
        raise SystemExit("%s is already there, so nothing was written." % path)
    db = inventory.connect(path, write=True)
    now = time.time()
    root = db.execute("INSERT INTO roots (path, label, computer, started, finished) VALUES (?, ?, ?, ?, ?)",
                      ("/Volumes/OLD DRIVE", "OLD DRIVE", "invented", now, now)).lastrowid
    folders = {}

    def folder(path):
        if path not in folders:
            up, _, name = path.rpartition("/")
            parent = folder(up) if path else None
            name = name or "OLD DRIVE"
            secret, bundle = inventory.folder_facts(name, path, parent)
            new = db.execute("INSERT INTO dirs (root_id, parent_id, name, path, depth, state, secret, bundle_kind) "
                             "VALUES (?, ?, ?, ?, ?, 'done', ?, ?)",
                             (root, parent and parent["id"], name, path, parent["depth"] + 1 if parent else 0, secret, bundle)).lastrowid
            bundle_id = (parent and parent["bundle_id"]) or (new if bundle else None)
            db.execute("UPDATE dirs SET bundle_id = ? WHERE id = ?", (bundle_id, new))
            folders[path] = dict(id=new, depth=parent["depth"] + 1 if parent else 0, secret=secret, bundle_kind=bundle, bundle_id=bundle_id)
        return folders[path]

    first = {}
    for row in rows():
        up, _, name = row["path"].rpartition("/")
        file_id = db.execute(
            "INSERT INTO files (dir_id, name, ext, kind, size, modified, secret, sidecar) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (folder(up)["id"], name, naming.extension(name), naming.kind_of(name), row["size"], row["modified"],
             naming.secret_file(name), naming.is_sidecar(name))).lastrowid
        db.execute("INSERT INTO sorted VALUES (?, ?, 1, ?)", (file_id, row["truth"], inventory.reason_id(db, "invented", "Known, because this file was invented.")))
        first.setdefault(row["content"], []).append(file_id)
    for ids in first.values():
        if len(ids) > 1:
            db.executemany("INSERT INTO copies VALUES (?, ?, 'whole')", [(i, ids[0]) for i in ids])
    room(db, root, "invented disk 1", 160000000000, 9000000000, 1 << 20)
    db.commit()
    db.close()
    return path


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("inventory", "files"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "files":
        make_files(sys.argv[2])
    else:
        make_inventory(sys.argv[2])
    print("Written to", sys.argv[2])
