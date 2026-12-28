"""Software projects among the listed folders, and what their tools wrote. Names and the listing are enough, and the list that git keeps of the files that people put under its care."""
import json
import posixpath
import re
import struct

# A file that marks a folder as a project -> the folders beside it that its tools write and can write again.
WEB = "dist build out .next .nuxt .output .svelte-kit .turbo .parcel-cache .angular .docusaurus storybook-static coverage"
MARKS = {name: set(folders.split()) for name, folders in {
    "package.json": WEB, "angular.json": WEB, "cargo.toml": "target", "pom.xml": "target", "build.gradle": "build .gradle", "build.gradle.kts": "build .gradle",
    "setup.py": "build dist", "pyproject.toml": "build dist", "cmakelists.txt": "build out cmake-build-debug cmake-build-release", "pubspec.yaml": "build .dart_tool",
    "go.mod": "", "composer.json": "", "gemfile": "", "mix.exs": "_build", "stack.yaml": ".stack-work", "platformio.ini": ".pio"}.items()}
BY_ENDING = {"csproj": {"bin", "obj"}, "vbproj": {"bin", "obj"}, "fsproj": {"bin", "obj"}, "vcxproj": {"debug", "release", "x64"}, "sln": {"debug", "release", "x64"}}
ALL = set().union(*MARKS.values(), *BY_ENDING.values())
ANYWHERE = {"dist"}          # written by tools wherever it lies inside a project; the other names are also words that people use


def tracked(index):
    """
    The folders with a name such as "build" in which git keeps files, from its file `index`. Tools can't write these again: somebody did, or chose to keep them.
    Raises ValueError if it can't be read. https://git-scm.com/docs/index-format
    """
    if index[:4] != b"DIRC" or len(index) < 12:
        raise ValueError("Not an index of git")
    version, count = struct.unpack(">LL", index[4:12])
    if version not in (2, 3, 4):
        raise ValueError("An index that is not known")
    at, path, found = 12, b"", set()
    for _ in range(count):
        flags = int.from_bytes(index[at + 60:at + 62], "big")
        name = at + (64 if version > 2 and flags & 0x4000 else 62)
        if version == 4:              # each path says how much of the one before it is dropped
            drop = index[name] & 0x7F
            while index[name] & 0x80:
                name += 1
                drop = (drop + 1 << 7) | index[name] & 0x7F
            name += 1
        end = index.find(b"\0", name)
        if end < 0:
            raise ValueError("The index breaks off")
        path = path[:len(path) - drop] + index[name:end] if version == 4 else index[name:end]
        at = end + 1 if version == 4 else at + ((end - at) // 8 + 1) * 8
        folders = path.decode("utf-8", "replace").split("/")[:-1]
        found.update("/".join(folders[:n + 1]) for n, folder in enumerate(folders) if folder.lower() in ALL)
    return sorted(found)


def _way(top, path):
    """A whole path in one spelling, on any system."""
    return posixpath.normpath((top + "/" + path if top else path).replace("\\", "/")).lower()


class Projects:
    """`inside` holds the ids of all folders in a project, `built` those that its tools wrote, and `below` these with all folders in them."""

    def __init__(self, db):
        writes = {}
        ends = sorted(BY_ENDING)
        for folder, name, ext in db.execute("SELECT dir_id, LOWER(name), ext FROM files WHERE LOWER(name) IN (%s) OR ext IN (%s)" % (",".join("?" * len(MARKS)), ",".join("?" * len(ends))), sorted(MARKS) + ends):
            writes.setdefault(folder, set()).update(MARKS.get(name) or BY_ENDING.get(ext) or ())
        git = {r[0] for r in db.execute("SELECT parent_id FROM dirs WHERE LOWER(name) = '.git'")}
        kept = set()             # (root, path) of the folders in git's care
        lists, tops = {}, dict(db.execute("SELECT id, path FROM roots"))
        for root, path, found in db.execute("SELECT d.root_id, d.path, l.found FROM looked l JOIN files f ON f.id = l.file_id JOIN dirs d ON d.id = f.dir_id WHERE f.name = 'index'"):
            lists[root, path] = json.loads(found).get("tracked", ())
            if path.rpartition("/")[2] == ".git":
                kept.update((root, path[:-len(".git")] + folder) for folder in lists[root, path])
        full = {_way(tops[root], path): found for (root, path), found in lists.items()}
        for root, path, found in db.execute("SELECT d.root_id, d.path, l.found FROM looked l JOIN files f ON f.id = l.file_id JOIN dirs d ON d.id = f.dir_id WHERE f.name = '.git'"):
            way = json.loads(found).get("gitdir")          # in a working copy, .git is a file that says where git keeps its list
            if way:
                way = _way("", way) if re.match(r"[/\\]|\w:", way) else _way(tops[root], path + "/" + way)
                end = "/" + "/".join(way.split("/")[-3:])
                near = [way] if way in full else [w for w in full if w.endswith(end)]            # a project that was moved keeps this end
                for folder in full[near[0]] if len(near) == 1 else ():
                    kept.add((root, path + "/" + folder if path else folder))
        self.inside, self.built, self.below = set(), set(), set()
        for id, up, name, root, path in db.execute("SELECT id, parent_id, LOWER(name), root_id, path FROM dirs ORDER BY id"):       # a folder's number is above its parent's
            if (up in self.inside and name in ANYWHERE or name in writes.get(up, ())) and (root, path) not in kept:
                self.built.add(id)
            if id in self.built or up in self.below:
                self.below.add(id)
            # A stray package.json at the top of a drive or a home folder makes no project of everything in it
            if up in self.inside or id in git or id in writes and up is not None:
                self.inside.add(id)
