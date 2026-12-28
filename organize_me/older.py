"""The text of formats that need more than one step: Office files before 2007, WordPerfect, and Pages, Numbers and Keynote.

Each function takes an open file or its bytes, reads no more than it must, and returns text or details. What it can't make out is ''."""
import re
import struct
import time
import unicodedata

CFB = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
WORDPERFECT = b"\xffWPC"
SUMMARY = bytes.fromhex("e0859ff2f94f6810ab9108002b27b3d9")
MARKS = {2: "title", 3: "subject", 4: "author", 5: "keywords", 6: "comment", 12: "made"}


class Compound:
    """The files inside an Office file before 2007, which is built like a small disk."""

    def __init__(self, file):
        self.file = file
        file.seek(0)
        head = file.read(512)
        if head[:8] != CFB:
            raise ValueError("Not an Office file")
        self.sector, self.small = 1 << struct.unpack_from("<H", head, 30)[0], 1 << struct.unpack_from("<H", head, 32)[0]
        if self.sector not in (512, 4096) or self.small != 64:
            raise ValueError("Not an Office file")
        first, _, self.least, small_table = struct.unpack_from("<IIII", head, 48)
        self.tables = [n for n in struct.unpack_from("<109I", head, 76) if n < 0xFFFFFFFA]
        more, seen = struct.unpack_from("<I", head, 68)[0], 0
        while more < 0xFFFFFFFA and seen < 50:             # large files keep the rest of the list elsewhere
            block = struct.unpack("<%dI" % (self.sector // 4), self._sector(more))
            self.tables += [n for n in block[:-1] if n < 0xFFFFFFFA]
            more, seen = block[-1], seen + 1
        self.known, self.names = {}, {}
        listing = self._chain(first, 1 << 20)
        for at in range(0, len(listing) - 127, 128):
            entry = listing[at:at + 128]
            length = struct.unpack_from("<H", entry, 64)[0]
            if entry[66] in (2, 5) and 2 <= length <= 64:
                start, size = struct.unpack_from("<II", entry, 116)
                self.names.setdefault("" if entry[66] == 5 else entry[:length - 2].decode("utf-16-le", "replace"), (start, size))
        self.small_table, self.inner = self._chain(small_table, 1 << 18), None

    def _sector(self, n, count=1):
        self.file.seek((n + 1) * self.sector)
        return self.file.read(self.sector * count).ljust(self.sector * count, b"\0")

    def _next(self, n):
        each = self.sector // 4
        if n // each not in self.known:
            if n // each >= len(self.tables):
                return 0xFFFFFFFE
            self.known[n // each] = struct.unpack("<%dI" % each, self._sector(self.tables[n // each]))
        return self.known[n // each][n % each]

    def _chain(self, n, most):
        """Up to `most` bytes from sector n on. Sectors side by side are read in one go."""
        out, left = [], -(-most // self.sector)
        while n < 0xFFFFFFFA and left > 0:
            first, count = n, 1
            n = self._next(n)
            while n == first + count and count < left:
                count, n = count + 1, self._next(n)
            out.append(self._sector(first, count))
            left -= count
        return b"".join(out)

    def stream(self, name, most):
        """The start of one of the files inside, or b''."""
        start, size = self.names.get(name, (0, 0))
        want = min(size, most)
        if not want:
            return b""
        if size >= self.least:
            return self._chain(start, want)[:want]
        if self.inner is None:
            self.inner = self._chain(self.names.get("", (0xFFFFFFFE, 0))[0], 1 << 20)
        out = []
        while start < 0xFFFFFFFA and len(out) * 64 < want:
            out.append(self.inner[start * 64:start * 64 + 64])
            start = struct.unpack_from("<I", self.small_table, start * 4)[0] if start * 4 + 4 <= len(self.small_table) else 0xFFFFFFFE
        return b"".join(out)[:want]


def summary(data):
    """Title, author and so on, as every Office program wrote them."""
    at, marks = data.find(SUMMARY), {}
    if at < 0 or at + 20 > len(data):
        return marks
    base = struct.unpack_from("<I", data, at + 16)[0]
    if base + 8 > len(data):
        return marks
    for i in range(min(struct.unpack_from("<I", data, base + 4)[0], 50)):
        if base + 16 + i * 8 > len(data):
            break
        what, where = struct.unpack_from("<II", data, base + 8 + i * 8)
        where += base
        if what not in MARKS or where + 12 > len(data):
            continue
        kind, length = struct.unpack_from("<II", data, where)
        if kind in (30, 31) and length < 2000:
            raw = data[where + 8:where + 8 + length * (kind - 29)]
            said = raw.decode("utf-16-le" if kind == 31 else "cp1252", "replace").partition("\0")[0].strip()
            if said and not re.match(r"(?:PowerPoint Presentation|Slide 1|Microsoft|No Slide Title)", said):
                marks[MARKS[what]] = said
        elif kind == 64:           # tenths of microseconds since 1601
            seconds = struct.unpack_from("<Q", data, where + 4)[0] / 1e7 - 11644473600
            if 3e8 < seconds < 4e9:
                marks["made"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))
    return marks


def word(document, other=lambda name: b""):
    """
    The text of a Word document of 1997 to 2003, or of Word 6. A list of pieces says where each part of the text lies and whether its
    letters take one byte or two. `other` gives another file inside the document by its name, because Word 97 and later keep the list there.
    """
    if len(document) < 32 or document[:2] not in (b"\xec\xa5", b"\xdc\xa5"):
        return ""
    flags = struct.unpack_from("<H", document, 10)[0]
    if flags & 0x0100:       # locked with a password
        return ""
    text = "".join(_pieces(document, flags, other))
    if not text:
        first, last = struct.unpack_from("<II", document, 24)
        raw = document[first:min(last, len(document))]
        wide = raw[1::2].count(0) > len(raw) // 4 and raw[1::2].count(0) > 2 * raw[::2].count(0)       # Latin letters of two bytes have an empty second one
        text = raw.decode("utf-16-le" if wide else "cp1252", "replace")
    text = re.sub(r"\x13[^\x14\x15]*\x14?|\x15", "", text)       # what a field was made from
    return re.sub(r"[\x00-\x08\x0e-\x1f]", "", text.replace("\r", "\n").replace("\x07", " ").replace("\x0b", "\n").replace("\x0c", "\n"))


def _pieces(document, flags, other, most=20000):
    """The parts of the text in their order, or nothing when the document has no usable list of them."""
    later = struct.unpack_from("<H", document, 2)[0] >= 193
    if len(document) < (0x1AA if later else 0x168) or not later and not flags & 4:
        return
    where, size = struct.unpack_from("<II", document, 0x1A2 if later else 0x160)
    length = struct.unpack_from("<i", document, 0x4C if later else 0x34)[0]       # without footnotes and headers
    held = other("1Table" if flags & 0x0200 else "0Table") if later else document
    listing, at = held[where:where + size], 0
    while listing[at:at + 1] == b"\x01" and at + 3 <= len(listing):       # formats, not places
        at += 3 + struct.unpack_from("<H", listing, at + 1)[0]
    if listing[at:at + 1] != b"\x02" or at + 5 > len(listing):
        return
    count, at = (struct.unpack_from("<I", listing, at + 1)[0] - 4) // 12, at + 5
    if count < 1 or at + 4 + count * 12 > len(listing):
        return
    starts = struct.unpack_from("<%dI" % (count + 1), listing, at)
    for i in range(count):
        letters = min(starts[i + 1], length if length > 0 else starts[i + 1], most) - starts[i]
        if letters <= 0:
            return
        place = struct.unpack_from("<I", listing, at + 4 * (count + 1) + 8 * i + 2)[0]
        if later and not place & 0x40000000:
            yield document[place:place + 2 * letters].decode("utf-16-le", "replace")
        else:
            place = (place & 0x3FFFFFFF) // 2 if later else place
            yield document[place:place + letters].decode("cp1252", "replace")


def excel(book):
    """(names of the sheets, texts of the cells) of an Excel file before 2007. It is a row of records, each with its kind and length."""
    sheets, cells, at = [], [], 0
    while at + 4 <= len(book):
        kind, size = struct.unpack_from("<HH", book, at)
        data = book[at + 4:at + 4 + size]
        at += 4 + size
        if kind == 0x2F:                             # locked with a password
            return [], []
        if kind == 0x85 and size > 8:                # a sheet
            later = data[7] in (0, 1) and len(data) == 8 + data[6] * (1 + data[7])
            sheets.append(data[8:].decode("utf-16-le" if data[7] else "cp1252", "replace") if later else data[7:7 + data[6]].decode("cp1252", "replace"))
        elif kind == 0x204 and size > 8:             # a text in its cell, before Excel 97
            cells.append(data[8:].decode("cp1252", "replace"))
        elif kind == 0xFC and size > 8:              # all texts of the file, which may go on in the records that follow
            parts = [data[8:]]
            while book[at:at + 2] == b"\x3c\x00" and at + 4 <= len(book):
                size = struct.unpack_from("<H", book, at + 2)[0]
                parts.append(book[at + 4:at + 4 + size])
                at += 4 + size
            cells += _strings(parts)
    return sheets, cells


def _strings(parts, most=2000):
    """The texts of an Excel file. One that is cut by the end of a record goes on in the next, behind a new byte that tells how wide its letters are."""
    out, n, at = [], 0, 0
    while n < len(parts) and len(out) < most:
        data = parts[n]
        if at + 3 > len(data):
            n, at = n + 1, 0
            continue
        left, look = struct.unpack_from("<HB", data, at)
        at += 3
        extra = 0
        if look & 8 and at + 2 <= len(data):         # how many changes of the lettering follow the text
            extra, at = extra + 4 * struct.unpack_from("<H", data, at)[0], at + 2
        if look & 4 and at + 4 <= len(data):
            extra, at = extra + struct.unpack_from("<I", data, at)[0], at + 4
        text = ""
        while left:
            each = 1 + (look & 1)
            raw = data[at:at + left * each]
            text += raw.decode("utf-16-le" if each == 2 else "latin-1", "replace")
            left, at = left - len(raw) // each, at + len(raw)
            if left:
                n += 1
                if n >= len(parts) or not parts[n]:
                    return out + [text]
                data, look, at = parts[n], parts[n][0], 1
        out.append(text)
        while n < len(parts) and at + extra > len(parts[n]):
            extra, n, at = extra - (len(parts[n]) - at), n + 1, 0
        at += extra
    return out


def wordperfect(data):
    """
    WordPerfect 5 and later: letters, and between them groups of printer codes. A group begins and ends with the same byte, and the
    longer ones tell their length, so each can be stepped over and checked.
    """
    if data[:4] != WORDPERFECT or len(data) < 17 or data[12:14] != b"\0\0":       # the last says that it is not locked
        return ""
    later, i, out = data[10] >= 2, struct.unpack_from("<I", data, 4)[0], []
    while i < len(data):
        c = data[i]
        if 0x20 <= c < 0x7F:
            out.append(chr(c))
        elif c in ((0x80, 0x81) if later else (0xA0,)):
            out.append(" ")
        elif c in ((0x84,) if later else (0xA9, 0xAA, 0xAB)):
            out.append("-")
        elif c in ((0xCC, 0xC7, 0xCA) if later else (0x0A, 0x0C)):
            out.append("\n")
        elif c in ((0xCF, 0xCD) if later else (0x0D, 0x0B)):
            out.append(" ")            # the end of a line, not of a paragraph
        elif c >= (0xD0 if later else 0xC0):
            long = c < 0xF0 if later else c >= 0xD0
            end = i + 3
            if long and i + 4 <= len(data):
                kind, length = data[i + 1], struct.unpack_from("<H", data, i + 2)[0]
                end = i + length - 1 if later else i + 3 + length
                if later and c == 0xD0:         # the end of a line or a page
                    out.append("\n" if kind >= 4 else " ")
            else:
                end = data.find(bytes([c]), i + 2, i + 13)
            if end <= i or end >= len(data) or data[end] != c:
                i += 1          # not a group after all
                continue
            i = end
        i += 1
    return re.sub(r" {2,}", " ", "".join(out))


def unsnap(data, most=1 << 20):
    """Undo Snappy, the packing that Pages, Numbers and Keynote use since 2013."""
    i = shift = 0
    while data[i] & 0x80:
        i, shift = i + 1, shift + 7
    i, out = i + 1, bytearray()
    while i < len(data) and len(out) < most:
        tag, i = data[i], i + 1
        length = (tag >> 2) + 1
        if tag & 3 == 0:
            if length > 60:
                extra = length - 60
                length, i = int.from_bytes(data[i:i + extra], "little") + 1, i + extra
            out += data[i:i + length]
            i += length
            continue
        if tag & 3 == 1:
            length, back, i = (tag >> 2 & 7) + 4, (tag >> 5) << 8 | data[i], i + 1
        else:
            wide = 2 if tag & 3 == 2 else 4
            back, i = int.from_bytes(data[i:i + wide], "little"), i + wide
        if not 0 < back <= len(out):
            raise ValueError("Broken")
        for _ in range(length):
            out.append(out[-back])
    return bytes(out)


def iwork(data):
    """The texts in one part of a newer Pages, Numbers or Keynote file."""
    i, whole = 0, b""
    while i + 4 <= len(data) and data[i] == 0 and len(whole) < 1 << 20:
        length = int.from_bytes(data[i + 1:i + 4], "little")
        whole += unsnap(data[i + 4:i + 4 + length])
        i += 4 + length
    runs = re.findall(rb"(?:[\x20-\x7e\n\t]|[\xc2-\xf4][\x80-\xbf]+){12,}", whole)
    return "\n".join(t for t in (r.decode("utf-8", "replace") for r in runs) if " " in t.strip() and "\ufffd" not in t)


GLYPHS = {"space": " ", "period": ".", "comma": ",", "hyphen": "-", "colon": ":", "semicolon": ";", "parenleft": "(", "parenright": ")", "quoteright": "\u2019", "quoteleft": "\u2018",
          "quotesingle": "'", "quotedblleft": "\u201c", "quotedblright": "\u201d", "slash": "/", "question": "?", "exclam": "!", "percent": "%", "dollar": "$", "ampersand": "&", "at": "@",
          "endash": "\u2013", "emdash": "\u2014", "bullet": "\u2022", "underscore": "_", "plus": "+", "equal": "=", "numbersign": "#", "asterisk": "*", "bracketleft": "[", "bracketright": "]",
          "fi": "fi", "fl": "fl", "ff": "ff", "ffi": "ffi", "ffl": "ffl", "dotlessi": "\u0131", "germandbls": "\u00df", "ae": "\u00e6", "oe": "\u0153", "oslash": "\u00f8", "ccedilla": "\u00e7",
          "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
ACCENTS = {"acute": "\u0301", "grave": "\u0300", "circumflex": "\u0302", "dieresis": "\u0308", "tilde": "\u0303", "ring": "\u030a", "caron": "\u030c"}


def glyph(name):
    """The letter that a PDF font calls by this name, or None."""
    name = name.partition(".")[0]
    if name in GLYPHS or len(name) == 1:
        return GLYPHS.get(name, name)
    if re.fullmatch(r"uni[0-9A-F]{4}", name):
        return chr(int(name[3:], 16))
    if name[1:] in ACCENTS:
        return unicodedata.normalize("NFC", name[0] + ACCENTS[name[1:]])
    return None
