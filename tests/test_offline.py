"""What no cloud is suggested for until the person says so: keys, records about other people, and what the person closed. Everything is invented."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import drives as example  # noqa: E402
from test_aside import quietly  # noqa: E402
from organize_me import inventory, keeping, marks, offline, power, reader  # noqa: E402
from organize_me.work import Refused  # noqa: E402
from organize_me.facets import labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402

DAY, DISK, CLOUD = 1430000000, example.SPARE, example.CLOUD
FILES = ["Lessons/Class/note one.docx", "Papers/my passwords.xlsx", "Papers/letter.docx", "Papers/patient list.xlsx", "Shut/diary.docx", "Shut/Open/recipe.docx", "This computer/plan.docx",
         "Trusted/chart.docx", "Looked/essay.docx", "Students/lesson.docx", "Students of light/poem.docx", "Mail/old.mbox", "Album.photoslibrary/a.jpg", "Album.photoslibrary/private.pem", "Twins/a.docx"]


class Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp())
        example.build(cls.home / "base", [(DISK, name, 50001 + n, DAY, "mine") for n, name in enumerate(FILES)] + [(DISK, "Other place/b.docx", 50001 + FILES.index("Twins/a.docx"), DAY, "mine")])
        db = inventory.connect(cls.home / "base", write=True)
        for name, why in (("my passwords.xlsx", "passwords"), ("private.pem", "key"), ("old.mbox", "mail database")):
            db.execute("UPDATE files SET secret = ? WHERE name = ?", (why, name))
        db.execute("UPDATE dirs SET secret = 'health record' WHERE path = 'Lessons/Class'")
        db.execute("UPDATE dirs SET bundle_kind = 'photo library', bundle_id = id WHERE path = 'Album.photoslibrary'")
        twins = [r[0] for r in db.execute("SELECT f.id FROM files f JOIN dirs d ON d.id = f.dir_id WHERE d.path IN ('Twins', 'Other place')")]
        db.executemany("INSERT INTO copies VALUES (?, 990001, 'whole')", [(i,) for i in twins])
        cls.root = db.execute("SELECT id FROM roots WHERE label = ?", (DISK,)).fetchone()[0]
        db.commit()
        power.plan(db, CLOUD, "5 TB", "100 GB")
        db.close()
        kept = reader.connect(cls.home / "base")
        kept.executemany("INSERT INTO allowed VALUES (?, ?, ?)", [(cls.root, "Shut", "nobody"), (cls.root, "Shut/Open", "claude"), (cls.root, "This computer", "computer"), (cls.root, "Trusted", "claude")])
        kept.execute("INSERT INTO trusted VALUES (?, 'Trusted')", (cls.root,))
        kept.execute("CREATE TABLE IF NOT EXISTS looked_over (root_id INTEGER, folder TEXT, answer TEXT, why TEXT, PRIMARY KEY (root_id, folder)) WITHOUT ROWID")
        kept.execute("INSERT INTO looked_over VALUES (?, 'Looked', 'hold', '')", (cls.root,))
        kept.commit()
        kept.close()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.home)

    def setUp(self):
        self.work = self.home / "work"
        shutil.copytree(self.home / "base", self.work)
        self.addCleanup(shutil.rmtree, self.work)
        self.db = inventory.connect(self.work, write=True)
        self.addCleanup(self.db.close)

    def lay(self):
        """{file: the drive its missing copy is suggested for}, for the files of this test."""
        self.found = found = labels.label_inventory(self.work, Facets({"facets": []}))
        k, where = found.keeping, found.facet("where")

        def path(v):
            return (path(k["parents"][v]) if k["parents"][v] else ()) + (k["names"][v],)

        self.sections = {}
        for i, v, state in zip(k["files"], k["spots"], k["states"]):
            if state == keeping.PLANNED:
                name = "/".join((*where.path(found.codes["where"][i])[1:], found.names[i]))
                self.sections.setdefault(path(v)[0], {})[name] = path(v)[1]
        return {n: d for n, d in self.sections[keeping.BACKUP].items() if n in FILES}

    def test_no_cloud_is_suggested_for_what_stays_closed(self):
        go = self.lay()
        self.assertEqual({n for n, d in go.items() if d == CLOUD}, {"Papers/letter.docx", "Shut/Open/recipe.docx", "Twins/a.docx"}, "in doubt, a folder called Students of light is kept out too")
        self.assertEqual({d for d in go.values()}, {CLOUD, keeping.OFFLINE})
        self.assertEqual(len(go), len(FILES))
        closed = {i for i, s in enumerate(self.found.secret) if s}
        k = self.found.keeping
        names = lambda v: k["names"][v] if not k["parents"][v] or not k["parents"][k["parents"][v]] else names(k["parents"][v])  # noqa: E731
        self.assertFalse([self.found.names[i] for i, v, s in zip(k["files"], k["spots"], k["states"]) if i in closed and s == keeping.PLANNED and names(v) == CLOUD], "in the whole list")

    def test_a_library_with_a_key_in_it_goes_nowhere_near_a_cloud(self):
        go = self.lay()
        self.assertEqual({go["Album.photoslibrary/a.jpg"], go["Album.photoslibrary/private.pem"]}, {keeping.OFFLINE}, "it is copied as one")

    def test_the_person_allows_a_cloud_for_a_folder_and_takes_it_back(self):
        self.assertEqual(offline.say(self.db, "Lessons", "yes"), ["Lessons"])
        offline.say(self.db, DISK + "/Papers", "no")
        go = self.lay()
        self.assertEqual((go["Lessons/Class/note one.docx"], go["Papers/letter.docx"], go["Shut/diary.docx"]), (CLOUD, keeping.OFFLINE, keeping.OFFLINE))
        offline.say(self.db, "Lessons/Class", "no")
        self.assertEqual(self.lay()["Lessons/Class/note one.docx"], keeping.OFFLINE, "the nearest word counts")
        file = {"format": marks.FORMAT, "inventory": marks.identity(self.db), "marks": [], "clouds": [{"root": self.root, "folder": "Lessons/Class", "answer": None}, {"root": self.root, "folder": "Shut", "answer": "yes"}]}
        self.assertEqual(marks.save(self.db, json.dumps(file)), (1, 1))
        go = self.lay()
        self.assertEqual((go["Lessons/Class/note one.docx"], go["Shut/diary.docx"]), (CLOUD, CLOUD))
        for wrong in ({"root": 99, "folder": "x", "answer": "yes"}, {"root": self.root, "folder": "x", "answer": "maybe"}, "x"):
            with self.assertRaisesRegex(Refused, "Nothing was saved"):
                marks.save(self.db, json.dumps({**file, "clouds": [wrong]}))

    def test_copies_of_one_file_have_one_answer(self):
        offline.say(self.db, "Other place", "no")
        self.assertEqual(self.lay()["Twins/a.docx"], keeping.OFFLINE)
        offline.say(self.db, "Twins", "yes")
        self.lay()
        self.assertEqual({v for n, v in self.sections[keeping.BACKUP].items() if n in ("Twins/a.docx", "Other place/b.docx")}, {keeping.OFFLINE}, "a no counts more")

    def test_the_selection_takes_no_such_file_into_a_cloud(self):
        for folder, name in (("Shut", "diary.docx"), ("Papers", "letter.docx")):
            self.db.execute("INSERT INTO picks VALUES (?, ?, ?, 'in', 'person', '')", (self.root, folder, name))
        self.db.commit()
        self.lay()
        picked = self.sections[keeping.CURATED]
        self.assertEqual(picked["Papers/letter.docx"], CLOUD)
        self.assertNotIn(picked["Shut/diary.docx"], (CLOUD, keeping.OFFLINE))

    def test_a_disk_elsewhere_takes_them_when_it_has_room(self):
        marks.home(self.db, "OLD DRIVE", "elsewhere")
        self.db.execute("UPDATE room SET free = 900000000000, total = 1900000000000")
        self.db.commit()
        go = self.lay()
        self.assertEqual({go["Papers/my passwords.xlsx"], go["Papers/letter.docx"]}, {"OLD DRIVE"})

    def test_the_command(self):
        code, out = quietly("allow", "Lessons", "--cloud", "yes", "--work", self.work)
        self.assertEqual(code, 0, out)
        self.assertIn("Noted as yes for a cloud: Lessons", out)
        self.assertEqual(self.db.execute("SELECT folder, answer FROM clouds").fetchall()[0][:], ("Lessons", "yes"))
        code, out = quietly("allow", "Lessons", "--cloud", "yes", "--who", "claude", "--work", self.work)
        self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
