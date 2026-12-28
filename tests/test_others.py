"""Folders are looked over by name before Claude reads anything of them. All names are invented."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]
import tidy  # noqa: E402,F401
from organize_me import others  # noqa: E402
from organize_me.facets import facts  # noqa: E402
from test_reader import run  # noqa: E402
from test_records import Steps  # noqa: E402

TEXT = "The %s stands by the water, and the wind has turned it a little every winter since it was put there by %s neighbours."
FILES = {"shed/1.txt": "boathouse", "shed/2.txt": "windlass", "Essays to grade/3.txt": "lighthouse", "Essays to grade/late/4.txt": "weathercock", "film reviews/5.txt": "carousel",
         "fireworks/6.txt": "gazebo", "fireworks/old/7.txt": "sundial", "cards/cv osk.txt": "birdbath", "cards/8.txt": "beehive"}


class Look(unittest.TestCase):
    go, ids = Steps.go, Steps.ids

    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.top, self.work = Path(place.name) / "desk", Path(place.name) / "work"
        for n, (name, word) in enumerate(FILES.items(), 3):
            path = self.top / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(TEXT % (word, "n" * n), "utf-8")
        self.go("run", self.top, "--pause", "none", "--timezone", "UTC")
        self.go("describe", "--count", "100")

    def ask(self, *words):
        code, said = run(*(words or ("describe", "--claude", "100")), "--work", self.work, look_over=False)
        self.assertEqual(code, 0, said)
        return said, {w for w in FILES.values() if w in (self.work / "to-read.txt").read_text("utf-8")}

    def folders(self):
        return {f["folder"]: f for f in map(json.loads, (self.work / others.LIST).read_text("utf-8").partition("Folders:\n")[2].splitlines())}

    def tell(self, *answers):
        path = self.top.parent / "said.jsonl"
        path.write_text("".join(json.dumps(a) + "\n" for a in answers), "utf-8")
        return self.go("describe", path)

    def test_nothing_goes_out_before_the_names_were_looked_at(self):
        said, words = self.ask()
        self.assertIn("7 folders are listed", said)
        self.assertEqual(words, set())
        found = self.folders()
        self.assertEqual({f: x.get("sign") for f, x in found.items()}, {"shed": None, "Essays to grade": "to grade", "Essays to grade/late": "to grade", "film reviews": "reviews", "fireworks": None, "fireworks/old": None, "cards": None})

    def test_answers(self):
        self.ask()
        found, ids = self.folders(), self.ids()
        self.assertEqual([x["id"] for x in found["cards"]["look"]], [ids["cards/cv osk.txt"]])
        said = self.tell({"folder": "shed", "answer": "go"}, {"folder": "Essays to grade", "answer": "go"}, {"folder": "film reviews", "answer": "go", "why": "of films"}, {"folder": "cards", "answer": "go"},
                         {"folder": "nowhere", "answer": "go"})
        self.assertIn("no file waits in nowhere", said)
        self.assertIn('"Essays to grade", 1 files: its name has "to grade"', said)
        self.assertIn('1 single files in "cards", such as cv osk.txt', said)
        self.assertEqual(self.ask()[1], set(), "two folders have no answer yet")
        self.assertEqual(set(self.folders()), {"fireworks", "fireworks/old"}, "what lies below a held folder is held")
        self.tell({"folder": "fireworks", "answer": "go"}, {"folder": "fireworks/old", "answer": "hold", "why": "of a colleague"})
        go = {"boathouse", "windlass", "carousel", "gazebo", "beehive"}
        self.assertEqual(self.ask()[1], go)
        self.assertEqual(self.ask("next", "--count", "20", "--worth", "0")[1], go)
        self.assertIn("4 are held back from Claude", self.go("describe"))
        self.assertIn("weathercock", facts.load(self.work)[ids["Essays to grade/late/4.txt"]]["description"][0], "code still describes it")
        self.go("allow", "", "--who", "claude")
        self.assertEqual(self.ask()[1], go, "a word for everything names no such folder")
        self.go("allow", "Essays to grade", "--who", "claude")
        self.go("allow", "cards", "--who", "claude")
        self.assertEqual(self.ask()[1], go | {"lighthouse", "weathercock", "birdbath"})

    def test_the_other_way_to_a_packet(self):
        said, words = self.ask("next", "--count", "20", "--worth", "0")
        self.assertIn("No file is given to Claude yet", said)
        self.assertEqual(words, set())

    def test_a_refused_packet_is_not_sent_again(self):
        self.go("describe", "--claude", "100")
        reply = self.top.parent / "reply.json"
        reply.write_text(json.dumps({"result": "API Error: this request appears to violate our Usage Policy", "is_error": True}), "utf-8")
        code, said = run("learn", reply, "--work", self.work)
        self.assertEqual((code, "describe --refused" in said), (1, True), said)
        self.assertEqual(run("describe", "--refused", "nowhere", "--work", self.work)[0], 1)
        self.assertIn("2 files of that packet are left to code. The other 7 wait", self.go("describe", "--refused", "fireworks"))
        self.assertEqual(self.ask()[1], set(FILES.values()) - {"gazebo", "sundial"})
        self.go("allow", "fireworks", "--who", "claude")
        self.assertNotIn("gazebo", self.ask()[1])
        self.assertIn("gazebo", facts.load(self.work)[self.ids()["fireworks/6.txt"]]["description"][0])
        self.assertIn("7 files of that packet are left to code. The other 0 wait", self.go("describe", "--refused", "shed"))
        self.assertEqual(self.ask()[1], set(), "a file is in two refused packets at most")


class Names(unittest.TestCase):
    def test_signs(self):
        for name in ("Peer reviews", "PeerReviews", "job_applications", "a/Personnel", "Clients 2004", "Travel agencies", "student papers", "HR"):
            self.assertTrue(others.sign(name), name)
        for name in ("clients/garden", "Threshold", "Chair", "Stafford", "previews", "letters", "cvstools"):
            self.assertFalse(others.sign(name), name)


if __name__ == "__main__":
    unittest.main()
