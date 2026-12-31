"""The invented life of drives.py with a second computer, an older laptop and a phone, to try the line that sums up what a person owns and rents.

    python3 examples/invented/owned.py private/owned
    cp examples/invented/facets.json private/owned/
    python3 -m organize_me maps --work private/owned --title "Example: an invented life on three computers and a phone" --invented

The laptop's list is an older one, which says nothing of its processor. So the line counts it and says that its part of the sum is missing.
"""
import json
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent.parent), str(Path(__file__).resolve().parent)]
import drives  # noqa: E402
from organize_me import inventory, listed, power, several, sorter, work as working  # noqa: E402

MINI = {"cpus": [{"name": "Apple M2", "cores": [{"count": 4}, {"count": 4}]}], "gpus": [{"name": "Apple M2", "cores": 10}]}
PC = {"cpus": [{"name": "AMD Ryzen 5 5600X 6-Core Processor", "cores": [{"count": 6, "hz": 3700000000}]}], "gpus": [{"name": "NVIDIA GeForce RTX 3060"}]}
GB = 10 ** 9
OTHERS = [
    ("Studio PC", PC, [("C:\\", "Windows", 1000 * GB, 410 * GB), ("D:\\", "Glazes", 4000 * GB, 2900 * GB)], ["Glaze tests/test %02d.jpg", "Orders/2019/order %02d.pdf"]),
    ("Old laptop", None, [("/", "Macintosh HD", 250 * GB, 31 * GB)], ["Letters/letter %02d.docx"]),
    ("Wren's iPhone", power.iphone("iPhone14,5"), [("/", "Wren's iPhone", 128 * GB, 22 * GB)], ["DCIM/100APPLE/IMG_%04d.HEIC"]),
]


def lines(name, machine, places, files):
    now, number, count = time.time(), 0, 0
    yield json.dumps(dict({"format": listed.FORMAT, "version": 1, "id": name, "computer": name, "made": now}, **({"machine": machine} if machine else {})))
    for source, (path, label, total, free) in enumerate(places, 1):
        yield json.dumps({"source": source, "path": path, "name": label, "kind": "drive", "disk": "%s %d" % (name, source), "room": {"pool": "1", "fs": "invented", "total": total, "free": free, "block": 4096}})
        number += 1
        folders = {"": number}
        yield json.dumps({"dir": number, "in": 0, "name": "", "source": source})
        for n in range(1, 40):
            *above, file = (files[source % len(files)] % n).split("/")
            at = ""
            for folder in above:
                inside, at = at, at + "/" + folder
                if at not in folders:
                    number += 1
                    folders[at] = number
                    yield json.dumps({"dir": number, "in": folders[inside], "name": folder, "source": source})
            count += 1
            yield json.dumps({"file": file, "in": folders[at], "size": 2400000 + n * 70001, "modified": 1546300800 + n * 1100000})
    yield json.dumps({"end": True, "files": count})


def build(work):
    path = drives.build(work)
    db = inventory.connect(path, write=True)
    for root, in db.execute("SELECT id FROM roots WHERE id NOT IN (SELECT root_id FROM joined)").fetchall():
        power.note(db, root, MINI)
    db.execute("UPDATE roots SET computer = 'Kitchen Mac' WHERE computer = 'invented'")
    power.plan(db, "Google Drive", "100 GB", "38 GB")
    db.close()
    with working.Job(work, "join", say=lambda text: None, pause="none") as job:
        for name, machine, places, files in OTHERS:
            built = Path(work) / "invented-list.partial"
            open(built, "wb").close()
            listed.build(built, lines(name, machine, places, files))
            several._take_in(job, built, None, None, ("phone:" if "iPhone" in name else "list:") + name)
            open(built, "wb").close()
        sorter.sort_files(job, None)
    return path


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print("Written to", build(sys.argv[1]))
