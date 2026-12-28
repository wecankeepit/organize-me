"""A whole computer as the listed folder, and one map from the lists of several computers."""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tidy  # noqa: E402,F401
from test_aside import Facets, computers, labels, quietly  # noqa: E402
from organize_me import clock, drives, inventory, scan  # noqa: E402
from organize_me.facets import facts  # noqa: E402
from organize_me.maps import build  # noqa: E402

MOUNTS = """22 29 0:21 / /proc rw - proc proc rw
29 1 259:2 / / rw - ext4 /dev/nvme0n1p2 rw
30 29 259:3 / /home rw shared:1 - ext4 /dev/nvme0n1p3 rw
31 29 7:0 / /snap/core/1 ro - squashfs /dev/loop0 ro
32 29 259:2 /var/data /srv/data rw - ext4 /dev/nvme0n1p2 rw
33 29 8:1 / /media/ada/Old\\040disk rw - ext4 /dev/sda1 rw
34 29 0:50 / /home/ada/nas rw - nfs4 nas:/all rw
35 29 0:40 /@snap /.snapshots rw - btrfs /dev/sdb1 rw
36 29 259:3 / /again rw - ext4 /dev/nvme0n1p3 rw"""


class WholeComputer(unittest.TestCase):
    def places(self, root, system, devices, table=""):
        real = lambda path: types.SimpleNamespace(st_dev=devices.get(path, 1))  # noqa: E731
        with mock.patch.object(drives.os, "lstat", real), mock.patch.object(drives.os.path, "isdir", lambda p: True), mock.patch.object(drives.os.path, "realpath", lambda p: p):
            return drives.Places(root, system, table)

    def why(self, places, path, device=1):
        return places.why_not(path, types.SimpleNamespace(st_dev=device))

    @unittest.skipIf(os.name == "nt", "Windows gives no drive numbers here, and needs none: a drive in a folder is a link there")
    def test_a_mac_shows_its_two_volumes_as_one_and_lists_them_once(self):
        places = self.places("/", "darwin", {drives.MAC_DATA: 2})
        self.assertIsNone(self.why(places, "/Users", 2))
        self.assertIsNone(self.why(places, "/usr", 1))
        self.assertEqual(self.why(places, "/System/Volumes", 1), drives.AGAIN)
        self.assertEqual(self.why(places, "/Volumes/Backup", 3), drives.OTHER)
        self.assertEqual(self.why(self.places("/Users/ada", "darwin", {}), "/Users/ada/Share", 3), drives.OTHER)

    def test_linux_goes_into_its_own_disks_and_nothing_else(self):
        places = self.places("/", "linux", {"/home": 2}, MOUNTS)
        self.assertIsNone(self.why(places, "/home", 2))
        self.assertIsNone(self.why(places, "/usr"))
        for path, why in (("/proc", drives.OTHER), ("/snap/core/1", drives.OTHER), ("/srv/data", drives.AGAIN), ("/media/ada/Old disk", drives.OTHER), ("/home/ada/nas", drives.OTHER),
                          ("/.snapshots", drives.OTHER), ("/again", drives.AGAIN)):
            self.assertEqual(self.why(places, path), why, path)
        # The plugged-in drive itself can be listed when the person names it.
        self.assertIsNone(self.why(self.places("/media/ada/Old disk", "linux", {}, MOUNTS), "/media/ada/Old disk/Photos"))

    def test_the_work_folder_is_known_by_its_place_however_it_is_written(self):
        with mock.patch.object(drives.os.path, "realpath", lambda p: p), mock.patch.object(drives.os.path, "normcase", str.lower):
            self.assertEqual(drives.plain("\\\\?\\C:\\Users\\Ada\\organize-me"), drives.plain("c:\\users\\ada\\organize-me"))

    def test_links_loops_and_folders_in_the_cloud(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            (home / "drive" / "Cloud" / "Letters").mkdir(parents=True)
            (home / "drive" / "Cloud" / "Letters" / "a.docx").write_text("a")
            os.symlink(home / "drive", home / "drive" / "loop")
            os.utime(home / "drive" / "Cloud", (1e9, 1e9))      # to know it by, because Windows gives no number for a folder in a list
            real = scan.cloud_only
            in_cloud = lambda info: info.st_mtime == 1e9 or real(info)  # noqa: E731
            with mock.patch.object(scan, "cloud_only", in_cloud):
                quietly("run", home / "drive", "--work", home / "work", "--pause", "none")
                db = inventory.connect(home / "work")
                self.assertEqual([tuple(r) for r in db.execute("SELECT path, kind FROM inventory")], [("loop", "link")])
                self.assertEqual(db.execute("SELECT why FROM dirs WHERE name = 'Cloud'").fetchone()[0], drives.CLOUD)
                db.close()
                out = quietly("run", "--work", home / "work", "--cloud-names")[1]
                self.assertIn("Listed 2 files", out)

    def test_folders_that_a_system_and_its_programs_keep(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            mac = "Users/ada/Library/"
            files = {mac + "Mobile Documents/com~apple~CloudDocs/Plans.pages": "mine", mac + "CloudStorage/OneDrive-Personal/Invoice 7.pdf": "mine", mac + "Application Support/Tool/state.pages": "theirs",
                     "Games/steamapps/common/Hill/intro.mp4": "theirs", "PerfLogs/a.txt": "theirs", "home/ada/.config/tool/notes.txt": "theirs", "home/ada/Notes.odt": "mine"}
            for name in files:
                (home / "drive" / name).parent.mkdir(parents=True, exist_ok=True)
                (home / "drive" / name).write_text(name)
            quietly("run", home / "drive", "--work", home / "work", "--pause", "none")
            db = inventory.connect(home / "work")
            self.assertEqual({r["path"]: r["answer"] for r in db.execute("SELECT path, answer FROM inventory")}, files)
            db.close()


class Several(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp())
        computers.make(cls.home / "desks")
        cls.desks = sorted((cls.home / "desks").iterdir())
        cls.lists = []
        for desk in cls.desks:
            code, out = quietly("run", desk, "--work", cls.home / desk.name, "--pause", "none", "--computer", desk.name.title())
            assert code == 0, out
            code, out = quietly("pack", "--work", cls.home / desk.name)
            assert code == 0, out
            cls.lists.append(next((cls.home / desk.name).glob("list-of-*.zip")))
        quietly("run", *cls.desks, "--work", cls.home / "all", "--pause", "none")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.home)

    def setUp(self):
        self.work = self.home / "work"
        shutil.copytree(self.home / self.desks[0].name, self.work)
        self.addCleanup(shutil.rmtree, self.work)

    def rows(self, work, columns="path, answer"):
        db = inventory.connect(work)
        try:
            return sorted(tuple(r) for r in db.execute("SELECT UPPER(root), %s FROM inventory" % columns))
        finally:
            db.close()

    def test_joined_lists_say_the_same_as_one_list_of_everything(self):
        self.assertEqual([p.name for p in self.lists], ["list-of-Ivo-Laptop.zip", "list-of-Kitchen-Pc.zip", "list-of-Nell-Studio.zip", "list-of-Old-Tower.zip"])
        code, out = quietly("join", *self.lists[1:], "--work", self.work)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.rows(self.work), self.rows(self.home / "all"))
        # A copy under another name is recognized only by opening both files, which can't be done from here.
        copies = lambda work: {r[:2] for r in self.rows(work, "path, copy_evidence") if r[2]}  # noqa: E731
        opened = {r[:2] for r in self.rows(self.home / "all", "path, copy_evidence") if r[2] in ("parts", "whole")}
        self.assertLessEqual(copies(self.work), copies(self.home / "all"))
        self.assertLessEqual(copies(self.home / "all") - copies(self.work), opened)
        found = labels.label_inventory(self.work, Facets({"facets": []}))
        self.assertEqual(set(found.addresses), {"Ivo Laptop, IVO LAPTOP", "Kitchen Pc, KITCHEN PC", "Nell Studio, NELL STUDIO", "Old Tower, OLD TOWER"})
        self.assertEqual(set(found.computers.values()), {"Kitchen Pc", "Nell Studio", "Old Tower"})
        # The page must not offer to open what is on another computer.
        self.assertTrue(all(found.aside.shut[i] for i, where in enumerate(found.codes["where"]) if not found.facet("where").path(where)[0].startswith("Ivo")))

    def test_nothing_is_opened_or_listed_on_another_computer(self):
        quietly("join", self.lists[1], "--work", self.work)
        opened = []
        real = os.open
        with mock.patch.object(os, "open", lambda path, *rest, **more: opened.append(str(path)) or real(path, *rest, **more)):
            for command in (("run",), ("next", "--count", "5"), ("pictures", "--count", "5"), ("copies",)):
                code, out = quietly(*command, "--work", self.work)
                self.assertEqual(code, 0, out)
        self.assertEqual([p for p in opened if "KITCHEN" in p], [])
        self.assertIn("listed on that computer", quietly("status", "--work", self.work)[1])

    def test_a_newer_list_takes_the_place_of_the_older_and_files_keep_their_numbers(self):
        kitchen = self.home / "kitchen"
        shutil.copytree(self.home / "KITCHEN PC", kitchen)
        self.addCleanup(shutil.rmtree, kitchen)
        quietly("join", kitchen, "--work", self.work)
        numbers = lambda: {r[1]: r[2] for r in self.rows(self.work, "path, id") if r[0] == "KITCHEN PC"}  # noqa: E731
        before = numbers()
        folder = {"root": 2, "folder": "Users/family/Movies", "answer": "mine", "reason": "Answered here."}
        (self.work / "a.jsonl").write_text(json.dumps(folder))
        self.assertEqual(quietly("answer", self.work / "a.jsonl", "--work", self.work)[0], 0)
        db = inventory.connect(kitchen, write=True)
        gone, last = db.execute("SELECT id FROM files LIMIT 1").fetchone()[0], db.execute("SELECT MAX(id) FROM files").fetchone()[0]
        db.execute("DELETE FROM files WHERE id = ?", (gone,))
        db.execute("INSERT INTO files (id, dir_id, name, ext, kind, size) VALUES (?, 1, 'New letter.docx', 'docx', 'document', 9)", (last + 1,))
        db.commit()
        db.close()
        code, out = quietly("join", kitchen, "--work", self.work)
        self.assertEqual(code, 0, out)
        after = numbers()
        self.assertEqual((set(after) - set(before), len(set(before) - set(after))), ({"New letter.docx"}, 1))
        self.assertTrue(all(after[p] == before[p] for p in after if p in before))
        self.assertEqual({r[2] for r in self.rows(self.work, "folder, answer") if r[:2] == ("KITCHEN PC", "Users/family/Movies")}, {"mine"})
        self.assertEqual(len(self.ask("SELECT id FROM roots")), 2)

    def ask(self, sql):
        db = inventory.connect(self.work)
        try:
            return [tuple(r) for r in db.execute(sql)]
        finally:
            db.close()

    def test_each_list_keeps_its_own_time_zone(self):
        db = inventory.connect(self.work, write=True)
        self.assertTrue(db.execute("SELECT 1 FROM clocks").fetchone(), "listing keeps the clock")
        db.execute("UPDATE clocks SET jumps = '[[0, -14400]]'")
        db.commit()
        db.close()
        self.assertEqual(quietly("join", self.lists[1], "--work", self.work)[0], 0)
        db = inventory.connect(self.work, write=True)
        away = {r[0] for r in db.execute("SELECT root_id FROM joined")}
        db.execute("UPDATE clocks SET jumps = '[[0, 32400]]' WHERE root_id IN (SELECT root_id FROM joined)")
        db.commit()
        with mock.patch.object(clock, "of_zone", lambda zone=None: clock.UTC):          # maps made on a computer that runs on UTC
            days = {root in away: str(c.day(1277433000)) for root, c in clock.of_roots(db).items()}
            self.assertEqual(days, {False: "2010-06-24", True: "2010-06-25"})
            db.execute("DELETE FROM clocks")
            self.assertEqual({c.jumps[0][1] for c in clock.of_roots(db).values()}, {0}, "an older list goes by the clock here")
        db.close()

    def test_two_computers_may_have_the_same_name_and_the_same_folder(self):
        made = []
        for n, desk in enumerate(self.desks[1:3]):
            made.append(self.home / ("mac%d" % n))
            shutil.copytree(self.home / desk.name, made[-1])
            self.addCleanup(shutil.rmtree, made[-1])
            db = inventory.connect(made[-1], write=True)
            db.execute("UPDATE roots SET path = '/', label = '/', computer = 'Mac'")
            db.commit()
            db.close()
        code, out = quietly("join", *made, "--work", self.work)
        self.assertEqual(code, 0, out)
        found = labels.label_inventory(self.work, Facets({"facets": []}))
        self.assertEqual({n: p for n, p in found.addresses.items() if "Mac" in n}, {"Mac": "/", "Mac 2": "/"})
        self.assertIn('"computers": {"Mac": "Mac", "Mac 2": "Mac 2"}', build.build(found))

    def test_what_was_learned_comes_along_without_the_texts(self):
        kitchen = self.home / "kitchen"
        shutil.copytree(self.home / "KITCHEN PC", kitchen)
        self.addCleanup(shutil.rmtree, kitchen)
        quietly("gates", "--work", kitchen)         # makes the file of readings
        db = sqlite3.connect(kitchen / facts.FILE_NAME)
        db.execute("INSERT OR REPLACE INTO known VALUES (1, ?)", (json.dumps({"type": ["letter", 0.9, "read"]}),))
        db.execute("INSERT OR REPLACE INTO opened VALUES (1, '{}', 'the secret text', NULL)")
        db.commit()
        db.close()
        code, out = quietly("pack", "--work", kitchen)
        self.assertEqual(code, 0, out)
        with zipfile.ZipFile(kitchen / "list-of-Kitchen-Pc.zip") as packed:
            self.assertFalse(any(b"the secret text" in packed.read(n) for n in packed.namelist()))
        code, out = quietly("join", kitchen / "list-of-Kitchen-Pc.zip", "--work", self.work)
        self.assertEqual(code, 0, out)
        self.assertEqual([f["type"][0] for f in facts.load(self.work).values()], ["letter"])

    def test_wrong_files_change_nothing(self):
        before = self.rows(self.work)
        bad = self.home / "bad.zip"
        bad.write_bytes(b"not a list")
        other = self.home / "other.zip"
        with zipfile.ZipFile(other, "w") as z:
            z.writestr("../evil.txt", "x")
        for path in (bad, other, self.home / "missing.zip", self.lists[0]):
            code, out = quietly("join", path, "--work", self.work)
            self.assertEqual(code, 1, out)
        self.assertEqual(self.rows(self.work), before)
        self.assertFalse((self.home / "evil.txt").exists())
        self.assertEqual(quietly("pack", "--work", self.home / "nowhere")[0], 1)


if __name__ == "__main__":
    unittest.main()
