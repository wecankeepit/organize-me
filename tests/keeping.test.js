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

test("a box is gray only when nothing in it exists", () => {
  const t = Keeping.tally({ n: 4, ...base }, base.parents);
  assert.deepEqual(t.all[1], [2, 1, 0]);
  assert.deepEqual(t.own[3], [1, 0, 0]);
  assert.deepEqual([[0, 0, 3], [1, 0, 9], [1, 5, 1], [0, 0, 0]].map(Keeping.kindOf), ["planned", "there", "likely", "there"]);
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
