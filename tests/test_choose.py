"""The setup that names many folders in one, on an invented computer."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tidy  # noqa: E402,F401
from test_aside import quietly  # noqa: E402
from organize_me import choose, inventory  # noqa: E402

HOME = ["Documents/Letters", "Documents/Claude/Projects", "Documents/KeePass", "Pictures/2019", "Music", "Projects", "AppData/Roaming/Claude", ".claude", ".ssh", "Library", "Claude", "1Password", "organize-me/organize_me"]
DRIVE = ["Photos/Old", "Users/ada/Documents", "Windows/System32", "Program Files", "System Volume Information", "$RECYCLE.BIN", "Work"]


def computer(base):
    """Folders of an invented person: a user folder and one more drive."""
    for top, names in (("home", HOME), ("drives/Old disk", DRIVE)):
        for name in names:
            (base / top / name).mkdir(parents=True)
    (base / "home" / "Loose.txt").write_text("loose")
    for name in ("home/Documents/Letters/One.txt", "home/Pictures/2019/Two.jpg", "drives/Old disk/Work/Three.txt", "home/Music/Four.mp3"):
        (base / name).write_text(name)
    (base / "INVENTED.txt").write_text("Everything in here is invented.")


class Choose(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.base)
        computer(self.base)
        # A Mac's temporary folder is in /private/var, which is no place for a person's drive.
        tops = mock.patch.object(choose, "TOPS", choose.TOPS - {self.base.parts[1]})
        tops.start()
        self.addCleanup(tops.stop)
        self.home, self.drive = self.base / "home", self.base / "drives" / "Old disk"
        self.target, self.program = self.home / choose.NAME, self.home / "organize-me"

    def chooser(self, more=None):
        made = choose.Chooser(self.home, more or [("Old disk", str(self.drive), None)], self.target, self.program, environ={})
        self.addCleanup(made.server.server_close)
        return made

    def short(self, path):
        return Path(path).relative_to(self.base).as_posix()

    def test_only_folders_that_can_be_linked_by_hand_are_offered(self):
        rows = self.chooser().rows
        self.assertEqual({self.short(r["path"]) for r in rows if not r["why"]},
                         {"home/Documents/Letters", "home/Pictures", "home/Music", "home/Projects", "drives/Old disk/Photos", "drives/Old disk/Work"})
        left = {self.short(r["path"]): r["why"] for r in rows if r["why"]}
        self.assertEqual(set(left), {"home/Documents", "home/Documents/Claude", "home/Documents/KeePass", "home/Claude", "home/1Password", "drives/Old disk/Users"})
        self.assertIn("“Claude”, “KeePass”", left["home/Documents"])

    def test_what_may_never_be_named(self):
        for path in (self.home, self.base, Path("/"), self.home / "AppData", self.home / "AppData/Roaming/Claude", self.home / ".claude", self.home / ".ssh", "\\\\server\\share", "//server/share", "Documents",
                     self.home / "gone", self.home / "Loose.txt", "/usr", "/etc", self.drive / "Users" / "ada"):
            with self.assertRaises(choose.Left, msg=str(path)):
                choose.check(path, str(self.home), {})
        with self.assertRaises(choose.Left):
            choose.check(self.home / "Music", str(self.home), {"CLAUDE_CONFIG_DIR": str(self.home / "Music" / "settings")})

    @unittest.skipIf(os.name == "nt", "Making links needs a right on Windows")
    def test_a_user_folder_that_is_reached_through_a_link_in_a_system_place(self):
        (self.base / "people").symlink_to(self.home)
        with mock.patch.object(choose, "TOPS", choose.TOPS | {self.base.parts[1]}):
            for home in (self.home, self.base / "people"):
                self.assertIsNone(choose.check(home / "Music", str(home), {}))
            with self.assertRaises(choose.Left):
                choose.check(self.drive / "Work", str(self.home), {})

    @unittest.skipIf(os.name == "nt", "Making links needs a right on Windows")
    def test_links_and_folders_that_cannot_be_read_are_left_out(self):
        (self.home / "Short").symlink_to(self.home)
        with mock.patch.object(choose, "folders_in", lambda path, real=choose.folders_in: (_ for _ in ()).throw(PermissionError()) if Path(path).name == "Music" else real(path)):
            left = {self.short(r["path"]): r["why"] for r in self.chooser().rows if r["why"]}
        self.assertIn("link to another place", left["home/Short"])
        self.assertIn("can't tell", left["home/Music"])

    def test_nothing_is_written_until_the_person_saves(self):
        before = sorted(self.base.rglob("*"))
        made = self.chooser([("Net", "/mnt/net", "It is on a network")])
        made.page()
        self.assertEqual(sorted(self.base.rglob("*")), before)
        made.save([str(self.home / "Music")], False)
        self.assertEqual({p.relative_to(self.target).as_posix() for p in set(self.base.rglob("*")) - set(before) if p.is_file()}, {".claude/settings.json", "READ ME.txt", "CLAUDE.md"})
        self.assertEqual(json.loads(choose.settings_path(self.target).read_text("utf-8")), {"permissions": {"additionalDirectories": [str(self.home / "Music"), str(self.program)]}})
        self.assertNotIn(choose.NAME, {r["name"] for r in self.chooser().rows})

    def test_an_existing_file_changes_only_when_the_person_agrees(self):
        path = choose.settings_path(self.target)
        path.parent.mkdir(parents=True)
        old = {"model": "opus", "permissions": {"deny": ["Read(./.env)"], "additionalDirectories": ["/elsewhere", str(self.home / "Music")]}}
        path.write_text(json.dumps(old))
        made = self.chooser()
        self.assertIn('"others": ["/elsewhere"]', made.page())
        with self.assertRaises(PermissionError):
            made.save([str(self.home / "Projects")], False)
        self.assertEqual(json.loads(path.read_text()), old)
        made.save([str(self.home / "Projects"), "/elsewhere"], True)
        old["permissions"]["additionalDirectories"] = [str(self.home / "Projects"), "/elsewhere", str(self.program)]
        self.assertEqual(json.loads(path.read_text()), old)
        for broken in ("{", '{"permissions": []}', "[]", '{"permissions": {"additionalDirectories": "x"}}'):
            path.write_text(broken)
            made = self.chooser()
            self.assertTrue(made.trouble)
            with self.assertRaises(ValueError):
                made.save([str(self.home / "Projects")], True)
            self.assertEqual(path.read_text(), broken)

    def test_a_cloud_drive_is_a_wish_until_its_list_is_here(self):
        made = self.chooser()
        self.assertIn('"drives": [{"name": "Google Drive", "on": false}]', made.page())
        made.save([str(self.home / "Pictures")], False, ["Google Drive", "/etc"])
        self.assertEqual(choose.wishes(self.target), ["Google Drive"])
        self.assertIn("Google Drive", (self.target / "CLAUDE.md").read_text("utf-8"))
        self.assertIn('"on": true', self.chooser().page())
        work = self.base / "work"
        with mock.patch.object(choose.Path, "home", lambda: self.home):
            code, out = quietly("run", "--linked", self.target, "--work", work, "--pause", "none")
            self.assertEqual(code, 0, out)
            self.assertIn("also wants Google Drive", out)
            self.assertIn("Not covered yet: Google Drive", quietly("covered", "--work", work)[1])
            page = self.base / "page.json"
            page.write_text(json.dumps({"files": [{"id": "1", "title": "a.pdf", "mimeType": "application/pdf", "parentId": "0A"}]}))
            self.assertEqual(quietly("cloud", page, "--work", work)[0], 0)
            self.assertNotIn("Not covered yet", quietly("covered", "--work", work)[1])
            self.assertNotIn("also wants", quietly("run", "--linked", self.target, "--work", work)[1])
        self.chooser().save([str(self.home / "Pictures")], True)
        self.assertEqual(choose.wishes(self.target), [])
        self.assertNotIn("Google Drive", (self.target / "CLAUDE.md").read_text("utf-8"))

    def test_the_page_answers_nobody_else(self):
        made = self.chooser()
        done = threading.Thread(target=made.run, args=(lambda address: None,), daemon=True)
        self.addCleanup(done.join, 10)
        self.addCleanup(made.ended.set)         # also when a check below fails, so that nothing waits for a click
        with contextlib.redirect_stdout(io.StringIO()):
            done.start()
            root = "http://127.0.0.1:%d" % made.server.server_port

            def ask(address, body=None, **headers):
                try:
                    with urllib.request.urlopen(urllib.request.Request(address, json.dumps(body).encode() if body else None, headers), timeout=10) as answer:
                        return answer.status, answer.read().decode()
                except urllib.error.HTTPError as error:
                    return error.code, error.read().decode()

            music = {"folders": [str(self.home / "Music")]}
            self.assertEqual(ask(root + "/")[0], 404)
            self.assertEqual(ask(root + "/save", music)[0], 404)
            self.assertEqual(ask(made.address, Host="example.com")[0], 404)
            self.assertEqual(ask(made.address)[0], 200)
            code, said = ask(made.address + "save", {"folders": [str(self.home)]})
            self.assertEqual(code, 400)
            self.assertIn("doesn't name", said)
            self.assertFalse(self.target.exists())
            self.assertEqual(ask(made.address + "save", music)[0], 200)
            done.join(10)
        self.assertFalse(done.is_alive())

    def test_claude_does_not_start_it(self):
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}), mock.patch.object(choose, "Chooser") as made, contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(choose.main([]), 1)
            self.assertEqual(choose.main(["--example", str(self.home)]), 1)
        made.assert_not_called()
        self.assertIn("person's choice", said.getvalue())

    def test_run_lists_the_named_folders_and_no_others(self):
        self.chooser().save([str(self.home / "Pictures"), str(self.drive / "Work")], False)
        path = choose.settings_path(self.target)
        whole = json.loads(path.read_text())
        whole["permissions"]["additionalDirectories"] += [str(self.home), "../Music", str(self.home / "gone")]
        path.write_text(json.dumps(whole))
        with mock.patch.object(choose, "PROGRAM", self.program), mock.patch.object(choose.Path, "home", lambda: self.home), mock.patch.object(choose.linked, "__defaults__", (None, {}, self.program)):
            code, out = quietly("run", "--linked", self.target, "--work", self.base / "work", "--pause", "none")
        self.assertEqual(code, 0, out)
        self.assertIn("Left out: %s. It is your user folder" % self.home, out)
        db = inventory.connect(self.base / "work")
        self.assertEqual({r[0] for r in db.execute("SELECT name FROM files")}, {"Two.jpg", "Three.txt", "Four.mp3"})
        db.close()


class Starters(unittest.TestCase):
    def test_the_files_to_double_click(self):
        for name in ("Choose folders on Windows.cmd", "organize_me/with-python.cmd"):
            windows = (choose.PROGRAM / name).read_bytes()
            self.assertEqual(windows.count(b"\n"), windows.count(b"\r\n"))
            self.assertTrue(windows.isascii())
        mac = choose.PROGRAM / "Choose folders on Mac or Linux.command"
        self.assertNotIn(b"\r", mac.read_bytes())
        self.assertTrue(os.name == "nt" or os.access(mac, os.X_OK))


if __name__ == "__main__":
    unittest.main()
