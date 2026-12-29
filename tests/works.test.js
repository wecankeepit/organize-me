const test = require("node:test");
const assert = require("node:assert");
const Works = require("../organize_me/maps/works.js");

// Invented: a talk with a final version in two formats and a copy, a book in progress, and a text whose role is open.
const names = ["Tide talk draft.pptx", "Tide talk final.pptx", "Tide talk.pdf", "Tide talk final.pptx", "Glass Orchard 1.docx", "Glass Orchard 2.docx", "Énergie.docx", "Énergie.gdoc", "alone.txt"];
const none = -2147483648;
const data = {
  n: names.length,
  day: [10, 20, 30, 20, 100, 200, none, 5, 1],
  sets: [0, 1, 0, 1, 0, 0, 0, 0, 0],
  rank: [0, 1, 0, 0, 0, 0, 0, 0, 0],
  facet: {
    role: { names: ["", "Working version", "Final version", "Latest version"], code: [1, 2, 2, 2, 1, 3, 0, 0, 2] },
    work: { names: ["", "Tide talk", "Glass Orchard", "Énergie"], code: [1, 1, 1, 1, 2, 2, 3, 3, 0] },
  },
};
const reason = (i) => (i === 2 ? "The final version in another format." : "");
const plain = (s) => s.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();

test("each work has its best version first, and each content once", () => {
  const all = Works.list(data, reason);
  assert.deepEqual(all.map((w) => [w.title, w.state, w.rows]), [["Tide talk", "done", [3, 2, 0]], ["Glass Orchard", "open", [5, 4]], ["Énergie", "unsure", [7, 6]]]);
  assert.equal(all[2].day, 5);
  assert.deepEqual(Works.list({ n: 0, facet: {} }, reason), []);
});

test("works are found by words in any order, by the name of a version, and by state", () => {
  const all = Works.list(data, reason);
  const found = (words, more) => Works.find(all, words, { plain, names, ...more }).map((w) => w.title);
  assert.deepEqual(found("orchard glass"), ["Glass Orchard"]);
  assert.deepEqual(found("draft"), ["Tide talk"]);
  assert.deepEqual(found("energie"), ["Énergie"]);
  assert.deepEqual(found("alone"), []);
  assert.deepEqual(found("", { state: "open" }), ["Glass Orchard"]);
  assert.deepEqual(found("").length, 3);
  assert.deepEqual(found("", { order: "new" }), ["Glass Orchard", "Tide talk", "Énergie"]);
  assert.deepEqual(found("", { order: "many" })[0], "Tide talk");
});

test("things that were picked and kept together are no work in the list", () => {
  const work = { ...data.facet.work, collected: new Set([1]) };
  assert.deepEqual(Works.list({ ...data, facet: { ...data.facet, work } }, reason).map((w) => w.title), ["Glass Orchard", "Énergie"]);
});
