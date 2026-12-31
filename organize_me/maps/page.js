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
  const LEVELS = { when: ["year", "month"], kind: ["kind", "file type"], times: ["number", "how sure"], pace: ["speed", "why"], speed: ["speed", "drive"] };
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
    data.beside = new Int32Array(await unpack("beside"));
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
  /** A size in words. The room of a cloud drive `d` counts as its maker does, 1,024 GB to a TB, so that it is the number on the maker's own page. */
  function bytes(n, d) {
    const units = ["bytes", "KB", "MB", "GB", "TB"];
    const step = d?.cloud ? 1024 : 1000;
    let i = 0;
    while (n >= step && i < 4) {
      n /= step;
      i++;
    }
    return `${i && n < 10 ? n.toFixed(1) : nf.format(Math.round(n))} ${units[i]}`;
  }
  const year = (day) => new Date(day * 864e5).getUTCFullYear();
  const years = (g) => (g.from > g.to ? "no dates" : year(g.from) === year(g.to) ? String(year(g.from)) : `${year(g.from)} to ${year(g.to)}`);
  /** Text as the search compares it: without capitals or accents, however the computer stored them. */
  const plain = (s) => (/^[\x00-\x7f]*$/.test(s) ? s : s.normalize("NFKD").replace(/\p{M}/gu, "")).toLowerCase();
  const percent = (x) => (x > 0 && x < 0.01 ? "under 1%" : x < 1 && x > 0.99 ? "99%" : `${Math.round(x * 100)}%`);
  const amount = (g) => (g.part ? bytes(g.bytes, g.of) : state.size === "files" ? files(g.files) : bytes(g.bytes));

  const missing = (f) => (f.id === "when" ? "No date" : f.id === "work" ? "No other versions found" : f.id === "role" ? "Role not sure" : f.id === "times" ? "Not counted" : f.id === "pace" || f.id === "fit" ? "Links, and files of unknown size" : `No ${f.label.toLowerCase()} found`);
  function label(g) {
    if (g.drive) return g.drive.then ? `${g.drive.name} as ${g.drive.then}` : g.drive.name;
    if (g.part) return Space.PARTS[g.part];
    if (g.row != null) return ready() ? shownName(g.row) : "…";
    if (g.more) return `${nf.format(g.more.length)} more`;
    const f = data.facet[g.f];
    if (g.v === E.NONE) return insideOf(state.path, state.zoom) && !g.up?.up && !drawingCards ? "Stays as it is" : missing(f);
    if (g.f === "speed" && !f.parent[g.v] && !g.more) return speeds.here(f.names[g.v]);
    if (speeds.nowhere(g)) return `${f.names[g.v]}, none on these maps`;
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

  const state = { whole: true, aside: false, covered: false, works: false, keeping: false, future: false, at: 0, map: -1, path: null, size: "size", zoom: [], theirs: true, once: true, find: "", names: "now" };

  function address() {
    if (state.future) return "#check=future"; // the choice itself is kept in the browser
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
    state.future = p.get("check") === "future" && !!choice;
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
    state.map = about.maps[map] && samePath(state.path, about.maps[map].path) ? map : -1;       // an older link can mean another map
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
    const among = !state.path && !state.keeping; // a card far down the list of all maps opens its map at the top
    Object.assign(state, { aside: false, covered: false, works: false, keeping: false, future: false }, change);
    history[replace ? "replaceState" : "pushState"](null, "", address());
    show();
    if (among && (state.path || state.keeping)) scrollTo(0, 0);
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
  /** On a map of speeds each copy takes room on a drive of its own. */
  const bySpeed = (path, zoom) => Speed.on(path) || Speed.on(zoom);
  const everyCopy = (path, zoom) => byFolder(path) || byTimes(path, zoom) || bySpeed(path, zoom);
  const withoutFolders = (path, zoom) => byTimes(path, zoom) || bySpeed(path, zoom);
  /** The map of better formats is only about the drives that would gain. */
  let pieces = null;
  /** For each folder of today whether it is, or lies in, something that stays in one piece. */
  function inOnePiece() {
    if (!pieces) {
      pieces = Handover.wholes(data.facet.where, about.pieces);
      for (let i = 0; i < data.n; i++) if (data.bundled[i]) pieces[data.facet.where.code[i]] = 1;
      // A phone arranges its files itself.
      const phones = new Set((about.coverage?.computers ?? []).filter((k) => k.phone).map((k) => k.name));
      const { names, parent } = data.facet.where;
      for (let v = 1; phones.size && v < names.length; v++) if (parent[v] ? pieces[parent[v]] === -1 >>> 0 : phones.has(about.computers[names[v]])) pieces[v] = -1;
    }
    return pieces;
  }
  /** The folder whose inside a map arranges anew, {v, only, steps}, or null for a map of everything and for the folders of today. */
  const insideOf = (path, zoom) => {
    const at = path && path[0].f !== "where" ? Depths.opened(zoom ?? []) : null;
    return at && !inOnePiece()[at.v] ? at : null;
  };
  /** The files as a map groups them: every arrangement but today's folders keeps together what belongs together by name, such as a photo and its edits. */
  const joined = (path, zoom) => (path?.some((s) => s.f !== "where") && !withoutFolders(path, zoom) ? E.together(data) : data);
  let gaining = null;
  function onGaining(rows) {
    if (!gaining) {
      const on = Space.onDrive(data.facet.where, about.drives);
      gaining = Uint8Array.from(data.facet.where.code, (v) => (about.drives[on[v]]?.better ? 1 : 0));
    }
    return rows.map((x, i) => x && gaining[i]);
  }
  const better = (path, m = about.maps[state.map]) => !!m?.reformat && byFolder(path);
  function filesFor(path, zoom = [], m = about.maps[state.map]) {
    data.once = state.once && !everyCopy(path, zoom);
    const some = better(path, m) ? onGaining(every) : every;
    let inside = zoom.length ? E.rowsInside(joined(path, zoom), zoom, some) : some;
    // Libraries, apps, projects and collections stay in one piece, so another arrangement of the folder around them leaves them out.
    if (insideOf(path, zoom)) inside = inside.map((x, i) => x && !inOnePiece()[data.facet.where.code[i]] && data.whose[i] !== THEIRS);
    return data.once ? E.copiesOnce(joined(path, zoom), inside, path ?? []) : inside;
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
  function drivesAround(root, keep, fold, better = false) {
    if (!listed) {
      const on = Space.onDrive(data.facet.where, about.drives);
      listed = about.drives.map(() => 0);
      for (let i = 0; i < data.n; i++) listed[on[data.facet.where.code[i]]] += data.size[i];
    }
    if (!better) return Space.wrap(data, root, keep, about.drives, listed, fold);
    const all = Space.wrap(data, root, keep, Speed.reformatted(about.drives), listed, fold);
    const kids = all.kids.filter((k) => k.drive.then);
    return { ...all, kids, value: kids.reduce((a, k) => a + k.value, 0) };
  }
  let blocks = [];
  const filter = () => {
    filtered = [];
    blocks = [];
  };
  function use(path, zoom = []) {
    const all = inBlock(zoom) || (state.theirs && byFolder(path));
    every = all ? inScope() : withoutFolders(path, zoom) ? ownCopies() : (filtered[0] ??= left(false));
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
  const besides = (path, zoom, map) => (byFolder(path) || zoom.length > (map?.in?.length ?? 0) || inBlock(zoom) ? null : block(withoutFolders(path, zoom))?.files ? block(withoutFolders(path, zoom)) : null);
  const openBlock = (b) => go({ map: -1, path: [bySpeed(state.path) ? { f: "pace", d: 1 } : b.each && data.facet.times ? { f: "times", d: 1 } : { f: "where", d: 2 }], size: state.size, zoom: [{ f: "whose", v: theirsValue() }] });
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
    const some = better(state.path) ? onGaining(every) : every;
    for (let i = 0; i < data.n; i++) {
      if (keep[i]) {
        n++;
        size += data.size[i];
      }
      if (some[i]) all++;
    }
    const parts = [`${files(n)}, ${bytes(size)}`];
    if (find) parts[0] += ` with “${find}”`;
    if (all > n) parts.push(`${nf.format(all - n)} more ${all - n === 1 ? "is a copy" : "are copies"}`);
    if (byTimes(state.path, state.zoom)) parts.push(`Every copy is counted. They hold ${nf.format(E.contents(data, drawn).contents)} different contents`);
    const several = data.once ? E.inMoreBoxes(data, drawn) : 0;
    if (bySpeed(state.path, state.zoom) && !byTimes(state.path, state.zoom)) parts.push("Every copy is counted, because each takes room on its drive");
    if (several) parts.push(moreBoxes(several));
    else if (state.once && byFolder(state.path) && all) parts.push("Every copy is shown, each in its own folder");
    if (about.note) parts.push(about.note);
    $("count").textContent = `${parts.join(". ")}.`;
    $("check").hidden = !left || !!find || better(state.path);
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
  const speeds = Speed.start({ el, data, about, files, bytes, go: (i) => openMap(i) });
  /** What all drawn files share is no level of the map, so it counts as said too. */
  let shared = [];
  const share = (rows) => (shared = Speed.IDS.filter((f) => data.facet[f]).map((f) => ({ f, v: E.sharedValue(data.facet[f], rows) })));
  const speedOf = (b, zoom = state.zoom) => Speed.stateOf(data, b.g, [...zoom, ...shared]);
  const speedShade = (at, open) => {
    const [hue, strong] = Speed.LOOKS[at];
    return mix(hue == null ? null : HUES[dark.matches ? "dark" : "light"][hue], open ? Math.min(0.6, strong * 1.2) : strong);
  };
  /** `path` is that of the map being drawn, which in the gallery isn't the open one. */
  const speedClass = (b, path, zoom) => (bySpeed(path, zoom) && !b.open && !b.g.part && speedOf(b, zoom) != null ? Speed.LOOKS[speedOf(b, zoom)][2] : "");
  const NOT_FILES = { free: 0.05, won: 0.12, other: 0.3, lost: 0.2, rest: 0.3, hidden: 0.45 };
  const shade = (b, path = state.path, zoom = state.zoom) => bySpeed(path, zoom) && !b.g.part ? (speedOf(b, zoom) == null ? mix(b.g.f === "pace" || b.g.f === "speed" ? null : hue(b.g), b.open ? 0.16 : 0.3) : speedShade(speedOf(b, zoom), b.open)) : sureOfBox(b) ? sureShade(sureOfBox(b), b.open) : b.g.drive ? mix(null, 0.2) : b.g.part ? mix(b.g.part === "won" ? HUES[dark.matches ? "dark" : "light"][2] : null, NOT_FILES[b.g.part]) : isTheirs(b.g) ? mix(null, b.open ? 0.6 : 0.45) : mix(b.top.f === "times" ? often(b.g, b.top) : b.top.f === "when" && !b.top.more && b.top.v !== E.NONE ? age(b.top) : hue(b.top), b.open ? (b.depth === 1 ? 0.6 : 0.46) : 0.34);

  // ---------- the gallery ----------

  const PARTS = [
    ["everyone", "What everyone asks", "The same maps for every person, whatever their files are about."],
    ["inside", "Deep inside your folders", ""],
    ["ways", "Ways to arrange your files", "Imagined for these files. Each one is a set of folders that they could live in, and none is the right one. Nothing is moved."],
    ["copies", "More about copies", "What is here more than once, and what isn’t."],
  ];
  const howToRead = () => {
    const box = (name, ...kids) => el("i", {}, el("b", {}, name), ...kids);
    return el("div", { class: "how" }, el("div", { class: "sample", "aria-hidden": "true" }, box("Photos", el("span", {}, box("2024"), box("2025"))), box("Letters")),
      el("p", {}, el("b", {}, "How to read a map. "), "Each box is a folder. The bigger the box, the more is in it. Boxes inside it are the folders inside. Click one to see its files, and double-click it to go in."));
  };

  // ---------- what a map is about ----------

  const facetOf = (id) => {
    const f = about.facets.find((f) => f.id === id);
    return { label: f.name, asks: f.asks };
  };
  /** Whether all of these files are of one year. A map by date then goes by month. */
  const oneYear = (rows) => !!data.facet.when && data.facet.when.depth[E.sharedValue(data.facet.when, rows)] > 0;
  let allOneYear = false;
  const tell = (path, months = allOneYear) => Telling.tell(path, facetOf, months);
  const unnamed = about.maps.filter((m) => !m.name);
  function nameMaps() { // once the files are there
    allOneYear = oneYear(data.whose.map((w) => (w !== THEIRS ? 1 : 0)));
    for (const m of unnamed) Object.assign(m, tell(m.path));
  }
  const samePath = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  /** The map that is open. One that the person made by dragging gets its words from its path. */
  const current = () => about.maps[state.map] ?? { ...tell(state.path), own: true, path: state.path };
  const pictures = Telling.start({
    el, data, joined: (path) => joined(path, []), nf, drives: about.drives, bytes, label: (g) => label(g), needNames, names: () => names, keeping: () => keeping,
    colour: (g) => (Speed.IDS.includes(g?.f) ? mix(null, 0.75) : g ? (g.f === "when" && g.v !== E.NONE ? age(g) : hue(g) ?? mix(null, 0.75)) : HUES[dark.matches ? "dark" : "light"][0]),
  });
  /** Title, motto, description and picture above an open map. Inside a box only the title stays, because the map needs the room. */
  let told = 0;
  async function telling(at, small, path = null, rows = null) {
    const turn = ++told;
    const m = current();
    at.className = `telling${small ? " small" : ""}`;
    const words = el("div", {}, el("h2", {}, m.name), el("p", { class: "motto" }, m.motto), small ? null : el("p", {}, m.says));
    if (m.own && !small) words.append(el("p", { class: "soft" }, "This is an arrangement of your own. The address of this page keeps it."));
    const room = el("div", { class: "drawn" });
    const buttons = el("div", { class: "actions" }, el("button", { "aria-expanded": String(!state.plain), onclick: () => {
      state.plain = !state.plain;
      remember("without pictures", state.plain);
      show();
    } }, state.plain ? "Show the picture" : "Hide the picture"));
    if (!small) words.append(buttons);
    at.classList.toggle("plain", !!state.plain);
    at.replaceChildren(words, ...(small || state.plain ? [] : [room]));
    if (small || state.plain) return;
    const picture = await pictures.picture({ ...m, path: path ?? m.path }, rows, { moves: true });
    if (turn !== told || !picture) return;
    room.append(picture);
    if (!picture.play) return;
    const go = el("button", { onclick: async () => {
      go.disabled = true;
      await picture.play();
      go.disabled = false;
    } }, "Watch a few files move");
    buttons.prepend(go);
  }

  // ---------- deep inside the folders ----------

  const REST = { contents: "This goes by what is in the files", some: "A few of its files were looked into. The rest goes by names, folders and dates", names: "This goes by names, folders and dates. Nobody has looked into the files yet", nothing: "Only dates and kinds of files are known yet" };
  /** What an arrangement rests on, so that nobody takes a first guess for the last word. */
  const restsOn = (x) => `${REST[x.rests]}${x.basis.read ? `: ${nf.format(x.basis.read)} of ${nf.format(x.files)} looked into` : ""}${x.basis.told ? `, ${nf.format(x.basis.told)} told by files like them` : ""}.`;
  /** What a look into a folder could add, and what that takes. Only where nothing better than a date is known. */
  const lookSays = (x) => x.away ? "Its files are only in the cloud, or on another computer, so they can’t be opened from here."
    : x.look ? `Claude could look into ${x.look.first < x.look.files ? `${nf.format(x.look.first)} of its ${nf.format(x.look.files)} ${x.look.with === "pictures" ? "photos" : "files"} first` : `its ${nf.format(x.look.files)} ${x.look.with === "pictures" ? "photos" : "files"}`}. That may show what they are about, and takes about ${nf.format(x.look.tokens)} tokens of a Claude plan.` : "";
  const NOW = "By date only for now, because nothing says yet what these files are about.";
  const READ = "By date, because what was read shows no subject that would divide these files.";
  const dateSays = (x) => (x.basis.read >= Math.min(20, x.files / 2) ? READ : NOW);
  const forNow = (x) => (x.dates ? [el("p", {}, dateSays(x)), lookSays(x) ? el("p", { class: "fit" }, lookSays(x)) : null] : []);
  const folderStep = (x) => ({ f: "where", v: x.v, ...(x.only ? { only: true } : {}) });
  const folderNameOf = (v) => data.facet.where.names[v].split(/[\\/]/).filter(Boolean).at(-1) ?? data.facet.where.names[v];
  const openInside = (x, path = x.path) => go({ map: -1, path: path.map((s) => ({ ...s })), size: "files", zoom: [folderStep(x)] });
  const samePick = (a, b) => a.v === b.v && !!a.only === !!b.only;
  const foundAt = (at) => about.depths.found.find((x) => samePick(x, at)) ?? about.depths.open.find((x) => samePick(x, at));
  let drawingCards = false;
  let allDeep = false;

  /** The folders whose inside could be arranged differently, each as it is and as it could be. The others are fine, and the page says that too. */
  function deepSection(title, later) {
    const d = about.depths;
    const says = [`Your folders were looked at one by one, at every depth: ${nf.format(d.looked)} with files of your own.`,
      d.count ? `${d.count === 1 ? "One could" : `${nf.format(d.count)} could`} be arranged differently inside. ${nf.format(d.stay)} of your ${files(d.files)} would stay just where they are.` : d.open.length ? "Nothing known so far suggests another arrangement for any of them. They can stay as they are." : "None stands out, as far as names, dates, copies and what was read can tell. They can stay as they are.",
      d.count ? "Everything around such a folder stays, and you can pick some and leave the others." : ""].filter(Boolean).join(" ");
    const most = allDeep ? d.found.length : 5;
    const cards = d.found.slice(0, most).map((x) => {
      const [now, then] = [el("canvas"), el("canvas")];
      const words = x.words ?? {};
      later.push(() => {
        small(now, [{ f: "where", d: 1 }], x);
        small(then, x.path, x);
      });
      return el("button", { class: "card deep", onclick: () => openInside(x) }, el("div", {}, picks.some((p) => samePick(p, x)) ? el("p", { class: "yours" }, "You picked this one") : null, el("h3", {}, folderNameOf(x.v)), el("p", { class: "fit" }, shownPath(x.v)),
        words.name ? el("p", { class: "motto" }, words.motto || words.name) : null, x.why.length ? el("p", {}, x.why.join(" ")) : null, ...forNow(x), el("p", { class: "fit" }, restsOn(x))),
      el("div", {}, el("p", { class: "fit" }, x.only ? "Its loose files today" : "Today"), now), el("div", {}, el("p", { class: "fit" }, `${words.name || tell(x.path, !!x.months).name}${x.dates && dateSays(x) === NOW ? ", for now" : ""}`), then));
    });
    const more = d.found.length - cards.length;
    const open = d.open.slice(0, 10);
    return el("section", {}, el("h2", {}, title), el("p", {}, says), ...cards,
      more > 0 ? el("button", { onclick: () => ((allDeep = true), showGallery()) }, `Show ${nf.format(more)} more`) : null,
      d.count > d.found.length && allDeep ? el("p", {}, `These are the largest ${nf.format(d.found.length)}.`) : null,
      open.length ? el("div", { class: "notyet" }, el("h3", {}, "Not known yet how"), el("p", {}, "These look crowded, but nothing known so far would divide them. Ask Claude to look into one, and make the maps again."),
        el("ul", {}, ...open.map((x) => el("li", {}, el("b", {}, folderNameOf(x.v)), ` ${x.why.join(" ")} `, el("small", {}, shownPath(x.v)), lookSays(x) ? el("small", {}, lookSays(x)) : null)))) : null);
  }

  /** A small map of one folder. */
  function small(canvas, path, x) {
    const zoom = [folderStep(x)];
    use(path, zoom);
    const keep = path[0].f === "where" ? filesFor(path, zoom).map((k, i) => k && data.whose[i] !== THEIRS) : filesFor(path, zoom);
    const groups = E.group(joined(path, zoom), path, "files", keep);
    const root = groups.kids.length ? E.fold(groups, 24, 0.004) : E.filesAsBoxes(data, groups, keep, "files", 300);
    link(root);
    const [w, h, scale] = [canvas.clientWidth, canvas.clientHeight, Math.max(1, devicePixelRatio || 1)];
    canvas.width = w * scale;
    canvas.height = h * scale;
    const c = canvas.getContext("2d");
    c.scale(scale, scale);
    c.textBaseline = "top";
    const { fontFamily, color } = getComputedStyle(document.body);
    for (const b of E.layout(root, { x: 0, y: 0, w, h }, { gap: 1.5, head: 15 })) {
      c.fillStyle = b.g.row != null || path[0].f === "where" ? mix(null, 0.3) : shade(b, path, zoom);
      c.fillRect(b.x, b.y, b.w, b.h);
      if ((b.open && !b.head) || b.g.row != null || b.w < 34 || b.h < 15) continue;
      c.font = `600 ${b.open ? 10.5 : 11}px ${fontFamily}`;
      const name = b.g.v === E.NONE && !b.g.more && b.depth === 1 ? "Stays as it is" : label(b.g);
      if (c.measureText(name).width > b.w - 8) continue;
      c.fillStyle = color;
      c.fillText(name, b.x + 4, b.y + 3);
    }
  }

  const waysKnown = new Map();
  /** Ways to arrange the inside of any folder: first what was found or named for it, then what its files allow. */
  function waysFor(at) {
    const id = `${at.v} ${!!at.only}`;
    if (!waysKnown.has(id)) {
      const rows = E.rowsInside(data, [folderStep(at)], data.whose.map((w, i) => (w !== THEIRS && !inOnePiece()[data.facet.where.code[i]] ? 1 : 0)));
      const found = foundAt(at);
      const months = oneYear(rows);
      const paths = [...(found?.path ? [found.path] : []), ...Depths.ways(E.together(data), rows, about.depths.subjects)];
      waysKnown.set(id, paths.filter((p, i) => paths.findIndex((q) => samePath(p, q)) === i).map((path) => ({ path, name: found?.words && path === found.path ? found.words.name : tell(path, months).name })));
    }
    return waysKnown.get(id);
  }

  /** Above the map of one folder: where it is, what stands out, and the ways to arrange just its inside. */
  function tellInside(at) {
    told++;
    const found = foundAt(at);
    const box = $("telling");
    box.className = "telling inside";
    const now = state.path[0].f === "where";
    const ways = waysFor(at);
    const way = (name, path, on, title) => el("button", { "aria-pressed": String(on), title, onclick: () => (path ? openInside(at, path) : go({ map: -1, path: [{ f: "where", d: 1 }], size: "files", zoom: [folderStep(at)] })) }, name);
    const where = data.facet.where;
    const kids = where.parent.some((p, v) => v && p === at.v);
    const own = !!kids && where.code.includes(at.v);
    const scope = own ? el("button", { onclick: () => {
      const other = { v: at.v, only: !at.only };
      const path = waysFor(other)[0]?.path;
      if (now || !path) go({ map: -1, path: now ? [{ f: "where", d: 1 }] : state.path, zoom: [folderStep(other)] });
      else openInside(other, path);
    } }, at.only ? "Everything in this folder instead" : "Only its loose files instead") : null;
    const words = !now && found?.words && samePath(state.path, found.path) ? found.words : null;
    box.replaceChildren(el("div", {}, el("h2", {}, `Inside “${folderNameOf(at.v)}”${at.only && kids ? ", only its loose files" : ""}`), el("p", { class: "soft" }, shownPath(at.v)),
      words ? el("p", { class: "motto" }, words.motto) : null, words ? el("p", {}, words.says) : null,
      el("p", {}, found?.why.length ? found.why.join(" ") : "Nothing stands out here. It can stay as it is, and you can still try another arrangement."), ...(found && (found.dates || !found.path) ? [found.dates ? el("p", {}, dateSays(found)) : null, lookSays(found) ? el("p", { class: "soft" }, `${lookSays(found)}${found.away ? "" : " Ask Claude for it."}`) : null] : []), found ? el("p", { class: "soft" }, restsOn(found)) : null,
      now ? null : el("p", { class: "soft" }, "Everything around this folder stays as it is.")),
    el("div", {}, el("h3", {}, "Ways to arrange what is in it"), el("div", { class: "ways" }, way("As it is today", null, now), ...ways.map((w) => way(w.name, w.path, samePath(w.path, state.path)))),
      ways.length ? null : el("p", { class: "soft" }, "Nothing known so far would divide these files well. Looking into some of them may show more: ask Claude."), scope));
  }

  let drawing = 0;
  function showGallery() {
    const turn = ++drawing;
    const cards = about.maps.map((m, i) => {
      const canvas = el("canvas");
      const fit = el("p", { class: "fit" }, "Drawing…");
      const idea = el("div", { class: "drawn" });
      const card = el("button", { class: "card", onclick: () => openMap(i) }, el("div", {}, choice && mapOf(choice) === m ? el("p", { class: "yours" }, "You chose this one") : null, el("h3", {}, m.name), m.motto ? el("p", { class: "motto" }, m.motto) : null, m.says ? el("p", {}, m.says) : null, fit), idea, canvas);
      return { m, canvas, fit, card, idea };
    });
    const parts = PARTS.map(([part, title, says]) => ({ part, title, says, cards: cards.filter((c) => (c.m.part ?? "ways") === part) })).filter((p) => p.cards.length || p.part === "inside");
    const deep = [];
    $("gallery").replaceChildren(howToRead(), ...parts.map((p) => (p.part === "inside" ? deepSection(p.title, deep) : el("section", {}, el("h2", {}, p.title), el("p", {}, p.says), ...p.cards.map((c) => c.card)))));
    if (about.known.length) {
      $("known").querySelector("summary").textContent = about.known[0];
      $("known").querySelector("ul").replaceChildren(...about.known.slice(1).map((line) => el("li", {}, line)));
    }
    const next = (i) => {
      if (turn !== drawing || i >= cards.length + deep.length) return;
      drawingCards = true;
      try {
        if (i < cards.length) drawCard(cards[i]);
        else deep[i - cards.length]();
      } finally {
        drawingCards = false;
      }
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

  /** The dashed edge of a box whose files aren't there yet. */
  function dashes(c, b, ink) {
    c.save();
    c.globalAlpha = 0.6;
    c.strokeStyle = ink;
    c.setLineDash([4, 3]);
    c.strokeRect(b.x + 0.5, b.y + 0.5, b.w - 1, b.h - 1);
    c.restore();
  }

  function drawCard({ m, canvas, fit, idea }) {
    use(m.path, m.in);
    const shown = filesFor(m.path, m.in, m);
    pictures.picture(m, shown).then((p) => p && idea.replaceChildren(p));
    if (m.keeping) return keeping.card(canvas, fit, inScope());
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    const scale = Math.max(1, devicePixelRatio || 1);
    canvas.width = w * scale;
    canvas.height = h * scale;
    const base = filesFor(m.path, m.in, m);
    if (bySpeed(m.path)) share(base);
    const groups = E.group(joined(m.path, m.in ?? []), m.path, m.size, base);
    const whole = (state.whole || m.reformat) && groups.files && wholeFits(m.path, m.size, m.in ?? []);
    const fold = (g) => E.fold(g, 24, 0.004);
    const plain = groups.kids.length ? groups : E.filesAsBoxes(data, groups, m.times ? E.copiesOnce(data, base) : base, m.size, 60);
    const root = whole ? drivesAround(plain, base, fold, m.reformat) : groups.kids.length ? fold(groups) : plain;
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
      c.fillStyle = shade(b, m.path, m.in ?? []);
      c.fillRect(b.x, b.y, b.w, b.h);
      const fits = speedClass(b, m.path, m.in ?? []);
      if (fits === "elsewhere" || b.g.part === "won") dashes(c, b, ink);
      else if (fits) hatch(c, fits, b, ink);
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
    const s = E.score(joined(m.path, m.in ?? []), m.path, groups, base);
    if (m.reformat) {
      const some = about.drives.filter((d) => d.better);
      const won = some.reduce((a, d) => a + d.better.options[0].room, 0);
      return void (fit.textContent = `${some.length} ${some.length === 1 ? "drive" : "drives"} would gain from another format${won ? `, together ${bytes(won)} of room` : ""}.`);
    }
    if (bySpeed(m.path)) {
      const [, waits] = Speed.tally(data, base).reduce((a, t) => a.map((x, k) => x + t.states[k]), [0, 0]);
      return void (fit.textContent = waits ? `${bytes(waits)} lie on slower storage than they need.` : "Nothing was found on storage that is too slow for it.");
    }
    const { free, total } = Space.together(about.drives);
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
    if (bySpeed(state.path, state.zoom)) share(keep);
    const whole = E.group(joined(state.path, state.zoom), state.path, state.size, keep);
    // With one level left, as many boxes as can show their names.
    const flat = whole.kids.length && whole.kids.every((k) => !k.kids.length);
    const fits = Math.floor(($("map").clientWidth * $("map").clientHeight) / 4600);
    const fold = (g) => (flat ? E.fold(g, Math.max(40, Math.min(150, fits)), 0) : E.fold(g));
    const plain = whole.kids.length ? whole : E.filesAsBoxes(data, whole, byTimes(state.path, state.zoom) ? E.copiesOnce(data, keep) : keep, state.size);
    const imagined = better(state.path);
    root = (state.whole || imagined) && whole.files && wholeFits(state.path, state.size, state.zoom) ? drivesAround(plain, keep, fold, imagined) : whole.kids.length ? fold(whole) : plain;
    link(root);
    if (!whole.kids.length && !ready()) needShown().then(() => state.path && ready() && (drawBoxes(), drawCrumbs()));
    chosen = null;
    const within = state.zoom.length > (current().in?.length ?? 0);
    const folder = Depths.opened(state.zoom);
    if (folder && folder.steps === state.zoom.length && !inOnePiece()[folder.v]) tellInside(folder);
    else telling($("telling"), within, state.path, keep);
    drawPath();
    drawCrumbs();
    $("naming").replaceChildren(...(about.systems.length ? ["Names", ...[now, ...about.systems].map((s) => el("button", { "aria-pressed": String(state.names === s.id), title: s.says ?? "The names the files have today.", onclick: () => go({ names: s.id }) }, s.name))] : []));
    $("sizes").replaceChildren("Size", ...Object.entries(SIZES).map(([k, name]) => el("button", { "aria-pressed": String(state.size === k), title: SIZE_SAYS[k], onclick: () => go({ size: k }) }, name)));
    drawBoxes();
    drawSure();
    drawFits();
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

  /** The colors of the maps of speeds, with how much each stands for. A click opens only those. */
  function drawFits() {
    if (!bySpeed(state.path, state.zoom) || byTimes(state.path, state.zoom)) return;
    const at = $("sure");
    const f = data.facet.fit;
    const sizes = speeds.names.map(() => [0, 0]);
    for (let i = 0; i < data.n; i++) if (keep[i] && f.code[i]) (sizes[f.code[i] - 1][0]++, (sizes[f.code[i] - 1][1] += data.size[i]));
    const there = sizes.filter(([n]) => n).length;
    at.hidden = false;
    at.setAttribute("aria-label", "Whether files are on the speed that they need");
    at.replaceChildren(...speeds.names.map((name, k) => {
      if (!sizes[k][0]) return "";
      const mark = el("i", { class: Speed.LOOKS[k][2] });
      mark.style.backgroundColor = speedShade(k);
      return el("button", { title: about.speed.fits[name], disabled: there === 1, onclick: () => go({ zoom: [...state.zoom, { f: "fit", v: k + 1 }] }) }, mark, `${name}: ${bytes(sizes[k][1])}`);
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
      node.className = `box${b.open ? " open" : ""}${b.g === chosen ? " on" : ""}${b.g.drive ? " drive" : b.g.part ? ` ${b.g.part}` : b.g.v === E.NONE && !b.g.more && b.g.row == null ? " unsorted" : ""}${b.open || !sureOfBox(b) ? "" : ` ${patternOf(sureOfBox(b))}`} ${speedClass(b, state.path, state.zoom)}`;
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
  const roomOf = (d) => (d.unclear != null ? `on a plan of ${bytes(d.total, d)}, free part not known` : d.total ? `${bytes(d.free + (d.won ?? 0), d)} free of ${bytes(d.total, d)}` : "size not known");
  const amounts = (g) => (g.part ? bytes(g.bytes, g.of) : `${files(g.files)}, ${bytes(g.bytes)}${g.drive ? `, ${roomOf(g.drive)}` : ""}`);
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
      const start = f.depth[E.sharedValue(joined(state.path, state.zoom).facet[s.f], keep)];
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

  const within = (v, top) => {
    const { parent } = data.facet.where;
    while (v && v !== top) v = parent[v];
    return !!v;
  };
  let panels = 0;
  async function drawPanel() {
    const turn = ++panels;
    const g = chosen ?? root;
    const panel = $("panel");
    if (g.part) return panel.replaceChildren(el("div", {}, el("h2", {}, label(g)), el("p", { class: "soft" }, `${bytes(g.bytes, g.of)} of ${g.of.name}`)), el("p", {}, Space.says(g.part, g.of, (n) => bytes(n, g.of))), aboutRoom(g.of));
    const rows = chosen ? (g.row != null ? null : E.rowsInside(joined(state.path, state.zoom), chain(g).map(E.stepFor), keep)) : keep;
    const title = chosen ? chain(g).map(label).join(" › ") : state.zoom.length ? state.zoom.map(stepLabel).join(" › ") : "Everything";
    const parts = [el("div", {}, el("h2", {}, title), el("p", { class: "soft" }, `${files(g.files)}, ${bytes(g.bytes)}, ${years(g)}`))];
    const several = rows && data.once && g.kids.length ? E.inMoreBoxes(data, rows) : 0;
    if (several) parts.push(el("p", { class: "soft" }, `${moreBoxes(several)}.`));
    if (rows && byTimes(state.path, state.zoom)) parts.push(...aboutTimes(g, rows));
    if (rows && bySpeed(state.path, state.zoom)) parts.push(...speeds.panel(g, rows, !chosen && !state.zoom.length, chosen ? speedOf({ g }) : null));
    if (!chosen) parts.push(el("p", { class: "soft" }, "Click a box to see what it holds. Double-click it to look inside."));
    if (!chosen && !state.zoom.length && about.maps[state.map]?.reformat) parts.push(...speeds.gains());
    if (g.drive) parts.push(aboutRoom(g.drive), ...speeds.format(g.drive));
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
    if (chosen && g.f === "where" && g.v && !g.more && !inOnePiece()[g.v]) {
      const x = foundAt({ v: g.v, only: g.only });
      const deeper = about.depths.found.filter((y) => y !== x && within(y.v, g.v)).length;
      if (x?.path) parts.push(el("section", {}, el("h3", {}, "Its inside could be different"), el("p", {}, x.why.join(" ")), el("div", { class: "actions" }, el("button", { onclick: () => openInside(x) }, "See how"))));
      if (deeper && !g.only) parts.push(el("p", { class: "soft" }, `${deeper === 1 ? "One folder" : `${nf.format(deeper)} folders`} deeper inside could be arranged differently. “Deep inside your folders”, among all maps, shows ${deeper === 1 ? "it" : "them"}.`));
    }
    if (chosen && canOpen(g)) parts.push(el("div", { class: "actions" }, el("button", { class: "go", onclick: () => inside(g) }, "Look inside"), one ? el("button", { onclick: () => openWork(g.v) }, "All its versions") : null));
    else if (one) parts.push(el("div", { class: "actions" }, el("button", { class: "go", onclick: () => openWork(g.v) }, "All its versions")));
    if (rows && state.path.some((s) => s.f === "work") && !one) parts.push(...worksIn(rows, title));
    if (g.files) {
      const divide = about.facets.filter((f) => f.id !== "where" && !Speed.IDS.includes(f.id) && !E.sameValue(data.facet[f.id], rows)).map((f) => ({ f, top: topValues(f.id, rows) }));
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
    const line = (name, n) => (n > 0 ? el("li", {}, el("span", {}, name), el("small", {}, bytes(n, d))) : null);
    return el("section", {}, el("h3", {}, `The ${bytes(d.total, d)} of ${d.name}`), el("ul", {}, line("Listed files", d.own ?? d.total - d.free - d.other - d.lost - (d.won ?? 0)), line(Space.PARTS.lost, d.lost), line(Space.PARTS.other, d.other), line(Space.PARTS.won, d.won ?? 0), line(Space.PARTS.free, d.free), line(Space.PARTS.unclear, d.unclear)),
      d.cloud ? el("p", { class: "soft" }, `The plan is as you said${d.day ? ` on ${dayName(d.day)}` : ""}. It is counted as Google does, with 1,024 GB to a TB. For files and other drives this page counts 1,000. Files that others shared with you take none of the plan.`) : el("p", { class: "soft" }, `Measured on ${dayName(d.day)}. Free space changes.${d.roots.length > 1 ? ` These share it: ${d.roots.join(", ")}.` : ""}`));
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
      homes: () => keeping?.homes() ?? [],
      clouds: () => keeping?.clouds() ?? [],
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
        ...section(k.phone ? "What the phone doesn’t show, or organize-me leaves out" : "Not covered yet", [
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
    telling: (at, small) => telling(at, small, null, inScope()), block, blockBox, paintBlock, shareOf,
    whole: () => state.whole, dayName,
    save: () => aside.save(),
    go: (at) => go({ keeping: true, at, map: state.map, path: null }),
  });

  // ---------- the map that the person chose ----------

  const FUTURE = `organize-me future ${about.aside.inventory}`;
  /** The one future that was chosen: {keeping, reformat, path, once, names}, and `path` is null for originals, backup and selection. */
  let choice = null;
  /** The folders whose inside the person wants to be different: {v, only, path, once, names}. Kept beside the choice, so that looking at a whole map doesn't lose them. */
  let picks = [];
  const PICKS = `organize-me inside ${about.aside.inventory}`;
  function keepPicks() {
    const where = data.facet.where;
    try {
      localStorage.setItem(PICKS, JSON.stringify(picks.map((x) => ({ ...x, v: E.valuePath(where, x.v) }))));
    } catch {
      // they then hold until the page is closed
    }
  }
  function recallPicks() {
    try {
      picks = JSON.parse(localStorage.getItem(PICKS) ?? "[]").map((x) => ({ ...x, v: E.findValue(data.facet.where, x.v), names: about.systems.some((s) => s.id === x.names) ? x.names : "now" }))
        .filter((x) => x.v > 0 && !inOnePiece()[x.v] && x.path?.length && x.path.every((s) => data.facet[s.f]));
    } catch {
      picks = [];
    }
  }
  const MIX = { name: "Today’s folders, with changes inside", motto: "What works stays. Only the insides you picked are different." };
  function recall() {
    recallPicks();
    try {
      const old = JSON.parse(localStorage.getItem(FUTURE) ?? "null");
      if (old?.inside) choice = picks.length ? { inside: true } : null;
      else if (old && (old.keeping ? keeping : old.reformat ? about.maps.some((m) => m.reformat) : old.path?.length && old.path.every((s) => data.facet[s.f]))) choice = { ...old, names: about.systems.some((s) => s.id === old.names) ? old.names : "now" };
    } catch {
      choice = null; // the page then only forgets it when it is closed
    }
  }
  const mapOf = (c) => (c.inside ? MIX : about.maps.find((m) => (c.keeping ? m.keeping : c.reformat ? m.reformat : !m.keeping && !m.reformat && samePath(m.path, c.path))) ?? { ...tell(c.path), own: true, path: c.path });
  /** A map of today, and one that only describes copies, is no state that somebody could want. */
  const NO_FOLDERS = ["times", "kept", "format", ...Speed.IDS];
  /** The map of storage: each file on the speed it needs. A mix of speeds and subjects would make neither folders nor drives. */
  const forSpeed = (path) => path?.[0]?.f === "pace" && path.every((s) => Speed.IDS.includes(s.f));
  const canChoose = () => state.keeping || better(state.path) || forSpeed(state.path) || (!!state.path && current().part !== "copies" && !state.path.some((s) => NO_FOLDERS.includes(s.f)) && state.path.some((s) => s.f !== "where" && s.f !== "whose"));
  /** What the button would pick when a folder is open: another arrangement for just its inside. */
  function pickNow() {
    const at = insideOf(state.path, state.zoom);
    return at && !state.path.some((s) => NO_FOLDERS.includes(s.f)) ? { v: at.v, only: at.only, path: state.path.map((s) => ({ ...s })), once: state.once && !everyCopy(state.path), names: state.names } : null;
  }
  const opened = () => (state.keeping ? { keeping: true, path: null, once: true, names: "now" }
    : better(state.path) || forSpeed(state.path) ? { keeping: false, reformat: better(state.path), path: state.path.map((s) => ({ ...s })), once: false, names: "now" } : { keeping: false, path: state.path.map((s) => ({ ...s })), once: state.once, names: state.names });
  function drawChoose() {
    const pick = !state.future && !state.keeping && state.path ? pickNow() : null;
    if (pick) {
      const is = picks.some((x) => JSON.stringify(x) === JSON.stringify(pick));
      for (const b of document.querySelectorAll(".choose")) {
        b.hidden = false;
        b.className = `choose${is ? "" : " go"}`;
        b.textContent = is ? "You picked this. See your choice" : "Choose this for this folder only";
        b.title = "Everything around this folder stays as it is today. Nothing is moved.";
      }
      return;
    }
    const can = !state.future && canChoose();
    const is = can && choice && JSON.stringify(choice) === JSON.stringify(opened());
    for (const b of document.querySelectorAll(".choose")) {
      b.hidden = !can;
      b.className = `choose${is ? "" : " go"}`;
      b.textContent = is ? "You chose this map. See your choice" : "Choose this map";
      b.title = "This is how you want your files to be. Nothing is moved.";
    }
  }
  for (const b of document.querySelectorAll(".choose")) b.addEventListener("click", () => {
    const pick = !state.keeping && pickNow();
    if (pick) {
      picks = [...picks.filter((x) => !samePick(x, pick)), pick];
      keepPicks();
    }
    choice = pick ? { inside: true } : opened();
    try {
      localStorage.setItem(FUTURE, JSON.stringify(choice));
    } catch {
      // it then holds until the page is closed
    }
    go({ future: true });
  });

  const listOf = (some) => (some.length < 2 ? some.join("") : `${some.slice(0, -1).join(", ")} and ${some.at(-1)}`);
  /** Everything that the page and the saved file say about the choice, worked out from all files, whatever is searched for or hidden at the moment. */
  async function describe(c) {
    await needNames();
    if (c.inside ? picks.some((x) => x.names !== "now") : c.names !== "now") await needSuggested();
    const care = await needCare();
    const m = mapOf(c);
    const where = data.facet.where;
    const broken = new Map(about.broken);
    const today = (i) => broken.get(i) ?? names[i];
    const nameIn = (c) => c.names === "now" ? today : (i) => suggested[c.names][i] || today(i);
    const closed = care.map((x) => x & 1);
    const inAll = new Uint8Array(data.n).fill(1);
    const mine = data.whose.map((w) => (w === THEIRS ? 0 : 1));
    const own = E.withCopies(data, mine, inAll);
    const on = Space.onDrive(where, about.drives);
    const rootOf = (v) => {
      while (where.parent[v]) v = where.parent[v];
      return where.names[v];
    };
    const driveOf = (v) => about.drives[on[v]]?.name ?? about.computers[rootOf(v)] ?? "";
    let p;
    if (c.inside) p = Handover.planInside(data, picks, mine, { label, nameOf: (i, x) => nameIn(x)(i), today, folder: folderPath, on: driveOf, tops: about.pieces, closed });
    else if (c.keeping) p = Handover.planCopies(data, keeping.copies().rows, { ...keeping.copies(), nameOf: today, closed });
    else {
      const once = data.once;
      const speeds = forSpeed(c.path);
      const all = speeds ? data : E.together(data);
      const shown = m.in ? E.rowsInside(all, m.in, mine) : mine;
      data.once = c.once && !everyCopy(c.path);
      const fit = data.facet.fit;
      if (speeds) for (let i = 0; i < data.n; i++) if (!data.facet.pace.code[i]) shown[i] = 0;
      // Each drive's top folder keeps its name, so that the same folders of two drives stay apart.
      const namesTo = (v) => (where.parent[v] ? [...namesTo(where.parent[v]), where.names[v]] : [Handover.folderName(folderPath(v).split(/[\\/]/).filter(Boolean).at(-1) ?? "")]);
      const outer = speeds ? { to: (g) => data.facet.pace.names[g.v], now: (i) => fit.names[fit.code[i]] !== WAITS, folders: namesTo } : null;
      p = Handover.plan(data, c.path, data.once ? E.copiesOnce(all, shown, c.path) : shown, own, { label, nameOf: nameIn(c), today, tops: about.pieces, closed, outer, still: !!c.reformat });
      data.once = once;
    }
    const look = c.keeping ? keeping.unseen() : { all: 0, open: 0 };
    const NO_CLOUD = "Not for a cloud, unless the person says so.";
    const apart = new Set(); // the folders of today with such files in them
    if (keeping) for (let i = 0; i < data.n; i++) if (keeping.hidden(i)) for (let v = where.code[i]; v && !apart.has(v); v = where.parent[v]) apart.add(v);
    const nameOf = c.inside ? (i) => (p.what[i] === Handover.PLACED ? p.nameOf(i) : today(i)) : nameIn(c);
    const times = data.facet.times;
    const BY = { "Compared by content": "compared", "By name, size and date": "name, size and date", "Likely, by name and size": "name and size only" };
    const sureOf = (i) => (times ? times.names[times.code[i]] : "");
    const ctx = {
      today, nameOf, folder: folderPath,
      on: driveOf,
      knownBy: (i) => BY[sureOf(i)] ?? "",
      why: (i) => (p.kind === "drives" ? "This map changes drives, not where a file is." : data.whose[i] === THEIRS ? "It is generally downloadable." : c.inside ? STAYS_INSIDE[p.there[i]] ?? "It isn’t in a folder that was picked." : p.there?.[i] === Handover.WITH_ANOTHER ? STAYS_INSIDE[14] : p.there?.[i] === 2 ? "Most of the folder that it belongs to can stay." : p.there?.[i] ? FITS[data.facet.fit.names[data.facet.fit.code[i]]][0] : c.keeping ? "This map only adds copies." : "This map has no place for it."), // SHORTLY has these too
      note: (i) => [care[i] & 2 ? "Only in the cloud: opening it downloads it." : "", keeping?.hidden(i) ? NO_CLOUD : ""].filter(Boolean).join(" "),
      noteIn: (v) => (apart.has(v) ? NO_CLOUD : ""),
    };
    const count = Handover.count(data, p, ctx);
    const drives = [...new Set(E.foldersOf(data, null, 1000).map((x) => ctx.on(x.v)).filter(Boolean))];
    const unknown = [];
    const say = (n, one, many) => n && unknown.push(`${files(n)} ${n === 1 ? one : many}`);
    const tally = (test) => {
      let n = 0;
      for (let i = 0; i < data.n; i++) if (test(i)) n++;
      return n;
    };
    const { PLACED, COPY } = Handover;
    const days = [...new Set(Object.values(about.listed))].sort();
    unknown.push(`This is how things were when the files were listed${days.length ? `, ${days.length > 1 ? `between ${dayName(days[0])} and ${dayName(days.at(-1))}` : `on ${dayName(days[0])}`}` : ""}. What was added, moved or deleted since isn’t in it.`);
    const unlisted = (about.coverage?.computers ?? []).flatMap((k) => [...k.later, ...k.usual.map((u) => `${u} on ${k.name}`), ...(k.gaps.length ? [`some folders inside the listed ones on ${k.name}`] : [])]);
    if (unlisted.length) unknown.push(`Not everything is on these maps. Not listed, as far as organize-me knows: ${unlisted.slice(0, 12).map(Handover.quoted).join(", ")}${unlisted.length > 12 ? ` and ${nf.format(unlisted.length - 12)} more` : ""}.`);
    if (c.keeping) {
      const { second, offline } = keeping.copies();
      const at = about.keeping;
      unknown.push(`organize-me can’t see where a drive is. It takes ${Object.keys(at.homes ?? {}).length ? "every drive to be where the person said, and the others" : "all drives and computers"} to be in one place, and each cloud in another.`);
      if (p.shelves.some((s) => s.on === second)) unknown.push(`“${second}” is not a drive that exists. The person still has to choose one that is kept somewhere else.`);
      if (p.shelves.some((s) => s.on === offline)) unknown.push(`“${offline}” is not a drive that exists. The person still has to choose one that is kept somewhere else. A cloud is no choice there, unless they say so.`);
      unknown.push("What has to stay out of clouds was judged by names, folders and what was read. There can be more such files among those that nobody has read.");
      if (look.all) unknown.push(look.open ? `Nobody has looked over all ${files(look.all)} that ${look.sure ? "are suggested for a cloud" : "would go to a cloud if the person chose one as the other place"}. Private papers may be among them.` : `The names of the folders that ${look.sure ? "are suggested for a cloud" : "could go to a cloud"} were looked over, not every file.`);
      for (const [a, b] of at.unsure) unknown.push(`Whether ${Handover.quoted(a)} and ${Handover.quoted(b)} are one disk isn’t known. They count as one.`);
      unknown.push("The selection is a suggestion, going by signs such as many drafts, a prize or a folder’s name, apart from files that the person added.");
    } else if (c.inside) {
      unknown.push("Where a file belongs was judged by rules and by an AI. Some files will be in the wrong place.");
      const thin = picks.map((x) => foundAt(x)).filter((x) => x && (x.rests === "names" || x.rests === "nothing"));
      if (thin.length) unknown.push(`Inside ${listOf(thin.map((x) => Handover.quoted(shownPath(x.v))))}, this goes by names, folders and dates only. Nobody has looked into the files.`);
      if (p.named) unknown.push(`${nf.format(p.named)} new names are suggestions, put together from what is known of each file.`);
      if (p.renamed.size) unknown.push(`${files(p.renamed.size)} got a number after the name, because the folder would have the name already.`);
      unknown.push("Folders that would be empty afterwards aren’t named. Folders in which nothing was listed aren’t known here, so look before you make a new one.");
      unknown.push("Some files only work beside others, such as a saved web page and the folder with its pictures. Libraries, apps, software projects, saved websites and collections that organize-me knows stay in one piece, but it may have missed some.");
    } else if (p.kind === "drives") {
      unknown.push("Whether another format is worth it is a suggestion. organize-me doesn’t know what else a drive is used for, such as a TV, a camera or somebody else’s computer.");
    } else if (p.kind === "speeds") {
      unknown.push("How fast a file’s storage should be was judged by rules, from when it was last changed, its kind, its size and what it belongs to. When a file was last opened isn’t known.");
      unknown.push("The map names a kind of storage, not a certain drive.");
      if (p.renamed.size) unknown.push(`${files(p.renamed.size)} got a number after the name, because the folder would have the name already.`);
      unknown.push("Programs, and libraries of photos or music, may not find their files after a move. Libraries, apps, software projects, saved websites and collections that organize-me knows stay in one piece, but it may have missed some.");
      const none = about.speed.tiers.filter((t) => !t.drives.length && p.shelves.some((s) => s.on === t.name)).map((t) => `“${t.name}”`);
      if (none.length) unknown.push(`None of the listed drives is ${none.join(" or ")}, so the person would need one for that, or leave those files where they are.`);
      const open = (about.speed.tiers.find((t) => t.name === "Speed not known")?.drives ?? []).map((d) => Handover.quoted(d.name));
      if (open.length) unknown.push(`How fast ${listOf(open)} ${open.length === 1 ? "is, isn’t" : "are, isn’t"} known.`);
    } else {
      unknown.push("Where a file belongs was judged by rules and by an AI, mostly from names, folders and dates. Some files will be in the wrong place.");
      const gap = (s) => (i) => p.what[i] === PLACED && data.facet[s.f].code[i] === E.NONE;
      const gaps = c.path.filter((s) => tally(gap(s))).map((s) => `“${missing(data.facet[s.f])}”`);
      say(tally((i) => c.path.some((s) => gap(s)(i))), `could not be sorted at every level and is in a folder called ${gaps.join(" or ")}.`, `could not be sorted at every level and are in folders called ${gaps.join(" or ")}.`);
      unknown.push("The map doesn’t say on which drive the new folders would be.");
      if (p.named) unknown.push(`${nf.format(p.named)} new names are suggestions, put together from what is known of each file.`);
      if (p.renamed.size) unknown.push(`${files(p.renamed.size)} got a number after the name, because the new folder would have the name already.`);
      unknown.push("Some files only work beside others, such as a saved web page and the folder with its pictures. Libraries, apps, software projects, saved websites and collections that organize-me knows stay in one piece, but it may have missed some.");
    }
    say(tally((i) => (p.what[i] === PLACED || p.what[i] === COPY) && data.whose[i] === 1), "may be downloadable again. That wasn’t certain, so it counts as the person’s own.", "may be downloadable again. That wasn’t certain, so they count as the person’s own.");
    say(tally((i) => own[i] && sureOf(i) === "Likely, by name and size"), "counts as a copy going by name and size only. That is likely, not proven.", "count as copies going by name and size only. That is likely, not proven.");
    say(tally((i) => own[i] && sureOf(i) === "By name, size and date"), "counts as a copy by name, size and date, without having been compared.", "count as copies by name, size and date. Not all of them were compared.");
    say(tally((i) => own[i] && sureOf(i) === "Not compared yet"), "has the size of another file and wasn’t compared with it, so there may be more copies.", "have the size of another file and weren’t compared with it, so there may be more copies.");
    say(tally((i) => care[i] & 2), "is only in the cloud, with a placeholder on the computer.", "are only in the cloud, with placeholders on the computer.");
    const away = [...(about.keeping?.clouds ?? []), ...(about.coverage?.computers ?? []).filter((k) => k.phone).map((k) => k.name)];
    for (const name of away) unknown.push(`${Handover.quoted(name)} is no folder on a disk. Its files can only be reached there.`);
    const refused = tally((i) => (p.what[i] === PLACED || c.keeping) && Handover.REFUSED.test(nameOf(i)));
    say(refused, "has a name that Windows doesn’t accept.", "have names that Windows doesn’t accept.");
    const rooms = about.drives.filter((d) => d.free != null && d.day);
    const need = c.inside ? 0 : c.keeping ? count.extraBytes : count.placedBytes;
    const measured = [...new Set(rooms.map((d) => dayName(d.day)))];
    const room = need ? [`Together ${c.keeping ? "the new copies" : "these files"} take ${bytes(need)}.${rooms.length ? ` Free, as measured${rooms.some((d) => d.cloud) ? " or as the person said" : ""} on ${listOf(measured)}: ${rooms.map((d) => `${Handover.quoted(d.name)} ${bytes(d.free, d)} of ${bytes(d.total, d)}`).join(", ")}.` : " How much room is free wasn’t measured."}`] : [];
    if (p.kind === "speeds") for (const t of about.speed.tiers) if (t.drives.length) room.push("", `${t.name} today: ${listOf(t.drives.map((d) => Handover.quoted(d.name)))}.`);
    const system = about.systems.find((s) => s.id === c.names);
    const words = { files, bytes, number: (n) => nf.format(n), name: Handover.quoted };
    const every = E.foldersOf(data, null, 25);
    return {
      m, p, ctx, count,
      facts: {
        c: count, plan: p, mail: tally((i) => p.what[i] === Handover.CLOSED && care[i] & 4), look, allowed: keeping ? tally((i) => p.what[i] === Handover.CLOSED && !keeping.hidden(i)) : 0, unknown, room, words, title: `How I want my files to be: ${m.name}`, motto: m.motto, says: c.inside ? `They keep today’s folders, and want ${picks.length === 1 ? "one folder" : `${nf.format(picks.length)} folders`} to be arranged differently inside.` : p.kind === "drives" ? "The map they chose keeps every file where it is and gives some drives another format." : p.kind === "speeds" ? "The map they chose puts each file on storage as fast as it probably needs, in the folder that it is in today." : c.keeping ? "The map they chose keeps every file of theirs in two places, and their best work once more in a small selection." : "The map they chose groups the files into new folders.",
        invented: about.invented, made: dayName(about.made), drives: (m.future?.drives ?? []).map(reformatted),
        group: c.inside ? "" : p.kind !== "folders" ? "" : `${listOf(c.path.map((s) => `“${data.facet[s.f].label}”`))}${c.path.length > 1 ? ", in this order" : ""}${system ? `, with names of the kind “${system.name}”` : ", under the names they have today"}`,
        today: [`${files(data.n)}, ${bytes(data.size.reduce((a, b) => a + b, 0))}${drives.length ? `, on ${listOf(drives.map(Handover.quoted))}` : ""}. The folders that hold them:`, "", ...every.map((x) => `- ${Handover.quoted(shownPath(x.v))}: ${files(x.files)}, ${bytes(x.bytes)}`)],
        outline: [...(c.inside ? [...picks.map((x, k) => `- Inside ${Handover.quoted(shownPath(x.v))}${x.only ? ", only the files that lie directly in it" : ""}: grouped by ${groupedBy(x.path)}, ${files(p.counts[k])} in another folder.`), "", "The folders with their new parts:", ""] : []), ...Handover.outline(data, p, words)],
      },
    };
  }
  const groupedBy = (path) => `${listOf(path.map((s) => `“${data.facet[s.f].label}”`))}${path.length > 1 ? ", in this order" : ""}`;
  const reformatted = (d) => `- ${Handover.quoted(d.name)} is ${d.now} today, and would be ${d.then}. ${[d.gains, d.room, d.unsure].filter(Boolean).join(" ")}`.trim();
  const WAITS = "On slower storage than it needs";
  /** Why a file stays on the map of storage, by its value of "Right speed": for the lists, and in short. */
  const FITS = {
    "On the speed it needs": ["It is on storage as fast as it needs.", "on the speed they need"],
    "On faster storage than it needs": ["It is on faster storage than it needs, and can stay.", "on faster storage than they need, where they can stay"],
    "In the cloud, as fast as your internet": ["It is in the cloud.", "in the cloud"],
    "On a phone, with storage of its own": ["It is on a phone.", "on a phone"],
    "Can’t tell: speed of the drive not known": ["The speed of its drive isn’t known.", "on a drive whose speed isn’t known"],
  };
  let careIs = null;
  const needCare = () => (careIs ??= unpack("care").then((b) => new Uint8Array(b)));

  /** Why a file inside a picked folder stays, by the numbers of planInside. */
  const STAYS_INSIDE = { [Handover.NOT_SORTED]: "Nothing says where in its folder it would go.", [Handover.THERE_ALREADY]: "It is where it would go already.", [Handover.IN_ONE_PIECE]: "It belongs to a library, app, project or collection that stays in one piece.", [Handover.WITH_ANOTHER]: "It belongs with another file that stays." };
  const SHORTLY = { "It isn’t in a folder that was picked.": "outside the folders you picked", [STAYS_INSIDE[11]]: "that nothing sorts within their folder", [STAYS_INSIDE[12]]: "where they would go already", [STAYS_INSIDE[13]]: "in a library, app, project or collection that stays in one piece", [STAYS_INSIDE[14]]: "that belong with another file that stays", ...Object.fromEntries(Object.values(FITS)), "Most of the folder that it belongs to can stay.": "in a folder that can mostly stay", "This map changes drives, not where a file is.": "in the same folders as today", "It is generally downloadable.": "generally downloadable", "This map only adds copies.": "your own, which this map only copies", "This map has no place for it.": "not on this map" };
  const SAY = "Open organize-me-chosen-map.zip and read START HERE.md in it first. It says how my files are arranged today and how I want them to be. Before you change anything, tell me what you would do and in which order.";
  let futures = 0;
  async function showFuture() {
    drawing++;
    const turn = ++futures;
    const at = $("future");
    const m = mapOf(choice);
    const back = el("nav", { class: "views" }, el("button", { onclick: () => go({ path: null, zoom: [], map: -1 }) }, "All maps"),
      choice.inside ? null : el("button", { onclick: () => (choice.keeping ? openMap(about.maps.indexOf(m)) : go({ map: about.maps.indexOf(m), path: choice.path.map((s) => ({ ...s })), size: m.size ?? "size", zoom: m.in ?? [], once: everyCopy(choice.path) ? state.once : choice.once, names: choice.names })) }, "Look at this map again"));
    const top = [el("p", { class: "yours" }, "The future you chose"), el("h2", {}, m.name), el("p", { class: "motto" }, m.motto)];
    at.replaceChildren(back, ...top, el("p", { role: "status" }, "Working out what would be different…"));
    await new Promise((done) => setTimeout(done, 30));
    const d = await describe(choice);
    if (turn !== futures || !state.future) return;
    const { count: c, facts, p } = d;
    const copies = p.kind === "copies";
    const undecided = c.copies + c.openFiles;
    const row = (n, title, says) => (n ? el("li", {}, el("b", { class: "n" }, nf.format(n)), el("span", {}, el("b", {}, title), el("br"), says)) : null);
    const status = el("p", { role: "status", class: "soft" });
    const save = el("button", { class: "go", onclick: async () => {
      save.disabled = true;
      try {
        const size = await handOver(d, (text) => (status.textContent = text));
        status.textContent = `Saved with your downloads as organize-me-chosen-map.zip, ${bytes(size)}.`;
        next.hidden = false;
      } catch (e) {
        status.textContent = `This could not be saved: ${e.message}.`;
      }
      save.disabled = false;
    } }, "Save the description");
    const copied = el("button", { onclick: async () => {
      try {
        await navigator.clipboard.writeText(SAY);
        copied.textContent = "Copied";
      } catch {
        copied.textContent = "Couldn’t copy";
      }
      setTimeout(() => (copied.textContent = "Copy"), 1600);
    } }, "Copy");
    const next = el("section", { hidden: true }, el("h3", {}, "Hand it over"), el("p", {}, "Give the file to the assistant or person who will help you, and say:"), el("blockquote", {}, SAY), el("div", { class: "actions" }, copied),
      el("p", {}, "An assistant can only do this if it can reach the folders on your computer. A chat in a browser can read the description and plan with you, but not more."));
    at.replaceChildren(back, ...top,
      el("p", {}, "organize-me ends here. It has moved nothing and will move nothing. You can save a description of how your files are today and how you want them to be, and give it to whoever helps you with the rest."),
      el("section", {}, el("h3", {}, "What would be different"), el("ul", { class: "figures" },
        p.kind === "drives" ? row(m.future.drives.length, m.future.drives.length === 1 ? "drive would have another format" : "drives would have another format", "Formatting erases everything on a drive. First every file on it needs a copy elsewhere that was compared with the original.") : copies ? row(c.extra, c.extra === 1 ? "file would be copied once more" : "files would be copied once more", `${bytes(c.extraBytes)}. Nothing would be moved.`) : row(c.placed, `${c.placed === 1 ? "file" : "files"} would ${p.kind === "speeds" ? "be on another kind of storage" : "have a new place"}`, `${bytes(c.placedBytes)}${c.items ? `. Among them ${nf.format(c.items)} whole ${c.items === 1 ? "folder that stays" : "folders that stay"} in one piece` : ""}.`),
        row(undecided, undecided === 1 ? "file is not decided" : "files are not decided", [c.copies ? `${nf.format(c.copies)} further ${c.copies === 1 ? "copy" : "copies"} of files that the map shows once. One may be your only backup.` : "", c.openFiles ? `${nf.format(c.openFiles)} in ${nf.format(c.open)} ${c.open === 1 ? "library, app or project that belongs" : "libraries, apps or projects that belong"} together, but the map doesn’t show ${c.open === 1 ? "it" : "them"} in one place.` : ""].filter(Boolean).join(" ")),
        row(c.stays, c.stays === 1 ? "file would stay where it is" : "files would stay where they are", `${bytes(c.staysBytes)}${c.whys.size === 1 ? ", " : ". "}${[...c.whys].sort((a, b) => b[1] - a[1]).map(([why, n]) => `${c.whys.size === 1 ? "" : `${nf.format(n)} `}${SHORTLY[why]}`).join(", ")}.`),
        row(c.closed, c.closed === 1 ? "file is left out" : "files are left out", `They look like keys, saved logins, passwords, message databases or records about other people. ${facts.mail ? `${nf.format(facts.mail)} of them ${facts.mail === 1 ? "is a saved email" : "are saved emails"}. ` : ""}They stay where they are, and the description doesn’t name them.`))),
      choice.inside ? el("section", {}, el("h3", {}, "The folders you picked"), el("ul", { class: "picks" }, ...picks.map((x, k) => el("li", {}, el("span", {}, el("b", {}, folderNameOf(x.v)), `${x.only ? ", its loose files" : ""}: by ${groupedBy(x.path)}. ${files(p.counts[k])} would have another folder.`, el("br"), el("small", {}, shownPath(x.v))),
        el("button", { onclick: () => go({ map: -1, path: x.path.map((s) => ({ ...s })), size: "files", zoom: [folderStep(x)], names: x.names }) }, "Look"), el("button", { onclick: () => {
          picks = picks.filter((y) => y !== x);
          keepPicks();
          if (picks.length) return showFuture();
          choice = null;
          try {
            localStorage.removeItem(FUTURE);
          } catch {
            // nothing was kept
          }
          go({ path: null, zoom: [], map: -1 });
        } }, "Leave as today")))), el("p", {}, "To change more folders, go back to all maps, or open any folder on “Where they are now”.")) : "",
      p.kind === "drives" ? el("section", {}, el("h3", {}, "The drives"), el("ul", { class: "unknown" }, ...facts.drives.map((x) => el("li", {}, x.slice(2).replaceAll("`", ""))))) : "",
      el("section", { class: "keep" }, el("h3", {}, "Save it"),
        el("p", {}, el("b", {}, "The description is private. "), "It holds the names and folders of your files, and whoever gets it can read them. It stays on this computer until you pass it on. An assistant such as Claude, Gemini or ChatGPT gets everything in it."),
        el("p", {}, "It is one ZIP file with a short summary to read first and lists of every file, today and then."),
        el("div", { class: "actions" }, save), status), next,
      el("section", {}, el("h3", {}, "What isn’t known, or only suggested"), el("ul", { class: "unknown" }, ...facts.unknown.map((x) => el("li", {}, x.replaceAll("`", ""))))));
    scrollTo(0, 0);
  }

  /** Writes both states into one file among the downloads. Returns its size. */
  async function handOver({ facts, p, ctx }, say) {
    const counted = data.n + p.items.length + (p.extra?.length ?? 0);
    const listed = new Set();
    let rows = 0;
    // The lists come first, because the summary names them. In the ZIP file the order makes no difference.
    function* entries() {
      for (const x of Handover.lists(data, p, ctx)) {
        listed.add(x.name);
        rows += x.rows;
        yield x;
      }
      yield { name: Handover.START, text: Handover.readMe({ ...facts, names: [...listed] }) };
    }
    const parts = await Handover.zip(entries(), new Date(), () => {
      say(`Writing the lists, ${percent(Math.min(0.99, rows / counted))}…`);
      return new Promise((done) => setTimeout(done));
    });
    const blob = new Blob(parts, { type: "application/zip" });
    const link = el("a", { href: URL.createObjectURL(blob), download: "organize-me-chosen-map.zip" });
    document.body.append(link);
    link.click();
    setTimeout(() => (URL.revokeObjectURL(link.href), link.remove()), 60000);
    return blob.size;
  }

  // ---------- start ----------

  function show() {
    $("aside").hidden = !state.aside;
    const other = state.aside || state.covered || state.works || state.future;
    $("theirs").checked = state.theirs;
    $("whole").checked = state.whole;
    $("whole").parentElement.hidden = !measured || (state.path && !!about.maps[state.map]?.reformat) || (state.path ? !wholeFits(state.path, state.size, state.zoom) : !!state.at);
    use(state.keeping ? null : state.path, state.zoom);
    $("once").parentElement.hidden = state.keeping || everyCopy(state.path, state.zoom); // these show every copy
    $("keeping").hidden = !state.keeping;
    $("works").hidden = !state.works;
    $("future").hidden = !state.future;
    document.body.classList.toggle("chosen", !!state.future); // the figures at the top belong to the map that was open
    drawChoose();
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
    else if (state.future) showFuture();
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
      if (state.aside || state.covered || state.works || state.future) return;
      if (state.keeping) keeping.resize();
      else if (state.path) drawBoxes();
      else if (width !== innerWidth) showGallery();
      width = innerWidth;
    }, 120);
  });

  document.title = about.title;
  $("title").textContent = about.title;
  $("invented").hidden = !about.invented;
  if (about.owned) {
    $("owned").hidden = false;
    $("owned").querySelector("summary").append(el("b", {}, "Owned: "), about.owned.owned.join(", ") || "nothing yet", el("br"), el("b", {}, "Rented: "), about.owned.rented);
    $("owned").querySelector("ul").append(...about.owned.more.map((line) => el("li", {}, line)));
  }
  load().then(
    async () => {
      nameMaps();
      await keeping?.load();
      try {
        state.theirs = localStorage.getItem(`organize-me hides ${about.aside.inventory}`) !== "yes";
        state.plain = localStorage.getItem(`organize-me without pictures ${about.aside.inventory}`) === "yes";
        state.whole = localStorage.getItem(`organize-me without free space ${about.aside.inventory}`) !== "yes";
      } catch {
        state.theirs = true;
      }
      recall();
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
