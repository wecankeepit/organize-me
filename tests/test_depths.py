"""Folders at any depth whose inside could be arranged differently. Everything is invented."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import people  # noqa: E402
from organize_me import __main__ as cli, beside, inventory, names, reader  # noqa: E402
from organize_me.facets import labels  # noqa: E402
from organize_me.facets.rules import Facets, FacetsError  # noqa: E402
from organize_me.maps import build, depths  # noqa: E402

HOUSE = "Society laptop/Society"
TRANSCRIPTS = HOUSE + "/Archive/Oral history/Interviews/Transcripts"
TO_SORT = HOUSE + "/Archive/Papers/Scanned/To sort"
SENDERS = HOUSE + "/Newsletter/Submissions/By sender"


def label(work, facets=None):
    return labels.label_inventory(work, Facets(facets) if facets else Facets.load(Path(work) / "facets.json"))


def where(labelled, x):
    return "/".join(labelled.facet("where").path(x["v"]))


class Depths(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory()
        cls.works = {}
        for person in ("society", "workshop"):
            cls.works[person] = Path(cls.home.name) / person
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                people.build(person, cls.works[person])
        cls.works["read"] = Path(cls.home.name) / "read"
        shutil.copytree(cls.works["society"], cls.works["read"])
        people.read_scans(cls.works["read"])
        cls.seen = {name: label(work) for name, work in cls.works.items()}
        cls.got = {name: depths.find(seen) for name, seen in cls.seen.items()}

    @classmethod
    def tearDownClass(cls):
        cls.home.cleanup()

    def found(self, name):
        return {where(self.seen[name], x): x for x in self.got[name]["found"]}

    def test_trouble_several_levels_down_is_found_and_the_rest_left_alone(self):
        found = self.found("society")
        self.assertEqual(set(found), {TRANSCRIPTS, SENDERS})
        self.assertTrue(found[TRANSCRIPTS]["only"])
        self.assertEqual(found[TRANSCRIPTS]["path"][0][0], "teller")
        self.assertEqual(found[TRANSCRIPTS]["words"]["name"], "One shelf per voice")
        self.assertIn("192 files lie loose in it.", found[TRANSCRIPTS]["why"])
        self.assertIn("46 of the 46 folders in it hold a single file.", found[SENDERS]["why"])
        self.assertEqual({x["rests"] for x in found.values()}, {"names"})
        got = self.got["society"]
        self.assertEqual(got["files"] - got["stay"], 192 + 46)

    def test_well_kept_folders_are_said_to_be_fine(self):
        self.assertEqual(self.got["workshop"]["found"], [])
        self.assertEqual(self.got["workshop"]["stay"], self.got["workshop"]["files"])
        self.assertIn("- none stands out", depths.text(self.seen["workshop"]))

    def test_a_folder_that_names_say_nothing_of_waits_for_reading(self):
        self.assertEqual([where(self.seen["society"], x) for x in self.got["society"]["open"]], [TO_SORT])
        said = depths.text(self.seen["society"])
        self.assertIn('`gates --inside "%s"`, then `next --inside "%s"`' % (TO_SORT, TO_SORT), said)
        self.assertNotIn('--inside "%s"' % SENDERS, said)

    def test_the_commands_it_writes_can_be_run(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertFalse(cli.main(["gates", "--inside", TO_SORT, "--work", str(self.works["society"])]))
        self.assertIn("180", out.getvalue())

    def test_reading_brings_an_arrangement_and_then_a_wider_one(self):
        found = self.found("read")
        self.assertEqual(self.got["read"]["open"], [])
        self.assertEqual(found[TO_SORT]["path"], [("project", 1)])
        self.assertEqual(found[TO_SORT]["rests"], "contents")
        self.assertEqual(found[HOUSE]["path"], [("project", 1), ("where", 1)])
        self.assertIn("3 projects lie in more than one of its folders: Canal, Mill strike, Village school.", found[HOUSE]["why"])
        self.assertEqual(found[HOUSE]["rests"], "some")
        self.assertNotIn('--inside "%s"' % TO_SORT, depths.text(self.seen["read"]))

    def test_what_only_neighbors_told_arranges_nothing(self):
        work = Path(self.home.name) / "shared"
        shutil.copytree(self.works["read"], work)
        with contextlib.closing(reader.connect(work)) as db:
            for id, facts in db.execute("SELECT file_id, facts FROM known").fetchall():
                facts = {k: [v[0], v[1], "shared"] for k, v in json.loads(facts).items() if k == "project"}
                db.execute("UPDATE known SET facts = ? WHERE file_id = ?", (json.dumps(facts), id))
            db.commit()
        seen = label(work)
        got = depths.find(seen)
        self.assertNotIn(HOUSE, [where(seen, x) for x in got["found"]])
        self.assertEqual([where(seen, x) for x in got["open"]], [TO_SORT])

    def test_the_page_carries_them(self):
        page = build.build(self.seen["read"], invented=True)
        about = json.loads(page.split('id="about">', 1)[1].split("</script>", 1)[0])
        self.assertEqual(about["depths"]["count"], 4)
        self.assertEqual(about["depths"]["looked"], self.got["read"]["looked"])
        self.assertNotIn("One shelf per voice", [m["name"] for m in about["maps"]])

    def test_a_map_for_a_folder_that_is_not_there_is_named(self):
        facets = json.loads((self.works["society"] / "facets.json").read_text("utf-8"))
        facets["maps"].append({"name": "Lost", "motto": "m", "says": "s", "path": ["when"], "inside": "Society laptop/Nowhere"})
        self.assertIn("Society laptop/Nowhere is named under maps and isn't on the list", depths.text(label(self.works["society"], facets)))
        with self.assertRaises(FacetsError):
            Facets({"facets": [], "maps": [{"name": "A", "path": ["when"], "inside": 3}]})

    def test_basis_counts_copies_once(self):
        class Few:
            facts = [{"project": ("x", 1, "read")}] * 3 + [{"project": ("x", 1, "shared")}, None]
            sets = [7, 7, 0, 0, 0]
            codes = {"project": [1, 1, 1, 1, 1]}
        self.assertEqual(depths.basis(Few, range(5), ["project"]), {"read": 2, "told": 1, "named": 2})
        self.assertEqual([depths.rests(b, 10) for b in ({"read": 3, "told": 3, "named": 0}, {"read": 1, "told": 0, "named": 9}, {"read": 0, "told": 0, "named": 9}, {"read": 0, "told": 0, "named": 0})],
                         ["contents", "some", "names", "nothing"])


class Left(unittest.TestCase):
    """What must not be suggested, however crowded it is."""

    def look(self, make, before=None, facets=None, days=None, after=None, work_on=None):
        """The folders that are named, as {folder: path of facets, or None where nothing is known yet that divides it}. `days` gives a file's day by its place in the list."""
        with tempfile.TemporaryDirectory() as home:
            files, work = Path(home) / "Laptop", Path(home) / "work"
            for n, (path, text) in enumerate(make().items()):
                (files / path).parent.mkdir(parents=True, exist_ok=True)
                (files / path).write_text(text)
                if days:
                    at = datetime(2021, 3, 6, 12, tzinfo=timezone.utc) + timedelta(days=days(n))
                    os.utime(files / path, (at.timestamp(), at.timestamp()))
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                cli.main(["run", str(files), "--work", str(work), "--pause", "none"])
            if before:
                with contextlib.closing(inventory.connect(work, write=True)) as db:
                    before(db)
                    db.commit()
            if work_on:
                work_on(work)
            seen = label(work, facets or {"facets": []})
            got = depths.find(seen)
            if after:
                after(work, seen, got)
            return {**{where(seen, x): None for x in got["open"]}, **{where(seen, x): x["path"] for x in got["found"]}}

    def test_the_whole_listed_folder_and_folders_of_copies(self):
        crowd = {"Papers/letter %03d.txt" % n: "letter %d" % n for n in range(120)}
        self.assertEqual(set(self.look(lambda: crowd)), {"Laptop/Papers"})
        both = {**crowd, **{"Backup/" + k: v for k, v in crowd.items()}}
        self.assertEqual(set(self.look(lambda: both)), {"Laptop/Papers"})

    def test_a_folder_of_one_event_or_one_day_is_left_alone(self):
        party = {"Photos/Garden party/IMG_%04d.jpg" % n: "p %d" % n for n in range(150)}
        self.assertEqual(self.look(lambda: party, days=lambda n: n // 60), {})
        self.assertEqual(self.look(lambda: {k.replace("Garden party", "2021-03 Harbor"): v for k, v in party.items()}, days=lambda n: n * 9), {})
        self.assertEqual(self.look(lambda: party, days=lambda n: n * 9), {"Laptop/Photos/Garden party": [("when", 1)]}, "photos of four years are no event")
        self.assertEqual(self.look(lambda: party, days=lambda n: n), {"Laptop/Photos/Garden party": None}, "months of one year are no gain")

    def test_photos_of_several_people_are_not_parted_by_person(self):
        some = [("Ada", "Bram"), ("Bram", "Cora"), ("Ada",), ("Cora", "Ada"), ("Bram",), ("Cora",)]
        photos = lambda many: {"Photos/Us/%s %03d.jpg" % (" and ".join(some[n % 6]), n): "p %d" % n for n in range(many)}  # noqa: E731
        facets = {"facets": [{"id": "person", "name": "Person", "asks": "Who is on it?", "values": [{"name": n, "words": [n.lower()]} for n in ("Ada", "Bram", "Cora")]}]}
        self.assertEqual(self.look(lambda: photos(48), facets=facets, days=lambda n: 20 * n), {})
        self.assertEqual(self.look(lambda: photos(420), facets=facets, days=lambda n: n % 300), {"Laptop/Photos/Us": [("when", 1)]})
        papers = {"Papers/%s letter %03d.txt" % (("Ada", "Bram", "Cora")[n % 3], n): "p %d" % n for n in range(48)}
        self.assertEqual(self.look(lambda: papers, facets=facets, days=lambda n: n), {"Laptop/Papers": [("person", 1)]})

    def test_folders_that_divide_well_today_are_left_alone(self):
        """The same letters in two folders are a sign, but the years would divide them no better than the people that they are sorted by."""
        letters = {"Papers/%s/letter %03d.txt" % (("Ada", "Bram", "Cora", "Dev")[n % 4], n): "letter %d" % (n // 2 if n > 60 else n) for n in range(120)}
        self.assertEqual(self.look(lambda: letters, days=lambda n: 10 * n), {})

    def test_files_that_belong_together_get_one_place(self):
        """Live Photos, edits and raw pictures, of which only the photo itself says whose it is."""
        files = {}
        for n in range(120):
            files["Roll/%s %04d.jpg" % (("Harbor", "Forest", "Market", "Bridge")[n % 4], n)] = "p %d" % n
        for name in list(files):
            files[name[:-3] + "mov"] = "film " + name
            files[name + ".xmp"] = "edit " + name
        facets = {"facets": [{"id": "place", "name": "Place", "asks": "Where?", "values": [{"name": n, "words": [n.lower()], "kinds": ["photo"]} for n in ("Harbor", "Forest", "Market", "Bridge")]}]}

        def after(work, seen, got):
            x, = got["found"]
            self.assertEqual((x["files"], x["sorted"]), (360, 360))
            rows = range(len(seen))
            values = depths._Dividing(seen).said("place", rows)
            for i in rows:
                lead = i - seen.beside[i]
                self.assertEqual(values[i], values[lead])
                self.assertEqual([seen.codes[f][i] for f in ("pace", "fit")], [seen.codes[f][lead] for f in ("pace", "fit")], "they need the same storage")
            seen.facts = [{"title": ["A walk by the river", 1, "read"]} for _ in rows]
            for system, given in names.suggest(seen).items():
                self.assertEqual(len(set(map(str.casefold, given))), len(rows), system)
                for i in rows:
                    lead = i - seen.beside[i]
                    self.assertEqual(given[i], beside.called(seen.names[lead], given[lead], seen.names[i]))
        self.assertEqual(self.look(lambda: files, facets=facets, days=lambda n: n, after=after), {"Laptop/Roll": [("place", 1)]})

    def test_nobody_is_sent_to_files_that_cannot_be_opened(self):
        """As in the list of a cloud drive, or of another computer. A folder's name on the maps works in the commands."""
        crowd = {"Papers/scan %03d.txt" % n: "letter %d" % n for n in range(120)}

        def after(work, seen, got):
            self.assertTrue(got["open"][0]["away"])
            self.assertEqual(depths.next_to_read(seen, got), [])
            self.assertIn("can't be opened from here", depths.text(seen))
        for cloud in (1, 2):
            self.look(lambda: crowd, before=lambda db: db.execute("UPDATE files SET cloud = ?", (cloud,)), after=after)

        def named(db):
            db.execute("INSERT INTO roots (path, label, computer, started, finished) VALUES ('/elsewhere', 'Laptop', 'Another one', 1, 1)")

        def told(work, seen, got):
            folder = where(seen, got["open"][0])
            self.assertNotEqual(folder.split("/")[0], "Laptop")
            self.assertIn('gates --inside "%s"' % folder, depths.text(seen))
            with contextlib.closing(inventory.connect(work)) as db:
                self.assertEqual([path for _, path in reader.listed_at(db, folder)], ["Papers"])
        self.look(lambda: crowd, before=named, after=told)

    def test_among_papers_a_subject_comes_before_the_dates(self):
        """Names tell the client of fewer than half of the papers. The years would sort them all and say nothing."""
        who = ("Alder", "Birch", "Cedar", "Dogwood")
        papers = {"Work/Desk/%s %03d.txt" % (who[n % 4] + " offer" if n % 9 < 4 else "sheet", n): "p %d" % n for n in range(180)}
        facets = {"facets": [{"id": "client", "name": "Client", "asks": "For whom?", "values": [{"name": w, "words": [w.lower()]} for w in who]}]}
        days = lambda n: 9 * n  # noqa: E731
        self.assertEqual(self.look(lambda: papers, facets=facets, days=days), {"Laptop/Work/Desk": [("client", 1)]})

        def after(work, seen, got):
            x, = got["found"]
            self.assertTrue(x["dates"])
            self.assertEqual(x["look"], {"files": 180, "first": 50, "tokens": 70000, "with": "next"})
            self.assertIn(("alder", 20), x["said"])
            said = depths.text(seen)
            self.assertIn("for now, because only dates could be told", said)
            self.assertIn("A first look at 50 takes about 70,000 tokens", said)
            self.assertIn("alder (20)", said)
        self.assertEqual(self.look(lambda: papers, days=days, after=after), {"Laptop/Work/Desk": [("when", 1)]})
        photos = {k.replace("txt", "jpg"): v for k, v in papers.items()}
        self.assertEqual(self.look(lambda: photos, facets=facets, days=days, after=lambda work, seen, got: self.assertNotIn("dates", got["found"][0])), {"Laptop/Work/Desk": [("when", 1)]}, "for photos a date is an answer")

    def test_what_was_read_comes_before_the_dates(self):
        papers = {"Work/Desk/sheet %03d.txt" % n: "p %d" % n for n in range(120)}

        def read(work):
            with contextlib.closing(reader.connect(work)) as db, contextlib.closing(inventory.connect(work)) as lists:
                for n, (id,) in enumerate(lists.execute("SELECT id FROM files ORDER BY name").fetchall()):
                    if n % 2:
                        db.execute("INSERT INTO known (file_id, facts) VALUES (?, ?)", (id, json.dumps({"type": [("offer", "bill", "report")[n % 3], 1.0, "read"]})))
                db.commit()
        self.assertEqual(self.look(lambda: papers, days=lambda n: 9 * n, work_on=read), {"Laptop/Work/Desk": [("type", 1)]})

    def test_a_set_that_somebody_chose_is_left_alone(self):
        many = lambda folder, name="IMG_%04d.jpg": {"%s/%s" % (folder, name % n): "p %d" % n for n in range(150)}  # noqa: E731
        days = lambda n: 9 * n  # noqa: E731
        for folder in ("Pictures/Wallpapers", "Pictures/Family album", "Bilder/Hintergrundbilder", "Work/Portfolio", "Pictures/Albums/Us"):
            self.assertEqual(self.look(lambda: many(folder), days=days), {}, folder)
        self.assertEqual(set(self.look(lambda: many("Pictures/Phone"), days=days)), {"Laptop/Pictures/Phone"})
        forms = ("IMG_%04d.jpg", "DSC%05d.jpg", "scan %d.jpg", "Harbor %d.jpg", "P%07d.jpg", "photo-%d.jpg")
        mixed = {"Pictures/Us/" + forms[n % 6] % n: "p %d" % n for n in range(150)}
        self.assertEqual(self.look(lambda: mixed, days=days), {}, "one photo from each of many days, from many cameras")

    def test_a_value_with_levels_divides_a_folder_too(self):
        parts = ("Pond", "Shed", "Hedge")
        papers = lambda more="": {"Work/Desk/%s note %03d.txt" % ("Roof" if more and n % 20 == 0 else parts[n % 3], n): "p %d" % n for n in range(180)}  # noqa: E731
        facet = lambda pre: {"facets": [{"id": "plan", "name": "Plan", "asks": "For what?", "values": [*({"name": pre + w, "words": [w.lower()]} for w in parts), {"name": "House/Roof", "words": ["roof"]}]}]}  # noqa: E731
        self.assertEqual(self.look(papers, facets=facet("")), {"Laptop/Work/Desk": [("plan", 1)]})
        self.assertEqual(self.look(papers, facets=facet("Garden/")), {"Laptop/Work/Desk": [("plan", 1)]}, "all are about the garden, so the page begins below it")
        self.assertEqual(self.look(lambda: papers("some"), facets=facet("Garden/")), {"Laptop/Work/Desk": [("plan", 2)]}, "nearly all are")

    def test_what_all_lies_in_one_year_goes_by_month(self):
        photos = {"Pictures/Phone/IMG_%04d.jpg" % n: "p %d" % n for n in range(330)}
        for days, months in ((lambda n: n % 290, True), (lambda n: 4 * n, None)):
            self.look(lambda: photos, days=days, after=lambda work, seen, got: self.assertEqual(got["found"][0].get("months"), months))

    def test_years_are_no_answer_at_the_top_of_a_drive(self):
        papers = {"note %03d.txt" % n: "p %d" % n for n in range(150)}
        self.assertEqual(self.look(lambda: papers, days=lambda n: 9 * n), {"Laptop": None})
        self.assertEqual(self.look(lambda: {"Desk/" + k: v for k, v in papers.items()}, days=lambda n: 9 * n), {"Laptop/Desk": [("when", 1)]})

    def test_a_saved_website_stays_together(self):
        days = lambda n: 9 * n  # noqa: E731
        pages = {"Work/Pond club/page %03d.html" % n: "p %d" % n for n in range(150)}
        self.assertEqual(self.look(lambda: pages, days=days), {"Laptop/Work/Pond club": [("when", 1)]}, "single pages that somebody saved")
        site = {**pages, "Work/Pond club/index.html": "start", "Work/Pond club/img/a.png": "a", "Work/Pond club/style.css": "b"}

        def after(work, seen, got):
            where = seen.facet("where")
            self.assertEqual(["/".join(where.path(v)) for v in seen.pieces], ["Laptop/Work/Pond club"])
        self.assertEqual(self.look(lambda: site, days=days, after=after), {})
        wiki = {k.replace(".html", ".md").replace("index", "Home"): v for k, v in site.items()}
        self.assertEqual(self.look(lambda: wiki, days=days, after=after), {})
        mixed = {**site, **{"Work/Pond club/letter %03d.docx" % n: "l %d" % n for n in range(100)}}
        self.assertEqual(set(self.look(lambda: mixed, days=days)), {"Laptop/Work/Pond club"}, "a folder with much else in it is no site")

    def test_software_projects_stay_in_one_piece(self):
        project = {"Code/tool/.git/HEAD": "ref", "Code/tool/setup.py": "x", **{"Code/tool/notes/note %03d.txt" % n: "note %d" % n for n in range(120)}}
        self.assertEqual(set(self.look(lambda: project)), set())


class Beside(unittest.TestCase):
    def together(self, *names):
        return [[names[i] for i in some] for some in beside.groups(names, [1] * len(names))]

    def test_what_belongs_together(self):
        for some in (["IMG_0012.HEIC", "IMG_0012.MOV", "IMG_0012.AAE"], ["IMG_0012.jpg", "IMG_E0012.JPG", "IMG_0012.AAE", "IMG_O0012.AAE"], ["DSC_1.JPG", "DSC_1.NEF", "DSC_1.xmp"],
                     ["a.jpg", "a.jpg.json"], ["The Sea.mkv", "The Sea.srt", "The Sea.en.srt", "The Sea.pt-br.forced.srt"], ["town.shp", "town.dbf", "town.shx", "town.prj"],
                     ["PXL_20260504_101112.jpg", "PXL_20260504_101112.RAW-02.ORIGINAL.dng"], ["b.jpg", "b-edited.jpg"]):
            self.assertEqual(len(self.together(*some)), 1, some)
            self.assertEqual(sorted(self.together(*some)[0]), sorted(some))
            self.assertEqual(self.together(*some)[0][0], some[0])

    def test_what_does_not(self):
        self.assertEqual(self.together("report.docx", "report.pdf", "IMG_1.jpg", "IMG_2.jpg", "x.json", "x.xml", "holiday.jpg", "holiday 2.jpg"), [])
        self.assertEqual(list(beside.groups(["a.jpg", "a.mov"], [1, 2])), [], "only in one folder")
        self.assertEqual([beside.called("IMG_1.jpg", "2021 Harbor.jpg", n) for n in ("IMG_1.mov", "img_1.jpg.xmp", "IMG_E1.JPG")], ["2021 Harbor.mov", "2021 Harbor.jpg.xmp", "2021 Harbor edited.JPG"])
        self.assertEqual(list(beside.leads(["a.xmp", "b", "a.jpg"], [1, 1, 1])), [-2, 0, 0])


@unittest.skipUnless(shutil.which("node"), "needs Node")
class Page(unittest.TestCase):
    def test_the_pages_own_tests(self):
        done = subprocess.run(["node", "--test", str(REPO / "tests" / "depths.test.js")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
