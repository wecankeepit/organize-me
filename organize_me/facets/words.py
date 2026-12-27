"""Turns names into words, and reads dates out of names. Nothing here opens a file."""

import datetime
import re
import unicodedata

_SPLIT = re.compile(r"[^\W\d_]+|\d+")
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_NO_SPACES = re.compile("[\u3040-\u30ff\u3400-\u9fff\u0e00-\u0e7f]")


def plain(text):
    """Lower case, without accents."""
    if text.isascii():
        return text.lower()
    text = unicodedata.normalize("NFKD", text)
    return unicodedata.normalize("NFC", "".join(c for c in text if not unicodedata.combining(c))).lower()


def words(text):
    """The words of a name: "Maya-recital2012" is ["maya", "recital", "2012"]."""
    return _SPLIT.findall(plain(text))


def readings(text):
    """The words of a name, and again with "MayaRecital" read as two words when that differs."""
    first = words(text)
    second = words(_CAMEL.sub(" ", text))
    return [first] if second == first else [first, second]


def has_no_spaces(text):
    """True for scripts that don't put spaces between words, where a rule must match inside a name."""
    return bool(_NO_SPACES.search(text))


# ---------- kinds ----------

# What the inventory calls each kind, and what a map calls it.
KIND_NAMES = {
    "photo": "Photos", "video": "Videos", "audio": "Sound", "document": "Documents", "sheet": "Spreadsheets",
    "slides": "Presentations", "design": "Design", "ebook": "Books", "email": "Email", "contacts": "Contacts and calendars",
    "code": "Code", "web": "Web pages", "data": "Data", "archive": "Archives", "disk-image": "Disk images",
    "installer": "Installers", "program": "Program parts", "font": "Fonts", "other": "Other kinds",
}


# ---------- dates ----------

FIRST_YEAR = 1970
_EPOCH = datetime.date(1970, 1, 1).toordinal()
_DAY = re.compile(r"(?<!\d)((?:19[7-9]|20\d)\d)([-_. ]?)(0[1-9]|1[0-2])\2(0[1-9]|[12]\d|3[01])(?!\d{1,5}(?!\d))")
_MONTH = re.compile(r"(?<!\d)((?:19[7-9]|20\d)\d)[-_. ](0[1-9]|1[0-2])(?!\d)")
_YEAR = re.compile(r"(?<!\d)((?:19[7-9]|20\d)\d)(?!\d)")
# A camera's or scanner's running number, such as the 2003 in IMG_2003.JPG, is not a year.
_COUNTER = re.compile(r"(?<![a-z])_?(?:img|imgp|dsc|dscn|dscf|pict?|p|mvi|mov|vid|gopr|gp|scan|scn|cimg|sam|hpim|kif|photo|image|picture|"
                      r"foto|imagen|clip|track|slide|tile|thumb|doc|file|page|no|nr)[-_ #.]*\d{3,}(?!\d)", re.I)
# A backup's date says when it was copied, not when its files were made.
_COPIED = re.compile(r"back ?up|bak(?![a-z])|snapshot|export|takeout|archive|time ?machine|sync|restore|migrat|download", re.I)


def day_number(year, month=1, day=1):
    """Days since 1 January 1970, or None when there is no such day."""
    try:
        return datetime.date(year, month, day).toordinal() - _EPOCH
    except ValueError:
        return None


def date_of(days):
    return datetime.date.fromordinal(days + _EPOCH)


def date_in(text, last_year):
    """The one date a name gives, as (year, month or 0, day or 0), or None. Two different years give none."""
    if not any(c.isdigit() for c in text):
        return None
    found = {(int(m[1]), int(m[3]), int(m[4])) for m in _DAY.finditer(text)}
    found = {d for d in found if d[0] <= last_year and day_number(*d) is not None}
    if not found:
        # "2010-11" is far more often a school or tax year than November, so it gives only the year.
        found = {(int(y), 0 if int(mo) == (int(y) + 1) % 100 else int(mo), 0) for y, mo in _MONTH.findall(text) if int(y) <= last_year}
    if not found:
        found = {(int(y), 0, 0) for y in _YEAR.findall(_COUNTER.sub(" ", text)) if int(y) <= last_year}
    return _shared(found)


def _shared(dates):
    """What several dates agree on: 3 to 9 May 2012 is May 2012. Dates in different years agree on nothing."""
    if len(dates) < 2:
        return next(iter(dates), None)
    if len({y for y, _, _ in dates}) > 1:
        return None
    y = next(iter(dates))[0]
    months = {mo for _, mo, _ in dates}
    return (y, months.pop(), 0) if len(months) == 1 else (y, 0, 0)


def folder_date(name, last_year):
    """A date in a folder's name, unless the folder looks like a backup."""
    return None if _COPIED.search(name) else date_in(name, last_year)


def looks_copied(name):
    """Whether a folder's name says that it holds copies, such as "backup 2015"."""
    return bool(_COPIED.search(name))


def earliest(one, two):
    """The earlier of two dates. In the same year or month, the one that says more wins over one that says less."""
    if one is None or two is None:
        return one or two
    return min(one, two, key=lambda d: (d[0], d[1] or 13, d[2] or 32))


def best_date(named, foldered, modified, last_year):
    """
    When a file was made, as (year, month or 0, day or 0), or None.

    Copying a file often resets its modified date to the day of the copy, so an earlier date in its
    name or its folder's name wins. A file changed before the date in the name keeps the modified date.
    """
    made = None
    if modified is not None:
        d = datetime.datetime.fromtimestamp(modified, datetime.timezone.utc).date() if 0 < modified < 4e9 else None
        # 1980-01-01 and 1970-01-01 are what a clock that was never set gives.
        if d and FIRST_YEAR < d.year <= last_year and (d.year, d.month, d.day) != (1980, 1, 1):
            made = (d.year, d.month, d.day)
    for said in (named, foldered):
        if said is None:
            continue
        if made is None:
            return said
        known = 3 if said[2] else 2 if said[1] else 1
        if said[:known] < made[:known]:
            return said
        return made
    return made
