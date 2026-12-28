"""The day a photo was taken, from inside the file, against the days that copying gave it. All photos and names are invented."""
import datetime
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import contents as invented  # noqa: E402
from organize_me import contents, inventory, names, reader, taken, work  # noqa: E402
from organize_me.facets import facts, labels, words  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402
from test_reader import run, snapshot  # noqa: E402

JUNE = datetime.datetime(2011, 6, 24, 22, 30)
COPIED = datetime.datetime(2012, 3, 4, 12, 0, tzinfo=datetime.timezone.utc).timestamp()


class Photos(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.top, self.work = Path(place.name) / "drive", Path(place.name) / "work"

    def add(self, path, made=None, copied=COPIED, camera=("Canon", "PowerShot A620")):
        path = self.top / path
        path.parent.mkdir(parents=True, exist_ok=True)
        if made:
            invented.jpg(path, made, (57.4, -6.2), camera)
        else:
            path.write_bytes(b"\xff\xd8\xff\xe0" + path.name.encode() * 9)
        with open(path, "ab") as file:
            file.write(str(path).encode())             # no two are copies
        os.utime(path, (copied, copied))

    def list(self):
        self.assertEqual(run("run", self.top, "--work", self.work, "--pause", "none", "--timezone", "America/New_York")[0], 0)
        db = inventory.connect(self.work)
        self.id = {r["path"]: r["id"] for r in db.execute("SELECT id, path FROM inventory")}
        db.close()

    def dates(self):
        """{path: (the date in the suggested name, the description)}"""
        labelled = labels.label_inventory(self.work, Facets({"facets": []}))
        given, known = names.suggest(labelled)["date"], facts.load(self.work)
        by_id = dict(zip(labelled.ids, given))
        return {path: ((by_id[id] or "").partition(" ")[0], known.get(id, {}).get("description", [""])[0]) for path, id in self.id.items()}

    def test_the_camera_wins_over_the_copy(self):
        for n in range(3):
            self.add("camera/20120304 %03d.jpg" % (n + 1), JUNE + datetime.timedelta(minutes=9 - n))
            self.add("plain/20120304 %03d.jpg" % (n + 1))                 # nothing inside, and the name has the day of the import
            self.add("2012-02-27 Lake/IMG_%04d.JPG" % (n + 1), JUNE)
        before = snapshot(self.top)
        self.list()
        run("describe", "--work", self.work)
        run("share", "--work", self.work)
        self.assertEqual(self.dates()["camera/20120304 001.jpg"][1], "", "the day of an import makes no series")
        code, out = run("taken", "--work", self.work)
        self.assertEqual(code, 0, out)
        self.assertIn("9 photos were opened", out)
        self.assertIn("6 hold the day", out)
        self.assertIn("0 photos are still", out)
        found = self.dates()
        self.assertEqual(found["camera/20120304 001.jpg"], ("2011-06-24", "Photo 3 of 3 dated 24 June 2011."), "in the order they were taken")
        self.assertEqual(found["2012-02-27 Lake/IMG_0001.JPG"][0], "2011-06-24")
        self.assertEqual(found["plain/20120304 001.jpg"][1], "", "no day, so no series")
        self.assertNotIn("2012-03-04", found["plain/20120304 001.jpg"][0])
        self.assertIn("0 photos were opened", run("taken", "--work", self.work)[1])
        self.assertEqual(snapshot(self.top), before)

    def test_it_stops_and_goes_on(self):
        for n in range(5):
            self.add("a/IMG_%04d.JPG" % n, JUNE)
        self.list()
        self.assertIn("3 photos are still", run("taken", "--count", "2", "--work", self.work)[1])
        real, seen = taken.in_photo, []

        def slow(path, size):
            seen.append(path)
            if len(seen) == 2:
                (Path(self.work) / "stop.txt").write_text("now", "utf-8")
                self.job._next = 0
            return real(path, size)
        enter = work.Job.__enter__

        def remember(job):
            self.job = job
            return enter(job)
        with mock.patch.object(taken, "in_photo", slow), mock.patch.object(work.Job, "__enter__", remember):
            code, out = run("taken", "--work", self.work)
        self.assertEqual((code, len(seen)), (3, 2), out)
        self.assertIn("1 photos were opened", run("taken", "--work", self.work)[1])

    def test_a_copy_has_the_day_too_and_a_correction_stands(self):
        self.add("a/IMG_0001.JPG", JUNE)
        self.add("b/x.txt")
        with open(self.top / "a/IMG_0001.JPG", "ab") as file:
            file.write(bytes(range(256)) * 400)
        (self.top / "c").mkdir()
        (self.top / "c/IMG_0001.JPG").write_bytes((self.top / "a/IMG_0001.JPG").read_bytes())
        self.list()
        self.assertIn("1 photos were opened", run("taken", "--work", self.work)[1])
        other = self.work.parent / "other"
        (self.work.parent / "more").mkdir()
        (self.work.parent / "more/note.txt").write_text("x")
        run("run", self.work.parent / "more", "--work", other, "--pause", "none")
        run("pack", "--work", self.work)
        self.assertEqual(run("join", next(self.work.glob("list-of-*.zip")), "--work", other)[0], 0)
        db = inventory.connect(other)
        self.assertEqual(set(taken.Taken(db).days.values()), {(2011, 6, 24)}, "a list takes the days along")
        db.close()
        db = inventory.connect(self.work, write=True)
        self.assertEqual(set(taken.Taken(db).days), {self.id["a/IMG_0001.JPG"], self.id["c/IMG_0001.JPG"]})
        taken.overrule(db, self.id["c/IMG_0001.JPG"])
        self.assertEqual(taken.Taken(db).days, {})
        db.close()

    def test_new_year_among_other_photos(self):
        self.add("party/IMG_0001.JPG", datetime.datetime(2009, 12, 31, 23, 50))
        self.add("party/IMG_0002.JPG", datetime.datetime(2010, 1, 1, 0, 10))
        self.add("unset/IMG_0002.JPG", datetime.datetime(2010, 1, 1, 0, 10))
        self.list()
        run("taken", "--work", self.work)
        db = inventory.connect(self.work)
        self.assertEqual(set(taken.Taken(db).days), {self.id["party/IMG_0001.JPG"], self.id["party/IMG_0002.JPG"]})
        db.close()

    def test_a_copy_still_borrows_what_was_read(self):
        self.add("a/IMG_0001.JPG", JUNE)
        with open(self.top / "a/IMG_0001.JPG", "ab") as file:
            file.write(bytes(range(256)) * 400)
        (self.top / "c").mkdir()
        (self.top / "c/IMG_0001.JPG").write_bytes((self.top / "a/IMG_0001.JPG").read_bytes())
        self.list()
        run("taken", "--work", self.work)
        db = reader.connect(self.work)
        db.execute("CREATE TABLE IF NOT EXISTS known (file_id INTEGER PRIMARY KEY, facts TEXT)")
        db.execute("INSERT OR REPLACE INTO known VALUES (?, ?)", (self.id["a/IMG_0001.JPG"], '{"title": ["A pier in fog", 1, "seen"]}'))
        db.commit()
        db.close()
        for facts_ in labels.label_inventory(self.work, Facets({"facets": []})).facts:
            self.assertEqual((facts_["title"][0], facts_["date"][0]), ("A pier in fog", "%s" % JUNE.date()))

    def test_a_scanner_and_damage_give_nothing(self):
        self.add("s.jpg", JUNE, camera=("EPSON", "Perfection V500"))
        self.add("n.jpg", JUNE, camera=("", ""))              # a website's export: a day, and no camera
        self.add("w.jpg", JUNE, camera=("Moss Garden Web", ""))             # or its own name as the maker
        self.add("ok.jpg", JUNE)
        path = self.top / "ok.jpg"
        self.assertEqual(taken.in_photo(path, path.stat().st_size), ("2011-06-24 22:30:00", True))
        data = path.read_bytes()
        for name in ("s.jpg", "n.jpg", "w.jpg"):
            self.assertEqual(taken.in_photo(self.top / name, (self.top / name).stat().st_size), ("", False))
        for cut in range(0, len(data), 7):               # wherever it breaks off
            path.write_bytes(data[:cut] or b"x")
            taken.in_photo(path, path.stat().st_size)
        path.write_bytes(data.replace(b"2011:06:24", b"0000:00:00"))
        self.assertEqual(taken.in_photo(path, path.stat().st_size), ("", True))
        path.write_bytes(b"\0\0\0\x18ftypheic infeExif\0\0\0\0" + data[6:])          # HEIC names the part before it comes
        self.assertEqual(taken.in_photo(path, path.stat().st_size), ("2011-06-24 22:30:00", True))

    def test_a_list_from_before_the_camera_was_noted(self):
        self.add("export/4411.jpg", JUNE, camera=("", ""))
        self.add("lake/4412.jpg", JUNE)
        self.list()
        run("taken", "--work", self.work)
        db = inventory.connect(self.work, write=True)
        db.execute("DROP TABLE taken")
        db.execute("CREATE TABLE taken (file_id INTEGER PRIMARY KEY REFERENCES files(id), made TEXT, failed TEXT)")
        db.executemany("INSERT INTO taken VALUES (?, '2011-06-24 22:30:00', NULL)", [(i,) for i in self.id.values()])
        db.commit()
        db.close()
        self.assertIn("2 photos were opened", run("taken", "--work", self.work)[1])
        self.assertIn("0 photos were opened", run("taken", "--work", self.work)[1])
        db = inventory.connect(self.work)
        self.assertEqual(set(taken.Taken(db).days), {self.id["lake/4412.jpg"]})
        self.assertEqual(taken.with_camera(db), {self.id["lake/4412.jpg"]})
        db.close()

    def test_a_list_from_when_a_maker_was_enough(self):
        self.add("export/4411.jpg", JUNE, camera=("Moss Garden Web", ""))
        self.add("lake/4412.jpg", JUNE)
        self.list()
        run("taken", "--work", self.work)
        db = inventory.connect(self.work, write=True)
        db.execute("UPDATE taken SET made = '2011-06-24 22:30:00', camera = 1")
        db.commit()
        self.assertIn(" 0 hold the day", taken.state(db)[0])
        self.assertEqual((taken.Taken(db).days, taken.with_camera(db)), ({}, set()), "they count again once the model was looked for")
        db.close()
        self.assertIn("2 photos were opened", run("taken", "--work", self.work)[1])
        self.assertIn("0 photos were opened", run("taken", "--work", self.work)[1])
        db = inventory.connect(self.work)
        self.assertEqual(set(taken.Taken(db).days), {self.id["lake/4412.jpg"]})
        db.close()

    def test_only_the_start_is_read(self):
        self.add("big.jpg", JUNE)
        with open(self.top / "big.jpg", "ab") as file:
            file.write(bytes(3_000_000))
        read = []
        real = contents.Limited.read
        with mock.patch.object(contents.Limited, "read", lambda self, count=-1: read.append(count) or real(self, count)):
            taken.in_photo(self.top / "big.jpg", (self.top / "big.jpg").stat().st_size)
        self.assertEqual(read, [taken.START])


class Believable(unittest.TestCase):
    def ok(self, day, named=None, imported=False, foldered=None, modified=datetime.date(2010, 8, 16)):
        return taken.believable(day, [(named, imported, foldered, modified)], 2026)

    def test_clocks(self):
        self.assertTrue(self.ok((2010, 6, 24)))
        self.assertTrue(self.ok((2010, 6, 24), (2010, 8, 16), True, (2010, 8, 10)))
        self.assertFalse(self.ok((1980, 6, 24)), "before digital cameras")
        self.assertFalse(self.ok((2005, 1, 1)), "where clocks start")
        self.assertFalse(self.ok((2005, 1, 4), foldered=(2009, 7, 0)), "a clock that ran on from there")
        self.assertTrue(self.ok((2005, 1, 4)))
        self.assertFalse(self.ok((2010, 8, 18)), "later than the file")
        self.assertTrue(self.ok((2010, 8, 17)), "a camera on a journey")
        self.assertTrue(self.ok((2010, 8, 18), modified=datetime.date(1980, 1, 1)), "the file's date says nothing")
        self.assertFalse(self.ok((2031, 5, 5), modified=None))

    def test_new_years_day(self):
        self.assertFalse(self.ok((2009, 1, 1)))
        self.assertTrue(self.ok((2009, 1, 1), modified=datetime.date(2009, 1, 1)))
        self.assertTrue(taken.believable((2009, 1, 1), [(None, False, None, datetime.date(2010, 8, 16))], 2026, {taken.day_number(2008, 12, 31)}))
        self.assertFalse(taken.believable((2005, 1, 1), [(None, False, None, datetime.date(2005, 1, 1))], 2026, {taken.day_number(2009, 7, 4)}), "all other photos of the folder are from years later")
        self.assertFalse(self.ok((2005, 1, 1), foldered=(2009, 7, 0), modified=datetime.date(2005, 1, 1)), "the folder says that the clock was never set")

    def test_photos_of_old_prints(self):
        self.assertFalse(self.ok((2010, 6, 24), foldered=(1962, 0, 0)))
        self.assertFalse(self.ok((2010, 6, 24), named=(1998, 7, 0)))
        self.assertTrue(self.ok((2010, 6, 24), foldered=(2009, 7, 0)), "a folder of digital years does not win")

    def test_the_name_of_an_import(self):
        noon = lambda *day: datetime.datetime(*day, 12, tzinfo=datetime.timezone.utc).timestamp()  # noqa: E731
        self.assertEqual(words.made_on("20120304 007.jpg", None, noon(2012, 3, 4), 2026), (2012, 3, 0))
        self.assertEqual(words.made_on("20120304 007 (2).jpg", None, noon(2013, 1, 5), 2026), (2012, 3, 0))
        self.assertEqual(words.made_on("20120304 007.jpg", None, noon(2012, 2, 3), 2026), (2012, 2, 3), "the file is older than the import")
        self.assertEqual(words.made_on("20120304_101900.jpg", None, noon(2013, 1, 5), 2026), (2012, 3, 4), "a phone's name has the day itself")


if __name__ == "__main__":
    unittest.main()
