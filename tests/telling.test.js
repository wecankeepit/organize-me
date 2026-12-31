const test = require("node:test");
const assert = require("node:assert");
const Engine = require("../organize_me/maps/engine.js");
const Telling = require("../organize_me/maps/telling.js");

// Invented: the photos of two phones and some school papers, and one file that nobody can place.
const rows = [];
for (let i = 0; i < 12; i++) rows.push({ who: 1, where: 2, when: 1 + (i % 2) });
for (let i = 0; i < 6; i++) rows.push({ who: 2, where: 3, when: 2 });
for (let i = 0; i < 3; i++) rows.push({ who: 3, where: 5, when: 1 });
rows.push({ who: 1, where: 5, when: 1 }, { who: 0, where: 5, when: 0 });
const n = rows.length;
const facet = (id, label, asks, names, parent) => Engine.prepareFacet({ id, label, asks, names, parent, code: Uint8Array.from(rows, (r) => r[id]) });
const data = {
  n, once: false, size: new Float64Array(n).fill(5), day: Int32Array.from(rows, (r) => r.when * 400), whose: new Uint8Array(n), rank: new Uint16Array(n), sets: new Uint32Array(n), copies: new Uint16Array(n).fill(1),
  facet: {
    who: facet("who", "Wer", "Wem gehört es?", ["", "Ada", "Ben", "School"], [0, 0, 0, 0]),
    when: facet("when", "When", "When was it made?", ["", "2020", "2021"], [0, 0, 0]),
    where: facet("where", "Where it is now", "Which folder?", ["", "Laptop", "Phone A", "Phone B", "Papers", "School"], [0, 0, 1, 1, 1, 4]),
  },
};
const all = new Uint8Array(n).fill(1);

test("a path that nobody named gets a title, a motto and a sentence", () => {
  const tell = (...path) => Telling.tell(path, (id) => data.facet[id]);
  assert.deepEqual(tell({ f: "when", d: 1 }, { f: "kind", d: 1 }), { name: "Year by year, then by kind of file", motto: "Your files as a diary.", says: "One folder for each year. Inside it, one for each kind of file." });
  assert.equal(tell({ f: "when", d: 2 }).name, "Month by month");
  const year = Telling.tell([{ f: "when", d: 1 }, { f: "kind", d: 1 }], (id) => data.facet[id], true);
  assert.equal(year.name, "Month by month, then by kind of file", "all files are of one year, so the first step makes months");
  assert.match(year.says, /^One folder for each month/);
  const own = tell({ f: "who", d: 1 }, { f: "when", d: 2 }, { f: "kind", d: 1 });
  assert.equal(own.name, "Wer, then by month and kind of file");
  assert.equal(own.motto, "Wem gehört es?");
  assert.equal(own.says, "One folder for each answer to “Wem gehört es?”. Inside it, one for each month. In that, one for each kind of file.");
  assert.match(tell({ f: "kind", d: 1 }, { f: "who", d: 1 }).name, /then by “Wer”$/);
});

test("the picture shows the largest folders with files that really go there", () => {
  const p = Telling.plan(data, [{ f: "who", d: 1 }, { f: "when", d: 1 }], all);
  assert.deepEqual(p.rows.map((r) => [r.g.v, r.g.files]), [[1, 13], [2, 6], [3, 3]]);
  assert.deepEqual([p.more, p.left], [0, 1]);
  assert.deepEqual(p.rows[0].inside.map((g) => g.v), [1, 2]); // years in their order, though 2021 may be larger
  const seen = new Set();
  for (const r of p.rows) {
    assert.ok(r.files.length >= 2 && r.files.length <= 5);
    for (const x of r.files) {
      assert.equal(data.facet.who.code[x.i], r.g.v);
      assert.ok(p.from.includes(x.from));
      assert.ok(!seen.has(x.i));
      seen.add(x.i);
    }
  }
  assert.ok(new Set(p.rows[0].files.map((x) => x.from)).size === 2); // from the phone and from the school folder
});

test("a map without any folder has no picture", () => {
  assert.deepEqual(Telling.plan(data, [{ f: "who", d: 1 }], new Uint8Array(n)).rows, []);
});

test("a content that is there often is shown before one that is there once", () => {
  const some = { ...data, sets: Uint32Array.from(rows, (_, i) => (i < 3 ? 1 : i < 5 ? 2 : i < 7 ? 3 : 0)) };
  assert.deepEqual(Telling.repeated(some, all).map((x) => x.all), [[0, 1, 2], [3, 4], [7]]);
});

test("works with a final version and many drafts come first", () => {
  const work = { names: ["", "One", "Two"], code: Uint8Array.from(rows, (_, i) => (i < 3 ? 1 : i < 7 ? 2 : 0)) };
  const role = { names: ["", "Final version", "Working version"], code: Uint8Array.from(rows, (_, i) => (i === 0 ? 1 : i < 7 ? 2 : 0)) };
  assert.deepEqual(Telling.worked({ ...data, facet: { ...data.facet, work, role } }, all), [{ v: 1, done: 1, drafts: 2 }, { v: 2, done: 0, drafts: 4 }]);
});
