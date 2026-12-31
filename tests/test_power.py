"""What a person owns and rents: what each system says of itself, what that adds up to, and that nothing unknown makes a total quietly too low. All computers are invented."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "examples" / "invented"), str(REPO / "tests")]
import tidy  # noqa: E402,F401
from test_aside import quietly  # noqa: E402
import owned  # noqa: E402
from organize_me import inventory, listed, power, several  # noqa: E402
from organize_me.work import Refused  # noqa: E402


def ghz(x):
    return round(x / 1e9, 1) if x else x


class Asked(unittest.TestCase):
    def test_a_mac_with_apples_chip(self):
        said = {"hw.nperflevels": "3", "hw.perflevel0.physicalcpu": "2", "hw.perflevel1.physicalcpu": "4", "hw.perflevel2.physicalcpu": "6", "machdep.cpu.brand_string": "Apple M6"}
        shown = json.dumps({"SPDisplaysDataType": [{"_name": "Apple M6", "sppci_model": "Apple M6", "sppci_cores": "12"}]})
        has = power.clean(power._mac(lambda *c: shown if "profiler" in c[0] else said.get(c[-1], "") + "\n"))
        self.assertEqual((ghz(power.cpu_hz(has["cpus"][0])), ghz(power.gpu_hz(has["gpus"][0]))), (45.0, 2611.2))

    def test_an_older_mac(self):
        said = {"hw.physicalcpu": "6", "hw.cpufrequency": "2600000000", "machdep.cpu.brand_string": "Intel(R) Core(TM) i7-9750H CPU @ 2.60GHz"}
        shown = json.dumps({"SPDisplaysDataType": [{"sppci_model": "Intel UHD Graphics 630"}, {"sppci_model": "AMD Radeon Pro 5300M"}]})
        has = power.clean(power._mac(lambda *c: shown if "profiler" in c[0] else said.get(c[-1], "")))
        self.assertEqual(ghz(power.cpu_hz(has["cpus"][0])), 15.6)
        self.assertTrue(all(power.gpu_hz(g) for g in has["gpus"]))

    def test_windows(self):
        has = power.clean(power._windows(lambda *c: '{"gpus":[{"name":"NVIDIA GeForce RTX 3060"}],"cpus":[{"cores":[{"hz":3700000000,"count":6}],"name":"Invented 6-Core"}]}'))
        self.assertEqual((ghz(power.cpu_hz(has["cpus"][0])), ghz(power.gpu_hz(has["gpus"][0]))), (22.2, 6291.8))

    def test_linux_counts_each_core_once_and_no_made_up_card(self):
        at = Path(tempfile.mkdtemp())

        def put(path, text):
            (at / path).parent.mkdir(parents=True, exist_ok=True)
            (at / path).write_text(text + "\n")

        for n, core in enumerate("0101"):
            cpu = "sys/devices/system/cpu/cpu%d/" % n
            put(cpu + "topology/core_id", core)
            put(cpu + "topology/physical_package_id", "0")
            put(cpu + "acpi_cppc/nominal_freq", "4200")
            put(cpu + "cpufreq/cpuinfo_max_freq", "5000000")
        put("proc/cpuinfo", "processor\t: 0\nmodel name\t: Invented 2-Core\n\nprocessor\t: 1\nmodel name\t: Invented 2-Core")
        for address, vendor in (("0000:0b:00.0", "0x1002"), ("0000:00:01.0", "0x1af4")):
            put("sys/bus/pci/devices/%s/class" % address, "0x030000")
            put("sys/bus/pci/devices/%s/vendor" % address, vendor)
            put("sys/bus/pci/devices/%s/device" % address, "0x0001")
        put("sys/class/kfd/kfd/topology/nodes/1/properties", "simd_count 4\ngfx_target_version 100306\nlocation_id 2816\ndomain 0\nmax_engine_clk_fcompute 2200")
        has = power.clean(power._linux(str(at / "sys"), str(at / "proc"), lambda *c: ""))
        self.assertEqual(has, {"cpus": [{"name": "Invented 2-Core", "cores": [{"count": 2, "hz": 4200000000}]}], "gpus": [{"name": "0x1002 0x0001", "units": 128, "hz": 2200000000}]})
        self.assertEqual(ghz(power.gpu_hz(has["gpus"][0])), 281.6)

    def test_this_computer_is_no_error(self):
        power.of()

    def test_names_of_cards(self):
        same = power._of_name("NVIDIA GeForce GTX 1660 Ti")
        self.assertEqual(ghz(same), 2718.7)
        self.assertEqual(power._of_name("NVIDIA Corporation TU116 [GeForce GTX 1660 Ti]"), same)
        self.assertNotEqual(power._of_name("NVIDIA GeForce RTX 4060 Laptop GPU"), power._of_name("NVIDIA GeForce RTX 4060"))
        for name in ("AMD Radeon 780M Graphics", "Intel(R) Iris(R) Xe Graphics", "Intel(R) UHD Graphics 620", "Advanced Micro Devices, Inc. [AMD/ATI] Navi 21 [Radeon RX 6800/6800 XT / 6900 XT]"):
            self.assertTrue(power._of_name(name), name)
        for name in ("", "Intel(R) UHD Graphics", "AMD Radeon(TM) Graphics", "Graphics of a phone", "NVIDIA GeForce RTX 9999"):
            self.assertIsNone(power._of_name(name), name)
        ryzen, laptop = ({"name": "AMD Ryzen %s" % n} for n in ("5 7600X 6-Core Processor", "7 7840HS w/ Radeon 780M Graphics"))
        self.assertEqual([ghz(power.gpu_hz({"name": "AMD Radeon(TM) Graphics"}, [c])) for c in (ryzen, laptop)], [281.6, None])

    def test_every_iphone_is_complete(self):
        for number in ("10,3", "11,8", "12,1", "13,2", "14,5", "14,7", "15,4", "16,1", "17,3", "17,5", "18,1", "18,4"):
            has = power.iphone("iPhone" + number)
            self.assertTrue(power.cpu_hz(has["cpus"][0]) and power.gpu_hz(has["gpus"][0]), number)
        self.assertIsNone(power.iphone("iPhone99,1"))
        self.assertIsNone(power.iphone("iPad14,1"))

    def test_a_strange_value_never_stops_a_list(self):
        for odd in (None, 5, [], {}, {"cpus": 7}, {"cpus": [None, 3]}, "text"):
            self.assertIsNone(power.clean(odd))
        has = power.clean({"cpus": [{"name": 4, "cores": [{"count": -1, "hz": "fast"}, 2]}], "gpus": [{"name": "a\nb", "cores": True, "hz": 1e30}]})
        self.assertEqual(has, {"cpus": [{"name": "", "cores": [{}]}], "gpus": [{"name": "a b"}]})
        self.assertIsNone(power.cpu_hz(has["cpus"][0]))
        listed.build(Path(tempfile.mkdtemp()) / "built", [json.dumps(x) for x in ({"format": listed.FORMAT, "version": 1, "machine": {"cpus": {"a": 1}}}, {"end": True, "files": 0})])

    def test_amounts(self):
        self.assertEqual([power.amount(n, "B") for n in (0, 999, 1500, 99e9, 999.7e9, 9.96e12, 23e12)], ["0 B", "999 B", "1.5 KB", "99 GB", "1.0 TB", "10 TB", "23 TB"])


class Total(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        owned.build(self.work)
        self.db = inventory.connect(self.work, write=True)
        self.addCleanup(self.db.close)

    def sums(self):
        from organize_me.facets import labels
        from organize_me.facets.rules import Facets
        from organize_me.mapping import NO_FACETS
        self.db.commit()
        return labels.label_inventory(self.work, Facets(NO_FACETS)).owned

    def test_the_line(self):
        said = self.sums()
        self.assertEqual(power.text(said), "Owned: 60 GHz (3 of 4 CPUs), 8.8 THz (3 of 4 GPUs), 6.0 TB (6 drives)\nRented: 100 GB")
        self.assertTrue(any("not known yet: Old laptop" in line for line in said["more"]))

    def test_one_disk_counts_once(self):
        """Two parts of one disk add up and are one drive; a server that two computers show is one too."""
        ids = {r["path"]: r["id"] for r in self.db.execute("SELECT id, path FROM roots")}
        self.db.execute("UPDATE disks SET disk = 'Studio PC 1' WHERE root_id = ?", (ids["Studio PC: D:\\"],))
        self.assertEqual(self.sums()["owned"][2], "6.0 TB (5 drives)")
        for path in ("Studio PC: D:\\", "Old laptop: /"):
            self.db.execute("UPDATE disks SET disk = 'server nas' WHERE root_id = ?", (ids[path],))
            self.db.execute("UPDATE room SET pool = 'server nas, 1', total = 4000000000000 WHERE root_id = ?", (ids[path],))
        self.assertEqual(self.sums()["owned"][2], "5.8 TB (5 drives)")

    def test_what_is_not_known_is_said(self):
        for table in ("machines", "room", "plans"):
            self.db.execute("DELETE FROM %s" % table)
        said = self.sums()
        self.assertEqual(said["owned"], ["4 CPUs, speed not known", "4 GPUs, speed not known", "6 drives, size not known"])
        self.assertEqual(said["rented"], "343 MB in use")

    def test_without_a_cloud(self):
        self.db.execute("DELETE FROM joined WHERE source LIKE 'cloud:%'")
        self.assertEqual(self.sums()["rented"], "nothing yet")

    def test_the_plan_in_the_persons_words(self):
        self.assertEqual(quietly("plan", "google drive", "2 TB", "--work", self.work)[0], 0)
        self.assertEqual(self.sums()["rented"], "2.0 TB")
        self.assertEqual(self.db.execute("SELECT bytes, used FROM plans").fetchone()[:], (2 << 40, None))
        for name, size in (("Google Drive", "much"), ("Dropbox", "2 TB")):
            with self.assertRaises(Refused):
                power.plan(self.db, name, size)

    def cloud(self):
        from organize_me import space
        [one] = [d for d in space.drives(self.db, several.shown_as(self.db)) if d["name"] == "Google Drive"]
        space.add_plans(self.db, [one])
        return one

    def test_a_cloud_drive_is_as_large_as_its_plan(self):
        GB = 1 << 30
        one, mine = self.cloud(), power.space.own(self.db, self.cloud()["ids"])
        self.assertGreater(mine, 0)
        self.assertEqual((one["total"], one["free"], one["other"], one["own"]), (100 * GB, 62 * GB, 38 * GB - mine, mine))
        self.assertEqual(one["free"] + one["other"] + one["own"] + one["lost"], one["total"])
        power.plan(self.db, "Google Drive", "100 GB")
        one = self.cloud()
        self.assertNotIn("free", one)
        self.assertEqual((one["unclear"], one["other"]), (100 * GB - mine, 0))
        power.plan(self.db, "Google Drive", "100 GB", "1 MB")           # said before the newest files came
        self.assertEqual((self.cloud()["free"], self.cloud()["other"]), (100 * GB - mine, 0))
        power.plan(self.db, "Google Drive", "15 GB", "17 GB")           # more than the plan holds
        self.assertEqual((self.cloud()["free"], self.cloud()["other"]), (0, 17 * GB - mine))
        self.db.execute("DELETE FROM plans")
        self.assertNotIn("total", self.cloud())

    def test_what_others_shared_takes_no_room(self):
        before = self.cloud()
        root = before["ids"][0]
        top = self.db.execute("SELECT id FROM dirs WHERE root_id = ? AND parent_id IS NULL", (root,)).fetchone()[0]
        for name in ("Shared with me", "Shared drives"):
            folder = self.db.execute("INSERT INTO dirs (root_id, parent_id, name, path, depth, state) VALUES (?, ?, ?, ?, 1, 'done')", (root, top, name, name)).lastrowid
            self.db.execute("INSERT INTO files (dir_id, name, ext, kind, size, cloud) VALUES (?, 'film.mp4', 'mp4', 'video', 5000000000, 2)", (folder,))
        self.assertEqual(self.cloud(), before)

    def test_missing_copies_go_to_a_cloud_with_room(self):
        from organize_me import keeping
        missing, listed_there = {"Mac": [5000]}, {"Google Drive": 100}
        go = lambda rooms: keeping._targets(["Google Drive", "Mac"], missing, listed_there, keeping._left(rooms), {"Google Drive"})[0]["Mac"]  # noqa: E731
        self.assertEqual([go({}), go({"Google Drive": [{"free": 9000, "block": 1}]}), go({"Google Drive": [{"free": 90, "block": 1}]})], [keeping.SECOND, "Google Drive", keeping.SECOND])

    def test_a_plan_noted_by_the_first_version(self):
        self.db.execute("DROP TABLE plans")
        self.db.execute("CREATE TABLE plans (root_id INTEGER PRIMARY KEY, bytes INTEGER NOT NULL)")
        self.db.execute("INSERT INTO plans SELECT root_id, 15000000000 FROM joined WHERE source LIKE 'cloud:%'")
        self.db.commit()
        db = inventory.connect(self.work, write=True)
        self.assertEqual(db.execute("SELECT bytes, used, said FROM plans").fetchone()[:], (15 << 30, None, None))
        db.close()
        self.assertEqual(self.sums()["rented"], "15 GB")

    def test_a_computer_that_says_nothing_keeps_what_is_known(self):
        self.db.execute("INSERT INTO roots (path, label, computer, started, finished) VALUES (?, 'x', 'here', 1, 1)", (tempfile.mkdtemp(),))
        power.keep(self.db, lambda: owned.PC)
        before = self.db.execute("SELECT COUNT(*) FROM machines").fetchone()[0]
        power.keep(self.db, lambda: None)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM machines").fetchone()[0], before)

    def test_a_packed_list_takes_it_along(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "a.txt").write_text("a")
        there, here = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        self.assertEqual(quietly("scan", folder, "--work", there, "--pause", "none")[0], 0)
        self.assertEqual(quietly("pack", "--work", there)[0], 0)
        self.assertEqual(quietly("join", next(there.glob("list-of-*.zip")), "--work", here)[0], 0)
        found = []
        for work in (there, here):
            db = inventory.connect(work)
            found.append([r[0] for r in db.execute("SELECT facts FROM machines")])
            db.close()
        self.assertEqual(*found)


if __name__ == "__main__":
    unittest.main()
