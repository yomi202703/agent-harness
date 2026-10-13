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
//
// Insertion cost (2026-10-13). `native` counts the work units the page spends
// inserting, and the model spends them for real: execCommand('insertText')
// runs, as Chromium's TypingCommand does, one insertion per line and one
// paragraph separator between lines, and each separator here walks every
// paragraph the composer holds by then (selection, layout and whitespace
// work on a growing document), so a prompt of n lines costs about n*n/2. A
// paste is parsed once, as ProseMirror parses a pasted slice: one unit a
// line. The model is of the shape of that cost, not of its size: measured
// on ProseMirror 1.38.1 in a headless Chromium shell (not the app),
// execCommand took 1.0 s at 30 kB, 16 s at 100 kB and 140 s at 300 kB, and
// the paste 0.9 s at 1.2 MB (reference/ui-contract.md).
//
// The paste (a ClipboardEvent dispatched on the composer) is read as the
// app's own paste handler reads it with the composer in plain-text mode,
// which every managed instance runs (ask.py PLAIN_TEXT_SETTING; 26.1007.30912
// bundle and sends, 2026-10-13): only text/plain counts, and a paste without
// it inserts nothing, text/html or not; text/plain of 5000 UTF-16 units or
// more becomes a "Pasted text" file attachment (`attached`), not composer
// text; anything shorter has each CR or CRLF turned into a newline and goes
// in as one literal paragraph per line, every space and empty line kept,
// replacing a selection of the composer's whole contents and otherwise
// joining its text at the end (an open slice at the caret the last paste
// left).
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
  const attached = [];
  const pastes = [];
  let native = 0;
  // One paragraph separator's work on a document of `n` paragraphs.
  const separator = n => {
    let walked = 0;
    for (let i = 0; i < n; i++) walked += 1;
    native += walked;
  };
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
      dispatchEvent(ev) {
        if (ev.type !== "paste" || !e.isConnected) return true;
        pasted(e, ev.clipboardData);
        handler("paste");
        return false;
      },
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
  // The app's handling of a paste into composer `e` (above).
  const pasted = (e, data) => {
    const plain = data.getData("text/plain");
    if (!plain) return;
    pastes.push(plain);
    if (plain.length >= 5000) { attached.push(plain.length); return; }
    const text = plain.replace(/\r\n?/g, "\n");
    native += text.split("\n").length;
    if (page.refuse_insert) return;
    const all = sel && sel.node === e && sel.start === 0
      && sel.end === e.childNodes.length;
    let now = all || page.composer.text === "" ? text : page.composer.text + text;
    if (typeof page.insert_cap === "number") now = now.slice(0, page.insert_cap);
    page.composer.text = now;
    sel = {node: e, start: e.childNodes.length, end: e.childNodes.length};
    // Pieces pasted one after another into the composer are one insertion.
    const last = inserted[inserted.length - 1];
    if (last && last.into === "composer" && last.paste) last.text += text;
    else inserted.push({into: "composer", text, paste: true});
  };
  class DataTransfer {
    constructor() { this.items = {}; }
    setData(kind, value) { this.items[kind] = String(value); }
    getData(kind) { return this.items[kind] || ""; }
  }
  class ClipboardEvent {
    constructor(type, init) {
      this.type = type;
      this.clipboardData = (init || {}).clipboardData || null;
    }
  }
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
      if (cmd === "insertText") {
        const before = old && !all ? old.split("\n").length : 1;
        const lines = text.split("\n").length;
        native += lines;
        for (let k = 1; k < lines; k++) separator(before + k);
      }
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
    DataTransfer, ClipboardEvent,
    __snap: () => page.snapshot,
    setTimeout: () => timer, clearTimeout: () => {},
    JSON, Object, Array,
  };
  // `window.X` and bare globals are one object in a page.
  Object.defineProperty(window, "document", {value: document});
  const seen = () => ({
    events, clicked, native, attached, pastes,
    inserted: inserted.map(({into, text}) => ({into, text})),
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
