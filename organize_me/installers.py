"""Unpacked installers and installed programs, wherever they lie. Names and the listing are enough: nothing is opened."""
import re

# What the common makers of installers put beside their setup program.
PARTS = set("setup.ini setup.inx setup.iss setup.xml setup.bin setup.cab layout.bin data1.cab data1.hdr data2.cab _setup.dll abcpy.ini instmsia.exe instmsiw.exe isscript.msi 0x0409.ini autorun.inf "
            "media.cab media_db.db install.xml install.ini vcredist_x86.exe vcredist_x64.exe dotnetfx.exe".split())
PART_ENDINGS = {"cab", "msi", "msp", "mst"}
STARTER = re.compile(r"^(set-?up|install(er)?|autorun|autoplay)[ _-]?\w{0,8}\.(exe|app)$|\.msi$")
PAYLOADS = {"payloads", "deployment"}         # an Adobe suite has these beside its setup program
UNINSTALLER = re.compile(r"^(unins\d{3}|uninst\w{0,8}|_uninst\w*)\.exe$")
COMMON = {"download", "downloads", "desktop", "my received files", "documents", "my documents", "temp", "tmp"}      # many things lie side by side here, and make no installer together


class Installers:
    """`unpacked` holds the ids of folders with an installer, `installed` those with a program. What lies below belongs to them."""

    def __init__(self, db, inside=()):
        names, dlls = {}, {}
        endings = sorted(PART_ENDINGS | {"exe"})
        listed = sorted(PARTS)
        for folder, name in db.execute("SELECT dir_id, LOWER(name) FROM files WHERE ext IN (%s) OR LOWER(name) IN (%s)" % (",".join("?" * len(endings)), ",".join("?" * len(listed))), endings + listed):
            names.setdefault(folder, set()).add(name)
        for folder, count in db.execute("SELECT dir_id, COUNT(*) FROM files WHERE ext = 'dll' GROUP BY dir_id"):
            dlls[folder] = count
        below = {}
        for up, name in db.execute("SELECT parent_id, LOWER(name) FROM dirs WHERE LOWER(name) IN ('payloads', 'deployment', 'install.app', 'setup.app')"):
            below.setdefault(up, set()).add(name)
        self.unpacked, self.installed = set(), set()
        for id, up, name in db.execute("SELECT id, parent_id, LOWER(name) FROM dirs"):
            if up is None or name in COMMON or id in inside:        # the top of a drive or a linked folder holds more than one thing
                continue
            here = names.get(id, set())
            starts = {n for n in here | below.get(id, set()) if STARTER.search(n)}
            parts = {n for n in here if n in PARTS or n.rpartition(".")[2] in PART_ENDINGS}
            if starts and (len(parts - starts) >= 2 or len(parts | starts) >= 3 and parts & PARTS or PAYLOADS & below.get(id, set())):
                self.unpacked.add(id)
            elif dlls.get(id, 0) >= 1 and any(map(UNINSTALLER.search, here)) or dlls.get(id, 0) >= 3 and any(n.endswith(".exe") for n in here):
                self.installed.add(id)
