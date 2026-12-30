/**
 * The map of originals, backup and curated selection: three frames side by side. Every row is one copy of a file, one that exists, one that
 * is there by name and size only, or one that is only suggested. keeping.py laid the copies out; `rowsOf`, `tally` and `squash` touch no page.
 */
const Keeping = (() => {
  const [THERE, LIKELY, PLANNED] = [0, 1, 2];
  const NAMES = ["Originals", "Backup", "Curated selection"];

  /** The copies to draw, after what was added to the selection or taken out of it: `picks` has "in" or "out" for a file. `origin` gives the original of a copy. */
  function rowsOf(base, picks, added, curated, origin = (f) => f) {
    const inside = (v) => {
      while (v && v !== curated) v = base.parents[v];
      return v === curated;
    };
    const at = [];
    const has = new Set();
    for (let i = 0; i < base.files.length; i++) {
      const f = origin(base.files[i]);
      if (picks.size && picks.has(f) && inside(base.spots[i])) {
        if (picks.get(f) === "out") continue;
        has.add(f);
      }
      at.push(i);
    }
    const more = [...picks].filter(([f, answer]) => answer === "in" && !has.has(f)).map(([f]) => f);
    return {
      n: at.length + more.length,
      files: Uint32Array.from([...at.map((i) => base.files[i]), ...more]),
      spots: Uint32Array.from([...at.map((i) => base.spots[i]), ...more.map(() => added)]),
      states: Uint8Array.from([...at.map((i) => base.states[i]), ...more.map(() => PLANNED)]),
      safe: Uint8Array.from([...at.map((i) => base.safe[i]), ...more.map(() => 0)]),
    };
  }

  /** For every value of the tree, how many of the kept rows in it are in each state: [there, likely, planned], for all inside it and for its own alone. */
  function tally(rows, parents, keep) {
    const all = parents.map(() => [0, 0, 0]);
    for (let i = 0; i < rows.n; i++) if (!keep || keep[i]) all[rows.spots[i]][rows.states[i]]++;
    const own = all.map((x) => [...x]);
    for (let v = parents.length - 1; v > 0; v--) if (parents[v]) for (let s = 0; s < 3; s++) all[parents[v]][s] += all[v][s];
    return { all, own };
  }
  /** For each drive with known room: the bytes of its listed files here, and what the suggested copies would take in whole blocks. `drive` gives the drive of a row, or nothing for a row that doesn’t count. */
  function roomsOf(rows, sizes, rooms, drive) {
    const at = new Map(rooms.map((r) => [r.name, { ...r, files: 0, coming: 0 }]));
    for (let i = 0; i < rows.n; i++) {
      const r = at.get(drive(rows.spots[i], rows.states[i] === PLANNED));
      if (!r) continue;
      if (rows.states[i] === PLANNED) r.coming += Math.ceil(sizes[i] / r.block) * r.block;
      else r.files += sizes[i];
    }
    return [...at.values()];
  }
  const sum = (a, b) => a.map((x, i) => x + b[i]);
  function countsOf(g, t) {
    if (g.more) return g.more.map((k) => countsOf(k, t)).reduce(sum);
    return g.only ? t.own[g.v] : t.all[g.v];
  }
  const kindOf = ([there, likely, planned]) => (planned && !there && !likely ? "planned" : likely > there + planned ? "likely" : "there");

  /** A folder that holds only one other folder says little by itself, so the two become one box with both names. */
  function squash(g, name) {
    const kids = g.kids.map((k) => {
      let title = name(k);
      while (k.kids.length === 1 && !k.kids[0].only) {
        k = k.kids[0];
        title = `${title} / ${name(k)}`;
      }
      return { ...squash(k, name), title };
    });
    return { ...g, kids };
  }

  function start(ctx) {
    const { el, data, about, E, nf, files, bytes, year, mix, hues, names, needNames } = ctx;
    const info = about.keeping;
    const view = document.getElementById("keeping");
    const $ = (q) => view.querySelector(q);
    const [ORIGINALS, BACKUP, CURATED] = info.sections;
    const store = `organize-me selection ${about.aside.inventory}`;
    const built = new Map(info.picks);
    const whys = new Map(info.whys);
    let base = null;
    let originals = null; // by content: a choice is about a file with all its copies
    const content = (f) => data.sets[f] || -f - 1;
    const origin = (f) => originals.get(content(f)) ?? f;
    let picks = new Map(); // this page's own choices; null takes back one from before
    let rows = null;
    let whole = null; // the copies as the engine reads them
    let size = "size";
    let zoom = 0;
    let chosen = null;
    let shown = new Map();
    let counts = null;
    let drawn = [];

    async function load() {
      const { names: spots, parents } = JSON.parse(await ctx.text("kept-tree"));
      const Codes = { Uint8Array, Uint16Array, Uint32Array }[info.array];
      base = { names: spots, parents, files: new Uint32Array(await ctx.unpack("kept-files")), spots: new Codes(await ctx.unpack("kept-spots")), states: new Uint8Array(await ctx.unpack("kept-states")), safe: new Uint8Array(await ctx.unpack("kept-safe")) };
      facet = E.prepareFacet({ id: "spot", names: spots, parent: parents, code: null });
      const top = parents.map(() => 0);
      for (let v = 1; v < parents.length; v++) top[v] = parents[v] ? top[parents[v]] : v;
      originals = new Map();
      for (let i = 0; i < base.files.length; i++) if (top[base.spots[i]] === ORIGINALS) originals.set(content(base.files[i]), base.files[i]);
      let old = [];
      try {
        old = JSON.parse(localStorage.getItem(store) ?? "[]");
      } catch {
        kept = false;
      }
      if (old.length) {
        await needNames();
        const wanted = new Map(old.map((p) => [JSON.stringify([p.root, p.folder, p.name]), p.answer]));
        for (let i = 0; i < data.n; i++) {
          const p = placeOf(i);
          const answer = wanted.get(JSON.stringify([p.root, p.folder, p.name]));
          if (answer !== undefined && (built.get(origin(i)) ?? null) !== answer) picks.set(origin(i), answer);
        }
      }
      lay();
    }
    let facet = null;
    let kept = true;

    function placeOf(i) {
      const [root, ...rest] = E.valuePath(data.facet.where, data.facet.where.code[i]);
      return { root: about.aside.roots[root], folder: rest.join("/"), name: names()[i] };
    }
    function lay() {
      rows = rowsOf(base, new Map([...built, ...picks].filter(([, a]) => a)), info.added, CURATED, origin);
      const of = (column, Kind) => Kind.from(rows.files, (f) => column[f]);
      facet.code = rows.spots;
      whole = { n: rows.n, size: of(data.size, Float64Array), day: of(data.day, Int32Array), whose: of(data.whose, Uint8Array), copies: new Uint16Array(rows.n), sets: new Uint8Array(rows.n), rank: new Uint8Array(rows.n), once: false, facet: { spot: facet } };
      slots = null;
    }

    // ---------- what is drawn ----------

    /** The rows in one value, of the files that the search and the tick boxes leave. */
    function inside(v, every) {
      const seen = new Uint8Array(rows.n);
      for (let i = 0; i < rows.n; i++) seen[i] = every[rows.files[i]];
      return v ? E.rowsInside(whole, [{ f: "spot", v }], seen) : seen;
    }
    const nameOf = (g) => (g.row != null ? (names() ? names()[rows.files[g.row]] : "…") : g.more ? `${nf.format(g.more.length)} more` : g.only ? "Files directly in it" : base.names[g.v]);
    const title = (g) => g.title ?? nameOf(g);
    function treeOf(v, every, by, most = 30, least = 0.003) {
      const keep = inside(v, every);
      const root = E.group(whole, [{ f: "spot", d: Math.max(3, 5 - facet.depth[E.sharedValue(facet, keep)]) }], by, keep);
      const cut = root.kids.length ? E.fold(squash(root, nameOf), most, least) : E.filesAsBoxes(whole, root, keep, by, 80);
      return { root: cut, keep };
    }

    /** A folder has one colour in all three frames, by its name, so that the eye finds its copies. */
    let slots = null;
    function colourOf(v) {
      if (!slots) {
        const sums = new Map();
        for (let i = 0; i < rows.n; i++) {
          const key = topic(rows.spots[i]);
          sums.set(key, (sums.get(key) ?? 0) + whole.size[i]);
        }
        slots = new Map([...sums].sort((a, b) => b[1] - a[1]).map(([k], i) => [k, i]));
      }
      const all = hues();
      return all[(slots.get(topic(v)) ?? 0) % all.length];
    }
    const topics = new Map();
    function topic(v) {
      if (!topics.has(v)) {
        const path = E.valuePath(facet, v).slice(2).filter((n) => n !== info.waiting && !(n.startsWith("From ") && info.drives.includes(n.slice(5))));
        topics.set(v, path[0] ?? E.valuePath(facet, v)[1] ?? "");
      }
      return topics.get(v);
    }
    const spotOf = (g) => (g.row != null ? rows.spots[g.row] : g.more ? facet.parent[g.more[0].v] : g.v);
    const kind = (g, t) => (g.row != null ? ["there", "likely", "planned"][rows.states[g.row]] : kindOf(countsOf(g, t)));
    const isDrive = (g) => g.row == null && !g.more && facet.depth[g.v] === 2;
    const fill = (g, open, how) => (how === "planned" || isDrive(g) ? mix(null, how === "planned" ? 0.16 : 0.3) : mix(colourOf(spotOf(g)), (open ? 0.5 : 0.36) * (how === "likely" ? 0.6 : 1)));

    // ---------- numbers ----------

    function figures(every) {
      const out = { files: 0, bytes: 0, sure: 0, likely: 0, missing: 0, room: 0, chosen: 0, chosenBytes: 0, planned: 0 };
      const up = (v) => {
        while (facet.parent[v]) v = facet.parent[v];
        return v;
      };
      const tops = base.names.map((_, v) => up(v));
      for (let i = 0; i < rows.n; i++) {
        if (!every[rows.files[i]]) continue;
        const [top, b] = [tops[rows.spots[i]], whole.size[i]];
        if (top === ORIGINALS) {
          out.files++;
          out.bytes += b;
          if (rows.safe[i]) out[rows.safe[i] === 1 ? "likely" : "sure"]++;
          else {
            out.missing++;
            out.room += b;
          }
        } else if (top === CURATED) {
          out.chosen++;
          out.chosenBytes += b;
          if (rows.states[i] === PLANNED) out.planned++;
        }
      }
      return out;
    }
    const drivesIn = (v) => [...new Set([...rows.spots].map((s) => E.valuePath(facet, s)).filter((p) => p[0] === base.names[v]).map((p) => p[1]))];
    const list = (some) => (some.length < 2 ? some.join("") : `${some.slice(0, -1).join(", ")} and ${some.at(-1)}`);
    function captions(f) {
      const on = drivesIn(ORIGINALS);
      const have = f.sure + f.likely;
      const lone = drivesIn(BACKUP);
      const to = lone.length === 1 && lone[0] === info.second ? "a drive that isn’t listed here yet" : list(lone);
      const real = f.chosen - f.planned;
      return [
        [`${files(f.files)}, ${bytes(f.bytes)}`, `on ${list(on)}`],
        [f.missing ? (have ? `${nf.format(have)} of ${nf.format(f.files)} are on a second drive` : "Nothing is on a second drive yet") : "Every file is on a second drive", f.files ? `on ${to}${f.missing ? ". Gray boxes are only suggested" : ""}` : ""],
        [`${files(f.chosen)}, ${bytes(f.chosenBytes)}`, real ? `${nf.format(real)} there${f.planned ? `, ${nf.format(f.planned)} suggested` : ""}, on ${list(drivesIn(CURATED))}` : `Only suggested, on ${info.home === info.second ? "the second drive" : info.home}`],
      ];
    }

    /** Bars as long as the drives are large: what is on them, and whether the missing copies would fit. */
    /** The selection is small, so only suggested backups count as copies to come. */
    const driveOf = (v, planned) => (planned && ups(v)[0] !== BACKUP ? null : base.names[ups(v)[1]]);
    const allRooms = () => roomsOf(rows, whole.size, info.rooms, driveOf);
    /** The drives on which backups are suggested. */
    function targets() {
      const out = new Set();
      for (let i = 0; i < rows.n; i++) if (rows.states[i] === PLANNED) out.add(driveOf(rows.spots[i], true));
      return [...out].filter(Boolean);
    }
    function rooms() {
      const all = allRooms();
      const most = Math.max(...all.map((r) => r.total), 1);
      const row = (r) => {
        const fits = r.coming <= r.free;
        const parts = [["files", Math.min(r.files, r.total - r.free)], ["other", Math.max(0, r.total - r.free - r.files)], ["planned", Math.min(r.coming, r.free)], ["free", Math.max(0, r.free - r.coming)]];
        const bar = el("div", { class: "bar-of", "aria-hidden": "true" }, ...parts.filter(([, n]) => n > 0).map(([name, n]) => {
          const part = el("i", { class: name });
          part.style.flex = `${n} 1 0`;
          return part;
        }));
        bar.style.width = `${(r.total / most) * 100}%`;
        return el("li", {}, el("div", {}, el("b", {}, r.name), ` ${bytes(r.free)} free of ${bytes(r.total)}. `, r.coming ? (fits ? `The suggested copies need ${bytes(r.coming)}, so they fit.` : `The suggested copies need ${bytes(r.coming)}, which is more than is free.`) : ""), bar);
      };
      const second = () => {
        if (!targets().includes(info.second)) return "";
        let need = 0;
        for (let i = 0; i < rows.n; i++) if (rows.states[i] === PLANNED && driveOf(rows.spots[i], true) === info.second) need += whole.size[i];
        const bar = el("div", { class: "bar-of planned", "aria-hidden": "true" });
        bar.style.width = `${Math.min(100, (need / most) * 100)}%`;
        return el("li", {}, el("div", {}, el("b", {}, info.second), ` isn’t listed here yet. It would need at least ${bytes(need)} free.`), bar);
      };
      const days = [...new Set(info.rooms.map((r) => r.day))].sort();
      const at = $(".rooms");
      at.hidden = !!zoom || !all.length || !ctx.whole();
      if (!at.hidden) at.replaceChildren(el("h2", {}, "Room on your drives"), el("ul", {}, ...all.sort((a, b) => b.total - a.total).map(row), second()),
        el("p", { class: "soft" }, `Blue is your files on this map, dashed is room for suggested copies, white is free, and the rest is everything else in use. Measured on ${days.map(ctx.dayName).join(" and ")}.`));
    }

    // ---------- the card in the gallery ----------

    function card(canvas, fit, every) {
      const [w, h] = [canvas.clientWidth, canvas.clientHeight];
      const scale = Math.max(1, devicePixelRatio || 1);
      canvas.width = w * scale;
      canvas.height = h * scale;
      const c = canvas.getContext("2d");
      c.scale(scale, scale);
      c.textBaseline = "top";
      const { fontFamily, color } = getComputedStyle(document.body);
      const parts = [0.4, 0.4, 0.2];
      let x = 0;
      info.sections.forEach((v, k) => {
        const width = parts[k] * (w - 12);
        const { root, keep } = treeOf(v, every, v === CURATED ? "files" : "size", 14, 0.008);
        const t = tally(rows, base.parents, keep);
        c.fillStyle = color;
        c.font = `600 11px ${fontFamily}`;
        c.fillText(k === 2 ? "Curated" : NAMES[k], x + 3, 5, width);
        const room = withBlock(v, width, h - 21, 22);
        if (room.block) ctx.paintBlock(c, room.block, { x, y: 21 + room.h + 3, w: width, h: h - 24 - room.h });
        for (const b of E.layout(root, { x, y: 21, w: width, h: room.h }, { gap: 1.5, head: 14 })) {
          const how = kind(b.g, t);
          if (how === "planned") {
            c.fillStyle = fill(b.g, b.open, how);
            c.fillRect(b.x, b.y, b.w, b.h);
            c.setLineDash([3, 2]);
            c.strokeStyle = mix(null, 0.6);
            c.strokeRect(b.x + 0.5, b.y + 0.5, b.w - 1, b.h - 1);
          } else {
            c.fillStyle = fill(b.g, b.open, how);
            c.fillRect(b.x, b.y, b.w, b.h);
          }
          const words = title(b.g);
          c.font = `600 10.5px ${fontFamily}`;
          if (b.w < 34 || b.h < 15 || (b.open && !b.head) || c.measureText(words).width > b.w - 8) continue;
          c.fillStyle = color;
          c.globalAlpha = how === "planned" ? 0.65 : 1;
          c.fillText(words, b.x + 4, b.y + 3);
          c.globalAlpha = 1;
        }
        x += width + 6;
      });
      const f = figures(every);
      fit.textContent = f.files ? `${f.missing ? `${nf.format(f.sure + f.likely)} of ${nf.format(f.files)} files are` : "Every file is"} on a second drive. ${nf.format(f.chosen - f.planned)} files are in a selection, and ${nf.format(f.planned)} are suggested.` : "No files match.";
    }

    // ---------- the view ----------

    /** What is generally downloadable needs no backup. It stays in sight as one block under the originals. */
    function withBlock(k, w, h, least = 46) {
      const block = k === ORIGINALS && !zoom ? ctx.block() : null;
      return block && block.files ? { block, h: h - Math.max(least, Math.round(h * ctx.shareOf(block, size))) - 4 } : { h };
    }
    function draw(at) {
      if (at !== undefined) zoom = at;
      chosen = null; // its box belongs to the drawing before
      $(".maps").replaceChildren(...ctx.tabs());
      $(".says").textContent = "What it would look like with every file on two drives and your best work once more. Colored boxes are copies that exist, gray ones are only a suggestion. organize-me never copies, moves or deletes a file.";
      const path = zoom ? [...ups(zoom)] : [];
      $(".crumbs").replaceChildren(zoom ? el("button", { onclick: () => ctx.go(0) }, "All three") : el("strong", {}, "All three"), ...path.flatMap((v, i) => ["›", i === path.length - 1 ? el("strong", {}, base.names[v]) : el("button", { onclick: () => ctx.go(v) }, base.names[v])]));
      const likely = rows.states.includes(LIKELY);
      $(".legend").replaceChildren(el("span", {}, el("i", {}), "exists"), likely ? el("span", { title: "Google Drive gives no fingerprints, so these copies were found by name and size only" }, el("i", { class: "likely" }), "exists, going by name and size") : "", el("span", {}, el("i", { class: "planned" }), "suggested"));
      $(".choice").replaceChildren("Size", ...[["size", "Bytes"], ["files", "Number of files"]].map(([id, name]) => el("button", { "aria-pressed": String(size === id), onclick: () => ((size = id), draw()) }, name)));
      saving();
      const every = ctx.every();
      const captionsNow = captions(figures(every));
      const sections = zoom ? [zoom] : info.sections;
      $(".sections").className = `sections${zoom ? " one" : ""}`;
      const frames = sections.map((v, k) => {
        const frame = el("div", { class: "frame", role: "group", "aria-label": base.names[v] });
        const head = zoom ? null : [el("h2", {}, NAMES[k]), el("p", {}, captionsNow[k][0]), el("p", { class: "soft" }, captionsNow[k][1])];
        return { v, frame, node: el("section", {}, ...(head ? [el("div", {}, ...head)] : []), frame) };
      });
      $(".sections").replaceChildren(...frames.map((f) => f.node));
      drawn = frames.map(({ v, frame }) => ({ v, frame, ...treeOf(v, every, by(v)) }));
      const all = new Uint8Array(rows.n);
      for (const { keep } of drawn) for (let i = 0; i < rows.n; i++) all[i] |= keep[i];
      counts = tally(rows, base.parents, all);
      rooms();
      place();
      panel();
      if (!names() && drawn.some((d) => d.root.kids.some((k) => k.row != null))) needNames().then(() => view.hidden || (place(), panel()));
    }
    /** A few letters would vanish beside photos, so the selection is drawn by the number of files until someone looks inside. */
    const by = (v) => (v === CURATED && !zoom ? "files" : size);
    const ups = (v) => {
      const out = [];
      for (; v; v = facet.parent[v]) out.unshift(v);
      return out;
    };

    function place() {
      shown = new Map();
      let id = 0;
      for (const { v, frame, root } of drawn) {
        const { block, h } = withBlock(v, frame.clientWidth, frame.clientHeight);
        const link = (g) => g.kids.forEach((k) => ((k.up = g), link(k)));
        link(root);
        const boxes = E.layout(root, { x: 0, y: 0, w: frame.clientWidth, h });
        frame.replaceChildren(...(block ? [ctx.blockBox(block, { x: 1, y: h + 3, w: frame.clientWidth - 2, h: frame.clientHeight - h - 4 }, size)] : []), ...(boxes.length ? boxes.map((b) => {
          const how = kind(b.g, counts);
          const words = title(b.g);
          const node = el("div", { role: "button", class: `box ${how}${isDrive(b.g) ? " drive" : ""}${b.open ? " open" : ""}${b.g === chosen ? " on" : ""}`, "data-id": ++id, "aria-label": `${words}: ${files(b.g.files)}, ${bytes(b.g.bytes)}${how === "planned" ? ", only suggested" : ""}` });
          node.style.cssText = `left:${b.x}px;top:${b.y}px;width:${b.w}px;height:${b.h}px;${how === "planned" ? "" : `background-color:${fill(b.g, b.open, how)}`}`;
          node.tabIndex = b.w * b.h > 900 ? 0 : -1;
          const room = b.open ? b.head > 0 : b.w > 34 && b.h > 19 && (b.w > 74 || words.length * 8.6 + 10 < b.w);
          if (room) node.append(el("b", {}, words), ...(!b.open && b.h > 52 && b.w > 74 ? [el("i", {}, size === "files" ? files(b.g.files) : bytes(b.g.bytes))] : []));
          shown.set(String(id), { g: b.g, node });
          return node;
        }) : [el("p", { class: "empty" }, v === CURATED ? "No file has signs of a lot of work or of praise yet. Click files or folders in the originals to add them." : "No files here.")]));
      }
    }

    const boxAt = (e) => shown.get(e.target.closest?.(".box")?.dataset.id)?.g;
    const canOpen = (g) => g.row == null && g.files > 1 && !(g.only && g.v === zoom);
    const open = (g) => canOpen(g) && ctx.go(g.more ? facet.parent[g.more[0].v] : g.v);
    function choose(g) {
      chosen = chosen === g ? null : g;
      for (const x of shown.values()) x.node.classList.toggle("on", x.g === chosen);
      panel();
    }
    $(".sections").addEventListener("click", (e) => {
      const g = boxAt(e);
      if (g && e.detail < 2) choose(g);
    });
    $(".sections").addEventListener("dblclick", (e) => {
      const g = boxAt(e);
      if (g) open(g);
    });
    $(".sections").addEventListener("keydown", (e) => {
      const g = boxAt(e);
      if (!g || (e.key !== "Enter" && e.key !== " ")) return;
      e.preventDefault();
      e.key === "Enter" && canOpen(g) ? open(g) : choose(g);
    });

    // ---------- the selection: add and take out ----------

    function pick(list, answer) {
      for (const i of list) (built.get(i) ?? null) === answer ? picks.delete(i) : picks.set(i, answer);
      needNames().then(() => {
        try {
          localStorage.setItem(store, JSON.stringify(selection()));
        } catch {
          kept = false;
        }
        chosen = null;
        lay();
        draw();
      });
    }
    const selection = () => [...picks].map(([i, answer]) => ({ ...placeOf(i), answer }));
    function saving(said) {
      const bar = $(".saving");
      bar.hidden = !picks.size;
      if (!picks.size) return;
      bar.replaceChildren(el("span", {}, said || `${kept ? "Your choices are kept in this browser." : "This browser doesn’t keep your choices, so save them before you close the page."} Save them for Claude, so that new maps have them too.`),
        el("button", { class: "go", onclick: () => saving(ctx.save()) }, "Save for Claude"));
    }

    // ---------- what is in a box ----------

    function rowsIn(g) {
      if (g.row != null) return [g.row];
      const keep = drawn.find((d) => {
        let top = g;
        while (top.up) top = top.up;
        return d.root === top;
      }).keep;
      const out = [];
      const some = g.more ? g.more.map((k) => E.stepFor(k)) : [E.stepFor({ ...g, f: "spot" })];
      for (const s of some) {
        const ok = E.rowsInside(whole, [{ ...s, f: "spot" }], keep);
        for (let i = 0; i < rows.n; i++) if (ok[i]) out.push(i);
      }
      return out;
    }
    const sectionOf = (g) => ups(spotOf(g))[0];
    const maskOf = (some) => {
      const m = new Uint8Array(data.n);
      for (const i of some) m[rows.files[i]] = 1;
      return m;
    };

    /** Whether the drives on which copies are suggested have room for them; nothing when one of them wasn't measured. */
    function fits() {
      const all = allRooms().filter((r) => r.coming);
      const to = targets();
      if (!to.length || !to.every((d) => all.some((r) => r.name === d))) return "";
      const small = all.filter((r) => r.coming > r.free).map((r) => r.name);
      return small.length ? ` There isn’t enough free space for that on ${list(small)}.` : ` There is room for that on ${list(to)}.`;
    }
    function summary() {
      const f = figures(ctx.every());
      const out = [el("h2", {}, "Is every file on two drives?"), el("p", { class: "soft" }, "This is about files that you couldn’t simply download again. The others need no backup.")];
      if (f.missing) {
        out.push(el("p", {}, `${nf.format(f.missing)} of ${nf.format(f.files)} files are on one drive only. If it broke, they would be lost. A second copy of them takes ${bytes(f.room)}.${fits()}`));
      } else if (f.files) out.push(el("p", {}, "Yes, as far as the listed folders show."));
      if (f.likely) out.push(el("p", {}, `${files(f.likely)} ${f.likely === 1 ? "has its" : "have their"} second copy in ${list(info.clouds)}, found by name and size only. That is likely, not proven.`));
      const notes = [];
      if (info.spare) notes.push(`${nf.format(info.spare)} more ${info.spare === 1 ? "copy lies" : "copies lie"} on a drive that has the file already. They don’t help if that drive breaks, so they are not drawn.`);
      for (const [a, b] of info.unsure) notes.push(`organize-me can’t tell whether ${a} and ${b} are one disk, so it counts them as one.`);
      if (f.missing) {
        const unknown = targets().filter((d) => d !== info.second && !info.rooms.some((r) => r.name === d));
        if (unknown.length) notes.push(`How much room is left on ${list(unknown)} isn’t known here.`);
      }
      if (info.full.length) notes.push(`The missing copies need more room than is free on ${list(info.full)}, so another drive is suggested for them.`);
      out.push(el("section", {}, el("h3", {}, "The curated selection"), el("p", {}, "Finished work with a lot behind it, and what was published, praised or set apart. Click a file to see why it was picked, then keep it or take it out. You can add any file or folder from the originals.")));
      if (notes.length) out.push(el("section", {}, el("h3", {}, "Good to know"), ...notes.map((n) => el("p", {}, n))));
      out.push(el("p", { class: "soft" }, "Each frame is filled to its own scale, and the selection goes by the number of files. So compare the numbers above them, not the frames."));
      return out;
    }

    async function panel() {
      const g = chosen;
      const at = $(".panel");
      if (!g) {
        if (!zoom) return at.replaceChildren(...summary());
        at.replaceChildren(el("h2", {}, base.names[zoom]), el("p", { class: "soft" }, "Click a box to see what it holds. Double-click it to look inside."));
        return;
      }
      await needNames();
      if (g !== chosen) return;
      const some = rowsIn(g);
      const [there, likely, planned] = countsOfRows(some);
      const top = sectionOf(g);
      const parts = [el("div", {}, el("h2", {}, title(g)), el("p", { class: "soft" }, `${files(some.length)}, ${bytes(g.bytes)}${g.from > g.to ? "" : `, ${year(g.from) === year(g.to) ? year(g.from) : `${year(g.from)} to ${year(g.to)}`}`}`))];
      const n = some.length;
      const part = (x) => (x === n ? (n === 1 ? "It is" : "All are") : `${nf.format(x)} ${x === 1 ? "is" : "are"}`);
      if (top === ORIGINALS) {
        const safe = [0, 0, 0];
        for (const i of some) safe[rows.safe[i]]++;
        parts.push(el("p", {}, [safe[2] ? `${part(safe[2])} on a second drive.` : "", safe[1] ? `${part(safe[1])} probably on a second drive, by name and size.` : "", safe[0] ? `${part(safe[0])} on this drive only.` : ""].filter(Boolean).join(" ")));
      } else {
        const says = [there ? `${part(there)} there now.` : "", likely ? `${part(likely)} there, going by name and size.` : "", planned ? `${n === planned ? (n === 1 ? "This copy is" : "These copies are") : `${nf.format(planned)} ${planned === 1 ? "is" : "are"}`} only suggested.` : ""];
        parts.push(el("p", {}, says.filter(Boolean).join(" ")));
      }
      const why = n === 1 && top !== BACKUP ? (whys.get(rows.files[some[0]]) ?? whys.get(origin(rows.files[some[0]]))) : null;
      if (why) parts.push(el("section", {}, el("h3", {}, top === CURATED ? "Why it is here" : "What speaks for it"), el("p", {}, why)));
      const own = [...new Set(some.map((i) => origin(rows.files[i])))].filter((f) => !data.bundled[f]);
      const inNow = new Set();
      for (let i = 0; i < rows.n; i++) if (ups(rows.spots[i])[0] === CURATED) inNow.add(origin(rows.files[i]));
      const out = own.filter((f) => !inNow.has(f));
      const back = own.filter((f) => inNow.has(f));
      parts.push(el("div", { class: "actions" }, canOpen(g) ? el("button", { class: "go", onclick: () => open(g) }, "Look inside") : null,
        top === ORIGINALS && out.length ? el("button", { onclick: () => pick(out, "in") }, `Add ${out.length === 1 ? "it" : nf.format(out.length)} to the selection`) : null,
        top !== BACKUP && back.length ? el("button", { onclick: () => pick(back, "out") }, `Take ${back.length === 1 ? "it" : nf.format(back.length)} out of the selection`) : null));
      const isThere = some.filter((i) => rows.states[i] !== PLANNED);
      const wished = some.filter((i) => rows.states[i] === PLANNED);
      if (isThere.length) parts.push(el("section", {}, el("h3", {}, "Where they are now"), ctx.folderList(E.foldersOf(data, maskOf(isThere)))));
      if (wished.length) parts.push(el("section", {}, el("h3", {}, "Would be copied from"), ctx.folderList(E.foldersOf(data, maskOf(wished)))));
      if (n === 1 && data.copies[rows.files[some[0]]] > 1) parts.push(el("section", {}, el("h3", {}, "All its copies"), ctx.folderList(E.foldersOf(data, E.withCopies(data, maskOf(some), new Uint8Array(data.n).fill(1)), 20))));
      if (n > 1 && top === CURATED) parts.push(el("section", {}, el("h3", {}, "Why these files"), el("ul", {}, ...some.slice(0, 40).map((i) => el("li", { title: ctx.shownPath(data.facet.where.code[rows.files[i]]) }, el("span", {}, el("b", {}, names()[rows.files[i]]), el("br"), whys.get(rows.files[i]) ?? ""))))));
      else if (n > 1) parts.push(el("section", {}, el("h3", {}, "The largest files"), el("ul", {}, ...[...some].sort((a, b) => whole.size[b] - whole.size[a]).slice(0, 12).map((i) => el("li", { title: ctx.shownPath(data.facet.where.code[rows.files[i]]) }, el("span", {}, names()[rows.files[i]]), el("small", {}, bytes(whole.size[i])))))));
      at.replaceChildren(...parts);
      at.scrollTop = 0;
    }
    const countsOfRows = (some) => {
      const out = [0, 0, 0];
      for (const i of some) out[rows.states[i]]++;
      return out;
    };

    return {
      load, card, draw, selection,
      resize: () => place(),
      /** The colours and who made a file can change while the page is open. */
      changed: () => lay(),
      /** A place in the map as names, for the page's address, and back. */
      namesOf: (v) => (v ? E.valuePath(facet, v) : []),
      find: (path) => Math.max(0, E.findValue(facet, path)),
    };
  }

  return { rowsOf, roomsOf, tally, squash, kindOf, start };
})();
if (typeof module !== "undefined") module.exports = Keeping;
