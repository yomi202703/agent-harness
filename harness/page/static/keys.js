"use strict";
// herdr 0.9.0's default keymap, with a workspace taken as a repository and a tab as an agent
// (docs/specs/leave-herdr.md item 5). The page handles the keys itself.
(() => {
  let prefix = false;
  let picker = null; // {mode: "goto" | "repos" | "help", filter, cur, searching}
  let copy = false;

  const BINDINGS = [
    ["ctrl+b", "prefix（次のキーを待つ）"],
    ["prefix ?", "このヘルプ"],
    ["prefix g", "全エージェントから選んで開く（/ 検索、b w i d で状態を絞る、a 全部）"],
    ["prefix w", "リポジトリを選ぶ"],
    ["prefix o", "通知が指すエージェントを開く"],
    ["prefix n / p", "このリポジトリの次 / 前のエージェント"],
    ["prefix 1..9", "このリポジトリの N 番目のエージェント"],
    ["prefix b", "サイドバーの表示 / 非表示"],
    ["prefix z", "ズーム（開いている会話だけにする）"],
    ["prefix [", "コピーモード: j k で行、ctrl+d ctrl+u で半画面、g G で端、q か Esc で抜ける"],
    ["Esc", "prefix・一覧・コピーモードを抜ける"],
    ["入力欄 ctrl+r", "送った内容を検索する"],
    ["入力欄 ↑", "順番待ちのメッセージを取り戻す。無ければ前に送った内容"],
  ];
  const FILTERS = { b: "asking", w: "working", i: "waiting", d: "ended" };

  const current = () => listed().find((a) => a.key === app.selected);
  const repositoryNow = () => (current() || {}).repo || (listed()[0] || {}).repo;
  const inRepository = () => listed().filter((a) => a.repo === repositoryNow());

  function setPrefix(on) {
    prefix = on;
    $("#prefix-ind").hidden = !on;
  }

  function open(panel) {
    $("#overlay").hidden = false;
    for (const id of ["#picker", "#help", "#start"]) $(id).hidden = id !== panel;
  }

  function closeOverlay() {
    picker = null;
    $("#overlay").hidden = true;
  }

  function openHelp() {
    const help = $("#help");
    help.replaceChildren(el("h3", null, "キー操作（herdr の既定と同じ）"));
    const table = el("table");
    for (const [key, what] of BINDINGS) {
      const line = el("tr");
      line.append(el("td", null, key), el("td", null, what));
      table.append(line);
    }
    help.append(table);
    open("#help");
    picker = { mode: "help" };
  }

  function openPicker(mode) {
    picker = { mode, filter: null, cur: 0, searching: false };
    open("#picker");
    const search = $("#picker-q");
    search.value = "";
    search.placeholder = mode === "goto" ? "/ で検索、b w i d で状態を絞る、a で全部、Enter で開く" : "↑↓ か j k で移動、Enter で開く";
    search.blur();
    document.activeElement && document.activeElement.blur();
    const at = items().findIndex((i) => (mode === "goto" ? i.key === app.selected : i.path === repositoryNow()));
    picker.cur = Math.max(0, at);
    render();
  }

  function items() {
    const query = $("#picker-q").value.trim().toLowerCase();
    if (picker.mode === "repos") {
      return app.view.repositories.filter((r) => !query || r.name.toLowerCase().includes(query));
    }
    return listed().filter((a) => (!picker.filter || a.state === picker.filter) &&
      (!query || `${a.name} ${a.repoName}`.toLowerCase().includes(query)));
  }

  function choose(item) {
    closeOverlay();
    if (!item) return;
    if (item.key) return select(item.key);
    const first = listed().find((a) => a.repo === item.path);
    if (first) select(first.key);
  }

  function render() {
    const found = items();
    picker.cur = Math.max(0, Math.min(picker.cur, found.length - 1));
    const list = $("#picker-list");
    list.replaceChildren();
    let repository = null, place = 0;
    found.forEach((item, n) => {
      const line = el("li", n === picker.cur ? "cur" : "");
      if (picker.mode === "repos") {
        line.append(el("span", "n", String(n + 1)), el("span", null, item.name), el("span", "r", `${listed().filter((a) => a.repo === item.path).length} エージェント`));
      } else {
        // Grouped by repository.
        if (item.repo !== repository) {
          repository = item.repo;
          place = 0;
          list.append(el("li", "head", item.repoName));
        }
        place += 1;
        line.append(el("span", "n", String(place)), el("span", `dot s-${item.state}`), el("span", null, item.name), el("span", "r", STATE_JA[item.state] || item.state));
      }
      line.addEventListener("click", () => choose(item));
      list.append(line);
    });
    const filter = picker.filter ? `絞り込み: ${STATE_JA[picker.filter]}` : "全部";
    $("#picker-filter").textContent = picker.mode === "repos" ? `リポジトリ · ${found.length} 件` : `エージェント · ${filter} · ${found.length} 件`;
    const cur = list.querySelector(".cur");
    if (cur) cur.scrollIntoView({ block: "nearest" });
  }

  function step(by) {
    const list = inRepository();
    if (!list.length) return;
    const at = list.findIndex((a) => a.key === app.selected);
    select(list[(at + by + list.length) % list.length].key);
  }

  function nth(n) {
    const list = inRepository();
    if (list[n - 1]) select(list[n - 1].key);
  }

  function noticeTarget() {
    const pointing = app.view.notices.filter((n) => n.agent);
    const notice = pointing.find((n) => !app.read.has(n.id)) || pointing[0];
    if (notice) return openNotice(notice);
    const asking = listed().find((a) => a.state === "asking");
    if (asking) select(asking.key);
  }

  function copyMode(on) {
    copy = on;
    $("#log").classList.toggle("copy", on);
    if (on && document.activeElement) document.activeElement.blur();
  }

  function prefixed(e) {
    const key = e.key;
    if (key === "?") openHelp();
    else if (key === "g") openPicker("goto");
    else if (key === "w") openPicker("repos");
    else if (key === "o") noticeTarget();
    else if (key === "n") step(1);
    else if (key === "p") step(-1);
    else if (/^[1-9]$/.test(key)) nth(Number(key));
    else if (key === "b") $("#app").classList.toggle("nosidebar");
    else if (key === "z") $("#app").classList.toggle("zoom");
    else if (key === "[") copyMode(true);
  }

  function inPicker(e) {
    if (picker.mode === "help") {
      if (["Escape", "q", "?"].includes(e.key)) closeOverlay();
      return true;
    }
    const search = $("#picker-q");
    if (e.key === "Escape") {
      if (picker.searching) { picker.searching = false; search.blur(); } else closeOverlay();
      return true;
    }
    if (e.key === "Enter") { choose(items()[picker.cur]); return true; }
    if (e.key === "ArrowDown" || (!picker.searching && e.key === "j")) { picker.cur += 1; render(); return true; }
    if (e.key === "ArrowUp" || (!picker.searching && e.key === "k")) { picker.cur = Math.max(0, picker.cur - 1); render(); return true; }
    if (picker.searching) { setTimeout(render, 0); return false; }
    if (e.key === "/") { picker.searching = true; search.focus(); return true; }
    if (picker.mode === "goto") {
      if (FILTERS[e.key]) { picker.filter = FILTERS[e.key]; picker.cur = 0; render(); }
      else if (e.key === "a") { picker.filter = null; search.value = ""; render(); }
    }
    return true;
  }

  function inCopy(e) {
    if (e.metaKey) return false; // the browser's own copy
    const log = $("#log");
    const half = log.clientHeight / 2;
    if (e.key === "q" || e.key === "Escape") copyMode(false);
    else if (e.key === "j" || e.key === "ArrowDown") log.scrollBy(0, 22);
    else if (e.key === "k" || e.key === "ArrowUp") log.scrollBy(0, -22);
    else if (e.ctrlKey && e.key === "d") log.scrollBy(0, half);
    else if (e.ctrlKey && e.key === "u") log.scrollBy(0, -half);
    else if (e.ctrlKey && e.key === "f") log.scrollBy(0, half * 2);
    else if (e.key === "g") log.scrollTop = 0;
    else if (e.key === "G") log.scrollTop = log.scrollHeight;
    return true;
  }

  window.addEventListener("keydown", (e) => {
    if (e.isComposing || e.keyCode === 229) return; // never take a key from the IME
    if (app.refused) return;
    let handled = false;
    if (prefix) {
      if (["Shift", "Control", "Alt", "Meta"].includes(e.key)) return;
      setPrefix(false);
      prefixed(e); // an unknown key after the prefix is swallowed, as herdr swallows it
      handled = true;
    } else if (e.ctrlKey && !e.metaKey && !e.altKey && e.key === "b") {
      setPrefix(true);
      handled = true;
    } else if (picker) {
      handled = inPicker(e);
    } else if (e.key === "Escape" && !$("#start").hidden && !$("#overlay").hidden) {
      closeStart();
      handled = true;
    } else if (copy) {
      handled = inCopy(e);
    }
    if (handled) { e.preventDefault(); e.stopPropagation(); }
  }, true);
})();
