"""The room on drives: what the system says, how it is split, and that shared free space counts once. Everything is invented."""
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from array import array
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]
import tidy  # noqa: E402,F401
from test_aside import quietly  # noqa: E402
from organize_me import inventory, keeping, several, space  # noqa: E402

MB = 1 << 20


class Asked(unittest.TestCase):
    def mac(self, df, said):
        def ask(*command):
            return df.encode() if command[0] == "df" else plistlib.dumps(said[command[-1]]) if command[-1] in said else b""
        return space._mac("/x", ask, lambda path: 4096)

    def test_volumes_of_one_mac_disk_share_their_room(self):
        said = {"/dev/disk3s%d" % n: {"FilesystemType": "apfs", "VolumeUUID": "V%d" % n, "APFSPhysicalStores": [{"APFSPhysicalStore": "disk0s2"}]} for n in (1, 5)}
        said["disk0s2"] = {"DiskUUID": "STORE"}
        got = [self.mac("Filesystem   512-blocks Used Available Capacity Mounted on\n/dev/disk3s%d 2000 %d 900 40%% /x\n" % (n, n * 100), said) for n in (1, 5)]
        self.assertEqual(got, [("STORE", "apfs", 1024000, 460800, 4096)] * 2)

    def test_other_ways_in_which_a_mac_answers(self):
        got = self.mac("Filesystem 1K-blocks Used Available Capacity Mounted on\n/dev/disk4s2 2000 100 1900 6% /Volumes/A B\n", {"/dev/disk4s2": {"FilesystemType": "exfat", "VolumeUUID": "V", "VolumeAllocationBlockSize": 2 * MB}})
        self.assertEqual(got, ("V", "exfat", 2048000, 1945600, 2 * MB))
        self.assertEqual(self.mac("Filesystem 512-blocks Used Available Capacity Mounted on\n//ada@nas/big share 20 10 10 50% /x\n", {}), ("10240", "", 10240, 5120, 4096))
        self.assertIsNone(self.mac("", {}))

    def test_a_computer_that_fails_to_answer_is_no_error(self):
        self.assertIsNone(space.of(str(REPO / "no such folder"), "linux"))

    @unittest.skipIf(sys.platform == "win32", "statvfs")
    def test_this_computer_answers(self):
        _, _, total, free, block = space.of(str(REPO))
        self.assertGreater(total, free)
        self.assertGreater(block, 0)


class Room(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)
        self.db = inventory.connect(self.home, write=True)
        self.addCleanup(self.db.close)

    def root(self, path, files, disk="disk 1"):
        """`files` are (size, cloud, sidecar, hard link)."""
        path = self.home / path
        path.mkdir()
        id = self.db.execute("INSERT INTO roots (path, label, computer, started, finished) VALUES (?, ?, 'PC', 1, 1)", (str(path), path.name)).lastrowid
        folder = self.db.execute("INSERT INTO dirs (root_id, name, path, depth, state) VALUES (?, '', '', 0, 'done')", (id,)).lastrowid
        self.db.executemany("INSERT INTO files (dir_id, name, ext, kind, size, cloud, sidecar, hard_link) VALUES (?, ?, '', 'other', ?, ?, ?, ?)", [(folder, "f%d" % n, *f) for n, f in enumerate(files)])
        if disk:
            self.db.execute("INSERT INTO disks VALUES (?, ?)", (id, disk))
        return id

    def drives(self, said):
        space.keep(self.db, of=lambda path: said)
        return space.drives(self.db, several.shown_as(self.db))

    def test_the_four_parts_add_up_to_the_drive(self):
        self.root("a", [(1, 0, 0, None), (3 * MB, 0, 0, None), (0, 0, 0, None), (900, 1, 0, None), (4096, 0, 1, None), (5, 0, 0, "x"), (5, 0, 0, "x")])
        [one] = self.drives(("p", "exFAT", 100 * MB, 60 * MB, 2 * MB))
        listed = 1 + 3 * MB + 5
        self.assertEqual(one["lost"], (1 + 2 + 1 + 1 + 1) * 2 * MB - listed, "four files, the Mac's small one, and the folder itself; nothing for the empty one and the one in the cloud")
        self.assertEqual(listed + one["lost"] + one["other"] + one["free"], one["total"])

    def test_folders_do_not_count_where_they_take_no_blocks(self):
        self.root("a", [(1, 0, 0, None)])
        self.assertEqual(self.drives(("p", "apfs", 100 * MB, 60 * MB, 4096))[0]["lost"], 4095)

    def test_shared_free_space_counts_once(self):
        self.root("a", [(MB, 0, 0, None)])
        self.root("b", [(MB, 0, 0, None)])
        self.root("c", [(MB, 0, 0, None)], disk="disk 2")
        self.root("d", [(MB, 0, 0, None)], disk=None)
        found = self.drives(("p", "ntfs", 100 * MB, 60 * MB, MB))
        self.assertEqual([(d["roots"], d.get("other")) for d in found], [(["a", "b"], 38 * MB), (["c"], 39 * MB), (["d"], None)])
        self.assertEqual(len({d["name"] for d in found}), 3)

    def test_a_volume_with_a_limit_does_not_make_the_drive_smaller(self):
        self.root("a", [(MB, 0, 0, None)])
        self.root("b", [(MB, 0, 0, None)])
        for big, small in ((1, 2), (2, 1)):
            space.keep(self.db, big, lambda path: ("p", "apfs", 1000 * MB, 600 * MB, 4096))
            space.keep(self.db, small, lambda path: ("p", "apfs", 350 * MB, 300 * MB, 4096))
            [one] = space.drives(self.db, several.shown_as(self.db))
            self.assertEqual((one["total"], one["free"], one["other"]), (1000 * MB, 600 * MB, 398 * MB))

    def test_files_that_take_less_than_their_size_never_make_a_part_negative(self):
        self.root("a", [(90 * MB, 0, 0, None), (1, 0, 0, None)])
        [one] = self.drives(("p", "ntfs", 100 * MB, 60 * MB, MB))
        self.assertEqual((one["lost"], one["other"]), (0, 0))

    def test_free_space_is_measured_again_and_a_drive_that_is_gone_keeps_the_last_answer(self):
        self.root("a", [(MB, 0, 0, None)])
        self.drives(("p", "ntfs", 100 * MB, 60 * MB, MB))
        self.assertEqual(self.drives(("p", "ntfs", 100 * MB, 50 * MB, MB))[0]["free"], 50 * MB)
        (self.home / "a").rmdir()
        self.assertEqual(self.drives(("p", "ntfs", 100 * MB, 1 * MB, MB))[0]["free"], 50 * MB)

    def test_it_goes_along_to_another_computer(self):
        folder = self.home / "docs"
        folder.mkdir()
        (folder / "a.txt").write_text("a")
        self.assertEqual(quietly("run", folder, "--work", self.home / "first", "--pause", "none", "--computer", "PC")[0], 0)
        db = inventory.connect(self.home / "first", write=True)
        db.execute("INSERT OR REPLACE INTO disks VALUES (1, 'disk 7')")
        space.keep(db, of=lambda path: ("p", "ntfs", 100 * MB, 60 * MB, MB))
        db.close()
        code, out = quietly("join", self.home / "first", "--work", self.home / "second", "--pause", "none")
        self.assertEqual(code, 0, out)
        db = inventory.connect(self.home / "second")
        self.addCleanup(db.close)
        [one] = space.drives(db, several.shown_as(db))
        self.assertEqual((one["total"], one["free"], one["pool"]), (100 * MB, 60 * MB, "disk 7, p"))


class Fits(unittest.TestCase):
    def test_copies_are_suggested_only_where_they_fit(self):
        sizes = {"A": array("d", [1.0] * 10), "B": array("d", [5.0])}
        room = lambda free, block: [{"free": free, "block": block}]  # noqa: E731
        listed = {"A": 10, "B": 5, "C": 0}
        go = lambda rooms: keeping._targets(["B", "C", "A"], sizes, listed, rooms, {"C"})  # noqa: E731
        self.assertEqual(go({})[0]["A"], "B")
        self.assertEqual(go({"B": room(10, 1)}), ({"A": "B", "B": "A", "C": "B"}, []), "the cloud drive holds less than that so far")
        self.assertEqual(go({"B": room(39, 4)})[0]["A"], keeping.SECOND, "ten small files take forty bytes in blocks of four")
        self.assertEqual(go({"B": room(39, 4)})[1], ["B"])

    def test_copies_of_two_drives_share_the_room(self):
        sizes = {"A": array("d", [6.0]), "B": array("d", [5.0])}
        target, full = keeping._targets(["C", "A", "B"], sizes, {}, {"C": [{"free": 10, "block": 1}], "A": [{"free": 0, "block": 1}], "B": [{"free": 0, "block": 1}]}, ())
        self.assertEqual((target["A"], target["B"], "C" in full), ("C", keeping.SECOND, True))


class Page(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_the_pages_own_tests(self):
        done = subprocess.run(["node", "--test", str(REPO / "tests" / "space.test.js")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
