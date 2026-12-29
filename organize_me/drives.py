"""Which folders belong to the drive that is being listed, when that is a whole computer.

A computer shows more than its own files: other drives, network folders, lists that the system makes up as they are read, and the same folder a
second time under another name. Each file should be listed once, and none that is not on this computer's own disks.
"""
import os
import re
import sys

MAC_DATA = "/System/Volumes/Data"       # a Mac keeps the person's files on a volume of its own and shows them again under "/"
LOCAL = {"ext2", "ext3", "ext4", "btrfs", "xfs", "f2fs", "zfs", "jfs", "reiserfs", "bcachefs"}
PLUGGED_IN = ("/mnt/", "/media/", "/run/")
SNAPSHOTS = {".snapshots", "timeshift"}
OTHER, AGAIN, CLOUD = "On another drive", "The same files are listed under another name", "Only in the cloud"
WORK, OWN = "organize-me's own work folder", "Linked by itself, and listed there"


def plain(path):
    """The full path, written the same way each time, to compare two of them."""
    path = os.path.realpath(path)
    return os.path.normcase(path[4:] if path.startswith("\\\\?\\") and not path.startswith("\\\\?\\UNC\\") else path)


def mounts(text):
    """The lines of Linux's /proc/self/mountinfo as {folder: (drive, folder shown from it, kind of drive)}."""
    found = {}
    for line in text.splitlines():
        first, _, second = line.partition(" - ")
        fields, kind = first.split(" "), second.split(" ")[0]
        if len(fields) > 4 and kind:
            shown, where = (re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), x) for x in fields[3:5])
            found[where] = fields[2], shown, kind
    return found


class Places:
    """Decides for each folder whether to go in."""

    def __init__(self, root, system=sys.platform, table=None):
        self.root, self.device = root, os.lstat(root).st_dev
        self.devices, self.not_here, self.mounts, self.enter = {self.device}, {}, {}, set()
        self.hidden = False     # the computer doesn't tell which files are only in the cloud
        self.own = {}           # folders in here that are linked by themselves, by name
        if system == "darwin" and os.path.realpath(root) == "/":
            self.not_here["/System/Volumes"] = AGAIN
            if os.path.isdir(MAC_DATA):
                self.devices.add(os.lstat(MAC_DATA).st_dev)
        if system.startswith("linux"):
            if table is None:
                try:
                    with open("/proc/self/mountinfo", encoding="utf-8", errors="surrogateescape") as file:
                        table = file.read()
                except OSError:
                    table = ""
            self.mounts = mounts(table)
            self._linux(root)

    def _linux(self, root):
        """Home and system often lie on parts of their own, so these are gone into. A drive that was plugged in is a folder to list by itself."""
        inside, seen = root.rstrip("/") + "/", set()
        for where in sorted(self.mounts, key=lambda w: (len(w), w)):
            drive, shown, kind = self.mounts[where]
            again = (drive, shown) in seen or shown != "/" and kind != "btrfs"
            seen.add((drive, shown))
            if where == root or not where.startswith(inside):
                continue
            if kind not in LOCAL or (where + "/").startswith(PLUGGED_IN) and not inside.startswith(PLUGGED_IN) or SNAPSHOTS & set(where.split("/")):
                self.not_here[where] = OTHER
            elif again:
                self.not_here[where] = AGAIN
            else:
                try:
                    self.devices.add(os.lstat(where).st_dev)
                except OSError:
                    self.not_here[where] = OTHER

    def why_not(self, path, info):
        """Why this folder is left out, or None."""
        if path in self.not_here:
            return self.not_here[path]
        if os.name != "nt" and info.st_dev not in self.devices:
            return OTHER
        return None
