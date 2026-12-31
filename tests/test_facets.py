import csv
import datetime
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]
import tidy  # noqa: E402,F401
from organize_me import __main__ as program, clock  # noqa: E402
from organize_me.facets import labels, survey, words  # noqa: E402
from organize_me.facets.rules import Facets, FacetsError  # noqa: E402

INVENTED = REPO / "examples" / "invented"
JULY_2015 = 1436000000


def row(id, folder, name, **more):
    ext = name.rpartition(".")[2] if "." in name else ""
    base = dict(id=id, root_id=1, root="Disk", folder=folder, name=name, ext=ext, kind="photo" if ext == "jpg" else "document",
                size=100, modified=JULY_2015, secret=None, hard_link=None, bundle=None, answer="mine", copy_group=None)
    return {**base, **more}


def one(facets, folder, name, **more):
    got = labels.label([row(1, folder, name, **more)], Facets({"facets": facets}), last_year=2026)
    return {f.id: "/".join(f.path(got.codes[f.id][0])) for f in got.facets}


PEOPLE = [{"id": "person", "name": "Person", "values": [
    {"name": "Dad", "words": ["dad", "dads laptop"]},
    {"name": "Family/Maya", "words": ["maya", "maya rose"]},
    {"name": "Family/Zoë", "words": ["zoë"]},
]}]


class Words(unittest.TestCase):
    def test_names_become_words(self):
        self.assertEqual(words.words("Zoë-recital2012_final"), ["zoe", "recital", "2012", "final"])
        self.assertIn(["maya", "recital"], words.readings("MayaRecital"))

    def test_dates_in_names(self):
        for name, date in {
            "IMG_20120304_101500.jpg": (2012, 3, 4), "2012-03-04 lunch": (2012, 3, 4), "2012-03 lunch": (2012, 3, 0),
            "taxes 2012": (2012, 0, 0), "2012-13": (2012, 0, 0), "1999 to 2003": None, "IMG_2012345": None,
            "IMG_2003.JPG": None, "DSCN2005 copy": None, "Paris_2003": (2003, 0, 0), "HC-2014-001": (2014, 0, 0),
            "2009-06-01 to 2012-08-31": None, "2012-05-01 to 2012-05-09": (2012, 5, 0), "2010-11": (2010, 0, 0),
            "2008-01 to 2012-12": None,
            "20129999.jpg": None, "2099 plan": None, "lunch": None,
        }.items():
            self.assertEqual(words.date_in(name, 2026), date, name)

    def test_a_backup_folder_says_nothing_about_when(self):
        self.assertIsNone(words.folder_date("backup 2015-02-01", 2026))
        self.assertEqual(words.folder_date("Lake 2015", 2026), (2015, 0, 0))

    def test_a_folders_day_needs_files_that_agree(self):
        self.assertEqual(words.best_date(None, (2015, 6, 20), JULY_2015, 2026), (2015, 7, 4), "a trip goes on for two weeks")
        self.assertEqual(words.best_date(None, (2015, 7, 4), JULY_2015, 2026), (2015, 7, 4))
        self.assertEqual(words.best_date(None, (2012, 6, 20), JULY_2015, 2026), (2012, 6, 0), "copied years later: the month is safe, the day is not")
        self.assertEqual(words.best_date(None, (2012, 6, 20), None, 2026), (2012, 6, 20))

    def test_the_day_is_that_of_the_place(self):
        evening = datetime.datetime(2014, 8, 9, 22, 30, tzinfo=ZoneInfo("America/New_York")).timestamp()
        there = clock.of_zone(ZoneInfo("America/New_York"))
        self.assertEqual(words.best_date(None, None, evening, 2026, there), (2014, 8, 9))
        self.assertEqual(words.best_date(None, None, evening, 2026), (2014, 8, 10))
        winter = datetime.datetime(2014, 1, 9, 23, 30, tzinfo=ZoneInfo("America/New_York")).timestamp()
        self.assertEqual(there.day(winter).day, 9, "summer time comes and goes")
        self.assertIsNone(words.best_date(None, None, 315532800, 2026, there))

    def test_an_earlier_date_in_a_name_beats_the_day_of_a_copy(self):
        self.assertEqual(words.best_date((2009, 5, 1), None, JULY_2015, 2026), (2009, 5, 1))
        self.assertEqual(words.best_date(None, (2009, 0, 0), JULY_2015, 2026), (2009, 0, 0))
        self.assertEqual(words.best_date(None, (2015, 0, 0), JULY_2015, 2026), (2015, 7, 4))
        self.assertEqual(words.best_date(None, (2020, 0, 0), JULY_2015, 2026), (2015, 7, 4))
        self.assertIsNone(words.best_date(None, None, 315532800, 2026))  # 1980-01-01, a clock never set


class Rules(unittest.TestCase):
    def test_the_closest_name_wins(self):
        self.assertEqual(one(PEOPLE, "Dads laptop/Photos", "Maya recital.jpg")["person"], "Family/Maya")
        self.assertEqual(one(PEOPLE, "Maya/letters from dad", "a.txt")["person"], "Dad")
        self.assertEqual(one(PEOPLE, "Mayan ruins", "a.txt")["person"], "")

    def test_accents_and_joined_words(self):
        self.assertEqual(one(PEOPLE, "", "ZOE_01.jpg")["person"], "Family/Zoë")
        self.assertEqual(one(PEOPLE, "", "MayaRose.jpg")["person"], "Family/Maya")

    def test_dates_kinds_and_exceptions(self):
        facet = [{"id": "home", "name": "Home", "values": [
            {"name": "Farm", "words": ["farm"], "not": ["farm game"], "kinds": ["photo"]},
            {"name": "City", "from": "2015-07"}, {"name": "Village", "to": "2015-06"}]}]
        self.assertEqual(one(facet, "farm", "a.jpg")["home"], "Farm")
        self.assertEqual(one(facet, "farm", "a.doc")["home"], "City")
        self.assertEqual(one(facet, "farm game", "a.jpg")["home"], "City")
        self.assertEqual(one(facet, "", "2014-02-01.jpg")["home"], "Village")

    def test_folder_rules(self):
        facet = [{"id": "work", "name": "Work", "values": [
            {"name": "A", "folders": ["Docs/Clients"]}, {"name": "B", "folders": ["**/old/*"]}]}]
        self.assertEqual(one(facet, "docs/clients/x", "a.doc")["work"], "A")
        self.assertEqual(one(facet, "x/old/y/z", "a.doc")["work"], "B")
        self.assertEqual(one(facet, "x/old", "a.doc")["work"], "")

    def test_folder_names_with_brackets_and_split_accents(self):
        facet = [{"id": "work", "name": "Work", "values": [
            {"name": "A", "folders": ["Trip [2010]"]}, {"name": "B", "folders": ["Fam\u00edlia/*"]}]}]
        self.assertEqual(one(facet, "Trip [2010]", "a.doc")["work"], "A")
        self.assertEqual(one(facet, "Trip 2", "a.doc")["work"], "")
        self.assertEqual(one(facet, "Fami\u0301lia/x", "a.doc")["work"], "B")

    def test_exceptions_can_be_beginnings_and_need_no_spaces(self):
        facet = [{"id": "who", "name": "Who", "values": [{"name": "Maya", "words": ["maya"], "not": ["recital*", "\u5b66\u6821"]}]}]
        self.assertEqual(one(facet, "", "Maya.jpg")["who"], "Maya")
        self.assertEqual(one(facet, "", "Maya recitals.jpg")["who"], "")
        self.assertEqual(one(facet, "\u5c0f\u5b66\u6821", "Maya.jpg")["who"], "")

    def test_all_mistakes_are_told_at_once(self):
        with self.assertRaises(FacetsError) as e:
            Facets({"facets": [
                {"id": "day", "name": "Day", "values": [{"name": "x"}]},
                {"id": "ok", "name": "Ok", "values": [{"name": "x", "word": ["y"]}, {"name": "z", "from": "May", "names": ["("]}]},
            ], "maps": [{"name": "m", "path": ["nothing"]}]})
        for part in ("built-in", "'word'", "May", "does not work", "'nothing'"):
            self.assertIn(part, str(e.exception))


class Labels(unittest.TestCase):
    def test_copies_links_and_bundles(self):
        got = labels.label([
            row(1, "a", "x.jpg", copy_group=1), row(2, "b", "x.jpg", copy_group=1),
            row(3, "a", "y.jpg", hard_link="k"), row(4, "b", "y.jpg", hard_link="k"),
            row(5, "P.photoslibrary/m/1", "z.jpg", bundle="P.photoslibrary"),
        ], Facets({"facets": []}), last_year=2026)
        self.assertEqual(list(got.copies), [2, 2, 1, 1, 1])
        self.assertEqual(list(got.size), [100, 100, 100, 0, 100])
        self.assertEqual(got.facet("where").path(got.codes["where"][4]), ("Disk", "P.photoslibrary"))

    def copies(self, rows, facets):
        return labels.label(rows, Facets({"facets": facets}), 2026, dates=labels.copy_dates(rows, 2026))

    def test_copies_share_the_earliest_date_and_fill_each_others_blanks(self):
        rows = [row(1, "all 45", "00001.jpg", copy_group=1), row(2, "backup/Maya", "IMG_1.jpg", copy_group=1, modified=1246000000),
                row(3, "x", "y.jpg"), row(4, "all 45", "00002.jpg", copy_group=4), row(5, "Zoe 2008", "b.jpg", copy_group=4),
                row(6, "Maya", "b.jpg", copy_group=4)]
        got = self.copies(rows, PEOPLE + [{"id": "home", "name": "Home", "values": [{"name": "Then", "to": "2010"}, {"name": "Now", "from": "2011"}]}])
        when, person, home = (["/".join(got.facet(f).path(c)) for c in got.codes[f]] for f in ("when", "person", "home"))
        self.assertEqual([w[:4] for w in when], ["2009", "2009", "2015", "2008", "2008", "2008"])
        self.assertEqual(person, ["Family/Maya", "Family/Maya", "", "Family/Zoë", "Family/Zoë", "Family/Maya"])
        self.assertEqual(home, ["Then", "Then", "Now", "Then", "Then", "Then"])
        self.assertEqual(list(got.sets), [1, 1, 0, 2, 2, 2])

    def test_a_label_from_a_name_beats_one_from_a_date_on_another_copy(self):
        facet = [{"id": "home", "name": "Home", "values": [{"name": "Lisbon", "from": "2013"}, {"name": "Oaxaca", "words": ["oaxaca"]}]}]
        got = self.copies([row(1, "misc", "a.jpg", copy_group=1), row(2, "backup/oaxaca", "a.jpg", copy_group=1)], facet)
        self.assertEqual([got.facet("home").path(c) for c in got.codes["home"]], [("Oaxaca",)] * 2)

    def test_not_holds_for_copies_too(self):
        facet = [{"id": "who", "name": "Who", "values": [{"name": "Dad", "words": ["dad"], "not": ["dad jokes"]}]}]
        got = self.copies([row(1, "dad jokes", "a.jpg", copy_group=1), row(2, "dad", "a.jpg", copy_group=1), row(3, "misc", "a.jpg", copy_group=1)], facet)
        self.assertEqual(list(got.codes["who"]), [0, 1, 1])

    def test_the_copy_to_show(self):
        got = self.copies([row(1, "a", "x", answer="theirs", copy_group=1, modified=1e9), row(2, "backup", "x", copy_group=1, modified=1e9),
                           row(3, "b", "x", copy_group=1), row(4, "c", "x", copy_group=1, modified=1.2e9)], [])
        self.assertEqual(list(got.rank), [3, 2, 1, 0])

    def test_a_linked_file_takes_its_space_where_the_person_sees_it(self):
        got = labels.label([row(1, "a", "x", hard_link="k", answer="theirs"), row(2, "b", "x", hard_link="k"),
                            row(3, "c", "x", hard_link="k", answer="unsure")], Facets({"facets": []}))
        self.assertEqual(list(got.size), [0, 100, 0])

    def test_two_drives_with_one_name_stay_apart(self):
        rows = [row(1, "a", "x"), row(2, "a", "x", root_id=2)]
        got = labels.label(rows, Facets({"facets": []}), roots={1: "Disk (/a)", 2: "Disk (/b)"})
        self.assertEqual([got.facet("where").path(c)[0] for c in got.codes["where"]], ["Disk (/a)", "Disk (/b)"])

    def test_survey_leaves_out_secret_names_and_files_from_elsewhere(self):
        got = labels.label([row(1, "notes", "diary.txt"), row(2, "notes", "hunter seven.txt", secret="passwords"),
                            row(3, "setup", "Bigprogram.exe", answer="theirs")], Facets({"facets": []}))
        text = survey.survey(got)
        self.assertIn("diary.txt", text)
        for hidden in ("hunter", "Bigprogram", "setup"):
            self.assertNotIn(hidden, text)


class InventedLife(unittest.TestCase):
    """The example facets, made from the survey alone, against the true answers."""

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.temp.name)
        subprocess.run([sys.executable, str(INVENTED / "make.py"), "inventory", str(cls.work)], check=True, capture_output=True)
        shutil.copy(INVENTED / "facets.json", cls.work)
        cls.labelled = labels.label_inventory(cls.work, Facets.load(cls.work / "facets.json"))
        db = sqlite3.connect(cls.work / "files.inventory.sqlite")
        paths = dict(db.execute("SELECT id, path FROM inventory"))
        db.close()
        with open(INVENTED / "files.tsv", encoding="utf-8", newline="") as f:
            truth = {r["path"]: dict(p.split("=", 1) for p in r["about"].split("; ") if p) for r in csv.DictReader(f, delimiter="\t")}
        cls.truth = [truth.get(paths[i], {}) for i in cls.labelled.ids]

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def compare(self, facet, key, same):
        """Of files with a true answer: the share labelled, and the share of those labelled right."""
        f, codes = self.labelled.facet(facet), self.labelled.codes[facet]
        asked = told = right = 0
        for i, about in enumerate(self.truth):
            if self.labelled.whose[i] == 2 or key not in about:
                continue
            asked += 1
            if codes[i]:
                told += 1
                right += same("/".join(f.path(codes[i])), about[key])
        return told / asked, right / told

    def test_people(self):
        told, right = self.compare("person", "people", lambda said, true: all(p in true or p == "Grandpa" and "Walter" in true for p in said.replace(" the pet", "").replace("The children", "Wren").split(" and ")))
        # Names alone can't tell who is in a camera's numbered photos, so those stay "not sorted".
        self.assertGreater(told, 0.75)
        self.assertGreater(right, 0.95)

    def test_places(self):
        told, right = self.compare("place", "place", lambda said, true: said == ("United States" if true == "Duluth" else true))
        self.assertGreater(told, 0.99)
        self.assertGreater(right, 0.95)

    def test_the_commands_write_only_their_own_files(self):
        inventory = (self.work / "files.inventory.sqlite").read_bytes()
        for command in ("survey", "check", "maps"):
            self.assertEqual(program.main([command, "--work", str(self.work)]), 0)
        self.assertEqual((self.work / "files.inventory.sqlite").read_bytes(), inventory)
        db = sqlite3.connect(self.work / "files.labels.sqlite")
        files, people = db.execute("SELECT count(*), sum(person > 0) FROM label").fetchone()
        db.close()
        self.assertEqual(files, len(self.labelled))
        self.assertGreater(people, 2000)
        page = (self.work / "maps.html").read_text(encoding="utf-8")
        about = json.loads(page.split('id="about">', 1)[1].split("</script>", 1)[0])
        self.assertEqual(about["maps"][3]["name"], "The people in it")
        self.assertTrue(about["maps"][0]["now"])
        self.assertNotIn("{{", page.split("<script>")[0])
        self.assertNotIn("http://", page.replace("http://www.w3.org/2000/svg", ""))  # the name of a drawing's format, not an address that is opened


@unittest.skipUnless(shutil.which("node"), "the map's own tests need Node; the map itself does not")
class Engine(unittest.TestCase):
    def test_engine(self):
        done = subprocess.run(["node", "--test", str(REPO / "tests" / "engine.test.js")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
