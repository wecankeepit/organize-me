"""How fast drives are, which speed files need, what formats mean, and which drive would gain from another one. Everything is invented."""
import hashlib
import json
import os
import plistlib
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
from test_aside import quietly  # noqa: E402
import speeds  # noqa: E402
from organize_me import formats, inventory, listed, media, reform, speed  # noqa: E402
from organize_me.facets import labels  # noqa: E402
from organize_me.facets.rules import Facets  # noqa: E402
from organize_me.mapping import NO_FACETS  # noqa: E402
from organize_me.maps import build  # noqa: E402
from organize_me.media import CABLE, CARD, INSIDE, NETWORK, NVME, SLOW_CABLE, SOLID, SPINS, THUNDERBOLT  # noqa: E402

GB = 10**9


class Mac(unittest.TestCase):
    def ask(self, whole, volume=None, df="/dev/disk4s2"):
        said = {"/dev/disk4s2": volume or {"ParentWholeDisk": "disk4"}, "disk0s2": {"ParentWholeDisk": "disk4"}, "disk4": whole}
        lines = "Filesystem 512-blocks Used Available Capacity Mounted on\n%s 20 10 10 50%% /x\n" % df
        return media._mac("/x", lambda *c: lines.encode() if c[0] == "df" else plistlib.dumps(said[c[-1]]) if c[-1] in said else b"")

    def test_kinds(self):
        for whole, wanted in (({"BusProtocol": "Apple Fabric", "Internal": True, "SolidState": True}, (SOLID, NVME)),
                              ({"BusProtocol": "PCI-Express", "Internal": False, "SolidState": True}, (SOLID, THUNDERBOLT)),
                              ({"BusProtocol": "USB", "Internal": False, "SolidState": False}, (SPINS, CABLE)),
                              ({"BusProtocol": "USB", "Internal": False}, ("", CABLE)),
                              ({"BusProtocol": "SATA", "Internal": True, "SolidState": False}, (SPINS, INSIDE)),
                              ({"BusProtocol": "Secure Digital", "Internal": True}, (SOLID, CARD)),
                              ({"BusProtocol": "Disk Image", "VirtualOrPhysical": "Virtual"}, ("", ""))):
            self.assertEqual(self.ask(whole), wanted, whole)

    def test_apfs_is_asked_by_the_disk_under_it(self):
        self.assertEqual(self.ask({"BusProtocol": "USB", "Internal": False, "SolidState": True}, {"ParentWholeDisk": "disk9", "APFSPhysicalStores": [{"APFSPhysicalStore": "disk0s2"}]}), (SOLID, CABLE))

    def test_network_and_silence(self):
        self.assertEqual(self.ask({}, df="//ada@shelf/big"), ("", NETWORK))
        self.assertEqual(media._mac("/x", lambda *c: b""), ("", ""))


class Windows(unittest.TestCase):
    def said(self, text, path="D:\\x"):
        return media._windows(path, lambda *c: text.encode())

    def test_kinds(self):
        for text, wanted in (("SSD;NVMe;0", (SOLID, NVME)), ("HDD;SATA;7200", (SPINS, INSIDE)), ("Unspecified;USB;4294967295", ("", CABLE)), ("Unspecified;USB;5400", (SPINS, CABLE)),
                             ("Unspecified;NVMe;0", (SOLID, NVME)), ("SSD;SATA;0\r\nHDD;SATA;7200\r\n", (SPINS, INSIDE)), ("net \\\\shelf\\big", ("", NETWORK)), ("", ("", "")), ("net ", ("", ""))):
            self.assertEqual(self.said(text), wanted, text)
        self.assertEqual(self.said("", "\\\\shelf\\big\\x"), ("", NETWORK))
        self.assertEqual(self.said("", "\\\\?\\UNC\\shelf\\big"), ("", NETWORK))


@unittest.skipIf(sys.platform == "win32", "folders of a Linux system")
class Linux(unittest.TestCase):
    def setUp(self):
        self.sys = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.sys)

    def disk(self, at, turns, page=None, **files):
        disk = self.sys / at
        (disk / "queue").mkdir(parents=True)
        (disk / "device").mkdir()
        (disk / "queue" / "rotational").write_text(turns)
        if page:
            (disk / "device" / "vpd_pgb1").write_bytes(page)
        for name, text in files.items():
            (disk.parent / name).write_text(text)
        return media._linux_disk(str(disk), str(self.sys))

    def test_kinds(self):
        self.assertEqual(self.disk("devices/pci0/nvme0n1", "0"), (SOLID, NVME))
        self.assertEqual(self.disk("devices/pci1/nvme1n1", "0", removable="removable"), (SOLID, THUNDERBOLT))
        self.assertEqual(self.disk("devices/ata1/sda", "1"), (SPINS, INSIDE))
        self.assertEqual(self.disk("devices/usb1/sdb", "0", speed="5000"), (SOLID, CABLE))
        self.assertEqual(self.disk("devices/usb2/sdc", "0", speed="480"), (SOLID, SLOW_CABLE))
        self.assertEqual(self.disk("devices/virtio1/vda", "1"), ("", ""))

    def test_a_usb_drive_spins_only_when_it_names_its_turns(self):
        self.assertEqual(self.disk("devices/usb3/sdd", "1", speed="5000"), ("", CABLE), "Linux says so of every drive that is silent")
        self.assertEqual(self.disk("devices/usb4/sde", "1", b"\0\xb1\0\x3c" + (5400).to_bytes(2, "big"), speed="5000"), (SPINS, CABLE))
        self.assertEqual(self.disk("devices/usb5/sdf", "1", b"\0\xb1\0\x3c\0\0", speed="5000"), ("", CABLE))


class Tiers(unittest.TestCase):
    def test_tiers(self):
        for kind, link, nvme, wanted in ((SOLID, NVME, True, media.FAST), (SOLID, INSIDE, False, media.FAST), (SOLID, INSIDE, True, media.MIDDLE), (SOLID, CABLE, False, media.MIDDLE), (SOLID, SLOW_CABLE, False, media.SLOW),
                                         (SPINS, INSIDE, False, media.SLOW), ("", NETWORK, False, media.SLOW), ("", CABLE, False, media.UNKNOWN), ("", "", False, media.UNKNOWN)):
            self.assertEqual(media.tier(kind, link, nvme), wanted, (kind, link))

    def test_times_of_reads(self):
        self.assertEqual(media.judge([0.0002] * 24), SOLID)
        self.assertEqual(media.judge([0.009] * 10 + [0.0001] * 14), SPINS, "some came from memory")
        self.assertEqual(media.judge([0.002] * 24), "", "neither")
        self.assertEqual(media.judge([0.0002] * 20 + [0.009] * 4), "", "not clear enough")
        self.assertEqual(media.judge([0.009] * 5), "", "too few")


class Kept(unittest.TestCase):
    """The command, on real folders of this computer with an invented answer of the system."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)
        for name in ("one", "two"):
            (self.home / name).mkdir()
            (self.home / name / "big.bin").write_bytes(name.encode() * 200000)
        self.work = self.home / "work"
        code, out = quietly("run", self.home / "one", self.home / "two", "--work", self.work, "--pause", "none")
        self.assertEqual(code, 0, out)

    def open(self):
        db = inventory.connect(self.work, write=True)
        self.addCleanup(db.close)
        return db

    def table(self, db):
        return [tuple(r) for r in db.execute("SELECT root_id, kind, link, how FROM media ORDER BY root_id")]

    def test_an_answer_is_kept_and_the_persons_word_wins(self):
        db = self.open()
        db.execute("DELETE FROM media")
        media.keep(db, lambda path: ("", CABLE))
        self.assertEqual(self.table(db), [(1, "", CABLE, media.SAID), (2, "", CABLE, media.SAID)])
        db.execute("DELETE FROM disks")
        db.executemany("INSERT INTO disks VALUES (?, 'the same')", [(1,), (2,)])
        media.tell(db, "one", "disk")
        media.keep(db, lambda path: (SOLID, THUNDERBOLT), again=True)
        self.assertEqual(self.table(db), [(1, SPINS, THUNDERBOLT, media.PERSON), (2, SPINS, THUNDERBOLT, media.PERSON)], "both folders are on one drive, and only its connection was asked again")

    def test_reads_are_tiny_and_skip_what_is_closed(self):
        db = self.open()
        root = db.execute("SELECT id, label, path FROM roots WHERE label = 'one'").fetchone()
        self.assertEqual(len(media.measure(db, root)), media.SPOTS)
        folder = db.execute("SELECT id FROM dirs WHERE root_id = ?", (root["id"],)).fetchone()[0]
        self.assertEqual(media.measure(db, root, {folder}), [])
        db.execute("UPDATE files SET secret = 'key'")
        self.assertEqual(media.measure(db, root), [])

    def test_the_command(self):
        silent = lambda path: ("", CABLE)  # noqa: E731
        with mock.patch.multiple(media, _linux=silent, _mac=silent, _windows=silent, measure=lambda *a, **k: [0.0002] * 24):
            code, out = quietly("speed", "--work", self.work, "--pause", "none")
        self.assertEqual(code, 0, out)
        self.assertIn("Middle storage", out)
        self.assertIn("timing", out)
        code, out = quietly("speed", "one", "--is", "disk", "--work", self.work)
        self.assertEqual(code, 0, out)
        self.assertIn("You said so", out)
        self.assertNotEqual(quietly("speed", "three", "--is", "disk", "--work", self.work)[0], 0)

    def test_it_goes_along_to_another_computer(self):
        media.tell(self.open(), "one", "disk")
        code, out = quietly("join", self.work, "--work", self.home / "second", "--pause", "none")
        self.assertEqual(code, 0, out)
        db = inventory.connect(self.home / "second")
        self.addCleanup(db.close)
        self.assertIn((SPINS, media.PERSON), [(r[0], r[1]) for r in db.execute("SELECT kind, how FROM media")])
        db.close()
        mine = self.open()
        mine.execute("UPDATE media SET kind = '', how = 'system'")
        mine.execute("UPDATE roots SET finished = finished + 9")
        mine.commit()
        self.assertEqual(quietly("join", self.work, "--work", self.home / "second", "--pause", "none")[0], 0)
        db = inventory.connect(self.home / "second")
        self.addCleanup(db.close)
        self.assertIn(SPINS, [r[0] for r in db.execute("SELECT kind FROM media")], "a newer list that knows nothing doesn't undo it")


class Formats(unittest.TestCase):
    def test_names(self):
        for kind, wanted in (("apfs", "APFS"), ("ExFAT", "exFAT"), ("msdos", "FAT32"), ("vfat", "FAT32"), ("NTFS", "NTFS"), ("ext4", "ext4"), ("hfs", "Mac OS Extended (HFS+)"), ("smbfs", formats.NETWORK), ("odd", "odd"), ("", formats.UNKNOWN)):
            self.assertEqual(formats.name_of(kind), wanted)

    def test_what_they_mean(self):
        self.assertIn("4 GB", " ".join(formats.says("FAT32")))
        self.assertIn("Mac can only read it", " ".join(formats.says("NTFS")))
        self.assertEqual(formats.says("odd"), [])

    def test_which_system_wrote_a_path(self):
        self.assertEqual([reform.system_of(p) for p in ("C:\\Users\\sam", "\\\\shelf\\big", "/Volumes/X", "/Users/mia", "/home/ines", "/odd")], ["Windows", "Windows", "Mac", "Mac", "Linux", None])


class Needs(unittest.TestCase):
    def need(self, age, rule="", whose=False, making=False, group=None, **row):
        return speed._need({"kind": "document", "ext": "docx", "size": 5000000, "project": False, "bundle_kind": None, **row}, age, group, making, whose, rule)[1]

    def test_rules(self):
        self.assertEqual(self.need(5), speed.RECENT)
        self.assertEqual(self.need(400), speed.YEARS)
        self.assertEqual(self.need(4000), speed.OLD)
        self.assertEqual(self.need(4000, size=900), speed.SMALL)
        self.assertEqual(self.need(None), speed.NO_DATE)
        self.assertEqual(self.need(5, kind="archive", ext="zip"), speed.PACKED)
        self.assertEqual(self.need(5, kind="disk-image", ext="vdi"), speed.BASES)
        self.assertEqual(self.need(4000, kind="video", ext="mov", making=True), speed.MAKING)
        self.assertEqual(self.need(4000, project=True, group=30), speed.CODE)
        self.assertEqual(self.need(4000, project=True, group=3000, size=900), speed.SMALL)
        self.assertEqual(self.need(4000, bundle_kind="photo", group=30), speed.LIBRARY)
        self.assertEqual(self.need(4000, kind="program", ext="exe", whose=True), speed.APPS)

    def test_what_is_too_large_goes_first_and_then_the_oldest(self):
        sizes, tier, why = [50, 4, 4, 4], ["F"] * 4, [""] * 4
        speed._squeeze(sizes, {"film": (9, [0]), "a": (3, [1]), "b": (2, [2]), "c": (1, [3])}, tier, why, 8, "M", "full")
        self.assertEqual(tier, ["M", "F", "F", "M"])
        speed._squeeze(sizes, {"a": (3, [1])}, tier, why, 8, "M", "full")
        self.assertEqual(tier[1], "F")


class People(unittest.TestCase):
    """The whole way, with invented people whose computers differ."""

    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.home)
        cls.got = {}
        for name in speeds.SETS:
            cls.got[name] = labels.label_inventory(speeds.build(name, cls.home / name), Facets(NO_FACETS))

    def bytes_by(self, name, facet):
        found, codes = self.got[name].facet(facet), self.got[name].codes[facet]
        out = {}
        for i, v in enumerate(codes):
            while v and found.parents[v]:
                v = found.parents[v]
            out[found.names[v]] = out.get(found.names[v], 0) + self.got[name].size[i]
        return out

    def better(self, name):
        return {d["name"]: d["better"] for d in self.got[name].drives if "better" in d}

    def test_every_file_has_a_speed_and_a_state(self):
        for name, labelled in self.got.items():
            self.assertTrue(all(labelled.codes["pace"]) and all(labelled.codes["fit"]) and all(labelled.codes["speed"]) and all(labelled.codes["format"]), name)

    def test_nobody_is_told_that_a_drive_is_slow_when_nobody_knows(self):
        self.assertIn(media.UNKNOWN, self.bytes_by("old", "speed"))
        self.assertIn(speed.WAITS, self.bytes_by("studio", "fit"))
        self.assertNotIn(speed.WAITS, self.bytes_by("laptop", "fit"), "its only drive is the fastest there is")

    def test_what_belongs_on_a_fast_drive_fits_there(self):
        for name, labelled in self.got.items():
            tiers = {t["name"]: t["drives"] for t in labelled.speed["tiers"]}
            for t in (media.FAST, media.MIDDLE):
                if tiers[t]:
                    self.assertLessEqual(self.bytes_by(name, "pace").get(t, 0), sum(d["total"] for d in tiers[t]), (name, t))

    def test_only_listed_drives_are_known(self):
        self.assertEqual([self.got[n].speed["away"] for n in ("laptop", "studio", "both")], [[], [], []])
        self.assertIn("not counted", reform._room_for({"need": 9 * GB, "on": [], "short": 4 * GB}))
        self.assertIn("no other drive", reform._room_for({"need": 9 * GB, "on": [], "short": 9 * GB}))
        work = speeds.build("studio", self.home / "outside")
        db = inventory.connect(work, write=True)
        db.execute("DELETE FROM files WHERE dir_id IN (SELECT id FROM dirs WHERE root_id = 1)")
        db.execute("DELETE FROM roots WHERE id = 1")
        db.commit()
        self.assertEqual(speed._not_listed(db), [speeds.MAC], "only drives on its cables are listed")
        db.close()

    def test_backups_need_no_fast_storage(self):
        labelled = self.got["studio"]
        where, pace = labelled.facet("where"), labelled.facet("pace")
        shelf = where.names.index("shelf")
        for i, v in enumerate(labelled.codes["where"]):
            while where.parents[v]:
                v = where.parents[v]
            if v == shelf:
                self.assertEqual(pace.names[labelled.codes["pace"][i]], speed.COPIES)

    def test_drives_that_would_gain(self):
        self.assertEqual({n: [o["to"] for o in b["options"]] for n, b in self.better("studio").items()}, {"BIG DISK": ["exFAT", "Mac OS Extended (HFS+)"], "FAST BOX": ["APFS"]},
                         "nearly all of the room can be won without locking other computers out")
        big = self.better("studio")["BIG DISK"]
        self.assertAlmostEqual(big["options"][1]["room"] / GB, 102, delta=5)
        self.assertIn("would fit on shelf", big["room"])
        self.assertGreater(big["options"][0]["room"], 0.9 * big["options"][1]["room"])
        self.assertIn("Every Mac, Windows and Linux", big["options"][0]["computers"])
        for o in (big["options"][1], self.better("studio")["FAST BOX"]["options"][0]):
            self.assertIn("Windows", o["computers"], "though only a Mac is on the maps")
            self.assertIn("extra software", o["computers"])
            self.assertIn("Today every kind", o["computers"])
        self.assertEqual([b["options"][0]["to"] for b in self.better("tower").values()], ["exFAT"])
        both = self.better("both")["SHARED"]["options"][0]
        self.assertEqual((both["to"], both["then"]), ("exFAT", "exFAT, in blocks of 128 KB"), "a Mac and a PC share it, so it stays readable for both")
        self.assertEqual((self.better("laptop"), self.better("old")), ({}, {}), "nothing to win, so nothing is said")

    def test_the_maps(self):
        names = {name: {m["name"]: m for m in build.gallery(labelled)} for name, labelled in self.got.items()}
        for name in names:
            self.assertIn("Fast, middle and slow storage", names[name])
            self.assertEqual("Drives in a better format" in names[name], bool(self.better(name)))
        future = names["studio"]["Drives in a better format"]["future"]
        self.assertEqual({tuple(sorted(d)) for d in future["drives"]}, {("erases", "gains", "name", "now", "room", "then", "unsure")})
        json.dumps(future)


class WholeDrives(unittest.TestCase):
    """A plain list of whole drives, by their tops, and nothing on them is opened."""

    def test_a_mac_with_a_wasteful_disk_and_a_network_drive(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home)
        room = lambda fs, total, block: {"pool": fs, "fs": fs, "total": total, "free": total // 2, "block": block}  # noqa: E731
        rows = [{"format": "organize-me list", "version": 1, "id": "abc", "computer": "Ada's Mac", "made": 1.8e9}]
        for n, (path, name, kind, about) in enumerate((("/", "Disk", "drive", room("apfs", 500 * GB, 4096)), ("/Volumes/BIG", "BIG", "drive", room("exfat", 1000 * GB, 1 << 20)), ("/Volumes/nas", "nas", "network", None)), 1):
            rows += [{"source": n, "path": path, "name": name, "kind": kind, "disk": "disk %d" % n, "room": about}, {"dir": n, "in": 0, "name": "", "source": n}]
            rows += [{"file": "photo %d.jpg" % k, "in": n, "size": 500000 + n * 7 + k, "modified": 1.5e9 + k} for k in range(50000 if n == 2 else 5)]
        rows.append({"end": True, "files": 50010})
        with zipfile.ZipFile(home / "list-of-Ada.zip", "w") as z:
            z.writestr("files.jsonl", "\n".join(map(json.dumps, rows)))
        real = os.path.isdir                    # Python's own folder calls ask this too, so only the three invented drives are made up
        with mock.patch.object(listed, "own_source", lambda home=None: listed.SOURCE + hashlib.sha256(b"abc").hexdigest()[:16]), mock.patch.object(media.os.path, "isdir", lambda path: str(path) in ("/", "/Volumes/BIG", "/Volumes/nas") or real(path)):
            code, out = quietly("join", home / "list-of-Ada.zip", "--work", home / "work", "--pause", "none")
            self.assertEqual(code, 0, out)
            db = inventory.connect(home / "work", write=True)
            self.addCleanup(db.close)
            media.keep(db, {"/": (SOLID, NVME), "/Volumes/BIG": (SPINS, CABLE)}.get)
        self.assertEqual(sorted(t[0] for t in media.tiers(db).values()), [media.FAST, media.SLOW, media.SLOW], "the drives of this computer were asked, and the list said that one is on the network")
        labelled = labels.label_inventory(home / "work", Facets(NO_FACETS))
        better = {d["name"]: [o["to"] for o in d["better"]["options"]] for d in labelled.drives if "better" in d}
        self.assertEqual(list(better.values()), [["exFAT", "Mac OS Extended (HFS+)"]], "only BIG, and not the drive that the Mac starts from: %s" % better)


class Page(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_the_pages_own_tests(self):
        done = subprocess.run(["node", "--test", str(REPO / "tests" / "speed.test.js")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
