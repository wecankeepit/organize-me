/**
 * What was set aside as available elsewhere: a summary, the files most worth a look, and a random check.
 * A person's marks change the maps at once. The page can't write to the work folder, so the marks stay in
 * this browser until "Save for Claude" puts them in a file that the `marks` command takes in.
 */
const Aside = (() => {
  const LEVELS = { proven: "Proven", strong: "Strong", guess: "A guess" };
  const SAMPLE = 50;
  const THEIRS = 2;
  const COLLECTED = 3;
  const KEPT = "Kept together: "; // as in aside.py
  const KEPT_ALL = "Kept together, from elsewhere";
  const KEPT_WHY = "Each of these files exists elsewhere too, but together they look hand-picked. So organize-me keeps them on the maps as one box.";

  // ---------- what a random check shows ----------

  /** The chance of at most k hits in n files, when a share p of all files are hits. */
  function atMost(k, n, p) {
    if (p <= 0) return 1;
    if (p >= 1) return k >= n ? 1 : 0;
    let term = n * Math.log1p(-p);
    let sum = Math.exp(term);
    for (let i = 1; i <= k; i++) {
      term += Math.log((n - i + 1) / i) + Math.log(p) - Math.log1p(-p);
      sum += Math.exp(term);
    }
    return Math.min(1, sum);
  }
  /** The shares that fit k hits among n files picked by chance, in 95 of 100 such checks (Clopper and Pearson, 1934). */
  function range(k, n) {
    const solve = (f) => {
      let [low, high] = [0, 1];
      for (let i = 0; i < 50; i++) f((low + high) / 2) ? (low = (low + high) / 2) : (high = (low + high) / 2);
      return (low + high) / 2;
    };
    return [k === 0 ? 0 : solve((p) => 1 - atMost(k - 1, n, p) < 0.025), k === n ? 1 : solve((p) => atMost(k, n, p) > 0.025)];
  }
  /** Some of the rows, by chance, each as likely as any other. */
  function pick(rows, most, random = Math.random) {
    const all = Array.from(rows);
    const n = Math.min(most, all.length);
    for (let i = 0; i < n; i++) {
      const j = i + Math.floor(random() * (all.length - i));
      [all[i], all[j]] = [all[j], all[i]];
    }
    return all.slice(0, n);
  }

  /** What a collection's box is called, as aside.py names it: a folder named like many others is told apart by the one around it. */
  function boxName(folder, root, vagueNames) {
    const parts = [root, ...folder.split("/").filter(Boolean)];
    const [above, name] = [parts.at(-2), parts.at(-1)];
    const vague = (x) => vagueNames.includes(x.toLowerCase()) || !/\p{L}{2}/u.test(x);
    return above && (vague(name) || !vague(above)) ? `${name}, in ${above}` : name;
  }

  // ---------- marks ----------

  const SCOPE = ["root", "folder", "deep", "name", "ext", "rule", "text"];
  const keyOf = (m) => JSON.stringify(SCOPE.map((k) => m[k] || 0));

  /**
   * The rows that a mark is for, among `rows`. `at` gives each file's part of the summary as it was built, its folder and
   * its ending. The sorter does the same in marks.py, so what the page shows is what Claude's next maps will hold.
   */
  function matches(m, rows, at) {
    const inside = m.folder && m.deep ? `${m.folder}/` : null;
    return rows.filter((i) => {
      if (m.root) {
        const [root, folder] = at.place(i);
        if (root !== m.root) return false;
        if (folder !== m.folder && !(m.deep && (!m.folder || folder.startsWith(inside)))) return false;
      }
      if (m.ext && at.ext(i) !== m.ext) return false;
      if (m.name && at.name(i) !== m.name) return false;
      const part = at.part(i);
      return !m.rule || (part && part.rule === m.rule && (!m.text || part.text === m.text));
    });
  }

  function start(ctx) {
    const { el, data, about, E, nf, files, bytes, year } = ctx;
    const info = about.aside;
    const where = data.facet.where;
    const kind = data.facet.kind;
    const store = `organize-me marks ${info.inventory}`;
    const earlier = new Map(info.marks.map((m) => [keyOf(m), m]));
    let marks = new Map(); // what was marked in this page; an answer of null takes an earlier mark back
    let kept = true;
    let view = "groups";
    let opened = null;
    let check = null;
    let saved = "";

    // The answers as they were built. The marks are laid over them again after each change.
    const base = { whose: data.whose, facets: { ...data.facet } };
    const rows = [];
    for (let i = 0; i < data.n; i++) if (info.part[i]) rows.push(i);
    const bySet = new Map();
    for (const i of rows) if (data.sets[i]) bySet.has(data.sets[i]) ? bySet.get(data.sets[i]).push(i) : bySet.set(data.sets[i], [i]);
    const groupOf = new Int16Array(info.parts.length + 1).fill(-1);
    info.groups.forEach((g, at) => g.parts.forEach((p) => (groupOf[p] = at)));

    const places = new Map();
    const place = (v) => {
      if (!places.has(v)) {
        const [root, ...rest] = E.valuePath(where, v);
        places.set(v, [info.roots[root], rest.join("/")]);
      }
      return places.get(v);
    };
    const at = {
      place: (i) => place(where.code[i]),
      ext: (i) => (kind.names[kind.code[i]].startsWith(".") ? kind.names[kind.code[i]].slice(1) : ""),
      name: (i) => ctx.names()[i],
      part: (i) => info.parts[info.part[i] - 1],
    };
    // Which rows lie in which folder, so that a mark for one folder needn't look at the rest.
    const byPlace = new Map();
    for (const i of rows) byPlace.has(where.code[i]) ? byPlace.get(where.code[i]).push(i) : byPlace.set(where.code[i], [i]);
    const placeKey = (root, folder) => `${root} ${folder}`;
    const codeOf = new Map([...byPlace.keys()].map((v) => [placeKey(...place(v)), v]));
    function rowsFor(m) {
      // What an earlier mark kept together was built as one box, whatever the reason was before.
      if (earlier.get(keyOf(m))?.answer === "collected") m = { ...m, rule: "collected", text: "" };
      if (!m.root) return matches(m, rows, at);
      if (!m.deep) return matches(m, byPlace.get(codeOf.get(placeKey(m.root, m.folder))) ?? [], at);
      const near = [];
      for (const [v, some] of byPlace) {
        const [root, folder] = place(v);
        if (root === m.root && (!m.folder || folder === m.folder || folder.startsWith(`${m.folder}/`))) for (const i of some) near.push(i);
      }
      return matches(m, near, at);
    }
    /** One of each set of copies counts, and none when a copy is on the maps already. */
    let stands = new Map();
    const counts = (i) => !data.sets[i] || stands.get(data.sets[i]) === i;
    function count() {
      stands = new Map();
      for (let i = 0; i < data.n; i++) {
        const set = data.sets[i];
        if (!set) continue;
        if (data.whose[i] !== THEIRS) stands.set(set, -1);
        else if (!stands.has(set) || (stands.get(set) >= 0 && data.rank[i] < data.rank[stands.get(set)])) stands.set(set, i);
      }
    }
    const isAside = (i) => data.whose[i] === THEIRS;

    function read() {
      try {
        const old = JSON.parse(localStorage.getItem(store) ?? "[]");
        // What Claude has taken in since then is in these maps already.
        marks = new Map(old.filter((m) => (earlier.get(keyOf(m))?.answer ?? null) !== m.answer).map((m) => [keyOf(m), m]));
      } catch {
        kept = false;
      }
    }
    function keep() {
      try {
        localStorage.setItem(store, JSON.stringify([...marks.values()]));
        kept = true;
      } catch {
        kept = false;
      }
    }

    function lay() {
      over();
      count();
    }
    /** Lays the marks over the answers, the most exact first, as marks.py does. */
    function over() {
      data.whose = Uint8Array.from(base.whose);
      Object.assign(data.facet, base.facets);
      const own = [...marks.values()].filter((m) => m.answer);
      if (!own.length) return;
      const exact = (m) => [m.name ? 0 : 1, m.root ? 0 : 1, m.deep ? 1 : 0, -(m.folder ?? "").length];
      own.sort((a, b) => exact(a).map((x, i) => x - exact(b)[i]).find((x) => x) ?? 0);
      const done = new Set();
      const mine = [];
      const boxes = new Map();
      for (const m of own) {
        for (const i of rowsFor(m)) {
          if (done.has(i)) continue;
          done.add(i);
          if (m.answer === "mine") mine.push(i);
          if (m.answer === "theirs") data.whose[i] = THEIRS;
          if (m.answer === "collected") {
            const name = boxName(m.folder, E.valuePath(where, where.code[i])[0], info.vague);
            boxes.has(name) ? boxes.get(name).push(i) : boxes.set(name, [i]);
          }
        }
      }
      for (const i of mine) {
        data.whose[i] = 0;
        for (const j of bySet.get(data.sets[i]) ?? []) if (!done.has(j)) data.whose[j] = 0;
      }
      if (boxes.size) collect(boxes);
      const whose = data.facet.whose;
      const code = Uint32Array.from(whose.code);
      const names = [...whose.names];
      const parent = [...whose.parent];
      if (boxes.size && !names.includes(KEPT_ALL)) {
        names.push(KEPT_ALL);
        parent.push(0);
      }
      for (const i of rows) code[i] = data.whose[i] === COLLECTED ? names.indexOf(KEPT_ALL) : data.whose[i] + 1;
      data.facet.whose = E.prepareFacet({ ...whose, names, parent, code });
    }
    /** Each collection becomes one value in every facet but the folders and the number of copies, so that it is one box on every map. */
    function collect(boxes) {
      for (const f of about.facets) {
        if (f.id === "where" || f.id === "whose" || f.id === "times") continue;
        const old = data.facet[f.id];
        const names = [...old.names];
        const parent = [...old.parent];
        const code = Uint32Array.from(old.code);
        const collected = new Set(old.collected);
        for (const [name, some] of boxes) {
          const label = `${KEPT}${name}`;
          let v = names.findIndex((x, i) => x === label && parent[i] === 0);
          if (v < 0) {
            v = names.push(label) - 1;
            parent.push(0);
          }
          collected.add(v);
          for (const i of some) code[i] = v;
        }
        data.facet[f.id] = E.prepareFacet({ ...old, names, parent, code, collected });
      }
      for (const some of boxes.values()) for (const i of some) data.whose[i] = COLLECTED;
    }

    function change(list) {
      for (const m of list) {
        const key = keyOf(m);
        if ((earlier.get(key)?.answer ?? null) === m.answer) marks.delete(key);
        else marks.set(key, m);
      }
      saved = "";
      keep();
      lay();
      ctx.changed();
      const top = $view().scrollTop;
      draw();
      $view().scrollTop = top;
    }
    const undo = (list) => change(list.map((m) => ({ ...m, answer: earlier.get(keyOf(m))?.answer ?? null })));

    // ---------- marks for one file and for those like it ----------

    function forFile(i, answer) {
      const [root, folder] = at.place(i);
      // Inside an app or a library the maps know only its outside, so a name stands for wherever it is in there.
      return { root, folder, deep: !!data.bundled[i], name: at.name(i), answer };
    }
    /** Files like it: in the same folder, with the same ending, set aside for the same reason. */
    function forAlike(i) {
      const [root, folder] = at.place(i);
      const part = at.part(i);
      return data.bundled[i] || !part.mark || !at.ext(i) ? null : { root, folder, ext: at.ext(i), rule: part.rule, text: part.text, answer: "mine" };
    }
    const alike = (i) => {
      const m = forAlike(i);
      return m ? rowsFor(m).length - 1 : 0;
    };
    const has = (m) => m && marks.get(keyOf(m))?.answer === m.answer;
    function bringBack(i) {
      const like = forAlike(i);
      change([forFile(i, "mine"), ...(like && alike(i) ? [like] : [])]);
    }

    const shows = /^(jpe?g|png|gif|webp|bmp|svg|avif|pdf|txt|mp4|m4v|webm|mp3|m4a|wav)$/;
    /** Lets the browser show the file itself, only when the person asks, and never one that is secret or still in the cloud. */
    function look(i) {
      if (info.shut[i] || data.bundled[i] || !shows.test(at.ext(i))) return null;
      const path = `${ctx.folderPath(where.code[i])}/${at.name(i)}`.replaceAll("\\", "/");
      const url = `file://${path.startsWith("/") ? "" : "/"}${path.split("/").map(encodeURIComponent).join("/").replace(/^([a-z])%3A/i, "$1:")}`;
      return el("a", { href: url, target: "_blank", rel: "noopener" }, "Look at it");
    }

    const isPicture = /^(jpe?g|png|gif|webp|bmp|svg|avif)$/;
    let pictures = false;
    function picture(i) {
      const link = view === "random" && pictures && isPicture.test(at.ext(i)) ? look(i) : null;
      return link && el("img", { src: link.href, alt: "", loading: "lazy", onerror: (e) => e.target.remove() });
    }

    function fileRow(i, note, actions) {
      const [, folder] = at.place(i);
      const drive = Object.keys(info.roots).length > 1 ? `${E.valuePath(where, where.code[i])[0]}: ` : "";
      return el("li", { class: "file" }, picture(i),
        el("div", {}, el("b", {}, at.name(i)), el("small", { title: ctx.shownPath(where.code[i]) }, `${drive}${data.bundled[i] ? "inside " : ""}${folder || ctx.shownPath(where.code[i])}`),
          el("small", {}, [note, bytes(data.size[i]), data.day[i] === E.NO_DAY ? null : year(data.day[i])].filter(Boolean).join(" · "))),
        el("div", { class: "actions" }, look(i), ...actions));
    }

    /** "It's mine", and once pressed, what else came back with it. */
    function mineButton(i) {
      const file = forFile(i, "mine");
      const like = forAlike(i);
      if (!has(file)) return [isAside(i) ? el("button", { onclick: () => bringBack(i) }, "It’s mine") : el("span", { class: "back" }, "Back on the maps")];
      const n = has(like) ? alike(i) : 0;
      return [
        el("span", { class: "back" }, n ? `Back, with ${nf.format(n)} like it` : "Back on the maps"),
        n ? el("button", { title: "Files like it are in the same folder, have the same ending and were set aside for the same reason", onclick: () => undo([like]) }, "Only this one") : null,
        el("button", { onclick: () => undo([file, ...(has(like) ? [like] : [])]) }, "Undo"),
      ];
    }

    // ---------- 1. the groups ----------

    function tally() {
      const out = info.groups.map(() => ({ n: 0, all: 0, size: 0, back: 0, rows: [] }));
      for (const i of rows) {
        const g = out[groupOf[info.part[i]]];
        g.rows.push(i);
        if (!isAside(i)) g.back += counts(i) ? 1 : 0;
        else {
          g.all++;
          if (counts(i)) {
            g.n++;
            g.size += data.size[i];
          }
        }
      }
      return out;
    }
    const markOf = (p) => {
      const part = info.parts[p - 1];
      // Texts tell apart what one rule found on different grounds. A download's text names only its site.
      return part.mark ? { rule: part.rule, text: part.rule === "download mark" ? "" : part.text } : null;
    };
    const uniqueMarks = (parts) => [...new Map(parts.map(markOf).filter(Boolean).map((m) => [keyOf(m), m])).values()];

    function groups() {
      const sums = tally();
      const proven = info.groups.some((g) => g.level === "proven");
      return [
        el("p", {}, "These files are on your drives, but you could probably get each of them again, so they get no suggested names and no backup, and each map shows them as one block. When in doubt, a file is not here but on the maps, as “Not sure”. Nothing on your drives was moved or changed. Open a group to see what is in it, and bring back what is yours."),
        el("ul", { class: "groups" }, ...info.groups.map((g, k) => {
          const s = sums[k];
          const list = uniqueMarks(g.parts).map((m) => ({ ...m, answer: "mine" }));
          const back = list.length && list.every(has);
          if (!s.n && (g.kept || (!s.back && !back))) return null;       // all it holds are copies of files counted in another group
          const open = opened === k;
          return el("li", { class: open ? "open" : "" },
            el("div", { class: "group" },
              el("button", { class: "name", "aria-expanded": String(open), onclick: () => ((opened = open ? null : k), draw()) }, el("b", {}, g.name), el("small", {}, g.why, g.checked ? ` ${found(g.checked)}` : null)),
              el("span", { class: "n" }, el("b", {}, nf.format(s.n)), el("small", {}, s.back ? `${nf.format(s.back)} brought back` : bytes(s.size))),
              el("span", { class: `level ${g.level}` }, LEVELS[g.level]),
              back ? el("button", { onclick: () => undo(list) }, "Undo") : el("button", { disabled: !list.length || !s.n, onclick: () => change(list) }, "Bring all back")),
            open ? details(g, s) : null);
        })),
        el("p", { class: "soft" }, el("b", {}, "Strong"), " means that the place or name rarely misleads. ", el("b", {}, "A guess"), " means that it can. ",
          ...(proven ? [el("b", {}, "Proven"), " means that you said so, or that the file’s exact contents are on a public list of published files. That list is wrong for about one file in 10,000."]
            : [info.compared ? "Nothing is proven: no file that was looked up is on the public list of published files. No list holds everything." : "Nothing is proven, because no file was compared with a published original."])),
        ...keptOnes(),
        earlier.size ? before() : null,
        el("p", { class: "soft" }, "How many copies there are never decides anything: your own photo may be on all your computers and in the cloud, and is still yours. Copies are counted once here."),
      ];
    }

    // ---------- what is kept together ----------

    /** The boxes that hold a whole folder of saved things: those that the maps were built with, and those that the person made since. */
    function collections() {
      const made = new Map();
      for (const m of marks.values()) {
        if (m.answer !== "collected") continue;
        const name = boxName(m.folder, Object.keys(info.roots).find((r) => info.roots[r] === m.root), info.vague);
        made.has(name) ? made.get(name).push(m) : made.set(name, [m]);
      }
      const built = info.collections.map((c) => {
        const list = c.places.flatMap((p) => {
          const before = info.marks.filter((m) => m.root === p.root && m.folder === p.folder && m.answer === "collected");
          return before.length ? before : [{ ...p, deep: true, rule: "collected", text: "" }];
        });
        const now = marks.get(keyOf(list[0]))?.answer;
        return { ...c, list, now: now === "theirs" || now === "mine" ? now : null };
      });
      return [...built, ...[...made].map(([name, list]) => ({ name, list, files: new Set(list.flatMap(rowsFor)).size, own: true }))];
    }
    function keptButtons(c) {
      if (c.own || c.now) return [el("button", { onclick: () => undo(c.list) }, "Undo")];
      const as = (answer) => change(c.list.map((m) => ({ ...m, answer })));
      return [
        el("button", { title: "They are generally downloadable, and go into that block", onclick: () => as("theirs") }, "Leave them out"),
        el("button", { title: "They are your own files, so each gets a place of its own on the maps", onclick: () => as("mine") }, "They are my own work"),
      ];
    }
    const keptNow = (c) => (c.now === "theirs" ? "left out" : c.now === "mine" ? "yours; each gets a place of its own in the next maps" : files(c.files));
    function keptOnes() {
      const all = collections();
      if (!all.length) return [];
      return [el("section", { class: "kept" }, el("h2", {}, "Kept on the maps, each as one box"), el("p", {}, `${KEPT_WHY} You can change that here.`),
        el("ul", {}, ...all.map((c) => el("li", {}, el("span", {}, c.name), el("small", {}, keptNow(c)), ...keptButtons(c)))))];
    }
    /** For the panel beside a map: why this box is one box, and what the person can do about it. */
    function aboutBox(name) {
      const c = name.startsWith(KEPT) && collections().find((x) => KEPT + x.name === name);
      return c ? el("section", {}, el("h3", {}, "Why this is one box"), el("p", {}, KEPT_WHY), el("div", { class: "actions" }, ...keptButtons(c))) : null;
    }

    /** What was marked in earlier maps. The sorter's own answer isn't in this page, so taking a mark back shows in the next maps. */
    function before() {
      const says = (m) => [m.name || (m.ext ? `Files ending in .${m.ext}` : m.folder ? "The folder" : "Everything in the group"), m.folder || null, m.rule && !m.name ? m.text : null].filter(Boolean).join(" · ");
      return el("details", {}, el("summary", {}, `${nf.format(earlier.size)} ${earlier.size === 1 ? "mark" : "marks"} from before`), el("ul", { class: "details" }, ...[...earlier].map(([key, m]) => {
        const back = marks.has(key) && marks.get(key).answer === null;
        return el("li", {}, el("span", {}, says(m)), el("small", {}, back ? "taken back in the next maps" : m.answer === "collected" ? "kept together" : m.answer === "mine" ? "yours" : "elsewhere"),
          el("button", { onclick: () => change([{ ...m, answer: back ? m.answer : null }]) }, back ? "Keep it" : "Take back"));
      })));
    }

    /** What was found by looking a few files up in the public list, and into them. */
    function found([n, listed, camera, publisher]) {
      const says = [listed ? `${nf.format(listed)} on a public list of published files` : null, publisher ? `${nf.format(publisher)} with a publisher’s details` : null,
        camera ? `${nf.format(camera)} with a camera’s details, so perhaps yours` : null].filter(Boolean);
      return says.length ? `Of ${nf.format(n)} looked at: ${says.join(", ")}.` : `${nf.format(n)} looked at: nothing in them says where they are from.`;
    }
    /** The folders that hold these rows, with what can be done about each. */
    const folderRow = (v, n, all, list) => {
      const root = v ? place(v)[0] : 0;
      return el("li", {}, el("span", {}, v ? ctx.shownPath(v) : "All drives"), el("small", {}, files(n)),
        ...(root ? [el("button", { title: "Picks some by chance, so that you can judge the whole folder", onclick: () => drawsFrom(all, ctx.shownPath(v)) }, "Check a few"),
          ...(list.length ? [el("button", { onclick: () => change(forFolder(v, list, "mine")) }, "All mine"),
            el("button", { title: "For things that exist elsewhere but that you picked and saved, such as postcards or recipes. They go back on every map, all in one box.", onclick: () => change(forFolder(v, list, "collected")) }, "Keep as one box")] : [])] : []));
    };
    function forFolder(v, list, answer) {
      const [root, folder] = place(v);
      return list.map((m) => ({ root, folder, deep: true, ...m, answer }));
    }
    const inFolder = (some, v) => {
      const [root, folder] = place(v);
      return some.filter((i) => {
        const [r, f] = at.place(i);
        return r === root && (!folder || f === folder || f.startsWith(`${folder}/`));
      });
    };
    /** Each answer of Claude's was given for one folder, so each is shown with its folder, its reason and what a look inside found. */
    function judged(g, s) {
      const byPart = new Map(g.parts.map((p) => [p, []]));
      for (const i of s.rows) if (isAside(i)) byPart.get(info.part[i]).push(i);
      return [...byPart].filter(([, some]) => some.length).sort((a, b) => b[1].length - a[1].length).map(([p, some]) => {
        const inside = new Uint8Array(data.n);
        for (const i of some) inside[i] = 1;
        const part = info.parts[p - 1];
        return el("section", {}, el("h3", {}, part.text), part.checked ? el("small", {}, found(part.checked)) : null,
          el("ul", {}, ...E.foldersOf(data, inside, 3).map(({ v, files: n }) => folderRow(v, n, v ? inFolder(some, v) : some, [markOf(p)].filter(Boolean)))));
      });
    }

    function details(g, s) {
      const inside = new Uint8Array(data.n);
      for (const i of s.rows) if (isAside(i)) inside[i] = 1;
      const whys = new Map();
      for (const i of s.rows) if (isAside(i) && counts(i)) whys.set(at.part(i).text, (whys.get(at.part(i).text) ?? 0) + 1);
      const some = pick(s.rows.filter((i) => isAside(i) && counts(i)), 6);
      const list = uniqueMarks(g.parts);
      const folders = s.all ? E.foldersOf(data, inside, 10) : [];
      const touched = [...marks.values()].filter((m) => m.answer && m.root && m.deep && !m.name && list.some((x) => x.rule === m.rule && x.text === m.text));
      const undoable = [...new Map(touched.map((m) => [`${m.root} ${m.folder} ${m.answer}`, m])).values()];
      return el("div", { class: "details" },
        ...(g.name === "Folders that Claude judged" ? judged(g, s) : [whys.size > 1 ? el("section", {}, el("h3", {}, "Why"), el("ul", {}, ...[...whys].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([t, n]) => el("li", {}, el("span", {}, t), el("small", {}, files(n)))))) : null,
        el("section", {}, el("h3", {}, "Where they are"), el("ul", {}, ...folders.map(({ v, files: n }) => {
          const some = s.rows.filter(isAside);
          return folderRow(v, n, v ? inFolder(some, v) : some, list);
        })))]),
        undoable.length ? el("section", {}, el("h3", {}, "You brought back"), el("ul", {}, ...undoable.map((m) => el("li", {}, el("span", {}, m.folder || "The whole drive"), el("small", {}, m.answer === "collected" ? "as one box" : "as yours"),
          el("button", { onclick: () => undo(touched.filter((x) => x.root === m.root && x.folder === m.folder && x.answer === m.answer)) }, "Undo"))))) : null,
        some.length ? el("section", {}, el("h3", {}, "A few of them, by chance"), el("ul", {}, ...some.map((i) => fileRow(i, null, mineButton(i))))) : null);
    }

    // ---------- 2. the doubtful ones ----------

    function doubtful() {
      if (!info.doubtful.length) return [el("p", {}, "No file that was set aside looks like something of your own by its name, kind or folder. The random check can still find one.")];
      return [
        el("p", {}, `Of everything set aside, ${info.doubtful.length === 1 ? "this one looks" : `these ${info.doubtful.length} look`} most like something of your own. If the sorting is wrong somewhere, it would hurt most here.`),
        el("ul", {}, ...info.doubtful.map(({ row, says, alike: n }) => fileRow(row, `${says}. ${at.part(row).text}${n > 1 ? ` ${nf.format(n - 1)} more like it` : ""}`, mineButton(row)))),
      ];
    }

    // ---------- 3. the random check ----------

    function draws(wide) {
      begin(rows.filter((i) => isAside(i) && counts(i) && (wide || info.groups[groupOf[info.part[i]]].level === "guess")), SAMPLE, wide ? "everything set aside" : "the files marked as a guess", wide);
    }
    /** A folder of pictures is judged at a glance, so its check shows the pictures. */
    function drawsFrom(some, name) {
      view = "random";
      begin(some.filter(counts), 24, `the files in ${name}`, false);
      scrollTo(0, 0);
    }
    function begin(pool, most, name, wide) {
      check = { wide, name, of: pool.length, rows: pick(pool, most), mine: new Set(), unsure: new Set(), done: false };
      draw();
    }
    const share = (x) => (x < 0.01 ? "under 1%" : `${Math.round(x * 100)}%`);
    const about2 = (x) => {
      const step = 10 ** Math.max(0, Math.floor(Math.log10(Math.max(1, x))) - 1);
      return nf.format(Math.round(x / step) * step);
    };
    /** What the check does and doesn't show. The ones a person can't tell widen the range at both ends. */
    function verdict() {
      const n = check.rows.length;
      const k = check.mine.size;
      const u = check.unsure.size;
      const pool = check.name;
      const found = `You marked ${k ? nf.format(k) : "none"} of ${nf.format(n)} as yours${u ? ` and couldn’t tell for ${nf.format(u)}` : ""}.`;
      if (n === check.of) return [el("p", { class: "verdict" }, `${found} That was all of ${pool}.`)];
      const [low, high] = [range(k, n)[0], range(k + u, n)[1]];
      const most = `${about2(high * check.of)} of ${nf.format(check.of)}`;
      const says = k ? `So probably between ${share(low)} and ${share(high)} of ${pool} are yours: between ${about2(Math.max(k, low * check.of))} and ${most} files.`
        : `So probably no more than ${share(high)} of ${pool} are yours. That could still be up to ${most} files.`;
      const out = rows.filter((i) => isAside(i) && counts(i)).length;
      return [
        el("p", { class: "verdict" }, `${found} ${says}`),
        el("p", { class: "soft" }, `It doesn’t show which other files are yours, and it can miss a small folder altogether. ${check.wide ? "" : `The ${nf.format(Math.max(0, out - check.of))} other files were not part of it. `}It is only as good as what a name told you: look at the ones that say little.`),
        k ? el("p", {}, "The files you marked are back on the maps, with those like them. If they came from one place, open its group and bring back the folder.") : null,
      ];
    }
    function random() {
      const guesses = rows.some((i) => isAside(i) && counts(i) && info.groups[groupOf[info.part[i]]].level === "guess");
      const choose = el("div", { class: "actions" },
        guesses ? el("button", { class: check ? "" : "go", onclick: () => draws(false) }, check ? "Pick new ones from the guesses" : `Pick ${SAMPLE} from the guesses`) : null,
        el("button", { class: check || guesses ? "" : "go", onclick: () => draws(true) }, `Pick ${check ? "new ones" : SAMPLE} from everything set aside`));
      if (!check) return [el("p", {}, `This picks ${SAMPLE} files by chance. Mark any that are yours. It takes a few minutes and tells you how far to trust the rest.`), choose];
      const toggle = (set, i) => {
        set.has(i) ? set.delete(i) : set.add(i);
      };
      return [
        check.rows.some((i) => isPicture.test(at.ext(i)) && look(i)) ? el("label", { class: "check" }, el("input", { type: "checkbox", checked: pictures, onchange: () => ((pictures = !pictures), draw()) }), " Show the pictures. This reads these few files from your drive.") : null,
        el("p", { class: "soft" }, `${files(check.rows.length)} by chance, from ${check.name}.`),
        ...(check.done ? verdict() : [el("p", {}, "Mark the ones that are yours and leave the others. Then press Done, at the end of the list.")]),
        el("ul", { class: pictures ? "pictures" : "" }, ...check.rows.map((i) => {
          const mine = check.mine.has(i);
          return fileRow(i, at.part(i).text, [
            el("button", { "aria-pressed": String(mine), onclick: () => {
              toggle(check.mine, i);
              check.unsure.delete(i);
              const like = forAlike(i);
              mine ? undo([forFile(i, "mine"), ...(has(like) ? [like] : [])]) : bringBack(i);
            } }, "Mine"),
            el("button", { "aria-pressed": String(check.unsure.has(i)), disabled: mine, onclick: () => (toggle(check.unsure, i), draw()) }, "Can’t tell"),
          ]);
        })),
        check.done ? null : el("div", { class: "actions" }, el("button", { class: "go", onclick: () => ((check.done = true), draw(), ($view().scrollTop = 0), scrollTo(0, 0)) }, "Done, the others aren’t mine")),
        check.done ? choose : null,
      ];
    }

    // ---------- saving ----------

    const asFile = () => JSON.stringify({ format: "organize-me marks", inventory: info.inventory, made: new Date().toISOString(), marks: [...marks.values()], selection: ctx.selection?.() ?? [], homes: ctx.homes?.() ?? [], clouds: ctx.clouds?.() ?? [] }, null, 1);
    function save() {
      const link = el("a", { href: URL.createObjectURL(new Blob([asFile()], { type: "application/json" })), download: "organize-me-marks.json" });
      document.body.append(link);
      link.click();
      setTimeout(() => (URL.revokeObjectURL(link.href), link.remove()), 5000);
      saved = "Saved with your downloads. Now tell Claude: “use my marks”.";
      draw();
      return saved;
    }
    async function copy() {
      try {
        await navigator.clipboard.writeText(`Use my marks for the maps:\n${asFile()}`);
        saved = "Copied. Paste it to Claude.";
      } catch {
        saved = "Your browser didn’t allow copying. Use “Save for Claude”.";
      }
      draw();
    }
    function saving() {
      if (!marks.size) return null;
      return el("div", { class: "saving", role: "status" },
        el("span", {}, saved || `${kept ? "Your marks are kept in this browser." : "This browser doesn’t keep your marks, so save them before you close the page."} Claude needs them too, for new maps and other drives.`),
        el("button", { class: "go", onclick: save }, "Save for Claude"),
        el("button", { onclick: copy }, "Copy instead"));
    }

    // ---------- the view ----------

    const $view = () => document.getElementById("aside");
    const VIEWS = { groups: ["What is downloadable", groups], doubtful: ["Look at these first", doubtful], random: ["Check some by chance", random] };
    function draw() {
      if ($view().hidden) return;
      $view().replaceChildren(
        el("nav", { class: "views" }, el("button", { onclick: () => ctx.close() }, "Back to the maps"),
          ...Object.entries(VIEWS).map(([id, [name]]) => el("button", { "aria-current": id === view ? "page" : false, onclick: () => ((view = id), draw()) }, name))),
        ...[saving(), ...VIEWS[view][1]()].filter(Boolean));
    }

    read();
    return {
      draw,
      save,
      aboutBox,
      /** How many files are set aside now, copies once. */
      left: () => rows.reduce((n, i) => n + (isAside(i) && counts(i) ? 1 : 0), 0),
      /** Marks that name a file need the names, which are unpacked late. */
      async ready() {
        if ([...marks.values()].some((m) => m.name)) await ctx.needNames();
        lay();
      },
    };
  }

  return { start, boxName, range, pick, matches, atMost };
})();
if (typeof module !== "undefined") module.exports = Aside;
