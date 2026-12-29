/**
 * The list of works: every piece of work that has more than one version, found by its name, with the version that counts most
 * and all the others behind it. `list` and `find` touch no page, so the tests run them alone.
 */
const Works = (() => {
  const FINISHED = "Final version";
  const LATEST = "Latest version";
  const OTHER_FORMAT = "The final version in another format.";
  const STATES = { all: "All", done: "Finished", open: "In progress", unsure: "Not sure" };
  const NO_DAY = -2147483648;
  const PAGE = 100;

  /**
   * One entry for each work: {v, title, state, rows, day}. `rows` has one file for each content, the version that counts most first:
   * the final one, else the latest, else the newest. `reason(i)` is why file i has its role.
   */
  function list(data, reason) {
    const { role, work } = data.facet;
    if (!role || !work) return [];
    const found = new Map();
    for (let i = 0; i < data.n; i++) {
      const v = work.code[i];
      if (!v || work.collected?.has(v)) continue;           // things that were picked and kept together are no versions of one work
      if (!found.has(v)) found.set(v, { rows: [], sets: new Map() });
      const w = found.get(v);
      const set = data.sets[i];
      if (set && w.sets.has(set)) {
        const at = w.sets.get(set);
        if (data.rank[i] < data.rank[w.rows[at]]) w.rows[at] = i;
        continue;
      }
      if (set) w.sets.set(set, w.rows.length);
      w.rows.push(i);
    }
    const name = (i) => role.names[role.code[i]];
    const worth = (i) => (name(i) === FINISHED ? (reason(i) === OTHER_FORMAT ? 3 : 4) : name(i) === LATEST ? 2 : role.code[i] ? 1 : 0);
    return [...found].map(([v, { rows }]) => {
      rows.sort((a, b) => worth(b) - worth(a) || data.day[b] - data.day[a] || a - b);
      const best = worth(rows[0]);
      return { v, title: work.names[v], rows, state: best > 2 ? "done" : best ? "open" : "unsure", day: Math.max(...rows.map((i) => data.day[i])) };
    });
  }

  /** The works in this state whose title, or the name of any version, has all the words, in the chosen order. */
  function find(works, words, { state = "all", order = "name", plain = (s) => s.toLowerCase(), names = [] } = {}) {
    const wanted = plain(words).split(/\s+/).filter(Boolean);
    const has = (text) => wanted.every((w) => text.includes(w));
    const some = works.filter((w) => (state === "all" || w.state === state) && (!wanted.length || has(plain(w.title)) || w.rows.some((i) => names[i] && has(plain(names[i])))));
    const byName = (a, b) => a.title.localeCompare(b.title, undefined, { numeric: true, sensitivity: "base" }) || a.v - b.v;
    return some.sort(order === "new" ? (a, b) => b.day - a.day || byName(a, b) : order === "many" ? (a, b) => b.rows.length - a.rows.length || byName(a, b) : byName);
  }

  function start({ el, data, nf, plain, year, shownPath, folderPath, copyButton, needNames, needWhy, names, onMap, close }) {
    const view = document.getElementById("works");
    const now = { words: "", state: "all", order: "name", most: PAGE, open: null };
    let works = null;
    let made = null;
    let within = null;
    let reason = () => "";
    const when = (day) => (day === NO_DAY ? null : String(year(day)));
    const roleOf = (i, { role } = data.facet) => (role.code[i] ? role.names[role.code[i]] : "Role not sure");

    const version = (i) => {
      const folder = data.facet.where.code[i];
      const { kept } = data.facet;
      return el("li", {}, el("div", {}, el("b", {}, names()[i]), el("small", {}, [roleOf(i), when(data.day[i]), kept?.names[kept.code[i]]].filter(Boolean).join(", ")),
        el("small", {}, reason(i)), el("small", {}, shownPath(folder))), copyButton(folderPath(folder)));
    };
    function entry(w) {
      const best = w.rows[0];
      const box = el("details", {}, el("summary", {}, el("span", { class: "title" }, el("b", {}, w.title), el("small", {}, names()[best])), el("span", { class: `state ${w.state}` }, STATES[w.state]),
        el("span", { class: "n" }, `${nf.format(w.rows.length)} ${w.rows.length === 1 ? "version" : "versions"}`), el("span", { class: "n" }, when(w.day) ?? "no date")));
      // What is inside is made when it is first opened, because there can be thousands of works.
      const fill = () => box.childElementCount === 1 && box.append(el("ul", {}, ...w.rows.map(version)), el("div", { class: "actions" }, el("button", { onclick: () => onMap(w.v) }, "Show on the map")));
      box.addEventListener("toggle", () => box.open && fill());
      if (now.open === w.v) {
        fill();
        box.open = true;
      }
      return el("li", {}, box);
    }

    const count = el("p", { class: "soft", role: "status" });
    const rows = el("ul", { class: "list" });
    const only = el("div", { class: "only" });
    const apart = el("p", { class: "soft" });
    const more = el("button", { onclick: () => ((now.most += PAGE), fill()) });
    const field = el("input", { type: "search", placeholder: "Part of its name", "aria-label": "Find a piece of work", autocomplete: "off", spellcheck: "false" });
    const states = el("div", { class: "choice", role: "group", "aria-label": "Which works are shown" });
    const orders = el("div", { class: "choice", role: "group", "aria-label": "Order" });
    const set = (change) => {
      Object.assign(now, { most: PAGE, open: null }, change);
      fill();
    };
    const choice = (at, all, key) => at.replaceChildren(...(key === "order" ? ["Order"] : []), ...Object.entries(all).map(([id, name]) => el("button", { "aria-pressed": String(now[key] === id), onclick: () => set({ [key]: id }) }, name)));

    function fill() {
      const there = new Set(works.map((w) => w.state));
      choice(states, Object.fromEntries(Object.entries(STATES).filter(([id]) => id === "all" || there.has(id))), "state");
      choice(orders, { name: "Name", new: "Newest", many: "Most versions" }, "order");
      const some = find(within ? works.filter((w) => within.works.has(w.v)) : works, now.words, { state: now.state, order: now.order, plain, names: names() });
      count.textContent = some.length ? `${nf.format(some.length)} ${some.length === 1 ? "piece" : "pieces"} of work` : "No piece of work has this in its name. Files with only one version aren’t in this list: look for them in the maps.";
      only.hidden = !within;
      if (within) only.replaceChildren(el("span", {}, `Only those in: ${within.title}`), el("button", { onclick: () => ((within = null), fill()) }, "Show all"));
      const together = data.facet.work.collected.size;
      apart.hidden = !together || !!within;
      apart.textContent = `${nf.format(together)} ${together === 1 ? "collection" : "collections"} that you kept together ${together === 1 ? "is" : "are"} on the maps, and not in this list.`;
      rows.replaceChildren(...some.slice(0, now.most).map(entry));
      more.hidden = some.length <= now.most;
      more.textContent = `Show ${nf.format(Math.min(PAGE, some.length - now.most))} more`;
    }
    let typing = 0;
    field.addEventListener("input", () => {
      clearTimeout(typing);
      typing = setTimeout(() => set({ words: field.value }), 150);
    });
    view.append(
      el("div", {}, el("button", { class: "back", onclick: close }, "Back to the maps")),
      el("p", {}, "Every piece of work that has more than one version. Open one to see which is final, and the drafts behind it. This goes by names, folders and dates, so it can be wrong."),
      el("div", { class: "tools" }, field, states, orders), only, count, rows, el("div", {}, more), apart,
    );

    return {
      /** Draws the list, with one work open when `v` names it, or only the works of a group: {title, works}. Undefined leaves the group as it was. */
      async show(v, group) {
        const [why] = await Promise.all([needWhy(), needNames()]);
        reason = why;
        if (made !== data.facet.work) {         // marks in the page make the facets anew
          made = data.facet.work;
          works = list(data, reason);
        }
        if (group !== undefined) within = group;
        if (group) {
          Object.assign(now, { words: "", state: "all", most: PAGE, open: null });
          field.value = "";
        }
        if (v) {
          const w = works.find((x) => x.v === v);
          Object.assign(now, { words: w.title.replace(/ \(\d+\)$/, ""), state: "all", most: PAGE, open: v });
          field.value = now.words;
        }
        fill();
        if (v) rows.querySelector("details[open]")?.scrollIntoView({ block: "nearest" });
        else field.focus({ preventScroll: true });
      },
    };
  }

  return { list, find, start };
})();
if (typeof module !== "undefined") module.exports = Works;
