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

const STATE_JA = { working: "作業中", waiting: "入力待ち", asking: "回答待ち", limit: "利用上限", ended: "終了", unknown: "不明" };
const OUTCOME_JA = { completed: "ターン終了", interrupted: "中断しました", failed: "失敗しました", usage_limit: "利用上限で止まりました", cut_off: "途中で途切れました" };

const app = { view: { repositories: [], notices: [], agents: [] }, read: new Set(), supervisor: true, selected: null, conv: null, refused: false, wanted: null, drafts: new Map(), stash: new Map(), sideShown: "" };
let token = localStorage.getItem("ah-token");

function refused() {
  app.refused = true;
  $("#refused").hidden = false;
  $("#app").hidden = true;
  $("#overlay").hidden = true;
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

/** Every agent in the order the sidebar shows it, each with its repository. */
function listed() {
  const found = [];
  for (const repo of app.view.repositories) {
    const add = (agent, name, key) => found.push({ ...agent, name, key: agent.id || key, repo: repo.path, repoName: repo.name });
    for (const a of repo.mains) add(a, a.name, `${repo.path}#session:${a.slot}`);
    for (const i of repo.investigations) add(i.agent, i.name, `${repo.path}#inv:${i.name}`);
    for (const lane of repo.lanes) {
      lane.agents.forEach((a, n) => add(a, `${lane.lane} ${a.round ? "r" + a.round + " " : ""}${a.role || ""}`, `${repo.path}#lane:${lane.lane}:${n}`));
    }
    for (const a of repo.others) add(a, a.name, `${repo.path}#session:${a.slot}`);
  }
  return found;
}

function row(entry, label) {
  const button = el("button", `agent s-${entry.state}` + (entry.key === app.selected ? " sel" : ""));
  button.type = "button";
  button.dataset.key = entry.key;
  button.append(el("span", "t", label || entry.name), el("span", "st", STATE_JA[entry.state] || entry.state));
  for (const command of entry.commands || []) button.append(idleCommand(command));
  button.addEventListener("click", () => select(entry.key));
  return button;
}

/** A Bash command of the agent's that waits idle. */
function idleCommand(command) {
  const parts = [`待機 ${command.minutes}分: ${command.command}`, command.processes.join(", ")];
  if (command.survivors.length) parts.push(`停止できないプロセス: ${command.survivors.join(", ")}`);
  else if (command.stop_at) parts.push(`${new Date(command.stop_at * 1000).toLocaleTimeString()} に停止`);
  const line = el("span", "cmd", parts.join(" ／ "));
  line.title = line.textContent;
  return line;
}

function renderSide() {
  const shown = JSON.stringify([app.view, [...app.read], app.selected]);
  if (shown === app.sideShown) return;
  app.sideShown = shown;

  const notices = $("#notices");
  notices.replaceChildren();
  const ordered = [...app.view.notices].sort((a, b) => app.read.has(a.id) - app.read.has(b.id));
  for (const n of ordered.slice(0, 30)) {
    const button = el("button", "notice" + (app.read.has(n.id) ? " read" : ""));
    button.type = "button";
    const repo = n.repository ? n.repository.split("/").pop() : "";
    button.append(el("span", "mark"), el("span", "t", [repo, n.lane, n.text].filter(Boolean).join(" · ")));
    button.title = n.text || "";
    button.addEventListener("click", () => openNotice(n));
    notices.append(button);
  }

  const entries = new Map(listed().map((e) => [e.key, e]));
  const tree = $("#tree");
  const scrolled = tree.scrollTop;
  tree.replaceChildren();
  for (const repo of app.view.repositories) {
    const box = el("div", "repo");
    const head = el("div", "repo-head");
    head.append(el("span", "repo-name", repo.name));
    if (repo.startable) {
      const start = el("button", null, "＋ メイン");
      start.type = "button";
      start.addEventListener("click", () => openStart(repo));
      head.append(start);
    }
    box.append(head);
    if (repo.mains.length) box.append(el("div", "group", "メイン"), ...repo.mains.map((a) => row(entries.get(a.id || `${repo.path}#session:${a.slot}`))));
    if (repo.investigations.length) {
      box.append(el("div", "group", "調査"));
      for (const i of repo.investigations) box.append(row(entries.get(i.agent.id || `${repo.path}#inv:${i.name}`), i.name));
    }
    if (repo.lanes.length) {
      box.append(el("div", "group", "レーン"));
      for (const lane of repo.lanes) {
        const info = el("div", "lane");
        const where = [lane.round ? `round ${lane.round}` : null, lane.stage, lane.stop_state].filter(Boolean).join(" · ");
        info.append(el("b", null, lane.lane), el("span", null, " " + where));
        if (lane.reason) info.append(el("span", "reason", lane.reason));
        for (const waits of lane.waits || []) info.append(el("span", "reason", waits));
        box.append(info);
        lane.agents.forEach((a, n) => {
          const entry = entries.get(a.id || `${repo.path}#lane:${lane.lane}:${n}`);
          box.append(row(entry, `${a.round ? "r" + a.round + " " : ""}${a.role || a.name}`));
        });
      }
    }
    if (repo.others.length) box.append(el("div", "group", "その他"), ...repo.others.map((a) => row(entries.get(a.id || `${repo.path}#session:${a.slot}`))));
    tree.append(box);
  }
  tree.scrollTop = scrolled;
}

function openNotice(notice) {
  app.read.add(notice.id);
  api("/api/read", { ids: [notice.id] }).catch(() => {});
  if (notice.agent) select(notice.agent);
  else card("通知", notice.text);
  renderSide();
}

// ---- the conversation -----------------------------------------------------------------------

function select(key) {
  const input = $("#input");
  if (app.selected) app.drafts.set(app.selected, input.value);
  app.selected = key;
  const entry = listed().find((e) => e.key === key);
  const id = entry ? entry.id : key;
  app.conv = id ? { id, after: -1, cards: new Map(), open: new Set(), history: [], earlier: [], sent: new Map(), queued: new Map(), vendor: entry && entry.vendor, turnOpen: false, spoke: false, commands: null, images: [] } : null;
  input.value = app.drafts.get(key) || "";
  $("#log").replaceChildren();
  $("#checklist").hidden = true;
  $("#attached").replaceChildren();
  $("#complete").hidden = true;
  $("#composer").hidden = !id;
  $("#tools").hidden = !id;
  $("#head-title").textContent = entry ? entry.name : key;
  if (!id) {
    $("#log").append(el("div", "empty", entry && entry.where === "ended" ? "このエージェントは終了しています。" : "このエージェントは herdr で動いています。会話はここには出ません。"));
  }
  renderHead(entry ? entry.state : "unknown");
  renderSide();
  offerSuggestion(null);
  $("#composer-note").textContent = "";
  const conv = app.conv;
  if (conv) api(`/api/history?id=${encodeURIComponent(conv.id)}`).then((found) => { conv.earlier = found.prompts; }).catch(() => {});
  pollEventsNow();
}

function renderHead(state) {
  const chip = $("#head-state");
  chip.hidden = !app.selected;
  chip.className = `chip s-${state}`;
  chip.textContent = STATE_JA[state] || state;
}

function atBottom() {
  const log = $("#log");
  return log.scrollHeight - log.scrollTop - log.clientHeight < 80;
}

function put(node) {
  const follow = atBottom();
  $("#log").append(node);
  if (follow) $("#log").scrollTop = $("#log").scrollHeight;
  return node;
}

/** A small reading of Markdown into elements: fenced code, headings, lists, bold and inline code. Links stay text. */
function markdown(text) {
  const box = el("div", "md");
  const inline = (parent, line) => {
    for (const part of line.split(/(`[^`]+`|\*\*[^*]+\*\*)/)) {
      if (!part) continue;
      if (part.startsWith("`") && part.endsWith("`") && part.length > 2) parent.append(el("code", null, part.slice(1, -1)));
      else if (part.startsWith("**") && part.endsWith("**") && part.length > 4) parent.append(el("strong", null, part.slice(2, -2)));
      else parent.append(document.createTextNode(part));
    }
  };
  let code = null, list = null, paragraph = null;
  for (const line of text.split("\n")) {
    if (line.trimStart().startsWith("```")) {
      if (code) code = null;
      else { code = el("pre", null, ""); box.append(code); }
      list = paragraph = null;
    } else if (code) {
      code.textContent += line + "\n";
    } else if (/^#{1,6} /.test(line)) {
      const heading = el("h3");
      inline(heading, line.replace(/^#+ /, ""));
      box.append(heading);
      list = paragraph = null;
    } else if (/^\s*([-*]|\d+\.) /.test(line)) {
      if (!list) { list = el("ul"); box.append(list); }
      const item = el("li");
      inline(item, line.replace(/^\s*([-*]|\d+\.) /, ""));
      list.append(item);
      paragraph = null;
    } else if (!line.trim()) {
      list = paragraph = null;
    } else {
      if (!paragraph) { paragraph = el("p"); box.append(paragraph); }
      else paragraph.append(document.createTextNode("\n"));
      inline(paragraph, line);
      list = null;
    }
  }
  return box;
}

function message(cls, who, body) {
  const box = el("div", `msg ${cls}`);
  box.append(el("div", "who", who), body);
  return box;
}

function short(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value;
  return value.command || value.file_path || value.path || value.pattern || value.description || value.prompt || value.url || JSON.stringify(value);
}

function pretty(value) {
  return typeof value === "string" ? value : JSON.stringify(value, null, 2);
}

function fold(cls, label, head, body) {
  const box = el("details", cls);
  if ($("#log").classList.contains("detail")) box.open = true;
  const summary = el("summary");
  summary.append(el("b", null, label), document.createTextNode("  " + String(head).split("\n")[0].slice(0, 200)));
  box.append(summary, el("pre", null, body));
  return box;
}

function renderEvent(event) {
  const conv = app.conv;
  switch (event.kind) {
    case "message":
      if (event.role === "assistant") {
        conv.spoke = true;
        const body = $("#log").classList.contains("raw") ? el("div", "body raw", event.text) : el("div", "body");
        if (!$("#log").classList.contains("raw")) body.append(markdown(event.text));
        put(message("assistant", "エージェント", body));
      } else if (event.composed) {
        put(message("harness", event.note ? "ハーネス（ターンを始めずに渡した）" : "ハーネス", el("div", "body", event.text)));
      } else {
        conv.spoke = false;
        conv.history.push(event.text);
        offerSuggestion(null);
        const node = put(message("owner", "あなた" + (event.images ? `（画像 ${event.images} 枚）` : ""), el("div", "body", event.text)));
        // Claude Code keeps a message it has not started on in its queue, from which it can be taken back.
        if (event.uuid && conv.vendor === "claude") {
          conv.sent.set(event.uuid, node);
          conv.queued.set(event.uuid, event.text);
        }
      }
      break;
    case "input_taken":
      conv.queued.delete(event.uuid);
      break;
    case "input_withdrawn": {
      conv.queued.delete(event.uuid);
      const node = conv.sent.get(event.uuid);
      if (node) { node.classList.add("withdrawn"); node.append(el("div", "who", "取り戻しました（エージェントには渡っていません）")); }
      break;
    }
    case "suggestion":
      offerSuggestion(event.text);
      break;
    case "thinking":
      put(el("div", "thinking", event.text));
      break;
    case "tool_use":
      put(fold("tool", event.name || "tool", short(event.input), pretty(event.input)));
      break;
    case "tool_result":
      put(fold("output" + (event.is_error ? " err" : ""), event.is_error ? "出力（エラー）" : "出力", event.text, event.text));
      break;
    case "approval_asked":
      conv.cards.set(String(event.request_id), put(approvalCard(event)));
      break;
    case "question_asked":
      conv.cards.set(String(event.request_id), put(questionCard(event)));
      break;
    case "request_closed": {
      const box = conv.cards.get(String(event.request_id));
      if (box) closeAsk(box, event.how === "withdrawn" ? "取り下げられました" : "回答しました");
      break;
    }
    case "turn_ended": {
      conv.commands = null; // the vendor says its commands anew with each turn
      // A command the CLI answers by itself says it only in the turn's result.
      if (!conv.spoke && event.text && event.outcome === "completed") put(message("assistant", "エージェント", el("div", "body raw", event.text)));
      conv.spoke = false;
      let line = OUTCOME_JA[event.outcome] || event.outcome;
      if (event.outcome === "failed" && event.text) line += `: ${event.text}`;
      if (event.reset_at) line += `（リセット ${new Date(event.reset_at * 1000).toLocaleString()}）`;
      put(el("div", "turn-end", line));
      break;
    }
    case "process_ended":
      put(el("div", "turn-end", "エージェントのプロセスが終了しました"));
      break;
    case "session_reset":
      conv.commands = null;
      conv.queued.clear();
      offerSuggestion(null);
      $("#checklist").hidden = true;
      put(el("div", "turn-end", "ここから新しい会話です"));
      break;
    case "checklist": {
      const box = $("#checklist");
      box.replaceChildren(...(event.items || []).map((i) => el("div", i.status, `${i.status === "completed" ? "☑" : i.status === "in_progress" || i.status === "inProgress" ? "▶" : "☐"} ${i.text}`)));
      box.hidden = !event.items || !event.items.length || event.items.every((i) => i.status === "completed");
      break;
    }
  }
}

function closeAsk(box, how) {
  if (box.classList.contains("closed")) return;
  box.classList.add("closed");
  for (const control of box.querySelectorAll("button, input, textarea")) control.disabled = true;
  box.append(el("div", "who", how));
}

async function answer(requestId, fields, box) {
  try {
    await api("/api/answer", { id: app.conv.id, request_id: requestId, ...fields });
    closeAsk(box, "回答しました");
  } catch (error) {
    card("回答を送れませんでした", error.message, "error");
  }
}

function button(label, cls, action) {
  const node = el("button", cls, label);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}

function approvalCard(event) {
  const box = el("div", "ask");
  const plan = event.tool === "ExitPlanMode" && event.input && event.input.plan;
  box.append(el("h4", null, plan ? "このプランで進めてよいですか" : `許可の確認: ${event.tool}`));
  box.append(el("pre", null, plan ? event.input.plan : pretty(event.input)));
  const reason = el("input");
  reason.type = "text";
  reason.placeholder = "コメント（任意。許可でも拒否でもエージェントに伝わります）";
  const buttons = el("div", "row");
  buttons.append(
    button("許可", "yes", () => answer(event.request_id, { allow: true, message: reason.value || undefined }, box)),
    button("今後も許可", "", () => answer(event.request_id, { allow: true, always: true, message: reason.value || undefined }, box)),
    button("拒否", "", () => answer(event.request_id, { allow: false, message: reason.value || undefined }, box)));
  box.append(reason, buttons);
  return box;
}

function questionCard(event) {
  const box = el("div", "ask");
  const input = event.input || {};
  const buttons = el("div", "row");
  if (!Array.isArray(input.questions)) {
    // A question of an MCP server's: its text, the shape it asks for, and the answer as JSON.
    box.append(el("h4", null, input.message || "質問があります"));
    if (input.url) box.append(el("pre", null, input.url));
    const schema = input.requestedSchema || input.requested_schema;
    if (schema) box.append(el("pre", null, pretty(schema)));
    const content = el("textarea");
    content.placeholder = "回答（JSON）";
    buttons.append(
      button("回答する", "yes", () => {
        let value = null;
        try { value = content.value.trim() ? JSON.parse(content.value) : {}; } catch { return card("回答が JSON ではありません", content.value, "error"); }
        answer(event.request_id, { allow: true, content: value }, box);
      }),
      button("断る", "", () => answer(event.request_id, { allow: false }, box)));
    box.append(content, buttons);
    return box;
  }
  box.append(el("h4", null, "質問があります"));
  const fields = input.questions.map((q, n) => {
    const set = el("fieldset");
    set.append(el("legend", null, q.question));
    const picks = [];
    for (const option of q.options || []) {
      const label = el("label");
      const pick = el("input");
      pick.type = q.multiSelect ? "checkbox" : "radio";
      pick.name = `q-${event.request_id}-${n}`;
      pick.value = option.label;
      label.append(pick, document.createTextNode(` ${option.label}${option.description ? " — " + option.description : ""}`));
      set.append(label);
      picks.push(pick);
    }
    const other = el("input");
    other.type = q.isSecret ? "password" : "text";
    other.placeholder = "ほかの答え";
    set.append(other);
    box.append(set);
    return { q, chosen: () => { const list = picks.filter((p) => p.checked).map((p) => p.value); if (other.value.trim()) list.push(other.value.trim()); return list; } };
  });
  const codex = app.conv.vendor === "codex";
  buttons.append(
    button("回答する", "yes", () => {
      if (fields.some((f) => !f.chosen().length)) return card("未回答の質問があります", "", "error");
      if (codex) {
        const answers = Object.fromEntries(fields.map((f) => [f.q.id, { answers: f.chosen() }]));
        answer(event.request_id, { answers }, box);
      } else {
        const answers = Object.fromEntries(fields.map((f) => [f.q.question, f.chosen().join(", ")]));
        answer(event.request_id, { allow: true, updated_input: { ...input, answers } }, box);
      }
    }),
    button("答えない", "", () => answer(event.request_id, codex ? { answers: {} } : { allow: false }, box)));
  box.append(buttons);
  return box;
}

// ---- what a command answers -----------------------------------------------------------------

function card(title, text, cls) {
  const box = el("div", "card" + (cls ? " " + cls : ""));
  box.append(el("h4", null, title));
  if (text) box.append(el("pre", null, text));
  put(box);
  $("#log").scrollTop = $("#log").scrollHeight;
  return box;
}

function show(result) {
  switch (result.kind) {
    case "note":
      card(result.text);
      break;
    case "data":
      card(result.title, pretty(result.data));
      if (result.then) show(result.then);
      break;
    case "ask": {
      const row = el("form", "row");
      const words = el("input");
      words.type = "text";
      const go = el("button", "", "実行する");
      row.append(words, go);
      row.addEventListener("submit", (e) => { e.preventDefault(); if (words.value.trim()) command(result.command + words.value.trim()); });
      card(result.title).append(row);
      words.focus();
      break;
    }
    case "choose": {
      const box = card(result.title, result.data ? pretty(result.data) : "");
      const choices = el("div", "choices");
      for (const choice of result.choices) {
        const pick = button(choice.label, "", () => command(choice.command));
        if (choice.note) pick.append(el("small", null, choice.note));
        choices.append(pick);
      }
      box.append(choices);
      break;
    }
    case "copy":
      navigator.clipboard.writeText(result.text).then(() => card("コピーしました", result.text), () => card("コピーできませんでした。ここから選んでください", result.text));
      break;
    case "download": {
      const link = el("a", null, `保存: ${result.name}`);
      link.href = URL.createObjectURL(new Blob([result.text], { type: "text/plain" }));
      link.download = result.name.split("/").pop();
      card("書き出し").append(link);
      link.click();
      break;
    }
    case "client":
      if (result.action === "focus") $("#log").classList.toggle("focus");
      if (result.action === "raw") { $("#log").classList.toggle("raw"); select(app.selected); }
      if (result.action === "insert") { $("#input").value += result.text; $("#input").focus(); }
      break;
    case "switch":
      app.wanted = result.id;
      break;
  }
}

async function command(text) {
  if (!app.conv) return;
  try {
    show(await api("/api/send", { id: app.conv.id, text, page: true }));
  } catch (error) {
    card(`${text} を実行できませんでした`, error.message, "error");
  }
}

// ---- polling --------------------------------------------------------------------------------

async function pollState() {
  try {
    const state = await api("/api/state");
    app.view = state.view;
    app.read = new Set(state.read);
    app.supervisor = state.supervisor;
    $("#down").hidden = state.supervisor;
    $("#send").disabled = !state.supervisor;
    $("#composer-note").textContent = state.supervisor ? "" : "送信は待ちです";
    $("#conn").className = "dot " + (state.supervisor ? "up" : "down");
    $("#conn-text").textContent = state.supervisor ? "接続中" : "Supervisor 停止中（送信は待ち）";
    renderSide();
    if (app.wanted && listed().some((e) => e.id === app.wanted)) { const id = app.wanted; app.wanted = null; select(id); }
    const asking = listed().filter((e) => e.state === "asking").length;
    document.title = asking ? `(${asking}) agent-harness` : "agent-harness";
  } catch (error) {
    $("#conn").className = "dot down";
    $("#conn-text").textContent = "ページのプロセスに届きません";
  }
  if (!app.refused) setTimeout(pollState, 1200);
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
        if (conv.after < 0 && found.first > 0) put(el("div", "turn-end", `これより前の ${found.first} 件は省いています`));
        conv.vendor = found.agent.vendor;
        for (const event of found.events) renderEvent(event);
        const first = conv.after < 0;
        conv.after = found.total;
        conv.turnOpen = found.turn_open;
        if (first) $("#log").scrollTop = $("#log").scrollHeight;
        for (const [id, box] of conv.cards) if (!found.requests.includes(id)) closeAsk(box, "閉じました");
        const state = found.ended ? "ended" : found.requests.length ? "asking" : found.turn_open ? "working" : found.limit ? "limit" : "waiting";
        renderHead(state);
        $("#b-stop").disabled = !found.turn_open;
        $("#b-tasks").textContent = found.background.length ? `裏の作業 ${found.background.length}` : "裏の作業";
        $("#b-model").textContent = found.info.model ? `モデル: ${found.info.model}` : "モデル";
        $("#b-mode").textContent = found.info.permission_mode ? `権限: ${found.info.permission_mode}` : "権限";
      }
    }
  } catch (error) {
    // The next round asks again.
  }
  eventsBusy = false;
  if (eventsAgain) { eventsAgain = false; return pollEvents(); }
  if (!app.refused) eventsTimer = setTimeout(pollEvents, 700);
}
function pollEventsNow() { pollEvents(); }

// ---- the composer ---------------------------------------------------------------------------

function renderAttached() {
  const box = $("#attached");
  box.replaceChildren();
  for (const image of app.conv.images) {
    const preview = el("img");
    preview.src = `data:${image.media_type};base64,${image.data}`;
    preview.alt = "添付する画像";
    preview.title = "クリックで外す";
    preview.addEventListener("click", () => { app.conv.images = app.conv.images.filter((i) => i !== image); renderAttached(); });
    box.append(preview);
  }
}

function attach(files) {
  for (const file of files) {
    if (!file || !file.type.startsWith("image/")) continue;
    const reader = new FileReader();
    reader.onload = () => { app.conv.images.push({ media_type: file.type, data: String(reader.result).split(",")[1] }); renderAttached(); };
    reader.readAsDataURL(file);
  }
}

async function send(event) {
  if (event) event.preventDefault();
  const conv = app.conv, input = $("#input"), text = input.value;
  if (!conv || (!text.trim() && !conv.images.length)) return;
  if (!app.supervisor) { card("まだ送れません", "Supervisor が戻るまで、下書きはここに残ります。"); return; }
  $("#send").disabled = true;
  try {
    const result = await api("/api/send", { id: conv.id, text, images: conv.images, now: $("#now").checked });
    input.value = "";
    conv.images = [];
    conv.recall = null;
    conv.search = null;
    $("#composer-note").textContent = "";
    renderAttached();
    $("#complete").hidden = true;
    show(result);
    pollEventsNow();
  } catch (error) {
    card("送れませんでした（下書きは残っています）", error.message, "error");
  }
  $("#send").disabled = !app.supervisor;
}

function offer(items, take) {
  const list = $("#complete");
  list.replaceChildren(...items.map((item, n) => {
    const line = el("li", n === 0 ? "cur" : "", item);
    line.addEventListener("mousedown", (e) => { e.preventDefault(); take(item); });
    return line;
  }));
  list.hidden = !items.length;
}

let completeTimer = null;
function complete() {
  const conv = app.conv, input = $("#input"), value = input.value;
  clearTimeout(completeTimer);
  if (conv.search) return matches();
  const before = value.slice(0, input.selectionStart);
  // A command at the start of the message, or one named partway through it after a space.
  const slash = value.match(/^\/(\S*)$/) || before.match(/\s\/([A-Za-z0-9:_-]*)$/);
  const mention = before.match(/(^|\s)@(\S*)$/);
  if (slash) {
    const take = (item) => {
      const at = input.selectionStart - slash[1].length - 1;
      input.value = input.value.slice(0, at) + item + " " + input.value.slice(input.selectionStart);
      $("#complete").hidden = true;
    };
    const offerCommands = () => offer(conv.commands.filter((c) => c.startsWith(slash[1]) || c.split(":").pop().startsWith(slash[1])).map((c) => "/" + c), take);
    if (conv.commands) return offerCommands();
    api(`/api/info?id=${encodeURIComponent(conv.id)}`).then((info) => {
      conv.commands = info.commands;
      offerCommands();
    }).catch(() => {});
  } else if (mention) {
    completeTimer = setTimeout(() => api("/api/complete", { id: conv.id, query: mention[2] }).then((found) => {
      offer(found.paths, (path) => {
        const at = input.selectionStart - mention[2].length;
        input.value = input.value.slice(0, at) + path + " " + input.value.slice(input.selectionStart);
        $("#complete").hidden = true;
      });
    }).catch(() => {}), 200);
  } else {
    $("#complete").hidden = true;
  }
}

/** What the owner sent here before: to the agents that ran in the same directory first, then to this one. */
function prompts() {
  return [...app.conv.earlier, ...app.conv.history].filter((text, n, all) => text !== all[n - 1]);
}

function recall(step) {
  const conv = app.conv, input = $("#input"), all = prompts();
  if (!all.length) return;
  const at = conv.recall === null || conv.recall === undefined ? all.length : conv.recall;
  conv.recall = Math.max(0, Math.min(all.length, at + step));
  input.value = all[conv.recall] || "";
}

function highlight(step) {
  const lines = [...$("#complete").children];
  const at = lines.findIndex((line) => line.classList.contains("cur"));
  const next = Math.max(0, Math.min(lines.length - 1, at + step));
  lines.forEach((line, n) => line.classList.toggle("cur", n === next));
  if (lines[next]) lines[next].scrollIntoView({ block: "nearest" });
}

/** Search back through what was sent, newest first; the box holds the words searched for meanwhile. */
function search() {
  const conv = app.conv, input = $("#input");
  if (conv.search) return highlight(1);
  conv.search = { before: input.value };
  input.value = "";
  input.focus();
  $("#composer-note").textContent = "送った内容を検索中: ctrl+r で古い方へ、Enter か Tab で入力欄へ、Esc でやめる";
  matches();
}

function matches() {
  const wanted = $("#input").value.toLowerCase();
  offer([...new Set(prompts().reverse())].filter((text) => text.toLowerCase().includes(wanted)).slice(0, 30), endSearch);
}

function endSearch(text) {
  app.conv.search = null;
  $("#input").value = text;
  $("#complete").hidden = true;
  $("#composer-note").textContent = "";
}

/** The queued messages come back into the box, ahead of what is typed there. */
async function takeBack() {
  const conv = app.conv, input = $("#input");
  const queued = [...conv.queued];
  conv.queued.clear();
  try {
    const { taken } = await api("/api/take_back", { id: conv.id, uuids: queued.map(([uuid]) => uuid) });
    const texts = queued.filter(([uuid]) => taken.includes(uuid)).map(([, text]) => text);
    if (texts.length) input.value = [...texts, input.value].filter(Boolean).join("\n");
    else recall(-1);
    pollEventsNow();
  } catch (error) {
    card("順番待ちを取り戻せませんでした", error.message, "error");
  }
}

/** The next message the vendor suggests, shown faintly in the empty box. */
function offerSuggestion(text) {
  const input = $("#input");
  if (!input.dataset.plain) input.dataset.plain = input.placeholder;
  if (app.conv) app.conv.suggestion = text;
  input.placeholder = text ? `${text}  （Tab か → で入力欄へ）` : input.dataset.plain;
}

function interrupt() {
  if (app.conv) api("/api/interrupt", { id: app.conv.id }).catch((error) => card("中断できませんでした", error.message, "error"));
}

$("#composer").addEventListener("submit", send);
$("#input").addEventListener("input", complete);
$("#input").addEventListener("keydown", (e) => {
  if (e.isComposing || e.keyCode === 229) return; // never take a key from the IME
  const conv = app.conv, input = e.target, choosing = !$("#complete").hidden;
  const recalling = conv.recall !== null && conv.recall !== undefined;
  const pick = () => $("#complete li.cur").dispatchEvent(new MouseEvent("mousedown"));
  if (e.key === "r" && e.ctrlKey && !e.metaKey) { e.preventDefault(); search(); }
  else if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) send(e);
  else if (conv.search && e.key === "Escape") { e.preventDefault(); endSearch(conv.search.before); }
  else if (conv.search && e.key === "Enter") { e.preventDefault(); if (choosing) pick(); }
  else if (e.key === "Escape") { if (choosing) $("#complete").hidden = true; else if (conv.turnOpen) interrupt(); }
  else if (e.key === "Tab" && choosing) { e.preventDefault(); pick(); }
  else if (choosing && (e.key === "ArrowUp" || e.key === "ArrowDown")) { e.preventDefault(); highlight(e.key === "ArrowDown" ? 1 : -1); }
  else if ((e.key === "Tab" || e.key === "ArrowRight") && conv.suggestion && input.value === "") { e.preventDefault(); input.value = conv.suggestion; offerSuggestion(null); }
  else if (e.key === "ArrowUp" && conv.turnOpen && conv.queued.size && !input.value.slice(0, input.selectionStart).includes("\n")) { e.preventDefault(); takeBack(); }
  else if (e.key === "ArrowUp" && (input.value === "" || recalling)) { e.preventDefault(); recall(-1); }
  else if (e.key === "ArrowDown" && recalling) { e.preventDefault(); recall(1); }
});
$("#b-search").addEventListener("click", search);
$("#checklist").addEventListener("click", () => $("#checklist").classList.toggle("folded"));
$("#input").addEventListener("paste", (e) => attach([...e.clipboardData.items].filter((i) => i.kind === "file").map((i) => i.getAsFile())));
$("#file").addEventListener("change", (e) => { attach(e.target.files); e.target.value = ""; });
$("#b-stash").addEventListener("click", () => {
  const input = $("#input");
  if (input.value) { app.stash.set(app.selected, input.value); input.value = ""; $("#composer-note").textContent = "下書きを退避しました。空のままもう一度押すと戻ります"; }
  else input.value = app.stash.get(app.selected) || "";
});
$("#b-stop").addEventListener("click", interrupt);
$("#b-model").addEventListener("click", () => command("/model"));
$("#b-effort").addEventListener("click", () => command("/effort"));
$("#b-mode").addEventListener("click", () => command(app.conv.vendor === "codex" ? "/permissions" : "/mode"));
$("#b-tasks").addEventListener("click", () => command(app.conv.vendor === "codex" ? "/ps" : "/tasks"));
$("#b-help").addEventListener("click", () => command("/help"));
$("#b-detail").addEventListener("click", () => {
  const on = $("#log").classList.toggle("detail");
  for (const box of $("#log").querySelectorAll("details")) box.open = on;
});
$("#b-close").addEventListener("click", () => {
  const box = card("このエージェントを終了しますか");
  const id = app.conv.id;
  box.append(button("終了する", "", () => api("/api/close", { id }).catch((error) => card("終了できませんでした", error.message, "error"))));
});

// ---- starting a main session ----------------------------------------------------------------

let startIn = null;
function openStart(repo) {
  startIn = repo;
  $("#start-title").textContent = `${repo.name} のメインセッションを始める`;
  $("#start-error").textContent = "";
  $("#overlay").hidden = false;
  $("#picker").hidden = true;
  $("#help").hidden = true;
  $("#start").hidden = false;
}
function closeStart() { $("#start").hidden = true; $("#overlay").hidden = true; }
$("#start-cancel").addEventListener("click", closeStart);
$("#start").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("#start-go").disabled = true;
  $("#start-error").textContent = "";
  try {
    const started = await api("/api/start", { repository: startIn.path, vendor: $("#start-vendor").value, model: $("#start-model").value.trim(), effort: $("#start-effort").value.trim() });
    app.wanted = started.id;
    closeStart();
  } catch (error) {
    $("#start-error").textContent = error.message;
  }
  $("#start-go").disabled = false;
});

openWithCode().then(() => { pollState(); pollEvents(); });
