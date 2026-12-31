"""Phones on the cable join the maps, and nothing on them is opened or changed. Both phones are invented: a server that answers like Apple's service, and a stand-in for adb."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tidy  # noqa: E402,F401
from test_aside import Facets, labels, quietly  # noqa: E402
import phones as example  # noqa: E402
from organize_me import iphone, inventory, keeping, phones  # noqa: E402

OPENSSL = shutil.which("openssl")
ALLOWED = {"ListDevices", "ReadPairRecord", "Connect", "GetValue", "StartSession", "StartService", "Browse", "VendDocuments", "files 3", "files 10", "files 11"}


class OnTheCable(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)
        self.work = self.home / "work"
        hide = mock.patch.dict(os.environ, {"USBMUXD_SOCKET_ADDRESS": str(self.home / "nothing-here")})
        hide.start()
        self.addCleanup(hide.stop)
        for what in (mock.patch.object(phones.shutil, "which", return_value=None), mock.patch.object(phones.Path, "home", return_value=self.home), mock.patch.object(phones, "Mounted", lambda: phones_none), mock.patch.object(phones, "Explorer", lambda: phones_none)):
            what.start()
            self.addCleanup(what.stop)

    def iphone(self, **how):
        server = example.Server(**dict({"encrypted": bool(OPENSSL)}, **how))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        os.environ["USBMUXD_SOCKET_ADDRESS"] = server.address
        return server

    def laptop(self):
        example.write(self.home / "laptop", example.laptop_files())
        code, out = quietly("run", *sorted((self.home / "laptop").iterdir()), "--work", self.work, "--pause", "none", "--computer", example.LAPTOP)
        self.assertEqual(code, 0, out)

    def phone(self, *more, code=0):
        got, out = quietly("phone", *more, "--work", self.work, "--pause", "none")
        self.assertEqual(got, code, out)
        return out

    def ask(self, sql, *values):
        db = inventory.connect(self.work)
        try:
            return [tuple(r) for r in db.execute(sql, values)]
        finally:
            db.close()

    # ---------- iPhone ----------

    def test_an_iphone_is_listed_with_sizes_and_dates_by_asking_only(self):
        server = self.iphone()
        self.assertIn("Took in Mira's iPhone: 76 files", self.phone())
        true = {p[1:]: f for p, f in example.iphone_files().items() if p.startswith(("/DCIM", "/PhotoData/CPL", "/Books", "/Recordings"))}
        true.update({"Documents of apps/Sketchpad/" + p[len("/Documents/"):]: f for p, f in example.APPS["org.example.sketchpad"][1].items()})
        self.assertEqual({p: (s, m) for p, s, m in self.ask("SELECT path, size, modified FROM inventory")}, {p: (s, int(m)) for p, (s, m) in true.items()})
        self.assertLessEqual(set(server.asked), ALLOWED)
        self.assertEqual(self.ask("SELECT DISTINCT cloud, computer FROM inventory"), [(2, example.IPHONE)])
        self.assertEqual(self.ask("SELECT total, free, kind FROM room"), [(128 * 10 ** 9, 31 * 10 ** 9, "phone")])

    def test_what_the_phone_does_not_show_is_said(self):
        self.iphone()
        self.phone()
        out = quietly("covered", "--work", self.work)[1]
        self.assertIn("About 340 photos and videos. Only in iCloud", out)
        self.assertIn(phones.APP_FILES, out)
        self.assertNotIn("Thumbnails", "".join(p for p, in self.ask("SELECT path FROM inventory")))

    def test_without_small_pictures_nothing_is_claimed_about_icloud(self):
        self.iphone(files={p: f for p, f in example.iphone_files().items() if "Thumbnails" not in p and "CPLAssets" not in p})
        self.phone()
        self.assertIn("The phone doesn't say whether there are any", quietly("covered", "--work", self.work)[1])

    def test_a_phone_that_does_not_trust_the_computer_or_is_locked_says_what_to_do(self):
        server = self.iphone(trusted=False)
        self.assertIn("tap Trust", self.phone(code=1))
        server.trusted, server.locked = True, True
        self.assertIn("Unlock the phone", self.phone(code=1))
        self.assertEqual(self.ask("SELECT COUNT(*) FROM roots"), [(0,)])

    def test_a_cable_pulled_out_leaves_the_older_list(self):
        server = self.iphone()
        self.phone()
        before = self.ask("SELECT id, path FROM inventory")
        server.drop_after = 60
        self.assertIn("older list", self.phone(code=1))
        self.assertEqual(self.ask("SELECT id, path FROM inventory"), before)

    def test_a_newer_list_takes_the_place_of_the_older_one(self):
        server = self.iphone()
        self.phone()
        before = dict(self.ask("SELECT path, id FROM inventory"))
        gone = "/DCIM/100APPLE/IMG_0001.HEIC"
        del server.files[gone]
        server.files["/DCIM/101APPLE/IMG_0099.HEIC"] = 3000001, example.day(220)
        self.phone()
        after = dict(self.ask("SELECT path, id FROM inventory"))
        self.assertEqual({p for p in before if p not in after}, {gone[1:]})
        self.assertTrue(all(after[p] == i for p, i in before.items() if p in after))
        self.assertEqual(self.ask("SELECT COUNT(*) FROM roots"), [(1,)])

    def test_nothing_on_the_cable(self):
        out = self.phone(code=1)
        self.assertIn("No phone is on the cable", out)
        self.assertIn("adb", out)

    # ---------- Android ----------

    @unittest.skipIf(os.name == "nt", "the stand-in for adb needs a shell")
    def test_an_android_phone_and_its_card(self):
        folder = example.android(self.home / "android", self.work)
        before = {p: os.stat(p).st_mtime_ns for p in folder.rglob("*") if p.name != "asked.txt" and p != folder}
        self.assertIn("Took in Jonas's Pixel: 57 files", self.phone())
        true = {(place, path): f for (place, path), f in example.android_files().items() if ".thumbnails" not in path and not path.startswith("Android/data")}
        self.assertEqual({(root, p): (s, m) for root, p, s, m in self.ask("SELECT j.path, i.path, size, modified FROM inventory i JOIN joined j USING (root_id)")},
                         {("/" if place == "sdcard" else "/Memory card", path): f for (place, path), f in true.items()})
        self.assertIn("Android/data. Working files of apps", quietly("covered", "--work", self.work)[1])
        asked = [json.loads(line) for line in (folder / "asked.txt").read_text().splitlines()]
        self.assertTrue(all(a[0] in ("devices", "kill-server") or a[2] == "shell" and a[3].startswith(("ls /storage", "settings get", "stat -f", "find /s", "getprop ro.soc", "cat /sys/devices/system/cpu/")) for a in asked), asked)
        self.assertEqual({p: os.stat(p).st_mtime_ns for p in before}, before)
        self.assertEqual(len({d for d, in self.ask("SELECT disk FROM disks")}), 1)

    @unittest.skipIf(os.name == "nt", "the stand-in for adb needs a shell")
    def test_a_packed_list_takes_the_memory_card_along(self):
        example.android(self.home / "android", self.work)
        self.phone()
        self.assertEqual(quietly("pack", "--work", self.work)[0], 0)
        other = self.home / "other"
        for _ in range(2):          # the same list again adds nothing
            code, out = quietly("join", next(self.work.glob("list-of-*.zip")), "--work", other)
        db = inventory.connect(other)
        self.assertEqual(sorted(r[0] for r in db.execute("SELECT COUNT(*) FROM inventory GROUP BY root_id")), [8, 49], out)
        db.close()

    @unittest.skipIf(os.name == "nt", "the stand-in for adb needs a shell")
    def test_an_android_phone_that_was_not_allowed_yet(self):
        (example.android(self.home / "android", self.work) / "state.txt").write_text("unauthorized")
        self.assertIn("tap Allow", self.phone(code=1))

    @unittest.skipUnless(sys.platform.startswith("linux"), "only a Linux desktop shows a phone so")
    def test_the_folder_that_a_linux_desktop_shows(self):
        base = self.home / "gvfs"
        top = base / "mtp:host=Google_Pixel_8_INVENTED42"
        for (place, path), f in example.android_files().items():
            example.write(top / {"sdcard": "Internal shared storage", "storage/1A2B-3C4D": "SD card"}[place], {path: f})
        phone, = MOUNTED(base).find()
        self.assertEqual((phone.name, phone.do), ("Google Pixel 8", None))
        with mock.patch.object(phones, "find", return_value=([phone], [])):
            self.assertIn("57 files", self.phone())
        self.assertEqual(phone.id, phones.Phone("Android", "", "INVENTED42", None, None).id)        # the same phone as through adb

    def test_what_windows_says_of_a_phone(self):
        lines = [{"name": "Pixel 8", "at": "::{20D04FE0}\\\\?\\usb#vid_18d1&pid_4ee1#INVENTED42#{6ac27878}", "tops": 1}]
        listed = [{"top": "Internal shared storage", "total": 256 * 10 ** 9, "free": 80 * 10 ** 9}, {"path": "/DCIM/Camera/PXL_1.jpg", "size": 3100001, "changed": 1.7e9, "made": None}, {"own": "/Android/data"}, {"end": True}]
        how = EXPLORER()
        how._lines = lambda only="": iter(listed if only else lines)
        phone, = how.find()
        with mock.patch.object(phones, "find", return_value=([phone], [])):
            self.assertIn("Took in Pixel 8: 1 files", self.phone())
            listed.pop()
            self.assertIn("stopped answering", self.phone(code=1))
        self.assertEqual(self.ask("SELECT path, size FROM inventory"), [("DCIM/Camera/PXL_1.jpg", 3100001)])

    # ---------- on the maps ----------

    def test_photos_that_are_also_on_the_laptop_are_copies(self):
        self.laptop()
        self.iphone()
        self.phone()
        pairs = self.ask("SELECT a.name, b.name FROM inventory a JOIN inventory b USING (copy_group) WHERE a.computer = ? AND b.computer = ?", example.LAPTOP, example.IPHONE)
        self.assertEqual(len(pairs), 30)
        self.assertTrue(all(a == b for a, b in pairs))

    def test_one_photo_copied_on_another_day_is_a_likely_copy(self):
        path, (size, _) = next(iter(example.iphone_files().items()))
        example.write(self.home / "laptop", {"Pictures/" + path.rpartition("/")[2]: (size, example.day(300))})
        self.assertEqual(quietly("run", self.home / "laptop" / "Pictures", "--work", self.work, "--pause", "none")[0], 0)
        self.iphone()
        self.phone()
        self.assertEqual(self.ask("SELECT DISTINCT evidence, COUNT(*) FROM copies"), [("likely", 2)])

    def test_no_backup_is_suggested_on_a_phone(self):
        self.laptop()
        self.iphone()
        self.phone()
        def planned():
            k = labels.label_inventory(self.work, Facets({"facets": []})).keeping
            path = lambda v: (path(k["parents"][v]) if k["parents"][v] else ()) + (k["names"][v],)  # noqa: E731
            self.assertNotEqual(k["home"], example.IPHONE)
            return {path(v)[:2] for v, s in zip(k["spots"], k["states"]) if s == keeping.PLANNED}

        self.assertEqual({p for p in planned() if p[0] == "Backup"}, {("Backup", keeping.SECOND), ("Backup", keeping.OFFLINE)}, "phones and laptop are in one place, and a rental contract needs a place that is no cloud")
        self.assertEqual(quietly("place", example.LAPTOP, "elsewhere", "--work", self.work)[0], 0)
        self.assertEqual({p for p in planned() if p[0] == "Backup"} - {("Backup", keeping.SECOND), ("Backup", keeping.OFFLINE)}, {("Backup", example.LAPTOP)})
        self.assertNotIn(example.IPHONE, {p[1] for p in planned()})

    def test_a_packed_list_takes_the_phone_along(self):
        self.laptop()
        self.iphone()
        self.phone()
        self.assertEqual(quietly("pack", "--work", self.work)[0], 0)
        other = self.home / "other"
        code, out = quietly("join", next(self.work.glob("list-of-*.zip")), "--work", other)
        self.assertEqual(code, 0, out)
        self.phone("--work", other)
        db = inventory.connect(other)
        self.assertEqual([tuple(r) for r in db.execute("SELECT computer, COUNT(*) FROM inventory GROUP BY 1 ORDER BY 1")], [(example.LAPTOP, 39), (example.IPHONE, 76)])
        db.close()

    def test_the_code_for_the_iphone_knows_no_other_request(self):
        text = Path(iphone.__file__).read_text("utf-8")
        self.assertIn("STATUS, READ_DIR, FILE_INFO, DEVICE_INFO = 1, 3, 10, 11", text)
        self.assertEqual(text.count("self._ask(READ_DIR") + text.count("self._facts(FILE_INFO") + text.count("self._facts(DEVICE_INFO"), 3)


class _None:
    def find(self):
        return []


phones_none, MOUNTED, EXPLORER = _None(), phones.Mounted, phones.Explorer

if __name__ == "__main__":
    unittest.main()
