const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../organize_me/maps/engine.js");
const D = require("../organize_me/maps/depths.js");
const H = require("../organize_me/maps/handover.js");

/** Invented files as {name, at, person, role, set, whose, bundled}. */
function make(rows) {
  const facet = (id) => {
    const [names, parent, seen] = [[""], [0], new Map([["", 0]])];
    const code = Uint32Array.from(rows, (r) => (function add(text) {
      if (!seen.has(text)) {
        const cut = text.lastIndexOf("/");
        const p = cut < 0 ? 0 : add(text.slice(0, cut));
        seen.set(text, names.push(text.slice(cut + 1)) - 1);
        parent.push(p);
      }
      return seen.get(text);
    })(r[id] ?? ""));
    return E.prepareFacet({ id, label: id, names, parent, code });
  };
  const met = new Set();
  const { length: n } = rows;
  return {
    n, names: rows.map((r) => r.name), size: new Float64Array(n).fill(1), day: new Int32Array(n), whose: Uint8Array.from(rows, (r) => r.whose ?? 0),
    bundled: Uint8Array.from(rows, (r) => r.bundled ?? 0), copies: new Uint16Array(n).fill(1), sets: Uint32Array.from(rows, (r) => r.set ?? 0),
    beside: Int32Array.from(rows, (r) => r.beside ?? 0),
    rank: Uint16Array.from(rows, (r) => (r.set && met.has(r.set) ? 1 : (met.add(r.set), 0))), once: true,
    facet: { person: facet("person"), role: facet("role"), where: facet("where") },
  };
}
const folder = (data, path) => E.findValue(data.facet.where, path.split("/"));
function inside(rows, picks, more = {}) {
  const data = make(rows);
  const plan = H.planInside(data, picks.map((x) => ({ once: false, ...x, v: folder(data, x.at) })), data.whose.map((w) => (w === 2 ? 0 : 1)), {
    label: (g) => data.facet[g.f].names[g.v], nameOf: (i) => data.names[i], today: (i) => data.names[i],
    folder: (v) => E.valuePath(data.facet.where, v).join("/"), on: () => "Disk", ...more, tops: (more.tops ?? []).map((t) => folder(data, t)),
  });
  const now = rows.map((r) => `${r.where}/${r.name}`);
  const then = rows.map((r, i) => (plan.to[i] < 0 ? now[i] : `${plan.shelves[plan.to[i]].path}/${plan.renamed.get(i) ?? r.name}`));
  assert.equal(new Set(then.map((x) => x.toLowerCase())).size, new Set(now.map((x) => x.toLowerCase())).size, "no two files end up at one place");
  return { data, plan, then };
}
const by = (f) => [{ f, d: 1 }];

test("only the picked folder changes, and what nothing sorts stays", () => {
  const { plan, then } = inside([
    { name: "1", where: "D/good/deep", person: "Ada" }, { name: "2", where: "D/good/deep", person: "Bram" }, { name: "3", where: "D/good/deep" },
    { name: "4", where: "D/good", person: "Ada" }, { name: "5", where: "D/other", person: "Ada" },
  ], [{ at: "D/good/deep", path: by("person") }]);
  assert.deepEqual(then, ["D/good/deep/Ada/1", "D/good/deep/Bram/2", "D/good/deep/3", "D/good/4", "D/other/5"]);
  assert.deepEqual([plan.there[2], plan.counts], [H.NOT_SORTED, [2]]);
});

test("loose files alone, and the innermost pick wins", () => {
  const rows = [
    { name: "1", where: "D/a", person: "Ada", role: "Final" }, { name: "2", where: "D/a", person: "Bram", role: "Draft" },
    { name: "3", where: "D/a/b", person: "Ada", role: "Draft" }, { name: "4", where: "D/a/b", person: "Bram", role: "Final" },
  ];
  assert.deepEqual(inside(rows, [{ at: "D/a", only: true, path: by("person") }]).then, ["D/a/Ada/1", "D/a/Bram/2", "D/a/b/3", "D/a/b/4"]);
  assert.deepEqual(inside(rows, [{ at: "D/a", path: by("person") }, { at: "D/a/b", path: by("role") }]).then, ["D/a/Ada/1", "D/a/Bram/2", "D/a/b/Draft/3", "D/a/b/Final/4"]);
});

test("nothing lands on what is there already, not even on a file that isn't named", () => {
  const { then, plan } = inside([
    { name: "x.txt", where: "D/a", person: "Ada" }, { name: "x.txt", where: "D/a/ada", person: "Ada" }, { name: "y", where: "D/a", person: "Bram" }, { name: "bram", where: "D/a" },
    { name: "z", where: "D/a", person: "Ada" }, { name: "Z", where: "D/a/ada", person: "" },
  ], [{ at: "D/a", path: by("person") }], { closed: [0, 0, 0, 0, 0, 1] });
  assert.equal(then[0], "D/a/ada/x (2).txt");
  assert.equal(then[2], "D/a/Bram (2)/y", "a new folder can't have the name of a file");
  assert.equal(then[4], "D/a/ada/z (2)");
  assert.deepEqual([plan.there[1], plan.what[5]], [H.THERE_ALREADY, H.CLOSED]);
});

test("libraries and projects stay whole, and further copies stay undecided", () => {
  const { plan, then } = inside([
    { name: "1", where: "D/a", person: "Ada", set: 1 }, { name: "1b", where: "D/a", person: "Ada", set: 1 }, { name: "2", where: "D/a", person: "Bram" },
    { name: "m", where: "D/a/tool/src", person: "Ada" }, { name: "p", where: "D/a/My.photoslibrary", person: "Bram", bundled: 1 }, { name: "app", where: "D/a", person: "Ada", whose: 2 },
  ], [{ at: "D/a", once: true, path: by("person") }], { tops: ["D/a/tool"] });
  assert.deepEqual(then.slice(2), ["D/a/Bram/2", "D/a/tool/src/m", "D/a/My.photoslibrary/p", "D/a/app"]);
  assert.deepEqual([...plan.what].slice(0, 2), [H.PLACED, H.COPY]);
  assert.deepEqual([plan.there[3], plan.there[4]], [H.IN_ONE_PIECE, H.IN_ONE_PIECE]);
});

test("a photo, its film and its edits are never parted", () => {
  const rows = [
    { name: "1.mov", where: "D/a", person: "Film", beside: -1 }, { name: "1.jpg", where: "D/a", person: "Ada" }, { name: "1.jpg.xmp", where: "D/a", beside: 1 },
    { name: "2.jpg", where: "D/a", person: "" }, { name: "2.nef", where: "D/a", person: "Bram", beside: 1 },
    { name: "3.jpg", where: "D/a", person: "Ada" }, { name: "3.aae", where: "D/a", beside: 1, whose: 2 },
  ];
  assert.deepEqual(inside(rows, [{ at: "D/a", path: by("person") }]).then, ["D/a/Ada/1.mov", "D/a/Ada/1.jpg", "D/a/Ada/1.jpg.xmp", "D/a/Bram/2.jpg", "D/a/Bram/2.nef", "D/a/Ada/3.jpg", "D/a/Ada/3.aae"]);
  const { plan } = inside(rows, [{ at: "D/a", path: by("person") }], { closed: [0, 0, 1, 0, 0, 0, 0] });
  assert.deepEqual([...plan.what].slice(0, 3), [H.STAYS, H.STAYS, H.CLOSED]);
  assert.equal(plan.there[0], H.WITH_ANOTHER);
});

test("they keep one name between them, and a copy goes with its photo", () => {
  const rows = [
    { name: "1.jpg", where: "D/a/x", person: "Ada" }, { name: "1.mov", where: "D/a/x", person: "Ada", beside: 1, set: 1 },
    { name: "1.jpg", where: "D/a/y", person: "Ada" }, { name: "1.mov", where: "D/a/y", person: "Ada", beside: 1, set: 1 }, { name: "1.MOV", where: "D/a/z", person: "Ada" },
    { name: "2.jpg", where: "D/a", person: "Bram" },
  ];
  assert.deepEqual(inside(rows, [{ at: "D/a", once: true, path: by("person") }]).then, ["D/a/Ada/1.jpg", "D/a/Ada/1.mov", "D/a/Ada/1 (2).jpg", "D/a/Ada/1 (2).mov", "D/a/Ada/1 (3).MOV", "D/a/Bram/2.jpg"]);
});

test("ways that divide a folder well, the person's own subjects first", () => {
  const many = Array.from({ length: 60 }, (_, k) => ({ name: `${k}`, where: "D/a", person: ["Ada", "Bram", "Cora"][k % 3], role: k ? "Final" : "Draft" }));
  const data = make(many);
  assert.deepEqual(D.ways(data, new Uint8Array(60).fill(1), ["person"]), [[{ f: "person", d: 1 }]], "one draft among 59 finals divides nothing");
  assert.equal(D.fair(data, "role", new Uint8Array(60).fill(1)), null);
});

test("where nearly all files share the first level of a subject, the level below divides them", () => {
  const rows = Array.from({ length: 60 }, (_, i) => ({ name: `${i}.txt`, where: "Disk/Desk", person: i % 20 ? `Garden/${["Pond", "Shed", "Hedge"][i % 3]}` : "House/Roof" }));
  const data = make(rows);
  assert.deepEqual(D.ways(data, new Uint8Array(60).fill(1), ["person"])[0], [{ f: "person", d: 2 }]);
});

test("the folder that is open", () => {
  assert.equal(D.opened([]), null);
  assert.equal(D.opened([{ f: "person", v: 1 }]), null);
  assert.deepEqual(D.opened([{ f: "where", v: 1 }, { f: "where", v: 4, only: true }, { f: "person", v: 2 }]), { v: 4, only: true, steps: 2 });
});
