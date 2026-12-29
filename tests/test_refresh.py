"""Listing one folder again: what is gone goes, what is new comes, and nothing else changes."""
import contextlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
from test_reader import run  # noqa: E402
from organize_me import inventory, reader, refresh, scan, work  # noqa: E402

DAY = 1277459190
TEXT = "Letter %s about the boathouse. Nell Harrow wrote it to Ivo Sande, and the kiln and the pond come into it as well. %s"


class Refresh(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.top, self.work = Path(place.name) / "drive", Path(place.name) / "work"
        for n, name in enumerate(("mill/one.txt", "mill/two.txt", "mill/deep/three.txt", "mill/deep/four.txt", "pond/five.txt", "pond/six.txt", "seven.txt")):
            self.put(name, n)
        shutil.copy2(self.top / "mill/one.txt", self.top / "pond/one.txt")             # a copy
        self.assertEqual(run("run", self.top, "--work", self.work, "--pause", "none")[0], 0)
        run("next", "--count", "50", "--worth", "0", "--work", self.work)
        items = [json.loads(line) for line in (self.work / "to-read.txt").read_text("utf-8").partition("Items:\n")[2].splitlines()]
        self.assertEqual(len(items), 7, "copies are read once")
        (self.work / "a.jsonl").write_text("".join(json.dumps({"id": i["id"], "home": "here", "type": "letter", "title": "Letter about the boathouse", "person": "Nell Harrow"}) + "\n" for i in items), "utf-8")
        self.assertIn("Took in 7", run("learn", self.work / "a.jsonl", "--work", self.work)[1])
        self.before = self.state()

    def put(self, name, n, words="It is short."):
        path = self.top / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(TEXT % (n * 11 + 100, words) + " The pond was low and the boats lay dry that week." * (99 + n), "utf-8")
        os.utime(path, (DAY + n * 86400,) * 2)

    def state(self):
        """{path: (number, whether it was read)}"""
        db, read = inventory.connect(self.work), reader.connect(self.work)
        with contextlib.closing(db), contextlib.closing(read):
            known = {r[0] for r in read.execute("SELECT file_id FROM readings")}
            for table in ("opened", "readings", "known"):         # nothing is left of a file that isn't in the list
                self.assertLessEqual({r[0] for r in read.execute("SELECT file_id FROM " + table)}, {r[0] for r in db.execute("SELECT id FROM files")}, table)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM relisted").fetchone()[0] + db.execute("SELECT COUNT(*) FROM dirs WHERE state IN ('again', 'gone', 'pending')").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM files WHERE id NOT IN (SELECT file_id FROM sorted) OR dir_id NOT IN (SELECT id FROM dirs)").fetchone()[0], 0)
            return {r["path"]: (r["id"], r["id"] in known) for r in db.execute("SELECT id, path FROM inventory")}

    def refresh(self, folder, *more, code=0):
        got, out = run("refresh", folder, *more, "--work", self.work, "--pause", "none")
        self.assertEqual(got, code, out)
        return out

    def test_nothing_changed(self):
        self.assertIn("0 files are gone, 0 are new, 0 have changed and 0 only moved", self.refresh(self.top))
        self.assertEqual(self.state(), self.before)

    def test_gone_new_and_changed(self):
        (self.top / "mill/two.txt").unlink()
        shutil.rmtree(self.top / "mill/deep")
        self.put("mill/new/eight.txt", 8)
        self.put("mill/one.txt", 0, "Now it is much longer than it was.")
        self.put("pond/nine.txt", 9)
        self.assertIn("3 files are gone, 1 are new, 1 have changed", self.refresh(self.top / "mill"))
        now = self.state()
        self.assertEqual(set(now), {"mill/one.txt", "mill/new/eight.txt", "pond/one.txt", "pond/five.txt", "pond/six.txt", "seven.txt"}, "only the named folder is compared")
        self.assertEqual({p: v for p, v in now.items() if p in ("pond/five.txt", "pond/six.txt", "seven.txt")}, {p: v for p, v in self.before.items() if p in ("pond/five.txt", "pond/six.txt", "seven.txt")})
        self.assertEqual((now["mill/one.txt"][1], now["pond/one.txt"][1]), (False, True), "the copy that didn't change takes over what was read")
        self.assertEqual(run("share", "--work", self.work)[0], 0)
        self.assertEqual(run("undo", "--work", self.work)[0], 0)
        self.state()

    def test_a_folder_was_zipped_and_deleted(self):
        shutil.rmtree(self.top / "mill")
        (self.top / "mill.zip").write_bytes(b"PK" + b"\1\2" * 900)
        shutil.rmtree(self.top / "pond")             # not looked for, so not noticed... but its name is
        said = self.refresh(self.top / "mill")
        self.assertIn("not on the disk any more", said)
        self.assertEqual(set(self.state()), {"mill.zip", "seven.txt"})

    def test_flat_opens_no_listed_folder(self):
        self.put("mill/ten.txt", 10)
        self.put("eleven.txt", 11)
        self.put("fresh/twelve.txt", 12)
        self.assertIn("0 files are gone, 2 are new", self.refresh(self.top, "--flat"))
        self.assertEqual(set(self.state()) - set(self.before), {"eleven.txt", "fresh/twelve.txt"})

    def test_what_moved_keeps_what_is_known(self):
        (self.top / "mill").rename(self.top / "old mill")
        self.assertIn("0 files are gone, 0 are new, 0 have changed and 4 only moved", self.refresh(self.top))
        self.assertEqual(self.state(), {("old " + p if p.startswith("mill") else p): v for p, v in self.before.items()})

    def test_a_clock_that_was_changed_is_no_change(self):
        for path in self.top.rglob("*.txt"):
            os.utime(path, (path.stat().st_mtime + 3600,) * 2)
        self.assertIn("0 files are gone, 0 are new, 0 have changed", self.refresh(self.top))

    def test_marks_answers_and_closed_folders_stay(self):
        (self.work / "answers.jsonl").write_text(json.dumps({"folder": "pond", "answer": "theirs", "reason": "from the library"}) + "\n", "utf-8")
        self.assertEqual(run("answer", self.work / "answers.jsonl", "--by", "person", "--work", self.work)[0], 0)
        run("allow", "pond", "--who", "nobody", "--work", self.work)
        (self.top / "mill/one.txt").unlink()
        self.put("pond/new.txt", 20)
        self.refresh(self.top)
        with contextlib.closing(inventory.connect(self.work)) as db:
            self.assertEqual({r[0] for r in db.execute("SELECT answer FROM inventory WHERE folder = 'pond'")}, {"theirs"})
        self.assertFalse(self.state()["pond/one.txt"][1], "a copy in a closed folder takes nothing over")

    def test_the_drive_is_away(self):
        self.top.rename(self.top.with_name("away"))
        self.assertIn("not reachable", self.refresh(self.top, code=3))
        self.top.mkdir()
        self.assertIn("not reachable", self.refresh(self.top, code=3))
        self.top.rmdir()
        self.top.with_name("away").rename(self.top)
        self.assertEqual(self.state(), self.before)

    def test_killed_while_it_drops_what_is_gone(self):
        (self.top / "mill/one.txt").unlink()
        real = refresh.closed.forget
        for fails in (lambda *a, **k: 1 / 0, lambda *a, **k: (real(*a, **k), 1 / 0)):           # before and after the readings are saved
            with mock.patch.object(refresh.closed, "forget", fails), self.assertRaises(ZeroDivisionError):
                run("refresh", self.top, "--work", self.work, "--pause", "none")
        self.assertIn("Going on where it was stopped", self.refresh(self.top))
        now = self.state()
        self.assertEqual((set(self.before) - set(now), now["pond/one.txt"][1]), ({"mill/one.txt"}, True))
        self.assertIn("0 files are gone", self.refresh(self.top), "and then from the start")

    def test_what_can_not_be_listed_again(self):
        self.assertIn("is not in the list", self.refresh(self.work, code=1))
        with contextlib.closing(inventory.connect(self.work, write=True)) as db:
            db.execute("UPDATE dirs SET state = 'skipped', why = 'a reason' WHERE path = 'pond'")
            db.commit()
        self.assertIn("was left out of the list: a reason", self.refresh(self.top / "pond", code=1))

    def test_stopped_at_every_step(self):
        (self.top / "mill/two.txt").unlink()
        (self.top / "pond/six.txt").rename(self.top / "mill/six.txt")
        self.put("mill/deep/three.txt", 2, "It was changed.")
        self.put("fresh/twelve.txt", 12)
        shutil.copytree(self.work, self.work.with_name("whole"))
        whole, self.work = self.work, self.work.with_name("whole")
        self.refresh(self.top)
        want, self.work = self.state(), whole
        stops = 0
        while True:
            job = work.Job(self.work, "refresh", say=lambda *_: None, pause="none")
            steps, real = [0], job.check

            def check(*words):
                steps[0] += 1
                if steps[0] == 5:              # a little further each time, and never to the end at once
                    job.asked = True
                real(*words)
            job.check = check
            try:
                with job:
                    root = refresh.begin(job, str(self.top))          # the same command each time
                    scan.scan(job, root)
                break
            except work.Stopped:
                stops += 1
            self.assertLess(stops, 50)
        self.assertGreater(stops, 0)
        self.assertEqual(run("run", "--work", self.work, "--pause", "none")[0], 0)
        self.assertEqual(self.state(), want)


if __name__ == "__main__":
    unittest.main()
