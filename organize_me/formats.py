"""File systems: what the format of a drive means for the files on it. It belongs to the drive, so every file there shares it.

Sources, read on 30 December 2026: https://learn.microsoft.com/en-us/windows/win32/fileio/filesystem-functionality-comparison (sizes, journals),
https://eclecticlight.co/2025/11/18/which-local-file-systems-does-macos-26-support/ (what a Mac reads and writes), https://docs.kernel.org/filesystems/ (Linux).
"""
import re

GB = 1 << 30
MAC, WINDOWS, LINUX = "Mac", "Windows", "Linux"
NETWORK, CLOUD, UNKNOWN = "Network folder", "Cloud drive", "File system not known"

# name: (how systems call it, largest file or None, who writes to it, who only reads it, whether a journal or the like protects it, what else to say)
KINDS = {
    "APFS": (r"apfs", None, (MAC,), (), True, "Windows and Linux need extra software to read it."),
    "Mac OS Extended (HFS+)": (r"hfs(\+|plus|x)?", None, (MAC,), (LINUX,), True, "Windows needs extra software to read it."),
    "NTFS": (r"ntfs\d*|ntfsplus", None, (WINDOWS, LINUX), (MAC,), True, ""),
    "NTFS or exFAT": (r"fuseblk", None, (WINDOWS, LINUX), (), None, "Linux doesn’t say which of the two it is."),
    "exFAT": (r"exfat", None, (MAC, WINDOWS, LINUX), (), False, ""),
    "FAT32": (r"fat32|vfat|msdos|fat|fat16|fat12", 4 * GB - 1, (MAC, WINDOWS, LINUX), (), False, ""),
    "ext4": (r"ext[234]", None, (LINUX,), (), True, "A Mac and Windows need extra software to read it."),
    "Btrfs": (r"btrfs", None, (LINUX,), (), True, "A Mac and Windows need extra software to read it."),
    "XFS": (r"xfs", None, (LINUX,), (), True, "A Mac and Windows need extra software to read it."),
    "F2FS": (r"f2fs", None, (LINUX,), (), True, "A Mac and Windows need extra software to read it."),
    "ZFS": (r"zfs", None, (), (), True, "It needs extra software on most computers."),
    "ReFS": (r"refs", None, (WINDOWS,), (), True, "A Mac and Linux need extra software to read it."),
    "Disc (UDF or ISO 9660)": (r"udf|iso9660|cd9660|cdfs", None, (), (MAC, WINDOWS, LINUX), None, ""),
}
SHARED = re.compile(r"smbfs|cifs|smb[23]|nfs\d?|afpfs|webdav|davfs|9p|fuse\.sshfs", re.I)


def name_of(kind, network=False, cloud=False):
    if cloud:
        return CLOUD
    if network or SHARED.fullmatch(kind or ""):
        return NETWORK
    return next((name for name, about in KINDS.items() if re.fullmatch(about[0], kind or "", re.I)), kind or UNKNOWN)


def largest(name):
    """The largest file that such a drive holds, in bytes, or None where no real file comes near the limit."""
    return KINDS[name][1] if name in KINDS else None


def _list(some):
    some = list(some)
    return some[0] if len(some) == 1 else "%s and %s" % (", ".join(some[:-1]), some[-1])


def says(name):
    """Sentences for people on what this means."""
    if name == NETWORK:
        return ["Every computer on the network can use it, and the server decides how files are kept."]
    if name == CLOUD:
        return ["The service keeps the files, so its own rules hold."]
    if name not in KINDS:
        return []
    _, most, write, read, journal, more = KINDS[name]
    out = []
    if write:
        out.append("%s can read and write it%s." % (_list(write), ", and %s can only read it" % _list(read) if read else ""))
    elif read:
        out.append("%s can read it." % _list(read))
    if more:
        out.append(more)
    if most:
        out.append("No file here can be 4 GB or larger, so a long film or a disk image may not fit.")
    elif write:
        out.append("There is no limit to a file’s size that matters.")
    if journal is False:
        out.append("It keeps no log of its changes, so a cable pulled out too early can damage it. Eject it first.")
    return out
