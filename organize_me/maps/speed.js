/**
 * How fast storage is and should be: which box of a map holds files on the right speed, the colors for that, and what the panel says of speeds and formats.
 * speed.py and reform.py worked it out. The first part touches no page, so the tests run it as it is.
 */
const Speed = (() => {
  const IDS = ["pace", "speed", "fit"];
  const TIERS = 3; // the first three values of the facets, from the fastest to the slowest
  const [RIGHT, WAITS, SPARE, AWAY, CARRIED, OPEN] = [0, 1, 2, 3, 4, 5];
  /** For each state, in the order of about.speed.fits: a hue of the page or none, how strong it is, and a class for its box. Dashed, as on the other maps, is what isn't there yet. */
  const LOOKS = [[0, 0.5, ""], [1, 0.42, "elsewhere"], [3, 0.16, "elsewhere"], [6, 0.3, "maybe"], [6, 0.14, "left"], [null, 0.34, "open-question"]];

  const on = (path) => !!path?.some((s) => IDS.includes(s.f));

  /** The value of a facet's first level that a box or one around it stands for, or 0. */
  function around(data, g, f) {
    for (let at = g; at; at = at.up) {
      if (at.f !== f || at.more || !at.v) continue;
      let v = at.v;
      while (data.facet[f].parent[v]) v = data.facet[f].parent[v];
      return v;
    }
    return 0;
  }

  /** Which state all files of a box are in, as its number, or null when they differ or the map doesn't say. `zoom` counts as boxes around it. */
  function stateOf(data, g, zoom = []) {
    if (!data.facet.fit) return null;
    if (g.row != null) return data.facet.fit.code[g.row] - 1;
    const steps = zoom.filter((s) => !s.not).map((s) => ({ f: s.f, v: s.v }));
    const find = (f) => around(data, g, f) || steps.map((s) => around(data, s, f)).find(Boolean) || 0;
    const fit = find("fit");
    if (fit) return fit - 1;
    const [needs, now] = [find("pace"), find("speed")];
    if (!needs || !now) return null;
    if (now <= TIERS) return needs === now ? RIGHT : needs < now ? WAITS : SPARE;
    const name = data.facet.speed.names[now];
    const slow = needs === TIERS;
    return name === "On a phone" ? CARRIED : slow ? RIGHT : name === "In the cloud" ? AWAY : OPEN;
  }

  /** Bytes and files by the speed they need, and in which state: [{v, files, bytes, states: [bytes]}] for the three speeds. */
  function tally(data, keep) {
    const { pace, fit } = data.facet;
    const out = Array.from({ length: TIERS }, (_, k) => ({ v: k + 1, files: 0, bytes: 0, states: LOOKS.map(() => 0) }));
    for (let i = 0; i < data.n; i++) {
      if (!keep[i] || !pace.code[i]) continue;
      const t = out[(pace.parent[pace.code[i]] || pace.code[i]) - 1];
      t.files++;
      t.bytes += data.size[i];
      t.states[fit.code[i] - 1] += data.size[i];
    }
    return out;
  }

  /** The reasons for the speed that some files need, the largest first: [{name, files, bytes}]. */
  function reasons(data, rows) {
    const { pace } = data.facet;
    const all = new Map();
    for (let i = 0; i < data.n; i++) {
      if (!rows[i] || !pace.code[i]) continue;
      const name = pace.names[pace.code[i]];
      const r = all.get(name) ?? { name, files: 0, bytes: 0 };
      r.files++;
      r.bytes += data.size[i];
      all.set(name, r);
    }
    return [...all.values()].sort((a, b) => b.bytes - a.bytes || b.files - a.files);
  }

  /** The drives as they would be in the first format suggested for each. */
  const reformatted = (drives) => drives.map((d) => {
    const o = d.better?.options[0];
    return o ? { ...d, lost: Math.min(o.lost, d.lost + d.free), won: o.room, free: Math.max(0, d.free + d.lost - o.lost - o.room), total: d.total, then: o.as } : { ...d };
  });

  // ---------- on the page ----------

  function start({ el, data, about, files, bytes, go }) {
    const says = about.speed;
    const names = says ? Object.keys(says.fits) : [];
    const drivesOf = (name) => says?.tiers.find((t) => t.name === name)?.drives ?? [];

    /** Drives of unknown speed may be of any, and only drives with a listed folder are known, so nobody is told that they have none. */
    const unknown = drivesOf("Speed not known").length > 0;

    /** The lines under everything: for each speed the drives that have it and what belongs there. */
    function overview(keep) {
      return tally(data, keep).map((t) => {
        const name = data.facet.pace.names[t.v];
        const some = drivesOf(name);
        const line = (text, n) => (n > 0 ? el("li", {}, el("span", {}, text), el("small", {}, bytes(n))) : null);
        return el("section", {}, el("h3", {}, some.length ? name : `${name}: ${unknown ? "none known" : "none on these maps"}`),
          el("ul", {}, ...some.map((d) => el("li", {}, el("span", {}, d.name), d.total ? el("small", {}, `${bytes(d.free)} free of ${bytes(d.total)}`) : null))),
          ...some.filter((d) => d.says).map((d) => el("p", { class: "soft" }, some.length > 1 ? `${d.name} – ${d.says}` : d.says)),
          el("ul", {}, line("Belongs here", t.bytes), line("Of that, on slower storage today", t.states[WAITS]), line("On faster storage today, and fine there while it has room", t.states[SPARE])));
      });
    }
    function open() {
      const some = drivesOf("Speed not known");
      return some.length ? el("p", {}, `${some.map((d) => d.name).join(", ")} – the computer doesn’t say what kind of drive ${some.length > 1 ? "these are" : "this is"}. Tell Claude whether ${some.length > 1 ? "each" : "it"} is an SSD or a spinning hard disk.`) : null;
    }
    function missing() {
      const { away } = says;
      if (!away?.length && names.length && says.tiers.slice(0, TIERS).every((t) => t.drives.length)) return null;
      return el("p", {}, `Only drives with a listed folder are counted here.${away?.length ? ` The drive inside ${away.join(", ")} isn’t on these maps yet.` : ""}`);
    }
    /** What the panel says of a box, or of everything. */
    function panel(g, rows, whole, state) {
      const out = whole ? [open(), missing(), ...overview(rows)].filter(Boolean) : [];
      if (state != null) out.push(el("section", {}, el("h3", {}, names[state]), el("p", {}, says.fits[names[state]])));
      const why = reasons(data, rows).slice(0, 6);
      if (why.length) out.push(el("section", {}, el("h3", {}, "Why this speed"), el("dl", { class: "sure" }, ...why.flatMap((r) => [el("dt", {}, `${r.name}: ${files(r.files)}, ${bytes(r.bytes)}`), el("dd", {}, says.reasons[r.name] ?? "")]))));
      if (whole) out.push(el("p", { class: "soft" }, "This goes by when files were last changed, what they are and how large. When a file was last opened is not used, because computers note it too rarely, and backups change it. Judge whole folders, not single files."));
      return out;
    }
    const nowhere = (g) => !unknown && g.f === "pace" && !data.facet.pace.parent[g.v] && g.v > 0 && !g.more && !drivesOf(data.facet.pace.names[g.v]).length;

    /** The speed that files have today, as a box around their drives. */
    const HERE = { "In the cloud": "Now in the cloud", "On a phone": "Now on a phone", "Speed not known": "Now on a drive of unknown speed" };
    const here = (name) => HERE[name] ?? `Now on ${name.toLowerCase()}`;

    /** The drives that would gain, under everything on the map of better formats. */
    const gains = () => about.drives.filter((d) => d.better).map((d) => el("section", {}, el("h3", {}, d.name), el("p", { class: "soft" }, `Today ${d.better.now}. Better: ${d.better.options[0].then}.${d.better.options.length > 1 ? ` Click the drive to see ${d.better.options.length > 2 ? "other choices" : "another choice"}.` : ""}`), el("ul", {}, ...d.better.options[0].gains.map((x) => el("li", {}, el("span", {}, x)))), el("p", {}, d.better.options[0].computers), el("p", {}, d.better.room)));

    /** What a drive's format means, and what another one would bring. */
    function format(d) {
      if (!d.format) return [];
      const about_ = says?.formats[d.format] ?? [];
      const out = [el("section", {}, el("h3", {}, `File system: ${d.better?.now ?? d.format}`), el("p", { class: "soft" }, about_.join(" ")))];
      if (d.better) {
        const [first, ...rest] = d.better.options;
        const option = (o, title) => [el("h3", {}, title), el("ul", {}, ...o.gains.map((x) => el("li", {}, el("span", {}, x)))), el("p", {}, o.computers)];
        out.push(el("section", { class: "better" }, ...option(first, `Better as ${first.then}`), ...rest.flatMap((o) => option(o, `Or, for ${o.for}, as ${o.then}`)),
          el("p", {}, el("b", {}, "Formatting erases the drive. "), `Everything on it, also what isn’t listed here, needs a checked copy elsewhere first. ${d.better.room}`), el("p", { class: "soft" }, `${d.better.unsure} organize-me only shows this.`),
          about.maps.some((m) => m.reformat) ? el("div", { class: "actions" }, el("button", { onclick: () => go(about.maps.findIndex((m) => m.reformat)) }, "See the drives in a better format")) : null));
      }
      return out;
    }
    return { panel, format, gains, nowhere, here, names };
  }

  return { IDS, LOOKS, on, stateOf, tally, reasons, reformatted, start };
})();
if (typeof module !== "undefined") module.exports = Speed;
