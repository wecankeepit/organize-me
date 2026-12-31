"""
Tries every short path of facets and scores the map each one makes, so that the gallery can start
from the paths that divide these files best. Claude then picks, orders and names them.
"""

import math
from collections import Counter
from itertools import permutations


def dates(labelled):
    """How deep to go into dates: years, or also months when nearly all files are from two or three years, as those of a new computer are."""
    f, years = labelled.facet("when"), Counter()
    for i, code in enumerate(labelled.codes["when"]):
        if code and labelled.whose[i] != 2 and not labelled.rank[i]:
            years[f.parents[code] or code] += 1
    return 2 if years and sum(n for _, n in years.most_common(3)) >= 0.9 * sum(years.values()) else 1


def _levels(labelled):
    """The levels a path may use: each facet at its first level, and dates as deep as suits them."""
    return [(f.id, dates(labelled) if f.id == "when" else 1) for f in labelled.facets if f.id not in ("whose", "where", "role", "work", "kept", "times", "pace", "speed", "fit", "format")]


def _cube(labelled, levels):
    """Files, copies once, counted by their values at every level, so that each path costs little to try."""
    maps = []
    for id, depth in levels:
        f = labelled.facet(id)
        at = [0] * len(f.names)
        level = [0] * len(f.names)
        for v in range(1, len(f.names)):
            level[v] = level[f.parents[v]] + 1
            at[v] = v if level[v] <= depth else at[f.parents[v]]
        maps.append(at)
    columns = [labelled.codes[id] for id, _ in levels]
    cube = Counter()
    for i, w in enumerate(labelled.whose):
        if w != 2 and not labelled.rank[i]:
            cube[tuple(m[c[i]] for m, c in zip(maps, columns))] += 1
    return cube


def score_path(cube, at, tops=None):
    """
    How well a path divides the files, from 0 to 1, with the parts of that figure: the share of
    files every level could sort, the share in the largest top group, and the top and end groups. `tops` gives the top group of a first value that lies below it.
    """
    files = sum(cube.values())
    if not files:
        return {"score": 0.0, "sorted": 0.0, "largest": 1.0, "top": 0, "ends": 0}
    top, ends, done = Counter(), Counter(), 0
    for key, n in cube.items():
        values = tuple(key[i] for i in at)
        top[tops[values[0]] if tops else values[0]] += n
        ends[values] += n
        if all(values):
            done += n
    even = _evenness(top, files)
    largest = max(top.values()) / files
    # Between 4 and 16 groups at the top is what a person can take in at a glance.
    glance = min(1.0, len(top) / 4, 16 / len(top))
    value = (done / files) * (0.35 + 0.65 * even) * (0.5 + 0.5 * glance)
    return {"score": value, "sorted": done / files, "largest": largest, "top": len(top), "ends": len(ends)}


def _evenness(groups, files):
    if len(groups) < 2:
        return 0.0
    entropy = -sum(n / files * math.log(n / files) for n in groups.values())
    return entropy / math.log(len(groups))


LONGEST = {"name": 34, "motto": 60, "says": 170}


def _words(m):
    better = []
    for part, most in LONGEST.items():
        if not m[part].strip():
            better.append(f"it has no {part}" if part != "says" else "it has no description (says)")
        elif len(m[part]) > most:
            better.append(f"its {'description' if part == 'says' else part} has {len(m[part])} characters; {most} are enough")
    return better


def advice(labelled):
    """[(line on how a map of the facets file divides the files, [what to improve])], for each map that was named there."""
    there, out = {f.id for f in labelled.facets}, []
    for m in labelled.maps:
        path, better = [s for s in m["path"] if s[0] in there], []
        if not path:
            continue
        better += _words(m)
        if m.get("inside"):         # a map for one folder only: depths.py has its figures
            out.append((f"{m['name']}: only inside {m['inside']}", better))
            continue
        cube = _cube(labelled, path)
        if m.get("only"):
            at = [id for id, _ in path].index(m["only"])
            cube = Counter({key: n for key, n in cube.items() if key[at]})
        f = labelled.facet(path[0][0])
        tops = [0] * len(f.names)
        for v in range(1, len(tops)):
            tops[v] = tops[f.parents[v]] or v
        figures = score_path(cube, range(len(path)), tops)
        figures["largest"] = score_path(cube, range(len(path)))["largest"]  # the months of a year are boxes of their own
        files, first = sum(cube.values()), Counter()
        for key, n in cube.items():
            first[bool(key[0])] += n
        name = f.name
        if files and first[False] > 0.5 * files:
            better.append(f"{first[False] / files:.0%} of its files have no {name.lower()}, so one gray box fills it. Add \"only\": \"{path[0][0]}\" to leave them out, or more rules")
        elif figures["largest"] > 0.7:
            better.append(f"one box holds {figures['largest']:.0%} of its files. Put another facet first, or give that value values inside it")
        if figures["top"] > 40:
            better.append(f"it has {figures['top']} boxes at the top, too many to take in. Begin with a facet that has fewer values")
        out.append((f"{m['name']}: {files:,} files, {figures['top']} top boxes, the largest with {figures['largest']:.0%}, {figures['ends']} end boxes", better))
    return out


def suggest(labelled, most=12, longest=3):
    """The best paths, no more than three starting from the same facet."""
    levels = _levels(labelled)
    cube = _cube(labelled, levels)
    found = []
    for size in range(2, min(longest, len(levels)) + 1):
        for at in permutations(range(len(levels)), size):
            found.append((score_path(cube, at), [levels[i] for i in at]))
    found.sort(key=lambda x: (-x[0]["score"], len(x[1]), x[1]))
    kept, starts = [], Counter()
    for figures, path in found:
        if starts[path[0][0]] < 3:
            starts[path[0][0]] += 1
            kept.append({"path": path, **figures})
        if len(kept) == most:
            break
    # A map that is one large box shows nothing, unless there is no other.
    return [k for k in kept if k["largest"] <= 0.85] or kept[:1]
