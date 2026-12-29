"""What a file says about itself: the details stored in it, and the start of its text. Read by code, on this computer.

A zip, a mail archive or another file that holds files stays one file. It is looked into only as far as it takes to say what it is:
which names it lists, or whose mail it is, from when and about what. No file inside a zip or a tar is opened, only the list of their names.

Only the standard library is used, so some files stay closed books: scans, pictures, and PDFs with unusual lettering. Those
come back without text, and a stronger reader can take them later. At most READ bytes of any file are read.
"""
import base64
import datetime
import email
import email.policy
import html
import os
import re
import struct
import tarfile
import unicodedata
import zipfile
import zlib
from collections import Counter

from . import clock, older
from .naming import KIND_OF
from .read import check_file, open_quietly

READ = 3 * 1024 * 1024
IN_UTC = re.compile(r"(?:D:)?(\d{4})-?(\d\d)-?(\d\d)T?(\d\d):?(\d\d):?(\d\d)(?:\.\d+)?(?:Z(?:00'?00'?)?|[+-]00'?00'?)")
START = 512 * 1024      # how much of a file without an index is looked at
TEXT = 1500             # characters of text that are kept
EXACT = ("doi", "isbn", "place", "made")        # details that open no account, though they have many digits
PLAIN = set("txt md csv tsv tex log srt vtt json jsonl yaml yml ini cfg conf toml ics vcf qif ofx gpx kml geojson".split())
TAGGED = {"html", "htm", "xhtml", "xml", "mht", "mhtml", "svg", "opml", "plist"}
OPEN_XML = {"docx": "word/document.xml", "docm": "word/document.xml", "dotx": "word/document.xml", "odt": "content.xml", "ods": "content.xml", "odp": "content.xml"}
DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>()]+[^\s\"<>().,;]")
ISBN = re.compile(r"\bISBN(?:-1[03])?:?\s*((?:97[89][- ]?)?(?:\d[- ]?){9}[\dXx])\b")
# These are zips inside, but one document to a person. No other zip has a file in it opened, whatever its ending says.
DOCUMENTS = set(OPEN_XML) | set("xlsx xlsm xltx pptx pptm potx ppsx epub vsdx vsdm pages numbers key dotm ott odg".split())
INSIDE = ("title", "author", "made", "publisher", "identifier")          # what older versions took from a file inside a zip
TAR = {"tar", "tgz", "gz", "bz2", "tbz", "xz", "txz"}
MAIL_ARCHIVES = {"pst", "ost", "mbox", "mbx", "dbx", "olm"}
KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY")
# Numbers that could open an account: long runs of digits, also in groups, and secrets after their usual label.
LONG_NUMBER = re.compile(r"(?<![\d.])(?:\d[ \u2013-]?){8,}\d(?![\d.]*\d)")
STATE_NUMBER = re.compile(r"\b(?:\d{3}-\d{2}-\d{4}|\d{1,3}\.\d{3}\.\d{3}-[\dkK]{1,2}|[A-Z]{2} ?\d\d ?\d\d ?\d\d ?[A-D])\b")        # as in the USA, Brazil and Chile, Britain
IBAN = re.compile(r"\b[A-Z]{2}\d\d(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
# A shorter number is one of these only if its label says so.
NUMBERED = re.compile(
    r"(?i)\b((?:account|acct|a/c|konto(?:nummer|nr)?|cuenta|compte|conta|routing|sort code|(?:credit|debit|bank)?[ -]?card|karte(?:nnummer)?|tarjeta|passport|reisepass|pasaporte|passeport|"
    r"licen[cs]e|ssn|social security|national insurance|tax ?id|tin|ein|medicare|medicaid|member(?:ship)?|subscriber|policy|mrn|medical record|patient|identity|id)"
    r"(?:\s*(?:card|number|numbers|num|no|nr|nummer|id|code|ending|in|is|#|n[\u00ba\u00b0]|[.:=-]))*\s*)(?=\S*\d)([A-Z0-9*][A-Z0-9*/.-]*(?: [\d*][A-Z0-9*/.-]*)*)")
NO_ACCOUNT = re.compile(r"(?:19|20)\d\d(?:[-/.](?:19|20)?\d\d)*\.?|\d\d?[-/.]\d\d?[-/.](?:19|20)?\d\d\.?|[\d.]*\.\d\d")        # a year, a date or an amount
LABELLED = re.compile(r"(?i)\b(password|passwd|passcode|pin|pwd|contrase\u00f1a|senha|passwort|mot de passe|secret|api[ _-]?key|token)(\s*(?:is|:|=)\s*)(\S+)")
# What lets somebody into a call, a meeting or a door. These are often short, and may look like a year.
_ACCESS = (r"(?:(?:access|dial[ -]?in|call[ -]?in|conference|participants?|attendees?|host|leader|moderator|chair(?:person)?|meeting|webinar|bridge|guest|security|entry|door|gate|alarm|"
           r"verification|confirmation|activation|unlock|lock(?:box)?|voice ?mail|webex|zoom|teams)(?:[ -]*(?:access|call|meeting|pass|conference|security|entry))*[ \t-]*(?:codes?|i\.?d\.?s?|numbers?|no\.|nr\.?|num\.?|keys?|pin|#)"
           r"|pass[ -]?codes?|pin(?:[ -]*(?:codes?|numbers?|no\.))?|code d['\u2019 ]?acc[e\u00e8]s|c[o\u00f3]digo de acc?es[os]o?|codice di accesso|zugangscode|zugriffscode|einwahlcode|konferenz(?:code|nummer|-?id)|toegangscode|meet[ -]?me[ -]*(?:lines?|bridge|room|codes?|numbers?|no\.|pin|#))")
_CODE = r"[*#]?(?=[A-Za-z-]{0,8}\d)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*(?:[ .]\d{2,}(?![\d/:]))*(?:[ ]?[#*]{1,2})?"
ACCESS = re.compile(r"(?i)(?<![a-z])(?<!docket )(%s(?:\s*\((?:[^()\d]{1,30})\))?(?:(?:\s+[a-z']+){0,6}?\s+(?:is|are|was|will be)|\s+(?:ist|est|es|lautet))?[\s:=#\u2013.|-]*)(%s(?:(?:,| and| or|,? ?&) [*#]?\d{4,}#?(?![\d/-]))*)" % (_ACCESS, _CODE))
ACCESS_AFTER = re.compile(r"(?i)(?<![\w.,/$-])(%s)((?:\s*[(,]?\s*(?:(?:is|as|was)\s+)?(?:the|your|our|a)|\s*\()\s+?%s|\s*\(%s\))" % (_CODE, _ACCESS, _ACCESS))
KEYED_IN = re.compile(r"(?<![\w.,/$-])(?<!# )\d[\d -]{2,}\d( ?)#(?!\w)")            # 4711#, as one types it into a telephone
_TYPED = re.compile(r"(?i)\b(?:call|dial|phone|telephone|tel|press|enter|key in|type|code|pin|door|gate|alarm|bridge|conference|meeting)\b")
_SETS = re.compile(r"[=:({\[,<>+*/%]\s*$")             # before a number in a program, where # starts a remark
BARE_CODE = re.compile(r"(?i)((?<!zip )(?<!area )(?<!postal )(?<!country )\b(?:code|i\.?d\.?)\b(?:\s+is)?[\s:=#-]*)(\d{4,}|\d{3}[ -]\d{3,})(?![\d/])")
A_CALL = re.compile(r"(?i)\bdial(?:[ -]?in|ing)?\b|call[ -]?in\b|conference (?:call|line|bridge)|teleconference|telecon\b|toll[ -]?free|webinar|webex")
MEET = re.compile(r"(?i)((?:meet\.google\.com|teams\.live\.com/meet|zoom\.us/[a-z]+|webex\.com/(?:meet|join))/)(?!\[hidden)[^\s>\"')\]]+")
A_DATE = re.compile(r"^(?:19|20)\d\d[ -]?[01]\d[ -]?[0-3]\d$")


class Limited:
    """A file opened for reading that gives at most READ bytes, however it is asked."""

    def __init__(self, path, size):
        check_file(path, size)
        self.file, self.size, self.left = os.fdopen(open_quietly(path), "rb", buffering=0), size, READ

    def read(self, count=-1):
        if count is None or count < 0:
            count = self.size
        found = []
        while count > 0:
            if self.left <= 0:
                raise ValueError("Too much would have to be read")
            part = self.file.read(min(count, self.left, 1 << 20))
            if not part:
                break
            found.append(part)
            count, self.left = count - len(part), self.left - len(part)
        return b"".join(found)

    def seek(self, *where):
        return self.file.seek(*where)

    def tell(self):
        return self.file.tell()

    def seekable(self):
        return True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.file.close()


def _typed(m):
    """A number before # is a code for the telephone, unless a program or a list of settings gives it to something, or a gap before # and no word about calls speak against it."""
    line = m.string[m.string.rfind("\n", 0, m.start()) + 1:m.start()]
    if _SETS.search(line) and not _TYPED.search(line) or m[1] and not _TYPED.search(m.string, max(0, m.start() - 100), m.end() + 100):
        return m[0]
    return "[hidden]"


def _hide_access(text):
    """Take out codes for calls, meetings and doors, near the words that announce them."""
    text = MEET.sub(lambda m: m[1] + "[hidden]", text)
    long_enough = lambda code: sum(c.isdigit() for c in code) >= 3  # noqa: E731       "meeting no. 12" lets nobody in
    text = ACCESS.sub(lambda m: m[1] + "[hidden]" if long_enough(m[2]) else m[0], text)
    text = ACCESS_AFTER.sub(lambda m: "[hidden]" + m[2] if long_enough(m[1]) else m[0], text)
    text = KEYED_IN.sub(_typed, text)
    if not A_CALL.search(text):
        return text
    return BARE_CODE.sub(lambda m: m[1] + "[hidden]" if A_CALL.search(text, max(0, m.start() - 200), m.end() + 200) else m[0], text)


def hide(text):
    """Take out what could open an account. This catches the usual forms, not every one."""
    text = _hide_access(text)
    text = LABELLED.sub(lambda m: m[1] + m[2] + "[hidden]", text)
    text = STATE_NUMBER.sub("[number]", text)
    text = IBAN.sub(lambda m: "[number]" if sum(c.isdigit() for c in m[0]) > 7 else m[0], text)
    text = NUMBERED.sub(lambda m: m[1] + "[number]" if sum(c.isdigit() for c in m[2]) > (3 if " " in m[1].strip() or m[1].strip()[-1] in ".:=#" else 4) and not NO_ACCOUNT.fullmatch(m[2]) else m[0], text)
    return LONG_NUMBER.sub(lambda m: m[0] if A_DATE.match(m[0].strip()) else "[number]", text)


# Text of one byte a letter that was taken for two bytes a letter looks Chinese. Both halves of each sign are then plain letters.
_TWO_IN_ONE = re.compile("[%s]{12,}" % "".join("\\u%02x09\\u%02x0a\\u%02x0d\\u%02x20-\\u%02x7e" % ((b,) * 5) for b in (9, 10, 13, *range(0x20, 0x7F))))


def mended(text):
    """Put right text that was read with the wrong alphabet, where that can be told for sure."""
    def apart(m):
        said = m[0].encode("utf-16-le").decode("latin-1")
        return said if sum(c.isalpha() or c.isspace() for c in said) > 0.8 * len(said) else m[0]
    text = _TWO_IN_ONE.sub(apart, text)
    if re.search("\u00c3[\u0080-\u00bf\u0192\u2030\u0160]|\u00e2\u20ac", text):       # Agn\u00e8s as Agn\u00c3\u00a8s
        try:
            text = text.encode("cp1252").decode("utf-8")
        except UnicodeError:
            pass
    return text


def odd(mark):
    """A detail that is no text: signs that print nothing, or more signs than letters."""
    text = [c for c in mark if not c.isspace()]
    return "\ufffd" in mark or any(unicodedata.category(c) in ("Cc", "Co", "Cn", "Cs") for c in text) or len(text) > 3 and sum(not c.isalnum() and c > "~" for c in text) > 0.3 * len(text) or garbled(mark)


def garbled(text, spelled=False):
    """Does it look like text and say nothing? `spelled` also asks for vowels, for a PDF whose letters stand under other codes."""
    seen = [c for c in text if c > " "]
    if len(seen) < 20:
        return False
    if sum(c < " " and c not in "\t\r\n\f\v\x07" or "\x7f" <= c < "\xa0" for c in text) > 0.02 * len(text):       # a program's own bytes
        return True
    if sum(c > "\x7f" and unicodedata.category(c)[0] == "S" or c in "\u00a1\u00a6\u00a7\u00ac\u00b6\u00b8\u00bf" for c in seen) > 0.12 * len(seen):
        return True
    if sum(c == "\ufffd" or c > "\u00a0" and unicodedata.category(c) in ("Co", "Cn", "Cs") for c in seen) > 0.05 * len(seen):
        return True
    letters = [c for c in seen if c.isalpha()]
    scripts = Counter(unicodedata.name(c, "?").split()[0] for c in letters if c > "\u00ff")
    if sum(n > 1 and n > 0.005 * len(letters) for n in scripts.values()) > 5:       # nobody writes in so many alphabets at once
        return True
    chinese = scripts["CJK"]
    if chinese > 20 and sum("\u3400" <= c < "\u4dc0" for c in letters) > 0.05 * chinese:       # signs that hardly any text uses
        return True
    plain = [c for c in letters if c < "\u0250"]
    return spelled and len(plain) > 100 and sum(unicodedata.normalize("NFD", c)[0] in "aeiouyAEIOUY" for c in plain) < 0.18 * len(plain)


def tidy(text):
    text = "".join(c if c.isprintable() or c == "\n" else " " for c in text.replace("\r", "\n"))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t]+", " ", text)).strip()


def decoded(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        return data.decode("utf-8", "ignore") if error.start > len(data) - 4 else data.decode("cp1252", "replace")


def without_tags(text):
    text = re.sub(r"(?s)<!\[CDATA\[(.*?)\]\]>", lambda m: html.escape(m[1]), text)
    text = re.sub(r"(?s)<!--.*?-->", " ", text)
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    text = re.sub(r"(?i)</(w:p|a:p|text:p|text:h|p|div|li|tr|h\d|si|title)>|<br\s*/?>|<w:br/>", "\n", text)
    text = re.sub(r"(?i)<w:tab/>|</(td|th|w:tc)>", " ", text)
    return html.unescape(re.sub(r"(?s)<[^>]*>", "", text))


def of_xml(text):
    """Some programs write all they have to say inside the tags, as in <song name="...">."""
    text = re.sub(r"(?s)<(xsd?:schema|resheader)\b.*?</\1>|<!--.*?-->", " ", text)       # how the file is built, not what it says
    said = re.sub(r"\S{80,}", " ", without_tags(re.sub(r"(</[^<>]+>)", r"\1\n", text)))
    if len(said.strip()) < 300:
        inside = (html.unescape(v) for v in re.findall(r"""(?s)<[^!?][^<>]*""", text) for v in re.findall(r"""\s[\w:.-]+\s*=\s*["']([^"']{3,300})["']""", v))
        said += "\n" + "\n".join(v for v in dict.fromkeys(inside) if re.search(r"[^\W\d_]{3}", v) and not re.match(r"(?i)(https?|urn):", v))
    return said


# ---------------------------------------------------------------- one kind of file at a time
def of_zip(file, ext):
    marks = {}
    with zipfile.ZipFile(file) as z:
        names = z.namelist()
        if ext not in DOCUMENTS:
            return held(names), listed(names)

        def part(name, most=START):
            if name not in names:
                return ""
            with z.open(name) as inside:
                return inside.read(most).decode("utf-8", "replace")

        about = part("docProps/core.xml") or part("meta.xml")
        if ext == "epub":
            about = next((part(n) for n in names if n.endswith(".opf")), "")
        for mark, tag in (("title", "dc:title"), ("author", "dc:creator"), ("author", "meta:initial-creator"), ("made", "dcterms:created"),
                          ("made", "meta:creation-date"), ("publisher", "dc:publisher"), ("identifier", "dc:identifier")):
            found = re.search(r"<%s\b[^>]*>([^<]+)<" % tag, about)
            if found and mark not in marks:
                marks[mark] = html.unescape(found[1])
        if ext in OPEN_XML:
            return marks, without_tags(part(OPEN_XML[ext]))
        if ext in ("xlsx", "xlsm"):
            sheets = re.findall(r'<sheet\b[^>]*\bname="([^"]+)"', part("xl/workbook.xml"))
            first = "" if "xl/sharedStrings.xml" in names else next((part(n) for n in sorted(names) if n.startswith("xl/worksheets/sheet")), "")
            return dict(marks, sheets=", ".join(sheets[:12])), without_tags(part("xl/sharedStrings.xml") or re.sub(r"</t>|</v>", " ", first))
        if ext in ("pptx", "ppsx"):
            slides = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[0]))
            return dict(marks, slides=len(slides)), "\n".join(without_tags(part(n)) for n in slides[:4])
        if ext == "epub":
            return marks, ""
        if ext == "vsdx":
            pages = sorted(n for n in names if re.fullmatch(r"visio/pages/page\d+\.xml", n))
            return marks, "\n".join(html.unescape(re.sub(r"<[^>]+>", "", t)).strip() for n in pages[:4] for t in re.findall(r"(?s)<Text\b[^>]*>(.*?)</Text>", part(n)))
        if ext in ("pages", "numbers", "key"):
            text = without_tags(" ".join(re.findall(r"(?s)<sf:p\b.*?</sf:p>", part(next((n for n in ("index.xml", "index.apxl") if n in names), "")))))
            if not text and "QuickLook/Preview.pdf" in names:
                with z.open("QuickLook/Preview.pdf") as inside:
                    text = Pdf(inside.read(START)).pages()
            for n in [n for n in names if re.fullmatch(r"Index/(?:Document|Slide(?:-\d+)?|Tables/DataList(?:-\d+)?)\.iwa", n)][:4] if not text else []:
                with z.open(n) as inside:
                    text += older.iwork(inside.read(START)) + "\n"
            return marks, text
        return marks, ""


def spread(things, most):
    """At most so many of a list, from its start to its end, because the start of a list seldom stands for all of it."""
    return things if len(things) <= most else [things[i * len(things) // most] for i in range(most)]


def held(names):
    """What a file that holds files holds: how many, and which endings are most common."""
    names = [n for n in names if not n.endswith("/")]
    ends = Counter(n.rpartition(".")[2].lower() for n in names if "." in n.rpartition("/")[2])
    return {"holds": len(names), "endings": ", ".join("%s %d" % e for e in ends.most_common(5))}


def listed(names):
    return "\n".join(spread([n for n in names if not n.endswith("/") and "__MACOSX" not in n], 40))


def of_tar(file):
    """The names in a tar file, as far as they come within what may be read."""
    names, whole = [], False
    try:
        with tarfile.open(fileobj=file, mode="r|*") as t:
            for part in t:
                names.append(part.name + "/" * part.isdir())
            whole = True
    except (ValueError, tarfile.TarError, EOFError, OSError):
        if not names:
            return {}, ""
    marks = held(names)
    return dict(marks, holds=marks["holds"] if whole else "%d or more" % marks["holds"]), listed(names)


# Outlook's usual way to write a block, turned back: [MS-PST] 5.1, the last third of mpbbCrypt. It is no secret and needs no password.
_OUTLOOK = bytes.fromhex(
    "47f1b4e60b6a7248854e9eebe2f89453e0bba002e85a09abdbe3bac67cc310dd39059630f53760828cc9134a6b1df3fb8f2697ca911701c4322d6e3195ffd923"
    "d1005e79dc443b1a28c5615720903d83b943be67d2464276c06d5b7eb20f16293ca903540dda5ddff6b7c762cd8d06d3695c86d614f7a56675acb1e94521700c"
    "879f74a4224c6fbf1f56aa2eb3783350b0a392bccf191ca763cb1e4d3e4b1b9b4fe7f0eead3ab55904ea40552551e57a893868527bfc27aed7bdfa07f4cc8e5f"
    "ef359c842b15d5773449b6120a7f7188fd9d18417d93d8582ccefe24afdeb836c8a180a69998a82f0e816573e4c2a28ad4e111d0088b2af2ed9a643fc16cf9ec")
_ADDRESS = re.compile(rb"[A-Za-z0-9._%+-]{2,40}@[A-Za-z0-9-]{2,40}(?:\.[A-Za-z0-9-]{2,24}){1,3}")
_SENT = re.compile(rb"(?i)\bDate: ?(?:[a-z]{3}, )?\d{1,2} [a-z]{3} ((?:19|20)\d\d) \d\d:")
_ABOUT = re.compile(rb"(?i)\bSubject: ?([^\r\n\x00]{3,90})")


def of_mail_archive(file):
    """Whose mail an archive holds, from which years and about what. Twelve pieces of it are looked at, however large it is."""
    head = file.read(516)
    outlook = head[:4] == b"!BDN"
    way = head[513 if int.from_bytes(head[10:12], "little") >= 23 else 461] if outlook and len(head) > 513 else 0
    marks = {"program": "Outlook"} if outlook else {}
    if way not in (0, 1):
        return dict(marks, locked="yes"), ""
    length, count, people, years, subjects = 128 * 1024, 12, Counter(), [], []
    starts = range(0, file.size, length) if file.size <= count * length else [i * (file.size - length) // (count - 1) for i in range(count)]
    for start in starts:
        file.seek(start)
        data = file.read(length)
        if way:
            data = data.translate(_OUTLOOK)
        data = data.replace(b"\x00", b"")      # letters of two bytes become letters of one
        people.update(a.lower().decode("ascii") for a in _ADDRESS.findall(data))
        years += [int(y) for y in _SENT.findall(data)]
        subjects += [decoded(x).strip() for x in _ABOUT.findall(data)]
    if people:
        marks["most common addresses"] = ", ".join(a for a, _ in people.most_common(4))
    if years:
        years.sort()
        marks["mail from"] = "%d to %d" % (years[len(years) // 50], years[-1 - len(years) // 50])      # without a few odd clocks
    different = list(dict.fromkeys(re.sub(r"(?i)^((re|fwd?|aw|sv): ?)+", "", x) for x in subjects))
    return marks, "Some subjects:\n" + "\n".join(spread(different, 15)) if different else ""


_ESCAPE = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"\n": b""}
_REF = rb"(\d+)\s+\d+\s+R"


def _pdf_bytes(raw):
    raw = re.sub(rb"\\([0-7]{1,3})", lambda m: b"\\" + bytes([int(m[1], 8) & 255]) if int(m[1], 8) & 255 in b"\\nrtbf" else bytes([int(m[1], 8) & 255]), raw)
    return re.sub(rb"\\(.)", lambda m: _ESCAPE.get(m[1], m[1]), raw, flags=re.S)


def _pdf_string(raw):
    raw = _pdf_bytes(raw)
    return raw.decode("utf-16", "replace") if raw[:2] == b"\xfe\xff" else raw.decode("cp1252", "replace")


class Pdf:
    """Just enough of a PDF to read the first pages: its numbered parts, the pages, and the tables that turn a font's codes into letters."""

    def __init__(self, data):
        self.parts, self.streams, self.tables, self.wides = {}, {}, {}, {}
        for m in re.finditer(rb"(?<!\d)(\d+)\s+\d+\s+obj\b", data):
            head = data[m.end():m.end() + 20000]
            at, end = re.search(rb"\bstream\r?\n", head), re.search(rb"\bendobj\b", head)
            if at and (not end or at.start() < end.start()):
                self.streams[int(m[1])] = m.end() + at.end()
                self.parts[int(m[1])] = head[:at.start()]
            else:
                self.parts[int(m[1])] = head[:end.start()] if end else head
        self.data = data
        for number in [n for n, part in self.parts.items() if b"/ObjStm" in part][:40]:      # parts packed inside another
            held, first = self.stream(number), re.search(rb"/First\s+(\d+)", self.parts[number])
            if held and first:
                first = int(first[1])
                index = [int(n) for n in re.findall(rb"\d+", held[:first])]
                places = list(zip(index[::2], index[1::2])) + [(None, len(held) - first)]
                for (n, start), (_, stop) in zip(places, places[1:]):
                    self.parts.setdefault(n, held[first + start:first + stop])

    def stream(self, number):
        if number not in self.streams:
            return b""
        raw, about = self.data[self.streams[number]:][:START], self.parts[number]
        try:
            if b"ASCII85Decode" in about:
                raw = base64.a85decode(b"<~" + raw.partition(b"~>")[0].strip() + b"~>", adobe=True)
            if b"FlateDecode" in about:
                return zlib.decompressobj().decompress(raw, 400000)
            return raw.partition(b"endstream")[0] if b"/Filter" not in about else b""
        except (zlib.error, ValueError):
            return b""

    def held(self, part, key):
        """What stands under a key: the dictionary itself, or the one it points to."""
        m = re.search(rb"/" + key + rb"\s*(?:" + _REF + rb"|<<)", part)
        if not m:
            return b""
        if m[1]:
            return self.parts.get(int(m[1]), b"")
        deep, at = 1, m.end()
        for t in re.finditer(rb"<<|>>", part[at:]):
            deep += 1 if t[0] == b"<<" else -1
            if not deep:
                return part[at:at + t.start()]
        return part[at:]

    def letters(self, font):
        """(bytes per code, {code: text}) from the font's own table, or None when it has none."""
        if font not in self.tables:
            found = re.search(rb"/ToUnicode\s+" + _REF, self.parts.get(font, b""))
            table, text = {}, self.stream(int(found[1])) if found else b""
            wide = re.search(rb"begincodespacerange\s*<([0-9A-Fa-f]+)>", text)
            say = lambda h: bytes.fromhex(h.decode()).decode("utf-16-be", "replace")  # noqa: E731
            for block in re.findall(rb"(?s)beginbfchar(.*?)endbfchar", text):
                for code, to in re.findall(rb"<([0-9A-Fa-f]+)>\s*<((?:[0-9A-Fa-f]{4})+)>", block):
                    table[int(code, 16)] = say(to)
            for block in re.findall(rb"(?s)beginbfrange(.*?)endbfrange", text):
                for low, high, to, several in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(?:<([0-9A-Fa-f]{4})>|\[(.*?)\])", block):
                    low, high = int(low, 16), int(high, 16)
                    if several:
                        table.update((low + i, say(h)) for i, h in enumerate(re.findall(rb"<((?:[0-9A-Fa-f]{4})+)>", several)))
                    else:
                        table.update((c, chr(int(to, 16) + c - low)) for c in range(low, min(high, low + 65535) + 1) if int(to, 16) + c - low < 0x110000)
            if not table:
                table = self._own_letters(font)
            self.tables[font] = (len(wide[1]) // 2 if wide else 1, table) if table else None
        return self.tables[font]

    def _own_letters(self, font):
        """The letters of a font that names them one by one, or that a Mac wrote."""
        part = self.parts.get(font, b"")
        at = re.search(rb"/Encoding\s+" + _REF, part)
        part = self.parts.get(int(at[1]), b"") if at else part
        mac, table = b"/MacRomanEncoding" in part, {}
        if b"/Differences" not in part and not mac:
            return table
        table = {c: bytes([c]).decode("mac_roman" if mac else "cp1252", "replace") for c in range(32, 256)}
        code = 0
        for t in re.findall(rb"\d+|/[^\s/\[\]<>]+", self._list(part, b"Differences")):
            if t[:1] == b"/":
                table[code] = older.glyph(t[1:].decode("latin-1")) or "\ufffd"
                code += 1
            else:
                code = int(t)
        return table

    def widths(self, font):
        """How wide a font draws a piece of its codes, for a letter height of 1. Without a table in the file it is estimated."""
        if font not in self.wides:
            part, table, wide, usual = self.parts.get(font, b""), {}, 1, 0.5
            under = re.search(rb"/DescendantFonts\s*(?:\[\s*" + _REF + rb"|" + _REF + rb")", part)
            if under:
                below = self.parts.get(int(under[1] or under[2]), b"")
                again = re.match(rb"\s*\[\s*" + _REF, below)
                below, wide, usual = self.parts.get(int(again[1]), b"") if again else below, 2, 1.0
                given = re.search(rb"/DW\s+([\d.]+)", below)
                usual = float(given[1]) / 1000 if given else usual
                for m in re.finditer(rb"(\d+)\s*(?:\[([^\]]*)\]|(\d+)\s+([\d.]+))", self._list(below, b"W")):
                    if m[2] is not None:
                        table.update({int(m[1]) + k: float(w) / 1000 for k, w in enumerate(re.findall(rb"[\d.]+", m[2]))})
                    else:
                        table.update({k: float(m[4]) / 1000 for k in range(int(m[1]), min(int(m[3]), int(m[1]) + 9999) + 1)})
            else:
                first = re.search(rb"/FirstChar\s+(\d+)", part)
                table = {int(first[1] if first else 0) + k: float(w) / 1000 for k, w in enumerate(re.findall(rb"[\d.]+", self._list(part, b"Widths")))}
            thin = 0.87 if re.search(rb"/BaseFont\s*/\S*(?:Times|Roman|Garamond)", part) else 1.0
            self.wides[font] = (lambda raw, text: sum(table.get(int.from_bytes(raw[i:i + wide], "big"), usual) for i in range(0, len(raw), wide))) if table else (
                lambda raw, text: _wide(text) * thin)
        return self.wides[font]

    def _list(self, part, key):
        """A list under a key: here, or in the part it points to."""
        m = re.search(rb"/" + key + rb"\s*(?:(\[)|" + _REF + rb")", part)
        if not m:
            return b""
        found = part[m.start(1):] if m[1] else self.parts.get(int(m[2]), b"")
        deep = 0
        for t in re.finditer(rb"[\[\]]", found):
            deep += 1 if t[0] == b"[" else -1
            if not deep:
                return found[found.index(b"[") + 1:t.start()]
        return found

    def pages(self, most=3):
        """The text of the first pages."""
        order, kids = [], [n for n, part in self.parts.items() if re.search(rb"/Type\s*/Pages\b", part) and b"/Parent" not in part]
        seen = set()
        while kids and len(order) < most:
            n = kids.pop(0)
            if n in seen:            # a broken file may name a group as a part of itself
                continue
            seen.add(n)
            part = self.parts.get(n, b"")
            under = re.search(rb"(?s)/Kids\s*\[(.*?)\]", part)
            if under:
                kids = [int(k) for k in re.findall(_REF, under[1])] + kids
            elif part:
                order.append(n)
        return "\n".join(self.page(self.parts[n]) for n in order[:most])

    def page(self, part):
        above, deep = part, 0
        while b"/Resources" not in above and deep < 5:      # a page may leave its fonts to the group above it
            up = re.search(rb"/Parent\s+" + _REF, above)
            above, deep = self.parts.get(int(up[1]), b"") if up else b"", deep + 1
        fonts = {name: int(n) for name, n in re.findall(rb"/([^\s/<>\[\]]+)\s+" + _REF, self.held(self.held(above, b"Resources"), b"Font"))}
        where = re.search(rb"(?s)/Contents\s*(\[.*?\]|" + _REF + rb")", part)
        drawn = b"\n".join(self.stream(int(n)) for n in re.findall(_REF, where[1])) if where else b""
        return shown(drawn, lambda name: (self.letters(fonts[name]), self.widths(fonts[name])) if name in fonts else (None, None))


_DRAWN = re.compile(rb"\((?:[^()\\]|\\.|\((?:[^()\\]|\\.)*\))*\)|<[0-9A-Fa-f\s]+>|/[^\s/<>\[\]()]+|[\[\]]|[-+]?(?:\d+\.?\d*|\.\d+)|T\*|[A-Za-z]+\*?|['\"]", re.S)
_NARROW, _WIDE = set("iljtfrI.,:;'|!()[]- "), set("mwMW@%")


def _wide(text):
    """About how wide a text is, for a letter height of 1. The font's own table is not read."""
    return sum(0.3 if c in _NARROW else 0.85 if c in _WIDE else 0.68 if c.isupper() else 0.52 for c in text)


def _times(m, n):
    """One placing on the page after another: two matrices of six numbers, multiplied."""
    a, b, c, d, e, f = m
    p, q, r, s, t, u = n
    return a * p + b * r, a * q + b * s, c * p + d * r, c * q + d * s, e * p + f * r + t, e * q + f * s + u


def shown(drawn, letters, most=20000):
    """
    The text that a page's drawing commands show. Many programs place every word or letter by itself, so what counts is where it lands:
    a new line is a new height on the page, and a space is a gap that the letters before it don't fill.
    """
    out, held, page, kept = [], [], (1, 0, 0, 1, 0, 0), []
    line = place = (1, 0, 0, 1, 0, 0)
    size, lead, table, widths, listed, end = 1.0, 0.0, None, None, False, None      # `end`: where the last text stopped, and its height there

    def show(raw):
        nonlocal place, end
        if table:
            wide, to = table
            text = "".join(to.get(int.from_bytes(raw[i:i + wide], "big"), "") for i in range(0, len(raw), wide))
        else:
            text = raw.decode("cp1252", "replace")
        if not text:
            return
        at = _times(place, page)
        high = abs(size) * (at[2] ** 2 + at[3] ** 2) ** 0.5 or 1.0
        long = (at[0] ** 2 + at[1] ** 2) ** 0.5 or 1.0
        right, up = at[0] / long, at[1] / long                 # a page may be written sideways, so x runs along the line
        x, y = at[4] * right + at[5] * up, at[5] * right - at[4] * up
        if end is None or abs(y - end[1]) > 0.5 * max(high, end[2]) or x < end[0] - 2 * high:
            out.append("\n")
        elif x - end[0] > (0.08 if len(text) > 1 and end[3] > 1 else 0.17) * high and not text[0].isspace() and out and not out[-1][-1:].isspace():
            out.append(" ")
        out.append(text)
        far = (widths(raw, text) if widths else _wide(text)) * abs(size)
        place = _times((1, 0, 0, 1, far, 0), place)
        at = _times(place, page)
        end = (at[4] * right + at[5] * up, y, high, len(text))

    number = lambda k: [float(x) for x in held[-k:]] if len(held) >= k and all(isinstance(x, float) for x in held[-k:]) else None  # noqa: E731
    length = 0
    for m in _DRAWN.finditer(drawn):
        t = m[0]
        if t[:1] == b"(":
            held.append(_pdf_bytes(t[1:-1]))
        elif t[:1] == b"<":
            digits = re.sub(rb"\s", b"", t[1:-1])
            held.append(bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode()))
        elif t[:1] == b"/":
            held.append(t[1:].decode("latin-1"))
        elif t in b"[]":
            listed = t == b"["
            if listed:
                held = []
        elif t[:1] in b"0123456789+-.":
            held.append(float(t))
        elif not listed:
            if t == b"Tf" and len(held) >= 2 and isinstance(held[-2], str) and isinstance(held[-1], float):
                (table, widths), size = letters(held[-2].encode("latin-1")), held[-1] or 1.0
            elif t == b"BT":
                line = place = (1, 0, 0, 1, 0, 0)
            elif t in (b"Td", b"TD") and number(2):
                x, y = number(2)
                lead = -y if t == b"TD" else lead
                line = place = _times((1, 0, 0, 1, x, y), line)
            elif t == b"Tm" and number(6):
                line = place = tuple(number(6))
            elif t == b"TL" and number(1):
                lead = held[-1]
            elif t == b"cm" and number(6):
                page = _times(tuple(number(6)), page)
            elif t == b"q":
                kept.append(page)
            elif t == b"Q" and kept:
                page = kept.pop()
            if t in (b"T*", b"'", b'"'):
                line = place = _times((1, 0, 0, 1, 0, -(lead or abs(size))), line)
            if t in (b"Tj", b"TJ", b"'", b'"'):
                for x in held:
                    if isinstance(x, bytes):
                        show(x)
                        length += len(x)
                    elif t == b"TJ" and isinstance(x, float):       # thousandths of the letter height, to the left
                        place = _times((1, 0, 0, 1, -x / 1000 * abs(size), 0), place)
                if length > most:
                    break
            held = []
    return "".join(out)


def of_pdf(file):
    data = file.read(START)
    if file.size > START:
        file.seek(max(START, file.size - 512 * 1024))
        data += b"\n" + file.read(512 * 1024)
    if re.search(rb"/Encrypt\s+\d+\s+\d+\s+R", data):
        return {"locked": "yes"}, ""
    book, marks = Pdf(data), {}
    info = re.search(rb"/Info\s+" + _REF, data)
    for part in [book.parts.get(int(info[1]), b"")] if info else [p for p in book.parts.values() if b"/CreationDate" in p]:
        for mark, tag in (("title", b"Title"), ("author", b"Author"), ("made", b"CreationDate")):
            found = re.search(rb"/" + tag + rb"\s*(?:\(((?:[^()\\]|\\.)*)\)|<([0-9A-Fa-f]+)>)", part, re.S)
            said = "" if not found else _pdf_string(found[1]) if found[1] is not None else bytes.fromhex((found[2] + b"0" * (len(found[2]) % 2)).decode()).decode("utf-16", "replace")
            if said.strip() and mark not in marks:
                marks[mark] = said
    text = book.pages()
    return marks, text if _reads_like_text(text) else ""


def _reads_like_text(text):
    seen = [c for c in text if not c.isspace()]
    return len(seen) > 20 and sum(c.isalnum() or c in ".,;:-'()" for c in seen) > 0.85 * len(seen) and len(text.split()) > 4


def _slides(data):
    """The texts of an old PowerPoint file. Each stands behind a small head that gives its kind and length."""
    out = []
    for m in re.finditer(rb"[\x00-\xf0]\x00([\xa0\xa8])\x0f(..)\x00\x00", data, re.S):
        raw = data[m.end():m.end() + int.from_bytes(m[2], "little")]
        text = raw.decode("utf-16-le" if m[1] == b"\xa0" else "cp1252", "replace").replace("\x0b", "\n")
        if text.strip() and sum(c.isprintable() or c in "\r\n\t" for c in text) > 0.95 * len(text) and "Click to edit" not in text:
            out.append(text)
    return "\n".join(dict.fromkeys(out))


def of_old_office(file, ext=""):
    """Word, Excel and PowerPoint before 2007. The text lies between other things, so this looks for runs that read like text."""
    marks, runs = {}, []
    try:
        inside = older.Compound(file)
        marks = older.summary(inside.stream("\x05SummaryInformation", 1 << 16))
        if "EncryptedPackage" in inside.names:        # a newer Office file behind a password lies in an older shell
            return {"locked": "yes"}, ""
        book = inside.stream("Workbook", 1 << 21) or inside.stream("Book", 1 << 21)
        if book:
            sheets, cells = older.excel(book)
            if sheets or cells:
                return dict(marks, sheets=", ".join(sheets[:12])), "\n".join(cells)
        text = _slides(inside.stream("PowerPoint Document", 1 << 21)) or older.word(inside.stream("WordDocument", 1 << 19), lambda name: inside.stream(name, 1 << 20))
        if text.strip():
            return marks, text
        if "VisioDocument" in inside.names:         # its text is packed in a way that is not read here
            ext = "vsd"
        data = b"".join(inside.stream(name, START) for name in ("Workbook", "Book", "WordDocument", "PowerPoint Document", "PP40", "VisioDocument", "Contents", "CONTENTS"))
    except (ValueError, struct.error):
        data = b""
    if ext in ("vsd", "vst", "vss"):
        if not marks:
            raise ValueError("An older Visio file: its text can't be read here")
        return marks, ""
    if not data:
        file.seek(0)          # broken, or older still
        data = file.read(START)
        if ext in ("ppt", "pps", "pot"):       # its pictures often come first
            data += file.read(1 << 21)
        slides = _slides(data)
        if slides:
            return marks, slides
    for m in re.finditer(rb"(?:[\x20-\x7e\xa0-\xff\t\r\n]\x00){12,}|[\x20-\x7e\x91-\x97\xa0-\xff\t\r\n]{24,}", data):
        run = m[0].decode("utf-16-le", "replace") if m[0][1:2] == b"\x00" else m[0].decode("cp1252", "replace")
        if _reads_like_text(run) and not re.search(r"Microsoft|Normal\.dot|Times New Roman|<\?x|xmlns|rdf:|schemas\.", run):
            runs.append(run)
    return marks, "\n".join(runs)


_NOT_TEXT = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "themedata", "listtable", "listoverridetable", "generator", "header", "footer"}


def of_rtf(file):
    text, out, hidden, deep, skip = file.read(START).decode("cp1252", "replace"), [], None, 0, 0
    for m in re.finditer(r"\\'([0-9a-fA-F]{2})|\\u(-?\d+) ?|\\([a-z]+)(-?\d+)? ?|\\(.)|([{}])|([^\\{}]+)", text, re.S):
        code, wide, word, _, sign, brace, plain = m.groups()
        if brace:
            deep += 1 if brace == "{" else -1
            if hidden is not None and deep < hidden:
                hidden = None
        elif hidden is not None:
            continue
        elif sign == "*" or word in _NOT_TEXT:
            hidden = deep
        elif word in ("par", "line", "tab", "cell", "row"):
            out.append("\n" if word != "tab" else " ")
        elif wide:
            out.append(chr(int(wide) % 65536))
            skip = 1       # an older spelling of the same letter follows
        elif code or plain or sign:
            said = bytes([int(code, 16)]).decode("cp1252", "replace") if code else plain.replace("\r", "").replace("\n", "") if plain else sign if sign in "\\{}" else ""
            out.append(said[skip:])
            skip = 0 if said else skip
    return {}, "".join(out)


def of_mail(file, ext):
    data = file.read(START)
    if ext == "emlx":
        data = data.partition(b"\n")[2]
    m = email.message_from_bytes(data, policy=email.policy.default)
    marks = {k: str(m[h]) for k, h in (("from", "From"), ("to", "To"), ("subject", "Subject"), ("made", "Date")) if m[h]}
    held = [p.get_filename() for p in m.walk() if p.get_filename()]
    if held:
        marks["attached"] = ", ".join(held[:8])
    body = m.get_body(("plain", "html"))
    text = body.get_content() if body else ""
    return marks, without_tags(text) if body and body.get_content_subtype() == "html" else text


USED = {1, 2, 3, 4, 0x010E, 0x010F, 0x0110, 0x0132, 0x013B, 0x8769, 0x8825, 0x9003, 0xA431}      # the details that are used below


SCANNER = re.compile(r"scan|frontier|noritsu|perfection|plustek|pakon|coolscan|officejet|laserjet|\bpsc\b|\bSP-\d|\bLS-\d|\bEZ Controller", re.I)      # they write their names where cameras do
_EXIF = re.compile(rb"Exif\x00\x00(?=II\*\x00|MM\x00\*)")          # HEIC has the word before that too, in its list of parts


def _camera_details(file):
    """(main table, table of the shot, how to read a further table) of a picture, or None. The details stand near the start in most formats, also in HEIC when its order is usual."""
    data = file.read(256 * 1024)
    found = _EXIF.search(data)
    at = found.end() if found else 0
    if data[at:at + 4] not in (b"II*\x00", b"MM\x00*"):
        return None
    data = data[at:]
    end = "<" if data[:2] == b"II" else ">"

    def part(where, length):
        """From the start that was read, or from further on: a tif may keep its details behind the picture."""
        if where + length <= len(data):
            return data[where:where + length]
        file.seek(at + where)
        return file.read(length)

    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}

    def table(where):
        found, count = {}, part(where, 2)
        entries = part(where + 2, 12 * min(struct.unpack(end + "H", count)[0], 200)) if len(count) == 2 else b""
        for i in range(len(entries) // 12):
            tag, kind, count, value = struct.unpack_from(end + "HHII", entries, 12 * i)
            length = sizes.get(kind, 1) * count
            if tag not in USED:
                continue
            raw = entries[12 * i + 8:12 * i + 8 + length] if length <= 4 else part(value, min(length, 400))
            if kind == 2:
                found[tag] = raw.split(b"\x00")[0].decode("utf-8", "replace").strip()
            elif kind == 5:
                pairs = struct.unpack(end + "%dI" % (len(raw) // 8 * 2), raw[:len(raw) // 8 * 8])
                found[tag] = [a / b if b else 0 for a, b in zip(pairs[::2], pairs[1::2])]
            elif kind in (3, 4) and len(raw) >= sizes[kind]:
                found[tag] = struct.unpack_from(end + ("H" if kind == 3 else "I"), raw)[0]
        return found

    main = table(struct.unpack_from(end + "I", data, 4)[0])
    return main, table(main[0x8769]) if isinstance(main.get(0x8769), int) else {}, table


def moment_taken(file):
    """(when the picture was taken, the maker of the camera, its model) as they stand in the picture, or empty texts. The other date there, 0x0132, tells when a program last changed it."""
    main, more, _ = _camera_details(file) or ({}, {}, None)
    return str(more.get(0x9003) or ""), str(main.get(0x010F) or ""), str(main.get(0x0110) or "")


def of_picture(file):
    """What a camera wrote into a picture."""
    details = _camera_details(file)
    if not details:
        return {}, ""
    main, more, table = details
    maker, model = (str(main.get(tag) or "").strip() for tag in (0x010F, 0x0110))
    if maker and model.lower().startswith(maker.split()[0].lower()):       # "Canon", "Canon EOS 5D"
        maker = ""
    marks = {"camera": " ".join(x for x in (maker, model) if x), "caption": main.get(0x010E), "author": main.get(0x013B),
             "made": more.get(0x9003), "camera number": more.get(0xA431)}
    place = table(main[0x8825]) if isinstance(main.get(0x8825), int) else {}
    if len(place.get(2) or ()) == 3 and len(place.get(4) or ()) == 3:
        north, east = (sum(v / 60 ** i for i, v in enumerate(place[t])) * (-1 if place.get(t - 1) in ("S", "W") else 1) for t in (2, 4))
        marks["place"] = "%.3f, %.3f" % (north, east)
    return marks, ""


def of_music(file):
    data, marks = file.read(START), {}
    if data[:3] == b"ID3" and data[3] in (3, 4):
        at = 10
        while at + 10 < len(data) and re.match(rb"[A-Z0-9]{4}", data[at:at + 4]):
            tag, size = data[at:at + 4], data[at + 4:at + 8]
            size = int.from_bytes(size, "big") if data[3] == 3 else sum(b << s for b, s in zip(size, (21, 14, 7, 0)))
            mark = {b"TIT2": "title", b"TPE1": "author", b"TALB": "album", b"TDRC": "made", b"TYER": "made"}.get(tag)
            raw = data[at + 10:at + 10 + min(size, 400)]
            if mark and raw:
                marks[mark] = raw[1:].decode({0: "cp1252", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}.get(raw[0], "cp1252"), "replace").strip("\x00")
            at += 10 + size
    return marks, ""


def of_unknown(file):
    """A file whose ending says nothing, such as a program in a rare language: its start, if it is plain text."""
    data = file.read(4096)
    if b"\x00" in data or len(data) < 20:
        return ""
    text = decoded(data)
    return text if sum(c.isprintable() or c in "\r\n\t" for c in text) > 0.97 * len(text) and "\ufffd" not in text else ""


def look_inside(path, size, ext, here=None):
    """(marks, text): the details stored in the file and the start of its text. `here` is the clock that days are told by. Raises OSError or ValueError when it can't be read."""
    with Limited(path, size) as file:
        try:
            head = file.read(8)
            file.seek(0)
            if head[:4] == b"PK\x03\x04":
                marks, text = of_zip(file, ext)
            elif head[:4] == b"%PDF":
                marks, text = of_pdf(file)
            elif head[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
                marks, text = of_old_office(file, ext)
            elif head[:4] == older.WORDPERFECT:
                marks, text = {}, older.wordperfect(file.read(START))
            elif head[:5] == b"{\\rtf":
                marks, text = of_rtf(file)
            elif ext in MAIL_ARCHIVES or head[:4] == b"!BDN":
                marks, text = of_mail_archive(file)
            elif ext in TAR:
                marks, text = of_tar(file)
            elif ext in ("eml", "emlx"):
                marks, text = of_mail(file, ext)
            elif head[:3] in (b"\xff\xd8\xff", b"II*", b"MM\x00") or head[4:8] == b"ftyp" and ext in ("heic", "heif", "avif", "cr3"):
                marks, text = of_picture(file)
            elif head[:1] == b"\xff" and head[1:2] >= b"\xe2" and head[1:2] != b"\xfe" and (KIND_OF.get(ext) == "audio" or not ext):
                marks, text = {}, ""              # sound without a word about itself
            elif head[:3] == b"ID3":
                marks, text = of_music(file)
            elif ext not in TAGGED and head.lstrip(b"\xef\xbb\xbf")[:5] == b"<?xml":
                marks, text = {}, of_xml(decoded(file.read(START)))
            elif ext in PLAIN or ext in TAGGED or not ext:
                data = file.read(START)
                if data.count(b"\x00") > len(data) // 3 and data[:2] not in (b"\xff\xfe", b"\xfe\xff"):
                    return {}, ""
                marks, text = {}, of_xml(decoded(data)) if ext == "xml" else without_tags(decoded(data)) if ext in TAGGED else decoded(data)
            else:
                marks, text = {}, "" if KIND_OF.get(ext) in ("photo", "video", "audio") else of_unknown(file)
        except (zipfile.BadZipFile, zlib.error, struct.error, LookupError, AttributeError, TypeError, RuntimeError, NotImplementedError, EOFError) as error:
            raise ValueError("Its contents could not be made out (%s)" % type(error).__name__)
    text = mended(text)
    lost = [k for k, v in marks.items() if isinstance(v, str) and odd(mended(v))]
    marks = {k: mended(v) if isinstance(v, str) else v for k, v in marks.items() if k not in lost}
    if lost and not marks and not text.strip():
        raise ValueError("Its text came out garbled")
    if garbled(text[:TEXT * 6], spelled=head[:4] == b"%PDF"):
        text = ""
        if not marks:
            raise ValueError("Its text came out garbled")
        marks["text"] = "could not be made out"
    if KEY.search(text):
        raise ValueError("It holds a private key, so nothing of it was kept")
    for mark, pattern in (("doi", DOI), ("isbn", ISBN)):
        found = pattern.search(text)
        if found:
            marks[mark] = found[found.lastindex or 0]
    made = IN_UTC.fullmatch(str(marks.get("made") or ""))
    if made:            # Office and PDF programs write UTC, a camera its own time
        try:
            day = (here or clock.of_zone()).day(datetime.datetime(*map(int, made.groups()), tzinfo=datetime.timezone.utc).timestamp())
        except ValueError:
            day = None
        marks["made"] = day.isoformat() if day else ""
    marks = {k: v if isinstance(v, int) or k in EXACT else hide(tidy(str(v)))[:200] for k, v in marks.items() if v not in (None, "")}
    return marks, hide(tidy(text[:TEXT * 6]))[:TEXT]
