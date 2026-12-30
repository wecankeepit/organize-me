"""
Tries every short path of facets and scores the map each one makes, so that the gallery can start
from the paths that divide these files best. Claude then picks, orders and names them.
"""

import math
from collections import Counter
from itertools import permutations


def _levels(labelled):
    """The levels a path may use: each facet at its first level."""
    return [(f.id, 1) for f in labelled.facets if f.id not in ("whose", "where", "role", "work", "kept", "times")]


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


def score_path(cube, at):
    """
    How well a path divides the files, from 0 to 1, with the parts of that figure: the share of
    files every level could sort, the share in the largest top group, and the top and end groups.
    """
    files = sum(cube.values())
    if not files:
        return {"score": 0.0, "sorted": 0.0, "largest": 1.0, "top": 0, "ends": 0}
    top, ends, done = Counter(), Counter(), 0
    for key, n in cube.items():
        values = tuple(key[i] for i in at)
        top[values[0]] += n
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
    return kept
