// A small model of the app's new-chat page in its two product modes, for
// test_app_mode.py: ask.py's own JavaScript (read_state's _js_state and
// switch_to_chatgpt's steps) runs against it, so the mode is detected from
// markup rather than stubbed.
//
// The markup is the structure measured on managed instances on 2026-10-13
// (26.1007.30912), fixed UI words and attribute names only:
// - Codex mode: one visible sidebar button whose text is `Codex` and whose
//   aria-label is `モード切り替え、現在のモード: Codex` (aria-haspopup menu); a
//   ProseMirror composer in a form; a composer button carrying
//   data-codex-intelligence-trigger and data-selected-reasoning-effort="low"
//   with no aria-label; no button labelled as the ChatGPT model picker.
// - ChatGPT mode: the Codex mode button still in the DOM but hidden
//   (offsetParent null), a visible one reading `ChatGPT`; the picker button
//   labelled `ChatGPT モデルを選択` and showing the effort, which carries
//   data-codex-intelligence-trigger and data-selected-reasoning-effort too.
// - A pointerdown on the mode button opens a menu of two menuitems, ChatGPT
//   and Codex; clicking ChatGPT turns the page into ChatGPT mode.
//
// One JSON request per stdin line, one JSON result per stdout line:
// {"page": NAME} starts a page (codex, codex-en, chatgpt, leftover, stuck,
// no-trigger), {"src": SOURCE} evaluates SOURCE against it and answers
// {"value": ...}, {"events": true} answers what the page saw.
"use strict";

const readline = require("readline");
const vm = require("vm");

class El {
  constructor(tag, attrs = {}, kids = [], text = "", visible = true) {
    this.tag = tag;
    this.attrs = attrs;
    this.kids = [];
    this.parent = null;
    this.ownText = text;
    this.visible = visible;
    for (const k of kids) this.append(k);
  }
  append(k) { k.parent = this; this.kids.push(k); return k; }
  remove() {
    if (this.parent) this.parent.kids = this.parent.kids.filter(k => k !== this);
    this.parent = null;
  }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  hasAttribute(k) { return k in this.attrs; }
  get offsetParent() {
    for (let n = this; n; n = n.parent) if (!n.visible) return null;
    return this.parent;
  }
  get innerText() {
    return this.offsetParent === null && this.tag !== "body" ? ""
      : [this.ownText, ...this.kids.map(k => k.innerText)].filter(Boolean).join("\n");
  }
  get textContent() {
    return [this.ownText, ...this.kids.map(k => k.textContent)].join("");
  }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  querySelectorAll(s) {
    const out = [];
    const walk = n => { for (const c of n.kids) { if (match(c, s)) out.push(c); walk(c); } };
    walk(this);
    return out;
  }
  dispatchEvent(e) { page.events.push([e.type, this.ownText]); (this.on[e.type] || (() => {}))(e); return true; }
  click() { this.dispatchEvent({type: "click"}); }
  get on() { return this._on || (this._on = {}); }
}

function matchCompound(n, sel) {
  let rest = sel;
  let m = /^[a-zA-Z]+/.exec(rest);
  if (m) {
    if (n.tag !== m[0].toLowerCase()) return false;
    rest = rest.slice(m[0].length);
  }
  while (rest) {
    if ((m = /^\.([\w-]+)/.exec(rest))) {
      if (!(n.attrs.class || "").split(/\s+/).includes(m[1])) return false;
    } else if ((m = /^\[([\w-]+)(?:="([^"]*)")?\]/.exec(rest))) {
      if (!(m[1] in n.attrs)) return false;
      if (m[2] !== undefined && n.attrs[m[1]] !== m[2]) return false;
    } else {
      throw new Error("mode_page.js does not model the selector " + sel);
    }
    rest = rest.slice(m[0].length);
  }
  return true;
}

function match(n, selector) {
  return selector.split(",").some(group => {
    const parts = group.trim().split(/\s+/);
    if (!matchCompound(n, parts[parts.length - 1])) return false;
    let at = n.parent;
    for (let i = parts.length - 2; i >= 0; i--) {
      while (at && !matchCompound(at, parts[i])) at = at.parent;
      if (!at) return false;
      at = at.parent;
    }
    return true;
  });
}

const MODE_LABEL = {ja: "モード切り替え、現在のモード: ", en: "Switch mode, current mode: "};

function modeButton(mode, lang, visible) {
  return new El("button", {"aria-label": MODE_LABEL[lang] + mode,
                           "aria-haspopup": "menu", "aria-expanded": "false",
                           "data-state": "closed"}, [], mode, visible);
}

function build(name) {
  const lang = name.endsWith("-en") ? "en" : "ja";
  const body = new El("body");
  const sidebar = body.append(new El("nav"));
  sidebar.append(new El("button", {"aria-label": lang === "ja" ? "ChatGPT に戻る" : "Back to ChatGPT"}));
  sidebar.append(new El("button", {"data-sidebar-destination": "home"}, [], "ホーム"));
  const form = body.append(new El("form"));
  form.append(new El("div", {class: "ProseMirror", role: "textbox", contenteditable: "true"},
                     [new El("p")]));
  const state = {mode: "codex", menu: null};
  const codexTrigger = sidebar.append(modeButton("Codex", lang, true));
  let chatTrigger = null;
  // In Codex mode the composer's intelligence button has no aria-label.
  let effort = form.append(new El("button", {"aria-haspopup": "menu",
    "data-codex-intelligence-trigger": "", "data-composer-navigation-target": "",
    "data-selected-reasoning-effort": "low"}, [], "x".repeat(46)));
  const toChatGPT = () => {
    if (name === "stuck") return;
    state.mode = "chatgpt";
    codexTrigger.visible = false;
    chatTrigger = sidebar.append(modeButton("ChatGPT", lang, true));
    effort.remove();
    effort = form.append(new El("button", {"aria-haspopup": "menu",
      "aria-label": lang === "ja" ? "ChatGPT モデルを選択" : "ChatGPT Select model",
      "data-codex-intelligence-trigger": "", "data-composer-navigation-target": "",
      "data-selected-reasoning-effort": "medium"}, [], lang === "ja" ? "中程度" : "Medium"));
  };
  codexTrigger.on.pointerdown = () => {
    if (state.menu) return;
    codexTrigger.attrs["aria-expanded"] = "true";
    state.menu = body.append(new El("div", {role: "menu"}, [
      new El("div", {role: "menuitem", "data-radix-collection-item": ""}, [
        new El("span", {}, [], "ChatGPT"),
        new El("span", {}, [], lang === "ja" ? "作成、学習、探索" : "Create, learn, and explore")]),
      new El("div", {role: "menuitem", "data-radix-collection-item": ""}, [
        new El("span", {}, [], "Codex")])]));
    state.menu.kids[0].on.click = () => { state.menu.remove(); state.menu = null; toChatGPT(); };
  };
  // A plain click does not open the menu (Radix opens on pointerdown).
  if (name === "chatgpt") toChatGPT();
  if (name === "leftover") {
    // A closed window's leftover page: composer still there, the header no
    // longer renders, so the picker shows no label and no mode button shows.
    toChatGPT();
    effort.ownText = "";
    sidebar.visible = false;
  }
  if (name === "no-trigger") codexTrigger.visible = false;
  return {body, state, events: []};
}

let page = null;
const rl = readline.createInterface({input: process.stdin});
rl.on("line", line => {
  const req = JSON.parse(line);
  let out;
  if (req.page) {
    page = build(req.page);
    out = {ok: true};
  } else if (req.events) {
    out = {value: page.events};
  } else {
    const document = {
      querySelector: s => page.body.querySelector(s),
      querySelectorAll: s => page.body.querySelectorAll(s),
      body: page.body,
    };
    class PointerEvent { constructor(type, init) { this.type = type; Object.assign(this, init); } }
    try {
      out = {value: vm.runInNewContext(req.src, {document, PointerEvent, JSON, RegExp})};
    } catch (e) {
      out = {error: String(e)};
    }
  }
  process.stdout.write(JSON.stringify(out) + "\n");
});
