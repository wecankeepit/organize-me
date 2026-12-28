"""Many linked folders, added over time: each file once, and a plain list of what is covered."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tidy  # noqa: E402,F401
from test_aside import Facets, labels, quietly  # noqa: E402
from organize_me import covered, drives, inventory  # noqa: E402
from organize_me.maps import build  # noqa: E402

FILES = ["Documents/Letter.docx", "Documents/Work/Plan.docx", "Documents/Work/Old/Notes.txt", "Pictures/Beach.jpg", "Music/Song.mp3"]


class Linked(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.base)
        self.home, self.work = self.base / "ada", self.base / "work"
        for name in FILES:
            self.write(name)

    def write(self, name):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)

    def run_it(self, *folders, code=0, more=()):
        got, out = quietly("run", *[self.home / f for f in folders], "--work", self.work, "--pause", "none", *more)
        self.assertEqual(got, code, out)
        return out

    def ask(self, sql):
        db = inventory.connect(self.work)
        try:
            return [tuple(r) for r in db.execute(sql)]
        finally:
            db.close()

    def names(self):
        return sorted(r[0] for r in self.ask("SELECT name FROM files"))

    def found(self):
        db = inventory.connect(self.work)
        try:
            return covered.coverage(db)
        finally:
            db.close()

    def test_a_folder_inside_a_listed_one_is_already_covered(self):
        self.run_it("Documents")
        self.assertIn("already covered by", self.run_it("Documents/Work"))
        self.assertEqual((self.names(), len(self.ask("SELECT id FROM roots"))), (["Letter.docx", "Notes.txt", "Plan.docx"], 1))

    def test_a_folder_around_listed_ones_adds_only_the_rest(self):
        self.run_it("Documents/Work/Old", "Documents/Work")
        before = dict(self.ask("SELECT name, id FROM files"))
        self.assertEqual(self.names(), ["Notes.txt", "Plan.docx"])
        self.run_it("Documents", "Documents/Work")
        self.assertEqual(self.names(), ["Letter.docx", "Notes.txt", "Plan.docx"])
        after = dict(self.ask("SELECT name, id FROM files"))
        self.assertEqual({n: after[n] for n in before}, before)
        self.assertEqual(self.ask("SELECT path FROM dirs WHERE why = '%s' ORDER BY path" % drives.OWN.replace("'", "''")), [("Old",), ("Work",)])
        self.assertEqual([c["gaps"] for c in self.found()["computers"]], [[]])

    def test_the_order_in_one_command_does_not_matter(self):
        self.run_it("Documents", "Documents/Work", "Pictures", "Pictures")
        self.assertEqual(self.names(), ["Beach.jpg", "Letter.docx", "Notes.txt", "Plan.docx"])

    @unittest.skipIf(os.name == "nt", "Making links needs a right on Windows")
    def test_the_same_folder_through_a_link(self):
        (self.base / "short").symlink_to(self.home / "Documents")
        self.run_it("Documents", self.base / "short", self.base / "short" / "Work")
        self.assertEqual(self.names(), ["Letter.docx", "Notes.txt", "Plan.docx"])
        shutil.rmtree(self.work)
        (self.base / "quick").symlink_to(self.home / "Documents" / "Work")
        self.run_it(self.base / "quick", "Documents")
        self.assertEqual(self.names(), ["Letter.docx", "Notes.txt", "Plan.docx"])

    def test_a_folder_made_after_the_listing_can_be_linked_by_itself(self):
        self.run_it("Documents")
        self.write("Documents/New/Fresh.txt")
        self.run_it("Documents/New")
        self.assertIn("Fresh.txt", self.names())

    def test_a_folder_that_was_left_out_can_be_linked_by_itself(self):
        self.run_it("Documents")
        db = inventory.connect(self.work, write=True)
        db.execute("DELETE FROM files WHERE dir_id IN (SELECT id FROM dirs WHERE path LIKE 'Work%')")
        db.execute("DELETE FROM dirs WHERE path LIKE 'Work/%'")
        db.execute("UPDATE dirs SET state = 'failed', why = 'Not allowed' WHERE path = 'Work'")
        db.commit()
        db.close()
        self.assertEqual(self.found()["computers"][0]["gaps"][0]["why"], "Could not be read (Not allowed)")
        self.run_it("Documents/Work")
        self.run_it(more=("--retry",))
        self.assertEqual(self.names(), ["Letter.docx", "Notes.txt", "Plan.docx"])
        self.assertEqual(self.found()["computers"][0]["gaps"], [])

    def test_a_new_folder_joins_while_another_drive_is_away(self):
        body = b"The same words in two files. " * 4000
        for name in ("Pictures/One.docx", "Music/Two.docx"):
            (self.home / name).write_bytes(body)
        self.run_it("Pictures")
        (self.home / "Pictures").rename(self.base / "away")
        out = self.run_it("Music", code=3)
        self.assertIn("not reachable: %s" % (self.home / "Pictures"), out)
        self.assertIn("Song.mp3", self.names())
        self.assertEqual(self.ask("SELECT COUNT(*) FROM reads WHERE failed IS NOT NULL"), [(0,)])
        (self.base / "away").rename(self.home / "Pictures")
        self.run_it()
        self.assertEqual({r[0] for r in self.ask("SELECT name FROM inventory WHERE copy_group IS NOT NULL")}, {"One.docx", "Two.docx"})

    def test_folders_added_later_stay_with_their_computer(self):
        self.run_it("Documents")
        self.run_it("Pictures", more=("--computer", "Windows PC"))
        self.run_it("Music")
        self.assertEqual({r[0] for r in self.ask("SELECT computer FROM roots")}, {"Windows PC"})

    def test_what_is_covered_and_what_the_person_said(self):
        self.run_it("Documents", more=("--computer", "Windows PC"))
        tell = lambda *a: quietly("covered", *a, "--work", self.work)  # noqa: E731
        tell("Pictures", "The old laptop in the attic")
        tell("Work archive", "--state", "out")
        code, out = tell("Everything", "--computer", "MacBook")
        self.assertEqual(code, 0, out)
        tell("Documents", "--computer", "windows pc")          # linked already
        pc, mac = self.found()["computers"]
        self.assertEqual((pc["later"], pc["out"], pc["folders"][0]["files"]), (["Pictures", "The old laptop in the attic"], ["Work archive"], 3))
        self.assertEqual((mac["name"], mac["folders"], mac["later"]), ("MacBook", [], ["Everything"]))
        self.run_it("Pictures")
        tell("the old laptop in the attic", "--state", "done")
        self.assertEqual(self.found()["computers"][0]["later"], [])
        self.assertIn("Nothing is covered yet", tell()[1])
        self.assertIn('"later": ["Everything"]', build.build(labels.label_inventory(self.work, Facets({"facets": []}))))

    def test_usual_folders_are_named_from_the_linked_ones_alone(self):
        self.run_it("Documents")
        for path, missing in (("C:\\Users\\Ada\\OneDrive\\Documents", ["Pictures", "Desktop", "Videos", "Music", "Downloads"]), ("/Users/ada/Movies", ["Documents", "Pictures", "Desktop", "Music", "Downloads"]),
                              ("/home/ada/Music", ["Documents", "Pictures", "Desktop", "Videos", "Downloads"]), ("D:\\Photos", []), ("/Users/ada", []), ("/", [])):
            db = inventory.connect(self.work, write=True)
            db.execute("UPDATE roots SET path = ?", (path,))
            db.commit()
            db.close()
            self.assertEqual(self.found()["computers"][0]["usual"], missing, path)

    def test_a_listed_user_folder_has_nothing_missing_beside_it(self):
        self.run_it("Documents", "Music")
        db = inventory.connect(self.work, write=True)
        for number, path in ((1, "C:\\Users\\Ada\\Documents"), (2, "C:\\Users\\Ada")):
            db.execute("UPDATE roots SET path = ? WHERE id = ?", (path, number))
        db.commit()
        db.close()
        self.assertEqual(self.found()["computers"][0]["usual"], [])

    def test_what_was_said_comes_along_with_the_list(self):
        self.run_it("Documents", more=("--computer", "PC"))
        quietly("covered", "Music", "--work", self.work)
        other = self.base / "other"
        quietly("run", self.home / "Pictures", "--work", other, "--pause", "none", "--computer", "Mac")
        for said in (["Music"], ["Videos"]):
            code, out = quietly("join", self.work, "--work", other)
            self.assertEqual(code, 0, out)
            db = inventory.connect(other)
            self.assertEqual([c["later"] for c in covered.coverage(db)["computers"]], [[], said])
            db.close()
            quietly("covered", "Music", "--state", "done", "--work", self.work)
            quietly("covered", "Videos", "--work", self.work)
            self.run_it("Music")            # one more folder there joins the same computer here
        db = inventory.connect(other)
        self.assertEqual([[f["name"] for f in c["folders"]] for c in covered.coverage(db)["computers"]], [["Pictures"], ["Documents", "Music"]])
        db.close()


if __name__ == "__main__":
    unittest.main()
