"use strict";
// The box and what belongs to it: sending and the queue, the model picker, permissions, stashed drafts, the
// commands and files menu, attachments. `conv` is the thread the box writes to; `conv.id` is null before a new
// thread has started.

const EFFORT_JA = { none: "なし", minimal: "最小", low: "低", medium: "中", high: "高", xhigh: "超高", max: "最大", ultra: "ウルトラ", persistent: "持続" };
const EFFORT_ORDER = Object.keys(EFFORT_JA);
const VENDORS = [["claude", "Claude", "Cl"], ["codex", "Codex", "Cx"]];
const MODES = {
  claude: [["default", "要承認"], ["acceptEdits", "編集を自動承認"], ["auto", "自動"]],
  codex: [["read-only", "要承認"], ["auto", "自動"], ["full-access", "フルアクセス"]],
};
// The names of modes a session may report that the page does not offer.
const OTHER_MODES = { plan: "プラン", bypassPermissions: "フルアクセス", dontAsk: "確認なし" };
const SANDBOXES = { "read-only": "read-only", readOnly: "read-only", "workspace-write": "auto", workspaceWrite: "auto", "danger-full-access": "full-access", dangerFullAccess: "full-access" };
const MODELS_SHOWN = 5;
const HERDR_NOTE = "herdr で動いています。ここでは読むことと、メッセージを送ることだけができます。承認・中断・モデルや権限の切り替えは herdr で行います。";

const capital = (word) => word.charAt(0).toUpperCase() + word.slice(1);

function modelLabel(model) {
  if (!model || model === "default") return "デフォルト";
  let found = model.match(/^claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?(?:\[1m\])?$/);
  if (found) return `${capital(found[1])} ${found[2]}${found[3] ? "." + found[3] : ""}`;
  found = model.match(/^gpt-([\d.]+)((?:-[a-z]+)*)$/);
  if (found) return `GPT-${found[1]}${found[2].split("-").map((w) => (w ? " " + capital(w) : "")).join("")}`;
  return model;
}

function modeKey(vendor, info, started) {
  if (vendor === "claude") return info.permission_mode || started.permission_mode || "default";
  return SANDBOXES[info.sandbox] || SANDBOXES[started.sandbox] || null;
}

function modeName(vendor, key) {
  const found = (MODES[vendor] || []).find(([k]) => k === key);
  return found ? found[1] : OTHER_MODES[key] || "デフォルト";
}

function iconButton(name, label, cls, action) {
  const node = el("button", cls);
  node.type = "button";
  node.setAttribute("aria-label", label);
  node.title = label;
  node.append(icon(name));
  node.addEventListener("click", action);
  return node;
}

function stashed() {
  return stored("ah-stash", []);
}

/** The box of a thread or of a new one, built once; `update` brings what changes with the thread up to date. */
function buildComposer(conv) {
  const box = el("div", "composer");
  const queue = el("div", "queue");
  const stashTab = button("", "stash-tab", () => { stashList.hidden = !stashList.hidden; drawStash(); });
  const stashList = el("div", "stash-list");
  stashList.hidden = true;
  const note = el("div", "herdr-note");
  note.append(icon("terminal"), el("div", null, HERDR_NOTE));
  note.hidden = !conv.herdr;
  const failed = el("div", "failed");
  failed.hidden = true;
  failed.append(el("div", null, "このエージェントは止まり、自動の再開に失敗しました。"), button("再開", "primary", () => restart(conv)));

  const form = el("form", "box");
  form.autocomplete = "off";
  const complete = el("ul", "complete");
  complete.hidden = true;
  const attached = el("div", "attached");
  const input = el("textarea");
  input.id = "input";
  input.rows = 3;
  const tools = el("div", "tools");
  const chip = el("div", "chip");
  chip.hidden = true;
  const file = el("input");
  file.type = "file";
  file.accept = "image/*";
  file.multiple = true;
  file.hidden = true;
  const attach = iconButton("paperclip", "画像を添付", "plain", () => file.click());
  attach.hidden = true;
  const more = iconButton("ellipsis", "その他の入力欄のコントロール", "plain", () => toggleMenu(permissions, more));
  more.hidden = conv.herdr;
  const permissions = el("div", "menu permissions");
  permissions.hidden = true;
  const sending = el("button", "send");
  sending.type = "submit";
  tools.append(chip, file, attach, more, permissions, sending);
  form.append(complete, attached, input, tools);

  const under = el("div", "under");
  const folder = el("div", "folder");
  const folderText = el("span");
  folder.append(icon("folder"), folderText);
  const model = button("", "model", () => togglePicker());
  model.hidden = conv.herdr;
  const picker = el("div", "picker");
  picker.hidden = true;
  under.append(folder, model, picker);
  box.append(queue, stashTab, stashList, note, failed, form, under);

  const ui = { box, input, complete, picker, permissions, stashList, more, model, folderText, failed, filter: "", all: false };

  function drawSend() {
    const stop = !conv.herdr && conv.turnOpen;
    const label = stop ? "中断" : "送信";
    if (sending.getAttribute("aria-label") === label) return;
    sending.setAttribute("aria-label", label);
    sending.title = label;
    sending.type = stop ? "button" : "submit";
    sending.classList.toggle("stop", stop);
    sending.replaceChildren(icon(stop ? "square" : "arrow-up"));
  }
  sending.addEventListener("click", (e) => { if (conv.turnOpen && !conv.herdr) { e.preventDefault(); interrupt(conv); } });

  function drawPermissions() {
    const vendor = conv.pick ? conv.pick.vendor : conv.vendor;
    const current = conv.id ? modeKey(vendor, conv.info, conv.started) : conv.permission || (vendor === "claude" ? "auto" : null);
    const shown = JSON.stringify([vendor, current]);
    if (permissions.dataset.shown !== shown) {
      permissions.dataset.shown = shown;
      permissions.replaceChildren(el("div", "label", "権限"), ...(MODES[vendor] || []).map(([key, name]) => {
        const item = button(name, "item", () => { permissions.hidden = true; setMode(conv, key); });
        if (key === current) item.append(icon("check"));
        return item;
      }), el("div", "current", modeName(vendor, current)));
    }
    // The chip says a mode other than the one the thread was started in.
    const began = vendor === "claude" ? conv.started.permission_mode : SANDBOXES[conv.started.sandbox];
    chip.hidden = !conv.id || conv.herdr || !began || began === current;
    chip.textContent = chip.hidden ? "" : modeName(vendor, current);
  }

  function chosen() {
    if (!conv.id) return conv.pick;
    return { vendor: conv.vendor, model: conv.info.model || conv.started.model || "", effort: conv.info.effort || conv.started.effort || "" };
  }

  function drawModel() {
    const now = chosen();
    const effort = now.effort ? ` · ${EFFORT_JA[now.effort] || now.effort}` : "";
    const label = modelLabel(now.model) + effort;
    if (model.textContent !== label) model.textContent = label;
  }

  function togglePicker(focusEffort) {
    picker.hidden = focusEffort ? false : !picker.hidden;
    ui.filter = "";
    ui.all = false;
    if (!picker.hidden) drawPicker();
    if (!picker.hidden && focusEffort) { const found = picker.querySelector(".efforts li"); if (found) found.focus(); }
  }

  function option(text, on, action) {
    const line = el("li", on ? "on" : "");
    line.tabIndex = -1;
    line.append(document.createTextNode(text));
    if (on) line.append(icon("check"));
    line.addEventListener("click", action);
    return line;
  }

  function drawPicker() {
    const now = chosen();
    const vendor = now.vendor || "claude";
    const offered = app.providers[vendor] || [];
    const pick = (fields) => choose(conv, { vendor, model: now.model, effort: now.effort, ...fields }).then(() => { drawModel(); drawPermissions(); if (!picker.hidden) drawPicker(); });

    const rail = el("div", "rail");
    for (const [key, name, mark] of VENDORS) {
      if (conv.id && key !== vendor) continue;
      const item = button(mark, key === vendor ? "on" : "", () => { if (key !== vendor) pick({ vendor: key, model: "", effort: "" }); });
      item.setAttribute("aria-label", name);
      item.title = name;
      rail.append(item);
    }

    const models = el("div", "models");
    const find = el("input");
    find.type = "text";
    find.placeholder = "モデルを検索...";
    find.value = ui.filter;
    const list = el("ul");
    const more = el("div", "older", "さらに表示");
    const fill = () => {
      const wanted = ui.filter.toLowerCase();
      const matching = offered.filter((m) => !wanted || m.model.toLowerCase().includes(wanted) || modelLabel(m.model).toLowerCase().includes(wanted));
      const shown = wanted || ui.all ? matching : matching.slice(0, MODELS_SHOWN);
      list.replaceChildren(option("デフォルト", !now.model, () => pick({ model: "" })),
        ...shown.map((m) => option(modelLabel(m.model), m.model === now.model, () => pick({ model: m.model, effort: m.efforts.includes(now.effort) ? now.effort : "" }))));
      more.hidden = shown.length === matching.length;
    };
    find.addEventListener("input", () => { ui.filter = find.value; fill(); });
    more.addEventListener("click", (e) => { e.stopPropagation(); ui.all = true; fill(); });
    fill();
    models.append(find, list, more);

    const picked = offered.find((m) => m.model === now.model);
    const efforts = picked ? picked.efforts
      : [...new Set(offered.flatMap((m) => m.efforts))].sort((a, b) => EFFORT_ORDER.indexOf(a) - EFFORT_ORDER.indexOf(b));
    const column = el("div", "efforts");
    const levels = el("ul");
    levels.append(option("デフォルト", !now.effort, () => pick({ effort: "" })),
      ...efforts.map((e) => option(EFFORT_JA[e] || e, e === now.effort, () => pick({ effort: e }))));
    column.append(el("div", "label", "推論レベル"), levels);

    picker.replaceChildren(rail, models, column);
  }

  function drawQueue() {
    const items = [...conv.queued, ...(app.held.get(conv.id) || []).map((held) => [held, held])];
    queue.hidden = !items.length;
    const shown = JSON.stringify(items.map(([key, item]) => [typeof key === "string" ? key : null, item.text]));
    if (queue.dataset.shown === shown) return;
    queue.dataset.shown = shown;
    queue.replaceChildren(...items.map(([key, item]) => {
      const line = el("div", "queued");
      line.append(el("span", null, item.text || "（画像）"));
      // A message Claude Code holds with images cannot be taken back whole, so it waits its turn.
      if (typeof key !== "string" || !item.images) line.append(button("今すぐ送信", "plain", () => steer(conv, key)));
      return line;
    }));
  }

  function drawStash() {
    const items = stashed();
    stashTab.hidden = !items.length;
    stashTab.textContent = `退避 ${items.length}`;
    if (!items.length) stashList.hidden = true;
    stashList.replaceChildren(el("div", "label", "退避したプロンプト"), ...items.map((text, n) => {
      const line = el("div", "stashed");
      const drop = () => { const left = stashed(); left.splice(n, 1); store("ah-stash", left); };
      line.append(el("span", null, text),
        button("戻す", "plain", () => { drop(); input.value = [input.value, text].filter(Boolean).join("\n"); stashList.hidden = true; drawStash(); input.focus(); }),
        button("削除", "plain", (e) => { e.stopPropagation(); drop(); drawStash(); }));
      return line;
    }));
  }

  ui.update = () => {
    const holder = conv.herdr ? HERDR_PLACEHOLDER : !conv.id ? NEW_PLACEHOLDER
      : conv.suggestion ? `${conv.suggestion}  （Tab か右矢印キーで入力欄へ）` : HERDR_PLACEHOLDER;
    if (input.placeholder !== holder) input.placeholder = holder;
    folderText.textContent = tilde(conv.cwd || "");
    folder.hidden = !conv.cwd;
    attach.hidden = !conv.id || conv.herdr || conv.ended || conv.agentState === "ended" || conv.agentState === "failed";
    failed.hidden = conv.agentState !== "failed";
    sending.disabled = !app.supervisor;
    drawSend();
    if (!conv.herdr) { drawModel(); drawPermissions(); }
    drawQueue();
    drawStash();
  };
  ui.stash = () => {
    if (input.value) { store("ah-stash", [...stashed(), input.value]); input.value = ""; }
    else stashList.hidden = !stashed().length || !stashList.hidden;
    drawStash();
  };
  ui.togglePicker = togglePicker;
  ui.permissionMenu = () => { if (!conv.herdr) toggleMenu(permissions, more); };
  ui.stepVendor = (step) => {
    const now = chosen();
    const at = VENDORS.findIndex(([key]) => key === now.vendor);
    const next = VENDORS[(at + step + VENDORS.length) % VENDORS.length][0];
    if (conv.id || picker.hidden) return;
    choose(conv, { vendor: next, model: "", effort: "" }).then(() => { drawModel(); drawPermissions(); drawPicker(); });
  };
  ui.pickNth = (n) => { const line = picker.querySelectorAll(".models li")[n - 1]; if (line) line.click(); };
  ui.attach = (files) => {
    for (const each of files) {
      if (!each || !each.type.startsWith("image/")) continue;
      const reader = new FileReader();
      reader.onload = () => { conv.images.push({ media_type: each.type, data: String(reader.result).split(",")[1] }); ui.drawAttached(); };
      reader.readAsDataURL(each);
    }
  };
  ui.drawAttached = () => {
    attached.replaceChildren(...conv.images.map((image) => {
      const preview = el("img");
      preview.src = `data:${image.media_type};base64,${image.data}`;
      preview.alt = "添付する画像";
      preview.title = "クリックで外す";
      preview.addEventListener("click", () => { conv.images = conv.images.filter((i) => i !== image); ui.drawAttached(); });
      return preview;
    }));
  };

  file.addEventListener("change", () => { ui.attach(file.files); file.value = ""; });
  input.addEventListener("paste", (e) => { if (!conv.herdr) ui.attach([...e.clipboardData.items].filter((i) => i.kind === "file").map((i) => i.getAsFile())); });
  form.addEventListener("submit", (e) => { e.preventDefault(); submit(conv, false); });
  input.addEventListener("input", () => completeFor(conv, ui));
  input.addEventListener("keydown", (e) => boxKey(e, conv, ui));
  return ui;
}

/** The keys of the box itself; the page's bindings are in app.js. */
function boxKey(e, conv, ui) {
  if (e.isComposing || e.keyCode === 229) return; // never take a key from the IME
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const input = ui.input, choosing = !ui.complete.hidden;
  const recalling = conv.recall !== null;
  if (choosing && (e.key === "Enter" || e.key === "Tab") && !e.shiftKey) {
    e.preventDefault();
    const line = ui.complete.querySelector("li.cur");
    if (line) line.click();
  } else if (choosing && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
    e.preventDefault();
    const lines = [...ui.complete.children];
    const at = lines.findIndex((line) => line.classList.contains("cur"));
    const next = Math.max(0, Math.min(lines.length - 1, at + (e.key === "ArrowDown" ? 1 : -1)));
    lines.forEach((line, n) => line.classList.toggle("cur", n === next));
    lines[next].scrollIntoView({ block: "nearest" });
  } else if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    submit(conv, false);
  } else if ((e.key === "Tab" || e.key === "ArrowRight") && !e.shiftKey && conv.suggestion && input.value === "") {
    e.preventDefault();
    input.value = conv.suggestion;
    conv.suggestion = null;
    ui.update();
  } else if (e.key === "ArrowUp" && (input.value === "" || recalling)) {
    e.preventDefault();
    recall(conv, ui, -1);
  } else if (e.key === "ArrowDown" && recalling) {
    e.preventDefault();
    recall(conv, ui, 1);
  }
}

/** What was sent before: to the agents that ran in the same directory first, then to this one. */
function recall(conv, ui, step) {
  const all = [...conv.earlier, ...conv.history].filter((text, n, every) => text !== every[n - 1]);
  if (!all.length) return;
  const at = conv.recall === null ? all.length : conv.recall;
  conv.recall = Math.max(0, Math.min(all.length, at + step));
  ui.input.value = all[conv.recall] || "";
  if (conv.recall === all.length) conv.recall = null;
}

function offer(ui, items) {
  ui.complete.replaceChildren(...items.map((item, n) => {
    const line = el("li", n === 0 ? "cur" : "", item.label);
    if (item.under) line.append(el("small", null, item.under));
    line.addEventListener("mousedown", (e) => e.preventDefault());
    line.addEventListener("click", () => { ui.complete.hidden = true; item.take(); });
    return line;
  }));
  ui.complete.hidden = !items.length;
}

/** The menu `/` opens: the page's functions for the vendor, then what else the vendor reports; `@` lists files. */
function completeFor(conv, ui) {
  const input = ui.input;
  clearTimeout(conv.completeTimer);
  conv.recall = null;
  if (!conv.id || conv.herdr) return;
  const before = input.value.slice(0, input.selectionStart);
  // A command at the start of the message, or one named partway through it after a space.
  const slash = input.value.match(/^\/(\S*)$/) || before.match(/\s\/([A-Za-z0-9:_-]*)$/);
  const mention = before.match(/(^|\s)@(\S*)$/);
  const insert = (typedLength, text) => {
    const at = input.selectionStart - typedLength;
    input.value = input.value.slice(0, at) + text + " " + input.value.slice(input.selectionStart);
    input.focus();
  };
  if (slash) {
    const atStart = input.value.startsWith("/");
    const draw = () => {
      if (input.value.slice(0, input.selectionStart) !== before) return;
      const wanted = slash[1].toLowerCase();
      const matches = (name) => name.toLowerCase().startsWith(wanted) || name.split(":").pop().toLowerCase().startsWith(wanted);
      const own = conv.functions.filter((f) => matches(f.command.slice(1).trim()) || f.label.toLowerCase().includes(wanted));
      const names = new Set(conv.functions.map((f) => f.command.slice(1).trim()));
      offer(ui, [
        ...(atStart ? own.map((f) => ({ label: f.label.startsWith("/") ? f.label : `${f.label}（${f.command.trim()}）`, take: () => { input.value = ""; command(f.command); } })) : []),
        ...conv.commands.filter((c) => matches(c) && !(atStart && names.has(c))).map((c) => ({ label: `/${c}`, take: () => insert(slash[1].length + 1, `/${c}`) })),
      ]);
    };
    if (conv.commands) return draw();
    Promise.all([
      api(`/api/info?id=${encodeURIComponent(conv.id)}`).then((info) => info.commands).catch(() => []),
      api("/api/send", { id: conv.id, text: "/help", page: true }).then((found) => found.choices || []).catch(() => []),
    ]).then(([commands, functions]) => { conv.commands = commands; conv.functions = functions; draw(); });
  } else if (mention) {
    conv.completeTimer = setTimeout(() => api("/api/complete", { id: conv.id, query: mention[2] }).then((found) => {
      offer(ui, found.paths.map((path) => ({ label: path, take: () => insert(mention[2].length, path) })));
    }).catch(() => {}), 200);
  } else {
    ui.complete.hidden = true;
  }
}

/** Sends what is in the box. During a turn it is queued; `now` sends it into the turn. */
async function submit(conv, now) {
  const ui = app.composer, input = ui.input, text = input.value;
  if (!text.trim() && !conv.images.length) return;
  if (!app.supervisor) { card("まだ送れません", "Supervisor が戻るまで、下書きはここに残ります。"); return; }
  if (!conv.id) return startThread(conv);
  if (conv.sending) return;
  const images = conv.images;
  ui.complete.hidden = true;
  // Codex takes a message into its running turn at once, so a queued one is held here until the turn ends.
  if (conv.vendor === "codex" && !conv.herdr && conv.turnOpen && !now && !text.startsWith("/") && !text.startsWith("!")) {
    hold(conv.id, [...(app.held.get(conv.id) || []), { text, images }]);
    input.value = "";
    conv.images = [];
    ui.drawAttached();
    ui.update();
    return;
  }
  conv.sending = true;
  input.value = "";
  conv.images = [];
  ui.drawAttached();
  try {
    const result = await api("/api/send", { id: conv.id, text, images, now });
    conv.recall = null;
    show(result);
    pollEvents();
  } catch (error) {
    input.value = [text, input.value].filter(Boolean).join("\n");
    conv.images = [...images, ...conv.images];
    ui.drawAttached();
    card("送れませんでした（下書きは残っています）", error.message, "error");
  }
  conv.sending = false;
}

/** The messages held for a Codex turn to end, kept across reloads where the browser has room. */
function hold(id, items) {
  if (items.length) app.held.set(id, items);
  else app.held.delete(id);
  store("ah-held", [...app.held]);
}

/** Sends a queued message into the turn that runs. */
async function steer(conv, key) {
  if (typeof key !== "string") {
    hold(conv.id, (app.held.get(conv.id) || []).filter((item) => item !== key));
    try { await api("/api/send", { id: conv.id, text: key.text, images: key.images, now: true }); }
    catch (error) { hold(conv.id, [key, ...(app.held.get(conv.id) || [])]); card("送れませんでした", error.message, "error"); }
  } else {
    const item = conv.queued.get(key);
    if (!item || item.images) return;
    try {
      const { taken } = await api("/api/take_back", { id: conv.id, uuids: [key] });
      if (!taken.includes(key)) return;
      conv.queued.delete(key);
      await api("/api/send", { id: conv.id, text: item.text, now: true });
    } catch (error) {
      card("今すぐ送れませんでした", error.message, "error");
    }
  }
  if (app.composer) app.composer.update();
  pollEvents();
}

function steerHead(conv) {
  const claude = [...conv.queued].find(([, item]) => !item.images);
  if (claude) return steer(conv, claude[0]);
  const held = (app.held.get(conv.id) || [])[0];
  if (held) return steer(conv, held);
}

function interrupt(conv) {
  if (conv.id && !conv.herdr) api("/api/interrupt", { id: conv.id }).catch((error) => card("中断できませんでした", error.message, "error"));
}

/** A permission mode picked: asked of the running agent, or kept for the thread about to start. */
async function setMode(conv, key) {
  const vendor = conv.pick ? conv.pick.vendor : conv.vendor;
  if (!conv.id) { conv.permission = key; app.composer.update(); return; }
  try {
    show(await api("/api/send", { id: conv.id, text: `${vendor === "codex" ? "/permissions" : "/mode"} ${key}`, page: true }));
  } catch (error) {
    card("権限を切り替えられませんでした", error.message, "error");
  }
  pollEvents();
}

/** A model or effort picked in the picker. */
async function choose(conv, pick) {
  store("ah-pick", pick);
  if (!conv.id) {
    if (conv.pick.vendor !== pick.vendor) conv.permission = null;
    conv.pick = pick;
    return;
  }
  const run = async (line) => {
    try { show(await api("/api/send", { id: conv.id, text: line, page: true })); }
    catch (error) { card("切り替えられませんでした", error.message, "error"); }
  };
  if (pick.model && pick.model !== conv.info.model) await run(`/model ${pick.model}`);
  if (pick.effort && pick.effort !== conv.info.effort) await run(`/effort ${pick.effort}`);
  conv.info = { ...conv.info, ...(pick.effort ? { effort: pick.effort } : {}) };
  pollEvents();
}

async function restart(conv) {
  try {
    app.wanted = (await api("/api/restart", { id: conv.id })).id;
  } catch (error) {
    card("再開できませんでした", error.message, "error");
  }
}
