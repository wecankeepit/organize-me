"""Chooses every map of invented people as a person would, with the page's own scripts, and reads each saved description back. open_page.js stands in for the browser. Everything is invented."""
import contextlib
import csv
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import drives  # noqa: E402
import people  # noqa: E402
import speeds  # noqa: E402
from organize_me.facets import labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402
from organize_me.maps import build  # noqa: E402

OWN = "#group=when:2,kind:2&size=size"          # an arrangement that somebody dragged together
SETS = {
    "three drives": drives.build,
    "a tower": lambda work: speeds.build("tower", work),          # one of its drives would gain from another format
    "retired": lambda work: people.build("retired", work),
}


@unittest.skipUnless(shutil.which("node"), "needs Node")
class Choosing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory()
        cls.labelled, cls.maps, runs = {}, {}, {}
        with ThreadPoolExecutor() as pool:
            for name, make in SETS.items():
                work = Path(cls.home.name) / name
                work.mkdir()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    make(work)
                    at = work / "facets.json"
                    got = cls.labelled[name] = labels.label_inventory(work, Facets.load(at) if at.exists() else Facets({"facets": []}))
                    cls.maps[name] = build.gallery(got)
                    (work / "maps.html").write_text(build.build(got), encoding="utf-8")
                runs[name] = pool.submit(subprocess.run, ["node", str(REPO / "tests" / "open_page.js"), str(work / "maps.html"), str(work), OWN], capture_output=True, text=True, encoding="utf-8", timeout=300)
        cls.runs = {name: run.result() for name, run in runs.items()}
        cls.said = {name: [json.loads(line) for line in run.stdout.splitlines()] for name, run in cls.runs.items()}

    @classmethod
    def tearDownClass(cls):
        cls.home.cleanup()

    def test_every_map_opens_and_the_ones_to_want_can_be_saved(self):
        for name, run in self.runs.items():
            with self.subTest(name):
                self.assertEqual(run.returncode, 0, run.stderr)
                # The page itself gives words to maps without a name, and adds those of single folders.
                names = [m["name"] for m in self.maps[name] if m["name"]]
                self.assertEqual([x["map"] for x in self.said[name] if x["map"] in names], names)
                self.assertGreater(len(self.said[name]), len(self.maps[name]))
            about_today = {m["name"] for m in self.maps[name] if m.get("now") or m["part"] == build.COPIES}
            for x in self.said[name]:
                with self.subTest(name, map=x["map"]):
                    self.assertNotIn("error", x)
                    self.assertEqual(x["chosen"], x["map"] not in about_today)
                    self.assertEqual("zip" in x, x["chosen"])

    def test_the_sets_have_every_kind_of_map(self):
        some = [m for maps in self.maps.values() for m in maps]
        for kind in ("keeping", "reformat"):
            self.assertTrue(any(m.get(kind) for m in some), kind)
        self.assertTrue(any(m["path"][0][0] == "pace" for m in some))
        self.assertTrue(any(x.get("button") == "Choose this for this folder only" for said in self.said.values() for x in said))

    def test_each_saved_file_tells_of_every_file_once(self):
        read = 0
        for name, said in self.said.items():
            for x in said:
                if "zip" in x:
                    read += 1
                    with self.subTest(name, map=x["map"]):
                        self.check(self.labelled[name], x)
        self.assertTrue(read)

    def check(self, labelled, said):
        with zipfile.ZipFile(said["zip"]) as z:
            self.assertIsNone(z.testzip())
            start = z.read("START HERE.md").decode("utf-8")
            lists = {n: list(csv.DictReader(io.StringIO(z.read(n).decode("utf-8"), newline=""))) for n in z.namelist() if n.endswith(".csv")}
        self.assertIn("# How I want my files to be: %s\n" % said["title"], start)
        for word in ("undefined", "NaN", "[object", "null"):
            self.assertNotIn(word, start)
        for n in lists:
            self.assertIn("`%s`" % n, start)
        copies = said["title"] == "Originals, backup, selection"
        where = labelled.facet("where")
        inside = {}
        for i, v in enumerate(labelled.codes["where"]):
            while v:
                inside.setdefault(v, []).append(i)
                v = where.parents[v]
        told, targets = [], []
        for n, rows in lists.items():
            for r in rows:
                if n == "changes.csv":
                    targets.append((r["then_on"], r["then_folder"].casefold(), r["then_name"].casefold()))
                whole, number = r["number"][0] == "w", int(r["number"].lstrip("w"))
                if not whole:
                    self.assertEqual((labelled.broken.get(number - 1, labelled.names[number - 1]), labelled.size[number - 1]), (r["today_name"], int(r["bytes"])))
                if not (copies and n == "changes.csv"):          # there the file stays, and this is one more
                    told += inside[number] if whole else [number - 1]
        self.assertEqual(len(targets), len(set(targets)), "two files in one place")
        self.assertEqual(len(told), len(set(told)), "a file is in two rows")
        left = [labelled.names[i] for i in set(range(len(labelled))) - set(told) if not labelled.secret[i]]
        self.assertEqual(left, [], "in no list")


if __name__ == "__main__":
    unittest.main()
