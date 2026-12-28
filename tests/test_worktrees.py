"""Working copies that Claude Code makes, package folders inside projects, and a run that opens nothing. Invented files only."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tidy  # noqa: E402
from test_aside import Facets, labels, quietly  # noqa: E402
from organize_me import inventory, read  # noqa: E402
from organize_me.maps import build  # noqa: E402

LONG_AGO, MADE = 1.6e9, 1.7e9


class Projects(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base)
        self.home, self.work = self.base / "home", self.base / "work"

    def put(self, name, text="same", when=LONG_AGO):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        os.utime(path, (when, when))

    def copy(self, top, project="boat"):
        """A working copy with one file of each sort."""
        for name, text in (("app.py", "same"), ("src/hull.py", "same"), ("src/sail.py", "same"), ("src/mast.py", "old")):
            self.put("%s/%s" % (project, name), text)
        self.put(top + "/.git", "gitdir: elsewhere", MADE)
        self.put(top + "/app.py", when=MADE + 3)
        self.put(top + "/src/hull.py", when=MADE + 9000)        # changed later, and by chance of the same size
        self.put(top + "/src/sail.py", when=LONG_AGO)
        self.put(top + "/src/mast.py", "newer", MADE + 3)
        self.put(top + "/src/keel.py", "only here", MADE + 3)
        self.put(top + "/node_modules/left/index.js", when=MADE + 9000)

    def run_it(self, *more):
        code, out = quietly("run", self.home, "--work", self.work, "--pause", "none", *more)
        self.assertEqual(code, 0, out)
        return out

    def answer(self, *answers, by="claude"):
        lines = self.base / "answers.jsonl"
        lines.write_text("\n".join(json.dumps(dict({"reason": "Told."}, **a)) for a in answers))
        code, out = quietly("answer", lines, "--by", by, "--work", self.work)
        self.assertEqual(code, 0, out)

    def found(self, under=""):
        db = inventory.connect(self.work)
        try:
            return {r["path"][len(under):]: (r["answer"], r["rule"]) for r in db.execute("SELECT path, answer, rule FROM inventory") if r["path"].startswith(under)}
        finally:
            db.close()

    SORTED = {".git": ("theirs", "working copy"), "app.py": ("theirs", "working copy"), "src/sail.py": ("theirs", "working copy"), "src/hull.py": ("unsure", "working copy"),
              "src/mast.py": ("unsure", "working copy"), "src/keel.py": ("unsure", "working copy"), "node_modules/left/index.js": ("theirs", "packages")}

    def test_a_working_copy_is_held_against_its_project(self):
        self.copy("boat/.claude/worktrees/brave-fox")
        out = self.run_it()
        self.assertEqual(self.found("boat/.claude/worktrees/brave-fox/"), self.SORTED)
        self.assertIn("boat/.claude/worktrees/brave-fox: 1 not in the project, 1 of another size, 1 changed later", out)
        self.assertEqual(out.count("Claude Code made 1 working copies"), 1)
        found = labels.label_inventory(self.work, Facets({"facets": []}))
        self.assertIn("Working copies of your projects", build.build(found))

    def test_an_answer_for_the_project_does_not_reach_its_copies_and_packages(self):
        self.copy("boat/.claude/worktrees/brave-fox")
        self.put("boat/node_modules/right/index.js")
        self.put("boat/pods/whale.txt")
        self.run_it()
        self.answer({"folder": "boat", "answer": "mine"})
        found = self.found("boat/")
        self.assertEqual((found["app.py"], found["pods/whale.txt"], found["node_modules/right/index.js"]), (("mine", "claude"), ("mine", "claude"), ("theirs", "packages")))
        self.assertEqual(self.found("boat/.claude/worktrees/brave-fox/"), self.SORTED)
        self.answer({"folder": "boat/node_modules/right", "answer": "mine"}, by="person")
        self.assertEqual(self.found("boat/")["node_modules/right/index.js"], ("mine", "person"))
        self.answer({"folder": "boat/.claude/worktrees/brave-fox", "answer": "theirs"})
        self.assertEqual(self.found("boat/.claude/worktrees/brave-fox/")["src/keel.py"], ("theirs", "claude"))
        self.answer({"folder": "boat/.claude/worktrees/brave-fox", "answer": "forget"})
        self.assertEqual(self.found("boat/.claude/worktrees/brave-fox/"), self.SORTED)

    def test_copies_that_lie_beside_each_other_in_one_folder(self):
        self.copy(".claude-worktrees/boat/brave-fox")
        self.run_it()
        self.assertEqual({v for k, v in self.found(".claude-worktrees/boat/brave-fox/").items() if k.endswith(".py")}, {("unsure", "working copy")})   # its project isn't known
        self.put("boat/.git/worktrees/brave-fox/HEAD")
        shutil.rmtree(self.work)
        self.run_it()
        self.assertEqual(self.found(".claude-worktrees/boat/brave-fox/"), self.SORTED)

    def test_the_listed_folder_is_the_project_itself(self):
        self.copy("boat/.claude/worktrees/brave-fox")
        self.home = self.home / "boat"
        self.run_it()
        self.assertEqual(self.found(".claude/worktrees/brave-fox/"), self.SORTED)

    def test_names_only_opens_no_file(self):
        body = "The same words in two files. " * 4000
        self.put("Letters/One.docx", body)
        self.put("Letters/Two.docx", body)
        self.put("boat/.git/config", "[remote]")
        with mock.patch.object(read, "pieces", side_effect=AssertionError("opened")):
            out = self.run_it("--names-only")
        self.assertIn("No file was opened. `run` without --names-only would open up to 2 files", out)
        self.assertEqual(self.found()["Letters/One.docx"][0], "mine")
        self.run_it()
        db = inventory.connect(self.work)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM copies").fetchone()[0], 2)
        db.close()


class Tidy(unittest.TestCase):
    def test_a_killed_run_is_cleaned_up_by_the_next_and_a_going_one_is_left(self):
        top = Path(tempfile.mkdtemp()) / "runs"
        code = "import sys, time; sys.path.insert(0, %r); import tidy, pathlib; f, end = tidy.start(pathlib.Path(%r)); (f / 'big').write_text('x'); print(f, flush=True); time.sleep(60)"
        runs = [subprocess.Popen([sys.executable, "-c", code % (str(Path(tidy.__file__).parent), str(top))], stdout=subprocess.PIPE, text=True) for _ in range(2)]
        folders = [Path(r.stdout.readline().strip()) for r in runs]
        runs[0].kill()
        runs[0].wait()
        time.sleep(0.2)
        mine, end = tidy.start(top)
        self.assertEqual((folders[0].exists(), (folders[1] / "big").exists()), (False, True))
        end()
        self.assertFalse(mine.exists())
        runs[1].kill()
        for r in runs:
            r.wait()
            r.stdout.close()


if __name__ == "__main__":
    unittest.main()
