/**
 * The map engine: groups files by any path of facets, sizes them by a measure, and lays the groups
 * out as nested boxes. It has no imports and never touches the page, so the tests run the same file
 * that build.py puts into the map.
 *
 * A facet is a tree of values. Every file holds one code per facet, the index of its value, and
 * code 0 always means "not sorted". A value's depth is how far it is from the top, so "Family" is
 * at depth 1 and "Family / Maya" at depth 2.
 *
 * The squarified layout and the idea of a facet path with a depth for each facet come from googlong.
 */
const Engine = (() => {
  const NONE = 0;
  const NO_DAY = -2147483648;
  const MEASURES = ["size", "files", "keep"];
  /** Mine, unsure and theirs, as the sorter answered. */
  const KEEP_WEIGHT = [1, 0.5, 0];
  /** From elsewhere, but chosen and kept by the person. */
  const COLLECTED = 3;
  /**
   * The same files, but those that belong together by name, such as a photo and its edits, all have one value in every facet: that of the file that leads, or else the first that any has.
   * An arrangement made of this never parts them. Today's folders stay as they are. `data.beside` says how far before each file its leader is; beside.py.
   */
  function together(data) {
    if (!data.beside?.some((x) => x)) return data;
    if (data.joined) return data.joined;
    const known = new Map();
    const one = (id) => {
      const f = data.facet[id];
      if (id === "where" || !f) return f;
      if (!known.has(id)) {
        const code = f.code.slice();
        for (let i = 0; i < data.n; i++) if (data.beside[i] && !code[i - data.beside[i]]) code[i - data.beside[i]] = code[i];
        for (let i = 0; i < data.n; i++) if (data.beside[i]) code[i] = code[i - data.beside[i]];
        known.set(id, { ...f, code });
      }
      return known.get(id);
    };
    const facet = {};
    for (const id of Object.keys(data.facet)) Object.defineProperty(facet, id, { enumerable: true, get: () => one(id) });
    return (data.joined = Object.create(data, { facet: { value: facet } }));
  }

  /** Above this many cells, a hash map finds the groups instead of a table. */
  const TABLE_CELLS = 1 << 23;

  // ---------- facets ----------

  /** Adds each value's depth, and the depth of the deepest value, to a facet. */
  function prepareFacet(f) {
    const n = f.names.length;
    const depth = new Uint8Array(n);
    let max = 1;
    // A value always comes after the value it sits inside.
    for (let v = 1; v < n; v++) {
      depth[v] = f.parent[v] === NONE ? 1 : depth[f.parent[v]] + 1;
      if (depth[v] > max) max = depth[v];
    }
    f.depth = depth;
    f.max = max;
    f.at = new Map();
    f.byPath = null;
    return f;
  }

  /** For every value of a facet, the value it belongs to at depth d: itself, when it is no deeper. */
  function atDepth(f, d) {
    let map = f.at.get(d);
    if (!map) {
      const n = f.names.length;
      map = new Uint32Array(n);
      for (let v = 1; v < n; v++) map[v] = f.depth[v] <= d ? v : map[f.parent[v]];
      f.at.set(d, map);
    }
    return map;
  }

  /** A value's names from the top: ["Family", "Maya"]. */
  function valuePath(f, v) {
    const out = [];
    for (; v !== NONE; v = f.parent[v]) out.unshift(f.names[v]);
    return out;
  }

  /** The value at a path of names, or -1. An empty path is "not sorted". */
  function findValue(f, path) {
    if (!f.byPath) {
      f.byPath = new Map([["", NONE]]);
      for (let v = 1; v < f.names.length; v++) f.byPath.set(JSON.stringify(valuePath(f, v)), v);
    }
    return f.byPath.get(path.length ? JSON.stringify(path) : "") ?? -1;
  }

  // ---------- which files ----------

  /**
   * A zoom is a list of steps, and a file is inside when it passes them all.
   * {f, v} keeps a value and everything inside it, {f, v, only: true} keeps the value alone, and
   * {f, d, not: [v, …]} keeps what is in none of those values at depth d.
   */
  function rowsInside(data, steps, base) {
    const n = data.n;
    const keep = new Uint8Array(n);
    if (base) keep.set(base);
    else keep.fill(1);
    for (const s of steps) {
      const f = data.facet[s.f];
      const ok = new Uint8Array(f.names.length);
      if (s.not) {
        const map = atDepth(f, s.d);
        const not = new Set(s.not);
        for (let v = 0; v < ok.length; v++) ok[v] = not.has(map[v]) ? 0 : 1;
      } else if (s.only || s.v === NONE) ok[s.v] = 1;
      else {
        ok[s.v] = 1;
        for (let v = s.v + 1; v < ok.length; v++) if (f.parent[v] !== NONE && ok[f.parent[v]]) ok[v] = 1;
      }
      const code = f.code;
      for (let i = 0; i < n; i++) if (!ok[code[i]]) keep[i] = 0;
    }
    return keep;
  }

  /**
   * Of the kept files, one from each set of copies: the kept one with the best rank. Copies that a path
   * puts in different boxes, such as two people's, stay one in each, so that no box misses a file.
   */
  function copiesOnce(data, keep, path = []) {
    const boxes = levelsOf(data, path, keep).filter((l) => l.last).map(({ f, d }) => ({ map: atDepth(f, d), code: f.code }));
    const best = new Map();
    const out = Uint8Array.from(keep);
    for (let i = 0; i < data.n; i++) {
      const set = data.sets[i];
      if (!keep[i] || !set) continue;
      if (!best.has(set)) best.set(set, []);
      const shown = best.get(set);
      const at = shown.findIndex((j) => boxes.every((b) => b.map[b.code[i]] === b.map[b.code[j]]));
      if (at < 0) shown.push(i);
      else if (data.rank[shown[at]] <= data.rank[i]) out[i] = 0;
      else {
        out[shown[at]] = 0;
        shown[at] = i;
      }
    }
    return out;
  }

  /** How many of the kept files have a copy that is kept too. */
  function inMoreBoxes(data, keep) {
    const seen = new Map();
    let n = 0;
    for (let i = 0; i < data.n; i++) {
      const set = data.sets[i];
      if (!keep[i] || !set) continue;
      const times = (seen.get(set) ?? 0) + 1;
      seen.set(set, times);
      if (times === 2) n++;
    }
    return n;
  }

  /** How many different contents the kept files hold, and what one copy of each takes: {files, bytes, contents, once}. */
  function contents(data, keep) {
    const sizes = new Map();
    const out = { files: 0, bytes: 0, contents: 0, once: 0 };
    for (let i = 0; i < data.n; i++) {
      if (!keep[i]) continue;
      const set = data.sets[i];
      out.files++;
      out.bytes += data.size[i];
      if (set) sizes.set(set, Math.max(sizes.get(set) ?? 0, data.size[i]));
      else (out.contents++, (out.once += data.size[i]));
    }
    out.contents += sizes.size;
    for (const size of sizes.values()) out.once += size;
    return out;
  }

  /** The kept files and every copy of them, among the files in `all`. */
  function withCopies(data, keep, all) {
    const sets = new Set();
    for (let i = 0; i < data.n; i++) if (keep[i] && data.sets[i]) sets.add(data.sets[i]);
    if (!sets.size) return keep;
    const out = Uint8Array.from(keep);
    for (let i = 0; i < data.n; i++) if (all[i] && data.sets[i] && sets.has(data.sets[i])) out[i] = 1;
    return out;
  }

  /** The deepest value that holds every kept file, so a map can start below it. NONE when there is none. */
  function sharedValue(f, keep) {
    const code = f.code;
    let top = -1;
    for (let i = 0; i < code.length; i++) {
      if (keep && !keep[i]) continue;
      let v = code[i];
      if (top === -1) top = v;
      while (top !== v) {
        if (top === NONE || v === NONE) return NONE;
        if (f.depth[top] > f.depth[v]) top = f.parent[top];
        else if (f.depth[v] > f.depth[top]) v = f.parent[v];
        else {
          top = f.parent[top];
          v = f.parent[v];
        }
      }
      if (top === NONE) return NONE;
    }
    return top === -1 ? NONE : top;
  }

  /** Whether every kept file has the same value, so that a facet can't divide them. */
  function sameValue(f, keep) {
    const code = f.code;
    let first = -1;
    for (let i = 0; i < code.length; i++) {
      if (keep && !keep[i]) continue;
      if (first === -1) first = code[i];
      else if (code[i] !== first) return false;
    }
    return true;
  }

  // ---------- grouping ----------

  /** What one file adds under a measure. With `data.once`, a file already stands for all its copies. */
  function weightOf(data, measure) {
    if (measure === "files") return () => 1;
    if (measure === "keep") {
      // Each item of a collection exists elsewhere and only the choice doesn't, so a whole collection counts as one file.
      const code = data.facet.when?.code;
      const sizes = new Map();
      for (let i = 0; i < data.n; i++) if (data.whose[i] === COLLECTED) sizes.set(code?.[i], (sizes.get(code?.[i]) ?? 0) + 1);
      return (i) => (data.whose[i] === COLLECTED ? 1 / sizes.get(code?.[i]) : KEEP_WEIGHT[data.whose[i]] / (data.once ? 1 : Math.max(1, data.copies[i])));
    }
    return (i) => data.size[i];
  }

  /** Notes on each group the files that are in more than one of its kids: the kids, and the bytes in each. */
  function findShared(data, nodes, cur) {
    const sets = new Map();
    for (let i = 0; i < cur.length; i++) {
      const set = data.sets[i];
      if (cur[i] < 0 || !set) continue;
      if (!sets.has(set)) sets.set(set, i);
      else if (typeof sets.get(set) === "number") sets.set(set, [sets.get(set), i]);
      else sets.get(set).push(i);
    }
    for (const rows of sets.values()) {
      if (typeof rows === "number") continue;
      const at = new Map();
      for (const i of rows) {
        for (let kid = cur[i], up = nodes[kid].parent; up >= 0; kid = up, up = nodes[up].parent) {
          if (!at.has(up)) at.set(up, new Map());
          at.get(up).set(kid, Math.max(at.get(up).get(kid) ?? 0, data.size[i]));
        }
      }
      for (const [up, kids] of at) if (kids.size > 1) (nodes[up].shared ??= []).push({ kids });
    }
  }

  /** Takes a file that is in several kids out of their sum, all but once. */
  function dropRepeats(g, kids) {
    const sizes = [...kids.values()];
    if (sizes.length < 2) return;
    g.files -= sizes.length - 1;
    g.bytes -= sizes.reduce((a, b) => a + b, 0) - Math.max(...sizes);
  }

  /** The levels that a path of {f, d} draws for the kept files, outermost first. */
  function levelsOf(data, path, keep) {
    const levels = [];
    for (const step of path) {
      const f = data.facet[step.f];
      if (sameValue(f, keep)) continue; // it would draw one box around everything
      const start = f.depth[sharedValue(f, keep)];
      const last = Math.min(f.max, start + step.d);
      const top = Math.min(start + 1, last);
      for (let d = top; d <= last; d++) levels.push({ f, d, first: d === top, last: d === last, over: step.over });
    }
    return levels;
  }

  /** For each group, whether its files have more than `over` values of this facet. */
  function largeGroups(f, cur, count, over) {
    const k = f.names.length;
    const seen = new Set();
    const values = new Uint32Array(count);
    for (let i = 0; i < cur.length; i++) {
      if (cur[i] < 0 || !f.code[i]) continue;
      const cell = cur[i] * k + f.code[i];
      if (seen.has(cell)) continue;
      seen.add(cell);
      values[cur[i]]++;
    }
    return values.map((n) => (n > over ? 1 : 0));
  }

  /** A group with both files of its own and groups inside keeps its own files as one more group. */
  function ownFiles(nodes, cur) {
    const count = nodes.length;
    const hasKids = new Uint8Array(count);
    for (let j = 1; j < count; j++) hasKids[nodes[j].parent] = 1;
    const own = new Map();
    for (let i = 0; i < cur.length; i++) {
      const at = cur[i];
      if (at < 0 || !hasKids[at]) continue;
      if (!own.has(at)) {
        own.set(at, nodes.length);
        nodes.push({ ...nodes[at], id: nodes.length, parent: at, d: nodes[at].d + 1, only: true });
      }
      cur[i] = own.get(at);
    }
  }

  /**
   * The files grouped by a path of {f, d}: facet f down to d levels below the value that all the
   * files share. Returns the root group. Each group has its files, bytes, value under the measure,
   * first and last day, and `kids`, largest first.
   *
   * A step with `over` divides only the groups that would hold more than so many values of the last facet.
   *
   * When copies count once, a file whose copies are in two boxes is one file of the group around
   * them. Its area is in both boxes, so `value` counts it twice there, but `files` and `bytes` don't.
   *
   * `into`, when given, takes all groups as `nodes` and for each file the number of its group as `cur`, -1 when it isn't kept.
   */
  function group(data, path, measure, keep, into = null) {
    const n = data.n;
    const cur = new Int32Array(n);
    if (keep) for (let i = 0; i < n; i++) if (!keep[i]) cur[i] = -1;
    const nodes = [{ id: 0, parent: -1, f: null, d: 0, v: NONE }];
    for (const { f, d, first, last, over } of levelsOf(data, path, keep)) {
      const large = over && first ? largeGroups(data.facet[path[path.length - 1].f], cur, nodes.length, over) : null;
      const map = atDepth(f, d);
      const above = first ? null : atDepth(f, d - 1);
      const k = f.names.length;
      const code = f.code;
      const cells = nodes.length * k;
      const table = cells <= TABLE_CELLS ? new Int32Array(cells) : null;
      const hash = table ? null : new Map();
      for (let i = 0; i < n; i++) {
        const at = cur[i];
        if (at < 0 || nodes[at].collected) continue; // a collection stays one box
        if (over && (first ? !large[at] : nodes[at].f !== f.id)) continue;
        const v = map[code[i]];
        // The value ends above this depth, so the file stays in the group it is in.
        if (above && above[code[i]] === v) continue;
        const cell = at * k + v;
        let id = table ? table[cell] : hash.get(cell);
        if (!id) {
          id = nodes.length;
          nodes.push({ id, parent: at, f: f.id, d, v, only: v !== NONE && f.depth[v] < d, collected: !!f.collected?.has(v) });
          if (table) table[cell] = id;
          else hash.set(cell, id);
        }
        cur[i] = id;
      }
      if (last && !first) ownFiles(nodes, cur);
    }
    for (const g of nodes) {
      g.files = 0;
      g.bytes = 0;
      g.value = 0;
      g.from = Infinity;
      g.to = -Infinity;
      g.kids = [];
    }
    const weight = weightOf(data, measure);
    for (let i = 0; i < n; i++) {
      if (cur[i] < 0) continue;
      const g = nodes[cur[i]];
      g.files++;
      g.bytes += data.size[i];
      g.value += weight(i);
      const day = data.day[i];
      if (day !== NO_DAY) {
        if (day < g.from) g.from = day;
        if (day > g.to) g.to = day;
      }
    }
    if (data.once) findShared(data, nodes, cur);
    for (let j = nodes.length - 1; j >= 0; j--) {
      const g = nodes[j];
      for (const s of g.shared ?? []) dropRepeats(g, s.kids);
      if (!j) break;
      const p = nodes[g.parent];
      p.kids.push(g);
      p.files += g.files;
      p.bytes += g.bytes;
      p.value += g.value;
      if (g.from < p.from) p.from = g.from;
      if (g.to > p.to) p.to = g.to;
    }
    for (const g of nodes) g.kids.sort((a, b) => b.value - a.value || b.files - a.files || a.v - b.v);
    if (into) Object.assign(into, { nodes, cur });
    return nodes[0];
  }

  /**
   * Fold the small groups: at most `most` groups side by side and, after the first eight, none
   * under `least` of its parent's area. The rest become one group with `more`, the groups it stands for.
   */
  function fold(g, most = 40, least = 0.002) {
    if (!g.kids.length) return g;
    let cut = g.kids.findIndex((k, i) => i >= most - 1 || (i >= 8 && k.value < least * g.value));
    if (cut < 0 || g.kids.length - cut < 2) cut = g.kids.length;
    const kids = g.kids.slice(0, cut).map((k) => fold(k, most, least));
    const rest = g.kids.slice(cut);
    if (rest.length) {
      const m = { id: -1 - g.id, parent: g.id, f: rest[0].f, d: rest[0].d, v: NONE, files: 0, bytes: 0, value: 0, from: Infinity, to: -Infinity, kids: [], more: rest, shown: [...kids] };
      for (const k of rest) {
        m.files += k.files;
        m.bytes += k.bytes;
        m.value += k.value;
        m.from = Math.min(m.from, k.from);
        m.to = Math.max(m.to, k.to);
      }
      const folded = new Set(rest.map((k) => k.id));
      for (const s of g.shared ?? []) dropRepeats(m, new Map([...s.kids].filter(([id]) => folded.has(id))));
      kids.push(m);
    }
    return { ...g, kids };
  }

  /** The largest of the kept files, as positions in the inventory, largest first. */
  function largestFiles(data, keep, most, measure = "size") {
    const weight = weightOf(data, measure === "files" ? "size" : measure);
    const top = []; // smallest first
    for (let i = 0; i < data.n; i++) {
      if (keep && !keep[i]) continue;
      const w = weight(i);
      if (top.length === most && w <= top[0].w) continue;
      let at = 0;
      while (at < top.length && top[at].w < w) at++;
      top.splice(at, 0, { i, w });
      if (top.length > most) top.shift();
    }
    return top.reverse().map((x) => x.i);
  }

  /** Where no facet divides the files any further, each of the largest files is a box of its own. */
  function filesAsBoxes(data, root, keep, measure, most = 150) {
    const weight = weightOf(data, measure);
    const kids = largestFiles(data, keep, most, measure).map((i) => {
      const day = data.day[i] === NO_DAY ? null : data.day[i];
      return { id: i + 1, row: i, f: null, v: NONE, files: 1, bytes: data.size[i], value: weight(i), from: day ?? Infinity, to: day ?? -Infinity, kids: [] };
    });
    return { ...root, kids };
  }

  /** The zoom step that keeps exactly a group's files, inside the group above it. */
  function stepFor(g) {
    if (g.step) return g.step;
    if (g.more) return { f: g.f, d: g.d, not: g.shown.map((k) => k.v) };
    return g.only || g.v === NONE ? { f: g.f, v: g.v, only: true } : { f: g.f, v: g.v };
  }

  // ---------- how good a map is ----------

  /**
   * Three figures a person can check by eye: the share of files that every facet in the path could
   * sort, the share of the area in the largest top box, and the number of end boxes.
   */
  function score(data, path, root, keep) {
    const codes = path.map((s) => data.facet[s.f].code);
    let files = 0;
    let sorted = 0;
    for (let i = 0; i < data.n; i++) {
      if (keep && !keep[i]) continue;
      files++;
      if (codes.every((c) => c[i] !== NONE)) sorted++;
    }
    let boxes = 0;
    const count = (g) => (g.kids.length ? g.kids.forEach(count) : boxes++);
    count(root);
    return { files, sorted: files ? sorted / files : 0, largest: root.value && root.kids.length ? root.kids[0].value / root.value : 1, boxes };
  }

  // ---------- where the files are now ----------

  /**
   * The folders that hold these files today, as few and as exact as `most` allows: starting from the
   * folder that holds them all, the largest is opened again and again while the list stays short.
   */
  function foldersOf(data, keep, most = 8) {
    const f = data.facet.where;
    if (!f) return [];
    const own = new Float64Array(f.names.length);
    const files = new Float64Array(f.names.length);
    const bytes = new Float64Array(f.names.length);
    for (let i = 0; i < data.n; i++) {
      if (keep && !keep[i]) continue;
      own[f.code[i]]++;
      files[f.code[i]]++;
      bytes[f.code[i]] += data.size[i];
    }
    const kids = new Map();
    for (let v = f.names.length - 1; v > 0; v--) {
      if (!files[v]) continue;
      const p = f.parent[v];
      files[p] += files[v];
      bytes[p] += bytes[v];
      if (!kids.has(p)) kids.set(p, []);
      kids.get(p).push(v);
    }
    let list = [sharedValue(f, keep)];
    for (;;) {
      const open = list
        .filter((v) => kids.has(v) && !own[v] && (v === NONE || list.length - 1 + kids.get(v).length <= most))
        .sort((a, b) => files[b] - files[a])[0];
      if (open === undefined) break;
      list = list.flatMap((v) => (v === open ? kids.get(v) : [v]));
    }
    return list.map((v) => ({ v, files: files[v], bytes: bytes[v] })).sort((a, b) => b.files - a.files || a.v - b.v);
  }

  // ---------- layout ----------

  function worst(row, side) {
    let sum = 0;
    let max = 0;
    let min = Infinity;
    for (const r of row) {
      sum += r.area;
      if (r.area > max) max = r.area;
      if (r.area < min) min = r.area;
    }
    return Math.max((side * side * max) / (sum * sum), (sum * sum) / (side * side * min));
  }

  /** A squarified treemap (Bruls, Huizing and van Wijk, 2000): one box for each size above 0. */
  function squarify(sizes, box) {
    const items = sizes.map((size, index) => ({ index, size })).filter((x) => x.size > 0 && Number.isFinite(x.size));
    if (!(box.w > 0) || !(box.h > 0) || !items.length) return [];
    const total = items.reduce((a, x) => a + x.size, 0);
    const scale = (box.w * box.h) / total;
    items.sort((a, b) => b.size - a.size || a.index - b.index);
    for (const x of items) x.area = x.size * scale;
    const out = [];
    let rest = { ...box };
    const lay = (row, last) => {
      const sum = row.reduce((a, r) => a + r.area, 0);
      const wide = rest.w >= rest.h;
      const along = wide ? rest.h : rest.w;
      const across = last ? (wide ? rest.w : rest.h) : Math.min(wide ? rest.w : rest.h, sum / along);
      let at = 0;
      for (const r of row) {
        const len = (r.area / sum) * along;
        out.push(wide ? { index: r.index, x: rest.x, y: rest.y + at, w: across, h: len } : { index: r.index, x: rest.x + at, y: rest.y, w: len, h: across });
        at += len;
      }
      rest = wide ? { x: rest.x + across, y: rest.y, w: rest.w - across, h: rest.h } : { x: rest.x, y: rest.y + across, w: rest.w, h: rest.h - across };
    };
    let row = [];
    for (const item of items) {
      const side = Math.min(rest.w, rest.h);
      if (row.length && worst([...row, item], side) > worst(row, side)) {
        lay(row, false);
        row = [];
      }
      row.push(item);
    }
    lay(row, true);
    return out;
  }

  /**
   * Every group's box, parents before what is inside them. A group with groups inside gets a title
   * strip `head` high when it has room; a box under `least` pixels across keeps its insides hidden.
   */
  function layout(root, box, { gap = 2, head = 18, least = 14 } = {}) {
    const out = [];
    const visit = (g, b, depth, top) => {
      if (depth > 0) out.push({ g, depth, top, ...b, head: 0 });
      const me = out[out.length - 1];
      let inner = b;
      if (depth > 0 && g.kids.length) {
        if (b.w < least || b.h < least) return;
        const strip = b.h > head * 2.2 && b.w > 36 ? head : 0;
        me.head = strip;
        me.open = true;
        inner = { x: b.x + gap, y: b.y + (strip || gap), w: b.w - gap * 2, h: b.h - (strip || gap) - gap };
      }
      for (const t of squarify(g.kids.map((k) => k.value), inner)) {
        const k = g.kids[t.index];
        const half = gap / 2;
        const w = t.w - gap;
        const h = t.h - gap;
        if (w <= 0.5 || h <= 0.5) continue;
        visit(k, { x: t.x + half, y: t.y + half, w, h }, depth + 1, depth === 0 ? k : top);
      }
    };
    visit(root, box, 0, null);
    return out;
  }

  return { NONE, NO_DAY, MEASURES, KEEP_WEIGHT, together, prepareFacet, atDepth, valuePath, findValue, rowsInside, copiesOnce, inMoreBoxes, contents, withCopies, sharedValue, sameValue, group, largestFiles, filesAsBoxes, fold, stepFor, score, foldersOf, squarify, layout };
})();
if (typeof module !== "undefined") module.exports = Engine;
