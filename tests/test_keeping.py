"""Originals, backup and curated selection: which disk a folder is on, which copies count, and what is only suggested. Everything is invented."""
import json
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "examples" / "invented")]
import tidy  # noqa: E402,F401
import drives as example  # noqa: E402
import make  # noqa: E402
from test_aside import quietly  # noqa: E402
from organize_me import chosen, disks, inventory, keeping, marks  # noqa: E402
from organize_me.work import Refused  # noqa: E402
from organize_me.facets import labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402
from organize_me.maps import build  # noqa: E402

THERE, LIKELY, PLANNED, IN_CASE = "there", "likely", "planned", "in case"


class Disks(unittest.TestCase):
    def test_folders_on_one_disk_are_one_drive(self):
        roots = {"a": ("PC", "PC"), "b": ("PC", "Photos"), "c": ("PC", "Spare"), "d": ("Mac", "Mac")}
        names, unsure = disks.group(roots, {"a": "x", "b": "x|y", "c": "z", "d": "x9"})
        self.assertEqual(names, {"a": "PC and Photos", "b": "PC and Photos", "c": "Spare", "d": "Mac"})
        self.assertEqual(unsure, [])

    def test_what_nobody_can_tell_apart_counts_as_one_disk_and_is_said(self):
        names, unsure = disks.group({"a": ("PC", "PC"), "b": ("PC", "Spare"), "c": ("PC", "PC"), "d": ("Mac", "Mac")}, {"a": "x"})
        self.assertEqual(names["a"], names["b"])
        self.assertEqual(names["d"], "Mac")
        self.assertEqual(unsure, [("PC", "Spare")])

    def test_a_disk_that_moved_to_another_computer_is_still_one(self):
        names, _ = disks.group({"a": ("PC", "Spare"), "b": ("Mac", "Spare")}, {"a": "x", "b": "x"})
        self.assertEqual(set(names.values()), {"Spare"})

    def test_a_mac_goes_from_the_volume_to_the_disk_under_it(self):
        said = {"/dev/disk3s5": {"ParentWholeDisk": "disk3", "APFSPhysicalStores": [{"APFSPhysicalStore": "disk0s2"}]}, "disk0s2": {"ParentWholeDisk": "disk0"}, "disk0s1": {"DiskUUID": "INSIDE"},
                "/dev/disk4s2": {"ParentWholeDisk": "disk4", "VolumeUUID": "V"}, "disk4s1": {"DiskUUID": "OUTSIDE"}, "/dev/disk5s1": {"ParentWholeDisk": "disk5", "BusProtocol": "Disk Image"}}
        where = {"/Users/ada": "/dev/disk3s5", "/Volumes/SPARE": "/dev/disk4s2", "/Volumes/image": "/dev/disk5s1", "/Volumes/share": "//ada@nas.local/share"}

        def ask(*command):
            if command[0] == "df":
                return ("Filesystem 512-blocks Used Available Capacity Mounted on\n%s 1 1 1 1%% /x\n" % where[command[-1]]).encode()
            return plistlib.dumps(said[command[-1]]) if command[-1] in said else b""

        self.assertEqual([disks._mac(p, ask) for p in where], ["INSIDE", "OUTSIDE", "", "server nas.local"])

    def test_windows_says_the_disk_of_a_letter_and_the_server_of_a_share(self):
        self.assertEqual(disks._windows("D:\\Photos", lambda *c: b"5000C500\r\n"), "5000C500")
        self.assertEqual(disks._windows("Z:\\", lambda *c: b"net \\\\NAS\\home\r\n"), "server nas")
        self.assertEqual(disks._windows("G:\\My Drive", lambda *c: b"net \r\n"), "")
        self.assertEqual(disks._windows("\\\\?\\UNC\\NAS\\home\\x", None), "server nas")

    @unittest.skipIf(sys.platform == "win32", "links in /sys")
    def test_linux_goes_through_parts_and_joined_volumes(self):
        top = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, top)
        for disk in ("sda", "sdb"):
            (top / disk / (disk + "1")).mkdir(parents=True)
            (top / disk / (disk + "1") / "partition").write_text("1")
        (top / "dm-0" / "slaves").mkdir(parents=True)
        for disk in ("sda", "sdb"):
            (top / "dm-0" / "slaves" / (disk + "1")).symlink_to(top / disk / (disk + "1"))
        at = lambda *names: {str((top / n).resolve()) for n in names}  # noqa: E731
        self.assertEqual(disks._whole(str(top / "sda" / "sda1")), at("sda"))
        self.assertEqual(disks._whole(str(top / "dm-0")), at("sda", "sdb"))

    def test_a_computer_that_fails_to_answer_is_no_error(self):
        with mock.patch.object(disks, "_linux", side_effect=OSError), mock.patch.object(disks, "_mac", side_effect=subprocess.TimeoutExpired("df", 1)):
            self.assertEqual((disks.of("/", "linux"), disks.of("/", "darwin")), ("", ""))


class Map(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp())
        make.make_inventory(cls.home / "one")
        example.build(cls.home / "three")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.home)

    def copy(self, name):
        to = self.home / "work"
        shutil.copytree(self.home / name, to)
        self.addCleanup(shutil.rmtree, to)
        return to

    def lay(self, work, change=None):
        if change:
            db = inventory.connect(work, write=True)
            change(db)
            db.commit()
            db.close()
        self.found = labels.label_inventory(work, Facets({"facets": []}))
        k = self.found.keeping

        def path(v):
            return (path(k["parents"][v]) if k["parents"][v] else ()) + (k["names"][v],)

        self.rows = [(i, path(v), (THERE, LIKELY, PLANNED, IN_CASE)[s], safe) for i, v, s, safe in zip(k["files"], k["spots"], k["states"], k["safe"])]
        return k

    def section(self, name):
        return [r for r in self.rows if r[1][0] == name]

    def test_one_drive_and_nothing_chosen_still_gives_all_three(self):
        self.lay(self.copy("one"))
        originals, backup, picked = map(self.section, keeping.SECTIONS)
        self.assertEqual({r[2] for r in originals}, {THERE})
        self.assertEqual({(r[1][1], r[2]) for r in backup}, {(keeping.SECOND, PLANNED), (keeping.OFFLINE, PLANNED)})
        self.assertEqual({r[0] for r in backup}, {r[0] for r in originals}, "every file that isn't generally downloadable")
        self.assertTrue(all(self.found.whose[r[0]] != 2 for r in self.rows))
        self.assertGreater(sum(w == 2 for w in self.found.whose), 100)
        self.assertEqual({r[2] for r in picked}, {PLANNED})
        self.assertTrue(1 <= len(picked) <= 0.02 * len(originals), "a small good one, and not a full one")
        self.assertTrue(all(self.found.keeping["whys"][r[0]].endswith(".") for r in picked))

    def test_each_content_is_one_original_and_each_real_copy_is_drawn_once(self):
        self.lay(self.copy("three"))
        originals = [r[0] for r in self.section(keeping.ORIGINALS)]
        sets = [self.found.sets[i] or -i - 1 for i in originals]
        self.assertEqual(len(sets), len(set(sets)))
        real = [r[0] for r in self.rows if r[2] != PLANNED]
        self.assertEqual(len(real), len(set(real)))
        self.assertEqual(len(real) + self.found.keeping["spare"], sum(w != 2 for w in self.found.whose))

    def test_real_copies_are_told_from_likely_and_missing_ones(self):
        self.lay(self.copy("three"))
        backup = Counter((r[1][1], r[2]) for r in self.section(keeping.BACKUP))
        self.assertGreater(backup["SPARE DISK", THERE], 500)
        self.assertGreater(backup[keeping.SECOND, PLANNED], 1000)
        self.assertEqual({d for d, s in backup if s == PLANNED}, {keeping.SECOND, keeping.OFFLINE}, "a second disk in the same place is no place for the missing copies")
        self.assertGreater(backup["Google Drive", LIKELY], 10)
        self.assertNotIn(("Google Drive", THERE), backup)
        picked = Counter((r[1][1:4], r[2]) for r in self.section(keeping.CURATED) if r[2] != PLANNED)
        self.assertEqual({p[:3] for p, _ in picked}, {("Google Drive", "My Drive", "Portfolio")})
        planned = {r[0] for r in self.section(keeping.BACKUP) if r[2] == PLANNED}
        safe = {r[0]: r[3] for r in self.section(keeping.ORIGINALS)}
        self.assertEqual({i for i, s in safe.items() if s < keeping.AWAY_LIKELY}, planned)
        self.assertEqual(set(safe.values()), {keeping.ALONE, keeping.NEAR, keeping.AWAY_LIKELY})

    def test_the_person_says_where_a_drive_is(self):
        work = self.copy("three")
        db = inventory.connect(work, write=True)
        self.addCleanup(db.close)
        with self.assertRaisesRegex(Refused, "No listed folder"):
            marks.home(db, "Attic", "elsewhere")
        with self.assertRaisesRegex(Refused, "here or elsewhere"):
            marks.home(db, "SPARE DISK", "at my sister's")
        marks.home(db, "spare disk", "elsewhere")
        self.lay(work)
        backup = Counter((r[1][1], r[2]) for r in self.section(keeping.BACKUP))
        self.assertGreater(backup["SPARE DISK", PLANNED], 500, "now it is a place for the missing copies")
        self.assertEqual(backup["OLD DRIVE", PLANNED], 36, "and what is only there goes to the other one")
        safe = {r[0]: r[3] for r in self.section(keeping.ORIGINALS)}
        self.assertNotIn(keeping.NEAR, safe.values())
        self.assertGreater(Counter(safe.values())[keeping.AWAY], 500)
        case, away = {r[0] for r in self.rows if r[2] == IN_CASE}, {i for i, s in safe.items() if s == keeping.AWAY}
        self.assertTrue(case < away and len(away - case) < 5, "all but those with another copy in the cloud: these copies are missing if the page is told that the disk is here after all")
        root = db.execute("SELECT id FROM roots WHERE label = 'SPARE DISK'").fetchone()[0]
        file = {"format": marks.FORMAT, "inventory": marks.identity(db), "marks": [], "homes": [{"root": root, "place": "here"}]}
        self.assertEqual(marks.save(db, json.dumps(file)), (1, 0))
        self.lay(work)
        self.assertIn(keeping.NEAR, {r[3] for r in self.section(keeping.ORIGINALS)})
        file["homes"][0]["place"] = "on the moon"
        with self.assertRaisesRegex(Refused, "Nothing was saved"):
            marks.save(db, json.dumps(file))

    def test_two_folders_on_one_disk_are_no_backup(self):
        work = self.copy("three")
        self.lay(work, lambda db: db.execute("UPDATE disks SET disk = 'invented disk 1'"))
        backup = Counter((r[1][1], r[2]) for r in self.section(keeping.BACKUP))
        self.assertEqual({(d, s) for d, s in backup if d != "Google Drive"}, {(keeping.SECOND, PLANNED), (keeping.OFFLINE, PLANNED)}, "what is missing is far more than Google Drive holds")
        k = self.lay(work, lambda db: db.execute("DELETE FROM disks"))
        self.assertEqual(Counter((r[1][1], r[2]) for r in self.section(keeping.BACKUP)), backup)
        self.assertEqual(k["unsure"], [["OLD DRIVE", "SPARE DISK"]])

    def test_the_person_adds_files_and_takes_them_out(self):
        work = self.copy("one")
        self.lay(work)
        suggested = self.section(keeping.CURATED)[0][0]
        other = next(r[0] for r in self.section(keeping.ORIGINALS) if r[0] not in {c[0] for c in self.section(keeping.CURATED)} and not self.found.bundled[r[0]])
        db = inventory.connect(work, write=True)
        self.addCleanup(db.close)
        place = lambda i: dict(zip(("root", "folder", "name"), tuple(db.execute("SELECT root_id, folder, name FROM inventory WHERE id = ?", (self.found.ids[i],)).fetchone())))  # noqa: E731
        file = {"format": marks.FORMAT, "inventory": marks.identity(db), "marks": [], "selection": [{**place(suggested), "answer": "out"}, {**place(other), "answer": "in"}]}
        self.assertEqual(marks.save(db, json.dumps(file)), (2, 0))
        self.lay(work)
        now = {r[0]: r[1] for r in self.section(keeping.CURATED)}
        self.assertNotIn(suggested, now)
        self.assertEqual(now[other][2], keeping.ADDED)
        file["selection"] = [{**p, "answer": None} for p in file["selection"]]
        self.assertEqual(marks.save(db, json.dumps(file)), (0, 2))
        self.lay(work)
        self.assertIn(suggested, {r[0] for r in self.section(keeping.CURATED)})
        for wrong in ({"root": 99, "folder": "", "name": "x", "answer": "in"}, {"root": 1, "folder": "", "name": "x", "answer": "maybe"}, "x"):
            with self.assertRaisesRegex(Refused, "Nothing was saved"):
                marks.save(db, json.dumps({**file, "selection": [wrong]}))

    def test_names_of_folders_that_are_set_apart(self):
        for name in ("Publications", "_Portfolio", "Portfolio 2019", "Best of Lisbon", "favourite photos", "Selected works", "Highlights"):
            self.assertTrue(chosen.APART.match(name), name)
        for name in ("Best Buy receipts", "Public", "bestiary", "Selection criteria", "Published reports of others", "favorites bar"):
            self.assertFalse(chosen.APART.match(name), name)

    def test_signs_of_work_and_praise_decide_and_are_told(self):
        self.lay(self.copy("three"))
        picked = {self.found.names[r[0]]: (r[1], self.found.keeping["whys"].get(r[0], "")) for r in self.section(keeping.CURATED)}
        final = next(n for n in picked if n.startswith("Kiln Songs"))
        self.assertIn("versions lie behind it", picked[final][1])
        self.assertEqual(sum(n.startswith("Kiln Songs") for n in picked), 1, "one file for each piece of work")
        self.assertTrue(any(p[0][2:3] == (chosen.PRAISED_GROUP,) for p in picked.values()))
        self.assertFalse([n for n in picked if "entry form" in n.lower() or "bake sale" in n.lower()], "paperwork about a prize is no prize")

    def test_claude_judges_and_the_person_has_the_last_word(self):
        work = self.copy("three")
        self.lay(work)
        listed = [json.loads(x) for x in chosen.listing(self.found)[0].splitlines()]
        self.assertTrue({"file", "name", "folder", "clues", "points", "now"} == set(listed[0]) and len(listed) <= chosen.LISTED)
        first, second = next(x for x in listed if x["now"] == "in"), next(x for x in listed if x["now"] == "out")
        db = inventory.connect(work, write=True)
        self.addCleanup(db.close)
        self.assertEqual(chosen.take(db, [json.dumps({"file": first["file"], "answer": "out", "reason": "A draft."}), "", json.dumps({"file": second["file"], "answer": "in", "reason": "Her first book."})]), 2)
        self.lay(work)
        now = {self.found.ids[r[0]]: r[0] for r in self.section(keeping.CURATED)}
        self.assertNotIn(first["file"], now)
        self.assertIn("Her first book.", self.found.keeping["whys"][now[second["file"]]])
        self.assertEqual(self.found.keeping["picks"], [], "Claude's answers are not the person's")
        place = dict(zip(("root", "folder", "name"), db.execute("SELECT root_id, folder, name FROM inventory WHERE id = ?", (second["file"],)).fetchone()))
        marks.save(db, json.dumps({"format": marks.FORMAT, "inventory": marks.identity(db), "marks": [], "selection": [{**place, "answer": "out"}]}))
        chosen.take(db, [json.dumps({"file": second["file"], "answer": "in"})])
        self.lay(work)
        self.assertNotIn(second["file"], {self.found.ids[r[0]] for r in self.section(keeping.CURATED)})
        for wrong in ('{"file": 1}', '{"file": 99999999, "answer": "in"}', "in", '{"file": 1, "answer": "maybe"}'):
            with self.assertRaisesRegex(Refused, "Line 1 can't be used"):
                chosen.take(db, [wrong])

    def test_a_name_for_a_folder_is_one_sign_among_several(self):
        day, disk, cloud = 1430000000, example.SPARE, example.CLOUD
        more = [(disk, "Publications/%s %d On clay and fire.pdf" % (who, 1990 + n), 900000 + n, day, "mine") for n, who in enumerate(("Abel", "Brandt", "Cole", "Dorsey", "Egan", "Fitch", "Grove", "Hale"))]
        more += [(disk, "Best photos/evening %03d.jpg" % n, 2000000 + n, day, "mine") for n in range(200)]
        more += [(cloud, "My Drive/Public pages/Nell 2015 Salt and ash.pdf", 1100001, day, "mine")]
        for n, inside in enumerate(("Trash/jug.jpg", "raw/plate.jpg", "saved from the web/vase.jpg", "Trash/Library/a/b/cup.jpg", "bowl.jpg")):
            more += [(disk, "Portfolio/" + inside, 5000001 + n, day, "mine")]
        more += [(disk, "Highlights/pot award.nef", 21000001, day, "mine")]
        more += [(disk, "University/thesis.pdf", 4000001, day, "mine"), (disk, "University/thesis proposal.pdf", 400001, day, "mine")]
        more += [(disk, "Films/harbor at night.mp4", 700000001, day, "mine"), (disk, "Films/projects/harbor at night.imovieproj", 90001, day, "mine"), (disk, "Films/IMG_2217.mov", 90000001, day, "mine")]
        work = self.home / "messy"
        self.addCleanup(shutil.rmtree, work)
        example.build(work, more)
        self.lay(work)
        picked = {self.found.names[r[0]] for r in self.section(keeping.CURATED)}
        self.assertLessEqual({"Nell 2015 Salt and ash.pdf", "thesis.pdf", "harbor at night.mp4"}, picked)
        self.assertFalse([n for n in picked if "On clay" in n or n.startswith("evening")], "what other people wrote, and a heap of photos")
        self.assertFalse(picked & {"jug.jpg", "plate.jpg", "vase.jpg", "cup.jpg", "bowl.jpg", "pot award.nef", "thesis proposal.pdf", "IMG_2217.mov"})

    def test_an_answer_takes_out_a_copy_that_lies_apart(self):
        work = self.copy("three")
        self.lay(work)
        real = [r for r in self.section(keeping.CURATED) if r[2] != PLANNED]
        self.assertTrue(real)
        gone, places = real[0][0], {r[0] for r in self.section(keeping.BACKUP)}
        self.assertNotIn(gone, places)
        db = inventory.connect(work, write=True)
        chosen.take(db, [json.dumps({"file": self.found.ids[gone], "answer": "out"})])
        db.close()
        self.lay(work)
        self.assertNotIn(self.found.sets[gone], {self.found.sets[r[0]] for r in self.section(keeping.CURATED)})
        self.assertIn(gone, {r[0] for r in self.section(keeping.BACKUP)}, "it is an ordinary copy again")

    def test_the_list_for_claude_says_how_many_follow(self):
        self.lay(self.copy("three"))
        with mock.patch.object(chosen, "LISTED", 3):
            text, more = chosen.listing(self.found)
            rest, none = chosen.listing(self.found, 3 + more - 1)
        self.assertEqual((len(text.splitlines()), len(rest.splitlines()), none), (3, 1, 0))

    def test_only_a_doubtful_reason_leaves_a_file_with_the_persons_own(self):
        work = self.copy("one")
        db = inventory.connect(work, write=True)
        id = db.execute("SELECT s.file_id FROM sorted s JOIN files f ON f.id = s.file_id WHERE s.answer = 'theirs' AND f.kind = 'document' AND f.id NOT IN (SELECT file_id FROM copies)").fetchone()[0]
        for rule, sure, whose in (("claude", 0.7, 2), ("claude", 0.5, 1), ("person", 0.5, 2), ("download mark", 0.75, 2), ("program text", 0.65, 1), ("book", 0.75, 1), ("book", 0.88, 2)):
            db.execute("UPDATE sorted SET confidence = ?, reason_id = ? WHERE file_id = ?", (sure, inventory.reason_id(db, rule, "A reason."), id))
            db.commit()
            found = labels.label_inventory(work, Facets({"facets": []}))
            self.assertEqual(found.whose[list(found.ids).index(id)], whose, (rule, sure))
        db.close()

    def test_the_page_begins_with_the_two_maps_that_everyone_gets(self):
        self.lay(self.copy("one"))
        self.assertEqual([m["name"] for m in build.gallery(self.found)[:2]], ["Where they are now", "Originals, backup, selection"])
        self.assertIn('id="kept-files"', build.build(self.found))

    def test_an_empty_list_makes_a_page_too(self):
        inventory.connect(self.home / "none", write=True).close()
        self.lay(self.home / "none")
        build.build(self.found)

    def test_the_disk_is_noted_once_and_goes_along_to_another_computer(self):
        folder = self.home / "docs"
        folder.mkdir()
        (folder / "a.txt").write_text("a")
        code, out = quietly("run", folder, "--work", self.home / "first", "--pause", "none", "--computer", "PC")
        self.assertEqual(code, 0, out)
        db = inventory.connect(self.home / "first", write=True)
        db.execute("DELETE FROM disks")
        disks.keep(db, lambda path: "disk 7")
        disks.keep(db, lambda path: "asked again")
        self.assertEqual([r[0] for r in db.execute("SELECT disk FROM disks")], ["disk 7"])
        db.close()
        target = self.copy("one")
        code, out = quietly("join", self.home / "first", "--work", target, "--pause", "none")
        self.assertEqual(code, 0, out)
        db = inventory.connect(target)
        self.assertEqual([r[0] for r in db.execute("SELECT disk FROM disks WHERE root_id IN (SELECT root_id FROM joined)")], ["disk 7"])
        db.close()

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_the_pages_own_tests(self):
        done = subprocess.run(["node", "--test", str(REPO / "tests" / "keeping.test.js")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
