"""Claude looks over the names of folders before a copy in a cloud counts as looked over, and the person decides about the doubtful ones. Everything is invented."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import drives as example  # noqa: E402
from test_aside import quietly  # noqa: E402
from organize_me import cloudlook, inventory, keeping, offline, power  # noqa: E402
from organize_me.facets import labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402
from organize_me.maps import build  # noqa: E402

FILES = ["Kites/budget.xlsx", "Kites/passport.pdf", "Boats/Album Artwork/Cache/7A/01/one.itc", "Boats/Album Artwork/Cache/7A/02/two.itc", "Kites/plan.docx", "Kites/box kite.jpg", "Matters/Harbor vs Mill/letter.docx", "Matters/note.docx", "Songs/tide.docx"]


class Look(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work)
        example.build(self.work, [(example.SPARE, n, 80001 + k, 1430000000, "mine") for k, n in enumerate(FILES)] + [(example.CLOUD, "CV Mira.docx", 90001, 1430000000, "mine")])
        self.db = inventory.connect(self.work, write=True)
        self.addCleanup(self.db.close)
        power.plan(self.db, example.CLOUD, "5 TB", "100 GB")

    def ask(self, *what):
        code, out = quietly("for-cloud", *what, "--work", self.work)
        return code, out, (self.work / cloudlook.LIST).read_text("utf-8")

    def answer(self, *lines):
        path = self.work / "answers.jsonl"
        path.write_text("\n".join(json.dumps(x) for x in lines), "utf-8")
        return self.ask(path)

    def goes(self):
        found = labels.label_inventory(self.work, Facets({"facets": []}))
        k, where = found.keeping, found.facet("where")
        path = lambda v: (path(k["parents"][v]) if k["parents"][v] else ()) + (k["names"][v],)  # noqa: E731
        self.found = found
        return {"/".join((*where.path(found.codes["where"][i])[1:], found.names[i])): path(v)[1] for i, v, s in zip(k["files"], k["spots"], k["states"]) if s == keeping.PLANNED and path(v)[0] == keeping.BACKUP}

    word = staticmethod(lambda text: re.search(r"The word: (\w+)", text)[1])
    number = staticmethod(lambda text, name: int(re.search(r"(\d+)\. %s \|" % re.escape(name), text)[1]))

    def test_a_look_and_the_persons_word(self):
        code, out, text = self.ask()
        self.assertEqual(code, 0, out)
        self.assertIn("Read their names", out)
        self.assertIn("plan.docx; box kite.jpg", text)
        code, out, text = self.answer({"folder": self.number(text, "Kites")})
        self.assertNotEqual(code, 0, "the last line is missing")
        self.assertIn("Nothing was saved", out)
        code, out, text = self.answer({"path": "%s/Matters" % next(n for n in ("invented, SPARE DISK", "SPARE DISK") if n in text), "why": "court papers"}, {"looked": self.word(text)})
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'has been looked over[^"]*groups')
        self.assertRegex(out, r'\n- Budgets, tax and money \(money\): \d+ files in \d+ folders')
        self.assertRegex(out, r'\n- Law, courts and family matters \(law\): 2 files in 1 folder, such as "[^"]*Matters"')
        self.assertIn('Matters" | 2 | court papers', (self.work / cloudlook.ASK).read_text("utf-8"))
        go = self.goes()
        self.assertEqual({go["Matters/note.docx"], go["Matters/Harbor vs Mill/letter.docx"]}, {keeping.OFFLINE})
        self.assertEqual((go["Songs/tide.docx"], cloudlook.waiting(self.found)), (example.CLOUD, {}))
        offline.say(self.db, "Matters", "yes")
        self.assertEqual((self.goes()["Matters/note.docx"], cloudlook.waiting(self.found)), (example.CLOUD, {}), "the person's yes counts as a look")
        self.assertNotIn("Matters", quietly("for-cloud", "--work", self.work)[1])

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_the_description_says_whether_the_folders_were_looked_over(self):
        def start():
            self.goes()
            page = self.work / "maps.html"
            page.write_text(build.build(self.found), "utf-8")
            done = subprocess.run(["node", str(REPO / "tests" / "open_page.js"), str(page), str(self.work)], capture_output=True, text=True, encoding="utf-8", timeout=300)
            said = next(x for x in map(json.loads, done.stdout.splitlines()) if "zip" in x and "backup" in x["map"].lower())
            with zipfile.ZipFile(self.work / said["zip"]) as z:
                return z.read(next(n for n in z.namelist() if n.endswith("START HERE.md"))).decode("utf-8")
        _, _, text = self.ask()
        before = start()
        self.assertIn("**Copy nothing to a cloud yet.** Private papers may be among the", before)
        self.answer({"looked": self.word(text)})
        after = start()
        self.assertNotIn("Copy nothing to a cloud yet", after)
        self.assertIn("were looked over, not every file", after)
        for text in (before, after):
            self.assertIn("Before anything is copied to a cloud, show the person which folders would go there", text)

    def look(self, *doubtful):
        _, _, text = self.ask()
        self.root = next(n for n in ("invented, SPARE DISK", "SPARE DISK") if n in text)
        return self.answer(*({**d, "path": self.root + "/" + d["path"]} for d in doubtful), {"looked": self.word(text)})

    def test_an_answer_can_be_added_changed_and_taken_back_later(self):
        self.look()
        self.assertEqual(self.goes()["Matters/note.docx"], example.CLOUD)
        path = self.root + "/Matters"
        code, out, _ = self.answer({"path": path, "kind": "law"})
        self.assertEqual((code, self.goes()["Matters/note.docx"]), (0, keeping.OFFLINE), out)
        self.assertNotEqual(self.answer({"path": path, "kind": "boats"})[0], 0)
        self.assertNotEqual(self.answer({"path": path, "answer": "go"}, {"path": path, "kind": "law"})[0], 0, "two answers for one folder")
        self.assertIn("Contracts", self.answer({"path": path, "kind": "contracts"})[1])
        self.assertEqual(self.answer({"path": path, "answer": "go"})[0], 0)
        self.assertEqual((self.goes()["Matters/note.docx"], cloudlook.waiting(self.found)), (example.CLOUD, {}))

    def test_folders_inside_a_doubtful_one_need_a_look_when_it_is_taken_back(self):
        self.look({"path": "Matters", "kind": "law"})
        self.answer({"path": self.root + "/Matters", "answer": "go"})
        self.goes()
        self.assertEqual([self.found.facet("where").path(v)[1:] for v in cloudlook.waiting(self.found)], [("Matters", "Harbor vs Mill")])

    def test_a_folder_inside_a_doubtful_one_can_be_freed(self):
        self.look({"path": "Matters", "kind": "law"})
        inner = {"path": self.root + "/Matters/Harbor vs Mill"}
        self.assertEqual(self.answer({**inner, "answer": "go"})[0], 0)
        go = self.goes()
        self.assertEqual((go["Matters/note.docx"], go["Matters/Harbor vs Mill/letter.docx"], cloudlook.waiting(self.found)), (keeping.OFFLINE, example.CLOUD, {}))
        self.assertIn("(law): 1 file in 1 folder", self.ask()[1])
        self.answer({**inner, "kind": "law"})
        self.assertEqual(self.goes()["Matters/Harbor vs Mill/letter.docx"], keeping.OFFLINE, "and be doubtful again")

    def test_only_the_loose_files_of_a_folder_can_be_doubtful(self):
        self.look({"path": "Matters", "kind": "law", "only": "loose"})
        go = self.goes()
        self.assertEqual((go["Matters/note.docx"], go["Matters/Harbor vs Mill/letter.docx"], cloudlook.waiting(self.found)), (keeping.OFFLINE, example.CLOUD, {}))
        self.assertNotEqual(self.answer({"path": self.root + "/Matters", "only": "some"})[0], 0)
        self.assertEqual(quietly("for-cloud", "--kind", "law", "--cloud", "yes", "--work", self.work)[0], 0)
        self.assertEqual((self.goes()["Matters/note.docx"], cloudlook.waiting(self.found)), (example.CLOUD, {}))

    def test_a_folder_made_loose_later_needs_a_look_below(self):
        self.look({"path": "Matters", "kind": "law"})
        self.answer({"path": self.root + "/Matters", "kind": "law", "only": "loose"})
        self.goes()
        self.assertEqual([self.found.facet("where").path(v)[1:] for v in cloudlook.waiting(self.found)], [("Matters", "Harbor vs Mill")])

    def test_what_is_in_a_cloud_already_is_not_asked_about(self):
        self.goes()
        k, roots = self.found.keeping, {r[0]: r[1] for r in self.db.execute("SELECT id, label FROM roots")}
        i = self.found.names.index("CV Mira.docx")
        self.assertEqual((self.found.private[i], [s for j, s in zip(k["files"], k["states"]) if j == i and s == keeping.PLANNED]), (offline.DOUBTED, [keeping.PLANNED]), "it needs a second copy")
        self.assertEqual({place[1] for place in cloudlook.open_kinds(self.db, self.found, roots)["work"] if roots[place[0]] == example.CLOUD}, set())

    def test_one_answer_for_a_kind(self):
        kind = lambda name, word, *folders: quietly("for-cloud", *folders, "--kind", name, "--cloud", word, "--work", self.work)  # noqa: E731
        self.look({"path": "Matters", "kind": "law"})
        self.assertEqual((self.goes()["Kites/budget.xlsx"], self.goes()["Kites/plan.docx"]), (keeping.OFFLINE, example.CLOUD), "only the file is held back, not its folder")
        code, out = kind("money", "no")
        self.assertEqual((code, "Budgets" in out.partition("looked over")[2]), (0, False), out)
        self.assertEqual(self.goes()["Kites/budget.xlsx"], keeping.OFFLINE)
        self.assertEqual(kind("money", "yes", self.root + "/Kites")[0], 0)
        go = self.goes()
        self.assertEqual((go["Kites/budget.xlsx"], go["Kites/passport.pdf"]), (example.CLOUD, keeping.OFFLINE), "a yes for budgets is none for passports")
        self.assertEqual(kind("law", "yes")[0], 0)
        self.assertEqual((self.goes()["Matters/Harbor vs Mill/letter.docx"], cloudlook.waiting(self.found)), (example.CLOUD, {}))
        for bad in (("boats", "no"), ("law", "yes"), ("health", "yes", "Nowhere")):
            self.assertNotEqual(kind(*bad)[0], 0, bad)

    def test_a_collection_of_a_program_is_one_line_and_telling_names_come_first(self):
        _, _, text = self.ask()
        self.assertRegex(text, r"\d+\. Album Artwork \(2 folders\) \| 2 \|")
        self.assertNotIn("Cache", text)
        found = mock.Mock(names=["IMG_%04d.jpg" % n for n in range(40)] + ["story %s.docx" % w for w in ("oak", "elm", "ash", "yew", "fir", "bay", "box", "fig")] + ["letter to the doctor.doc", "invoice 3.pdf"])
        some = cloudlook._sample(found, range(50))
        self.assertEqual((set(some[:2]), len(some)), ({"letter to the doctor.doc", "invoice 3.pdf"}, 7))
        self.assertEqual(len(cloudlook._sample(found, range(40))), 1, "names that differ by a number only are shown once")

    def test_an_inventory_and_answers_from_before_there_were_kinds(self):
        self.db.executescript("DROP TABLE cloud_looks; DROP TABLE cloud_kinds; CREATE TABLE cloud_looks (root_id INTEGER, folder TEXT, answer TEXT NOT NULL, why TEXT, PRIMARY KEY (root_id, folder)) WITHOUT ROWID;")
        root = self.db.execute("SELECT root_id FROM dirs WHERE path = 'Matters'").fetchone()[0]
        self.db.execute("INSERT INTO cloud_looks VALUES (?, 'Matters', 'hold', 'papers of a court case')", (root,))
        self.db.commit()
        self.assertEqual(self.goes()["Matters/note.docx"], keeping.OFFLINE)
        self.look()
        self.assertIn("(law): 2 files", self.ask()[1])

    def test_an_answer_without_a_kind_is_sorted_by_general_words(self):
        kinds = [cloudlook._kind(None, why, folder) for why, folder in (("medical notes", "A"), ("reports of a clinic", "A"), ("", "House/Diagnoses"), ("papers of a hospital", "A"), ("odd name", "A"), ("a client of the lighthouse, with letters", "A"), ("employment and pay at the doctor's kite shop", "A"), ("jobs", "A"), ("CVs", "A"))]
        self.assertEqual(kinds, ["health"] * 4 + ["other"] * 4 + ["work"])

    def test_a_new_folder_waits_for_a_look(self):
        _, _, text = self.ask()
        self.answer({"looked": self.word(text)})
        self.goes()
        self.assertEqual(cloudlook.waiting(self.found), {})
        self.db.execute("UPDATE dirs SET name = 'New', path = 'New' WHERE path = 'Songs'")
        self.db.commit()
        self.goes()
        self.assertEqual([self.found.facet("where").path(v)[1:] for v in cloudlook.waiting(self.found)], [("New",)])

    def test_an_answer_to_an_older_list_or_about_no_folder_is_refused(self):
        _, _, text = self.ask()
        for lines in ([{"looked": "00000000"}], [{"folder": 99999}, {"looked": self.word(text)}], [{"folder": 0}, {"looked": self.word(text)}], [{"path": "Nowhere"}, {"looked": self.word(text)}], ["x", {"looked": self.word(text)}]):
            code, out, _ = self.answer(*lines)
            self.assertNotEqual(code, 0, lines)
            self.assertIn("Nothing was saved", out)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM cloud_looks").fetchone()[0], 0)

    def test_a_long_list_comes_in_parts(self):
        with mock.patch.object(cloudlook, "MOST", 5):
            _, out, text = self.ask()
            self.assertIn("more follow", out)
            _, out, after = self.answer({"looked": self.word(text)})
        self.assertNotEqual(text, after)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM cloud_looks").fetchone()[0], 5)


if __name__ == "__main__":
    unittest.main()
