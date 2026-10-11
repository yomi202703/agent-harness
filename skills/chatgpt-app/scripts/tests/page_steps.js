// Runs one send step's own JavaScript, as ask.py generated it, against a small
// model of the page's DOM, for the stand-in in test_new_conversation.py.
//
// One JSON request per stdin line, one JSON result per stdout line. A request
// carries the step's source with the snapshot reader replaced by `__snap`, the
// page as the step starts (`pre`), and the page's handlers as events: each
// time the step runs the composer's focus handler, by `e.focus()` ("focus") or
// by a selection that focuses the unfocused composer ("select"; MDN, Selection
// and input focus), that is the step's next event. `posts[n]` is the page
// after the n-th event's handler ran; an event with no entry whose kind is in
// `pause_on` stops the step there and answers the page as it is at that
// moment, so the stand-in can run its handler and replay the step with the
// result. The model holds what the step reads and acts on: the send record on
// `window`, the snapshot, the composer's element, text (one <p> per line, an
// empty line held open by a trailing <br>) and focus, the selection,
// execCommand, and the send button.
"use strict";

class Pause {
  constructor(at) { this.at = at; }
}
const readline = require("readline");
const vm = require("vm");

function run(req) {
  let page = req.pre;
  const posts = req.posts || {};
  const events = [];
  let clicked = false;
  const inserted = [];
  let selected = null;
  const elements = {};
  const timer = {};
  const record = page.guard
    ? {token: page.guard.token, armed: page.guard.armed, timer}
    : null;
  const window = {};
  if (record) window.__chatgptAppSendGuard = record;

  const paragraphs = text => text.split("\n").map(line => ({
    nodeType: 1, nodeName: "P",
    childNodes: line
      ? [{nodeType: 3, data: line, nextSibling: null}]
      : [{nodeType: 1, nodeName: "BR", nextSibling: null, childNodes: [],
          classList: {contains: () => true}}],
  }));
  const element = id => {
    if (elements[id]) return elements[id];
    const e = {
      nodeType: 1, nodeName: "DIV",
      get childNodes() { return paragraphs(page.composer.text); },
      get innerText() { return page.composer.text; },
      get isConnected() { return page.composer.id === id; },
      focus() {
        if (page.composer.id !== id || page.active === id) return;
        page.active = id;
        handler("focus");
      },
      closest: () => form,
      getAttribute: () => null,
    };
    elements[id] = e;
    return e;
  };
  const button = {
    getAttribute: () => "Send",
    get disabled() { return false; },
    click() { clicked = true; },
  };
  const form = {
    querySelectorAll: sel => (sel === "button" && page.button ? [button] : []),
  };
  // The composer's focus handler runs: the page becomes the one after it.
  const handler = kind => {
    const n = events.length;
    events.push(kind);
    if (n in posts) {
      if (posts[n]) {
        page = posts[n];
        // A new document holds no record; the same one keeps it.
        if (!page.guard) delete window.__chatgptAppSendGuard;
      }
      return;
    }
    if ((req.pause_on || []).includes(kind)) throw new Pause(n);
  };
  const current = () => (page.composer ? element(page.composer.id) : null);
  const document = {
    querySelector: () => current(),
    createRange: () => ({selectNodeContents(n) { this.node = n; }}),
    execCommand(cmd, _ui, text) {
      const e = current();
      if (!selected || selected !== e) return false;
      if (cmd === "insertText") {
        if (page.refuse_insert) return false;
        page.composer.text = text;
        inserted.push(text);
        return true;
      }
      if (cmd === "delete") { page.composer.text = ""; return true; }
      return false;
    },
  };
  window.getSelection = () => ({
    removeAllRanges() { selected = null; },
    addRange(r) {
      selected = r.node;
      // Selecting into an editable element without focus focuses it.
      const e = current();
      if (r.node === e && e.isConnected && page.active !== page.composer.id) {
        page.active = page.composer.id;
        handler("select");
      }
    },
  });
  const context = {
    window, document,
    getSelection: window.getSelection,
    __snap: () => page.snapshot,
    setTimeout: () => timer, clearTimeout: () => {},
    JSON, Object, Array,
  };
  // `window.X` and bare globals are one object in a page.
  Object.defineProperty(window, "document", {value: document});
  const seen = () => ({
    events, clicked, inserted,
    composer: page.composer ? page.composer.text : null,
    active: page.active,
    record: window.__chatgptAppSendGuard === record && record !== null,
  });
  let answer;
  try {
    answer = vm.runInNewContext(req.js, context);
  } catch (err) {
    if (!(err instanceof Pause)) throw err;
    return Object.assign(seen(), {paused: err.at});
  }
  return Object.assign(seen(), {
    answer: typeof answer === "string" ? answer : null, paused: null});
}

readline.createInterface({input: process.stdin}).on("line", line => {
  let out;
  try {
    out = run(JSON.parse(line));
  } catch (err) {
    out = {error: String(err && err.stack || err)};
  }
  process.stdout.write(JSON.stringify(out) + "\n");
});
