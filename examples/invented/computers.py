"""Four invented desktops of one family, to try the check of what was set aside.

    python3 examples/invented/computers.py /tmp/desks
    python3 -m organize_me run /tmp/desks/* --work private/desks --pause none
    python3 -m organize_me answer /tmp/desks-answers.jsonl --work private/desks
    python3 -m organize_me known get file:///tmp/desks-published.bloom --work private/desks
    python3 -m organize_me known --work private/desks --pause none
    python3 -m organize_me maps --work private/desks --title "Example: an invented family's four computers" --invented

Most files are the same on every desktop and come from elsewhere. The family's photos are on all of them too, and a few things of their own lie
where they are easily missed: inside apps, in programs' data and in a folder of films. The true answers are in truth(), by path.
As in make.py, the files have their full sizes but take almost no space.
"""
import hashlib
import json
import os
import random
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent.parent), str(Path(__file__).resolve().parent)]
from sparse import sparse  # noqa: E402

KB, MB = 1000, 1000000
DESKS = ("KITCHEN PC", "NELL STUDIO", "IVO LAPTOP", "OLD TOWER")


def listing():
    """(desk, path, size, day, content, truth), always the same."""
    luck = random.Random(11)
    out = []

    def put(desks, path, size, year, truth, content=None):
        content = content or "%s/%s" % (truth, path)
        day = datetime(year, luck.randint(1, 12), luck.randint(1, 28), 12, tzinfo=timezone.utc).timestamp()
        for d in desks:
            out.append((DESKS[d], path, size, day, content, truth))

    every = range(4)
    for i in range(1400):
        put(every, "Windows/System32/%s%03d.dll" % (luck.choice(["net", "gdi", "ker", "usr", "api"]), i), luck.randint(20, 900) * KB, 2015, "theirs")
    for app in ("Glaze Mixer", "PhotoBench", "Tunesmith", "WriteRight"):
        for i in range(180):
            put(every, "Program Files/%s/lib/part%03d.dat" % (app, i), luck.randint(5, 400) * KB, 2016, "theirs")
        for i in range(60):
            put(every, "Program Files/%s/images/button%02d.png" % (app, i), luck.randint(1, 30) * KB, 2016, "theirs")
        put(every, "Program Files/%s/readme.txt" % app, 4 * KB, 2016, "theirs")
    for i in range(900):
        put([1], "Projects/shop-site/node_modules/pkg%03d/index.js" % i, luck.randint(1, 60) * KB, 2018, "theirs")
    for d in every:
        for i in range(500):
            put([d], "Users/family/AppData/Local/Browser/Cache/f_%06x" % luck.randrange(16 ** 6), luck.randint(1, 300) * KB, 2019, "theirs")
        for i in range(120):
            put([d], "Users/family/AppData/Roaming/Settings%d/state%03d.xml" % (i % 7, i), luck.randint(1, 40) * KB, 2018, "theirs")
    for album, artist in (("Harbour Lights", "The Quiet Ferries"), ("Slow Kiln", "Mara Oyelaran"), ("Tin Roof", "Dunmore Four")):
        for i in range(1, 13):
            put([0, 1, 2], "Users/family/Music/%s/%s/%02d Song %d.mp3" % (artist, album, i, i), luck.randint(3, 9) * MB, 2010, "theirs")
    for i in range(18):
        put([0, 3], "Users/family/Downloads/%s manual %d.pdf" % (luck.choice(["Kiln", "Oven", "Radio", "Bicycle"]), i), luck.randint(1, 6) * MB, 2014, "theirs")
    for name in ("The Lantern Coast", "Seven Bridges", "Paper Moonlight"):
        put([0], "Users/family/Movies/%s.mp4" % name, 1400 * MB, 2013, "theirs")
    # On all four and in no way elsewhere: the photos that the family keeps everywhere.
    for i in range(640):
        put(every, "Users/family/Pictures/%d/IMG_%04d.JPG" % (2009 + i // 80, 1000 + i), luck.randint(2, 6) * MB, 2009 + i // 80, "mine")
    for d, who in enumerate(("Kitchen", "Nell", "Ivo", "Agnes")):
        for i in range(40):
            put([d], "Users/family/Documents/%s/Letter %02d.docx" % (who, i), luck.randint(20, 90) * KB, 2012 + i % 6, "mine")
    # Collected: each postcard can be found elsewhere, but not this choice of them.
    for i in range(320):
        put([1, 3], "Users/family/Pictures/Postcards/%s-%03d.gif" % (luck.choice(["heron", "teapot", "moon", "ferry"]), i), luck.randint(40, 400) * KB, 2011, "collected")
    # Their own, in places where programs keep theirs.
    for i in range(24):
        put([1], "Program Files/PhotoBench/Exports/IMG_%04d.JPG" % (7300 + i), luck.randint(2, 5) * MB, 2017, "mine")
    for name in ("Letter to Agnes.docx", "Contract Harrow Clay.docx", "Glaze tests 2016.xlsx"):
        put([1], "Users/family/AppData/Roaming/WriteRight/Unsaved/" + name, 40 * KB, 2016, "mine")
    for name in ("Wren first steps.mp4", "Harvest at the farm.mp4"):
        put([0], "Users/family/Movies/" + name, 300 * MB, 2012, "mine")
    put([2], "Users/family/AppData/Roaming/Talk/Received/IMG-20180611-WA0007.jpg", 380 * KB, 2018, "mine")
    put([3], "Users/family/AppData/Local/Scanner/scan0042.pdf", 900 * KB, 2013, "mine")
    # Published, though names don't say so: a program's sample picture named like a camera's, and an old disc copied into a folder.
    put(every, "Program Files/PhotoBench/Welcome/IMG_0001.JPG", 900 * KB, 2016, "theirs")
    for i in range(320):
        put([3], "Users/family/Old disc/VOL%d/E%04d.GRX" % (i // 80, i), luck.randint(5, 200) * KB, 1999, "theirs")
    # Saved from the web, and judged by the folder's name alone. A few of the family's own photos were saved among them.
    for i in range(1300):
        put([1], "Users/family/Pictures/From the web/%s/%s_%04d.jpg" % (luck.choice(["birds", "boats", "kilns", "quilts"]), luck.choice(["blue", "old", "large", "small"]), i), 6 * KB, 2012, "theirs", "picture %d" % i)
    for i in range(120):
        put([1], "Users/family/Pictures/From the web/for the wall/%s_%04d.jpg" % (luck.choice(["porch", "lake", "picnic"]), i), 6 * KB, 2012, "mine", "camera %d" % i)
    for i in range(30):
        put([2], "Users/family/Projects/Boat plans/sheet %d/thumbs/IMG_%04d_t.jpg" % (i, 4000 + i), 5 * KB, 2011, "theirs")
    return out


GRAY = bytes.fromhex(
    "ffe000104a46494600010100000100010000ffdb004300140e0f120f0d14121012171514181e32211e1c1c1e3d2c2e243249404c4b47404645505a736250556d564546648865"
    "6d777b8182814e608d978c7d96737e817cffc0000b080008000801011100ffc40014000100000000000000000000000000000005ffc4001d1000010207000000000000000000"
    "00000001030400021112224142ffda0008010100003f005d933be8aaa31e653b8fffd9")


def picture(content):
    """A small picture that a browser can show, in a gray of its own. Those of the family hold a camera's details."""
    shade = int(content.split()[1]) * 7 % 40
    row = lambda tag, kind, count, value: struct.pack("<HHII", tag, kind, count, value)  # noqa: E731
    tiff = b"II*\0" + struct.pack("<IH", 8, 2) + row(0x10F, 2, 7, 38) + row(0x110, 2, 9, 45) + bytes(4) + b"Pretend\0"[:7] + b"Camera 1\0"
    exif = b"Exif\0\0" + tiff
    details = b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif if content.startswith("camera") else b""
    note = ("%s invented" % content).encode()
    return b"\xff\xd8" + details + b"\xff\xfe" + struct.pack(">H", len(note) + 2) + note + GRAY[:23] + bytes([1 + shade]) + GRAY[24:]


def published(path):
    """Is this file on the invented list? Like a real list it leaves things out: one program, the shop's packages, and one system file in 25."""
    name = path.rpartition("/")[2]
    if path.startswith("Windows/"):
        return int(name[3:6]) % 25 != 0
    return path.startswith("Program Files/") and "Glaze Mixer" not in path and "/Exports/" not in path or "/Old disc/" in path


def make_list(folder, path):
    """The invented list of published files, in the format of the real one."""
    from organize_me import known
    found = {hashlib.sha1((Path(folder) / desk / name).read_bytes()).hexdigest().upper() for desk, name, size, _, _, _ in listing() if size < 2 * MB and published(name)}
    known.write_list(path, sorted(found))


ANSWERS = ({"root": 0, "folder": "Users/family/Movies", "answer": "theirs", "reason": "A folder of films with names of published ones."},
           {"root": 1, "folder": "Users/family/Pictures/From the web", "answer": "theirs", "reason": "Pictures saved from the web, by the folder's name."},
           {"root": 2, "folder": "Users/family/Projects/Boat plans", "answer": "theirs", "reason": "A published set of plans."},
           {"root": 1, "folder": "Users/family/Pictures/Postcards", "answer": "collected", "reason": "Postcards that somebody saved from the web over the years."},
           {"root": 3, "folder": "Users/family/Pictures/Postcards", "answer": "collected", "reason": "Postcards that somebody saved from the web over the years."})


def make(folder):
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit("%s is not empty, so nothing was written." % folder)
    for desk, name, size, day, content, _ in listing():
        path = folder / desk / name
        path.parent.mkdir(parents=True, exist_ok=True)
        mark = ("%s invented " % content).encode()
        with open(path, "wb") as f:
            sparse(f)
            if content.startswith(("picture ", "camera ")):
                mark = picture(content)
            f.write(mark[:size])
            if size > 2 * len(mark):
                f.seek(size - len(mark))
                f.write(mark)
            f.truncate(size)
        os.utime(path, (day, day))
    order = sorted(DESKS)       # the order in which a shell gives them, which numbers them
    lines = [json.dumps(dict(a, root=order.index(DESKS[a["root"]]) + 1)) for a in ANSWERS]
    Path(str(folder).rstrip("/") + "-answers.jsonl").write_text("\n".join(lines) + "\n", "utf-8")


def truth():
    return {(desk, path): answer for desk, path, _, _, _, answer in listing()}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    make(sys.argv[1])
    make_list(sys.argv[1], sys.argv[1].rstrip("/") + "-published.bloom")
    print("Written to", sys.argv[1])
