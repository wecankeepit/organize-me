const test = require("node:test");
const assert = require("node:assert");
const Keeping = require("../organize_me/maps/keeping.js");

// Invented: Originals (1) with a disk (2) and a folder in a folder (3, 4), and a selection (5) with a suggestion (6) and what was added (7).
const base = { names: ["", "Originals", "Disk", "Users", "ada", "Curated selection", "Finished", "Added by you"], parents: [0, 0, 1, 2, 3, 0, 5, 5], files: [10, 11, 12, 10], spots: [4, 4, 3, 6], states: [0, 1, 0, 2], safe: [2, 0, 1, 0] };

test("what the person adds or takes out changes only the selection", () => {
  const files = (picks) => [...Keeping.rowsOf(base, new Map(picks), 7, 5).files];
  assert.deepEqual(files([]), [10, 11, 12, 10]);
  assert.deepEqual(files([[10, "out"], [12, "in"]]), [10, 11, 12, 12]);
  assert.deepEqual(files([[10, "in"]]), [10, 11, 12, 10], "it is in already");
  const there = { ...base, files: [10, 11, 12, 13], states: [0, 1, 0, 0] };
  assert.deepEqual([...Keeping.rowsOf(there, new Map([[10, "out"]]), 7, 5, (f) => (f === 13 ? 10 : f)).files], [10, 11, 12], "a copy that exists is taken out too, by its original");
  const rows = Keeping.rowsOf(base, new Map([[12, "in"]]), 7, 5);
  assert.deepEqual([rows.spots[4], rows.states[4]], [7, 2]);
});

test("the person's words about clouds: the nearest folder counts, and copies have one answer", () => {
  const where = { names: ["", "Disk", "School", "Slides", "Papers"], parent: [0, 0, 1, 2, 1], code: [2, 3, 4, 4, 1] };
  const go = (words, sets = [0, 0, 0, 0, 0]) => [...Keeping.fromClouds(Uint8Array.from([3, 3, 1, 0, 0]), sets, where, new Map(words))];
  assert.deepEqual(go([]), [3, 3, 1, 0, 0]);
  assert.deepEqual(go([[2, "yes"]]), [0, 0, 1, 0, 0]);
  assert.deepEqual(go([[2, "yes"], [3, "no"], [4, "no"]]), [0, 6, 6, 6, 0]);
  assert.deepEqual(go([[2, "yes"], [4, "no"]], [7, 0, 0, 7, 0]), [6, 0, 6, 6, 0], "a no for one copy holds for all");
});

test("a box is gray only when nothing in it exists", () => {
  const t = Keeping.tally({ n: 4, ...base }, base.parents);
  assert.deepEqual(t.all[1], [2, 1, 0, 0, 0]);
  assert.deepEqual(t.own[3], [1, 0, 0, 0, 0]);
  assert.deepEqual([[0, 0, 3], [1, 0, 9], [1, 5, 1], [0, 0, 0], [1, 0, 0, 0, 5]].map(Keeping.kindOf), ["planned", "there", "likely", "there", "near"]);
});

test("the room of a drive counts copies that exist by size and suggested ones in whole blocks", () => {
  const rows = { n: 4, spots: [1, 1, 1, 2], states: [0, 2, 2, 2] };
  const [disk] = Keeping.roomsOf(rows, [10, 5, 8, 100], [{ name: "Disk", total: 99, free: 50, block: 8 }], (v, planned) => (v === 1 ? "Disk" : null));
  assert.deepEqual([disk.files, disk.coming], [10, 16]);
});

test("folders with one folder in them become one box", () => {
  const leaf = { v: 4, kids: [] };
  const root = { v: 1, kids: [{ v: 2, kids: [{ v: 3, kids: [leaf] }] }] };
  const [box] = Keeping.squash(root, (g) => base.names[g.v]).kids;
  assert.deepEqual([box.title, box.v, box.kids.length], ["Disk / Users / ada", 4, 0]);
});

test("a copy in the same place is only half a backup", () => {
  // Files 0 to 3 are originals on the disk; 4 is a copy of 0 on the spare one, 5 a likely copy of 1 in a cloud, 6 a copy of 2 on both; 3 is only suggested there.
  const rows = { files: [0, 1, 2, 3, 4, 5, 6, 7, 3], spots: [1, 1, 1, 1, 2, 3, 2, 3, 2], states: [0, 0, 0, 0, 0, 1, 0, 0, 2] };
  const origin = (f) => ({ 4: 0, 5: 1, 6: 2, 7: 2 })[f] ?? f;
  const drive = (v) => ["", "disk", "spare", "cloud"][v];
  const said = (place) => {
    const { safe, near } = Keeping.safety(rows, 8, origin, drive, place);
    return [[...safe].slice(0, 4), [...near]];
  };
  assert.deepEqual(said((d) => (d === "cloud" ? "cloud" : "here")), [[1, 2, 3, 0], [0, 0, 0, 0, 1, 0, 1, 0, 0]]);
  assert.deepEqual(said((d) => d), [[3, 2, 3, 0], [0, 0, 0, 0, 0, 0, 0, 0, 0]]);
});
