"""Suggested names: the same facts put together in several ways. No model writes a name, and no file is renamed.

A reader finds the facts of a file, and this puts them in order. So all names of a system look alike, another system takes
seconds and no reading, and a fact that nobody knows is left out instead of guessed.
"""
import re
import unicodedata
import urllib.parse

from .beside import called
from .facets.facts import date_text
from .facets.words import CAMEL as _CAMEL, KIND_NAMES, plain, words
from .naming import extension

SYSTEMS = (
    ("date", "Date first", "Sorts by time in any folder."),
    ("subject", "Subject first", "Keeps what belongs together side by side."),
    ("type", "Type first", "Letters with letters, invoices with invoices."),
    ("short", "Short", "For folders that already tell the subject and the year."),
)
LONGEST = 120
ROOM = 12           # for the ending and a number
NUMBERED = {"Photos": "Photo", "Videos": "Video", "Sound": "Recording"}      # these keep the number that a camera gave them
_ALWAYS_PHOTO = re.compile(r"^(?:a |an )?(photo|picture|video|image)s?(?: (?:taken|made|shot))?(?: (?:in|on|at|near) .*)?$", re.I)
CODED = re.compile(r"%[0-9A-Fa-f]{2}")
_REFUSED = re.compile(r'[<>"?*\x00-\x1f\x7f]')
_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)$", re.I)
# Words that a computer or a hurry puts into names. A name of nothing else says nothing.
_EMPTY = set("img image dsc dscn dscf pict pic picture photo foto scan scanned scn doc document text file untitled new copy of the a and final draft old misc tmp temp "
             "message mail mov mvi vid video clip track audio recording page part item version ver rev v x download data note notes stuff neu kopie copia sans titre "
             "jan feb mar apr may jun jul aug sep oct nov dec am pm".split())


def tidy(text):
    """Text as every system can hold it in a file's name."""
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\s*:\s*", ", ", re.sub(r"(?<=\d):(?=\d)", ".", text))
    text = _REFUSED.sub("", re.sub(r"[/\\|]", "-", text))
    return re.sub(r"\s+", " ", text).strip(" .,-_")


def telling(name):
    """The part of today's name that says something, or ''."""
    ext = extension(name)
    stem = name[: -len(ext) - 1] if ext else name
    if CODED.search(stem):         # a download keeps "%20" for a space. A whole path in codes is an app's
        stem = urllib.parse.unquote(stem)
        if CODED.search(stem) or "/" in stem or ":" in stem or "\ufffd" in stem:
            return ""
    if " " not in stem and len([p for p in _CAMEL.split(stem) if len(p) > 1]) > 1 and not re.match(r"(?i)(mc|mac)[A-Z][a-z]+$", stem):
        stem = _CAMEL.sub(" ", stem)           # PaintingOldBoats
    found = [w for w in words(stem) if w.isalpha()]
    if not any(len(w) > 2 and w not in _EMPTY for w in found):
        return ""
    if " " not in stem:
        stem = re.sub(r"[_.]+", " ", stem)
    stem = re.sub(r"\s*\((?:\d+|copy)\)$|^copy of |[ -]+copy(?: \d+)?$", "", stem, flags=re.I)
    stem = re.sub(r"(?<!\d)(?:19|20)\d\d[-_. ]?[01]\d[-_. ]?[0-3]\d(?!\d)", "", stem)
    stem = re.sub(r"(?<=\w)[-_ ]{2,}(?=\w)", lambda m: " - " if " " in m[0] and "-" in m[0] else " ", stem)             # what stood on both sides of the date
    return tidy(re.sub(r"\(\W*\)|\[\W*\]|\{\W*\}", "", stem))            # brackets that held the date


def _held(part, text):
    """Whether a text already says this, so that a name doesn't say it twice."""
    said = set(words(text))
    return all(w in said for w in words(part))


def _mostly_held(part, text):
    """Whether a text says two thirds of this or more: "Roof repair, Wren Street" in "Estimate for the roof repair"."""
    said, telling_words = set(words(text)), [w for w in words(part) if len(w) > 2]
    return len(telling_words) > 2 and sum(w in said for w in telling_words) * 3 >= len(telling_words) * 2


def parts(name, group, facts, date):
    """(date, title, subject, type, number) for one file, or None when nothing beyond its date and kind is known."""
    facts = {f: v[0] for f, v in (facts or {}).items()}
    kind = NUMBERED.get(group)
    title, type_ = tidy(facts.get("title", "")), tidy(facts.get("type", ""))
    if kind and _ALWAYS_PHOTO.match(title):
        title = ""
    own = title or telling(name)
    subject = next((tidy(facts[f]) for f in ("project", "event", "person", "place") if facts.get(f)), "")
    if not own and not subject and not (kind and facts.get("date")):      # of a photo that was opened, the day is worth telling
        return None
    numbers = re.findall(r"\d{3,}", name) if kind and not title else []
    if kind and (not type_ or _ALWAYS_PHOTO.match(type_)):       # a scan or a screenshot is no photo
        type_ = kind
    type_ = type_[:1].upper() + type_[1:] if type_ else {"Email": "Mail"}.get(group, group[:-1] if group.endswith("s") else group)
    place = tidy(facts.get("place", ""))
    if kind and place and not own and not _held(place, subject):
        own = "%s, %s" % (place, kind)
    return date, own or type_, subject, type_, numbers[-1] if numbers else ""


def put_together(system, found):
    date, title, subject, type_, number = found
    if subject and (_held(subject, title) or plain(subject) == plain(title) or system != "subject" and _mostly_held(subject, title)):
        subject = ""
    if system == "date":
        out = " ".join(x for x in (date, title) if x)
        if subject and len(out) + len(subject) + 2 <= LONGEST - ROOM:       # rather left out than cut
            out += ", " + subject
    elif system == "subject":
        out = ", ".join(x for x in (subject, title, date) if x)
    elif system == "type":
        rest = title[len(type_):].lstrip(" ,-") if plain(title).startswith(plain(type_)) else title
        if _held(rest, type_):         # "Mail archive 2009, archive"
            rest = ""
        out = ", ".join(x for x in (" ".join(x for x in (type_, date) if x), subject, rest) if x)
    else:
        out = title
    return out[:1].upper() + out[1:] + (" " + number if number else "")


def ended(stem, ext, more=""):
    most = LONGEST - len(ext) - len(more) - 1
    if len(stem) > most:
        at = stem.rfind(" ", most // 2, most + 1)       # between two words, if there is a place
        stem = stem[:at if at > 0 else most]
    stem = stem.rstrip(" .,-_")
    if _RESERVED.match(stem):
        stem += "_"
    return stem + more + ("." + ext if ext else "")


def suggest(labelled):
    """{system: [name or None for each file]}. What is generally downloadable gets none. No two files get the same name, whatever folders they end up in, except copies of one file."""
    kinds, codes = labelled.facet("kind"), labelled.codes["kind"]
    group = {}
    found = []
    for i, name in enumerate(labelled.names):
        code = codes[i]
        if code not in group:
            path = kinds.path(code)
            group[code] = path[0] if path else KIND_NAMES["other"]
        skip = labelled.whose[i] == 2 or labelled.bundled[i] or labelled.secret[i] and group[code] != "Email" or labelled.rank[i] or not labelled.facts
        found.append(None if skip else parts(name, group[code], labelled.facts[i], date_text(labelled, i)))
    beside, held = labelled.beside or [0] * len(found), {}
    for i, back in enumerate(beside):
        if back:                                    # it is called like the file that it belongs to
            found[i] = None
            held.setdefault(i - back, []).append(i)
    order = sorted((i for i, f in enumerate(found) if f), key=lambda i: (labelled.day[i], labelled.names[i], i))
    first = {s: i for i, s in enumerate(labelled.sets) if s and not labelled.rank[i]}
    out = {}
    for system, _, _ in SYSTEMS:
        given, used, counts = [None] * len(found), set(), {}
        for i in order:
            name = labelled.names[i]
            ext = extension(name) and name[-len(extension(name)):]
            stem = put_together(system, found[i])
            new = ended(stem, ext)
            taken = lambda new: any(x.casefold() in used for x in (new, *(called(name, new, labelled.names[j]) for j in held.get(i, ()))))  # noqa: B023, E731
            if taken(new) and system == "short" and found[i][0]:
                stem = "%s, %s" % (stem, found[i][0])
                new = ended(stem, ext)
            key = new.casefold()
            while taken(new):
                counts[key] = counts.get(key, 1) + 1
                new = ended(stem, ext, " (%d)" % counts[key])
            used.update(x.casefold() for x in (new, *(called(name, new, labelled.names[j]) for j in held.get(i, ()))))
            given[i] = new
        for i, s in enumerate(labelled.sets):      # copies of one file bear its name
            if s and labelled.rank[i] and not labelled.bundled[i]:
                given[i] = given[first[s]]
        for lead, some in held.items():
            for i in some:
                given[i] = given[lead] and called(labelled.names[lead], given[lead], labelled.names[i])
        out[system] = given
    return out
