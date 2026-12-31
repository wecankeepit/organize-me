/**
 * Other ways to arrange the inside of one folder, at any depth, while everything around it stays. depths.py finds the folders that show a sign of trouble; this works
 * out ways for any folder that the person opens. It touches no page, so the tests run it as it is.
 */
const Depths = (() => {
  const E = typeof Engine === "undefined" ? require("./engine.js") : Engine;
  const [CROWDED, MOST_GROUPS, WAYS] = [100, 40, 4];

  /** How a facet divides these files, at each level that does, from the top: {d, at, counts}, as the engine counts levels. */
  function* groups(data, id, rows) {
    const f = data.facet[id];
    const start = f.depth[E.sharedValue(f, rows)];
    for (let d = 1; d < 4 && start + d <= f.max; d++) {
      const at = E.atDepth(f, start + d);
      const counts = new Map();
      for (let i = 0; i < data.n; i++) if (rows[i]) counts.set(at[f.code[i]], (counts.get(at[f.code[i]]) ?? 0) + 1);
      if (counts.size - (counts.has(E.NONE) ? 1 : 0) > 1) yield { d, at, counts };
    }
  }

  /** The first of these that divides them well, with a score from 0 to 1, by the rules of depths.py and suggest.py. Only a subject may go below the first level that divides them. */
  function fair(data, id, rows, less = false, subject = less) {
    for (const got of groups(data, id, rows)) {
      const x = scored(got, less);
      if (x || !subject) return x;
    }
    return null;
  }
  function scored(got, less) {
    const all = [...got.counts.values()].reduce((a, b) => a + b, 0);
    const some = [...got.counts].filter(([v]) => v !== E.NONE).map(([, c]) => c);
    const done = some.reduce((a, b) => a + b, 0);
    if (done < (less ? 0.4 : 0.5) * all || Math.max(...some) > 0.85 * done || some.length > MOST_GROUPS || done < (less ? 3 : 4) * some.length) return null;
    const every = [...got.counts.values()];
    const even = -every.reduce((a, c) => a + (c / all) * Math.log(c / all), 0) / Math.log(every.length);
    const glance = Math.min(1, every.length / 4, 16 / every.length);
    return { ...got, score: (done / all) * (0.35 + 0.65 * even) * (0.5 + 0.5 * glance) };
  }

  /** Whether most of these files are photos or videos, for which a date is as good as a subject. */
  function photos(data, rows) {
    const { kind } = data.facet;
    if (!kind) return false;
    const top = E.atDepth(kind, 1);
    let [all, some] = [0, 0];
    for (let i = 0; i < data.n; i++) if (rows[i]) (all++, (some += ["Photos", "Videos"].includes(kind.names[top[kind.code[i]]])));
    return some > 0.5 * all;
  }

  /** Up to four paths that divide these files well, each beginning with another facet, the best first. `subjects` are facets about this person's files. */
  function ways(data, rows, subjects, but = []) {
    const ids = [...subjects, "role", "when", "kind"].filter((id) => data.facet[id] && !but.includes(id));
    const work = !photos(data, rows); // among papers a subject comes before the dates
    const found = ids.map((id) => ({ id, got: fair(data, id, rows, work && subjects.includes(id), subjects.includes(id)) })).filter((x) => x.got);
    for (const x of found) if (subjects.includes(x.id)) x.got.score += work ? 1 : 0.15;
    found.sort((a, b) => b.got.score - a.got.score);
    return found.slice(0, WAYS).map(({ id, got }) => {
      const path = [{ f: id, d: got.d }];
      if (but.length) return path;
      const [v, most] = [...got.counts].filter(([v]) => v !== E.NONE).sort((a, b) => b[1] - a[1])[0];
      if (most <= CROWDED) return path;
      // One more level only where a group would still be a crowd.
      const inside = new Uint8Array(data.n);
      const { code } = data.facet[id];
      for (let i = 0; i < data.n; i++) inside[i] = rows[i] && got.at[code[i]] === v ? 1 : 0;
      return [...path, ...(ways(data, inside, subjects, [id, "role"])[0] ?? [])];
    });
  }

  /** The folder that a zoom has opened: the steps through today's folders that it begins with. Null when it begins with something else. */
  function opened(zoom) {
    let at = null;
    for (const s of zoom) {
      if (s.f !== "where" || s.not || !s.v) break;
      at = { v: s.v, only: !!s.only, steps: (at?.steps ?? 0) + 1 };
    }
    return at;
  }

  return { ways, fair, opened };
})();
if (typeof module !== "undefined") module.exports = Depths;
