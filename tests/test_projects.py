"""A software project beside a person's own files. Everything is invented."""
import contextlib
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import contents as invented  # noqa: E402
from organize_me import inventory, projects, reader  # noqa: E402
from organize_me.facets import facts  # noqa: E402
from test_reader import run  # noqa: E402

DAY = datetime.datetime(2019, 5, 4, 14, 0)
PAGE = "<html><title>moss.h</title><body><p>Go to the documentation of this file.</p><p>#pragma once</p><p>Counts how many mosses grow on a stone, and how fast they grow there.</p></body></html>"


class Desk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        place = tempfile.TemporaryDirectory()
        cls.addClassCleanup(place.cleanup)
        cls.top, cls.work = Path(place.name) / "desk", Path(place.name) / "work"
        for path, text in {"moss-map/package.json": "{}", "moss-map/src/main.js": "let a = 1", "moss-map/.git/HEAD": "ref: refs/heads/main", "moss-map/static/dist/globe/globe.js": "x",
                           "moss-map/build/index.html": "<p>built</p>", "moss-map/docs/html/moss_8h_source.html": PAGE, "moss-map/docs/html/stones.html": PAGE,
                           "stone-count/Cargo.toml": "[package]", "stone-count/target/notes.txt": "made", "stone-count/target/debug/deps/x.d": "x",
                           "house/build/plan of the shed.txt": "The shed is three metres wide and stands behind the pear tree.", "house/dist/list.txt": "Pears for the neighbours and their children.",
                           "package.json": "{}", "build/letter to the council.txt": "The path behind our house is flooded every spring.",
                           "papers/LumenPaint/Set-up.exe": "x", "papers/LumenPaint/payloads/LumenCore/core.msi": "x", "papers/LumenPaint/payloads/LumenCore/legal/terms of sale.html": "<p>You may use the brushes on two computers and no more than that.</p>",
                           "papers/tideplan/setup.exe": "x", "papers/tideplan/data1.cab": "x", "papers/tideplan/setup.ini": "x", "papers/tideplan/docs/tour.txt": "Tideplan shows when the tide turns in each harbour you choose.",
                           "papers/tideplan/letter to Osk.doc": "Dear Osk, the boat is dry now.", "papers/chessmate/chessmate.exe": "x", "papers/chessmate/unins000.exe": "x", "papers/chessmate/board.dll": "x", "papers/chessmate/openings.txt": "e4 e5",
                           "papers/wedding disc/autorun.inf": "x", "papers/wedding disc/setup.exe": "x", "papers/wedding disc/viewer.cab": "x", "papers/wedding disc/photos/the cake.jpg": "x",
                           "downloads/setup.exe": "x", "downloads/a.cab": "x", "downloads/b.msi": "x", "downloads/speech for Ada.txt": "Dear Ada, dear guests, we met by the pond."}.items():
            cls.write(path, text.encode())
        for n in range(4):
            cls.write("moss-map/static/dist/globe/tiles/%d.jpg" % n, b"tile%d" % n)
            cls.write("moss-map/static/samples/IMG_000%d.jpg" % n, b"sample%d" % n)
            cls.write("downloads/%d.jpg" % n, b"web%d" % n)
            for folder, camera in (("lake", ("Canon", "PowerShot A620")), ("moss-map/field", ("Canon", "PowerShot A620")), ("shop", ("", ""))):
                path = cls.top / folder / ("%d.jpg" % (n + 100))
                path.parent.mkdir(parents=True, exist_ok=True)
                invented.jpg(path, DAY + datetime.timedelta(minutes=n), (57.4, -6.2), camera)
                with open(path, "ab") as file:
                    file.write(str(path).encode())
        for n in range(12):
            cls.write("moss-map/fixtures/moss growth %d.dat" % n, b"%d" % n)
            cls.write("kiln/kiln temps %d.dat" % n, b"k%d" % n)
        for path in cls.top.rglob("*"):
            os.utime(path, (1556978400, 1556978400))
        for step in (("run", cls.top, "--pause", "none", "--timezone", "UTC"), ("taken",), ("describe", "--count", "100"), ("share",)):
            code, out = run(*step, "--work", cls.work)
            assert code == 0, out
        db = inventory.connect(cls.work)
        cls.id = {r["path"]: r["id"] for r in db.execute("SELECT id, path FROM inventory")}
        cls.answer = dict(db.execute("SELECT i.path, s.answer FROM sorted s JOIN inventory i ON i.id = s.file_id"))
        cls.why = dict(db.execute("SELECT i.path, r.rule FROM sorted s JOIN inventory i ON i.id = s.file_id JOIN reasons r ON r.id = s.reason_id"))
        db.close()
        cls.known = facts.load(cls.work)

    @classmethod
    def write(cls, path, data):
        path = cls.top / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def said(self, path):
        return {f: v[0] for f, v in self.known.get(self.id[path], {}).items() if f in ("title", "description", "date")}

    def test_what_a_build_wrote_is_set_aside(self):
        for path in ("moss-map/static/dist/globe/globe.js", "moss-map/static/dist/globe/tiles/0.jpg", "moss-map/build/index.html", "stone-count/target/notes.txt"):
            self.assertEqual((self.answer[path], self.why[path]), ("theirs", "build output"), path)
        for path in ("moss-map/src/main.js", "house/build/plan of the shed.txt", "house/dist/list.txt"):
            self.assertNotEqual(self.why[path], "build output", path)

    def test_installers_and_programs_are_set_aside_wherever_they_lie(self):
        for path, why in (("papers/LumenPaint/payloads/LumenCore/legal/terms of sale.html", "unpacked installer"), ("papers/tideplan/docs/tour.txt", "unpacked installer"), ("papers/chessmate/openings.txt", "program folder")):
            self.assertEqual((self.answer[path], self.why[path]), ("theirs", why), path)
        for path in ("papers/tideplan/letter to Osk.doc", "papers/wedding disc/photos/the cake.jpg", "downloads/speech for Ada.txt"):
            self.assertNotEqual(self.answer[path], "theirs", path)

    @unittest.skipUnless(shutil.which("git"), "git writes the list that is read here")
    def test_what_git_keeps_was_not_built(self):
        with tempfile.TemporaryDirectory() as place:
            top, other = Path(place) / "desk", Path(place) / "work"
            for version in "24":
                home = top / ("fern" + version)
                for path in ("package.json", "build/recipe.txt", "build/more/steps.txt", "dist/out.js", "src/a.js", "src/build/hand.txt", "Zoo/\u00e9t\u00e9 " + "long " * 40 + "/x.txt"):
                    (home / path).parent.mkdir(parents=True, exist_ok=True)
                    (home / path).write_text(path + version, "utf-8")
                for words in (("init", "-q"), ("update-index", "--index-version", version), ("add", "--", "package.json", "build/more/steps.txt", "src", "Zoo"), ("add", "-N", "build/recipe.txt")):
                    subprocess.run(["git", "-C", str(home), *words], check=True, capture_output=True)
                index = (home / ".git/index").read_bytes()
                self.assertEqual(projects.tracked(index), ["build", "src/build"])
                for cut in range(0, len(index), 11):
                    with contextlib.suppress(ValueError, IndexError):
                        projects.tracked(index[:cut])
            home = top / "fern2"
            git = lambda *words: subprocess.run(["git", "-C", str(home), "-c", "user.name=x", "-c", "user.email=x@example.org", "-c", "commit.gpgsign=false", *words], check=True, capture_output=True)  # noqa: E731
            git("add", "build")
            git("commit", "-qm", "x")
            git("worktree", "add", "-qb", "fern", str(top / "copy of fern"))
            git("worktree", "add", "-q", str(home / ".claude/worktrees/ivy"))
            for copy in (top / "copy of fern", home / ".claude/worktrees/ivy"):
                (copy / "dist").mkdir()
                (copy / "dist/out.js").write_text("made again")
            self.assertEqual(run("run", top, "--pause", "none", "--work", other)[0], 0)
            made = ["copy of fern/dist/out.js", "fern2/.claude/worktrees/ivy/dist/out.js", "fern2/dist/out.js", "fern4/dist/out.js"]
            db = inventory.connect(other, write=True)
            built = "SELECT i.path FROM sorted s JOIN inventory i ON i.id = s.file_id JOIN reasons r ON r.id = s.reason_id WHERE r.rule = 'build output' ORDER BY i.path"
            self.assertEqual([r[0] for r in db.execute(built)], made)
            db.execute("DELETE FROM looked")             # a list from before git's own was read
            db.commit()
            db.close()
            for step in ("sort", "look", "sort"):
                self.assertEqual(run(step, "--work", other)[0], 0)
            db = inventory.connect(other)
            self.assertEqual([r[0] for r in db.execute(built)], made)
            db.close()

    def test_an_installer_is_surer_than_an_answer_by_claude(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(run("run", self.top, "--pause", "none", "--work", other)[0], 0)
            said = Path(other) / "said.jsonl"
            for who, answer in (("claude", "theirs"), ("person", "mine")):
                said.write_text(json.dumps({"folder": "papers/tideplan", "names": "*", "answer": "mine", "reason": "Papers on tides"}) + "\n", "utf-8")
                self.assertEqual(run("answer", said, "--by", who, "--work", other)[0], 0)
                with contextlib.closing(inventory.connect(other)) as db:
                    found = dict(db.execute("SELECT i.path, s.answer FROM sorted s JOIN inventory i ON i.id = s.file_id"))
                self.assertEqual((found["papers/tideplan/docs/tour.txt"], found["papers/tideplan/letter to Osk.doc"]), (answer, "mine"), who)

    def test_the_person_can_say_otherwise(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(run("run", self.top, "--pause", "none", "--work", other)[0], 0)
            db = inventory.connect(other)
            root = db.execute("SELECT id FROM roots").fetchone()[0]
            db.close()
            for folder, answer in (("stone-count", "theirs"), ("stone-count/target", "mine")):
                said = Path(other) / "said.jsonl"
                said.write_text(json.dumps({"root": root, "folder": folder, "answer": "mine", "confidence": 1, "reason": "I say so."}) + "\n", "utf-8")
                code, out = run("answer", said, "--by", "person", "--work", other)
                self.assertEqual(code, 0, out)
                db = inventory.connect(other)
                self.assertEqual(db.execute("SELECT s.answer FROM sorted s JOIN inventory i ON i.id = s.file_id WHERE i.path = 'stone-count/target/notes.txt'").fetchone()[0], answer, folder)
                db.close()

    def test_pictures_of_software_are_no_photo_series(self):
        for path in ("moss-map/static/dist/globe/tiles/2.jpg", "moss-map/static/samples/IMG_0002.jpg", "downloads/2.jpg", "shop/102.jpg"):
            self.assertEqual(self.said(path), {}, path)
        for folder in ("lake", "moss-map/field"):
            self.assertEqual(self.said(folder + "/102.jpg"), {"title": "Photo, 3 of 4", "description": "Photo 3 of 4 dated 4 May 2019."}, folder)

    def test_numbered_files_of_a_program_keep_their_names(self):
        self.assertEqual(self.said("moss-map/fixtures/moss growth 3.dat"), {})
        self.assertEqual(self.said("kiln/kiln temps 3.dat")["title"], "kiln temps 3")

    def test_generated_pages(self):
        for name in ("moss_8h_source.html", "stones.html"):
            self.assertEqual(self.said("moss-map/docs/html/" + name), {}, name)
        code, _ = run("describe", "--claude", "100", "--work", self.work)
        self.assertNotIn("html", (self.work / "to-read.txt").read_text("utf-8").partition("Items:")[2])


if __name__ == "__main__":
    unittest.main()
