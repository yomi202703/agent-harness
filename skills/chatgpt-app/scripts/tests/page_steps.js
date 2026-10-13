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
// empty line held open by ProseMirror's trailing <br>, and in an empty
// composer the app's message prediction as a widget decoration when
// `composer.widget` is set) and focus, the send button, and
// the selection as the page's Selection shows it (rangeCount, anchorNode,
// focusNode, getRangeAt(0)'s boundary points). A post-handler page may move
// the selection (`selection`): into another editor on the page ("other",
// whose text is `other`), to a caret inside the composer ("caret"), across
// both, anchored in the composer and focused in the other editor ("split")
// or the other way round ("split-back"), to two ranges, the composer's
// contents and then the other editor's ("two"), or away ("none"); finding
// 9:2. execCommand edits wherever the selection is, the
// other editor included, and its edits there are answered as `other`.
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
  // {node, start, end[, to][, also]}: the range, or none; `to` is where a
  // range that crosses editors ends, `also` a second range's editor.
  let sel = null;
  const elements = {};
  const timer = {};
  const record = page.guard
    ? {token: page.guard.token, armed: page.guard.armed, timer}
    : null;
  const window = {};
  if (record) window.__chatgptAppSendGuard = record;

  // Siblings linked as the DOM links them; `classes` for classList.
  const el = (nodeName, classes, childNodes, more) => {
    childNodes.forEach((c, i) => { c.nextSibling = childNodes[i + 1] || null; });
    return Object.assign({nodeType: 1, nodeName, childNodes, nextSibling: null,
                          classList: {contains: c => classes.includes(c)}},
                         more);
  };
  // ProseMirror's own markup (26.1007.30912): one <p> per line, an empty
  // one holding ProseMirror's trailing break; an empty composer's one <p>
  // carries the placeholder class, and, with `widget`, the app's message
  // prediction before that break, as a widget decoration with text.
  const paragraphs = (text, inside, widget) => {
    const empty = text === "";
    return text.split("\n").map(line => {
      const kids = line ? [{nodeType: 3, data: line}] : [];
      if (empty && widget)
        kids.push(el("SPAN", ["select-none", "ProseMirror-widget"],
                     [{nodeType: 3, data: widget}], {inside}));
      if (!line) kids.push(el("BR", ["ProseMirror-trailingBreak"], [], {inside}));
      return el("P", empty ? ["placeholder"] : [], kids, {inside});
    });
  };
  const element = id => {
    if (elements[id]) return elements[id];
    const e = {
      nodeType: 1, nodeName: "DIV",
      get childNodes() {
        return paragraphs(page.composer.text, e, page.composer.widget);
      },
      classList: {contains: c => c === "ProseMirror"},
      get innerText() { return page.composer.text; },
      get isConnected() { return page.composer.id === id; },
      contains(n) { return n === e || (!!n && n.inside === e); },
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
        moved(page.selection);
      }
      return;
    }
    if ((req.pause_on || []).includes(kind)) throw new Pause(n);
  };
  // Another editor on the page, holding the owner's text (`page.other`).
  const other = {
    nodeType: 1, nodeName: "DIV",
    get childNodes() { return paragraphs(page.other || "", other, null); },
    contains(n) { return n === other || (!!n && n.inside === other); },
  };
  const current = () => (page.composer ? element(page.composer.id) : null);
  const whole = node => ({node, start: 0, end: node.childNodes.length});
  // A handler that moved the selection: the page after it says where to.
  const moved = to => {
    if (to === "other") { sel = whole(other); page.active = "other"; }
    else if (to === "caret") {
      const n = current().childNodes.length;
      sel = {node: current(), start: n, end: n};
    } else if (to === "split") {
      sel = {node: current(), start: 0, end: other.childNodes.length, to: other};
    } else if (to === "split-back") {
      sel = {node: other, start: 0, end: current().childNodes.length,
             to: current()};
    } else if (to === "two") {
      sel = Object.assign(whole(current()), {also: other});
    } else if (to === "none") sel = null;
  };
  const document = {
    querySelector: () => current(),
    createRange: () => ({selectNodeContents(n) { Object.assign(this, whole(n)); }}),
    // Edits the editor the selection is in, whichever that is: the composer,
    // or the other editor (finding 9:4). A whole-contents range is replaced;
    // a caret takes an insertion at the end and a deletion of one character.
    execCommand(cmd, _ui, text) {
      if (!sel) return false;
      const e = current();
      const into = [sel.node, sel.to, sel.also].includes(other) ? "other"
        : sel.node === e && e.isConnected ? "composer" : null;
      if (!into || (cmd !== "insertText" && cmd !== "delete")) return false;
      if (into === "composer" && cmd === "insertText" && page.refuse_insert)
        return false;
      if (into === "composer" && cmd === "delete" && page.refuse_delete)
        return false;
      const old = into === "other" ? page.other || "" : page.composer.text;
      const all = sel.also || sel.start === 0
        && sel.end === (sel.to || sel.node).childNodes.length;
      let now = cmd === "insertText" ? (all ? text : old + text)
        : (all ? "" : old.slice(0, -1));
      // A composer that keeps only its first `insert_cap` characters, as
      // one with a length limit would (2026-10-13).
      if (into === "composer" && cmd === "insertText"
          && typeof page.insert_cap === "number")
        now = now.slice(0, page.insert_cap);
      if (into === "other") page.other = now;
      else page.composer.text = now;
      if (cmd === "insertText") inserted.push({into, text});
      return true;
    },
  };
  window.getSelection = () => ({
    get rangeCount() { return sel ? (sel.also ? 2 : 1) : 0; },
    get anchorNode() { return sel ? sel.node : null; },
    get focusNode() { return sel ? sel.to || sel.node : null; },
    getRangeAt(i) {
      if (!sel || i !== 0) throw new Error("IndexSizeError");
      return {startContainer: sel.node, startOffset: sel.start,
              endContainer: sel.to || sel.node, endOffset: sel.end};
    },
    removeAllRanges() { sel = null; },
    addRange(r) {
      sel = {node: r.node, start: r.start, end: r.end};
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
    other: page.other === undefined ? null : page.other,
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
