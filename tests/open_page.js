/**
 * Opens a finished maps page without a browser, and does what a person would: opens every map, presses "Choose this map" where it is there, and saves the description.
 *
 *     node tests/open_page.js maps.html FOLDER ["#address" ...]
 *
 * The page's own scripts run as they are, with a small stand-in for a browser's page: elements, clicks, the address and the browser's memory. Everything has one size and nothing is
 * drawn, so this says nothing about looks. What the stand-in doesn't have is an error, and never passed over. Each saved ZIP goes to FOLDER, and one line of JSON for each
 * map says how it went: {map, chosen, zip, figures, error}. Addresses are opened after the maps, such as one that shows another arrangement inside a folder.
 */
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const [, , file, out, ...addresses] = process.argv;
const PATIENCE = 60000; // milliseconds for one map
const EMPTY = new Set(["meta", "input", "br", "link", "img", "hr"]);

// ---------- a page ----------

class Node {
  parentNode = null;
  get parentElement() { return this.parentNode; }
  remove() {
    if (this.parentNode) this.parentNode.childNodes.splice(this.parentNode.childNodes.indexOf(this), 1);
    this.parentNode = null;
  }
  before(...some) {
    for (const x of some) this.parentNode.insertBefore(x, this);
  }
}
class Text extends Node {
  constructor(text) { super(); this.textContent = String(text); }
}
class Style {
  setProperty(name, value) { this[name] = value; }
  removeProperty(name) { delete this[name]; }
}
/** Properties that are attributes too, as text or as yes and no. */
const TEXTS = { id: "id", className: "class", title: "title", href: "href", download: "download", type: "type", placeholder: "placeholder" };
const SWITCHES = { hidden: "hidden", disabled: "disabled", open: "open" };

class Element extends Node {
  constructor(tag) {
    super();
    Object.assign(this, { localName: tag, tagName: tag.toUpperCase(), childNodes: [], attributes: new Map(), heard: new Map(), style: new Style(), scrollTop: 0, scrollLeft: 0, value: "" });
    this.dataset = new Proxy({}, {
      get: (_, k) => this.attributes.get(`data-${String(k)}`),
      set: (_, k, v) => (this.attributes.set(`data-${String(k)}`, String(v)), true),
      has: (_, k) => this.attributes.has(`data-${String(k)}`),
      deleteProperty: (_, k) => (this.attributes.delete(`data-${String(k)}`), true),
    });
    const words = () => this.className.split(/\s+/).filter(Boolean);
    this.classList = {
      contains: (x) => words().includes(x),
      add: (...some) => void (this.className = [...new Set([...words(), ...some])].join(" ")),
      remove: (...some) => void (this.className = words().filter((x) => !some.includes(x)).join(" ")),
      toggle: (x, yes = !words().includes(x)) => (this.classList[yes ? "add" : "remove"](x), yes),
    };
  }
  setAttribute(k, v) {
    this.attributes.set(k, String(v));
    if (k === "value") this.value = String(v);
  }
  getAttribute(k) { return this.attributes.get(k) ?? null; }
  hasAttribute(k) { return this.attributes.has(k); }
  removeAttribute(k) { this.attributes.delete(k); }
  toggleAttribute(k, yes = !this.hasAttribute(k)) { return yes ? this.setAttribute(k, "") : this.removeAttribute(k), yes; }
  get checked() { return this.ticked ?? this.hasAttribute("checked"); }
  set checked(yes) { this.ticked = !!yes; }

  get children() { return this.childNodes.filter((x) => x instanceof Element); }
  get firstChild() { return this.childNodes[0] ?? null; }
  get lastChild() { return this.childNodes.at(-1) ?? null; }
  get firstElementChild() { return this.children[0] ?? null; }
  get isConnected() { return this === document.documentElement || !!this.parentNode?.isConnected; }
  get textContent() { return this.childNodes.map((x) => x.textContent).join(""); }
  set textContent(text) { this.replaceChildren(...(text === "" || text == null ? [] : [text])); }
  insertBefore(x, next) {
    const node = x instanceof Node ? x : new Text(x);
    node.remove();
    const at = next ? this.childNodes.indexOf(next) : this.childNodes.length;
    if (at < 0) throw new Error("insertBefore: the next element isn't here");
    this.childNodes.splice(at, 0, node);
    node.parentNode = this;
    return node;
  }
  append(...some) { for (const x of some) this.insertBefore(x, null); }
  prepend(...some) {
    const first = this.firstChild;
    for (const x of some) this.insertBefore(x, first);
  }
  replaceChildren(...some) {
    for (const x of [...this.childNodes]) x.remove();
    this.append(...some);
  }
  contains(x) {
    for (let at = x; at; at = at.parentNode) if (at === this) return true;
    return false;
  }

  matches(selector) { return selector.split(",").some((one) => fits(this, one.trim().split(/\s+/))); }
  closest(selector) {
    for (let at = this; at; at = at.parentNode) if (at.matches(selector)) return at;
    return null;
  }
  querySelectorAll(selector) {
    const all = [];
    const walk = (e) => e.children.forEach((x) => (x.matches(selector) && all.push(x), walk(x)));
    walk(this);
    return all;
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }

  addEventListener(kind, act) { this.heard.set(kind, [...(this.heard.get(kind) ?? []), act]); }
  /** Whether a person could press it: it and all around it are on the page and shown. */
  get shown() {
    for (let at = this; at; at = at.parentNode) if (at.hidden) return false;
    return this.isConnected;
  }
  click() {
    if (this.disabled) return;
    if (this.localName === "a" && this.hasAttribute("download")) return void saved.push(this);
    const event = { type: "click", target: this, button: 0, preventDefault() {}, stopPropagation() { this.stopped = true; } };
    for (let at = this; at && !event.stopped; at = at.parentNode) for (const act of at.heard.get("click") ?? []) act.call(at, Object.assign(event, { currentTarget: at }));
  }
  focus() {}
  scrollIntoView() {}
  get clientWidth() { return this.shown ? 960 : 0; }
  get clientHeight() { return this.shown ? 640 : 0; }
  get offsetWidth() { return this.clientWidth; }
  get offsetHeight() { return this.clientHeight; }
  getBoundingClientRect() { return { left: 0, top: 0, right: this.clientWidth, bottom: this.clientHeight, x: 0, y: 0, width: this.clientWidth, height: this.clientHeight }; }
  getContext() { return this.localName === "canvas" ? (this.pen ??= pen()) : undefined; }
}
for (const [name, attribute] of Object.entries(TEXTS)) Object.defineProperty(Element.prototype, name, { get() { return this.getAttribute(attribute) ?? ""; }, set(v) { this.setAttribute(attribute, v); } });
for (const [name, attribute] of Object.entries(SWITCHES)) Object.defineProperty(Element.prototype, name, { get() { return this.hasAttribute(attribute); }, set(v) { this.toggleAttribute(attribute, !!v); } });

function pen() {
  const some = { measureText: (text) => ({ width: 7 * String(text).length }) };
  for (const name of ["beginPath", "clip", "fill", "fillRect", "fillText", "clearRect", "lineTo", "moveTo", "rect", "restore", "save", "scale", "setLineDash", "setTransform", "stroke", "strokeRect"]) some[name] = () => {};
  return some;
}

/** Selectors as the page uses them: a tag, #id, .class and [attribute], also several in one, and one inside another. */
function fits(e, parts) {
  const last = parts.at(-1);
  const rest = last.replace(/^[a-z][a-z0-9]*|[#.][\w-]+|\[[\w-]+(="[^"]*")?\]/gi, "");
  if (rest) throw new Error(`the stand-in doesn't know the selector ${parts.join(" ")}`);
  for (const [one] of last.matchAll(/^[a-z][a-z0-9]*|[#.][\w-]+|\[[^\]]+\]/gi)) {
    const [name, value] = one.slice(1, -1).split("=");
    const yes = one[0] === "#" ? e.id === one.slice(1) : one[0] === "." ? e.classList.contains(one.slice(1)) : one[0] === "[" ? e.hasAttribute(name) && (value === undefined || e.getAttribute(name) === value.slice(1, -1)) : e.localName === one.toLowerCase();
    if (!yes) return false;
  }
  if (parts.length === 1) return true;
  for (let up = e.parentNode; up; up = up.parentNode) if (fits(up, parts.slice(0, -1))) return true;
  return false;
}

/** The elements of a page that build.py wrote, and its scripts to run. */
function read(html) {
  const top = new Element("html");
  const scripts = [];
  const plain = (s) => s.replace(/&(lt|gt|quot|amp|#39);/g, (_, x) => ({ lt: "<", gt: ">", quot: '"', amp: "&", "#39": "'" })[x]);
  let at = top;
  const step = /<!--[\s\S]*?-->|<!doctype[^>]*>|<(\/?)([a-z][a-z0-9]*)((?:\s+[a-z-]+(?:="[^"]*")?)*)\s*>|[^<]+/giy;
  while (step.lastIndex < html.length) {
    const from = step.lastIndex;
    const got = step.exec(html);
    if (!got) throw new Error(`the stand-in can't read the page at: ${html.slice(from, from + 80)}`);
    const [all, closing, name, attributes] = got;
    if (!name) {
      if (all[0] !== "<") at.append(plain(all));
    } else if (closing) at = at.localName === name.toLowerCase() ? at.parentNode ?? at : at;
    else if (name !== "html") {
      const e = new Element(name.toLowerCase());
      for (const [, k, v] of attributes.matchAll(/([a-z-]+)(?:="([^"]*)")?/gi)) e.setAttribute(k, plain(v ?? ""));
      at.append(e);
      if (name === "script" || name === "style") {
        const end = html.indexOf(`</${name}>`, step.lastIndex);
        const text = html.slice(step.lastIndex, end);
        e.append(text);
        if (name === "script" && !e.type) scripts.push(text);
        step.lastIndex = end + name.length + 3;
      } else if (!EMPTY.has(e.localName)) at = e;
    }
  }
  return { top, scripts };
}

// ---------- a browser around it ----------

const saved = [];
const blobs = new Map();
const memory = new Map();
const heard = new Map();
const { top, scripts } = read(fs.readFileSync(file, "utf8"));
const document = {
  documentElement: top, title: "", body: top.querySelector("body"),
  getElementById: (id) => (top.querySelectorAll(`#${id}`)[0] ?? null),
  querySelector: (s) => top.querySelector(s), querySelectorAll: (s) => top.querySelectorAll(s),
  createElement: (tag) => new Element(tag), createElementNS: (_, tag) => new Element(tag),
  addEventListener() {},
};
const location = { hash: "", href: "file:///maps.html" };
const move = (_, __, to) => void (location.hash = to);
const around = {
  document, location, innerWidth: 1280, innerHeight: 800, devicePixelRatio: 1,
  history: { pushState: move, replaceState: move, back() { throw new Error("the stand-in has no way back"); } },
  localStorage: { getItem: (k) => memory.get(k) ?? null, setItem: (k, v) => void memory.set(k, String(v)), removeItem: (k) => void memory.delete(k) },
  navigator: { clipboard: { writeText: async () => {} } },
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  getComputedStyle: () => ({ getPropertyValue: () => "#888888", color: "#888888", fontFamily: "sans-serif" }),
  requestAnimationFrame: (act) => setTimeout(() => act(performance.now()), 0),
  scrollTo() {},
  addEventListener: (kind, act) => heard.set(kind, act),
};
around.window = globalThis;
for (const [name, value] of Object.entries(around)) Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
URL.createObjectURL = (blob) => (blobs.set(`blob:${blobs.size}`, blob), `blob:${blobs.size - 1}`);
URL.revokeObjectURL = (url) => blobs.delete(url);

// ---------- a person ----------

/** Whatever goes wrong on the page, also where nobody waits for it, such as after a click. */
let wrong = null;
for (const kind of ["uncaughtException", "unhandledRejection"]) process.on(kind, (e) => (wrong ??= e?.stack ?? String(e)));

async function until(what, test) {
  const end = Date.now() + PATIENCE;
  for (;;) {
    if (wrong) throw new Error(wrong);
    const got = test();
    if (got) return got;
    if (Date.now() > end) throw new Error(`waited in vain for ${what}`);
    await new Promise((done) => setTimeout(done, 5));
  }
}
const $ = (selector) => document.querySelector(selector);
async function to(address) {
  location.hash = address;
  heard.get("popstate")();
  await new Promise((done) => setTimeout(done, 20));
}
const button = () => document.querySelectorAll(".choose").find((b) => b.shown);

async function choose(name, open, k) {
  const said = { map: name, chosen: false };
  try {
    await open();
    await new Promise((done) => setTimeout(done, 20));
    if (wrong) throw new Error(wrong);
    if (!button()) return said;
    said.chosen = true;
    said.button = button().textContent;
    button().click();
    const save = await until("the page of the chosen map", () => $("#future .keep .go"));
    said.title = $("#future h2").textContent;
    said.figures = document.querySelectorAll("#future .figures li").map((x) => x.textContent);
    save.click();
    const status = await until("the saved file", () => [$("#future .keep [role=\"status\"]").textContent].find((x) => /^Saved|could not/.test(x)));
    if (!status.startsWith("Saved")) throw new Error(status);
    const link = saved.pop();
    said.zip = path.join(out, `${k}.zip`);
    fs.writeFileSync(said.zip, Buffer.from(await blobs.get(link.href).arrayBuffer()));
  } catch (e) {
    said.error = e.stack;
    wrong = null; // the next map gets its own chance
  }
  return said;
}

(async () => {
  for (const script of scripts) vm.runInThisContext(script, { filename: path.basename(file) });
  await until("the maps", () => {
    if (/could not be opened/.test($("#count").textContent)) throw new Error($("#count").textContent);
    return $("#gallery .card h3");
  });
  const names = document.querySelectorAll("#gallery .card h3").map((x) => x.textContent);
  let k = 0;
  const tell = (said) => process.stdout.write(`${JSON.stringify(said)}\n`);
  for (const [i, name] of names.entries()) {
    tell(await choose(name, async () => {
      await to("#");
      (await until("the card", () => document.querySelectorAll("#gallery .card")[i])).click();
    }, k++));
  }
  for (const address of addresses) tell(await choose(address, () => to(address), k++));
})().then(() => process.exit(0), (e) => {
  console.error(e.stack);
  process.exit(1);
});
