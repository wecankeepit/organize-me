/** The page: the gallery, one map to explore, and what is inside a chosen box. */
(() => {
  const E = Engine;
  const $ = (id) => document.getElementById(id);
  const about = JSON.parse($("about").textContent);
  const nf = new Intl.NumberFormat("en-US");
  const SIZES = { size: "Bytes", files: "Number of files", keep: "Probably only yours" };
  const SIZE_SAYS = {
    size: "A bigger box holds more bytes",
    files: "A bigger box holds more files",
    keep: "A bigger box holds more files that are probably only yours, judged mostly from names and folders. Unsure ones count half. Copies outside the folders listed here aren't checked",
  };
  const LEVELS = { when: ["year", "month"], kind: ["kind", "file type"], times: ["number", "how sure"] };
  const HUES = { light: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"], dark: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"] };

  /** Makes an element. Text is always set as text, because names of files can hold anything. */
  function el(tag, props = {}, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (k === "class") e.className = v;
      else if (v === true) e.setAttribute(k, "");
      else if (v !== false && v != null) e.setAttribute(k, v);
    }
    e.append(...kids.filter((k) => k != null));
    return e;
  }

  // ---------- the data ----------

  const data = { n: about.files, facet: {} };
  let names = null;

  async function unpack(id) {
    const block = $(id);
    const text = block.textContent;
    block.remove();
    const bytes = Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
    return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
  }
  const text = async (id) => new TextDecoder().decode(await unpack(id));

  async function load() {
    data.size = new Float64Array(await unpack("size"));
    data.day = new Int32Array(await unpack("day"));
    data.whose = new Uint8Array(await unpack("whose"));
    data.bundled = new Uint8Array(await unpack("bundled"));
    data.copies = new Uint16Array(await unpack("copies"));
    data.sets = new Uint32Array(await unpack("sets"));
    data.rank = new Uint16Array(await unpack("rank"));
    about.aside.part = new Uint32Array(await unpack("part"));
    about.aside.shut = new Uint8Array(await unpack("shut"));
    const arrays = { Uint8Array, Uint16Array, Uint32Array };
    for (const f of about.facets) {
      const { names, parents } = JSON.parse(await text(`values-${f.id}`));
      data.facet[f.id] = E.prepareFacet({ ...f, label: f.name, collected: new Set(f.collected), names, parent: parents, code: new arrays[f.array](await unpack(`code-${f.id}`)) });
    }
  }
  /** File names are unpacked only when something first shows them. */
  let namesComing = null;
  const needNames = () => (namesComing ??= text("names").then((t) => (names = t.split("\n"))));

  /** Suggested names and what was read are unpacked when first asked for, as the names are. */
  const now = { id: "now", name: "As they are" };
  const system = () => about.systems.find((s) => s.id === state.names) ?? now;
  const suggested = {};
  let facts = null;
  const coming = {};
  const need = (id, keep) => (coming[id] ??= text(id).then((t) => keep(t.split("\n"))));
  const needSuggested = () => (about.systems.length ? need("named", (all) => {
    for (const s of about.systems) suggested[s.id] = Array(all.length);
    all.forEach((line, i) => line && line.split("\t").forEach((name, k) => (suggested[about.systems[k].id][i] = name)));
  }) : null);
  const needAllNames = () => Promise.all([needNames(), needSuggested()]);
  const needFacts = () => (about.systems.length ? need("facts", (all) => (facts = all)) : null);
  const needShown = () => Promise.all([needNames(), state.names === "now" ? null : needSuggested()]);
  const ready = () => names && (state.names === "now" || suggested[state.names]);
  /** A file's name in the chosen system. One without a suggestion keeps the name it has. */
  const shownName = (i) => (state.names === "now" ? names[i] : suggested[state.names][i] || names[i]);

  // ---------- words ----------

  const files = (n) => `${nf.format(n)} ${n === 1 ? "file" : "files"}`;
  function bytes(n) {
    const units = ["bytes", "KB", "MB", "GB", "TB"];
    let i = 0;
    while (n >= 1000 && i < 4) {
      n /= 1000;
      i++;
    }
    return `${i && n < 10 ? n.toFixed(1) : nf.format(Math.round(n))} ${units[i]}`;
  }
  const year = (day) => new Date(day * 864e5).getUTCFullYear();
  const years = (g) => (g.from > g.to ? "no dates" : year(g.from) === year(g.to) ? String(year(g.from)) : `${year(g.from)} to ${year(g.to)}`);
  /** Text as the search compares it: without capitals or accents, however the computer stored them. */
  const plain = (s) => (/^[\x00-\x7f]*$/.test(s) ? s : s.normalize("NFKD").replace(/\p{M}/gu, "")).toLowerCase();
  const percent = (x) => (x > 0 && x < 0.01 ? "under 1%" : x < 1 && x > 0.99 ? "99%" : `${Math.round(x * 100)}%`);
  const amount = (g) => (g.part ? bytes(g.bytes) : state.size === "files" ? files(g.files) : bytes(g.bytes));

  const missing = (f) => (f.id === "when" ? "No date" : f.id === "work" ? "No other versions found" : f.id === "role" ? "Role not sure" : f.id === "times" ? "Not counted" : `No ${f.label.toLowerCase()} found`);
  function label(g) {
    if (g.drive) return g.drive.name;
    if (g.part) return Space.PARTS[g.part];
    if (g.row != null) return ready() ? shownName(g.row) : "…";
    if (g.more) return `${nf.format(g.more.length)} more`;
    const f = data.facet[g.f];
    if (g.v === E.NONE) return missing(f);
    return g.only ? `${f.names[g.v]}, on its own` : f.names[g.v];
  }
  function stepLabel(s) {
    const f = data.facet[s.f];
    if (s.not && s.f === "where" && s.d === 1) {
      const left = f.names.filter((n, v) => v && !f.parent[v] && !s.not.includes(v));
      const drive = about.drives.find((d) => d.roots.length === left.length && d.roots.every((r) => left.includes(r)));
      if (drive) return drive.name;
    }
    if (s.not && s.f === "work" && s.not[0] === E.NONE && s.not.every((v) => !v || f.collected.has(v))) return "With other versions";
    if (s.not && s.f === "role") {
      const left = f.names.filter((n, v) => v && !s.not.includes(v) && !f.collected.has(v));
      if (left.length < 3) return left.join(" or ");
    }
    if (s.not && s.f === "times" && s.d === 2) {
      const left = [...new Set(f.names.filter((n, v) => v && !s.not.includes(v) && about.copies[n]))];
      if (left.length === 1) return left[0];
    }
    if (s.not) return s.not[0] === E.NONE ? `With a ${f.label.toLowerCase()}` : "Smaller groups";
    if (s.v === E.NONE) return missing(f);
    return s.only && f.parent.includes(s.v) ? `${f.names[s.v]}, on its own` : f.names[s.v];
  }
  const chain = (g) => {
    const out = [];
    for (; g.up; g = g.up) out.unshift(g);
    return out;
  };

  // ---------- state, kept in the page's address ----------

  const state = { whole: true, aside: false, covered: false, works: false, keeping: false, at: 0, map: -1, path: null, size: "size", zoom: [], theirs: true, once: true, find: "", names: "now" };

  function address() {
    const p = new URLSearchParams();
    if (!state.once) p.set("copies", "all");
    if (state.names !== "now") p.set("names", state.names);
    if (state.aside) p.set("check", "aside");
    if (state.covered) p.set("check", "covered");
    if (state.works) p.set("check", "works");
    if (state.keeping) {
      p.set("check", "keeping");
      if (state.at) p.set("in", JSON.stringify(keeping.namesOf(state.at)));
    }
    if (!state.path || state.aside || state.covered || state.works || state.keeping) return `#${p}`;
    p.set("group", state.path.map((s) => `${s.f}:${s.d}${s.over ? `:${s.over}` : ""}`).join(","));
    p.set("size", state.size);
    if (state.map >= 0) p.set("map", state.map);
    if (state.zoom.length) {
      const named = (f, v) => E.valuePath(data.facet[f], v);
      p.set("in", JSON.stringify(state.zoom.map((s) => (s.not ? { f: s.f, d: s.d, not: s.not.map((v) => named(s.f, v)) } : { f: s.f, v: named(s.f, s.v), only: s.only }))));
    }
    return `#${p}`;
  }
  function readAddress() {
    const p = new URLSearchParams(location.hash.slice(1));
    state.path = null;
    state.zoom = [];
    state.map = -1;
    state.aside = p.get("check") === "aside";
    state.covered = p.get("check") === "covered" && !!about.coverage;
    state.works = p.get("check") === "works" && !!data.facet.work;
    state.keeping = p.get("check") === "keeping" && !!keeping;
    state.at = 0;
    if (state.keeping) {
      state.map = about.maps.findIndex((m) => m.keeping);
      try {
        state.at = keeping.find(JSON.parse(p.get("in") ?? "[]"));
      } catch {
        state.at = 0;
      }
    }
    state.once = p.get("copies") !== "all";
    state.names = about.systems.some((s) => s.id === p.get("names")) ? p.get("names") : "now";
    $("once").checked = state.once;
    if (!p.get("group")) return;
    state.path = [];
    for (const part of p.get("group").split(",")) {
      const [f, d, over] = part.split(":");
      if (data.facet[f] && !state.path.some((s) => s.f === f)) state.path.push({ f, d: Math.max(1, Math.min(data.facet[f].max, Number(d) || 1)), ...(Number(over) > 0 ? { over: Number(over) } : {}) });
    }
    if (!state.path.length) return void (state.path = null); // made with facets this map no longer has
    state.size = SIZES[p.get("size")] ? p.get("size") : "size";
    const map = Number(p.get("map") ?? -1);
    state.map = about.maps[map] ? map : -1;
    try {
      for (const s of JSON.parse(p.get("in") ?? "[]")) {
        const f = data.facet[s.f];
        if (s.not) state.zoom.push({ f: s.f, d: s.d, not: s.not.map((v) => E.findValue(f, v)) });
        else if (E.findValue(f, s.v) >= 0) state.zoom.push({ f: s.f, v: E.findValue(f, s.v), only: s.only });
      }
    } catch {
      state.zoom = []; // a damaged link still opens the whole map
    }
  }
  function go(change, replace = false) {
    Object.assign(state, { aside: false, covered: false, works: false, keeping: false }, change);
    history[replace ? "replaceState" : "pushState"](null, "", address());
    show();
  }

  // ---------- which files count ----------

  let every = null; // the files to draw: those left by the search, with or without what is generally downloadable

  /**
   * The files to draw under a path, inside a zoom. Each copy is in a folder of its own, so a map of
   * today's folders shows them all, whatever the checkbox says.
   */
  const byFolder = (path) => !!path?.some((s) => s.f === "where");
  /** A map of the number of copies counts them all too, or a file that is there three times would look like one. */
  const byTimes = (path, zoom) => !!path?.some((s) => s.f === "times") || !!zoom?.some((s) => s.f === "times");
  const everyCopy = (path, zoom) => byFolder(path) || byTimes(path, zoom);
  function filesFor(path, zoom = []) {
    data.once = state.once && !everyCopy(path, zoom);
    const inside = zoom.length ? E.rowsInside(data, zoom, every) : every;
    return data.once ? E.copiesOnce(data, inside, path ?? []) : inside;
  }

  /**
   * What is generally downloadable stays in sight, but needs no sorting. So it is one block beside the groups of each map, and one switch
   * hides it on all of them. Only the map of today's folders shows it in place, and a look inside the block.
   */
  const THEIRS = 2;
  const theirsValue = () => E.findValue(data.facet.whose, [about.downloadable]);
  const inBlock = (zoom) => zoom.some((s) => s.f === "whose" && s.v === theirsValue());
  let filtered = [];
  /**
   * On the map of today's folders a drive is drawn as large as it is, with its free space. A search asks for files, and a look inside a drive too, so there it isn't.
   */
  const measured = about.drives.some((d) => d.total);
  const wholeFits = (path, size, zoom) => measured && size === "size" && path?.[0]?.f === "where" && !zoom.length && !state.find.trim();
  let listed = null;
  function drivesAround(root, keep, fold) {
    if (!listed) {
      const on = Space.onDrive(data.facet.where, about.drives);
      listed = about.drives.map(() => 0);
      for (let i = 0; i < data.n; i++) listed[on[data.facet.where.code[i]]] += data.size[i];
    }
    return Space.wrap(data, root, keep, about.drives, listed, fold);
  }
  let blocks = [];
  const filter = () => {
    filtered = [];
    blocks = [];
  };
  function use(path, zoom = []) {
    const all = inBlock(zoom) || (state.theirs && byFolder(path));
    every = all ? inScope() : byTimes(path, zoom) ? ownCopies() : (filtered[0] ??= left(false));
  }
  /** The person's files with all copies of them, also those in a folder that the sorter called downloadable. */
  const ownCopies = () => (filtered[2] ??= E.withCopies(data, (filtered[0] ??= left(false)), inScope()));
  /** For originals, backup and selection, which hold no downloadable file anyway: a copy counts there whatever the sorter said of its folder. */
  const inScope = () => (filtered[1] ??= left(true));
  /** The files of the block, copies once unless a map counts `each`: {files, bytes, rows}, or null when it is hidden. */
  function block(each = false) {
    if (!state.theirs) return null;
    let blockIs = blocks[+each];
    if (!blockIs) {
      const keep = inScope().slice();
      const own = new Set();
      for (let i = 0; i < data.n; i++) if (keep[i] && data.whose[i] !== THEIRS && data.sets[i]) own.add(data.sets[i]);
      for (let i = 0; i < data.n; i++) if (data.whose[i] !== THEIRS || own.has(data.sets[i])) keep[i] = 0;
      const rows = each ? keep : E.copiesOnce(data, keep);
      blockIs = blocks[+each] = { block: true, each, files: 0, bytes: 0, from: Infinity, to: -Infinity, kids: [], rows, f: null, v: E.NONE };
      for (let i = 0; i < data.n; i++) {
        if (!rows[i]) continue;
        blockIs.files++;
        blockIs.bytes += data.size[i];
        if (data.day[i] !== E.NO_DAY) {
          blockIs.from = Math.min(blockIs.from, data.day[i]);
          blockIs.to = Math.max(blockIs.to, data.day[i]);
        }
      }
    }
    return blockIs;
  }
  let ownIs = null;
  /** The block's part of a map. On most computers it would leave no room for anything else, so it never takes more than a fifth, and says so. */
  const MOST = 0.2;
  function trueShare(b, size) {
    if (ownIs?.of !== b) {
      ownIs = { of: b, files: 0, bytes: 0 };
      const own = b.each ? ownCopies() : E.copiesOnce(data, (filtered[0] ??= left(false)));
      for (let i = 0; i < data.n; i++) if (own[i]) (ownIs.files++, (ownIs.bytes += data.size[i]));
    }
    const [x, y] = size === "files" ? [b.files, ownIs.files] : [b.bytes, ownIs.bytes];
    return x + y ? x / (x + y) : 0;
  }
  const shareOf = (b, size) => Math.min(MOST, Math.max(0.05, trueShare(b, size)));
  /** Whether a map shows the block beside its groups: not inside a group, and not where the files lie in today's folders. */
  const besides = (path, zoom, map) => (byFolder(path) || zoom.length > (map?.in?.length ?? 0) || inBlock(zoom) ? null : block(byTimes(path, zoom))?.files ? block(byTimes(path, zoom)) : null);
  const openBlock = (b) => go({ map: -1, path: [b.each ? { f: "times", d: 1 } : { f: "where", d: 2 }], size: state.size, zoom: [{ f: "whose", v: theirsValue() }] });
  function blockBox(b, at, size) {
    const cut = trueShare(b, size) > MOST;
    const node = el("div", { role: "button", tabindex: 0, class: "box block", title: "Click to look inside", "aria-label": `${about.downloadable}: ${files(b.files)}, ${bytes(b.bytes)}`, onclick: (e) => (e.stopPropagation(), openBlock(b)), onkeydown: (e) => e.key === "Enter" && (e.stopPropagation(), openBlock(b)) },
      el("b", {}, about.downloadable), el("i", {}, `${files(b.files)}, ${bytes(b.bytes)}`), cut ? el("i", {}, `Drawn small: ${percent(trueShare(b, size))} of all`) : null);
    node.style.cssText = `left:${at.x}px;top:${at.y}px;width:${at.w}px;height:${at.h}px`;
    return node;
  }
  function paintBlock(c, b, at) {
    const { fontFamily, color } = getComputedStyle(document.body);
    c.fillStyle = mix(null, 0.45);
    c.fillRect(at.x, at.y, at.w, at.h);
    c.fillStyle = color;
    c.font = `600 10.5px ${fontFamily}`;
    c.fillText(about.downloadable, at.x + 4, at.y + 4, at.w - 8);
  }
  function left(all) {
    const keep = new Uint8Array(data.n);
    for (let i = 0; i < data.n; i++) keep[i] = all || data.whose[i] !== THEIRS ? 1 : 0;
    const find = plain(state.find.trim());
    if (find) {
      // A folder or a value that matches brings in everything inside it.
      const marks = about.facets.filter((f) => f.own || f.id === "where" || f.id === "work").map((f) => {
        const { names: all, parent, code } = data.facet[f.id];
        const hit = new Uint8Array(all.length);
        for (let v = 1; v < all.length; v++) hit[v] = hit[parent[v]] || plain(all[v]).includes(find) ? 1 : 0;
        return { hit, code };
      });
      for (let i = 0; i < data.n; i++) if (keep[i] && !marks.some((m) => m.hit[m.code[i]]) && !plain(names[i]).includes(find) && !(facts && facts[i] && plain(facts[i]).includes(find))) keep[i] = 0;
    }
    return keep;
  }

  /** Why boxes can add up to more than the total: a file whose copies are sorted differently is in each box. */
  const moreBoxes = (n) => `${files(n)} ${n === 1 ? "is" : "are"} in more than one box, because ${n === 1 ? "its" : "their"} copies are sorted differently`;

  function drawCount() {
    const drawn = filesFor(state.path);
    // Each file counts once here, so the total is the same for every map.
    const keep = data.once ? E.copiesOnce(data, every) : drawn;
    const find = state.find.trim();
    let n = 0;
    let all = 0;
    let size = 0;
    const left = aside.left();
    for (let i = 0; i < data.n; i++) {
      if (keep[i]) {
        n++;
        size += data.size[i];
      }
      if (every[i]) all++;
    }
    const parts = [`${files(n)}, ${bytes(size)}`];
    if (find) parts[0] += ` with “${find}”`;
    if (all > n) parts.push(`${nf.format(all - n)} more ${all - n === 1 ? "is a copy" : "are copies"}`);
    if (byTimes(state.path, state.zoom)) parts.push(`Every copy is counted. They hold ${nf.format(E.contents(data, drawn).contents)} different contents`);
    const several = data.once ? E.inMoreBoxes(data, drawn) : 0;
    if (several) parts.push(moreBoxes(several));
    else if (state.once && byFolder(state.path) && all) parts.push("Every copy is shown, each in its own folder");
    if (about.note) parts.push(about.note);
    $("count").textContent = `${parts.join(". ")}.`;
    $("check").hidden = !left || !!find;
    $("check").textContent = `${nf.format(left)} ${state.theirs && byFolder(state.path) ? "of these" : "more"} ${left === 1 ? "is" : "are"} generally downloadable. See which and why`;
  }

  // ---------- colour ----------

  const dark = matchMedia("(prefers-color-scheme: dark)");
  const slots = new Map();
  /** A value keeps its colour in every map: the eight largest values of a level have one, the rest are grey. */
  function hue(g) {
    if (g.row != null) return HUES[dark.matches ? "dark" : "light"][0];
    if (g.more || g.v === E.NONE) return null;
    const f = data.facet[g.f];
    const key = `${g.f}:${g.d}`;
    if (!slots.has(key)) {
      const at = E.atDepth(f, g.d);
      const counts = new Map();
      for (let i = 0; i < data.n; i++) if (data.whose[i] !== 2 && f.code[i]) counts.set(at[f.code[i]], (counts.get(at[f.code[i]]) ?? 0) + 1);
      // Inside a zoom, the values that share a parent should differ, so each parent ranks its own.
      const rank = new Map();
      const used = new Map();
      for (const [v] of [...counts].sort((a, b) => b[1] - a[1] || a[0] - b[0])) {
        const p = f.parent[v];
        rank.set(v, used.get(p) ?? 0);
        used.set(p, (used.get(p) ?? 0) + 1);
      }
      slots.set(key, rank);
    }
    const slot = slots.get(key).get(g.v) ?? 8;
    return slot < 8 ? HUES[dark.matches ? "dark" : "light"][slot] : null;
  }
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  function mix(hex, share) {
    const ground = dark.matches ? [22, 23, 24] : [255, 255, 255];
    const top = hex ? rgb(hex) : dark.matches ? [150, 153, 158] : [120, 124, 130];
    return `rgb(${top.map((c, i) => Math.round(c * share + ground[i] * (1 - share))).join(",")})`;
  }
  /** Years and months run from light to dark, oldest first, so that time reads as time. */
  function age(g) {
    const [from, to] = span();
    const at = to > from ? Math.min(1, Math.max(0, ((g.from + g.to) / 2 - from) / (to - from))) : 1;
    return between(at);
  }
  function between(at) {
    const [old, late] = [rgb("#b6d5f8"), rgb(dark.matches ? "#2370cd" : "#1b64be")];
    return `#${old.map((c, i) => Math.round(c + (late[i] - c) * at).toString(16).padStart(2, "0")).join("")}`;
  }
  /** How sure a number of copies is, always in the same colors: what was compared, what goes by names, what is only likely, and what is still open. */
  const SURE = Object.keys(about.copies);
  /**
   * For each of the first six a hue and how strong it is. Chosen by trying all combinations: as they are drawn, light or dark, any two differ in lightness or hue for
   * people with each kind of color blindness too. The three that aren't sure also have a pattern of their own.
   */
  const SURE_HUES = [[2, 0.58], [0, 0.19], [3, 0.19], [6, 0.58], [1, 0.58], [6, 0.34]];
  const PATTERNS = ["", "", "maybe", "", "open-question", "left"];
  const sureShade = (name, open) => {
    const [at, strong] = SURE_HUES[SURE.indexOf(name)] ?? [null, 0.34];
    return mix(at == null ? null : HUES[dark.matches ? "dark" : "light"][at], open ? Math.min(0.66, strong * 1.3) : strong);
  };
  const patternOf = (name) => PATTERNS[SURE.indexOf(name)] ?? "";
  /** The part of a box that says how sure it is: the box itself or one around it. */
  function sureAround(g) {
    for (; g; g = g.up) if (g.f === "times" && !g.more && data.facet.times.parent[g.v]) return g;
    return null;
  }
  /** How sure it is for a box of a map of copies, by name, or null where a box holds several. */
  function sureOfBox({ g, top }) {
    const f = data.facet.times;
    if (g.row != null) return byTimes(state.path, state.zoom) ? f.names[f.code[g.row]] : null;
    const sure = top.f === "times" ? sureAround(g) : null;
    return sure && f.names[sure.v];
  }
  function often(g, top) {
    const f = data.facet.times;
    if (g !== top || g.kids.some((k) => k.f === "times")) return null;
    // Without a level for how sure it is: the more copies, the darker.
    ramp ??= f.names.map((_, v) => v).filter((v) => v && !f.parent[v] && f.parent.includes(v));
    const at = ramp.indexOf(g.v);
    return at < 0 ? null : between(ramp.length > 1 ? at / (ramp.length - 1) : 1);
  }
  let ramp = null;
  let whole = null;
  function span() {
    if (!whole) {
      whole = [Infinity, -Infinity];
      for (const d of data.day) if (d !== E.NO_DAY) whole = d < whole[0] ? [d, Math.max(d, whole[1])] : d > whole[1] ? [whole[0], d] : whole;
    }
    return whole;
  }
  /** Folders of today that hold nothing but downloadable files: they look like the block of the other maps. */
  let allTheirs = null;
  function isTheirs(g) {
    if (g.f !== "where" || g.v === E.NONE) return false;
    if (!allTheirs) {
      const { code, parent } = data.facet.where;
      const own = new Uint8Array(parent.length);
      for (let i = 0; i < data.n; i++) if (data.whose[i] !== THEIRS) own[code[i]] = 1;
      for (let v = parent.length - 1; v > 0; v--) if (own[v]) own[parent[v]] = 1;
      allTheirs = own.map((x) => (x ? 0 : 1));
    }
    return !!allTheirs[g.v];
  }
  const NOT_FILES = { free: 0.05, other: 0.3, lost: 0.2, hidden: 0.45 };
  const shade = (b) => sureOfBox(b) ? sureShade(sureOfBox(b), b.open) : b.g.drive ? mix(null, 0.2) : b.g.part ? mix(null, NOT_FILES[b.g.part]) : isTheirs(b.g) ? mix(null, b.open ? 0.6 : 0.45) : mix(b.top.f === "times" ? often(b.g, b.top) : b.top.f === "when" && !b.top.more && b.top.v !== E.NONE ? age(b.top) : hue(b.top), b.open ? (b.depth === 1 ? 0.6 : 0.46) : 0.34);

  // ---------- the gallery ----------

  let drawing = 0;
  function showGallery() {
    const turn = ++drawing;
    const cards = about.maps.map((m, i) => {
      const canvas = el("canvas");
      const fit = el("p", { class: "fit" }, "Drawing…");
      const card = el("button", { class: "card", onclick: () => openMap(i) }, canvas, el("h2", {}, m.name), m.says ? el("p", {}, m.says) : null, fit);
      return { m, canvas, fit, card };
    });
    $("gallery").replaceChildren(...cards.map((c) => c.card));
    if (about.known.length) {
      $("known").querySelector("summary").textContent = about.known[0];
      $("known").querySelector("ul").replaceChildren(...about.known.slice(1).map((line) => el("li", {}, line)));
    }
    const next = (i) => {
      if (turn !== drawing || i >= cards.length) return;
      drawCard(cards[i]);
      setTimeout(next, 0, i + 1);
    };
    requestAnimationFrame(() => setTimeout(next, 0, 0));
  }

  const openMap = (i, m = about.maps[i]) => (m.keeping ? go({ keeping: true, at: 0, map: i, path: null, zoom: [] }) : go({ map: i, path: m.path.map((s) => ({ ...s })), size: m.size, zoom: m.in ?? [] }));
  const tabs = () => [
    el("button", { onclick: () => go({ path: null, zoom: [], map: -1 }) }, "All maps"),
    ...about.maps.map((m, i) => el("button", { "aria-current": i === state.map ? "page" : false, onclick: () => openMap(i) }, m.name)),
  ];

  /** Lets each group know the one around it. */
  const link = (g) => g.kids.forEach((k) => ((k.up = g), link(k)));

  /** The patterns of page.css, on the small pictures of the maps. */
  function hatch(c, pattern, b, ink) {
    if (!pattern) return;
    c.save();
    c.beginPath();
    c.rect(b.x, b.y, b.w, b.h);
    c.clip();
    c.globalAlpha = 0.22;
    c.strokeStyle = c.fillStyle = ink;
    if (pattern === "left") for (let y = b.y + 4; y < b.y + b.h; y += 8) for (let x = b.x + 4; x < b.x + b.w; x += 8) c.fillRect(x, y, 2, 2);
    else {
      const way = pattern === "maybe" ? 1 : -1;
      c.beginPath();
      for (let x = b.x - b.h; x < b.x + b.w + b.h; x += 9) {
        c.moveTo(x, way > 0 ? b.y + b.h : b.y);
        c.lineTo(x + b.h, way > 0 ? b.y : b.y + b.h);
      }
      c.stroke();
    }
    c.restore();
  }

  function drawCard({ m, canvas, fit }) {
    use(m.path, m.in);
    if (m.keeping) return keeping.card(canvas, fit, inScope());
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    const scale = Math.max(1, devicePixelRatio || 1);
    canvas.width = w * scale;
    canvas.height = h * scale;
    const base = filesFor(m.path, m.in);
    const groups = E.group(data, m.path, m.size, base);
    const whole = state.whole && groups.files && wholeFits(m.path, m.size, m.in ?? []);
    const fold = (g) => E.fold(g, 24, 0.004);
    const plain = groups.kids.length ? groups : E.filesAsBoxes(data, groups, m.times ? E.copiesOnce(data, base) : base, m.size, 60);
    const root = whole ? drivesAround(plain, base, fold) : groups.kids.length ? fold(groups) : plain;
    link(root);
    const c = canvas.getContext("2d");
    c.scale(scale, scale);
    c.textBaseline = "top";
    const font = getComputedStyle(document.body).fontFamily;
    const ink = getComputedStyle(document.body).color;
    const beside = besides(m.path, m.in ?? [], m);
    const strip = beside ? Math.round(h * Math.max(0.08, shareOf(beside, m.size))) : 0;
    if (beside) paintBlock(c, beside, { x: 0, y: h - strip + 2, w, h: strip - 2 });
    for (const b of Space.skipDrives(E.layout(root, { x: 0, y: 0, w, h: h - strip }, { gap: 1.5, head: 15 }))) {
      c.fillStyle = shade(b);
      c.fillRect(b.x, b.y, b.w, b.h);
      if (!b.open && sureOfBox(b)) hatch(c, patternOf(sureOfBox(b)), b, ink);
      if (b.open && !b.head) continue;
      const size = b.open ? 10.5 : 11;
      if (b.w < 34 || b.h < 15) continue;
      c.font = `600 ${size}px ${font}`;
      const words = label(b.g);
      if (c.measureText(words).width > b.w - 8) continue;
      c.fillStyle = ink;
      c.fillText(words, b.x + 4, b.y + 3);
    }
    if (!root.files) return void (fit.textContent = "No files match.");
    if (!groups.kids.length) return void (fit.textContent = `${files(root.files)}, all in one group.`);
    if (m.times) {
      const c = E.contents(data, base);
      return void (fit.textContent = `${files(c.files)} hold ${nf.format(c.contents)} different contents. The repeats take ${bytes(c.bytes - c.once)}.`);
    }
    const s = E.score(data, m.path, groups, base);
    const [free, total] = ["free", "total"].map((k) => about.drives.reduce((a, d) => a + (d[k] ?? 0), 0));
    if (whole) return void (fit.textContent = `${nf.format(s.boxes)} folders. ${bytes(free)} of ${bytes(total)} are free.`);
    const largest = `. The largest box holds ${percent(s.largest)}`;
    fit.textContent = m.now ? `${nf.format(s.boxes)} folders${largest}.` : `${percent(s.sorted)} of files sorted into ${nf.format(s.boxes)} ${s.boxes === 1 ? "box" : "boxes"}${largest}.`;
  }

  // ---------- one map ----------

  let root = null;
  let keep = null;
  let chosen = null;
  let boxes = new Map();

  function showMap() {
    drawing++;
    $("maps").replaceChildren(...tabs());
    keep = filesFor(state.path, state.zoom);
    const whole = E.group(data, state.path, state.size, keep);
    // With one level left, as many boxes as can show their names.
    const flat = whole.kids.length && whole.kids.every((k) => !k.kids.length);
    const fits = Math.floor(($("map").clientWidth * $("map").clientHeight) / 4600);
    const fold = (g) => (flat ? E.fold(g, Math.max(40, Math.min(150, fits)), 0) : E.fold(g));
    const plain = whole.kids.length ? whole : E.filesAsBoxes(data, whole, byTimes(state.path, state.zoom) ? E.copiesOnce(data, keep) : keep, state.size);
    root = state.whole && whole.files && wholeFits(state.path, state.size, state.zoom) ? drivesAround(plain, keep, fold) : whole.kids.length ? fold(whole) : plain;
    link(root);
    if (!whole.kids.length && !ready()) needShown().then(() => state.path && ready() && (drawBoxes(), drawCrumbs()));
    chosen = null;
    drawPath();
    drawCrumbs();
    $("naming").replaceChildren(...(about.systems.length ? ["Names", ...[now, ...about.systems].map((s) => el("button", { "aria-pressed": String(state.names === s.id), title: s.says ?? "The names the files have today.", onclick: () => go({ names: s.id }) }, s.name))] : []));
    $("sizes").replaceChildren("Size", ...Object.entries(SIZES).map(([k, name]) => el("button", { "aria-pressed": String(state.size === k), title: SIZE_SAYS[k], onclick: () => go({ size: k }) }, name)));
    drawBoxes();
    drawSure();
    drawPanel();
  }

  /** The colors of the map of copies with how many files each stands for, because a box of a few files is too small to be seen. A click opens only those. */
  function drawSure() {
    const at = $("sure");
    at.hidden = !byTimes(state.path, state.zoom);
    if (at.hidden) return;
    const f = data.facet.times;
    const counts = new Map();
    for (let i = 0; i < data.n; i++) if (keep[i]) counts.set(f.names[f.code[i]], (counts.get(f.names[f.code[i]]) ?? 0) + 1);
    at.replaceChildren(...SURE.filter((name) => counts.has(name)).map((name) => {
      const others = f.names.map((_, v) => v).filter((v) => f.names[v] !== name && (!v || f.parent[v] || about.copies[f.names[v]]));
      const mark = el("i", { class: patternOf(name) });
      mark.style.backgroundColor = sureShade(name);
      const step = { f: "times", d: 2, not: others };
      const there = counts.size === 1;
      return el("button", { title: about.copies[name], disabled: there, onclick: () => go({ zoom: [...state.zoom, step] }) }, mark, `${name}: ${files(counts.get(name))}`);
    }));
  }

  const key = (g) => chain(g).map((x) => (x.row != null ? `r${x.row}` : x.more ? "more" : x.drive ? `d${x.drive.name}` : x.part ? x.part : `${x.f}${x.v}${x.only ? "!" : ""}`)).join("/");

  function drawBoxes() {
    const at = $("map");
    const old = boxes;
    boxes = new Map();
    const beside = besides(state.path, state.zoom, about.maps[state.map]);
    const strip = beside ? Math.max(46, Math.round(at.clientHeight * shareOf(beside, state.size))) : 0;
    const placed = Space.skipDrives(E.layout(root, { x: 0, y: 0, w: at.clientWidth, h: at.clientHeight - strip }));
    at.querySelector(".block")?.remove();
    if (!placed.length) {
      at.replaceChildren(el("p", { class: "empty" }, root.files ? "These files have no size under this measure. Choose another size above." : "No files match here."));
      return;
    }
    if (at.querySelector(".empty")) at.replaceChildren();
    for (const b of placed) {
      const id = key(b.g);
      const node = old.get(id)?.node ?? el("div", { role: "button" });
      old.delete(id);
      boxes.set(id, { node, b });
      node.dataset.id = id;
      node.className = `box${b.open ? " open" : ""}${b.g === chosen ? " on" : ""}${b.g.drive ? " drive" : b.g.part ? ` ${b.g.part}` : b.g.v === E.NONE && !b.g.more && b.g.row == null ? " unsorted" : ""}${b.open || !sureOfBox(b) ? "" : ` ${patternOf(sureOfBox(b))}`}`;
      node.style.cssText = `left:${b.x}px;top:${b.y}px;width:${b.w}px;height:${b.h}px;background-color:${shade(b)}`;
      const name = label(b.g);
      node.setAttribute("aria-label", `${chain(b.g).map(label).join(", ")}: ${amounts(b.g)}`);
      node.tabIndex = b.w * b.h > 900 ? 0 : -1;
      // A narrow box shows a name only when it fits on one line, so that "2016" never breaks in two.
      const room = b.open ? b.head > 0 : b.w > 34 && b.h > 19 && (b.w > 74 || name.length * 8.6 + 10 < b.w);
      node.replaceChildren(...(room ? [el("b", {}, b.g.drive ? `${name}, ${roomOf(b.g.drive)}` : name), ...(!b.open && b.h > 52 && b.w > 74 ? [el("i", {}, amount(b.g))] : [])] : []));
    }
    for (const { node } of old.values()) node.remove();
    if (beside) at.append(blockBox(beside, { x: 1, y: at.clientHeight - strip + 1, w: at.clientWidth - 2, h: strip - 2 }, state.size));
    // Parents first, so that what is inside a box is drawn over it.
    const order = [...boxes.values()].map((x) => x.node);
    order.forEach((node, i) => {
      if (at.children[i] !== node) at.insertBefore(node, at.children[i] ?? null);
    });
  }

  const dayName = (d) => new Date(`${d}T00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", day: "numeric", month: "long", year: "numeric" });
  const roomOf = (d) => (d.total ? `${bytes(d.free)} free of ${bytes(d.total)}` : "size not known");
  const amounts = (g) => (g.part ? bytes(g.bytes) : `${files(g.files)}, ${bytes(g.bytes)}${g.drive ? `, ${roomOf(g.drive)}` : ""}`);
  const boxAt = (e) => boxes.get(e.target.closest?.(".box")?.dataset.id)?.b.g;
  const canOpen = (g) => g.row == null && g.files > 1;
  const inside = (g) => go({ zoom: [...state.zoom, ...chain(g).map(E.stepFor)] });

  function choose(g) {
    chosen = chosen === g ? null : g;
    for (const { node, b } of boxes.values()) node.classList.toggle("on", b.g === chosen);
    drawPanel();
  }
  $("map").addEventListener("click", (e) => {
    const g = boxAt(e);
    if (g && e.detail < 2) choose(g);
  });
  $("map").addEventListener("dblclick", (e) => {
    const g = boxAt(e);
    if (g && canOpen(g)) inside(g);
  });
  $("map").addEventListener("keydown", (e) => {
    const g = boxAt(e);
    if (!g || (e.key !== "Enter" && e.key !== " ")) return;
    e.preventDefault();
    if (e.key === "Enter" && canOpen(g)) inside(g);
    else choose(g);
  });
  $("map").addEventListener("pointermove", (e) => {
    const g = e.pointerType === "touch" ? null : boxAt(e);
    const tip = $("tip");
    tip.hidden = !g;
    if (!g) return;
    tip.replaceChildren(el("b", {}, chain(g).map(label).join(" › ")), `${amounts(g)}${g.part ? "" : `, ${years(g)}`}`);
    tip.style.left = `${Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8)}px`;
    tip.style.top = `${e.clientY + 18 + tip.offsetHeight > innerHeight ? e.clientY - tip.offsetHeight - 10 : e.clientY + 18}px`;
  });
  $("map").addEventListener("pointerleave", () => ($("tip").hidden = true));

  function drawCrumbs() {
    const parts = [];
    state.zoom.forEach((s, i) => {
      const name = stepLabel(s);
      parts.push("›", i === state.zoom.length - 1 ? el("strong", {}, name) : el("button", { onclick: () => go({ zoom: state.zoom.slice(0, i + 1) }) }, name));
    });
    $("crumbs").replaceChildren(state.zoom.length ? el("button", { onclick: () => go({ zoom: [] }) }, "Everything") : el("strong", {}, "Everything"), ...parts);
  }

  // ---------- the path: add, remove, reorder, deepen ----------

  const regroup = (path) => go({ path, map: -1 });
  const moved = (from, to) => {
    const next = [...state.path];
    const [s] = next.splice(from, 1);
    next.splice(to > from ? to - 1 : to, 0, s);
    return next;
  };

  function drawPath() {
    const pills = state.path.map((s, i) => {
      const f = data.facet[s.f];
      const start = f.depth[E.sharedValue(f, keep)];
      const max = Math.max(1, f.max - start);
      const d = Math.min(s.d, max);
      const word = LEVELS[s.f]?.[start + d - 1] ?? `${d} of ${max}`;
      const deepen = (by) => regroup(state.path.map((x, j) => (j === i ? { ...x, d: d + by } : x)));
      const pill = el(
        "span",
        { class: "pill", title: s.over ? `${f.asks} This divides only groups with more than ${s.over} boxes.` : f.asks },
        i > 0 ? el("button", { "aria-label": `Move ${f.label} earlier`, onclick: () => regroup(moved(i, i - 1)) }, "‹") : null,
        el("span", { class: "name" }, f.label, s.over ? el("small", {}, " if many") : null),
        ...(max > 1
          ? [
              el("button", { "aria-label": `Fewer levels of ${f.label}`, disabled: d <= 1, onclick: () => deepen(-1) }, "−"),
              el("span", { class: "depth" }, word),
              el("button", { "aria-label": `More levels of ${f.label}`, disabled: d >= max, onclick: () => deepen(1) }, "+"),
            ]
          : []),
        i < state.path.length - 1 ? el("button", { "aria-label": `Move ${f.label} later`, onclick: () => regroup(moved(i, i + 2)) }, "›") : null,
        el("button", { "aria-label": `Remove ${f.label}`, disabled: state.path.length === 1, onclick: () => regroup(state.path.filter((_, j) => j !== i)) }, "×"),
      );
      draggable(pill, s.f, i);
      return pill;
    });
    $("path").replaceChildren(el("span", {}, "Group by"), ...pills);
    const rest = about.facets.filter((f) => !state.path.some((s) => s.f === f.id));
    $("palette").replaceChildren(
      el("span", {}, "Then by"),
      ...rest.map((f) => {
        const pill = el("span", { class: "pill", title: `${f.asks} Click to add it at the end, or drag it into place.` }, el("button", { class: "name", onclick: () => performance.now() > justDragged && regroup([...state.path, { f: f.id, d: 1 }]) }, f.name));
        draggable(pill, f.id, null);
        return pill;
      }),
    );
  }

  /** A drag uses pointer events, so it works with a finger too. A press that hardly moves stays a click. */
  let justDragged = 0;
  function draggable(pill, facet, from) {
    let start = null;
    let to = null;
    const row = $("path");
    const clear = () => {
      row.querySelector(".drop")?.remove();
      row.classList.remove("over");
    };
    const place = (e) => {
      clear();
      const r = row.getBoundingClientRect();
      if (e.clientY < r.top - 30 || e.clientY > r.bottom + 30) return null;
      const pills = [...row.querySelectorAll(".pill")];
      let at = pills.findIndex((p) => {
        const b = p.getBoundingClientRect();
        return e.clientY < b.bottom && e.clientX < b.left + b.width / 2;
      });
      if (at < 0) at = pills.length;
      row.insertBefore(el("span", { class: "drop" }), pills[at] ?? null);
      row.classList.add("over");
      return at;
    };
    pill.addEventListener("pointerdown", (e) => {
      if (e.button === 0 && e.target.closest(".name")) start = { x: e.clientX, y: e.clientY, on: false };
    });
    pill.addEventListener("pointermove", (e) => {
      if (start && !e.buttons && e.pointerType === "mouse") start = null; // let go outside the pill
      if (!start) return;
      if (!start.on) {
        if (Math.hypot(e.clientX - start.x, e.clientY - start.y) < 8) return;
        start.on = true;
        pill.setPointerCapture(e.pointerId);
        pill.classList.add("moving");
      }
      to = place(e);
    });
    const end = (drop) => () => {
      if (!start) return;
      const { on } = start;
      start = null;
      if (!on) return;
      justDragged = performance.now() + 250;
      clear();
      pill.classList.remove("moving");
      if (!drop || to === null) return;
      if (from === null) regroup([...state.path.slice(0, to), { f: facet, d: 1 }, ...state.path.slice(to)]);
      else if (to !== from && to !== from + 1) regroup(moved(from, to));
    };
    pill.addEventListener("pointerup", end(true));
    pill.addEventListener("pointercancel", end(false));
  }

  // ---------- what is inside ----------

  /** The folder's whole path on its computer, with the slashes that computer uses. */
  function folderPath(v) {
    const [root, ...rest] = E.valuePath(data.facet.where, v);
    const path = [(about.addresses[root] ?? root).replace(/[\\/]$/, ""), ...rest].join("/");
    return (/^([a-z]:|\\\\)/i.test(path) ? path.replaceAll("/", "\\") : path) || "/";
  }
  /** The same for people, with the computer it is on when that is another one. */
  const shownPath = (v) => {
    const on = about.computers[E.valuePath(data.facet.where, v)[0]];
    return on ? `${on}: ${folderPath(v)}` : folderPath(v);
  };
  function copyButton(what) {
    const b = el("button", {
      title: what,
      onclick: async () => {
        try {
          await navigator.clipboard.writeText(what);
          b.textContent = "Copied";
        } catch {
          b.textContent = "Couldn’t copy";
        }
        setTimeout(() => (b.textContent = "Copy path"), 1600);
      },
    }, "Copy path");
    return b;
  }

  const folderList = (places) => el("ul", {}, ...places.map((x) => el("li", {}, el("span", {}, shownPath(x.v)), el("small", {}, files(x.files)), copyButton(folderPath(x.v)))));

  const SOURCE = { taken: "written by the camera", code: "written by code from the file itself", model: "written by a small model on your computer", series: "from its place in a series", read: "read in the file", seen: "seen in the picture", together: "seen in several files together", alike: "judged from its words", shared: "taken from files like it" };
  const FIELDS = [["type", "Type"], ["date", "Date"], ["person", "Person"], ["place", "Place"], ["project", "Project"], ["event", "Event"], ["home", "Home"]];
  /** What is known about one file, and where each fact comes from. */
  function aboutFile(i) {
    const known = facts?.[i] ? JSON.parse(facts[i]) : null;
    if (!known) return [];
    const rows = FIELDS.filter(([f]) => known[f]).flatMap(([f, name]) => {
      const [value, , source] = known[f];
      const said = f === "home" ? (value === "elsewhere" ? "Generally downloadable" : "Here") : value;
      return [el("dt", {}, name), el("dd", {}, said, source === "read" || source === "seen" ? null : el("small", { class: "soft" }, `, ${SOURCE[source]}`))];
    });
    return [el("section", {}, el("h3", {}, "What it is"), known.description ? el("p", {}, known.description[0]) : el("p", { class: "soft" }, "Not read itself."), el("dl", {}, ...rows))];
  }
  /** The role of one file with the reason, and the other versions of the same work. */
  let why = null;
  const needWhy = () => (why ??= unpack("why").then((b) => ((b = new Uint8Array(b)), (i) => about.why[b[i]] ?? "")));
  async function aboutVersions(i) {
    const { role, work } = data.facet;
    if (!role?.code[i] && !work?.code[i]) return [];
    const reason = await needWhy();
    const parts = [el("section", {}, el("h3", {}, role?.code[i] ? role.names[role.code[i]] : "Role not sure"), el("p", { class: "soft" }, reason(i)))];
    const same = [];
    // One line for each version: of copies, the one that stands for all of them.
    if (work?.code[i]) for (let j = 0; j < data.n; j++) if (work.code[j] === work.code[i] && !data.rank[j] && j !== i && !(data.sets[i] && data.sets[j] === data.sets[i])) same.push(j);
    if (same.length) {
      same.sort((a, b) => data.day[b] - data.day[a] || a - b);
      const place = data.facet.kept;
      parts.push(el("section", {}, el("h3", {}, "Other versions of it"), el("ul", {}, ...same.slice(0, 30).map((j) => el("li", { title: shownPath(data.facet.where.code[j]) },
        el("span", {}, names[j], el("br"), el("small", { class: "soft" }, [role?.code[j] ? role.names[role.code[j]] : "Role not sure", place?.names[place.code[j]], data.day[j] === E.NO_DAY ? null : year(data.day[j])].filter(Boolean).join(", "))), copyButton(folderPath(data.facet.where.code[j])))),
        same.length > 30 ? el("li", {}, `${nf.format(same.length - 30)} more`) : null)));
    }
    return parts;
  }
  /** The same few files in every naming system, to compare the systems. */
  function compareNames(rows) {
    if (!about.systems.length || !names) return [];
    const some = rows.filter((i) => about.systems.some((s) => suggested[s.id][i]));
    if (!some.length) return rows.length === 1 ? [el("section", {}, el("h3", {}, "Suggested names"), el("p", { class: "soft" }, "None yet: too little is known about this file."))] : [];
    return [now, ...about.systems].map((s) => el("section", {}, el("h3", {}, s === now ? "Named today" : s.name), s.says ? el("p", { class: "soft" }, s.says) : null,
      el("ul", { class: "names" }, ...some.map((i) => el("li", {}, s === now ? names[i] : suggested[s.id][i])))));
  }
  /** A few files that have suggestions, spread over the group rather than the first ones. */
  function sample(rows, most) {
    const all = [];
    for (let i = 0; i < data.n; i++) if (rows[i] && suggested.date?.[i]) all.push(i);
    return all.length <= most ? all : Array.from({ length: most }, (_, k) => all[Math.floor((k * all.length) / most)]);
  }

  let panels = 0;
  async function drawPanel() {
    const turn = ++panels;
    const g = chosen ?? root;
    const panel = $("panel");
    if (g.part) return panel.replaceChildren(el("div", {}, el("h2", {}, label(g)), el("p", { class: "soft" }, `${bytes(g.bytes)} of ${g.of.name}`)), el("p", {}, Space.says(g.part, g.of, bytes)), aboutRoom(g.of));
    const rows = chosen ? (g.row != null ? null : E.rowsInside(data, chain(g).map(E.stepFor), keep)) : keep;
    const title = chosen ? chain(g).map(label).join(" › ") : state.zoom.length ? state.zoom.map(stepLabel).join(" › ") : "Everything";
    const parts = [el("div", {}, el("h2", {}, title), el("p", { class: "soft" }, `${files(g.files)}, ${bytes(g.bytes)}, ${years(g)}`))];
    const several = rows && data.once && g.kids.length ? E.inMoreBoxes(data, rows) : 0;
    if (several) parts.push(el("p", { class: "soft" }, `${moreBoxes(several)}.`));
    if (rows && byTimes(state.path, state.zoom)) parts.push(...aboutTimes(g, rows));
    if (!chosen) parts.push(el("p", { class: "soft" }, "Click a box to see what it holds. Double-click it to look inside."));
    if (g.drive) parts.push(aboutRoom(g.drive));
    else if (!chosen && root.kids.some((k) => k.drive)) parts.push(el("p", { class: "soft" }, "Each drive is drawn as large as it is. To see only the files, untick “Show whole drives”, or look at one drive:"),
      el("ul", {}, ...root.kids.map((k) => el("li", {}, el("span", {}, `${label(k)}, ${roomOf(k.drive)}`), k.files ? el("button", { onclick: () => go({ zoom: [k.step] }) }, "Only its files") : null))));
    if (g.row != null) {
      const v = data.facet.where.code[g.row];
      const copies = data.copies[g.row];
      const folder = folderPath(v);
      // A photo library or an app is one item to a person, so its own path is what they can open.
      const inBundle = data.bundled[g.row];
      parts.push(el("p", {}, inBundle ? `Inside ${shownPath(v)}` : shownPath(v)), el("div", { class: "actions" }, copyButton(inBundle ? folder : `${folder}${folder.includes("\\") ? "\\" : "/"}${names?.[g.row] ?? ""}`)));
      if (copies > 1) {
        const one = new Uint8Array(data.n);
        one[g.row] = 1;
        const places = E.foldersOf(data, E.withCopies(data, one, new Uint8Array(data.n).fill(1)), 20);
        parts.push(el("section", {}, el("h3", {}, `Its ${nf.format(copies)} copies are in`), folderList(places), sureOf(g.row)));
      }
      await needNames();
      const versions = await aboutVersions(g.row);
      if (turn !== panels) return;
      parts.splice(1, 0, ...versions);
      if (about.systems.length) {
        await Promise.all([needFacts(), needAllNames()]);
        if (turn !== panels) return;
        parts.splice(1, 0, ...aboutFile(g.row));
        parts.push(...compareNames([g.row]));
      }
      panel.replaceChildren(...parts);
      return;
    }
    const why = chosen && g.row == null && !g.more ? aside.aboutBox(label(g)) : null;
    if (why) parts.push(why);
    const one = chosen && !g.more && g.f === "work" && g.v !== E.NONE;
    if (chosen && canOpen(g)) parts.push(el("div", { class: "actions" }, el("button", { class: "go", onclick: () => inside(g) }, "Look inside"), one ? el("button", { onclick: () => openWork(g.v) }, "All its versions") : null));
    else if (one) parts.push(el("div", { class: "actions" }, el("button", { class: "go", onclick: () => openWork(g.v) }, "All its versions")));
    if (rows && state.path.some((s) => s.f === "work") && !one) parts.push(...worksIn(rows, title));
    if (g.files) {
      const divide = about.facets.filter((f) => f.id !== "where" && !E.sameValue(data.facet[f.id], rows)).map((f) => ({ f, top: topValues(f.id, rows) }));
      const known = divide.filter((d) => d.top.length);
      if (known.length) {
        parts.push(
          el("section", {}, el("h3", {}, "Mostly"), el("ul", {}, ...known.map(({ f, top }) => el("li", {}, el("span", {}, `${f.name}: ${top.map((t) => `${t.name} ${percent(t.share)}`).join(", ")}`),
            state.path[0].f === f.id ? null : el("button", { title: `Look inside, grouped by ${f.name.toLowerCase()} first`, onclick: () => go({ map: -1, zoom: chosen ? [...state.zoom, ...chain(g).map(E.stepFor)] : state.zoom, path: [{ f: f.id, d: 1 }, ...state.path.filter((s) => s.f !== f.id)] }) }, "Group"))))),
        );
      }
      const places = data.once ? E.withCopies(data, rows, new Uint8Array(data.n).fill(1)) : rows;
      parts.push(el("section", {}, el("h3", {}, places === rows ? "Where these files are now" : "Where these files and their copies are now"), folderList(E.foldersOf(data, places))));
    }
    const list = el("ul");
    parts.push(el("section", {}, el("h3", {}, "The largest files"), list));
    panel.replaceChildren(...parts);
    panel.scrollTop = 0;
    await (about.systems.length ? needAllNames() : needNames());
    if (turn !== panels) return;
    const counted = data.once || byTimes(state.path, state.zoom) ? E.copiesOnce(data, rows) : rows;
    panel.append(...compareNames(sample(counted, 4)));
    list.replaceChildren(...E.largestFiles(data, counted, 12).map((i) => el("li", { title: shownPath(data.facet.where.code[i]) }, el("span", {}, shownName(i)), el("small", {}, byTimes(state.path, state.zoom) && data.copies[i] > 1 ? `${nf.format(data.copies[i])} × ${bytes(data.size[i])}` : bytes(data.size[i])))));
  }

  /** How the room of a drive is used, and when that was measured. */
  function aboutRoom(d) {
    if (!d.total) return el("p", { class: "soft" }, "How large this drive is isn’t known here, so it is drawn only as large as its files.");
    const line = (name, n) => (n > 0 ? el("li", {}, el("span", {}, name), el("small", {}, bytes(n))) : null);
    return el("section", {}, el("h3", {}, `The ${bytes(d.total)} of ${d.name}`), el("ul", {}, line("Listed files", d.total - d.free - d.other - d.lost), line(Space.PARTS.lost, d.lost), line(Space.PARTS.other, d.other), line(Space.PARTS.free, d.free)),
      el("p", { class: "soft" }, `Measured on ${dayName(d.day)}. Free space changes.${d.roots.length > 1 ? ` These share it: ${d.roots.join(", ")}.` : ""}`));
  }

  /** How many contents are in a group of the map of copies, and what speaks for it. */
  function aboutTimes(g, rows) {
    const f = data.facet.times;
    const c = E.contents(data, rows);
    const out = [];
    if (c.files > c.contents) out.push(el("p", {}, `They hold ${nf.format(c.contents)} different ${c.contents === 1 ? "content" : "contents"}. One of each takes ${bytes(c.once)}, the repeats ${bytes(c.bytes - c.once)}. A repeat on another drive can be your backup.`));
    // What the chosen box says of its files, or the zoom around it.
    const said = new Set();
    for (let i = 0; i < data.n; i++) if (rows[i]) said.add(f.names[f.code[i]]);
    const some = [...said].filter((name) => about.copies[name]);
    if (some.length === 1) out.push(el("p", { class: "soft" }, about.copies[some[0]]));
    else if (some.length && !chosen) out.push(el("section", {}, el("h3", {}, "How sure it is"), el("dl", { class: "sure" }, ...Object.keys(about.copies).filter((k) => said.has(k)).flatMap((k) => [el("dt", {}, k), el("dd", {}, about.copies[k])]))));
    return out;
  }
  const sureOf = (i) => {
    const f = data.facet.times;
    const says = f && about.copies[f.names[f.code[i]]];
    return says ? el("p", { class: "soft" }, says) : null;
  };

  /** The names of the works in a group, since its boxes can be too small to show them. */
  function worksIn(rows, title) {
    const f = data.facet.work;
    const there = new Set();
    for (let i = 0; i < data.n; i++) if (rows[i] && f.code[i] && !f.collected.has(f.code[i])) there.add(f.code[i]);
    if (!there.size) return [];
    const some = [...there].sort((a, b) => f.names[a].localeCompare(f.names[b], undefined, { numeric: true }));
    const most = some.length > 60 ? 20 : 60;
    return [el("section", {}, el("h3", {}, `${nf.format(some.length)} ${some.length === 1 ? "piece" : "pieces"} of work`),
      some.length > most ? el("div", { class: "actions" }, el("button", { onclick: () => openWork(null, { title, works: there }) }, `List all ${nf.format(some.length)}`)) : null,
      el("ul", { class: "works" }, ...some.slice(0, most).map((v) => el("li", {}, el("button", { onclick: () => openWork(v) }, f.names[v])))))];
  }

  /** The two values that hold most of these files, by number, at the first level that divides them. */
  function topValues(id, rows) {
    const f = data.facet[id];
    const at = E.atDepth(f, f.depth[E.sharedValue(f, rows)] + 1);
    const counts = new Map();
    let all = 0;
    for (let i = 0; i < data.n; i++) {
      if (!rows[i]) continue;
      all++;
      const v = at[f.code[i]];
      if (v) counts.set(v, (counts.get(v) ?? 0) + 1);
    }
    return [...counts].sort((a, b) => b[1] - a[1]).slice(0, 2).map(([v, n]) => ({ name: f.names[v], share: n / all }));
  }

  // ---------- what was set aside ----------

  let aside = null;
  const startAside = () =>
    (aside = Aside.start({
      el, data, about, E, nf, files, bytes, year, folderPath, shownPath, needNames,
      names: () => names,
      selection: () => keeping?.selection() ?? [],
      close: () => (state.aside && cameFrom ? history.back() : go({})),
      changed: () => {
        slots.clear();
        allTheirs = null;
        filter();
        keeping?.changed();
        if (!state.aside) return show();
        use(state.path);
        drawCount();
      },
    }));
  let cameFrom = false;
  async function showAside() {
    await needNames();
    if (state.aside) aside.draw();
  }
  $("check").addEventListener("click", () => {
    cameFrom = true;
    go({ aside: true });
  });

  // ---------- which folders the maps cover ----------

  function showCovered() {
    const c = about.coverage;
    const section = (title, items) => (items.length ? [el("h3", {}, title), el("ul", {}, ...items)] : []);
    const line = (text, small, end) => el("li", {}, el("span", {}, text, small ? el("small", {}, small) : null), end ? el("span", {}, end) : null);
    const one = (k) =>
      el("section", {},
        c.computers.length > 1 ? el("h2", {}, k.name) : null,
        ...section("Covered", k.folders.map((f) => line(f.name, f.path, `${files(f.files)}, ${bytes(f.bytes)}${f.finished ? "" : ", not finished"}`))),
        ...section("Not covered yet", [
          ...k.later.map((p) => line(p)),
          ...k.gaps.map((g) => line(`${g.some.join(", ")}${g.count > g.some.length ? ` and ${nf.format(g.count - g.some.length)} more` : ""}`, `In ${g.folder}. ${g.why}.`)),
          ...(k.usual.length ? [line(k.usual.join(", "), "Usual folders that aren’t linked. They may not be there, or may be empty.")] : []),
        ]),
        ...section("Left out, as you said", k.out.map((p) => line(p))),
      );
    $("covered").replaceChildren(
      el("div", {}, el("button", { onclick: () => (cameFrom ? history.back() : go({})) }, "Back to the maps")),
      el("p", {}, "To add a folder, link it in the Claude app and ask Claude to add it to your maps. What is here already stays."),
      ...c.computers.map(one),
      el("section", {}, ...section("Always left out", c.stays.map((s) => line(s))), el("p", { class: "limit" }, c.limit)),
    );
  }
  $("covers").addEventListener("click", () => {
    cameFrom = true;
    go({ covered: true });
  });

  // ---------- the list of works ----------

  let works = null;
  let opening = [null, null];
  function showWorks() {
    works ??= Works.start({
      el, data, nf, plain, year, shownPath, folderPath, copyButton, needNames, needWhy,
      names: () => names,
      onMap: (v) => go({ map: -1, path: [{ f: "role", d: 1 }, ...(data.facet.kept ? [{ f: "kept", d: 1 }] : [])], size: "files", zoom: [{ f: "work", v }] }),
      close: () => (cameFrom ? history.back() : go({})),
    });
    works.show(...opening);
    opening = [null, undefined];
  }
  /** Opens the list, with one work open, or with only the works of a group. */
  function openWork(v, within = null) {
    cameFrom = true;
    opening = [v, within];
    go({ works: true });
  }
  $("find-work").addEventListener("click", () => openWork(null));

  // ---------- originals, backup and curated selection ----------

  const keeping = about.keeping && Keeping.start({
    el, data, about, E, nf, files, bytes, year, mix, needNames, text, unpack, tabs, folderList, shownPath,
    names: () => names,
    hues: () => HUES[dark.matches ? "dark" : "light"],
    every: () => inScope(),
    block, blockBox, paintBlock, shareOf,
    whole: () => state.whole, dayName,
    save: () => aside.save(),
    go: (at) => go({ keeping: true, at, map: state.map, path: null }),
  });

  // ---------- start ----------

  function show() {
    $("aside").hidden = !state.aside;
    const other = state.aside || state.covered || state.works;
    $("theirs").checked = state.theirs;
    $("whole").checked = state.whole;
    $("whole").parentElement.hidden = !measured || (state.path ? !wholeFits(state.path, state.size, state.zoom) : !!state.at);
    use(state.keeping ? null : state.path, state.zoom);
    $("once").parentElement.hidden = state.keeping || everyCopy(state.path, state.zoom); // these show every copy
    $("keeping").hidden = !state.keeping;
    $("works").hidden = !state.works;
    $("find-work").hidden = !data.facet.work || other;
    $("covered").hidden = !state.covered;
    $("covers").hidden = !about.coverage || state.covered;
    $("tools").hidden = other;
    $("gallery").hidden = other || !!state.path || state.keeping;
    $("known").hidden = $("gallery").hidden || !about.known.length;
    $("explore").hidden = other || !state.path;
    $("tip").hidden = true;
    drawCount();
    if (state.aside) showAside();
    else if (state.covered) showCovered();
    else if (state.works) showWorks();
    else if (state.keeping) {
      drawing++;
      keeping.draw(state.at);
    } else if (state.path) showMap();
    else showGallery();
  }

  let typing = 0;
  $("find").addEventListener("input", () => {
    clearTimeout(typing);
    typing = setTimeout(async () => {
      await Promise.all([needNames(), needFacts()]);
      state.find = $("find").value;
      filter();
      show();
    }, 250);
  });
  function remember(what, yes) {
    try {
      localStorage.setItem(`organize-me ${what} ${about.aside.inventory}`, yes ? "yes" : "");
    } catch {
      // the switch then holds until the page is closed
    }
  }
  $("theirs").addEventListener("change", () => {
    state.theirs = $("theirs").checked;
    remember("hides", !state.theirs);
    filter();
    show();
  });
  $("whole").addEventListener("change", () => {
    state.whole = $("whole").checked;
    remember("without free space", !state.whole);
    show();
  });
  $("once").addEventListener("change", () => go({ once: $("once").checked }, true));
  addEventListener("popstate", () => {
    readAddress();
    show();
  });
  dark.addEventListener("change", () => show());
  let sizing = 0;
  let width = innerWidth;
  addEventListener("resize", () => {
    clearTimeout(sizing);
    sizing = setTimeout(() => {
      if (state.aside || state.covered || state.works) return;
      if (state.keeping) keeping.resize();
      else if (state.path) drawBoxes();
      else if (width !== innerWidth) showGallery();
      width = innerWidth;
    }, 120);
  });

  document.title = about.title;
  $("title").textContent = about.title;
  $("invented").hidden = !about.invented;
  load().then(
    async () => {
      await keeping?.load();
      try {
        state.theirs = localStorage.getItem(`organize-me hides ${about.aside.inventory}`) !== "yes";
        state.whole = localStorage.getItem(`organize-me without free space ${about.aside.inventory}`) !== "yes";
      } catch {
        state.theirs = true;
      }
      readAddress();
      startAside();
      if (data.facet.work) $("find-work").textContent = `Find a piece of work by name: ${nf.format(data.facet.work.names.length - 1 - data.facet.work.collected.size)} with their final versions and drafts`;
      return aside.ready().then(() => {
        filter();
        show();
      });
    },
  ).catch(
    (e) => {
      $("count").textContent = `The map could not be opened: ${e.message}. A current version of Chrome, Edge, Firefox or Safari is needed.`;
    },
  );
})();
