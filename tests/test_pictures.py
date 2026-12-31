"""Looking at pictures: small versions, sheets, and what is learned from them. No picture program is needed here."""
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]
import tidy  # noqa: E402,F401
from organize_me import inventory, pictures  # noqa: E402
from organize_me.facets import facts, labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402
from test_facets import row  # noqa: E402
from test_reader import run, snapshot  # noqa: E402

RED, BLUE, GREEN = b"\xff\0\0", b"\0\0\xff", b"\0\xff\0"


def bmp(rows, bits=24, down=False):
    """A BMP file of rows of RGB pixels."""
    width, lines = len(rows[0]) // 3, []
    for r in rows if down else rows[::-1]:
        pixels = [r[i:i + 3] for i in range(0, len(r), 3)]
        line = b"".join(p[::-1] + b"\0" * (bits // 8 - 3) for p in pixels)
        lines.append(line + bytes(-len(line) % 4))
    data = b"".join(lines)
    return b"BM" + struct.pack("<IHHI", 54 + len(data), 0, 0, 54) + struct.pack("<IiiHHIIiiII", 40, width, -len(rows) if down else len(rows), 1, bits, 0, len(data), 0, 0, 0, 0) + data


def pixels(png):
    """(width, rows) of one of our own PNG files."""
    width, height = struct.unpack_from(">II", png, 16)
    at = png.index(b"IDAT")
    raw = zlib.decompress(png[at + 4:at + 4 + struct.unpack_from(">I", png, at - 4)[0]])
    return width, [raw[y * (width * 3 + 1) + 1:(y + 1) * (width * 3 + 1)] for y in range(height)]


class Small(unittest.TestCase):
    ROWS = [RED + BLUE + GREEN, GREEN + RED + RED]

    def test_bitmaps(self):
        for bits, down in ((24, False), (24, True), (32, False)):
            self.assertEqual(pictures.bitmap(bmp(self.ROWS, bits, down)), (3, 2, self.ROWS))
        for bad in (b"", b"BM" + bytes(60), bmp(self.ROWS)[:-4]):
            with self.assertRaises(ValueError):
                pictures.bitmap(bad)

    def test_a_picture_on_its_side_is_turned_once(self):
        self.assertEqual(pictures.upright((3, 2, self.ROWS), 6), (2, 3, [GREEN + RED, RED + BLUE, RED + GREEN]))
        self.assertEqual(pictures.upright((3, 2, self.ROWS), 8), (2, 3, [GREEN + RED, BLUE + RED, RED + GREEN]))
        self.assertEqual(pictures.upright((3, 2, self.ROWS), 1)[0], 3)
        self.assertEqual(pictures.upright((2, 3, []), 6), (2, 3, []))

    def test_a_blank_picture_is_not_shown(self):
        with self.assertRaisesRegex(ValueError, "blank"):
            pictures._seen((3, 2, [bytes([250]) * 9] * 2))
        self.assertTrue(pictures._seen((3, 2, self.ROWS)))

    def test_a_sheet_keeps_each_picture_in_its_place(self):
        one = lambda color: (10, 10, [color * 10] * 10)  # noqa: E731
        width, rows = pixels(pictures.sheet([one(RED)] * 5 + [one(BLUE)]))
        cell, high = pictures.SIDE + pictures.GAP, pictures.SIDE + pictures.GAP + pictures.HEAD
        self.assertEqual((width, len(rows)), (cell * 4, high * 2))
        x, y = cell + pictures.GAP // 2 + 2, high + pictures.HEAD + 2
        self.assertEqual(rows[y][x * 3:x * 3 + 3], BLUE)
        self.assertEqual(rows[y - high][x * 3:x * 3 + 3], RED)

    def test_nothing_writes_into_the_picture(self):
        command, _, _ = pictures._sips("/drive/a/b.jpg", "/work/small.bmp")
        self.assertEqual(command[command.index("--out") + 1], "/work/small.bmp")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.bmp"
            path.write_bytes(bmp(self.ROWS))

            def meddles(*_):
                path.write_bytes(b"changed")
                return 3, 2, self.ROWS
            with mock.patch.object(pictures.sys, "platform", "linux"), mock.patch.object(pictures, "_pillow", meddles):
                with self.assertRaises(RuntimeError):
                    pictures.small(path, path.stat().st_size, "bmp", folder)


    def test_a_damaged_photo_shows_what_its_camera_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.jpg"
            path.write_bytes(b"\xff\xd8\xff\xe1 broken" + b"\xff\xd8\xff" + b"s" * 2000 + b"\xff\xd9 and more")
            asked = []

            def shows(given, *_):
                asked.append(Path(given).read_bytes())
                if given == path:
                    raise ValueError("Broken")
                return 3, 2, self.ROWS
            with mock.patch.object(pictures, "_shown", shows):
                self.assertEqual(pictures.small(path, path.stat().st_size, "jpg", folder)[:2], (3, 2))
            self.assertEqual(asked[1], b"\xff\xd8\xff" + b"s" * 2000 + b"\xff\xd9")
            self.assertEqual([p.name for p in Path(folder).iterdir()], ["a.jpg"])

    def test_the_first_page_of_a_scan(self):
        scan = b"\xff\xd8\xff" + b"s" * 2000
        with tempfile.TemporaryDirectory() as folder:
            path, given = Path(folder) / "a.pdf", []
            one = b"%%PDF-1.4\n1 0 obj<</Type/Page>>endobj\n%s2 0 obj<</Subtype/Image/Width 1700/Height 2200/Filter/DCTDecode>>stream\n" + scan + b"\nendstream endobj"
            path.write_bytes(one % b"")

            def shows(inside, *_):
                given.append(Path(inside).read_bytes())
                return 3, 2, self.ROWS
            with mock.patch.object(pictures, "_shown", shows), mock.patch.object(pictures.shutil, "which", lambda _: None), mock.patch.object(pictures.sys, "platform", "linux"):
                self.assertEqual(pixels(pictures.page(path, path.stat().st_size, folder))[0], 3)
                self.assertEqual(given, [scan + b"\n"])
                path.write_bytes(one % b"3 0 obj<</Subtype/Image>>endobj\n")
                with self.assertRaises(ValueError):
                    pictures.page(path, path.stat().st_size, folder)
        self.assertEqual(pictures.pixmap(b"P6\n3 2\n255\n" + b"".join(self.ROWS)), (3, 2, self.ROWS))


class Pass(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top, self.work = Path(folder.name) / "drive", Path(folder.name) / "work"
        for n in range(60):
            path = self.top / ("flat" if n < 40 else "fridge") / ("%05d.bmp" % (n * 7))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(bmp([bytes([n, 0, 0]) * 3] * 2))
        self.assertEqual(run("run", self.top, "--work", self.work, "--pause", "none")[0], 0)
        db = inventory.connect(self.work, write=True)
        db.execute("UPDATE sorted SET answer = 'theirs', confidence = 0.8 WHERE file_id IN (SELECT f.id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.name = 'flat')")
        db.commit()
        db.close()
        self.before = snapshot(self.top)
        shown = lambda path, *_: pictures.bitmap(Path(path).read_bytes())  # noqa: E731
        patch = mock.patch.object(pictures, "small", shown)
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self):
        self.assertEqual(snapshot(self.top), self.before)

    def look(self, *more):
        code, said = run("pictures", "--work", self.work, *more)
        self.assertEqual(code, 0, said)
        text = (self.work / "to-see.txt").read_text("utf-8")
        return [json.loads(line) for line in text.partition("Items:\n")[2].splitlines()], said

    def tell(self, items):
        said = [{"id": i["id"], "home": "elsewhere", "type": "web graphic", "title": "Banner"} if i["path"].startswith("flat") else
                {"id": i["id"], "home": "here", "type": "drawing", "title": "A house", "person": "Wren", "project": "Fridge"} for i in items]
        (self.work / "seen.jsonl").write_text("\n".join(map(json.dumps, said)), "utf-8")
        return self.look(self.work / "seen.jsonl")[1]

    def test_from_the_sheets_to_the_maps(self):
        items, said = self.look("--count", "20", "--worth", "0")
        self.assertIn("20 pictures on 2 sheets", said)
        self.assertEqual([(i["sheet"], i["number"]) for i in items[15:17]], [(1, 16), (2, 1)])
        self.assertEqual(len(list((self.work / "pictures").glob("*.png"))), 2)
        said = self.tell(items)
        self.assertIn("Took in 20 pictures", said)
        self.assertIn("picture %d is not waiting" % items[0]["id"], self.tell(items), "nothing is learned twice")
        self.assertEqual(list((self.work / "pictures").iterdir()), [], "sheets are not kept")
        known = facts.load(self.work)
        seen = {i["id"] for i in items}
        self.assertTrue(any(v.get("project", [0, 0, 0])[2] == "shared" for k, v in known.items() if k not in seen))
        for k, v in known.items():
            self.assertEqual("home" in v, k in seen)
        self.assertFalse(seen & {i["id"] for i in self.look("--count", "60", "--worth", "0")[0]})

    def test_pictures_of_one_folder(self):
        items, _ = self.look("--count", "60", "--worth", "0", "--inside", "fridge")
        self.assertEqual((len(items), {i["path"].partition("/")[0] for i in items}), (20, {"fridge"}))
        self.tell(items[:12])
        said = run("gates", "--inside", "fridge", "--work", self.work)[1]
        self.assertIn("  12 were looked into", said)
        self.assertIn("  8 know only", said)

    def test_the_gate_stops_it(self):
        total = 0
        while True:
            items, said = self.look()
            if not items:
                break
            total += len(items)
            self.tell(items)
        self.assertIn("The gate is reached", said)
        self.assertLess(total, 40)
        self.assertIn("Gate 7", run("gates", "--work", self.work)[1])

    def test_what_cannot_be_shown(self):
        def broken(path, *_):
            raise ValueError("Broken")
        with mock.patch.object(pictures, "small", broken):
            self.assertEqual(self.look("--worth", "0")[0], [])
        self.assertIn("could not be shown will be tried again", self.look("--retry", "--worth", "0")[1])
        run("allow", "flat", "--who", "nobody", "--work", self.work)
        self.assertEqual({i["path"].split("/")[0] for i in self.look("--count", "60", "--worth", "0")[0]}, {"fridge"})

    def test_a_mixed_folder_gets_no_single_answer(self):
        db = inventory.connect(self.work, write=True)
        db.execute("UPDATE sorted SET answer = 'mine' WHERE file_id IN (SELECT f.id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.name = 'flat' AND f.name < '00140')")
        db.commit()
        db.close()
        said = self.tell(self.look("--count", "60", "--worth", "0")[0])
        flat = next(line for line in said.splitlines() if line.startswith("  flat"))
        self.assertIn("It is mixed, so no single answer fits it. The sorter has 20 mine, 20 theirs. 20 seen differ from it: files ", flat)
        answer = {"folder": "flat", "answer": "theirs", "reason": "Banners"}
        path = self.work / "answers.jsonl"
        path.write_text(json.dumps(answer), "utf-8")
        code, said = run("answer", path, "--work", self.work)
        self.assertEqual(code, 1)
        self.assertIn("Line 1 gives one answer for a mixed folder", said)
        path.write_text(json.dumps(dict(answer, names="001*.bmp")), "utf-8")
        self.assertEqual(run("answer", path, "--work", self.work)[0], 0)

    def test_pictures_drawn_at_random_check_what_was_shared(self):
        self.tell(self.look("--count", "20", "--worth", "0")[0])
        items, _ = self.look("--count", "0", "--check", "5")
        self.assertEqual(len(items), 5)
        self.assertTrue(all(i["path"].startswith("fridge") for i in items), "only the drawings were told something")
        self.tell(items)
        self.assertIn("Check of shared facts in pictures drawn at random: 10 right, 0 different", run("gates", "--work", self.work)[1])

    def test_a_small_picture_is_weaker_proof_than_a_text(self):
        rows = [dict(row(n, "a", "x%d.jpg" % n, kind="photo"), answer=answer) for n, answer in enumerate(("mine", "unsure", "theirs"), 1)]
        for home, whose in (("elsewhere", [0, 2, 2]), ("here", [0, 0, 0])):
            rules = Facets({"facets": []})
            known = {n: {"home": [home, 1.0, "seen"]} for n in (1, 2, 3)}
            self.assertEqual(list(facts.apply(labels.label(rows, rules, last_year=2026), known, rules).whose), whose)


if __name__ == "__main__":
    unittest.main()
