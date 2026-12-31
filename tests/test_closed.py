"""Closed folders, keys and browser profiles: no step opens a file in them. Invented files only."""
import contextlib
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]
import tidy  # noqa: E402,F401
from test_reader import run as quietly  # noqa: E402
from test_pictures import bmp  # noqa: E402
from organize_me import closed, contents, disks, inventory, keys, known, media, naming, pictures, read, reader, scan, taken, work  # noqa: E402

touched = None          # while this is a list, every file or program that this process opens is written into it


def _listen(event, args):
    if touched is not None and event in ("open", "subprocess.Popen"):
        touched.append(" ".join(map(str, args[1])) if event == "subprocess.Popen" and not isinstance(args[1], str) else str(args[1] if event == "subprocess.Popen" else args[0]))


sys.addaudithook(_listen)


class Closed(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.base)
        self.home, self.work = self.base / "home", self.base / "works" / "one"
        self.filled, self.listed = 0, set()

    def put(self, name, data="Some words. " * 3000):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return path

    def go(self, *args, work=None):
        """Runs one command. Returns what it said, and what it opened in the listed folder."""
        global touched
        touched = []
        if args[0] in ("run", "refresh"):
            self.listed.update(str(a) for a in args[1:2])
        # A Mac is asked with "df" which disk a listed folder lies on, and for its free space. That opens nothing. Asking about any other place would still be noticed.
        disk = {"df -P " + folder for folder in self.listed}
        try:
            code, out = quietly(*args, "--work", work or self.work)
            opened = [t for t in touched if str(self.home) in t and t not in disk]
        finally:
            touched = None
        self.assertEqual(code, 0, out)
        return out, opened

    def one_of_each(self, folder):
        """Something in a folder for every step to open. No file is a copy of one in another folder: of copies only one is opened, and which one depends on the order in which a disk lists its folders."""
        self.filled += 1
        own = folder + "!" * 10 * self.filled + " "         # another size in each folder: the same name, size and date would make copies
        for name in ("letter.txt", "notes.html", "draft.rtf", "paper.pdf"):
            self.put("%s/%s" % (folder, name), own + "%s says so. " % name * 2000)
        for n in range(4):
            self.put("%s/scan%d.bmp" % (folder, n), bmp([bytes([n * 40, 90, y * 9] * 40) for y in range(20)]) + own.encode())
            self.put("%s/IMG_%d.jpg" % (folder, n), b"\xff\xd8\xff\xe1" + bytes([n]) * 30000 + own.encode())
        self.put(folder + "/project/.git/config", '[remote "origin"]\n\turl = https://example.org/%s/x.git\n' % folder.replace("/", "-"))
        self.put(folder + "/tool.zip", b"PK" + b"\1\2" * 9000 + own.encode())
        self.put(folder + "/tool.bin", b"no" + b"\3\4" * 9000 + own.encode())
        self.put(folder + "/._tool.bin", b"com.apple.quarantine" + b"x" * 80)
        for n in range(120):
            self.put("%s/node_modules/some/lib%d.js" % (folder, n), own + "// %d\n" % n * 200)

    STEPS = (("run",), ("copies",), ("look",), ("speed",), ("known",), ("taken",), ("describe", "--count", "200"), ("describe", "--series", "9"), ("next", "--count", "200", "--worth", "0"),
             ("next", "--check", "20"), ("pictures", "--count", "60", "--worth", "0"), ("pictures", "--check", "20"), ("maps", "--invented"))

    def each_step(self):
        """{step: what it opened in the listed folder}"""
        (self.work / "facets.json").write_text('{"facets": []}')
        known.write_list(self.work / known.FILE_NAME, ["0" * 40])
        return {**{step: self.go(*step)[1] for step in self.STEPS}, ("refresh",): self.go("refresh", self.home)[1]}

    def test_no_step_opens_a_file_in_a_closed_folder(self):
        for folder in ("open", "shut", "shut/deep/er"):
            self.one_of_each(folder)
        out, opened = self.go("run", self.home, "--pause", "none", "--names-only")
        self.assertEqual(opened, [])
        self.go("allow", "shut", "--who", "nobody")
        found = self.each_step()
        for step, opened in found.items():
            self.assertEqual([o for o in opened if str(self.home / "shut") in o], [], step)
        # The steps do open the same files next to it, so there was something to leave out.
        for step in ("run", "known", "taken", "describe", "next", "pictures"):
            self.assertTrue(any(str(self.home / "open") in o for s, opened in found.items() if s[0] == step for o in opened), step)

    def test_a_mac_is_asked_only_for_the_disk_of_the_listed_folder(self):
        self.one_of_each("shut")
        with mock.patch.object(disks.of, "__defaults__", ("darwin",)), mock.patch.object(disks.subprocess, "run", wraps=disks.subprocess.run) as asked:
            _, opened = self.go("run", self.home, "--pause", "none", "--names-only")
        self.assertEqual(opened, [])
        self.assertEqual({c.args[0] for c in asked.call_args_list if c.args[0][0] == "df"}, {("df", "-P", str(self.home))}, "once for the disk, and once more for its free space")

    def test_a_step_that_forgets_to_leave_them_out_is_refused(self):
        self._refused(False)

    def test_the_same_when_the_disk_lists_its_folders_the_other_way_round(self):
        self._refused(True)

    def _refused(self, backwards):
        def listing(path):
            with os.scandir(path) as entries:
                return contextlib.nullcontext(sorted(entries, key=lambda e: e.name, reverse=backwards))
        usual = scan.scan.__defaults__
        self.addCleanup(setattr, scan.scan, "__defaults__", usual)
        scan.scan.__defaults__ = (*usual[:-1], listing)
        for folder in ("open", "shut"):
            self.one_of_each(folder)
        self.put("Launcher/web/Cookies")
        for name in ("Local Storage", "GPUCache"):
            self.put("Launcher/web/%s/data" % name)
        self.put("open/id_rsa")
        self.go("run", self.home, "--pause", "none", "--names-only")
        self.go("allow", "shut", "--who", "nobody")
        openers = {
            "copies": lambda p: read.pieces(p, os.path.getsize(p)), "contents": lambda p: contents.look_inside(p, os.path.getsize(p), "txt"),
            "taken": lambda p: taken.in_photo(p, os.path.getsize(p)), "pictures": lambda p: pictures.small(p, os.path.getsize(p), "bmp", self.work),
            "pages": lambda p: pictures.page(p, os.path.getsize(p), self.work), "known": lambda p: known._fingerprint(job, p, os.path.getsize(p)), "speed": lambda p: media.one_read(p, os.path.getsize(p), 0)}
        with work.Job(self.work, "test", say=lambda _: None) as job:
            for name, opener in openers.items():
                for path in ("shut/letter.txt", "shut/scan1.bmp", "shut/project/.git/config", "Launcher/web/Cookies", "Launcher/web/GPUCache/data", "open/id_rsa"):
                    with self.assertRaises(closed.Closed, msg=(name, path)):
                        opener(str(self.home / path))
            with self.assertRaises(closed.Closed):
                read.pieces(__file__, os.path.getsize(__file__))           # nor what was never listed
            self.assertTrue(read.pieces(str(self.home / "open" / "letter.txt"), os.path.getsize(self.home / "open" / "letter.txt")))
        # The whole program, when no step leaves anything out by itself: first without the guard, to see that this test can fail, and then with it.
        shutil.copytree(self.work, self.base / "kept")
        with mock.patch.object(closed.Rules, "folders", return_value=set()), mock.patch.object(closed.Rules, "folder", return_value=False), \
                mock.patch.object(reader.Reading, "_may", return_value=True):
            for guarded in (False, True):
                shutil.rmtree(self.work)
                shutil.copytree(self.base / "kept", self.work)
                with contextlib.nullcontext() if guarded else mock.patch.object(closed.Guard, "check"):
                    found = self.each_step()
                got = {step[0] for step, opened in found.items() if any(str(self.home / "shut") in o for o in opened)}
                self.assertEqual(got, set() if guarded else {"run", "known", "taken", "describe", "next", "pictures"})

    def test_every_file_is_opened_through_the_guard(self):
        """Whoever finds a file's place on the disk must be known here, and be tried in the two tests above."""
        uses = {p.name for p in (REPO / "organize_me").rglob("*.py") if re.search(r"(?<!def )\bdisk_path\(", p.read_text("utf-8"))}
        self.assertEqual(uses, {"scan.py", "read.py", "known.py", "taken.py", "reader.py", "looking.py", "describe.py", "refresh.py", "media.py"})
        opens = {p.name for p in (REPO / "organize_me").rglob("*.py") if re.search(r"\bos\.open\(", p.read_text("utf-8"))}
        self.assertEqual(opens, {"read.py"})

    def test_the_word_on_the_nearest_folder_counts_also_across_linked_folders(self):
        for name in ("a/one.txt", "a/in/two.txt", "a/in/out/three.txt"):
            self.put(name)
        self.go("run", self.home / "a" / "in", "--pause", "none", "--names-only")
        self.go("run", self.home, "--names-only")
        self.go("allow", "a", "--who", "nobody")

        def shut():
            with work.Job(self.work, "test", say=lambda _: None) as job:
                ids = closed.by_person(job)
                found = set()
                for r in job.db.execute("SELECT f.name, f.dir_id, d.path, r.path AS root FROM files f JOIN dirs d ON d.id = f.dir_id JOIN roots r ON r.id = d.root_id"):
                    if r["dir_id"] in ids:
                        found.add(r["name"])
                    try:
                        closed.check(os.path.join(r["root"], r["path"], r["name"]))
                        self.assertNotIn(r["dir_id"], ids)
                    except closed.Closed:
                        self.assertIn(r["dir_id"], ids)
                return found
        self.assertEqual(shut(), {"one.txt", "two.txt", "three.txt"})
        self.go("allow", "out", "--who", "computer")
        self.assertEqual(shut(), {"one.txt", "two.txt"})
        self.go("allow", "a", "--who", "claude")
        self.assertEqual(shut(), set())

    PROFILES = {
        "Games/Launcher/webcache_77": ("Cookies", "LocalPrefs.json", "Local Storage/", "GPUCache/"),
        "Games/Shop/htmlcache": ("Local State", "Default/"),
        "Chat": ("Preferences", "Network/", "Session Storage/", "Local Storage/", "Code Cache/"),
        "Odd/keep": ("prefs.js", "places.sqlite"),
        "Old laptop/x7k2.default": ("key4.db", "cert9.db"),
        "Reader/WebsiteData": ("LocalStorage/", "IndexedDB/"),
    }
    NOT = {"My site": ("Preferences", "History", "Cache/", "Default/"), "Code": ("cookies", "databases/", "network/"), "Notes": ("prefs.js", "history.db"), "App": ("GPUCache/", "readme.txt")}

    def test_browser_profiles_are_known_by_what_they_hold(self):
        for folder, names in {**self.PROFILES, **self.NOT}.items():
            for name in names:
                self.put("%s/%s" % (folder, name + "deep/thing.log" if name.endswith("/") else name))
        out, _ = self.go("run", self.home, "--pause", "none", "--names-only")
        self.assertIn("Recognised %d browser profiles" % len(self.PROFILES), out)
        db = inventory.connect(self.work)
        self.addCleanup(db.close)
        for folder in self.PROFILES:
            self.assertEqual({r[0] for r in db.execute("SELECT secret FROM dirs WHERE path = ? OR path LIKE ? || '/%'", (folder, folder))}, {"browser profile"}, folder)
        for folder in self.NOT:
            self.assertEqual({r[0] for r in db.execute("SELECT secret FROM dirs WHERE path = ? OR path LIKE ? || '/%'", (folder, folder))}, {None}, folder)
        self.assertEqual([o for o in self.go("run")[1] if any(p in o for p in self.PROFILES)], [])

    def test_a_list_from_before_is_looked_through_again(self):
        self.put("Launcher/web/Cookies")
        self.put("Launcher/web/Local Storage/a")
        self.put("Launcher/web/GPUCache/b")
        self.go("run", self.home, "--pause", "none", "--names-only")
        db = inventory.connect(self.work, write=True)
        db.execute("UPDATE dirs SET secret = NULL")
        db.execute("DELETE FROM meta WHERE key = 'profiles'")
        db.execute("DROP TABLE shut")
        db.commit()
        db.close()
        _, opened = self.go("run")
        self.assertEqual(opened, [])

    def test_a_new_list_keeps_closed_what_was_closed(self):
        for folder in ("open", "shut", "by hand", "again"):
            self.one_of_each(folder)
        self.go("run", self.home, "--pause", "none", "--names-only")
        self.go("allow", "shut", "--who", "nobody")
        self.go("allow", "again", "--who", "nobody")
        self.go("allow", "again", "--who", "claude")
        db = inventory.connect(self.work, write=True)
        db.execute("UPDATE dirs SET secret = 'browser profile' WHERE path = 'by hand' OR path LIKE 'by hand/%'")
        db.commit()
        db.close()
        for new, more in ((self.work.parent / "two", ()), (self.base / "far" / "three", ("--closed-as", self.work)), (self.work.parent / "four", ())):
            out, opened = self.go("run", self.home / "shut" if new.name == "four" else self.home, "--pause", "none", *more, work=new)
            self.assertIn("2 folders and files that were closed in an earlier list stay closed here.", out)
            self.assertEqual([o for o in opened if "again" not in o and str(self.home / "open") not in o], [])
            self.assertEqual(bool(opened), new.name != "four")
        self.go("allow", "shut", "--who", "claude", work=self.base / "far" / "three")
        _, opened = self.go("next", "--count", "50", "--worth", "0", work=self.base / "far" / "three")
        self.assertTrue(any(str(self.home / "shut") in o for o in opened))           # the person's own newer word counts

    def test_the_maps_do_not_show_a_closed_picture(self):
        from organize_me.facets import labels
        from organize_me.facets.rules import Facets
        for folder in ("open", "shut"):
            self.put(folder + "/node_modules/p/logo.png")
        self.go("run", self.home, "--pause", "none", "--names-only")
        self.go("allow", "shut", "--who", "nobody")
        found = labels.label_inventory(str(self.work), Facets({"facets": []}))
        self.assertEqual(sorted(found.aside.shut), [0, 1])


NETSCAPE = "# Netscape HTTP Cookie File\n.example.org\tTRUE\t/\tFALSE\t0\tsid\tinvented\n"
REMOTE = "screen mode id:i:2\r\nfull address:s:desk.example.org\r\nusername:s:nell\r\n"


class Keys(Closed):
    """Saved logins, keys and cookies, by name and by their first bytes."""

    SECRET = ("cookies.txt", "Cookies.json", "chrome_cookies.sqlite", "example.org_cookies.txt", "nell@example[1].txt", "Office.rdp", "License.key", "tool.lic", "server.crt", "vpn.pcf", "sitemanager.xml",
              "WinSCP.ini", ".pgpass", "pgpass.conf", ".my.cnf", "wg0.conf", "bitwarden_export_2027.csv", "logins.csv", "Backup codes.txt", "1Password Emergency Kit.pdf", "seed words.txt",
              "Product keys.xlsx", "electrum-old.json", "UTC--2020-01-01T00-00-00--" + "ab" * 20)
    OPEN = ("Christmas cookies.docx", "cookies and cream.txt", "cookie-banner.js", "Talk.key", "tokens.json", "LICENSE.txt", "license.md", "client list.csv", "Serial killers.epub", "Factor analysis.doc", "logins.py")

    def test_names(self):
        for name in self.SECRET:
            self.assertTrue(naming.secret_file(name, 900), name)
        for name in self.OPEN:
            self.assertIsNone(naming.secret_file(name, 500000), name)

    HEADS = {
        "cookies": (NETSCAPE, '[{"domain": ".example.org", "httpOnly": true, "name": "sid"}]', b"cook\0\0\0\1", b"SQLite format 3\0" + b"\0" * 90 + b"CREATE TABLE moz_cookies (id"),
        "saved login": (REMOTE, b"\xff\xfe" + REMOTE.encode("utf-16-le"), "[Interface]\nAddress = 10.0.0.2/32\nPrivateKey = invented\n", "client\ndev tun\nremote vpn.example.org 1194\n",
                        '<?xml version="1.0"?>\n<FileZilla3 version="3">', "[main]\nHost=x\nGroupPwd=y\n", "machine example.org login nell password x\n"),
        "key": ("-----BEGIN RSA PRIVATE KEY-----\nabc", "Bag Attributes\n-----BEGIN CERTIFICATE-----\n", "PuTTY-User-Key-File-3: ssh-ed25519\n"),
        "password store": ("name,url,username,password\nx,y,z,w\n", '"Title";"Login name";"Password"\n', "<?xml version='1.0'?>\n<KeePassFile>", '{"encrypted": false, "items": []}', b"\x03\xd9\xa2\x9a\x67"),
        "wallet": ('{"addresses": 1, "seed_version": 18}', '{"crypto": {"ciphertext": "a", "kdf": "scrypt"}}'),
        "recovery codes": ("Keep these backup codes safe:\n" + "\n".join("%05d-abc%02d" % (n, n) for n in range(10)), "BitLocker Drive Encryption recovery key\n"),
    }

    def test_first_bytes(self):
        for why, heads in self.HEADS.items():
            for head in heads:
                self.assertEqual(keys.tells(head if isinstance(head, bytes) else head.encode()), why, head)
        for head in ("Dear Ada,\nthe password for the shed is under the stone.", "Cookies\n\n200 g butter, 2 eggs", '{"domain": "example.org", "name": "x"}', "date,place,price\n", "MIT License\n",
                     b"SQLite format 3\0CREATE TABLE birds", b"PK\3\4", "", "How backup codes work: a site gives you ten.", "[client]\nname=Hotel\n"):
            self.assertIsNone(keys.tells(head if isinstance(head, bytes) else head.encode()), head)
        self.assertEqual((keys.tells(b"\x12\x34", "key"), keys.tells(b"PK\3\4", "key")), ("key", None))

    def secrets(self, work=None):
        db = inventory.connect(work or self.work)
        try:
            return {r[0]: r[1] for r in db.execute("SELECT path, secret FROM inventory WHERE secret IS NOT NULL")}
        finally:
            db.close()

    def kept(self, *words):
        """Which of these words are anywhere in the work folder."""
        whole = b"".join(p.read_bytes() for p in self.work.rglob("*") if p.is_file())
        return [w for w in words if w.encode() in whole]

    def test_a_login_without_a_telling_name_is_closed_when_it_is_first_opened(self):
        self.put("papers/old one.txt", REMOTE + "note:s:zebrafinch\r\n" * 2000)
        self.put("papers/old two.txt", REMOTE + "note:s:zebrafinch\r\n" * 1999 + "note:s:zebrafincj\r\n")
        self.put("papers/Talk.key", b"PK\3\4" + b"slides" * 9000)
        self.put("papers/Shop.key", b"abcd-efgh")
        self.put("papers/letter.txt", "Dear Ada, the lake is frozen. " * 40)
        self.go("run", self.home, "--pause", "none", "--names-only")
        self.assertEqual(self.secrets(), {"papers/Shop.key": "key"})
        self.go("next", "--count", "9", "--worth", "0")
        found = {"papers/Shop.key": "key", "papers/old one.txt": "saved login", "papers/old two.txt": "saved login"}
        self.assertEqual(self.secrets(), found)
        self.assertEqual(self.kept("zebrafinch", "lake is frozen"), ["lake is frozen"])
        for step in self.STEPS[:3] + self.STEPS[7:8]:
            self.assertEqual([o for o in self.go(*step)[1] if "old " in o or "Shop" in o], [], step)
        self.assertEqual(self.secrets(), found)

    def test_what_was_kept_of_a_file_goes_when_it_becomes_secret(self):
        for name, word in (("trip.txt", "zebrafinch"), ("letter.txt", "goldcrest")):
            self.put("papers/" + name, "Dear Ada, we saw a %s by the lake. " % word * 40)
        self.go("run", self.home, "--pause", "none")
        self.go("next", "--count", "9", "--worth", "0")
        self.assertEqual(self.kept("zebrafinch", "goldcrest"), ["zebrafinch", "goldcrest"])
        shutil.copy(self.work / "to-read.txt", self.base / "packet")
        db = inventory.connect(self.work, write=True)
        ids = dict(db.execute("SELECT name, id FROM files"))
        answers = self.base / "answers.jsonl"
        answers.write_text("".join(json.dumps({"id": ids[n], "home": "here", "type": "letter", "title": t, "description": "To Ada.", "project": t}) + "\n" for n, t in (("trip.txt", "Hoopoe"), ("letter.txt", "Dunnock"))))
        self.go("learn", answers)
        self.go("next", "--count", "9", "--worth", "0")
        self.assertEqual(self.kept("Hoopoe", "Dunnock"), ["Hoopoe", "Dunnock"])
        shutil.copy(self.base / "packet", self.work / "to-read.txt")            # with both letters in it
        (self.work / "pictures").mkdir(exist_ok=True)
        (self.work / "pictures" / ("page-%d.png" % ids["trip.txt"])).write_bytes(b"x")
        db.execute("UPDATE files SET secret = 'by hand' WHERE name = 'trip.txt'")
        db.commit()
        db.close()
        for _ in range(2):
            self.go("sort")
            self.assertEqual(self.secrets(), {"papers/trip.txt": "by hand"})         # a new sort leaves the mark
        self.go("share")
        self.assertEqual(self.kept("Hoopoe", "zebrafinch", "Dunnock", "Some of these files stay closed"), ["Dunnock", "Some of these files stay closed"])
        self.assertFalse((self.work / "pictures" / ("page-%d.png" % ids["trip.txt"])).exists())
        two = self.work.parent / "two"
        self.go("run", self.home, "--pause", "none", work=two)
        self.assertEqual(self.secrets(two), {"papers/trip.txt": "closed before"})
        self.assertEqual([o for o in self.go("next", "--count", "9", "--worth", "0", work=two)[1] if "trip" in o], [])


for name in [n for n in dir(Closed) if n.startswith("test_")]:
    setattr(Keys, name, None)           # they have run above


if __name__ == "__main__":
    unittest.main()
