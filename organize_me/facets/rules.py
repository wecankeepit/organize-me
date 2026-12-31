"""
The facets file: what Claude writes after reading the survey, and how each file gets its labels.

A facet is a question about a file ("Who is it about?") and the values that can answer it. Each
value says how to recognize its files by their names, folders, kinds and dates. This program then
labels every file by those rules, so millions of files cost no more thinking than a few hundred
folders, and the same rules always give the same labels. docs/facets.md describes the format.
"""

import json
import re
import unicodedata

from .words import KIND_NAMES, day_number, has_no_spaces, plain, words, readings

BUILT_IN = ("when", "kind", "where", "whose", "day", "times", "pace", "speed", "fit", "format")
FROM_CONTENTS = {"project", "person", "place", "event", "type", "role", "work", "kept"}      # a map may name these before anything has been read, or versions were found
SIZES = ("size", "files", "keep")
_ID = re.compile(r"[a-z][a-z0-9-]*$")
_VALUE_KEYS = {"name", "words", "folders", "names", "kinds", "from", "to", "not", "note"}


class FacetsError(ValueError):
    """The facets file has mistakes. The message lists all of them, for Claude to correct."""


def _day(text, end):
    m = re.fullmatch(r"(\d{4})(?:-(\d\d))?(?:-(\d\d))?", str(text))
    if not m:
        return None
    y, mo, d = int(m[1]), int(m[2] or 0), int(m[3] or 0)
    if d:
        return day_number(y, mo, d)
    if not end:
        return day_number(y, mo or 1, 1)
    y, mo = (y + 1, 1) if mo in (0, 12) else (y, mo + 1)
    first_after = day_number(y, mo, 1)
    return None if first_after is None else first_after - 1


class Rule:
    __slots__ = ("facet", "code", "order", "kinds", "start", "end", "avoid")


class Facet:
    """One facet: `names` and `parents` hold its tree of values, where value 0 is "not sorted"."""

    def __init__(self, id, name, asks=""):
        self.id, self.name, self.asks = id, name, asks
        self.names, self.parents = [""], [0]
        self._code = {(): 0}

    def code(self, path):
        """The code of a value such as ("Family", "Maya"), added with the values above it if new."""
        path = tuple(path)
        found = self._code.get(path)
        if found is None:
            parent = self.code(path[:-1])
            found = self._code[path] = len(self.names)
            self.names.append(path[-1])
            self.parents.append(parent)
        return found

    def path(self, code):
        out = []
        while code:
            out.append(self.names[code])
            code = self.parents[code]
        return tuple(reversed(out))


class Facets:
    """A facets file, checked and ready to label files."""

    def __init__(self, raw):
        self.problems = []
        self.facets, self.maps, self.rules = [], [], []
        self._avoids = False
        self._phrases, self._prefixes, self._inside = {}, {}, []
        self._folders, self._globs, self._patterns, self._bare = {}, [], [], []
        self._read(raw)
        if self.problems:
            raise FacetsError("The facets file needs these corrections:\n- " + "\n- ".join(self.problems))

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            try:
                raw = json.load(f)
            except json.JSONDecodeError as e:
                raise FacetsError(f"{path} is not valid JSON: {e}") from None
        return cls(raw)

    # ---------- reading ----------

    def _read(self, raw):
        bad = self.problems.append
        if not isinstance(raw, dict) or not isinstance(raw.get("facets"), list):
            bad('the file must be an object with a list called "facets"')
            return
        seen = set(BUILT_IN)
        for f in raw["facets"]:
            id = f.get("id") if isinstance(f, dict) else None
            if not isinstance(id, str) or not _ID.match(id):
                bad(f"facet {id!r}: the id must be lower-case letters, digits and dashes")
                continue
            if id in seen:
                bad(f"facet {id}: the id is used twice, or is one of the built-in ones ({', '.join(BUILT_IN)})")
                continue
            seen.add(id)
            if not f.get("name") or not isinstance(f.get("values"), list) or not f["values"]:
                bad(f"facet {id}: it needs a name and a list of values")
                continue
            facet = Facet(id, str(f["name"]), str(f.get("asks", "")))
            self.facets.append(facet)
            for v in f["values"]:
                self._read_value(facet, len(self.facets) - 1, v)
        for m in raw.get("maps", []):
            self._read_map(m, seen)

    def _read_value(self, facet, index, v):
        name = v.get("name") if isinstance(v, dict) else None
        at = f"facet {facet.id}, value {name!r}"
        bad = lambda text: self.problems.append(f"{at}: {text}")
        path = [p.strip() for p in name.split("/")] if isinstance(name, str) else []
        if not path or not all(path):
            bad('the name must be text such as "Maya" or "Family/Maya"')
            return
        for key in sorted(set(v) - _VALUE_KEYS):
            bad(f"{key!r} is not something a value can say; use {', '.join(sorted(_VALUE_KEYS))}")
        lists = {}
        for key in ("words", "folders", "names", "kinds", "not"):
            got = v.get(key, [])
            if not isinstance(got, list) or not all(isinstance(x, str) and x.strip() for x in got):
                bad(f"{key} must be a list of texts")
                got = []
            lists[key] = got

        rule = Rule()
        rule.facet, rule.code, rule.order = index, facet.code(path), len(self.rules)
        for k in lists["kinds"]:
            if k not in KIND_NAMES:
                bad(f"there is no kind {k!r}; the kinds are {', '.join(KIND_NAMES)}")
        rule.kinds = frozenset(lists["kinds"]) or None
        rule.start = rule.end = None
        if "from" in v:
            rule.start = _day(v["from"], False)
            if rule.start is None:
                bad(f"from {v['from']!r} must look like 2009, 2009-07 or 2009-07-14")
        if "to" in v:
            rule.end = _day(v["to"], True)
            if rule.end is None:
                bad(f"to {v['to']!r} must look like 2009, 2009-07 or 2009-07-14")
        rule.avoid = tuple(_exception(x) for x in lists["not"])
        self.rules.append(rule)
        self._avoids = self._avoids or bool(rule.avoid)
        # A value that says nothing about its files is only a heading for the values inside it.
        if not (lists["words"] or lists["folders"] or lists["names"]) and (rule.kinds or rule.start is not None or rule.end is not None):
            self._bare.append(rule)
        for text in lists["words"]:
            prefix = text.rstrip().endswith("*")
            if has_no_spaces(text):
                self._inside.append((plain(text.rstrip("* ")), rule))
                continue
            tokens = tuple(words(text))
            if not tokens:
                bad(f"the word {text!r} has no letters or digits")
            elif prefix:
                self._prefixes.setdefault(len(tokens), []).append((tokens, rule))
            else:
                self._phrases.setdefault(tokens[0], []).append((tokens, rule))
        for text in lists["folders"]:
            parts = tuple(p for p in text.replace("\\", "/").split("/") if p and p != ".")
            if not parts:
                bad(f"the folder {text!r} is empty")
            elif "*" in text:
                self._globs.append((tuple(None if p == "**" else re.compile(".*".join(map(re.escape, plain(p).split("*"))) + r"\Z", re.S) for p in parts), rule))
            else:
                self._folders.setdefault(tuple(map(plain, parts)), []).append(rule)
        for text in lists["names"]:
            try:
                self._patterns.append((re.compile(unicodedata.normalize("NFC", text), re.I), rule))
            except re.error as e:
                bad(f"the pattern {text!r} does not work: {e}")

    def _read_map(self, m, ids):
        name = m.get("name") if isinstance(m, dict) else None
        if not name or not isinstance(m.get("path"), list) or not m["path"]:
            self.problems.append(f"map {name!r}: it needs a name and a path, such as [\"person\", \"when:1\"]")
            return
        path = []
        for step in m["path"]:
            id, _, depth = str(step).partition(":")
            if id not in ids and id not in FROM_CONTENTS:
                self.problems.append(f"map {name!r}: there is no facet {id!r}")
            elif depth and not (depth.isdigit() and int(depth) > 0):
                self.problems.append(f"map {name!r}: {step!r} should be like {id}:2")
            elif any(p[0] == id for p in path):
                self.problems.append(f"map {name!r}: {id!r} is in the path twice")
            else:
                path.append((id, int(depth or 1)))
        size = m.get("size", "size")
        if size not in SIZES:
            self.problems.append(f"map {name!r}: size must be one of {', '.join(SIZES)}")
        only = m.get("only")
        if only is not None and only not in [p[0] for p in path]:
            self.problems.append(f"map {name!r}: only must be one of the facets in its path")
            only = None
        inside = m.get("inside")
        if inside is not None and (not isinstance(inside, str) or not inside.strip()):
            self.problems.append(f"map {name!r}: inside must be a folder, such as \"Old laptop/Documents/Scans\"")
            inside = None
        self.maps.append({**({"inside": inside, "loose": bool(m.get("loose"))} if inside else {}), "name": str(name), "motto": str(m.get("motto") or ""), "says": str(m.get("says") or ""), "path": path, "size": size, **({"only": only} if only else {})})

    # ---------- labelling ----------

    def _found_in(self, name, depth, out):
        """Adds what a folder's or file's own name matches. The first item sorts the strongest last."""
        for tokens in readings(name):
            n = len(tokens)
            for i, token in enumerate(tokens):
                for phrase, rule in self._phrases.get(token, ()):
                    k = len(phrase)
                    if k == 1 or tuple(tokens[i : i + k]) == phrase:
                        out.append(((depth, 0, k, -rule.order), rule))
            for k, entries in self._prefixes.items():
                for i in range(n - k + 1):
                    for phrase, rule in entries:
                        if tokens[i + k - 1].startswith(phrase[-1]) and tuple(tokens[i : i + k - 1]) == phrase[:-1]:
                            out.append(((depth, 0, k, -rule.order), rule))
        if self._inside:
            text = plain(name)
            for part, rule in self._inside:
                if part in text:
                    out.append(((depth, 0, 1, -rule.order), rule))
        if self._patterns and not name.isascii():
            name = unicodedata.normalize("NFC", name)
        for pattern, rule in self._patterns:
            if pattern.search(name):
                out.append(((depth, 1, 1, -rule.order), rule))

    def meaning(self, value, index):
        """The code that facet number `index` gives to a value found in a file's contents, such as "Isle of Skye", or 0."""
        found = []
        self._found_in(value, 0, found)
        return next((r.code for _, r in _strongest(found, ()) if r.facet == index), 0)

    def folder(self, parts, above):
        """
        What a folder says about everything in it. `above` is this function's answer for the folder
        that holds it; for the top folder, pass None.
        """
        if not parts:
            return (), frozenset()
        depth = len(parts)
        found = []
        self._found_in(parts[-1], depth, found)
        low = tuple(map(plain, parts))
        for rule in self._folders.get(low, ()):
            found.append(((depth, 2, 1, -rule.order), rule))
        for glob, rule in self._globs:
            if _glob_matches(glob, low):
                found.append(((depth, 2, 1, -rule.order), rule))
        kept, seen = above if above else ((), frozenset())
        return _strongest(found, kept), seen | _spoken(parts[-1]) if self._avoids else seen

    def file(self, name, kind, day, folder):
        """
        The file's code for each facet, from its name, kind, day and its folder's answer. With them comes
        a number whose bit f is set when facet f was answered by kind or date alone, the last resort,
        and one whose bit f is set when a `not` kept a value of facet f away.
        """
        found = []
        self._found_in(name, 1 << 20, found)
        inherited, seen = folder
        matches = _strongest(found, inherited) if found else inherited
        out = [0] * len(self.facets)
        left = len(out)
        spoken = None
        weak = refused = 0
        for bare, source in enumerate((matches, ((None, r) for r in self._bare))):
            for _, rule in source:
                if out[rule.facet]:
                    continue
                if rule.kinds and kind not in rule.kinds:
                    continue
                if rule.start is not None and (day is None or day < rule.start):
                    continue
                if rule.end is not None and (day is None or day > rule.end):
                    continue
                if rule.avoid:
                    if spoken is None:
                        spoken = seen | _spoken(name)
                    if any(_says(spoken, tokens, last) for tokens, last in rule.avoid):
                        refused |= 1 << rule.facet
                        continue
                out[rule.facet] = rule.code
                weak |= bare << rule.facet
                left -= 1
                if not left:
                    return out, weak, refused
        return out, weak, refused


def _spoken(name):
    """Every word of a name and, in scripts without spaces between words, the whole name."""
    found = {t for tokens in readings(name) for t in tokens}
    return frozenset(found | {plain(name)} if has_no_spaces(name) else found)


def _exception(text):
    """A `not` text as whole words, and a test for its last part when that is a beginning or has no spaces."""
    if has_no_spaces(text):
        part = plain(text.rstrip("* "))
        return (), lambda word: part in word
    tokens = words(text)
    if tokens and text.rstrip().endswith("*"):
        return tuple(tokens[:-1]), lambda word: word.startswith(tokens[-1])
    return tuple(tokens), None


def _says(spoken, tokens, last):
    return all(t in spoken for t in tokens) and (any(map(last, spoken)) if last else bool(tokens))


def _strongest(found, inherited):
    """The matches, strongest first: the closest to the file, then folder rules, then longer phrases."""
    if not found:
        return inherited
    best = {}
    for rank, rule in (*found, *inherited):
        if rule.order not in best or rank > best[rule.order][0]:
            best[rule.order] = (rank, rule)
    return tuple(sorted(best.values(), key=lambda x: x[0], reverse=True))


def _glob_matches(glob, parts):
    """Whether a folder rule with wildcards names exactly this folder. "**" stands for any folders."""
    if not glob:
        return not parts
    if glob[0] is None:
        return any(_glob_matches(glob[1:], parts[i:]) for i in range(len(parts) + 1))
    return bool(parts) and bool(glob[0].match(parts[0])) and _glob_matches(glob[1:], parts[1:])
