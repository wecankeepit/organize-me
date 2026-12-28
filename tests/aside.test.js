const test = require("node:test");
const assert = require("node:assert");
const Aside = require("../organize_me/maps/aside.js");
const E = require("../organize_me/maps/engine.js");

test("the range of a random check agrees with published tables", () => {
  const near = (got, want) => got.forEach((x, i) => assert.ok(Math.abs(x - want[i]) < 0.0006, `${got} is not ${want}`));
  near(Aside.range(0, 50), [0, 0.0711]);
  near(Aside.range(1, 50), [0.0005, 0.1065]);
  near(Aside.range(5, 50), [0.0333, 0.2181]);
  near(Aside.range(50, 50), [0.9289, 1]);
});

test("a random check picks each file at most once, and all when there are few", () => {
  const got = Aside.pick([...Array(200).keys()], 50);
  assert.equal(new Set(got).size, 50);
  assert.deepEqual(Aside.pick([3, 1, 2], 50).sort(), [1, 2, 3]);
  const seen = new Set();
  for (let k = 0; k < 400; k++) for (const x of Aside.pick([...Array(20).keys()], 2)) seen.add(x);
  assert.equal(seen.size, 20);
});

test("a mark holds for its own folder and not for one whose name begins the same", () => {
  const files = [[1, "a/b"], [1, "a/bc"], [1, "a/b/c"], [2, "a/b"]];
  const at = { place: (i) => files[i], ext: () => "jpg", name: () => "x.jpg", part: () => ({ rule: "app", text: "t" }) };
  const rows = [0, 1, 2, 3];
  assert.deepEqual(Aside.matches({ root: 1, folder: "a/b", rule: "app", text: "t" }, rows, at), [0]);
  assert.deepEqual(Aside.matches({ root: 1, folder: "a/b", deep: true, rule: "app", text: "t" }, rows, at), [0, 2]);
  assert.deepEqual(Aside.matches({ root: 1, folder: "", deep: true, rule: "app", text: "" }, rows, at), [0, 1, 2]);
  assert.deepEqual(Aside.matches({ rule: "app", text: "other" }, rows, at), []);
  assert.deepEqual(Aside.matches({ rule: "app", text: "" }, rows, at), rows);
});

test("a collection is one box, however deep the map goes, and counts as one file", () => {
  const facet = (names, parent, code, collected) => E.prepareFacet({ id: "", names, parent, code: Uint8Array.from(code), collected: new Set(collected) });
  const d = { n: 4, size: new Float64Array([1, 1, 1, 1]), day: new Int32Array(4).fill(E.NO_DAY), whose: Uint8Array.from([0, 0, 3, 3]), copies: new Uint16Array(4).fill(1),
    sets: new Uint32Array(4), rank: new Uint16Array(4), facet: {
      when: facet(["", "2001", "2002", "Kept together: Postcards"], [0, 0, 0, 0], [1, 2, 3, 3], [3]),
      person: facet(["", "Nell", "Ivo", "Kept together: Postcards"], [0, 0, 0, 0], [1, 2, 3, 3], [3]) } };
  const root = E.group(d, [{ f: "person", d: 1 }, { f: "when", d: 1 }], "keep");
  assert.equal(root.kids.length, 3);
  const box = root.kids.find((g) => g.v === 3);
  assert.deepEqual([box.files, box.value, box.kids.length], [2, 1, 0]);
});

test("a collection's box is named as aside.py names it", () => {
  const vague = ["pictures", "bits"];
  assert.equal(Aside.boxName("Users/a/Pictures/Postcards", "DISC", vague), "Postcards");
  assert.equal(Aside.boxName("Users/a/Quilts/bits", "DISC", vague), "bits, in Quilts");
  assert.equal(Aside.boxName("", "DISC", vague), "DISC");
});
