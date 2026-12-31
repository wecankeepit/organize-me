const test = require("node:test");
const assert = require("node:assert");
const E = require("../organize_me/maps/engine.js");
const Space = require("../organize_me/maps/space.js");

// Invented: a disk listed from its top (1) with two folders (2, 3), two folders (4, 5) that share one drive, and a cloud drive (6). The last file is hidden.
const where = E.prepareFacet({ id: "where", names: ["", "BIG", "photos", "films", "Letters", "Songs", "Cloud"], parent: [0, 0, 1, 1, 0, 0, 0], code: [2, 3, 4, 5, 6, 2] });
const data = { n: 6, size: [10, 20, 5, 6, 7, 4], day: new Array(6).fill(E.NO_DAY), sets: new Array(6).fill(0), rank: new Array(6).fill(0), copies: new Array(6).fill(1), whose: new Array(6).fill(0), facet: { where } };
const drives = [
  { name: "BIG", roots: ["BIG"], top: true, total: 100, free: 50, lost: 6, other: 10, block: 2 },
  { name: "Mac", roots: ["Letters", "Songs"], top: false, total: 40, free: 29, lost: 0, other: 0, block: 1 },
  { name: "Cloud", roots: ["Cloud"], top: false },
];
const sizes = [34, 11, 7];
const wrap = (keep, zoom) => Space.wrap(data, E.group(data, [{ f: "where", d: 2 }], "size", keep), keep, drives, sizes, zoom);

test("a drive is as large as it is, and its parts add up", () => {
  const root = wrap([1, 1, 1, 1, 1, 0]);
  assert.deepEqual(root.kids.map((g) => [g.drive.name, g.value, g.files]), [["BIG", 100, 2], ["Mac", 40, 2], ["Cloud", 7, 1]]);
  assert.deepEqual(root.kids[0].kids.map((g) => [g.part ?? where.names[g.v], g.value]), [["free", 50], ["films", 20], ["photos", 10], ["other", 10], ["lost", 6], ["hidden", 4]]);
  assert.equal(root.files, 5, "free space is no file");
  assert.equal(root.value, 147);
});

test("folders that share free space have it once, and a look inside a drive keeps exactly its files", () => {
  const [, mac] = wrap([1, 1, 1, 1, 1, 1]).kids;
  assert.deepEqual(mac.kids.map((g) => g.part ?? where.names[g.v]), ["free", "Songs", "Letters"]);
  assert.deepEqual([...E.rowsInside(data, [E.stepFor(mac)])], [0, 0, 1, 1, 0, 0]);
  assert.deepEqual([...E.rowsInside(data, [E.stepFor(wrap([1, 1, 1, 1, 1, 1]).kids[0])])], [1, 1, 0, 0, 0, 1]);
});

test("files that all lie in one folder belong to its drive", () => {
  const keep = [0, 0, 0, 1, 0, 0];
  const plain = E.filesAsBoxes(data, E.group(data, [{ f: "where", d: 2 }], "size", keep), keep, "size");
  const root = Space.wrap(data, plain, keep, drives, sizes);
  const mac = root.kids.find((g) => g.drive.name === "Mac");
  assert.deepEqual(mac.kids.map((g) => g.part ?? g.row), ["free", 3, "hidden"]);
  assert.deepEqual(root.kids.map((g) => g.drive.name), ["BIG", "Mac"], "a drive of known size stays, though none of its files is shown");
});

test("a drive doesn't count as a level for the colours", () => {
  const placed = Space.skipDrives(E.layout(wrap([1, 1, 1, 1, 1, 1]), { x: 0, y: 0, w: 900, h: 600 }));
  const films = placed.find((b) => b.g.f === "where" && b.g.v === 3);
  assert.deepEqual([films.depth, films.top === films.g], [1, true]);
});

test("files beyond the largest ones keep their room", () => {
  const many = { ...data, n: 200, size: new Array(200).fill(1), day: new Array(200).fill(E.NO_DAY), sets: new Array(200).fill(0), rank: new Array(200).fill(0), copies: new Array(200).fill(1), whose: new Array(200).fill(0), facet: { where: E.prepareFacet({ id: "where", names: ["", "Songs"], parent: [0, 0], code: new Array(200).fill(1) }) } };
  const keep = new Array(200).fill(1);
  const plain = E.filesAsBoxes(many, E.group(many, [{ f: "where", d: 2 }], "size", keep), keep, "size");
  const [stick] = Space.wrap(many, plain, keep, [{ name: "Stick", roots: ["Songs"], total: 300, free: 100, lost: 0, other: 0, block: 1 }], [200]).kids;
  assert.deepEqual([stick.files, stick.bytes, stick.value], [200, 200, 300]);
  assert.deepEqual(stick.kids.filter((k) => k.part).map((k) => [k.part, k.value]), [["free", 100], ["rest", 50]]);
});

test("a cloud drive is as large as its plan, also when the free part isn't known", () => {
  const cloud = (more) => Space.wrap(data, E.group(data, [{ f: "where", d: 2 }], "size", [1, 1, 1, 1, 1, 1]), [1, 1, 1, 1, 1, 1], [...drives.slice(0, 2), { ...drives[2], cloud: true, total: 70, own: 7, lost: 0, block: 1, ...more }], sizes).kids.find((g) => g.drive.name === "Cloud");
  const partsOf = (g) => [g.value, g.kids.filter((k) => k.part).map((k) => [k.part, k.value])];
  assert.deepEqual(partsOf(cloud({ free: 40, other: 23 })), [70, [["free", 40], ["other", 23]]]);
  assert.deepEqual(partsOf(cloud({ unclear: 63, other: 0 })), [70, [["unclear", 63]]]);
});

test("the free space of all drives is the sum of what each one shows", () => {
  const TB = 1e12;
  const some = [{ total: 4 * TB, free: 3 * TB }, { cloud: true, total: 3 * 1024 ** 4, free: 512 * 1024 ** 3 }, { cloud: true, total: 1024 ** 4, unclear: 1024 ** 4 }, { name: "size not known" }];
  assert.deepEqual(Space.together(some), { free: 3 * TB + 512e9, total: 7 * TB });
  assert.deepEqual(Space.together([]), { free: 0, total: 0 });
});
