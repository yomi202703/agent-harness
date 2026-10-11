// Runs one send step's own JavaScript, as ask.py generated it, against a small
// model of the page's DOM, for the stand-in in test_new_conversation.py.
//
// One JSON request per stdin line, one JSON result per stdout line. A request
// carries the step's source with the snapshot reader replaced by `__snap`, the
// page before the composer's focus (`pre`) and, when the focus handler changes
// the page, after it (`post`). The model holds what the step reads and acts on:
// the send record on `window`, the snapshot, the composer's element and text
// (one <p> per line, an empty line held open by a trailing <br>), the
// selection, execCommand, and the send button.
"use strict";
const readline = require("readline");
const vm = require("vm");

function run(req) {
  let page = req.pre;
  let focused = false;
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
        if (focused || page.composer.id !== id) return;
        focused = true;
        if (req.post) {
          page = req.post;
          // A new document holds no record; the same one keeps it.
          if (!page.guard) delete window.__chatgptAppSendGuard;
        }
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
    addRange(r) { selected = r.node; },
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
  const answer = vm.runInNewContext(req.js, context);
  return {
    answer: typeof answer === "string" ? answer : null,
    focused, clicked, inserted,
    composer: page.composer ? page.composer.text : null,
    record: window.__chatgptAppSendGuard === record && record !== null,
  };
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
