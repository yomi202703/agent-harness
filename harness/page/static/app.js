"use strict";
// The page is a projection of the Supervisor: everything shown is asked of the page's process, and nothing an agent
// hands over becomes markup. Text reaches the document through textContent alone.

const $ = (selector) => document.querySelector(selector);

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function button(label, cls, action) {
  const node = el("button", cls, label);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}

function stored(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}

function store(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* the browser keeps what it had */ }
}

const tilde = (path) => path.replace(/^(\/Users|\/home)\/[^/]+/, "~");
const MAC = /Mac/.test(navigator.platform);
const NEW_PLACEHOLDER = "何でも聞いてください。@ でファイル、/ でコマンド、! でシェル";
const HERDR_PLACEHOLDER = "メッセージを送る";

const app = {
  view: { repositories: [], notices: [], agents: [] }, read: new Set(), providers: {}, supervisor: true, refused: false,
  selected: null, conv: null, composer: null, wanted: null, drafts: new Map(), sideShown: "", raw: false, focus: false,
  trail: [], at: -1, chosen: new Set(stored("ah-filter", [])), folded: new Set(stored("ah-folded", [])),
  held: new Map(stored("ah-held", [])), dismissed: new Set(), panel: false, filterOpen: false,
};
let token = localStorage.getItem("ah-token");

function refused() {
  app.refused = true;
  $("#refused").hidden = false;
  $("#app").hidden = true;
}

async function api(path, body) {
  const options = { headers: { "X-Page-Token": token || "" }, credentials: "same-origin" };
  if (body !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const answer = await response.json().catch(() => ({ error: response.statusText }));
  if (response.status === 401) { refused(); throw new Error("refused"); }
  if (!response.ok) throw new Error(answer.error || response.statusText);
  return answer;
}

// A URL that opens the page carries a code good for one use in its fragment, which no request sends; it is taken
// out of the address bar and the history entry at once and traded for this browser's own cookie and token.
async function openWithCode() {
  const match = location.hash.match(/^#code=([A-Za-z0-9_-]+)$/);
  if (!match) return;
  history.replaceState(null, "", "/");
  const response = await fetch("/api/open", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code: match[1] }) });
  if (response.ok) {
    token = (await response.json()).token;
    localStorage.setItem("ah-token", token);
  }
}
window.addEventListener("hashchange", () => { if (location.hash.startsWith("#code=")) location.reload(); });

// ---- the sidebar ----------------------------------------------------------------------------

function stateMark(state) {
  const mark = el("span", `state s-${state}`);
  mark.setAttribute("role", "img");
  mark.setAttribute("aria-label", STATE_JA[state]);
  mark.title = STATE_JA[state];
  mark.append(icon({ working: "loader-circle", done: "circle-check", approval: "shield-alert", limit: "gauge", stopped: "circle-alert", failed: "circle-x" }[state]));
  return mark;
}

function threadRow(row) {
  const node = button(null, `row k-${row.kind}` + (row.nested ? " nested" : "") + (row.key === app.selected ? " sel" : "")
    + (!row.state && row.kind !== "main" ? " quiet" : ""), () => select(row.key));
  const kind = el("span", "kind");
  kind.setAttribute("role", "img");
  kind.setAttribute("aria-label", KIND_JA[row.kind]);
  kind.title = KIND_JA[row.kind];
  kind.append(icon({ main: "pin", session: "message-square", investigate: "telescope", lane: "git-branch" }[row.kind]));
  node.append(kind, el("span", "title", row.title));
  if (row.state) node.append(stateMark(row.state));
  if (row.tooltip.length) node.title = row.tooltip.join("\n");
  return node;
}

function group(found) {
  const box = el("div", "group");
  const head = el("div", "group-head");
  const toggle = button(null, "group-name", () => {
    if (!app.folded.delete(found.path)) app.folded.add(found.path);
    store("ah-folded", [...app.folded]);
    renderSide();
  });
  toggle.append(icon("folder"), el("span", "name", found.name));
  if (found.wants) {
    const dot = el("span", "dot");
    dot.setAttribute("aria-label", "対応が必要なスレッドがあります");
    toggle.append(dot);
  }
  toggle.append(el("span", "count", String(found.count)), icon(app.folded.has(found.path) ? "chevron-right" : "chevron-down"));
  head.append(toggle);
  if (found.startable) head.append(iconButton("square-pen", "新しいスレッド", "plain start", () => openNew(found.path)));
  box.append(head);
  if (!app.folded.has(found.path)) box.append(...found.rows.map(threadRow));
  return box;
}

function drawFilter() {
  const list = $("#filter");
  list.hidden = !app.filterOpen;
  const item = (text, on, action) => {
    const line = el("li", on ? "on" : "", text);
    if (on) line.append(icon("check"));
    line.addEventListener("click", action);
    return line;
  };
  const keep = () => { store("ah-filter", [...app.chosen]); renderSide(); };
  list.replaceChildren(
    item("すべてのプロジェクト", !app.chosen.size, () => { app.chosen.clear(); keep(); }),
    el("li", "separator"),
    ...app.view.repositories.map((r) => item(r.name, app.chosen.has(r.path), () => {
      if (!app.chosen.delete(r.path)) app.chosen.add(r.path);
      keep();
    })));
}

function drawNotice() {
  const unread = app.view.notices.filter((n) => !app.read.has(n.id));
  const pill = $("#notice");
  pill.hidden = !unread.length;
  pill.replaceChildren();
  if (!unread.length) return;
  const newest = unread[0];
  const repo = newest.repository ? newest.repository.split("/").pop() : "";
  const text = [repo, newest.lane, newest.text].filter(Boolean).join(" · ");
  const open = button(unread.length > 1 ? `${text}（ほか ${unread.length - 1} 件）` : text, "notice-text", () => openNotice(newest));
  open.title = newest.text || "";
  pill.append(icon("circle-alert"), open, iconButton("x", "通知を閉じる", "plain", () => readNotice(newest)));
}

function readNotice(notice) {
  app.read.add(notice.id);
  api("/api/read", { ids: [notice.id] }).catch(() => {});
  renderSide();
}

function openNotice(notice) {
  readNotice(notice);
  if (notice.agent) {
    const row = rowOf(app.view, notice.agent);
    select(row ? row.key : `agent:${notice.agent}`);
  } else {
    dialog(notice.text || "通知", [["閉じる", "primary", () => {}]]);
  }
}

/** The rows as they are seen, top to bottom. */
function shownRows() {
  const found = sidebarModel(app.view, app.chosen);
  return [...found.mains, ...found.groups.filter((g) => !app.folded.has(g.path)).flatMap((g) => g.rows)];
}

function renderSide() {
  const shown = JSON.stringify([app.view, [...app.read], app.selected, [...app.chosen], [...app.folded], app.filterOpen]);
  if (shown === app.sideShown) return;
  app.sideShown = shown;
  const found = sidebarModel(app.view, app.chosen);
  const tree = $("#tree");
  const scrolled = tree.scrollTop;
  tree.replaceChildren(el("div", "section", "メイン"));
  if (found.mains.length) tree.append(...found.mains.map(threadRow));
  else if (found.home && found.home.startable) tree.append(button("メインを始める", "plain start-main", () => openNew(found.home.path)));
  if (found.groups.length) tree.append(el("div", "section", "スレッド"), ...found.groups.map(group));
  tree.scrollTop = scrolled;
  drawFilter();
  drawNotice();
}

function toggleSidebar() {
  const side = $("#side");
  side.hidden = !side.hidden;
  $("#app").classList.toggle("closed", side.hidden);
  store("ah-side-closed", side.hidden);
}

// ---- menus and dialogs ----------------------------------------------------------------------

function openMenus() {
  return [...document.querySelectorAll(".menu, .title-menu, .stash-list, .complete, .picker")].filter((node) => !node.hidden);
}

function closeMenus(except) {
  let closed = false;
  for (const node of openMenus()) {
    if (except && (node.contains(except) || node.previousElementSibling === except)) continue;
    node.hidden = true;
    closed = true;
  }
  if (app.filterOpen && !(except && ($("#filter").contains(except) || $("#b-filter") === except))) {
    app.filterOpen = false;
    closed = true;
    renderSide();
  }
  return closed;
}

function toggleMenu(menu) {
  const open = menu.hidden;
  closeMenus();
  menu.hidden = !open;
}

document.addEventListener("mousedown", (e) => {
  const holder = e.target.closest(".menu, .title-menu, .stash-list, .complete, .picker, #filter");
  if (holder) return;
  const opener = e.target.closest("button, textarea");
  for (const node of openMenus()) {
    // Its own opener closes a menu by being clicked.
    if (opener && (node.previousElementSibling === opener || (node.classList.contains("stash-list") && opener.classList.contains("stash-tab")) || (node.classList.contains("complete") && opener.id === "input"))) continue;
    node.hidden = true;
  }
  if (app.filterOpen && opener !== $("#b-filter")) { app.filterOpen = false; renderSide(); }
});

function dialog(text, choices) {
  const veil = el("div", "veil");
  const box = el("div", "dialog");
  box.setAttribute("role", "dialog");
  const actions = el("div", "actions");
  for (const [label, cls, action] of choices) actions.append(button(label, cls, () => { veil.remove(); action(); }));
  box.append(el("p", null, text), actions);
  veil.append(box);
  document.body.append(veil);
  actions.lastElementChild.focus();
}

// ---- the thread shown -----------------------------------------------------------------------

function agentOf(id) {
  return app.view.agents.find((a) => a.id === id) || null;
}

/** What the sidebar and the view say of the thread shown, brought onto the page. */
function updateHead() {
  const conv = app.conv;
  if (!app.selected || app.selected === "new") return;
  const row = rowByKey(app.view, app.selected);
  const crumb = $("#crumb"), title = $("#title");
  crumb.textContent = row ? `${row.repoName} /` : "";
  crumb.hidden = !row;
  const name = !row ? (conv && conv.name) || app.selected.replace(/^(agent|lane|inv):/, "")
    : row.kind === "lane" ? laneTitle(row.lane, row.agent) : row.title;
  if (title.textContent !== name) title.textContent = name;
  const lane = row && row.lane;
  const stopped = lane && lane.reason && !app.dismissed.has(`${lane.lane}\n${lane.reason}`);
  const band = $("#band");
  band.hidden = !stopped;
  const shown = stopped ? `${lane.lane}\n${lane.reason}` : "";
  if (band.dataset.shown !== shown) {
    band.dataset.shown = shown;
    band.replaceChildren();
    band.classList.remove("whole");
    if (stopped) {
      const head = el("div", "band-title");
      head.append(icon("circle-alert"), document.createTextNode(`レーン ${lane.lane} は止まっています`));
      band.append(head, el("div", "reason", lane.reason),
        button("詳細を表示", "plain whole-button", () => band.classList.toggle("whole")),
        iconButton("x", "閉じる", "plain dismiss", () => { app.dismissed.add(shown); updateHead(); }));
    }
  }
  const waits = $("#waits");
  const lines = lane ? [...(lane.waits || [])] : [];
  if (waits.dataset.shown !== JSON.stringify(lines)) {
    waits.dataset.shown = JSON.stringify(lines);
    waits.replaceChildren(...lines.map((line) => el("p", null, line)));
  }
  waits.hidden = !lines.length;
  const stages = $("#stages");
  if (stages) stages.textContent = lane ? laneStages(lane) : "";
  if (conv) {
    conv.agentState = row && row.agent ? row.agent.state : (agentOf(conv.id) || {}).state || null;
    conv.commandsIdle = (row && row.agent && row.agent.commands) || [];
    conv.nudgeShown = nudgeLine(row && row.agent);
    if (!conv.cwd && row) conv.cwd = row.repo;
    drawBackground(conv);
    app.composer.update();
  }
}

/** The line of background work at the end of the conversation, with any command that waits idle. */
function drawBackground(conv) {
  const end = $("#log-end");
  const tasks = conv.background || [], idle = conv.commandsIdle || [];
  const shown = JSON.stringify([tasks.length, idle.map(commandLine), conv.herdr, conv.nudgeShown]);
  if (end.dataset.shown === shown) return;
  end.dataset.shown = shown;
  end.replaceChildren();
  if (tasks.length) {
    const line = el("div", "background");
    line.append(el("span", null, `バックグラウンドの作業 ${tasks.length} 件`));
    if (!conv.herdr) {
      line.append(button("詳細", "plain", () => command(conv.vendor === "codex" ? "/ps" : "/tasks")),
        button("停止", "plain", () => command(conv.vendor === "codex" ? "/stop" : "/tasks stop-all")));
    }
    end.append(line);
  }
  if (conv.nudgeShown) end.append(el("div", "background idle", conv.nudgeShown));
  for (const each of idle) end.append(el("div", "background idle", commandLine(each)));
}

function drawDetails() {
  const aside = $("#details");
  if (!aside) return;
  aside.hidden = !app.panel;
  const items = app.conv.checklist;
  const shown = JSON.stringify(items);
  if (aside.dataset.shown === shown) return;
  aside.dataset.shown = shown;
  aside.replaceChildren(el("div", "label", "タスク"), ...(items.length ? items.map((item) => {
    const line = el("div", `task ${item.status}`);
    line.append(el("span", "status", CHECK_JA[item.status] || item.status), el("span", null, item.text));
    return line;
  }) : [el("div", "empty", "タスクはありません")]));
}

function togglePanel() {
  if (!app.conv) return;
  app.panel = !app.panel;
  drawDetails();
}

function header(thread) {
  const head = el("header", "head");
  const crumb = el("span", "crumb");
  crumb.id = "crumb";
  const title = el("h1");
  title.id = "title";
  head.append(crumb, title);
  if (thread) {
    const more = iconButton("ellipsis", "スレッドのメニュー", "plain", () => toggleMenu(menu));
    const menu = el("ul", "title-menu");
    menu.hidden = true;
    const end = el("li", null, app.conv.herdr ? "終了は herdr で行います" : "エージェントを終了…");
    if (!app.conv.herdr) {
      end.addEventListener("click", () => {
        menu.hidden = true;
        const id = app.conv.id;
        dialog("このエージェントを終了しますか", [["やめる", "plain", () => {}],
          ["終了する", "primary", () => api("/api/close", { id }).catch((error) => card("終了できませんでした", error.message, "error"))]]);
      });
    }
    menu.append(end);
    const anchor = el("span", "anchor");
    anchor.append(more, menu);
    head.append(anchor, iconButton("panel-right", "スレッドの詳細パネルの切り替え", "plain panel", togglePanel));
  }
  return head;
}

/** Where the lane or the investigation selected now has its agent; null when it has none. */
function threadOf(key) {
  const row = rowByKey(app.view, key);
  if (row) return row.thread;
  return key.startsWith("agent:") ? key.slice("agent:".length) : null;
}

/** Shows the thread a row names, or `again` the one already shown when its agent changed. */
function select(key, again, walking) {
  if (app.composer && app.selected) app.drafts.set(app.selected, app.composer.input.value);
  if (!again && !walking && key !== app.selected) {
    app.trail = [...app.trail.slice(0, app.at + 1), key];
    app.at = app.trail.length - 1;
  }
  app.selected = key;
  const id = threadOf(key);
  const row = rowByKey(app.view, key);
  closeFind();
  app.composer = null;
  app.conv = id ? {
    id, herdr: id.startsWith("herdr:"), vendor: row && row.agent ? row.agent.vendor : null, first: 0, after: -1, info: {}, started: {},
    cwd: "", name: "", ended: false, turnOpen: false, agentState: null, background: [], commandsIdle: [], cards: new Map(), history: [],
    earlier: [], suggestion: null, queued: new Map(), checklist: [], recall: null, images: [], commands: null, functions: [],
    flow: { open: false, spoke: false }, loading: false, sending: false,
  } : null;
  const main = $("#main");
  main.replaceChildren(header(!!id), banner("band"), waitsBox());
  if (app.conv) {
    const log = el("div");
    log.id = "log";
    log.tabIndex = -1;
    const earlier = button("以前のターンを読み込む", "earlier", loadEarlier);
    earlier.id = "earlier";
    earlier.hidden = true;
    const loading = el("div", "earlier", "以前のターンを読み込んでいます…");
    loading.id = "loading";
    loading.hidden = true;
    const end = el("div");
    end.id = "log-end";
    log.append(earlier, loading, end);
    log.addEventListener("scroll", () => { if (log.scrollTop < 40) loadEarlier(); });
    const details = el("aside");
    details.id = "details";
    details.hidden = true;
    app.composer = buildComposer(app.conv);
    app.composer.input.value = app.drafts.get(key) || "";
    main.append(log, details, app.composer.box);
    const conv = app.conv;
    api(`/api/history?id=${encodeURIComponent(id)}`).then((found) => { conv.earlier = found.prompts; }).catch(() => {});
    drawDetails();
  } else if (row && row.lane) {
    const stages = el("p");
    stages.id = "stages";
    main.append(stages);
  }
  drawTrail();
  updateHead();
  renderSide();
  pollEvents();
}

function banner(id) {
  const node = el("div", "band");
  node.id = id;
  node.setAttribute("role", "alert");
  node.hidden = true;
  return node;
}

function waitsBox() {
  const node = el("div", "waits");
  node.id = "waits";
  node.hidden = true;
  return node;
}

function drawTrail() {
  $("#b-back").disabled = app.at <= 0 && app.selected !== "new";
  if (app.selected === "new") $("#b-back").disabled = app.at < 0;
  $("#b-forward").disabled = app.at >= app.trail.length - 1;
}

function walk(step) {
  const at = app.selected === "new" && step < 0 ? app.at : app.at + step;
  if (at < 0 || at >= app.trail.length) return;
  app.at = at;
  select(app.trail[at], false, true);
}

// ---- a new thread ---------------------------------------------------------------------------

function startable() {
  return app.view.repositories.filter((r) => r.startable);
}

/** The page a new thread starts from, in the repository asked for, else the one narrowed to, else the last used. */
function openNew(path) {
  const repos = startable();
  if (!repos.length) return;
  const narrowed = repos.find((r) => app.chosen.has(r.path));
  const last = repos.find((r) => r.path === stored("ah-last-repo", null));
  let repo = repos.find((r) => r.path === path) || narrowed || last || repos[0];
  if (app.composer && app.selected) app.drafts.set(app.selected, app.composer.input.value);
  app.selected = "new";
  closeFind();
  const conv = {
    id: null, herdr: false, pick: stored("ah-pick", { vendor: "claude", model: "", effort: "" }), permission: null, cwd: repo.path,
    turnOpen: false, queued: new Map(), images: [], suggestion: null, started: {}, info: {}, recall: null, history: [], earlier: [],
    commands: null, functions: [], ended: false, agentState: null,
  };
  app.conv = null;
  app.composer = buildComposer(conv);
  conv.repository = repo.path;
  app.composer.input.value = app.drafts.get("new") || "";
  const head = header(false);
  const heading = el("h2");
  const menu = el("ul", "menu repos");
  menu.hidden = true;
  const pick = button(null, "repo", () => toggleMenu(menu));
  const name = el("span", null, repo.name);
  pick.append(name, icon("chevron-down"));
  heading.append(pick, document.createTextNode("で何を作りますか？"));
  menu.append(...repos.map((r) => {
    const line = el("li", null, r.name);
    line.addEventListener("click", () => {
      menu.hidden = true;
      repo = r;
      conv.repository = conv.cwd = r.path;
      name.textContent = r.name;
      app.composer.update();
    });
    return line;
  }));
  const body = el("div", "new");
  body.append(heading, menu, app.composer.box);
  $("#main").replaceChildren(head, body);
  $("#crumb").hidden = true;
  $("#title").textContent = "新しいスレッド";
  app.fresh = conv;
  app.composer.update();
  app.composer.input.focus();
  drawTrail();
  renderSide();
}

async function startThread(conv) {
  if (conv.sending) return;
  conv.sending = true;
  const ui = app.composer, text = ui.input.value, images = conv.images;
  const { vendor, model, effort } = conv.pick;
  try {
    const started = await api("/api/start", { repository: conv.repository, vendor, model, effort, text, images, permission: conv.permission });
    store("ah-last-repo", conv.repository);
    app.drafts.delete("new");
    if (app.composer === ui) {
      ui.input.value = "";
      const key = `agent:${started.id}`;
      if (started.unsent) app.drafts.set(key, text);
      await readState();
      select(key);
      if (started.refused) card(started.unsent ? "送れませんでした（下書きは残っています）" : "権限を切り替えられませんでした", started.refused, "error");
    }
  } catch (error) {
    card("始められませんでした", error.message, "error");
    if (app.composer === ui && !$("#log")) dialog(`始められませんでした: ${error.message}`, [["閉じる", "primary", () => {}]]);
  }
  conv.sending = false;
}

// ---- polling --------------------------------------------------------------------------------

async function readState() {
  const state = await api("/api/state");
  app.view = state.view;
  app.read = new Set(state.read);
  app.providers = state.providers || {};
  app.supervisor = state.supervisor;
  $("#down").hidden = state.supervisor;
  $("#conn").classList.toggle("down", !state.supervisor);
  $("#conn-text").textContent = state.supervisor ? "接続中" : "Supervisor 停止中（送信は待ち）";
  renderSide();
}

/** Sends the next message held for a Codex agent whose turn has ended. */
async function release() {
  for (const [id, items] of [...app.held]) {
    const row = rowOf(app.view, id);
    const idle = app.conv && app.conv.id === id ? app.conv.after >= 0 && !app.conv.turnOpen : row && row.agent && ["waiting", "limit"].includes(row.agent.state);
    if (!idle || !items.length || !app.supervisor) continue;
    const [next, ...rest] = items;
    hold(id, rest);
    try { await api("/api/send", { id, text: next.text, images: next.images }); }
    catch { hold(id, [next, ...(app.held.get(id) || [])]); }
  }
}

async function pollState() {
  try {
    await readState();
    if (app.wanted) { const id = app.wanted; app.wanted = null; select(`agent:${id}`); }
    // A lane's next worker, or an agent taken up anew, is followed.
    if (app.selected && app.selected !== "new" && (app.conv ? app.conv.id : null) !== threadOf(app.selected)) select(app.selected, true);
    else if (app.selected && app.selected !== "new") updateHead();
    else if (app.composer && app.fresh) app.composer.update();
    await release();
    const asking = shownRows().filter((row) => row.state === "approval").length;
    document.title = asking ? `(${asking}) agent-harness` : "agent-harness";
  } catch (error) {
    $("#conn").classList.add("down");
    $("#conn-text").textContent = "ページのプロセスに届きません";
  }
  if (!app.refused) setTimeout(pollState, 1200);
}

/** Draws events into the log: at its end, or `past` ones above those shown, the reading position kept. */
function drawEvents(conv, events, past) {
  const log = $("#log");
  const part = document.createDocumentFragment();
  const flow = past ? { open: false, spoke: false } : conv.flow;
  const follow = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
  for (const event of events) renderEvent(event, conv, part, flow, past);
  if (past) {
    const height = log.scrollHeight;
    $("#loading").after(part);
    log.scrollTop += log.scrollHeight - height;
  } else {
    log.insertBefore(part, $("#log-end"));
    if (follow) log.scrollTop = log.scrollHeight;
  }
}

async function loadEarlier() {
  const conv = app.conv;
  if (!conv || conv.loading || conv.first <= 0) return;
  conv.loading = true;
  $("#earlier").hidden = true;
  $("#loading").hidden = false;
  try {
    const found = await api(`/api/events?id=${encodeURIComponent(conv.id)}&before=${conv.first}`);
    if (conv !== app.conv) return;
    $("#loading").hidden = true;
    drawEvents(conv, found.events, true);
    conv.first = found.first;
    return true;
  } catch (error) {
    if (conv === app.conv) card("以前のターンを読み込めませんでした", error.message, "error");
  } finally {
    conv.loading = false;
    if (conv === app.conv) {
      $("#loading").hidden = true;
      $("#earlier").hidden = conv.first <= 0;
    }
  }
}

let eventsTimer = null, eventsBusy = false, eventsAgain = false;
async function pollEvents() {
  clearTimeout(eventsTimer);
  if (eventsBusy) { eventsAgain = true; return; }
  eventsBusy = true;
  const conv = app.conv;
  try {
    if (conv) {
      const found = await api(`/api/events?id=${encodeURIComponent(conv.id)}&after=${conv.after}`);
      if (conv === app.conv) {
        if (found.reread) {
          select(app.selected, true);
        } else {
          const first = conv.after < 0;
          conv.vendor = found.agent.vendor;
          conv.name = found.agent.name;
          conv.cwd = found.agent.cwd || conv.cwd;
          conv.info = found.info || {};
          conv.started = found.started || {};
          conv.background = found.background || [];
          conv.ended = !!found.ended;
          drawEvents(conv, found.events, false);
          conv.turnOpen = found.turn_open;
          if (first) { conv.first = found.first; $("#earlier").hidden = !found.first; $("#log").scrollTop = $("#log").scrollHeight; }
          conv.after = found.total;
          for (const [id, box] of conv.cards) if (!found.requests.includes(id)) closeAsk(box, "閉じました");
          updateHead();
          drawDetails();
        }
      }
    }
  } catch (error) {
    // The next round asks again.
  }
  eventsBusy = false;
  if (eventsAgain) { eventsAgain = false; return pollEvents(); }
  if (!app.refused) eventsTimer = setTimeout(pollEvents, 700);
}

async function command(text) {
  const conv = app.conv;
  if (!conv) return;
  try {
    show(await api("/api/send", { id: conv.id, text, page: true }));
    pollEvents();
  } catch (error) {
    card(`${text} を実行できませんでした`, error.message, "error");
  }
}

// ---- finding in the thread ------------------------------------------------------------------

const find = { bar: null, ranges: [], at: 0 };

async function openFind() {
  const conv = app.conv;
  if (!conv) return;
  if (!find.bar) {
    const bar = el("div", "find");
    const input = el("input");
    input.type = "text";
    input.placeholder = "スレッド内を検索";
    const count = el("span", "count");
    input.addEventListener("input", search);
    input.addEventListener("keydown", (e) => {
      if (e.isComposing || e.keyCode === 229 || e.key !== "Enter") return;
      e.preventDefault();
      stepFind(e.shiftKey ? -1 : 1);
    });
    bar.append(icon("search"), input, count, iconButton("chevron-up", "前へ", "plain", () => stepFind(-1)),
      iconButton("chevron-down", "次へ", "plain", () => stepFind(1)), iconButton("x", "検索を閉じる", "plain", closeFind));
    find.bar = bar;
  }
  $("#main").append(find.bar);
  const input = find.bar.querySelector("input");
  input.focus();
  input.select();
  // The whole thread is searched, so what was not loaded yet is brought first.
  while (conv === app.conv && conv.first > 0) {
    if (conv.loading) await new Promise((done) => setTimeout(done, 100));
    else if (!(await loadEarlier())) break;
  }
  if (conv === app.conv && find.bar.isConnected) search();
}

function search() {
  find.ranges = [];
  find.at = 0;
  const wanted = find.bar.querySelector("input").value.toLowerCase();
  if (wanted) {
    const walker = document.createTreeWalker($("#log"), NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.textContent.toLowerCase();
      // A fold's first line repeats its body, which is where a match is shown.
      if (node.parentElement.closest("summary, button, [hidden]")) continue;
      for (let at = text.indexOf(wanted); at >= 0; at = text.indexOf(wanted, at + wanted.length)) {
        const range = document.createRange();
        range.setStart(node, at);
        range.setEnd(node, at + wanted.length);
        find.ranges.push(range);
      }
    }
    // The newest match is the one come to first.
    find.at = find.ranges.length - 1;
  }
  markFind();
}

function markFind() {
  const current = find.ranges[find.at];
  if (window.CSS && CSS.highlights) {
    CSS.highlights.set("found", new Highlight(...find.ranges));
    CSS.highlights.set("found-now", new Highlight(...(current ? [current] : [])));
  }
  find.bar.querySelector(".count").textContent = find.ranges.length ? `${find.at + 1} / ${find.ranges.length}` : "0 件";
  if (!current) return;
  const fold = current.startContainer.parentElement.closest("details");
  if (fold) fold.open = true;
  current.startContainer.parentElement.scrollIntoView({ block: "center" });
}

function stepFind(step) {
  if (!find.ranges.length) return;
  find.at = (find.at + step + find.ranges.length) % find.ranges.length;
  markFind();
}

function closeFind() {
  if (!find.bar || !find.bar.isConnected) return false;
  find.bar.remove();
  find.ranges = [];
  if (window.CSS && CSS.highlights) { CSS.highlights.delete("found"); CSS.highlights.delete("found-now"); }
  return true;
}

// ---- keys -----------------------------------------------------------------------------------
// The page's bindings, as t3code binds them; the box's own keys (Enter, the arrows, Tab) are in composer.js.

function stepThread(step) {
  const rows = shownRows();
  if (!rows.length) return;
  const at = rows.findIndex((row) => row.key === app.selected);
  const next = at < 0 ? (step > 0 ? 0 : rows.length - 1) : (at + step + rows.length) % rows.length;
  select(rows[next].key);
}

function onKey(e) {
  if (e.isComposing || e.keyCode === 229) return; // the input method's, never Escape's nor Enter's
  const composer = app.composer;
  const box = composer && composer.input;
  const inBox = !!box && e.target === box;
  const editable = e.target.matches && e.target.matches("input, textarea, [contenteditable]");
  const conv = app.conv;
  const running = !!conv && !conv.herdr && conv.turnOpen;
  const take = () => e.preventDefault();

  if (e.key === "Escape" && !e.metaKey && !e.ctrlKey && !e.altKey && !e.shiftKey) {
    const veil = $(".veil");
    if (veil) { take(); veil.remove(); return; }
    if (closeMenus() || closeFind()) return take();
    if (running && (!editable || (inBox && box.value === ""))) { take(); interrupt(conv); }
    return;
  }
  const picking = !!composer && !composer.picker.hidden;
  // Elsewhere than macOS ctrl is mod too: in a box with text it sends into the turn, as mod+Enter below.
  if (e.key === "Enter" && e.ctrlKey && !e.shiftKey && !e.metaKey && !e.altKey
      && (MAC || !inBox || box.value === "")) {
    if (conv && (!editable || inBox)) { take(); steerHead(conv); }
    return;
  }
  const mod = (MAC ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey) && !e.altKey;
  if (!mod) return;
  const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  if (!e.shiftKey) {
    if (key === "b") { take(); toggleSidebar(); }
    else if (key === "[") { take(); walk(-1); }
    else if (key === "]") { take(); walk(1); }
    else if (key === "s") { take(); if (composer) composer.stash(); }
    else if (key === "Enter" && inBox) { take(); if (running) submit(conv, true); }
    else if (key === "n") { take(); openNew(); }
    else if (key === "f") { take(); openFind(); }
    else if (/^[1-9]$/.test(key)) {
      take();
      if (picking) composer.pickNth(Number(key));
      else { const row = shownRows()[Number(key) - 1]; if (row) select(row.key); }
    }
    return;
  }
  if (key === "b") { take(); togglePanel(); }
  else if (key === "Enter") { take(); if (conv) steerHead(conv); }
  else if (key === "o") { take(); openNew(); }
  else if (key === "m") { take(); if (composer && !(conv && conv.herdr)) composer.togglePicker(); }
  else if (key === "e") { take(); if (composer && !(conv && conv.herdr)) composer.togglePicker(true); }
  else if (key === "a") { take(); if (composer) composer.permissionMenu(); }
  else if (key === "ArrowUp" && picking) { take(); composer.stepVendor(-1); }
  else if (key === "ArrowDown" && picking) { take(); composer.stepVendor(1); }
  else if (key === "[" || key === "{") { take(); stepThread(-1); }
  else if (key === "]" || key === "}") { take(); stepThread(1); }
}
document.addEventListener("keydown", onKey);

// ---- the start ------------------------------------------------------------------------------

function boot() {
  const chrome = (id, name, label, action) => {
    const node = $(id);
    node.setAttribute("aria-label", label);
    node.title = label;
    node.append(icon(name));
    node.addEventListener("click", action);
  };
  chrome("#b-side", "panel-left", "サイドバーの切り替え", toggleSidebar);
  chrome("#b-back", "arrow-left", "戻る", () => walk(-1));
  chrome("#b-forward", "arrow-right", "進む", () => walk(1));
  chrome("#b-filter", "list-filter", "絞り込み", () => { app.filterOpen = !app.filterOpen; renderSide(); });
  const create = $("#b-new");
  create.append(icon("square-pen"), el("span", null, "新規作成"));
  create.addEventListener("click", () => openNew());
  if (stored("ah-side-closed", false)) toggleSidebar();
  openWithCode().then(() => { pollState(); pollEvents(); });
}
boot();
