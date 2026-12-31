"""Several invented people who have little in common: the sorter, the versions and the maps have to suit each of them. Everything is invented."""
import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import tidy  # noqa: F401

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "examples" / "invented")]
import people  # noqa: E402
from organize_me import inventory, sorter, versions  # noqa: E402
from organize_me.facets import labels, words  # noqa: E402
from organize_me.facets.rules import Facets, FacetsError  # noqa: E402
from organize_me.maps import build, suggest  # noqa: E402

NO_FACETS = {"facets": []}


class People(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory()
        cls.plain, cls.found = {}, {}
        for person in people.PEOPLE:
            work = Path(cls.home.name) / person
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                people.build(person, work)
            cls.plain[person] = labels.label_inventory(work, Facets(NO_FACETS))
            cls.found[person] = labels.label_inventory(work, Facets.load(work / "facets.json"))

    @classmethod
    def tearDownClass(cls):
        cls.home.cleanup()

    def test_nobodys_own_files_are_called_downloadable(self):
        for person in people.PEOPLE:
            truth = people.truth(person)
            db = inventory.connect(Path(self.home.name) / person)
            wrong = [r[1] for r in db.execute("SELECT root, path, answer FROM inventory") if r[2] == "theirs" and truth[r[0], r[1]] == "mine"]
            sure = [r[1] for r in db.execute("SELECT root, path, answer FROM inventory") if r[2] == "mine" and truth[r[0], r[1]] == "mine"]
            db.close()
            self.assertEqual(wrong, [], person)
            self.assertGreater(len(sure), 0.75 * sum(t == "mine" for t in truth.values()), person)

    def test_every_map_has_words_and_is_no_single_box(self):
        for person, found in self.found.items():
            self.assertEqual([line for line, better in suggest.advice(found) if better], [], person)
            for m in build.gallery(found):
                self.assertTrue(m["name"] and m["motto"] and m["says"], (person, m["name"]))
                self.assertLessEqual(len(m["motto"]), suggest.LONGEST["motto"])
                self.assertLessEqual(len(m["says"]), suggest.LONGEST["says"])
                self.assertIn(m["part"], (build.EVERYONE, build.WAYS, build.COPIES))

    def test_without_facets_the_dates_go_as_deep_as_the_files_need(self):
        self.assertEqual({p: suggest.dates(f) for p, f in self.plain.items()}, {"student": 2, "family": 1, "workshop": 1, "retired": 1, "society": 1})
        for person, found in self.plain.items():
            ways = [m for m in build.gallery(found) if m["part"] == build.WAYS and not m["name"]]
            self.assertTrue(ways, person)
            for s in suggest.suggest(found):
                self.assertLessEqual(s["largest"], 0.85, (person, s["path"]))

    def test_the_maps_for_everyone_come_first(self):
        for found in self.found.values():
            self.assertEqual([m["name"] for m in build.gallery(found) if m["part"] == build.EVERYONE][:2], ["Where they are now", "Originals, backup, selection"])

    def test_papers_of_two_children_are_no_versions_of_each_other(self):
        self.assertNotIn("work", self.found["family"].codes)

    def test_drawings_are_versions_by_their_letter(self):
        found = self.found["workshop"]
        role = {found.names[i]: found.facet("role").names[c] for i, c in enumerate(found.codes["role"])}
        self.assertEqual([role["1003-01 rev %s.dwg" % x] for x in "ABC"], ["Working version", "Working version", "Latest version"])
        self.assertEqual(role["1003-01 rev C.pdf"], "Latest version")

    def test_a_map_can_leave_out_what_a_facet_cannot_sort(self):
        trips = next(m for m in build.gallery(self.found["family"]) if m["name"] == "Trips")
        self.assertEqual(trips["in"], [{"f": "outing", "d": 1, "not": [0]}])
        with self.assertRaises(FacetsError):
            Facets({"facets": [], "maps": [{"name": "A", "path": ["when"], "only": "kind"}]})

    def test_advice_names_what_is_missing(self):
        work = Path(self.home.name) / "family"
        facets = json.loads((work / "facets.json").read_text("utf-8"))
        facets["maps"] = [{"name": "A title that goes on and on and never comes to an end", "path": ["outing"], "size": "files"}]
        (_, better), = suggest.advice(labels.label_inventory(work, Facets(facets)))
        said = " ".join(better)
        for part in ("its name has", "no motto", "no description", '"only": "outing"'):
            self.assertIn(part, said)

    def test_the_page_carries_the_words(self):
        page = build.build(self.found["retired"], invented=True)
        about = json.loads(re.search(r'<script type="application/json" id="about">(.*?)</script>', page, re.S)[1])
        self.assertIn("Wer soll das einmal bekommen?", [m["motto"] for m in about["maps"]])
        self.assertNotIn("{{", page.split("<script>")[1][:200])

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_the_words_and_pictures(self):
        done = subprocess.run(["node", "--test", str(REPO / "tests" / "telling.test.js")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class Words(unittest.TestCase):
    def test_private_papers_in_other_languages(self):
        for name in ("Steuerbescheid 2019", "Stromrechnung", "Mietvertrag", "facture EDF", "contrat de travail", "declaración de la renta", "nómina marzo", "fatura luz", "fattura gas", "huurcontract"):
            self.assertTrue(sorter.PRIVATE_ELSEWHERE.search(name), name)
        for name in ("Berechnung der Kreisbahn", "manufacturer list", "New Testament", "Steuergerät", "extraction", "impostor", "Erzeugnisse", "control"):
            self.assertFalse(sorter.PRIVATE_ELSEWHERE.search(name), name)

    def test_backups_in_other_languages(self):
        for name in ("Sicherung 2020", "Datensicherung", "sauvegarde", "Copia de seguridad", "cópia de segurança"):
            self.assertTrue(versions.BACKED_UP.search(name) and words.looks_copied(name), name)
        for name in ("Versicherung", "Sicherungsschein", "segurança social"):
            self.assertFalse(versions.BACKED_UP.search(name), name)


if __name__ == "__main__":
    unittest.main()
