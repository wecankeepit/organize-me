"""What was set aside: the groups, the doubtful files, the marks and the collections, on four invented desktops."""
import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import computers  # noqa: E402
from organize_me import __main__ as program, aside, inventory, marks, sorter, work  # noqa: E402
from organize_me.facets import labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402


def quietly(*command):
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
        code = program.main([str(c) for c in command])
    return code, out.getvalue()


class Desks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp())
        computers.make(cls.home / "desks")
        cls.first = cls.home / "first"
        code, out = quietly("run", *sorted((cls.home / "desks").iterdir()), "--work", cls.first, "--pause", "none")
        assert code == 0, out
        code, out = quietly("answer", cls.home / "desks-answers.jsonl", "--work", cls.first)
        assert code == 0, out
        cls.truth = computers.truth()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.home)

    def setUp(self):
        self.work = self.home / "work"
        shutil.copytree(self.first, self.work)
        self.addCleanup(shutil.rmtree, self.work)

    def rows(self):
        db = inventory.connect(self.work)
        try:
            return {(r["root"], r["path"]): dict(r) for r in db.execute("SELECT * FROM inventory")}
        finally:
            db.close()

    def labelled(self):
        return labels.label_inventory(self.work, Facets({"facets": []}))

    def mark(self, *some, **other):
        db = inventory.connect(self.work)
        text = json.dumps(dict({"format": marks.FORMAT, "inventory": marks.identity(db), "marks": list(some)}, **other))
        db.close()
        path = self.home / "organize-me-marks.json"
        path.write_text(text, "utf-8")
        return quietly("marks", path, "--work", self.work)

    def root(self, desk):
        return next(r["root_id"] for (d, _), r in self.rows().items() if d == desk)

    def test_photos_on_every_computer_stay_the_persons(self):
        rows = self.rows()
        photos = [r for (_, path), r in rows.items() if "/Pictures/20" in path]
        self.assertEqual(len(photos), 2560)
        self.assertEqual({r["answer"] for r in photos}, {"mine"})

    def test_groups_hold_everything_set_aside_once(self):
        found = self.labelled()
        aside = found.aside
        self.assertEqual(sum(1 for p in aside.part if p), sum(1 for w in found.whose if w >= 2))
        numbers = [p for g in aside.groups for p in g["parts"]]
        self.assertEqual(sorted(numbers), list(range(1, len(aside.parts) + 1)))
        self.assertLessEqual(len(aside.groups), 12)
        self.assertNotIn("proven", {g["level"] for g in aside.groups})

    def test_doubtful_files_find_what_was_set_aside_wrongly(self):
        found = self.labelled()
        where = found.facet("where")
        shown = {(where.path(found.codes["where"][d["row"]])[0], "/".join(where.path(found.codes["where"][d["row"]])[1:]), d["alike"]) for d in found.aside.doubtful}
        folders = {(desk, folder) for desk, folder, _ in shown}
        wrong = {(desk, path.rpartition("/")[0]) for (desk, path), r in self.rows().items() if self.truth[desk, path] == "mine" and r["answer"] == "theirs"}
        self.assertGreater(len(wrong), 3)
        # What was little more than a guess isn't set aside at all, but stays with the family's own files as "not sure".
        away = {(where.path(c)[0], "/".join(where.path(c)[1:])) for c, w in zip(found.codes["where"], found.whose) if w == 2}
        self.assertGreater(len(wrong - away), 1)
        wrong &= away
        # Nothing outside these photos says that they are the family's. Looking into a few files does: see test_known.py.
        self.assertEqual(wrong - folders, {("NELL STUDIO", "Users/family/Pictures/From the web/for the wall")})
        self.assertLessEqual(sum("Boat plans" in folder for _, folder, _ in shown), 3)
        self.assertIn(("NELL STUDIO", "Program Files/PhotoBench/Exports", 24), shown)

    def test_signs_are_not_fooled_by_ordinary_names(self):
        for name, says in (("scan0042.pdf", True), ("Scan 12 (2).jpg", True), ("Scandinavia.jpg", False), ("scan of a map.jpg", False), ("barn scan 7.jpg", False)):
            self.assertEqual(bool(aside.SCANNED.search(name)), says, name)
        self.assertIsNone(sorter.SCAN.search("Scandinavia.jpg"))
        for name, says in (("Invoice 1207.pdf", True), ("tax return 2011.pdf", True), ("Our Family - Hollis, Ada.pdf", False), ("Contract Law, 3rd edition.pdf", False), ("Essay on Clay.pdf", False)):
            self.assertEqual(bool(aside.PAPERS.search(name) and not aside.BOOKISH.search(name)), says, name)

    def test_one_part_of_a_drive_does_not_fill_the_short_list(self):
        signs = aside.Signs()
        file = lambda n, folder, name="IMG_%04d.jpg", kind="photo": dict(id=n, dir_id=folder, name=name % n, ext=name[-3:], kind=kind, size=10 ** 6, path=folder)  # noqa: E731
        for n in range(200):        # many shelves, each with halls, rooms and boxes of its own
            signs.add(file(n, "Users/a/Stuff/Shelf %d/hall/room/box %d" % (n % 10, n)), "claude", 0.8, n)
        for n in range(200, 206):
            signs.add(file(n, "Users/a/Place %d/x/y" % n, "Letter to %d.doc", "document"), "claude", 0.8, n)
        for n in range(3000):
            signs.held["Users/a/Saved/%d" % (n % 50)] += 1
        shown = signs.worst()
        self.assertEqual(sum(d["row"] < 200 for d in shown), 4)
        self.assertEqual(sum(d["row"] >= 200 for d in shown), 6)

    def test_boxes_named_like_others_say_where_they_lie(self):
        for folder, name in (("Users/a/Pictures/Postcards", "Postcards"), ("Users/a/Quilts/bits", "bits, in Quilts"), ("Users/a/Harrow/Birds", "Birds, in Harrow"), ("", "DISC")):
            self.assertEqual(aside.box_name(folder, "DISC"), name)

    def test_a_collection_is_one_value_in_every_facet(self):
        found = self.labelled()
        self.assertEqual([(c["name"], c["files"]) for c in found.aside.collections], [("Postcards", 640)])
        for id in ("when", "kind"):
            named = Counter(found.facet(id).path(code) for code, w in zip(found.codes[id], found.whose) if w == 3)
            self.assertEqual(named, {("Kept together: Postcards",): 640})

    def test_marks_bring_back_files_and_those_like_them_and_can_be_taken_back(self):
        nell = self.root("NELL STUDIO")
        before = self.rows()
        folder = "Program Files/PhotoBench/Exports"
        rule, text = (before["NELL STUDIO", folder + "/IMG_7300.JPG"][k] for k in ("rule", "reason"))
        one = {"root": nell, "folder": folder, "name": "IMG_7300.JPG", "answer": "mine"}
        like = {"root": nell, "folder": folder, "ext": "jpg", "rule": rule, "text": text, "answer": "mine"}
        code, out = self.mark(one, like)
        self.assertEqual(code, 0, out)
        after = self.rows()
        changed = {k for k in after if after[k]["answer"] != before[k]["answer"]}
        self.assertEqual(changed, {k for k in after if k[1].startswith(folder)})
        quietly("sort", "--work", self.work)
        self.assertEqual(self.rows(), after)
        code, out = self.mark(dict(one, answer=None), dict(like, answer=None))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.rows(), before)

    def test_a_marked_file_brings_its_copies_and_a_group_brings_all(self):
        self.assertEqual(self.mark({"root": self.root("IVO LAPTOP"), "folder": "Users/family/Music/Dunmore Four/Tin Roof", "name": "01 Song 1.mp3", "answer": "mine"})[0], 0)
        songs = {d: r["answer"] for (d, p), r in self.rows().items() if p.endswith("Tin Roof/01 Song 1.mp3")}
        self.assertEqual(songs, {"KITCHEN PC": "mine", "NELL STUDIO": "mine", "IVO LAPTOP": "mine"})
        self.assertEqual(self.mark({"rule": "manual", "text": "", "answer": "mine"})[0], 0)
        self.assertEqual({r["answer"] for (_, p), r in self.rows().items() if " manual " in p}, {"mine"})

    def test_a_folder_marked_as_collected_is_one_box(self):
        kitchen = self.root("KITCHEN PC")
        self.assertEqual(self.mark({"root": kitchen, "folder": "Users/family/Music", "deep": True, "rule": "music", "text": "", "answer": "collected"})[0], 0)
        self.assertEqual([(c["name"], c["files"]) for c in self.labelled().aside.collections], [("Music, in family", 36), ("Postcards", 640)])

    def test_what_is_kept_together_can_be_left_out_or_sorted_one_by_one(self):
        nell = self.root("NELL STUDIO")
        folder = {"root": nell, "folder": "Users/family/Pictures/Postcards", "deep": True}
        self.assertEqual(self.labelled().aside.collections[0]["places"][0]["folder"], folder["folder"])
        for answer in ("theirs", "mine"):
            self.assertEqual(self.mark(dict(folder, rule="collected", text="", answer=answer))[0], 0)
            self.assertEqual({r["answer"] for (d, p), r in self.rows().items() if d == "NELL STUDIO" and "/Postcards/" in p}, {answer})
            self.assertNotIn("Postcards", [c["name"] for c in self.labelled().aside.collections if c["files"] == 640])

    def test_wrong_marks_change_nothing(self):
        before = self.rows()
        for some, other in (([{"root": 99, "folder": "x", "name": "y", "answer": "mine"}], {}), ([{"answer": "mine"}], {}), ([{"rule": "app", "answer": "yes"}], {}),
                            ([{"rule": "app", "answer": "mine"}], {"inventory": "another"}), ([{"rule": "app", "answer": "mine"}], {"format": "something"}), ([7], {})):
            code, out = self.mark(*some, **other)
            self.assertEqual(code, 1, out)
            self.assertIn("Nothing was saved", out)
        self.assertEqual(self.rows(), before)

    def test_a_mark_that_finds_nothing_is_told(self):
        ivo = self.root("IVO LAPTOP")
        code, out = self.mark({"root": ivo, "folder": "Users/family/Projects/Boat plans", "deep": True, "rule": "claude", "text": "A published set of plans.", "answer": "mine"})
        self.assertNotIn("have no files", out)
        (self.work / "a.jsonl").write_text(json.dumps({"root": ivo, "folder": "Users/family/Projects/Boat plans", "answer": "theirs", "reason": "Another reason."}))
        code, out = quietly("answer", self.work / "a.jsonl", "--work", self.work)
        self.assertIn("marks (1) have no files", out)
        self.assertIn("Boat plans", out)

    def test_pasted_marks_may_have_words_around_them(self):
        db = inventory.connect(self.work, write=True)
        self.addCleanup(db.close)
        text = json.dumps({"format": marks.FORMAT, "inventory": marks.identity(db), "marks": [{"rule": "manual", "answer": "mine"}]})
        self.assertEqual(marks.save(db, "Use my marks for the maps:\n" + text + "\nThanks!"), (1, 0))

    def test_the_newest_marks_for_these_maps_are_found(self):
        db = inventory.connect(self.work)
        self.addCleanup(db.close)
        downloads = self.home / "downloads"
        downloads.mkdir()
        self.addCleanup(shutil.rmtree, downloads)
        with self.assertRaises(work.Refused):
            marks.find(db, downloads)
        (downloads / "organize-me-marks.json").write_text(json.dumps({"inventory": marks.identity(db)}))
        (downloads / "organize-me-marks (1).json").write_text(json.dumps({"inventory": "another"}))
        (downloads / "organize-me-marks (2).json").write_text("[broken")
        self.assertEqual(marks.find(db, downloads).name, "organize-me-marks.json")

    def test_an_inventory_from_before_marks_still_makes_maps(self):
        db = inventory.connect(self.work, write=True)
        db.execute("DROP TABLE marks")
        db.commit()
        db.close()
        self.assertEqual(self.labelled().aside.marks, [])

    def test_the_page_holds_what_it_needs(self):
        code, out = quietly("maps", "--work", self.work)
        self.assertEqual(code, 0, out)
        page = (self.work / "maps.html").read_text("utf-8")
        about = json.loads(re.search(r'id="about">(.*?)</script>', page, re.S).group(1))
        self.assertEqual(set(about["aside"]["roots"]), set(computers.DESKS))
        self.assertNotIn("{{", page.split("<script>")[-1][:200])

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_the_page_program(self):
        done = subprocess.run(["node", "--test", str(REPO / "tests" / "aside.test.js")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
