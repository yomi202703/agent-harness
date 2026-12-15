"use strict";
// The conversation: each event drawn into the log. Text reaches the document through textContent alone.

const OUTCOME_JA = { completed: "ターン終了", interrupted: "中断しました", failed: "失敗しました", usage_limit: "利用上限で止まりました", cut_off: "途中で途切れました" };
const CHECK_JA = { completed: "完了", in_progress: "作業中", inProgress: "作業中", pending: "未着手" };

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
  const summary = el("summary");
  summary.append(el("b", null, label), document.createTextNode(" " + String(head).split("\n")[0].slice(0, 200)));
  box.append(summary, el("pre", null, body));
  return box;
}

/**
 * Draws one event. `past` marks an earlier part being loaded, which changes nothing of the thread as it stands.
 * `flow` keeps what the drawing of a run of events needs: whether a turn runs and whether it has spoken.
 */
function renderEvent(event, conv, target, flow, past) {
  const put = (node) => { target.append(node); return node; };
  switch (event.kind) {
    case "message":
      if (event.role === "assistant") {
        flow.spoke = true;
        const body = app.raw ? el("div", "raw", event.text) : markdown(event.text);
        put(el("div", "msg assistant")).append(body);
      } else if (event.composed) {
        const box = put(el("div", "msg harness"));
        box.title = event.note ? "ハーネス（ターンを始めずに渡した）" : "ハーネス";
        box.append(el("div", "body", event.text));
      } else {
        flow.spoke = false;
        const node = el("div", "msg owner");
        node.append(el("div", "body", event.text));
        if (event.images) node.append(el("div", "note", `画像 ${event.images} 枚`));
        if (!past) { conv.history.push(event.text); conv.suggestion = null; }
        // Claude Code keeps a message sent while a turn runs in its queue until it takes it.
        if (!past && flow.open && event.uuid && conv.vendor === "claude") conv.queued.set(event.uuid, { text: event.text, images: event.images, node });
        else put(node);
      }
      break;
    case "turn_started":
      flow.open = true;
      break;
    case "input_taken": {
      const held = conv.queued.get(event.uuid);
      if (held && !past) { conv.queued.delete(event.uuid); put(held.node); }
      break;
    }
    case "input_withdrawn":
      if (!past) conv.queued.delete(event.uuid);
      break;
    case "suggestion":
      if (!past) conv.suggestion = event.text;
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
    case "question_asked":
      if (!past && !conv.herdr) conv.cards.set(String(event.request_id), put(event.kind === "approval_asked" ? approvalCard(event, conv) : questionCard(event, conv)));
      break;
    case "request_closed": {
      const box = conv.cards.get(String(event.request_id));
      if (box && !past) closeAsk(box, event.how === "withdrawn" ? "取り下げられました" : "回答しました");
      break;
    }
    case "turn_ended": {
      flow.open = false;
      // A command the CLI answers by itself says it only in the turn's result.
      if (!flow.spoke && event.text && event.outcome === "completed") put(el("div", "msg assistant")).append(el("div", "raw", event.text));
      flow.spoke = false;
      let line = OUTCOME_JA[event.outcome] || event.outcome;
      if (event.outcome === "failed" && event.text) line += `: ${event.text}`;
      if (event.reset_at) line += `（リセット ${new Date(event.reset_at * 1000).toLocaleString()}）`;
      put(el("div", "turn-end", line));
      break;
    }
    case "process_ended":
      flow.open = false;
      put(el("div", "turn-end", "エージェントのプロセスが終了しました"));
      // What the agent never took is shown where it was sent, not as waiting.
      if (!past) { for (const held of conv.queued.values()) put(held.node); conv.queued.clear(); }
      break;
    case "session_reset":
      flow.open = false;
      if (!past) { conv.queued.clear(); conv.suggestion = null; conv.checklist = []; }
      put(el("div", "turn-end", "ここから新しい会話です"));
      break;
    case "checklist":
      if (!past) conv.checklist = event.items || [];
      break;
  }
}

function closeAsk(box, how) {
  if (box.classList.contains("closed")) return;
  box.classList.add("closed");
  for (const control of box.querySelectorAll("input, textarea")) control.disabled = true;
  for (const actions of box.querySelectorAll(".actions")) actions.remove();
  box.append(el("div", "note", how));
}

async function answer(conv, requestId, fields, box) {
  try {
    await api("/api/answer", { id: conv.id, request_id: requestId, ...fields });
    closeAsk(box, "回答しました");
  } catch (error) {
    card("回答を送れませんでした", error.message, "error");
  }
}

function approvalCard(event, conv) {
  const box = el("div", "ask approval");
  const plan = event.tool === "ExitPlanMode" && event.input && event.input.plan;
  const what = el("div", "what");
  what.append(icon("shield"), el("div", null, plan ? "このプランで進めてよいですか" : event.tool));
  const actions = el("div", "actions");
  const more = el("button", "plain");
  more.type = "button";
  more.setAttribute("aria-label", "その他の承認オプション");
  more.title = "その他の承認オプション";
  more.append(icon("ellipsis"));
  const menu = el("div", "menu");
  menu.hidden = true;
  menu.append(button("このセッションでは常に許可", "item", () => answer(conv, event.request_id, { allow: true, always: true }, box)));
  more.addEventListener("click", () => toggleMenu(menu, more));
  actions.append(more, menu,
    button("拒否", "plain", () => answer(conv, event.request_id, { allow: false }, box)),
    button("承認", "primary", () => answer(conv, event.request_id, { allow: true }, box)));
  box.append(what, el("div", "detail", plan ? event.input.plan : pretty(event.input)), actions);
  return box;
}

function questionCard(event, conv) {
  const box = el("div", "ask");
  const input = event.input || {};
  const actions = el("div", "actions");
  if (!Array.isArray(input.questions)) {
    // A question of an MCP server's: its text, the shape it asks for, and the answer as JSON.
    box.append(el("h4", null, input.message || "質問があります"));
    if (input.url) box.append(el("pre", null, input.url));
    const schema = input.requestedSchema || input.requested_schema;
    if (schema) box.append(el("pre", null, pretty(schema)));
    const content = el("textarea");
    content.placeholder = "回答（JSON）";
    actions.append(
      button("断る", "plain", () => answer(conv, event.request_id, { allow: false }, box)),
      button("回答する", "primary", () => {
        let value = null;
        try { value = content.value.trim() ? JSON.parse(content.value) : {}; } catch { return card("回答が JSON ではありません", content.value, "error"); }
        answer(conv, event.request_id, { allow: true, content: value }, box);
      }));
    box.append(content, actions);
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
  const codex = conv.vendor === "codex";
  actions.append(
    button("答えない", "plain", () => answer(conv, event.request_id, codex ? { answers: {} } : { allow: false }, box)),
    button("回答する", "primary", () => {
      if (fields.some((f) => !f.chosen().length)) return card("未回答の質問があります", "", "error");
      if (codex) {
        const answers = Object.fromEntries(fields.map((f) => [f.q.id, { answers: f.chosen() }]));
        answer(conv, event.request_id, { answers }, box);
      } else {
        const answers = Object.fromEntries(fields.map((f) => [f.q.question, f.chosen().join(", ")]));
        answer(conv, event.request_id, { allow: true, updated_input: { ...input, answers } }, box);
      }
    }));
  box.append(actions);
  return box;
}

/** A card of the page's own at the end of the log: a notice, or what a command of the page's answered. */
function card(title, text, cls) {
  const box = el("div", "card" + (cls ? " " + cls : ""));
  box.append(el("h4", null, title));
  if (text) box.append(el("pre", null, text));
  const log = $("#log");
  if (log) { log.insertBefore(box, $("#log-end")); log.scrollTop = log.scrollHeight; }
  return box;
}

/** What a command of the page's answers. */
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
      const go = el("button", "primary", "実行する");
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
        const pick = button(choice.label, "plain", () => command(choice.command));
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
      if (result.action === "focus") app.focus = !app.focus;
      if (result.action === "focus") $("#main").classList.toggle("focus", app.focus);
      if (result.action === "raw") { app.raw = !app.raw; select(app.selected, true); }
      if (result.action === "insert") { const box = $("#input"); box.value += result.text; box.focus(); }
      break;
    case "switch":
      app.wanted = result.id;
      break;
  }
}
