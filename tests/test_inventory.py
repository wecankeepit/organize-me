import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]
import tidy  # noqa: E402,F401
from organize_me import inventory, naming  # noqa: E402


class InventoryTest(unittest.TestCase):
    def test_invented_inventory(self):
        with tempfile.TemporaryDirectory() as work:
            subprocess.run([sys.executable, str(REPO / "examples/invented/make.py"), "inventory", work], check=True, capture_output=True)
            db = inventory.connect(work)
            rows = db.execute("SELECT * FROM inventory").fetchall()
            self.assertEqual(len(rows), 4057)
            self.assertEqual({r["answer"] for r in rows}, {"mine", "theirs"})
            bundles = {r["bundle"] for r in rows}
            self.assertIn("Video/family/Christmas edit.imovielibrary", bundles)
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM files")
            db.close()

    def test_names(self):
        self.assertEqual(naming.extension("a.tar.GZ"), "gz")
        self.assertEqual(naming.extension(".bashrc"), "")
        self.assertEqual(naming.extension("Dr. Smith letter"), "")
        self.assertEqual(naming.kind_of("IMG_1.HEIC"), "photo")
        for name in ("id_rsa", ".env", "my passwords.txt", "vault.kdbx", "archive.pst", "._id_rsa", "Recovery Codes.pdf"):
            self.assertTrue(naming.secret_file(name), name)
        for name in ("password_reset.js", "compassword.doc", "keynote.key", "photo.jpg"):
            self.assertIsNone(naming.secret_file(name), name)
        for path in ("a/.ssh", "Users/x/Library/Mail", "x/AppData/Local/Google/Chrome", "Library/Keychains"):
            self.assertTrue(naming.secret_dir(path), path)
        self.assertIsNone(naming.secret_dir("Documents/Mail"))


if __name__ == "__main__":
    unittest.main()
