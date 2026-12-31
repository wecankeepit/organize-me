"""Invented people with very different computers, to try the map of storage speeds and the one of better formats.

    python3 examples/invented/speeds.py studio private/studio
    python3 -m organize_me maps --work private/studio --title "Example: an invented film maker's drives" --invented

`laptop`: a student with one computer and one drive. `studio`: a film maker with a Mac, an outside SSD, a large disk in a wasteful format, and network storage.
`tower`: a PC with three drives, and an old stick. `old`: a computer that has only a spinning disk, with an outside drive that says nothing of itself. `both`: a Mac and a PC that share a disk.
"""
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent.parent), str(Path(__file__).resolve().parent)]
from organize_me import inventory, media, naming, space  # noqa: E402

KB, MB, GB, TB = 10**3, 10**6, 10**9, 10**12
NOW = datetime(2026, 12, 1, 12, tzinfo=timezone.utc).timestamp()
MAC, PC = "Mia's Mac", "Tower PC"
# One line for each heap of files: (folder, how a file is called, how many, sizes from and to, changed how many days ago from and to, whose)
WRITING = [("Documents/Letters", "letter to the bank %d.docx", 60, 20 * KB, 90 * KB, 900, 3500, "mine"), ("Documents/Thesis", "chapter %d.docx", 9, 200 * KB, 4 * MB, 2, 60, "mine"),
           ("Documents/Thesis/Sources", "source %d.pdf", 80, 300 * KB, 9 * MB, 40, 600, "theirs"), ("Documents/Taxes", "receipt %d.pdf", 150, 50 * KB, 900 * KB, 300, 2500, "mine")]
PHOTOS = [("Pictures/2016 Azores", "DSC_%04d.jpg", 700, 4 * MB, 9 * MB, 3700, 3720, "mine"), ("Pictures/2026 Harvest", "IMG_%04d.heic", 260, 2 * MB, 4 * MB, 45, 52, "mine")]
CODE = [("Projects/tide-clock", "package.json", 1, KB, 2 * KB, 9, 10, "mine"), ("Projects/tide-clock/src", "part%d.ts", 140, KB, 30 * KB, 9, 300, "mine"), ("Projects/tide-clock/node_modules/lib", "m%d.js", 900, KB, 40 * KB, 200, 210, "theirs"),
        ("Projects/first-game", "package.json", 1, KB, 2 * KB, 2200, 2201, "mine"), ("Projects/first-game/src", "g%d.js", 60, KB, 30 * KB, 2200, 2300, "mine")]
FILM = [("Films/Salt Road", "Salt Road.prproj", 1, 30 * MB, 60 * MB, 3, 4, "mine"), ("Films/Salt Road/Footage", "A001_C%03d.mov", 120, GB, 4 * GB, 20, 400, "mine")]
OLD_FILMS = [("Films done/%s" % name, "clip%03d.mov", 170, GB, 6 * GB, 900 + 400 * k, 1000 + 400 * k, "mine") for k, name in enumerate(("Lighthouse", "Two Rivers", "Bakers at Night"))]
TINY = [("Stills/roll %02d" % k, "frame%05d.jpg", 1000, 120 * KB, 700 * KB, 1200 + k * 30, 1210 + k * 30, "mine") for k in range(60)]
GAMES = [("Games/Star Freight", "pak%03d.pak", 60, 900 * MB, 2 * GB, 30, 400, "theirs")]
BACKUP = [("Backup of laptop/" + folder, *rest) for folder, *rest in WRITING + PHOTOS]
KEPT = [("Archives", "old computer %d.zip", 6, 8 * GB, 30 * GB, 1500, 3000, "mine"), ("Machines", "test system.vdi", 1, 40 * GB, 41 * GB, 5, 6, "mine")]

# (name, folder that was listed, computer, (kind, connection), format, room, bytes in a block, in use by other files, what lies there)
SETS = {
    "laptop": [("Home", "C:\\Users\\sam", "Sam's laptop", (media.SOLID, media.NVME), "ntfs", 256 * GB, 4096, 120 * GB, WRITING + PHOTOS + CODE)],
    "studio": [("Mia", "/Users/mia", MAC, (media.SOLID, media.NVME), "apfs", 494 * GB, 4096, 90 * GB, WRITING + PHOTOS + CODE),
               ("FAST BOX", "/Volumes/FAST BOX", MAC, (media.SOLID, media.THUNDERBOLT), "exfat", 1 * TB, 128 * 1024, 0, OLD_FILMS[:1]),
               ("BIG DISK", "/Volumes/BIG DISK", MAC, (media.SPINS, media.CABLE), "exfat", 4 * TB, 2 << 20, 100 * GB, FILM + OLD_FILMS[1:] + TINY + KEPT[:1]),
               ("shelf", "/Volumes/shelf", MAC, ("", media.NETWORK), "smbfs", 8 * TB, 4096, 3 * TB, BACKUP)],
    "tower": [("alex", "C:\\Users\\alex", PC, (media.SOLID, media.NVME), "ntfs", 500 * GB, 4096, 200 * GB, WRITING + CODE + GAMES),
              ("D", "D:\\Media", PC, (media.SOLID, media.INSIDE), "ntfs", 1 * TB, 4096, 0, PHOTOS + KEPT + OLD_FILMS[:1]), ("E", "E:\\Store", PC, (media.SPINS, media.INSIDE), "ntfs", 4 * TB, 4096, 0, FILM + OLD_FILMS[1:2] + BACKUP),
              ("F", "F:\\Stick", PC, (media.SOLID, media.CABLE), "fat32", 128 * GB, 32768, 0, [("Songs", "song %d.mp3", 300, 3 * MB, 9 * MB, 1500, 3000, "theirs")])],
    "old": [("ines", "C:\\Users\\ines", "Family PC", (media.SPINS, media.INSIDE), "ntfs", 1 * TB, 4096, 60 * GB, WRITING + PHOTOS), ("G", "G:\\Copies", "Family PC", ("", media.CABLE), "ntfs", 2 * TB, 4096, 0, BACKUP)],
    "both": [("Mia", "/Users/mia", MAC, (media.SOLID, media.NVME), "apfs", 494 * GB, 4096, 90 * GB, WRITING), ("mia", "C:\\Users\\mia", PC, (media.SOLID, media.INSIDE), "ntfs", 500 * GB, 4096, 90 * GB, CODE + WRITING),
             ("SHARED", "/Volumes/SHARED", MAC, (media.SPINS, media.CABLE), "exfat", 1 * TB, 1 << 20, 0, TINY + PHOTOS)],
}


def build(which, work):
    """Writes the inventory of one of SETS into the folder `work`."""
    work, luck = Path(work), random.Random(which)
    work.mkdir(parents=True, exist_ok=True)
    (work / inventory.FILE_NAME).unlink(missing_ok=True)
    db = inventory.connect(work, write=True)
    why = inventory.reason_id(db, "invented", "Known, because this file was invented.")
    groups = {}
    for number, (name, path, computer, (kind, link), form, total, block, others, heaps) in enumerate(SETS[which], 1):
        root = db.execute("INSERT INTO roots (path, label, computer, started, finished) VALUES (?, ?, ?, ?, ?)", (path, name, computer, NOW, NOW)).lastrowid
        folders = {}

        def folder(at):
            if at not in folders:
                up, _, last = at.rpartition("/")
                above = folder(up) if at else None
                folders[at] = db.execute("INSERT INTO dirs (root_id, parent_id, name, path, depth, state) VALUES (?, ?, ?, ?, ?, 'done')", (root, above, last or name, at, at.count("/") + bool(at))).lastrowid
            return folders[at]

        for at, called, count, small, large, newest, oldest, whose in heaps:
            luck.seed("%s %s" % (at.replace("Backup of laptop/", ""), called))        # a backup holds the same files
            for n in range(1, count + 1):
                file, size = called % n if "%" in called else called, luck.randint(small, large)
                day = NOW - luck.uniform(newest, oldest) * 86400
                id = db.execute("INSERT INTO files (dir_id, name, ext, kind, size, modified) VALUES (?, ?, ?, ?, ?, ?)", (folder(at), file, naming.extension(file), naming.kind_of(file), size, day)).lastrowid
                db.execute("INSERT INTO sorted VALUES (?, ?, 1, ?)", (id, whose, why))
                groups.setdefault((file, size, day), []).append(id)
        disk = "invented disk %d of %s" % (number, which)
        db.execute("INSERT INTO disks VALUES (?, ?)", (root, disk))
        db.execute("INSERT INTO media VALUES (?, ?, ?, 'system')", (root, kind, link))
        listed, taken = space._taken(db, root, block, bool(space.FOLDERS_TAKE_BLOCKS.fullmatch(form)))
        db.execute("INSERT INTO room VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (root, disk + ", 1", form, total, max(0, total - taken - others), block, listed, taken, NOW))
    for same in groups.values():
        if len(same) > 1:
            db.executemany("INSERT INTO copies VALUES (?, ?, 'whole')", [(id, same[0]) for id in same])
    db.commit()
    db.close()
    return work


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in SETS:
        raise SystemExit(__doc__)
    print("Written to", build(*sys.argv[1:]))
