"""How many times the same content is there, whatever its files are called, and how sure that is."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tidy  # noqa: E402,F401
from test_aside import Facets, labels, quietly  # noqa: E402
from organize_me import inventory, read, repeats  # noqa: E402
from organize_me.maps import build  # noqa: E402

BIG = 40000


class Repeats(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)

    def put(self, path, text, size=BIG, day=1.4e9):
        path = self.home / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((text.encode() * (size // len(text) + 1))[:size])
        os.utime(path, (day, day))
        return path

    def ok(self, *words):
        code, out = quietly(*words)
        self.assertEqual(code, 0, out)
        return out

    def list(self, desk, *more):
        self.ok("run", self.home / desk, "--work", self.home / ("work " + desk), "--pause", "none", "--computer", desk, *more)
        return self.home / ("work " + desk)

    def label(self, work):
        return labels.label_inventory(work, Facets({"facets": []}))

    def times(self, work):
        found = self.label(work)
        facet = found.facet("times")
        return {n: "/".join(facet.path(c)) for n, c in zip(found.names, found.codes["times"])}

    def test_the_count_and_how_sure_it_is(self):
        self.put("A/Papers/plan.txt", "plan")
        self.put("A/Papers/the same plan.txt", "plan", day=1.5e9)
        self.put("A/Papers/other plan.txt", "elsewhere")
        for n, folder in enumerate(("x", "y", "z")):
            self.put("A/%s/letter.txt" % folder, "letter", BIG + 1)
        self.put("A/Papers/alone.txt", "alone", BIG + 2)
        self.put("A/Papers/note.txt", "note", 900)
        self.put("A/Papers/renamed note.txt", "note", 900)
        self.put("A/Papers/nothing.txt", "-", 0)
        self.put("A/Papers/also nothing.txt", "-", 0)
        work = self.list("A")
        found = self.times(work)
        self.assertEqual(found, {
            "plan.txt": "2 times/" + repeats.COMPARED, "the same plan.txt": "2 times/" + repeats.COMPARED, "other plan.txt": "Once/" + repeats.ALONE,
            "letter.txt": "3 times/" + repeats.NAMED, "alone.txt": "Once/" + repeats.ALONE,
            "note.txt": "Once/" + repeats.OPEN, "renamed note.txt": "Once/" + repeats.OPEN, "nothing.txt": repeats.EMPTY, "also nothing.txt": repeats.EMPTY})
        labelled = self.label(work)
        facet = labelled.facet("times")
        self.assertEqual([n for n, up in zip(facet.names, facet.parents) if n and not up], ["Once", "2 times", "3 times", repeats.EMPTY], "the page colors them in this order")
        self.assertIn("Number of copies", [m["name"] for m in build.gallery(labelled)])

    def test_two_names_of_one_file_are_one(self):
        os.link(self.put("A/Papers/plan.txt", "plan"), self.home / "A/Papers/second name.txt")
        self.put("A/Papers/b.txt", "b", BIG + 1)
        self.put("A/Old/b.txt", "b", BIG + 1)
        work = self.list("A")
        db = inventory.connect(work)
        links = db.execute("SELECT COUNT(hard_link) FROM files").fetchone()[0]
        db.close()
        if not links:
            self.skipTest("this computer doesn't tell that two names are one file")
        found = self.times(work)
        self.assertEqual({found["plan.txt"], found["second name.txt"]}, {"Once/" + repeats.ALONE})
        self.assertEqual(found["b.txt"], "2 times/" + repeats.NAMED)

    def test_without_copies_there_is_no_such_map(self):
        self.put("A/Papers/plan.txt", "plan")
        found = self.label(self.list("A"))
        self.assertNotIn("times", found.codes)
        self.assertNotIn("Number of copies", [m["name"] for m in build.gallery(found)])

    def test_looking_further_finds_small_and_renamed_files_and_says_first_what_it_takes(self):
        self.put("A/Papers/note.txt", "note", 900)
        self.put("A/Papers/renamed note.txt", "note", 900)
        self.put("A/Papers/photo.jpg", "photo")
        self.put("A/Papers/photo.jpeg", "photo")
        self.put("A/Papers/sum.xlsx", "sum")            # of the same size, but another kind, so it can't be a copy
        self.put("A/Closed/note 3.txt", "note", 900)
        work = self.home / "work A"
        self.ok("run", self.home / "A", "--work", work, "--pause", "none", "--names-only")
        self.ok("allow", "Closed", "--who", "nobody", "--work", work)
        opened, real = [], os.open
        with mock.patch.object(os, "open", lambda path, *rest, **more: opened.append(str(path)) or real(path, *rest, **more)):
            out = self.ok("copies", "--every", "--estimate", "--work", work)
            self.assertIn("4 files to open", out)
            self.assertEqual([p for p in opened if str(self.home / "A") in p], [])
            self.ok("copies", "--every", "--work", work)
        self.assertEqual({Path(p).name for p in opened if str(self.home / "A") in p}, {"note.txt", "renamed note.txt", "photo.jpg", "photo.jpeg"})
        found = self.times(work)
        self.assertEqual({found[n] for n in ("note.txt", "renamed note.txt", "photo.jpg", "photo.jpeg")}, {"2 times/" + repeats.COMPARED})
        self.assertEqual({found["note 3.txt"], found["sum.xlsx"]}, {"Once/" + repeats.LEFT}, "closed, and of another kind")
        self.assertIn("Nothing is left to compare", self.ok("copies", "--every", "--estimate", "--work", work))
        self.ok("copies", "--work", work)
        self.assertEqual(self.times(work), found, "what was compared stays")

    def test_another_name_on_another_computer(self):
        self.put("A/Papers/plan.txt", "plan")
        self.put("A/Papers/mine alone.txt", "mine", BIG + 7)
        self.put("B/Desktop/plan as sent.txt", "plan", day=1.5e9)
        self.put("B/Desktop/theirs.txt", "theirs", BIG + 9)
        self.put("B/Desktop/filler.txt", "x", BIG + 1)
        self.put("B/Old/filler.txt", "x", BIG + 1)
        a, b = self.list("A"), self.list("B")
        self.ok("pack", "--work", a)
        self.ok("join", next(a.glob("list-of-*.zip")), "--work", b)
        self.assertEqual(self.times(b)["plan.txt"], "Once/" + repeats.OPEN)
        self.ok("copies", "--every", "--work", b)
        self.ok("pack", "--work", b)
        self.ok("join", next(b.glob("list-of-*.zip")), "--work", a)
        self.assertIn(": 1 files to open", self.ok("copies", "--every", "--estimate", "--work", a))
        self.ok("copies", "--every", "--work", a)
        found = self.times(a)
        self.assertEqual({found["plan.txt"], found["plan as sent.txt"]}, {"2 times/" + repeats.COMPARED})
        self.assertEqual(found["mine alone.txt"], "Once/" + repeats.ALONE)

    def test_files_that_were_opened_and_differ_are_never_one(self):
        def row(number, name, **more):
            return dict({"id": number, "name": name, "folder": "", "modified": 1e9, "size": BIG, "hard_link": None, "root_id": 1, "kind": "photo", "ext": "jpg"}, **more)

        def joined(rows, found, twin=None):
            groups = {}
            for i, group, evidence in read._join(rows, {i: (h, 1) for i, h in found.items()}, twin or {}, ()):
                groups.setdefault(group, []).append((i, evidence))
            return sorted(groups.values())
        # A place in a numbered row speaks for 1 and 2, but they were opened and differ. 3 is the same as 2.
        self.assertEqual(joined([row(1, "a"), row(2, "b"), row(3, "c")], {1: b"x", 2: b"y", 3: b"y"}, {1: 1, 2: 1}), [[(2, "whole"), (3, "whole")]])
        # Not through a third file either: 2 was not opened, has the name of 1 and the place of 3.
        self.assertEqual(joined([row(1, "a"), row(2, "a"), row(3, "c")], {1: b"x", 3: b"y"}, {2: 2, 3: 2}), [[(1, "name"), (2, "name")]])
        # A name and date that hold for two contents say nothing about the third file.
        self.assertEqual(joined([row(1, "a"), row(2, "a"), row(3, "a")], {1: b"x", 2: b"y"}), [])
        self.assertEqual(joined([row(1, "a"), row(2, "b")], {}, {1: 1, 2: 1}), [[(1, "order"), (2, "order")]])

    def test_same_name_size_and_date_but_another_content(self):
        for folder, text in (("x", "one"), ("y", "two"), ("z", "two")):
            self.put("A/%s/index.txt" % folder, text)
        for folder in ("x", "y"):
            self.put("A/%s/letter.txt" % folder, "letter", BIG + 1)
        work = self.list("A")
        self.assertEqual(self.times(work), {"index.txt": "3 times/" + repeats.NAMED, "letter.txt": "2 times/" + repeats.NAMED})
        db = inventory.connect(work, write=True)
        ids = [r[0] for r in db.execute("SELECT id FROM files WHERE name = 'index.txt' ORDER BY id")]
        for i, hash in zip(ids[:2], (b"one", b"two")):           # opened on another day, for another reason
            db.execute("INSERT INTO reads VALUES (?, ?, 1, NULL)", (i, hash))
        db.commit()
        db.close()
        self.ok("copies", "--work", work)
        self.assertEqual(self.times(work), {"index.txt": "Once/" + repeats.OPEN, "letter.txt": "2 times/" + repeats.NAMED})
        self.assertIn(": 1 files to open", self.ok("copies", "--every", "--estimate", "--work", work))

    def test_nothing_is_called_open_that_no_comparison_would_settle(self):
        for folder in ("x", "y"):
            self.put("A/%s/blank.txt" % folder, "0")            # one repeated byte, so what is in it says nothing
        self.put("A/x/diary.txt", "diary")
        self.put("A/Windows/one.dll", "one", BIG + 1)          # both generally downloadable
        self.put("A/Windows/two.dll", "two", BIG + 1)
        self.put("A/x/recipe.txt", "recipe", 900)
        self.put("A/Windows/small.txt", "small", 900)
        work = self.home / "work A"
        self.ok("run", self.home / "A", "--work", work, "--pause", "none")
        answers = self.home / "answers.jsonl"
        answers.write_text("".join(json.dumps({"folder": f, "answer": a, "confidence": 1, "reason": "Said so."}) + "\n" for f, a in (("x", "mine"), ("y", "mine"), ("Windows", "theirs"))))
        self.ok("answer", answers, "--by", "person", "--work", work)
        db = inventory.connect(work, write=True)
        small = db.execute("SELECT id FROM files WHERE name = 'small.txt'").fetchone()[0]
        db.execute("DELETE FROM reads")
        db.execute("INSERT INTO reads VALUES (?, ?, 1, NULL)", (small, b"read for another reason"))
        db.commit()
        db.close()
        before = self.times(work)
        self.assertEqual({before["blank.txt"], before["diary.txt"]}, {"2 times/" + repeats.NAMED, "Once/" + repeats.OPEN})
        code, out = quietly("copies", "--every", "--work", work)
        self.assertEqual(code, 0, out)
        self.assertIn("Nothing is left to compare", self.ok("copies", "--every", "--estimate", "--work", work))
        found = self.times(work)
        self.assertEqual({found[n] for n in ("diary.txt", "one.dll", "two.dll", "recipe.txt")}, {"Once/" + repeats.LEFT})

    def test_a_copy_in_a_cloud_drive_is_only_likely(self):
        self.put("A/Papers/plan.txt", "plan", BIG)
        work = self.list("A")
        page = self.home / "page.json"
        page.write_text(json.dumps({"files": [{"id": "1", "title": "plan.txt", "mimeType": "text/plain", "fileSize": str(BIG), "modifiedTime": "2019-01-01T00:00:00Z", "createdTime": "2019-01-01T00:00:00Z", "parentId": "top"},
            {"id": "2", "title": "Diary", "mimeType": "application/vnd.google-apps.document", "modifiedTime": "2019-01-01T00:00:00Z", "createdTime": "2019-01-01T00:00:00Z", "parentId": "top"}]}))
        self.ok("cloud", page, "--work", work)
        found = self.times(work)
        self.assertEqual(found.pop("plan.txt"), "2 times/" + repeats.LIKELY)
        self.assertEqual(list(found.values()), [repeats.UNKNOWN], "a Google Doc has no size, and is not empty")

    def test_ranges(self):
        self.assertEqual([repeats.times(n) for n in (1, 2, 9, 10, 19, 20, 50, 99, 100, 5000)],
                         ["Once", "2 times", "9 times", "10 to 19 times", "10 to 19 times", "20 to 49 times", "50 to 99 times", "50 to 99 times", "100 times or more", "100 times or more"])


if __name__ == "__main__":
    unittest.main()
