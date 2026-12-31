"""
Files that belong together by their names and only work, or only make sense, side by side: a photo with its edits, a Live Photo with its film, a raw picture with its JPEG,
a film with its subtitles, a drawing of a map with its tables. They always lie in one folder. Another arrangement of that folder must never part them.

So do the pages of a website that lies on a drive as files, in all of its folders; sites() finds those.

Papers don't count: "report.docx" and "report.pdf" are two versions, and somebody may well want the final one elsewhere.
"""
import re
from array import array
from collections import defaultdict

from .naming import extension

# The first kind leads: its place holds for all. A file that is only about another one comes last.
_ORDER = ("jpg jpeg jpe heic heif avif png tif tiff webp gif bmp", "cr2 cr3 nef arw dng orf rw2 raf srw pef raw", "mov mp4 m4v avi mkv mpg mpeg mts m2ts 3gp wmv webm",
          "wav aif aiff flac m4a mp3 ogg opus wma", "shp", "dbf shx prj cpg sbn sbx qix", "xmp aae thm lrv json xml srt sub idx vtt ass ssa sup lrc cue nfo pp3 dop on1 vrd")
RANK = {ext: rank for rank, some in enumerate(_ORDER) for ext in some.split()}
ABOUT = len(_ORDER) - 1                 # files that say something of another one, and are nothing alone
_EDITED = re.compile(r"^(img_)[eo](\d{4,})$|^(.+?)[-_ ]?(?:\(edited\)|edited|bearbeitet)$|^(pxl_\d+_\d+)[.~].*$|^(.+)~\d+$")
_PART = re.compile(r"\.[a-z]{2,3}(?:-[a-z]{2,4})?$|\.(?:forced|sdh|cc|default|full)$")


def _stem(name):
    """What a name has in common with those that belong to it: "IMG_E0012.JPG", "IMG_0012.AAE" and "img_0012.jpg.xmp" all give "img_0012"."""
    ext, stem = extension(name), name.casefold()
    if ext:
        stem = stem[:-len(ext) - 1]
    if RANK.get(ext) == ABOUT:
        while True:                     # "film.en.forced.srt" and "photo.jpg.xmp"
            inner = extension(stem)
            if inner in RANK:
                stem = stem[:-len(inner) - 1]
            elif _PART.search(stem):
                stem = _PART.sub("", stem)
            else:
                break
    found = _EDITED.match(stem)
    if found:
        stem = found[1] + found[2] if found[1] else found[3] or found[4] or found[5]
    return stem


def groups(names, places):
    """Lists of files in one folder that belong together, the one that leads first."""
    held = defaultdict(list)
    for i, (name, place) in enumerate(zip(names, places)):
        rank = RANK.get(extension(name))
        if rank is not None:
            held[place, _stem(name)].append((rank, len(name), i))
    for some in held.values():
        if len(some) > 1 and min(some)[0] < ABOUT:
            yield [i for _, _, i in sorted(some)]


# What a website, a wiki or a manual is made of when it lies on a drive as files: pages that link to each other, and what they show. Moving one page breaks its links.
_PAGES = set("html htm xhtml shtml php asp aspx jsp md markdown wiki mediawiki".split())
_SHOWN = set("css js mjs map json xml rss svg ico gif png jpg jpeg webp avif woff woff2 ttf eot otf swf txt htaccess".split())
_START = re.compile(r"^(?:index|default|home|main|start|main[ _]page|startpage|hauptseite|accueil|inicio|_sidebar)$")
_SAVED = re.compile(r"(?:_files|-dateien|_fichiers|_archivos|_file)$")


def sites(names, places, up, folders):
    """
    The folders that hold a website or a wiki, the topmost of each: a start page, five pages or more, and hardly anything else. `up` gives the folder around a folder, which always
    comes before it, and `folders` their names. Single pages that somebody saved, each with its own start page or its own folder of pictures, are no site.
    """
    n = len(up)
    pages, parts, every, start = [0] * n, [0] * n, [0] * n, bytearray(n)
    for name, v in zip(names, places):
        ext = extension(name)
        every[v] += 1
        if ext in _PAGES:
            pages[v] += 1
            start[v] = start[v] or bool(_START.match(name[:-len(ext) - 1].casefold()))
        elif ext in _SHOWN:
            parts[v] += 1
    for v in range(1, n):
        if folders[v].casefold() == ".obsidian":           # a folder of notes that link to each other
            start[up[v]] = 1
    for v in range(n - 1, 0, -1):
        if not _SAVED.search(folders[v].casefold()):
            pages[up[v]] += pages[v]
        parts[up[v]] += parts[v]
        every[up[v]] += every[v]
    out, inside = [], bytearray(n)
    for v in range(1, n):
        inside[v] = inside[up[v]]
        # Never a whole listed folder, for that is what the maps are about.
        if not inside[v] and up[v] and start[v] and pages[v] >= 5 and pages[v] >= 0.1 * every[v] and pages[v] + parts[v] >= 0.8 * every[v]:
            out.append(v)
            inside[v] = 1
    return out


def called(lead, now, name):
    """The name of a file when the one that it belongs to is called `now` instead of `lead`: what their names have in common changes, and the rest stays."""
    cut = lambda x: x[:-len(extension(x)) - 1] if extension(x) else x  # noqa: E731
    old, new = cut(lead), cut(now)
    if name.casefold().startswith(old.casefold()):
        return new + name[len(old):]
    return new + " edited" + (name[-len(extension(name)) - 1:] if extension(name) else "")


def leads(names, places):
    """For each file how far before it the one lies that it belongs to, or 0. Small numbers that repeat, so the page stays small."""
    out = array("i", bytes(4 * len(names)))
    for first, *others in groups(names, places):
        for i in others:
            out[i] = i - first
    return out
