"""A title and a description for every file that is kept: by series, by code, by a small model, and by Claude where that isn't enough."""
import io
import contextlib
import json
import os
import sqlite3
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import contents as invented  # noqa: E402
import muddle  # noqa: E402
from organize_me import describe, grounds, inventory, names, pictures, reader, small  # noqa: E402
from organize_me.facets import facts, labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402
from test_pictures import bmp  # noqa: E402
from test_reader import run, snapshot  # noqa: E402

DAY = 1277200000


class ByCode(unittest.TestCase):
    def test_true_but_thin_is_no_description(self):
        said = lambda name, kind, text, **marks: describe.by_code(name, kind, name.rpartition(".")[2], marks, text)[0].get("description")  # noqa: E731
        self.assertIsNone(said("kiln notes old.eml", "email", "ok", **{"from": "Hugo", "to": "Nell, Osk, Ada"}))
        self.assertIsNone(said("kiln notes old.msg", "email", "From: Hugo\nTo: Nell; Osk\nok"))
        self.assertEqual(said("kiln notes old.txt", "document", "From: Hugo\nTo: Nell\nSubject: the kiln door\n\nThe new door arrives on Monday and fits."), "Document about the kiln door, from Hugo to Nell. The new door arrives on Monday and fits.")
        self.assertIsNone(said("kiln notes old.doc", "document", "Nell Harrow\n"))
        self.assertEqual(said("kiln money.csv", "sheet", "Date,Payee,Amount\n3 May,Osk,12.50\n4 May,Ada,8.00\n"), "A list of payments or prices with 2 rows. Its columns: Date, Payee, Amount.")
        self.assertEqual(said("kiln heat.csv", "sheet", "1,900\n2,950\n3,970\n"), "A table of numbers with 3 rows.")
        self.assertRegex(said("kiln money.csv", "sheet", ("Date,Payee,Amount\n" + "3 May,Osk,12.50\n" * 200)[:describe.contents.TEXT]), "with more than [0-9]+ rows")
        self.assertIsNone(said("kiln things.xls", "sheet", "Size\nColour\n", sheets="Sheet1"))
        self.assertEqual(said("kiln things.xls", "sheet", "Glazes tried in the old kiln\nColour\n", sheets="Sheet1"), "Spreadsheet. It begins: Glazes tried in the old kiln.")
        self.assertEqual(said("kiln things.xls", "sheet", "Glazes for the old kiln\nItem\nQuantity\n", sheets="Sheet1"), "A list of things and how many there are. It begins: Glazes for the old kiln.")

    def test_pages_that_differ_only_in_numbers(self):
        one = describe.without_numbers("Buoy 17 of the bay. Depth 40 m, seen 3 times in 2009.")
        two = describe.without_numbers("Buoy 21 of the bay. Depth 35 m, seen 3 times in 2009.")
        self.assertEqual(one[0], two[0])
        said = {"title": "Buoy 17 in the bay", "description": "Depth of 40 m, seen in 2009.", "type": "record"}
        self.assertEqual(describe.as_twin(said, (one[1], "a.html"), (two[1], "b.html")), {"title": "Buoy 21 in the bay", "description": "Depth of 35 m, seen in 2009.", "type": "record"})
        unsure = describe.as_twin(dict(said, description="Seen 57 times."), (one[1], "a.html"), (two[1], "b.html"))
        self.assertEqual(unsure["title"], "Buoy in the bay")
        self.assertIn("differ only in their numbers", unsure["description"])

    def test_a_mail_has_a_subject(self):
        facts, need = describe.by_code("m.eml", "email", "eml", {"subject": "RE: Fwd: the kiln repair", "from": "Hugo <h@example.org>", "to": "Nell"}, "The new door arrives on Monday and fits.")
        self.assertEqual(("title" in facts, need), (False, ""), "too short to be worth a reader")
        self.assertEqual(facts["description"], "Email about the kiln repair, from Hugo to Nell. The new door arrives on Monday and fits.")
        self.assertIn("from Hugo to Nell", facts["description"])
        self.assertNotIn("example.org", facts["description"])

    def test_code_gives_no_title(self):
        text = "Request for new shelves\nThe old ones bend, and the books on whales are on the floor since the last delivery came."
        for name, need in (("a.doc", "model"), ("shelves.doc", "model"), ("New shelves for the library.doc", ""), ("NewShelvesLibrary.doc", "")):
            facts, waits = describe.by_code(name, "document", "doc", {"title": "Request for new shelves"}, text)
            self.assertEqual(("title" in facts, waits), (False, need), name)

    def test_whose_archives(self):
        years = {"mail from": "2004 to 2009"}
        lists = [{"most common addresses": "%s, orla@example.net" % x} for x in ("tam@example.org", "bram@example.org", "ann@example.org")]
        self.assertEqual(describe.owner_of(lists), "orla@example.net")
        self.assertEqual(describe.owner_of(lists[:1]), "", "one archive can't tell the owner from a frequent sender")
        self.assertEqual(describe.owner_of([{"most common addresses": "orla@example.net, tam@example.org"}] * 4), "", "two that are always there")
        say = lambda name, marks, owner="": describe.by_code(name, "email", "pst", marks, "", owner)[0]  # noqa: E731
        self.assertEqual(say("archive.pst", years)["title"], "Mail archive from 2004 to 2009")
        self.assertEqual(say("archive.pst", {"mail from": "2004 to 2004"})["title"], "Mail archive of 2004")
        self.assertNotIn("title", say("Bee club.pst", years))
        self.assertEqual(say("x.pst", dict(years, **lists[0]), "orla@example.net")["description"], "Mail archive with mail from 2004 to 2009, probably that of orla.")
        self.assertNotIn("tam", say("x.pst", dict(years, **{"most common addresses": "tam@example.org"}), "orla@example.net")["description"])

    def test_field_codes_go(self):
        text = 'HYPERLINK "http://a.example.org/x" \\l "top" Where to buy a hive\nPAGE \\* MERGEFORMAT 3\nTOC \\o "1-3" \\h \\z \\u First steps with bees\nTIME AND DATE of the PAGE stay'
        said = describe.by_code("First steps with bees.doc", "document", "doc", {}, text)[0]["description"]
        self.assertEqual(said, "Document that begins: Where to buy a hive [...] First steps with bees; TIME AND DATE of the PAGE stay")
        said = describe.by_code("harbour on monday.pdf", "document", "pdf", {}, "The harbour of Westmouth was closed on Monday after the crane\nCall (555) 222-1111, Suite 4\nfell into the water.")[0]["description"]
        self.assertEqual(said, "Document that begins: The harbour of Westmouth was closed on Monday after the crane", "no sentence is made across a gap")

    def test_who_needs_a_model(self):
        text = "The hose is mended and plot seven is free from March. " * 3
        self.assertEqual(describe.by_code("scan01.txt", "document", "txt", {}, text)[1], "model")
        self.assertEqual(describe.by_code("Notes on the garden hose.txt", "document", "txt", {}, text)[1], "")
        self.assertEqual(describe.by_code("scan01.pdf", "document", "pdf", {}, "")[1], "nothing")
        self.assertEqual(describe.by_code("x1.dat", "data", "dat", {}, text)[1], "", "a sentence about data is worth little")

    def test_an_answer_must_stand_in_the_file(self):
        text = "Invoice 2015/026 to Hotel Farol Azul, 15 tall vases, EUR 941.00"
        self.assertTrue(grounds.grounded({"title": "Invoice to Hotel Farol Azul", "description": "Fifteen vases for EUR 941.00."}, text))
        self.assertFalse(grounds.grounded({"title": "Invoice to Cafe Pimentel", "description": "Total 1183 euros."}, text))


class Series(unittest.TestCase):
    def test_days_and_numbers(self):
        photos = [(n, 1, "IMG_%d.jpg" % (12 - n), "jpg", "photo", DAY + (n // 5) * 86400, "2010-06-%d" % (22 + n // 5), False) for n in range(10)]
        data = [(100 + n, 2, "rainfall %d.dat" % n, "dat", "data", DAY, "", True) for n in range(12)]
        found = describe.series(photos + data + [(200, 2, "notes1.txt", "txt", "document", DAY, "", True)])
        self.assertEqual(sorted(map(len, found.values())), [5, 5, 12])
        self.assertEqual(next(v for v in found.values() if len(v) == 12), list(range(100, 112)), "2 comes before 10")
        many = [(n, 1, "p%d.jpg" % n, "jpg", "photo", DAY + n * 60, "2010-06-22", False) for n in range(describe.MOST_A_DAY + 1)]
        self.assertEqual(describe.series(many), {}, "that many under one date were copied that day")
        self.assertEqual(len(describe.series([(*f[:7], True) for f in many])), 1, "but not if their names or a reading give the day")
        self.assertEqual(describe.series([(*f[:5], DAY + f[0], *f[6:]) for f in many[:60]]), {}, "a photo a second is a copy")
        spread = [(n, n // 100, *f[2:]) for n, f in enumerate(many * 4)]
        self.assertEqual(describe.series(spread), {}, "nor is one day shared by the whole drive")

    def test_what_a_camera_took(self):
        for name in ("IMG_1234.JPG", "DSCN0012.jpg", "SANY0012.JPG", "20140503_120011.jpg", "P1010023.JPG", "100_1234.jpg", "IMG_1234(1).jpg", "MOV00012.MPG"):
            self.assertTrue(describe.is_shot(name, name.rpartition(".")[2].lower(), "", True), name)
        for name in ("letter to the bank.jpg", "scan0003.jpg", "test.avi", "IMG_1.png", "Screenshot_2019-01-01.jpg", "skye001.jpg", "banner7.gif"):
            self.assertFalse(describe.is_shot(name, name.rpartition(".")[2].lower(), "", True), name)
        self.assertFalse(describe.is_shot("IMG_1234.JPG", "jpg", "screenshot", True))
        self.assertFalse(describe.is_shot("IMG_1234.JPG", "jpg"), "a photo names the model of its camera")
        self.assertTrue(describe.is_shot("MOV00012.MPG", "mpg"))
        for name in ("LAKE2004.jpg", "Me and Bo 0012.jpg", "TomAndAnn_0012.jpg"):
            self.assertFalse(describe.is_shot(name, "jpg", "", True), name)

    def test_numbered_files_need_a_name_of_their_own(self):
        def found(*shapes):
            return describe.series([(100 * k + n, 2, shape % n, "dat", "data", DAY, "", True) for k, shape in enumerate(shapes) for n in range(6)])
        self.assertEqual(len(found("kiln temps %d.dat", "pond depth %d.dat")), 2)
        self.assertEqual(found("kiln temps %d.dat", "kiln temps (%d) 7.dat"), {}, "two would have one name")
        self.assertEqual(found("moss-copy-2019.03.04-10.11.%02d.log", "tide 2011-06-0%d.dat", "loom_12-05-0%d.dat"), {}, "a date or time says more")
        parts = describe.series([(n, 2, "part-%05d.tsv.gz" % n, "gz", "archive", DAY, "", True) for n in range(6)])
        self.assertEqual(len(parts), 1)
        self.assertEqual(describe.in_series(next(iter(parts)), 1, 6, "archive", {}, {}, "a/tides", "part-00000.tsv.gz"), {"description": "One of 6 numbered parts of a packed table in the folder tides."})
        self.assertEqual(found("abc%d.dat", "%d.dat", "file%d.dat"), {})

    def test_a_folder_can_name_what_has_only_numbers(self):
        def found(folder, name="track %02d.mp3", kind="audio", more=(), software=()):
            files = [(n, 2, name % n, name[-3:], kind, DAY, "", False) for n in range(1, 8)] + [(50 + k, 2, m, "mp3", kind, DAY, "", False) for k, m in enumerate(more)]
            got = describe.series(files, software, {2: folder})
            return {k: describe.in_series(k, 1, 7, kind, {}, {}, folder, name % 3) for k in got}
        self.assertEqual(found("music/Songs from the mill"), {"2 #track #.mp#": {"title": "Songs from the mill 03", "description": "Recording, one of 7 like it in the folder Songs from the mill."}})
        self.assertEqual(found("Songs from the mill", "%02d track %%02d.mp3" % 4), {}, "two numbers that differ")
        self.assertEqual(len(found("Plans of the boathouse", "scan%04d.tif".replace("04", "03"), "photo")), 1)
        for folder in ("Music", "Downloads", "assets", "disc 2", "x/2009-07-05", "%2Fusers%2Fmill"):
            self.assertEqual(found(folder), {}, folder)
        self.assertEqual(found("Songs from the mill", more=("Waltz for Ida.mp3", "Rain on the slates.mp3")), {}, "a mixed folder")
        self.assertEqual(found("Songs from the mill", software={2}), {}, "a program's own files")
        self.assertEqual(found("Kiln readings", "%d.dat", "data"), {}, "data keep their names")
        self.assertEqual(found("Trip to Skye", "IMG_%03d.jpg", "photo"), {}, "a camera's photos go by their day")

    def test_numbers_twice_and_dates_of_drawings(self):
        titles = lambda folder, names, kind: [describe.in_series(k, 1, 6, kind, {}, {}, folder, names[2])["title"] for k in describe.series(  # noqa: E731
            [(n, 2, name, name.rpartition(".")[2], kind, DAY, "", False) for n, name in enumerate(names)], (), {2: folder})]
        self.assertEqual(titles("Songs from the mill", ["%02d Track %d.mp3" % (n, n) for n in range(1, 7)], "audio"), ["Songs from the mill 03"])
        self.assertEqual(titles("Songs from the mill", ["1-%02d Track %d.mp3" % (n, n) for n in range(1, 7)], "audio"), [], "of the first of several discs")
        self.assertEqual(titles("Plans of the boathouse", ["2011-05-%02d.xopp" % n for n in range(1, 7)], "other"), ["Plans of the boathouse 2011-05-03"])
        self.assertEqual(titles("Plans of the boathouse", ["Note 5-%d-2011 (2).jnt" % n for n in range(1, 7)], "other"), ["Plans of the boathouse 5-3-2011 (2)"])
        self.assertEqual(titles("Plans of the boathouse", ["2011-05-%02d.dat" % n for n in range(1, 7)], "data"), [])
        self.assertEqual(titles("Drawings", ["2011-05-%02d.xopp" % n for n in range(1, 7)], "other"), [], "that says no more than the kind")

    def test_begins_means_the_beginning(self):
        said = lambda text: describe.by_code("notes of the pond.txt", "document", "txt", {}, text)[0]["description"]  # noqa: E731
        self.assertTrue(said("Rushes and reeds around the northern pond\nmore").startswith("Document that begins: Rushes"))
        self.assertTrue(said("Page 1 of 7\nRushes and reeds around the northern pond\nmore").startswith("Document that contains: Rushes"))
        for page in ("Directory access is forbidden.", "Index of /moss/data", "Access to this page is denied by the server", "403 Forbidden\nYou may not see this folder of the moss club"):
            self.assertNotIn("description", describe.by_code("notes of the pond.html", "web", "html", {}, page)[0], page)
        self.assertTrue(describe.generated("dir_68267d1309a1af8e8297ef4c3efbcdba.html", "web"))
        self.assertTrue(describe.generated("a.html", "web", "moss\nsrc Directory Reference\nFiles"))
        self.assertFalse(describe.generated("a.html", "web", "A directory reference for the town library"))

    def test_the_place_in_it(self):
        said = describe.in_series("1 2010-06-22", 7, 42, "photo", {"event": ["Trip to Skye", 0.9, "shared"]}, {}, "camera", "IMG_7.jpg")
        self.assertEqual(said["title"], "Trip to Skye, 07 of 42")
        self.assertIn("Photo 7 of 42 dated 22 June 2010", said["description"])
        self.assertEqual(describe.in_series("1 #run#.dat", 7, 42, "data", {}, {}, "tests/0", "kiln temps 7.dat")["title"], "kiln temps 7")
        self.assertEqual(describe.in_series("1 #run#.dat", 7, 42, "data", {}, {}, "tests/0", "moss-backup-2019.03.04-10.11.12.log"), {})
        for name, folder in (("abc7.dat", "tests/0"), ("run7.dat", "src/data")):
            self.assertEqual(describe.in_series("1 #x#.dat", 7, 42, "data", {}, {}, folder, name), {}, "so little is worse than the file's name")
        self.assertEqual(describe.in_series("1 ##.dat", 7, 42, "data", {}, {}, "tests/0", "7.dat"), {}, "0 is no title")


class Muddle(unittest.TestCase):
    def test_titles_and_descriptions(self):
        with tempfile.TemporaryDirectory() as place:
            top, work = Path(place) / "drive", Path(place) / "work"
            right = muddle.make(top)
            self.assertEqual(run("run", top, "--work", work, "--pause", "none")[0], 0)
            code, out = run("describe", "--count", "1000", "--work", work)
            self.assertEqual(code, 0, out)
            db, read = inventory.connect(work), reader.connect(work)
            ids = {r["path"]: r["id"] for r in db.execute("SELECT id, path FROM inventory")}
            said = {r["file_id"]: r for r in read.execute("SELECT * FROM outlines")}
            wrong, given = [], 0
            for path, what in right.items():
                row = said.get(ids[path])
                found = json.loads(row["facts"]) if row else {}
                given += "title" in found
                if not muddle.judge(what, found.get("title"), bool(row) and row["need"] == "model"):
                    wrong.append((path, what, found, row and row["need"]))
                self.assertNotRegex(found.get("description", ""), r"HYPERLINK|MERGEFORMAT|[{}<>\\\\]")
            db.close()
            read.close()
            self.assertEqual(wrong, [])
            self.assertEqual(given, 1, "the mail archive without a name")


def name_cameras(folder):
    """The invented photos hold no details, so this says that those with a camera's name do."""
    assert run("taken", "--work", folder)[0] == 0
    db = inventory.connect(folder, write=True)
    db.execute("UPDATE taken SET camera = 2, made = '', failed = NULL WHERE file_id IN (SELECT id FROM files WHERE name LIKE '%IMG_%')")
    db.commit()
    db.close()


class Messy(unittest.TestCase):
    """An invented muddle, with one folder for each mistake that names from a series can make."""

    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        top, self.work = Path(place.name) / "drive", Path(place.name) / "work"

        def add(path, day, minutes=0):
            path = top / path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"BM" + str(path).encode() * 9)
            when = DAY + day * 86400 + minutes * 60
            os.utime(path, (when, when))
        for n in range(450):
            add("everything/%d.jpg" % (n * 37 + 100000), 0, n)           # one day for all, that of a copy
        for n in range(5):
            add("orchard/IMG_%04d.JPG" % (n + 7), 3, n)                  # a true series
        for name in ("deed of the orchard p1.jpg", "sketch of a birdhouse.jpg", "lens test.avi"):
            add("orchard/" + name, 3, 9)
        for name in ("Screenshot_4411.jpg", "tile_0031.png", "scan0007.jpg"):
            add("orchard/" + name, 3, 11)
        add("orchard/IMG_0099.JPG", 3, 12)
        for n in range(3):
            add("cellar/2013-04-0%d 100%d.jpg" % (n + 1, n), 0, n)       # the name says 2013, the file 2010
            add("attic 2008/IMG_%04d.jpg" % n, 0, n)                     # the folder is older than the file
            add("2010-06-10 Lake/IMG_%04d.JPG" % (n + 300), 2, n)        # two weeks after the folder's day
            add("2009-02-03 Snow/IMG_%04d.JPG" % (n + 400), 2, n)        # copied a year later
            add("hall/HP%04d.jpg" % (n + 60), 2, n)                      # an HP scanner
        for n in range(4):
            add("porch/IMG_%04d.JPG" % (n + 500), 3, 180 + n)            # DAY is 09:46 in UTC, so this is before 09:00 in New York
            path = top / ("porch/IMG_%04d.JPG" % (n + 500))
            when = 1277433000 + n * 60                                   # 22:30 on 24 June 2010 in New York, 02:30 on the 25th in UTC
            os.utime(path, (when, when))
        for n in range(6):
            add("hall/%%2Fusers%%2Fx9%%2Fcache/IMG_%d.dat" % n, 0, n)      # an app's own path, in codes
        for n in range(3):
            add("jetty/2009-07-05 IMG_100%d.jpg" % n, 0, n)                  # the name is older, and right
        for n in range(7):
            add("tides/part-%05d.tsv.gz" % n, 0, n)
        (top / "tides/part-00006.tsv.gz").write_bytes((top / "tides/part-00005.tsv.gz").read_bytes())
        self.assertEqual(run("run", top, "--work", self.work, "--pause", "none")[0], 0)
        db = inventory.connect(self.work)
        self.id = {r["path"]: r["id"] for r in db.execute("SELECT id, path FROM inventory")}
        db.close()
        name_cameras(self.work)
        self.assertEqual(run("describe", "--work", self.work)[0], 0)

    def facts(self, folder):
        self.assertEqual(run("share", "--work", self.work)[0], 0)
        known = facts.load(self.work)
        return {p.rpartition("/")[2]: {f: v[0] for f, v in known.get(i, {}).items()} for p, i in self.id.items() if p.startswith(folder + "/")}

    def test_a_heap_is_no_series(self):
        self.assertFalse(any("title" in f or "description" in f for f in self.facts("everything").values()))

    def test_copies_count_among_numbered_parts(self):
        found = self.facts("tides")
        self.assertEqual({f["description"] for f in found.values() if "description" in f}, {"One of 7 numbered parts of a packed table in the folder tides."})

    def test_a_name_that_tells_something_stays(self):
        found = self.facts("orchard")
        for name in ("deed of the orchard p1.jpg", "sketch of a birdhouse.jpg", "lens test.avi", "Screenshot_4411.jpg", "tile_0031.png", "scan0007.jpg"):
            self.assertNotIn("title", found[name], name)
        self.assertEqual(found["IMG_0099.JPG"]["title"], "Photo, 6 of 6")

    def test_a_known_type_wins(self):
        db = reader.connect(self.work)
        db.execute("INSERT INTO seen (file_id, facts, reader, at) VALUES (?, ?, 'x', 1)", (self.id["orchard/IMG_0099.JPG"], json.dumps({"type": "drawing"})))
        db.commit()
        db.close()
        found = self.facts("orchard")
        self.assertNotIn("title", found["IMG_0099.JPG"])
        self.assertEqual(found["IMG_0007.JPG"]["title"], "Photo, 1 of 5")

    def test_series_can_be_left_out(self):
        self.assertTrue(any("title" in f or "description" in f for f in self.facts("orchard").values()))
        code, out = run("describe", "--series-names", "no", "--work", self.work)
        self.assertEqual((code, "are turned off" in out), (0, True), out)
        self.assertFalse(any("title" in f or "description" in f for f in self.facts("orchard").values()), "taken back, and `share` remembers it")
        self.assertIn("Nothing is opened for that", run("describe", "--count", "5", "--work", self.work)[1])
        self.assertFalse(any("description" in f for f in self.facts("orchard").values()))
        run("describe", "--series-names", "yes", "--work", self.work)
        self.assertTrue(any("description" in f for f in self.facts("orchard").values()))

    def test_scanners_and_codes(self):
        found = self.facts("hall")
        self.assertFalse(any("title" in f for f in found.values()), found)
        self.assertEqual(found["IMG_1.dat"], {})
        self.assertEqual(names.telling("%2Fvar%2Fmobile%2Fkiln.dat"), "")
        self.assertEqual(names.telling("letter%20to%20the%20bank.doc"), "letter to the bank")
        for name, tells in (("PaintingOldBoats.doc", "Painting Old Boats"), ("McDonald.doc", "McDonald"), ("Shelves (20040312).doc", "Shelves"), ("Notes [2004-03-12] kiln.doc", "Notes kiln"),
                            ("Bee club (2) (2004-03-12).doc", "Bee club (2)"), ("DscN0012.jpg", "")):
            self.assertEqual(names.telling(name), tells)

    def test_an_evening_photo_keeps_its_day(self):
        self.assertEqual(run("describe", "--work", self.work, "--timezone", "America/New_York")[0], 0)
        found = self.facts("porch")
        self.assertEqual([f["description"] for f in found.values()], ["Photo %d of 4 dated 24 June 2010." % n for n in (1, 2, 3, 4)])
        labelled = labels.label_inventory(self.work, Facets({"facets": []}))
        given = dict(zip(labelled.names, names.suggest(labelled)["date"]))
        self.assertTrue(given["IMG_0502.JPG"].startswith("2010-06-24"), given["IMG_0502.JPG"])

    def test_a_folders_day_is_not_that_of_every_photo(self):
        found = self.facts("2010-06-10 Lake")
        self.assertEqual({f.get("description") for f in found.values()}, {"Photo %d of 3 dated 24 June 2010." % n for n in (1, 2, 3)})
        self.assertFalse(any("description" in f for f in self.facts("2009-02-03 Snow").values()))

    def test_name_and_description_have_one_date(self):
        self.assertFalse(any("description" in f for f in {**self.facts("cellar"), **self.facts("attic 2008")}.values()))
        found = self.facts("jetty")["2009-07-05 IMG_1001.jpg"]
        self.assertEqual(found["description"], "Photo 2 of 3 dated 5 July 2009.")
        self.assertEqual(run("maps", "--work", self.work)[0], 0)
        labelled = labels.label_inventory(self.work, Facets({"facets": []}))
        for system, given in names.suggest(labelled).items():
            for name, known in zip(given, labelled.facts):
                if name and known and " dated " in known.get("description", [""])[0] and system != "short":
                    self.assertIn(re.search(r"\d{4}", known["description"][0])[0], name)


class Repair(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.top, self.work = Path(place.name) / "drive", Path(place.name) / "work"
        self.top.mkdir()

    def do(self, *words):
        code, said = run(*words, "--work", self.work)
        self.assertEqual(code, 0, said)
        return said

    def test_dates_hidden_by_mistake_come_back(self):
        for n, made in enumerate(("D:20120304101112-07'00'", "D:20130506101112Z", "D:20140607101112+02'00'")):
            path = self.top / ("%d.pdf" % n)
            invented.pdf(path, "The loom was moved to the attic on a rainy day, and it took four of us to do it. " * 3, author=made)
            path.write_bytes(path.read_bytes().replace(b"/Author", b"/CreationDate"))
        (self.top / "7.txt").write_text("STEP = 2500 # of the loom\nKiln account 40417781236 is closed, and all of the clay was sold to a neighbour in the spring.\n", "utf-8")
        self.do("run", self.top, "--pause", "none", "--timezone", "UTC")
        before = snapshot(self.top)
        self.do("describe", "--count", "10")
        kept = self.work / "files.readings.sqlite"

        def look(change=None):
            with contextlib.closing(sqlite3.connect(kept)) as db:
                for sql, value in change or ():
                    db.execute(sql, value)
                db.commit()
                return {i: (json.loads(m), t) for i, m, t in db.execute("SELECT file_id, marks, text FROM outlines ORDER BY file_id")}
        found = look()
        with contextlib.closing(inventory.connect(self.work)) as db:
            first, other, last, code = (r[0] for r in db.execute("SELECT id FROM files ORDER BY name"))
        self.assertEqual([found[i][0]["made"] for i in (first, other, last)], ["D:20120304101112-07'00'", "2013-05-06", "D:20140607101112+02'00'"])
        self.assertTrue(found[code][1].startswith("STEP = 2500 # of the loom\nKiln account [number] is closed"), found[code])
        self.assertNotIn("mistake", self.do("describe", "--again"))
        self.assertEqual(look(), found, "a date is no account")
        shutil.copy(kept, self.work / "before.sqlite")
        put = "UPDATE outlines SET marks = json_set(marks, '$.made', ?) WHERE file_id = ?"
        harm = [(put, ("D:[number]-07'00'", first)), (put, ("D:[number]+02'00'", last)), ("UPDATE outlines SET text = replace(text, '2500 #', '[hidden]') WHERE file_id = ?", (code,))]
        look(harm)
        self.assertIn("2 files lost the date", self.do("describe", "--again"))
        said = self.do("describe", "--again", self.work / "before.sqlite")
        self.assertIn("by mistake, in 3 kept entries", said)
        self.assertNotIn("lost the date", said)
        self.assertEqual(look(), found)
        look(harm[:2])
        self.assertIn("Read the date inside 2 files", self.do("describe", "--dates"))
        self.assertEqual(look(), found)
        self.assertIn("Read the date inside 0 files", self.do("describe", "--dates"))
        self.assertEqual(snapshot(self.top), before)


class Pass(unittest.TestCase):
    """The whole way, over the invented files with contents, with a stand-in for each model."""

    @classmethod
    def setUpClass(cls):
        place = tempfile.TemporaryDirectory()
        cls.addClassCleanup(place.cleanup)
        cls.top = Path(place.name)
        del invented.TRUTH[:]
        invented.make(cls.top)
        for n in range(6):
            path = cls.top / "files/pier" / ("IMG_%04d.jpg" % n)
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(bmp([bytes([n * 9, 0, 0]) * 3] * 2))
            os.utime(path, (DAY, DAY))
        cls.before = snapshot(cls.top / "files")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)
        self.do("run", self.top / "files", "--pause", "none")
        name_cameras(self.work)

    def tearDown(self):
        self.assertEqual(snapshot(self.top / "files"), self.before)

    def do(self, *words):
        code, said = run(*words, "--work", self.work)
        self.assertEqual(code, 0, said)
        return said

    def sources(self):
        return [v["title"][2] for v in facts.load(self.work).values() if "title" in v]

    def test_kept_pages_are_judged_again(self):
        fresh = self.work / "files.readings.sqlite"
        self.do("share")
        before = fresh.read_bytes()
        self.do("describe", "--count", "1000")
        first = facts.load(self.work)
        (self.work / "older.sqlite").write_bytes(fresh.read_bytes())
        fresh.write_bytes(before)
        with mock.patch.object(describe.contents, "look_inside", side_effect=AssertionError("no file is opened")):
            said = self.do("describe", "--again", self.work / "older.sqlite")
            self.assertRegex(said, r"[1-9]\d+ of them came from the older file")
            self.assertEqual(facts.load(self.work), first)
            self.assertIn("  0 of them came", " " + self.do("describe", "--again").replace("again. 0", "again.  0"))
        self.assertEqual(run("describe", "--again", self.work / "none", "--work", self.work)[0], 1)

    def test_until_it_is_used_nothing_changes(self):
        self.do("share")
        self.assertEqual(facts.load(self.work), {})

    def test_from_code_to_the_small_model_to_claude(self):
        self.assertIn("306 files are the person's own", self.do("describe"))
        self.do("describe", "--count", "100")
        said = self.do("describe", "--count", "1000")
        self.assertIn("  0 wait for code", said)
        self.assertEqual(set(self.sources()), {"series"}, "a file without a telling name waits for a model")
        self.do("describe", "--pack", "20")
        pack = self.work / "to-describe.jsonl"

        def model(name, instructions, item):
            item = json.loads(item)
            model.asked += 1
            made_up = model.asked % 4 == 0
            first = item["text"].split("\n")[0][:50]
            return {"message": {"content": json.dumps({"title": "Letter from Bartholomew Quux" if made_up else "Paper: " + first, "description": "It begins: " + first, "type": "paper", "sure": True}) if model.asked != 5 else "{cut"}}
        model.asked = 0
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(small.main([str(pack), "--model", "tiny:1b"], model), 0)
            self.assertEqual(small.main([str(pack), "--model", "tiny:1b"], model), 0)
        self.assertEqual(model.asked, 20, "what is done is not asked again")
        answers = self.work / "to-describe.tiny-1b.answers.jsonl"
        said = self.do("describe", answers)
        self.assertIn("Took in 20 descriptions, 6 of them too doubtful", said)
        self.assertEqual(self.sources().count("model"), 14)
        self.assertIn("is not waiting for a model", self.do("describe", answers))
        self.assertIn("10 files to read", self.do("describe", "--claude", "10"))
        self.assertIn("6 files to read", self.do("describe", "--claude", "6"))
        items = [json.loads(line) for line in (self.work / "to-read.txt").read_text("utf-8").partition("Items:\n")[2].splitlines()]
        self.assertTrue(all(i["text"] for i in items))
        (self.work / "read.jsonl").write_text("".join(json.dumps({"id": i["id"], "home": "here", "type": "letter", "title": "A letter", "description": "It was read."}) + "\n" for i in items), "utf-8")
        self.assertIn("Took in 6 readings", self.do("learn", self.work / "read.jsonl"))
        self.assertIn("and 0 more that a small one was unsure of", self.do("describe"))

    def test_judging_again_keeps_every_answer(self):
        self.do("describe", "--count", "1000")
        fresh = self.work / "files.readings.sqlite"
        (self.work / "older.sqlite").write_bytes(fresh.read_bytes())
        self.do("describe", "--claude", "10")
        ids = [json.loads(line)["id"] for line in (self.work / "to-read.txt").read_text("utf-8").partition("Items:\n")[2].splitlines()]
        lines = [json.dumps({"id": i, "home": "here", "type": "letter", "title": "A letter", "description": "It was read."}) + "\n" for i in ids]
        for part, how in ((lines[:6], ["--again"]), (lines[6:], ["--again", self.work / "older.sqlite"])):        # also between two halves of one packet
            (self.work / "read.jsonl").write_text("".join(part), "utf-8")
            self.assertIn("Took in %d readings" % len(part), self.do("learn", self.work / "read.jsonl"))
            before = facts.load(self.work)
            self.do("describe", *how)
            self.assertEqual(facts.load(self.work), before)
        self.assertEqual({before[i]["title"][0] for i in ids}, {"A letter"})
        self.do("describe", "--claude", "1000")
        asked = {json.loads(line)["id"] for line in (self.work / "to-read.txt").read_text("utf-8").partition("Items:\n")[2].splitlines()}
        self.assertFalse(asked & set(ids), "and nothing is asked twice")

    def test_one_of_many_like_pages_is_read_for_all(self):
        self.do("describe", "--count", "1000")
        db = sqlite3.connect(self.work / "files.readings.sqlite")
        ids = [r[0] for r in db.execute("SELECT file_id FROM outlines WHERE need = 'model' ORDER BY file_id")]
        with contextlib.closing(inventory.connect(self.work)) as listed:
            ids = [i for i in ids if listed.execute("SELECT ext FROM files WHERE id = ?", (i,)).fetchone()[0] == "txt"][:8]
        self.assertEqual(len(ids), 8)
        for n, i in enumerate(ids):
            db.execute("UPDATE outlines SET text = ? WHERE file_id = ?", ("Buoy %d of the bay. It was painted and put back in the spring, and nobody has complained about it since then. Access code: %d" % (n + 20, n + 7000), i))
        db.commit()
        db.close()
        said = self.do("describe", "--again")
        self.assertIn("could open an account or a call out of 8 kept entries", said)
        self.assertRegex(self.do("describe"), r"\d+ are short pages like one")
        self.do("describe", "--claude", "1000")
        packet = (self.work / "to-read.txt").read_text("utf-8")
        self.assertNotRegex(packet, r"\b700\d\b")
        asked = {json.loads(line)["id"] for line in packet.partition("Items:\n")[2].splitlines()}
        self.assertEqual(asked & set(ids), {ids[0]})
        (self.work / "read.jsonl").write_text(json.dumps({"id": ids[0], "home": "here", "type": "record", "title": "Record of buoy 20", "description": "Buoy 20 of the bay was painted."}) + "\n", "utf-8")
        self.do("learn", self.work / "read.jsonl")
        for _ in range(2):
            known = facts.load(self.work)
            self.assertEqual([known[i]["title"][0] for i in ids], ["Record of buoy %d" % (n + 20) for n in range(8)])
            self.do("describe", "--again")
            self.do("describe", "--claude", "1000")
            asked = {json.loads(line)["id"] for line in (self.work / "to-read.txt").read_text("utf-8").partition("Items:\n")[2].splitlines()}
            self.assertFalse(asked & set(ids))
        db = sqlite3.connect(self.work / "files.readings.sqlite")
        with contextlib.closing(db):
            db.execute("UPDATE readings SET facts = ? WHERE file_id = ?", (json.dumps({"title": "Call", "description": "Dial in with PIN 4471."}), ids[0]))
            db.execute("UPDATE outlines SET marks = ? WHERE file_id = ?", (json.dumps({"holds": 2, "endings": "xml 2", "title": "Kiln diary", "author": "Nell Harrow"}), ids[1]))
            db.commit()
        self.do("describe", "--again")
        self.assertNotIn("4471", json.dumps(list(sqlite3.connect(self.work / "files.readings.sqlite").execute("SELECT facts FROM readings"))))
        kept = sqlite3.connect(self.work / "files.readings.sqlite").execute("SELECT marks FROM outlines WHERE file_id = ?", (ids[1],)).fetchone()[0]
        self.assertEqual(json.loads(kept), {"holds": 2, "endings": "xml 2"}, "older versions kept what a file inside a zip said")
        db = sqlite3.connect(self.work / "files.readings.sqlite")
        with contextlib.closing(db):         # `share` made this from the name of a file
            db.execute("INSERT OR REPLACE INTO known VALUES (?, ?)", (ids[2], json.dumps({"title": ["Door code 4471", 0.5, "series"]})))
            db.commit()
        self.assertNotIn("kept entries", self.do("describe", "--again"), "it would come back each time, and count each time")

    def test_two_packets_in_a_row(self):
        def packet(count):
            self.do("describe", "--claude", count)
            return [json.loads(line) for line in (self.work / "to-read.txt").read_text("utf-8").partition("Items:\n")[2].splitlines()]

        def tell(lines):
            (self.work / "read.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines), "utf-8")
            return self.do("learn", self.work / "read.jsonl")
        good = lambda i: {"id": i["id"], "home": "here", "type": "letter", "title": "A letter", "description": "It was read."}  # noqa: E731
        self.do("describe", "--count", "1000")
        first = packet("10")
        lines = [good(i) for i in first]
        lines[0] = dict(lines[0], title="Letter to Bartholomew Quux")            # refused
        lines[1] = {"id": first[1]["id"], "unreadable": True}
        lines[2] = {"id": first[2]["id"], "home": "here", "type": "letter"}      # no title
        self.assertIn("Took in 9 readings", tell(lines))
        second = packet("10")
        self.assertEqual({i["id"] for i in first} & {i["id"] for i in second}, {first[0]["id"]}, "only the refused one comes back")
        lines = [good(i) for i in second]
        lines[[i["id"] for i in second].index(first[0]["id"])]["title"] = "Letter to Ozymandias Pym"
        self.assertIn("Took in 10 readings", tell(lines))
        self.assertFalse({i["id"] for i in first + second} & {i["id"] for i in packet("1000")}, "and only once")

    def test_what_is_set_aside_later_goes_to_nobody(self):
        self.do("describe", "--count", "1000")
        self.do("describe", "--claude", "10")
        ids = lambda name: [json.loads(line)["id"] for line in (self.work / name).read_text("utf-8").partition("Items:\n")[2].splitlines()]  # noqa: E731
        first = ids("to-read.txt")
        db = inventory.connect(self.work, write=True)
        db.executemany("UPDATE sorted SET answer = 'theirs', confidence = 0.95 WHERE file_id = ?", [(i,) for i in first])
        db.commit()
        db.close()
        self.do("describe", "--claude", "10")
        self.assertEqual((len(ids("to-read.txt")), set(first) & set(ids("to-read.txt"))), (10, set()))
        self.do("describe", "--pack", "10")
        pack = [json.loads(line) for line in (self.work / "to-describe.jsonl").read_text("utf-8").splitlines()][1:]
        self.assertEqual((len(pack), {x["id"] for x in pack} & set(first)), (10, set()))

    def test_a_trial_compares_with_claude(self):
        self.do("next", "--count", "12", "--worth", "0")
        items = [json.loads(line) for line in (self.work / "to-read.txt").read_text("utf-8").partition("Items:\n")[2].splitlines()]
        (self.work / "read.jsonl").write_text("".join(json.dumps({"id": i["id"], "home": "here", "type": "letter", "title": "Letter about pots", "description": "Pots and pans."}) + "\n" for i in items), "utf-8")
        self.do("learn", self.work / "read.jsonl")
        self.do("describe", "--trial", "5")
        head, *pages = map(json.loads, (self.work / "to-describe.trial.jsonl").read_text("utf-8").splitlines())
        self.assertTrue(head["trial"])
        self.assertTrue(pages)
        self.assertNotIn("Letter about pots", json.dumps(pages), "the model must not see Claude's answer")
        (self.work / "a.jsonl").write_text("".join(json.dumps(x) + "\n" for x in [{"model": "m", "trial": True}] + [
            {"id": p["id"], "title": "Letter about pots", "description": "Pots and pans.", "type": "letter", "sure": True} for p in pages]), "utf-8")
        self.assertIn("%d files read by both. Same type for %d. Much the same words for %d." % ((len(pages),) * 3), self.do("describe", self.work / "a.jsonl"))
        self.assertIn("pages of %d files are deleted" % len(pages), self.do("describe", "--trial", "0"))

    def test_series_are_looked_at_as_one(self):
        with mock.patch.object(pictures, "small", lambda path, *_: pictures.bitmap(Path(path).read_bytes())):
            self.assertIn("1 series on 1 sheets", self.do("describe", "--series", "50"))
        item = json.loads((self.work / "to-see.txt").read_text("utf-8").partition("Items:\n")[2])
        self.assertEqual((item["pictures"], item["numbers"]), (6, "1 to 4"))
        (self.work / "s.jsonl").write_text(json.dumps({"series": item["series"], "title": "Evening on the pier", "description": "Boats and lamps."}) + "\n", "utf-8")
        self.do("describe", self.work / "s.jsonl")
        titles = [v["title"][0] for v in facts.load(self.work).values() if "title" in v]
        self.assertIn("Evening on the pier, 6 of 6", titles)

    def test_the_counts_add_up(self):
        self.do("describe", "--count", "50")
        db = inventory.connect(self.work)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM files").fetchone()[0], 306)
        db.close()
        said = self.do("gates")
        self.assertIn("306 files are the person's own or may be", said)
        self.assertNotIn("probably still unknown", said)
        self.do("maps")
        self.assertIn("have a suggested name", (self.work / "maps.html").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
