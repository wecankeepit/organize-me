const test = require("node:test");
const assert = require("node:assert");
const E = require("../organize_me/maps/engine.js");
const Speed = require("../organize_me/maps/speed.js");

// Invented: five files that need fast (two), middle, slow and slow storage, on slow, fast, fast, slow and unknown storage.
const tiers = ["", "Fast storage", "Middle storage", "Slow storage"];
const pace = E.prepareFacet({ id: "pace", names: [...tiers, "Recent", "Years", "Old"], parent: [0, 0, 0, 0, 1, 2, 3], code: [4, 4, 5, 6, 6] });
const speed = E.prepareFacet({ id: "speed", names: [...tiers, "Speed not known", "BIG", "Mac", "G"], parent: [0, 0, 0, 0, 0, 3, 1, 4], code: [5, 6, 6, 5, 7] });
const fit = E.prepareFacet({ id: "fit", names: ["", "right", "waits", "spare", "away", "carried", "open"], parent: [0, 0, 0, 0, 0, 0, 0], code: [2, 1, 3, 1, 1] });
const data = { n: 5, size: [10, 20, 5, 6, 7], day: new Array(5).fill(E.NO_DAY), sets: new Array(5).fill(0), rank: new Array(5).fill(0), copies: new Array(5).fill(1), whose: new Array(5).fill(0), facet: { pace, speed, fit } };

test("a box has a state only when its files share it", () => {
  const box = (needs, now, zoom) => Speed.stateOf(data, { f: "speed", v: now, up: { f: "pace", v: needs } }, zoom);
  assert.equal(Speed.stateOf(data, { f: "pace", v: 1 }), null, "some of them wait and some don't");
  assert.deepEqual([box(4, 5), box(4, 6), box(5, 6), box(6, 5), box(6, 7), box(4, 7)], [1, 0, 2, 0, 0, 5]);
  assert.equal(Speed.stateOf(data, { f: "pace", v: 4 }, [{ f: "speed", v: 5 }]), 1, "a look inside counts as a box around it");
  assert.equal(Speed.stateOf(data, { row: 2 }), 2);
  assert.equal(Speed.stateOf(data, { f: "fit", v: 3 }), 2);
});

test("the sums for the panel", () => {
  assert.deepEqual(Speed.tally(data, [1, 1, 1, 1, 0]).map((t) => [t.files, t.bytes, t.states[1]]), [[2, 30, 10], [1, 5, 0], [1, 6, 0]]);
  assert.deepEqual(Speed.reasons(data, [1, 1, 1, 1, 1]).map((r) => [r.name, r.bytes]), [["Recent", 30], ["Old", 13], ["Years", 5]]);
});

test("a drive in a better format is as large as before", () => {
  const [a, b] = Speed.reformatted([{ name: "BIG", total: 100, free: 40, lost: 20, other: 10, better: { options: [{ to: "APFS", as: "APFS", lost: 2, room: 18 }] } }, { name: "Mac", total: 9 }]);
  assert.deepEqual([a.free, a.lost, a.won, a.total, a.then], [40, 2, 18, 100, "APFS"]);
  assert.equal(b.then, undefined);
});
