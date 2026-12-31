/**
 * What makes a map easy to grasp before anyone reads the map itself: a title, a motto and a sentence for a path that nobody named, and a small picture of the
 * idea, drawn from the person's own files. The first part touches no page, so the tests run it as it is.
 */
const Telling = (() => {
  const E = typeof Engine === "undefined" ? require("./engine.js") : Engine;
  const FOLDERS = 4; // rows of a picture
  const SHEETS = 5; // files that a row shows

  /** What one folder of a level stands for. */
  const ONE = { when: "year", kind: "kind of file", where: "folder of today", role: "state, such as final or draft", work: "piece of work", kept: "place that has a copy", times: "number of copies", type: "kind of document", person: "person", place: "place", project: "project", event: "event", pace: "speed that files need", speed: "speed of storage", fit: "answer to whether the speed is right", format: "file system" };
  const TITLE = { when: "Year by year", kind: "Like with like", person: "Person by person", place: "Place by place", event: "Event by event", project: "Project by project", type: "What each thing is", where: "Today’s folders" };
  const MOTTO = {
    when: "Your files as a diary.",
    kind: "Photos with photos, papers with papers.",
    person: "Everyone gets a shelf.",
    place: "Where in the world was it?",
    event: "The days you would tell someone about.",
    project: "One box for each thing you set out to do.",
    type: "Sorted by what you would call it.",
    where: "What you have now, seen another way.",
    role: "What is done, and what isn’t.",
    kept: "In one place, or in several?",
    times: "The same thing, over and over.",
    pace: "Is what you use most within the fastest reach?",
    speed: "What lies on fast storage, and what on slow?",
    fit: "What lies on storage that is too slow for it?",
    format: "Drives keep their files in different ways.",
  };
  /**
   * The words for a path of {f, d}. `facet` gives a facet by its id: {label, asks}. A facet that was made for this person can have any name, in any language, so its
   * name and its question are quoted and never bent into a sentence. With `months` all files are of one year, so that the first step by date makes months.
   */
  function tell(path, facet, months = false) {
    const one = (s) => (s.f === "when" && (months || s.d > 1) ? "month" : ONE[s.f]);
    const [first, ...rest] = path;
    const names = rest.map((s) => (s.f === "role" ? "state" : one(s) ?? `“${facet(s.f).label}”`));
    const inside = rest.map((s) => one(s) ?? `answer to “${facet(s.f).asks}”`);
    return {
      name: `${(one(first) === "month" ? "Month by month" : TITLE[first.f]) ?? (one(first) ? `By ${one(first)}` : facet(first.f).label)}${names.length ? `, then by ${names.join(" and ")}` : ""}`,
      motto: MOTTO[first.f] ?? facet(first.f).asks,
      says: [`One folder for each ${one(first) ?? `answer to “${facet(first.f).asks}”`}.`, ...inside.map((n, i) => `${i ? "In that" : "Inside it"}, one for each ${n}.`)].join(" "),
    };
  }

  /** Years and months in their order, speeds from the fastest, everything else with the largest first. */
  const inOrder = (kids) => (kids[0]?.f === "pace" ? [...kids].sort((a, b) => a.v - b.v) : kids[0]?.f === "when" ? [...kids].sort((a, b) => a.from - b.from) : kids);

  /** For every value of the folders of today, which of the listed folders it lies in, or 0. */
  function within(where, some) {
    const at = new Uint32Array(where.names.length);
    const listed = new Set(some);
    for (let v = 1; v < at.length; v++) at[v] = listed.has(v) ? v : at[where.parent[v]];
    return at;
  }

  /**
   * What the picture of a map shows: {rows, more, left}. Each row is one of the largest folders of the map, {g, inside, files}: the groups in it, and a few of its files, taken
   * from as many of today's folders as possible. `more` counts the other folders, `left` the files that no folder takes. `from` has today's folders that those files come from.
   */
  function plan(data, path, keep) {
    const root = E.group(data, path, "files", keep);
    const named = root.kids.filter((g) => g.v !== E.NONE);
    const left = root.kids.filter((g) => g.v === E.NONE).reduce((a, g) => a + g.files, 0);
    const rows = inOrder(named.slice(0, FOLDERS)).map((g) => ({ g, inside: inOrder(g.kids.filter((k) => k.v !== E.NONE && !k.only)), files: [] }));
    if (!rows.length) return { rows, more: 0, left, from: [] };
    const where = data.facet.where;
    const masks = rows.map(({ g }) => E.rowsInside(data, [E.stepFor(g)], keep));
    const all = new Uint8Array(data.n);
    for (const m of masks) for (let i = 0; i < data.n; i++) all[i] |= m[i];
    const today = E.foldersOf(data, all, 10).filter((x) => x.v !== E.NONE);
    // The folders that the shown files come from: the largest of each row first, so that every row has some.
    const at = within(where, today.map((x) => x.v));
    const counts = masks.map((m) => {
      const c = new Map();
      for (let i = 0; i < data.n; i++) if (m[i] && at[where.code[i]]) c.set(at[where.code[i]], (c.get(at[where.code[i]]) ?? 0) + 1);
      return [...c].sort((a, b) => b[1] - a[1] || a[0] - b[0]).map(([v]) => v);
    });
    const from = [];
    for (let k = 0; from.length < FOLDERS && counts.some((c) => c.length > k); k++) for (const c of counts) if (c.length > k && from.length < FOLDERS && !from.includes(c[k])) from.push(c[k]);
    const share = rows.map(({ g }) => Math.max(2, Math.round(SHEETS * Math.sqrt(g.files / named[0].files))));
    masks.forEach((m, r) => {
      const found = new Map(from.map((v) => [v, []]));
      for (let i = 0; i < data.n; i++) if (m[i] && found.has(at[where.code[i]])) found.get(at[where.code[i]]).push(i);
      const lists = [...found.values()].filter((l) => l.length);
      for (let k = 0; rows[r].files.length < share[r] && lists.some((l) => l.length > k); k++) for (const l of lists) if (l.length > k && rows[r].files.length < share[r]) rows[r].files.push({ i: l[Math.floor(k * Math.max(1, l.length / SHEETS)) % l.length], from: at[where.code[l[k]]] });
      const seen = new Set();
      rows[r].files = rows[r].files.filter((x) => !seen.has(x.i) && seen.add(x.i));
    });
    return { rows, more: named.length - rows.length, left, from: from.filter((v) => rows.some((r) => r.files.some((x) => x.from === v))) };
  }

  /** Files to show how often a content is there: some that are there most, then fewer, then once. Returns [{i, all}] with the rows of all copies. */
  function repeated(data, keep, most = 3) {
    const sets = new Map();
    let alone = -1;
    for (let i = 0; i < data.n; i++) {
      if (!keep[i]) continue;
      if (!data.sets[i]) alone = alone < 0 && data.whose[i] === 0 ? i : alone;
      else if (sets.has(data.sets[i])) sets.get(data.sets[i]).push(i);
      else sets.set(data.sets[i], [i]);
    }
    const groups = [...sets.values()].filter((s) => s.length > 1).sort((a, b) => b.length - a.length || a[0] - b[0]);
    const out = [];
    for (const all of groups) if (out.length < most - 1 && !out.some((x) => x.all.length === all.length)) out.push({ i: all[0], all });
    for (const all of groups) if (out.length < most - 1 && !out.some((x) => x.i === all[0])) out.push({ i: all[0], all });
    out.sort((a, b) => b.all.length - a.all.length);
    if (alone >= 0) out.push({ i: alone, all: [alone] });
    return out;
  }

  /** The works with a final version and the most drafts: [{v, done, drafts}]. */
  function worked(data, keep, most = FOLDERS) {
    const { work, role } = data.facet;
    const all = new Map();
    for (let i = 0; i < data.n; i++) {
      const v = work.code[i];
      if (!keep[i] || !v || data.rank[i] || work.collected?.has(v)) continue;
      const w = all.get(v) ?? { v, done: 0, drafts: 0 };
      if (/^(final|latest) version$/i.test(role.names[role.code[i]])) w.done = 1;
      else w.drafts++;
      all.set(v, w);
    }
    return [...all.values()].sort((a, b) => b.done - a.done || b.drafts - a.drafts || a.v - b.v).slice(0, most);
  }

  // ---------- on the page ----------

  function start({ el, data, joined, nf, drives, bytes, colour, label, names, needNames, keeping }) {
    const NS = "http://www.w3.org/2000/svg";
    function shape(d, name, box) {
      const svg = document.createElementNS(NS, "svg");
      svg.setAttribute("viewBox", box);
      svg.setAttribute("class", name);
      svg.setAttribute("aria-hidden", "true");
      const path = document.createElementNS(NS, "path");
      path.setAttribute("d", d);
      svg.append(path);
      return svg;
    }
    const folder = (fill) => {
      const s = shape("M1 3.5a1.5 1.5 0 0 1 1.5-1.5h5l2 2.5h9A1.5 1.5 0 0 1 20 6v9.5a1.5 1.5 0 0 1-1.5 1.5h-16A1.5 1.5 0 0 1 1 15.5z", "folder", "0 0 21 18");
      if (fill) s.style.color = fill;
      return s;
    };
    const sheet = (fill, more = "") => {
      const s = shape("M1 1h7l4 4v11H1zM8 1v4h4", `sheet ${more}`, "0 0 13 17");
      if (fill) s.style.color = fill;
      return s;
    };
    const line = (icon, name, small, sheets, more = "") => el("li", { class: more }, icon, el("span", { class: "what" }, el("b", {}, name), small ? el("small", {}, small) : null), el("span", { class: "sheets" }, ...sheets));
    const listed = (some, most) => (some.length > most ? `${some.slice(0, most).join(", ")} …` : some.join(", "));

    /** Folders with a few files in them, as a file window would list them. With `moves`, today's folders stand beside them and the files can travel. */
    function folders(path, keep, moves) {
      const p = plan(joined(path), path, keep);
      if (!p.rows.length) return null;
      const sheets = [];
      const to = el("ul", {}, ...p.rows.map(({ g, inside, files }) => line(folder(colour(g)), label(g), listed(inside.map(label), 5), files.map((x) => {
        const s = sheet(colour(g));
        sheets.push({ s, from: x.from });
        return s;
      }))));
      const under = [p.more ? `${nf.format(p.more)} more ${p.more === 1 ? "folder" : "folders"}` : "", p.left ? `${nf.format(p.left)} ${p.left === 1 ? "file that fits" : "files that fit"} none of these` : ""].filter(Boolean).join(", and ");
      const right = el("div", {}, moves ? el("h4", {}, "On this map") : null, to, under ? el("p", {}, `and ${under}`) : null);
      if (!moves || p.from.length < 1) return el("div", { class: "idea" }, right);
      const where = data.facet.where;
      const slots = new Map();
      const left = el("div", {}, el("h4", {}, "Today"), el("ul", {}, ...p.from.map((v) => {
        const up = where.parent[v] && where.names[where.parent[v]];
        return line(folder(), where.names[v], up ? `in ${up}` : "", sheets.filter((x) => x.from === v).map((x) => {
          const s = sheet(null, "gone");
          slots.set(x, s);
          return s;
        }));
      })));
      const node = el("div", { class: "idea two" }, left, right);
      /** Every sheet sets out from its folder of today and lands in its folder on the map. */
      node.play = () => {
        const runs = sheets.map((x, n) => {
          const [a, b] = [slots.get(x).getBoundingClientRect(), x.s.getBoundingClientRect()];
          const away = `translate(${a.left - b.left}px, ${a.top - b.top}px)`;
          return x.s.animate([{ transform: away, offset: 0 }, { transform: away, offset: 0.25 }, { transform: "none", offset: 1 }], { duration: 1500, delay: n * 90, fill: "backwards", easing: "cubic-bezier(.45,0,.2,1)" }).finished;
        });
        return Promise.all(runs).catch(() => {});
      };
      return node;
    }

    function places(rows) {
      const some = new Uint8Array(data.n);
      for (const i of rows) some[i] = 1;
      return [...new Set(E.foldersOf(data, some, 4).map((x) => data.facet.where.names[x.v]))];
    }
    /** The same file once more for every copy of it. */
    function copies(keep) {
      const some = repeated(data, keep);
      return some.length && el("div", { class: "idea" }, el("ul", {}, ...some.map(({ i, all }) => line(sheet(colour(null)), names()[i], all.length > 1 ? `in ${listed(places(all), 3)}` : "nowhere else", [...all.slice(0, 6).map(() => sheet(colour(null))), el("em", {}, `× ${nf.format(all.length)}`)]))));
    }
    function works(keep) {
      const some = worked(data, keep);
      return some.length && el("div", { class: "idea" }, el("ul", {}, ...some.map((w) => line(folder(colour(null)), data.facet.work.names[w.v], `${nf.format(w.drafts)} ${w.drafts === 1 ? "draft" : "drafts"}${w.done ? " and the finished one" : ""}`, [...Array.from({ length: Math.min(6, w.drafts) }, () => sheet(null, "gone")), w.done ? sheet(colour(null)) : ""]))));
    }
    /** Three files and where each of them would be: on its drive, in the backup, on the shelf. */
    function kept() {
      const some = keeping()?.examples() ?? [];
      const mark = (state) => el("td", {}, state === null ? "–" : sheet(state === 2 ? null : colour(null), state === 2 ? "gone" : state === 4 ? "near" : ""));
      const seen = (state) => some.some((x) => x.states.includes(state));
      return some.length && el("div", { class: "idea" }, el("table", {}, el("tr", {}, el("th", {}, ""), ...["Original", "Backup", "Selection"].map((t) => el("th", {}, t))), ...some.map((x) => el("tr", {}, el("th", {}, names()[x.i]), ...x.states.map(mark)))), el("p", {}, [seen(4) ? "A pale copy is in the same place as its original." : "", seen(2) ? "Dashed copies don’t exist yet." : ""].filter(Boolean).join(" ")));
    }

    /** Each drive with its format of today, the suggested one, and the room that would win. */
    const formats = () => el("div", { class: "idea" }, el("ul", {}, ...drives.filter((d) => d.better).slice(0, FOLDERS).map((d) => line(folder(colour(null)), d.name, `${d.format} today, better as ${d.better.options[0].as}`, [el("em", {}, d.better.options[0].room ? `${bytes(d.better.options[0].room)} more room` : d.better.options[0].short)]))));

    /** The picture of a map, or nothing when there are no files to draw. */
    async function picture(m, keep, { moves = false } = {}) {
      const first = m.path?.[0]?.f;
      if (m.keeping || first === "times") await needNames(); // the others show no file's name
      if (m.reformat) return formats();
      return (m.keeping ? kept() : first === "times" ? copies(keep) : first === "role" && m.path.some((s) => s.f === "work") ? works(keep) : folders(m.path, keep, moves && first !== "where")) || null;
    }
    return { picture };
  }

  return { tell, plan, repeated, worked, start };
})();
if (typeof module !== "undefined") module.exports = Telling;
