/* ADE 画面 core ── orca renderer の丸パクリ(vanilla 翻訳)。
   出自: github.com/stablyai/orca @ cf7fb4f の src/renderer(仕様書き起こし 2026-07-08)。
   design token は orca main.css の :root/.dark を逐語持ち込み(#adeScreen スコープ)。
   構成: 00-core(この file: CSS/状態/API/骨格)→ 10-sidebar → 20-tabs → 30-rightbar → 40-pages。
   shell(workbench.html)との契約: window.AdeScreen = {show, hide} のみ。他は全て自己完結。 */
(function(){
'use strict';

/* ══ 1. design tokens(orca main.css 逐語・#adeScreen スコープ)══ */
var ADE_CSS = `
#adeScreen{
  /* :root(light)── orca main.css 逐語 */
  --app-font-family:'Geist',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
  --font-sans:var(--app-font-family);
  --font-mono:'SF Mono',SFMono-Regular,ui-monospace,'Cascadia Code',Menlo,Consolas,'Liberation Mono',monospace;
  --radius:0.625rem;
  --background:#fff; --editor-surface:#ffffff; --foreground:#0a0a0a;
  --card:#fff; --card-foreground:#0a0a0a; --popover:#fff; --popover-foreground:#0a0a0a;
  --primary:#171717; --primary-foreground:#fafafa;
  --secondary:#f5f5f5; --secondary-foreground:#171717;
  --muted:#f5f5f5; --muted-foreground:#737373;
  --accent:#f5f5f5; --accent-foreground:#171717;
  --destructive:#e40014; --destructive-foreground:#fcf3f3;
  --border:#e5e5e5; --input:#e5e5e5; --ring:#a1a1a1;
  --terminal-pane-locate:#2563eb; --ai-action-accent:#8b5cf6;
  --status-success:#15803d;
  --worktree-sidebar:#f5f5f5; --worktree-sidebar-foreground:#0a0a0a;
  --worktree-sidebar-accent:#eaeaea; --worktree-sidebar-accent-foreground:#171717;
  --worktree-sidebar-border:#e5e5e5; --worktree-sidebar-ring:#a1a1a1;
  --sidebar:#fafafa; --sidebar-foreground:#0a0a0a;
  --sidebar-accent:#f5f5f5; --sidebar-accent-foreground:#171717;
  --sidebar-border:#e5e5e5; --sidebar-ring:#a1a1a1;
  --git-decoration-added:#587c0c; --git-decoration-modified:#895503;
  --git-decoration-deleted:#ad0707; --git-decoration-renamed:#007acc;
  --git-decoration-untracked:#007100; --git-decoration-copied:#007acc;
  --git-decoration-ignored:#8c8c8c;
  /* diff 行背景(orca は Monaco vs 既定に依存 ── 既知の既定値を自前指定) */
  --diff-ins:rgba(155,185,85,.2); --diff-del:rgba(255,0,0,.2);
  --term-bg:#ffffff; --term-fg:#2e3434;  /* Builtin Tango Light */
  --bg-titlebar:var(--card);
  font-family:var(--font-sans); color:var(--foreground); background:var(--background);
}
@media (prefers-color-scheme: dark){ #adeScreen{
  /* .dark ── orca main.css 逐語 */
  --background:#0a0a0a; --editor-surface:#1e1e1e; --foreground:#fafafa;
  --card:#171717; --card-foreground:#fafafa; --popover:#171717; --popover-foreground:#fafafa;
  --primary:#e5e5e5; --primary-foreground:#171717;
  --secondary:#262626; --secondary-foreground:#fafafa;
  --muted:#262626; --muted-foreground:#a1a1a1;
  --accent:#404040; --accent-foreground:#fafafa;
  --destructive:#ff6568; --destructive-foreground:#df2225;
  --border:rgb(255 255 255 / 0.07); --input:rgb(255 255 255 / 0.15); --ring:#737373;
  --terminal-pane-locate:#60a5fa; --ai-action-accent:#a78bfa;
  --status-success:#86efac;
  --worktree-sidebar:#2a2a2a; --worktree-sidebar-foreground:#fafafa;
  --worktree-sidebar-accent:#353535; --worktree-sidebar-accent-foreground:#fafafa;
  --worktree-sidebar-border:rgb(255 255 255 / 0.07); --worktree-sidebar-ring:#737373;
  --sidebar:#171717; --sidebar-foreground:#fafafa;
  --sidebar-accent:#262626; --sidebar-accent-foreground:#fafafa;
  --sidebar-border:rgb(255 255 255 / 0.07); --sidebar-ring:#525252;
  --git-decoration-added:#81b88b; --git-decoration-modified:#e2c08d;
  --git-decoration-deleted:#c74e39; --git-decoration-renamed:#73c991;
  --git-decoration-untracked:#73c991; --git-decoration-copied:#73c991;
  --git-decoration-ignored:#6e6e6e;
  --term-bg:#282c34; --term-fg:#ffffff;  /* Ghostty Default Style Dark */
}}

/* ══ 2. 骨格(orca App.tsx: titlebar 36px / row / statusbar 24px)══ */
#adeScreen{flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden;font-size:13px}
#adeScreen *{box-sizing:border-box;margin:0}
#adeScreen button{font-family:inherit;background:none;border:0;color:inherit;cursor:pointer;padding:0}
#adeScreen input,#adeScreen textarea,#adeScreen select{font-family:inherit;color:inherit}
#adeScreen .ade-i{flex-shrink:0;vertical-align:middle}
.o-titlebar{height:36px;min-height:36px;display:flex;align-items:center;background:var(--bg-titlebar,var(--card));
  border-bottom:1px solid var(--border);user-select:none;padding:0 8px;gap:4px}
.o-titlebar .o-app-name{height:24px;padding:0 6px;border-radius:4px;font-size:12px;font-weight:600;
  line-height:24px;color:var(--muted-foreground)}
.o-tbtn{padding:4px 8px;border-radius:4px;color:var(--muted-foreground);display:inline-flex;align-items:center;gap:4px}
.o-tbtn:hover{background:var(--accent);color:var(--foreground)}
.o-tbtn.on{color:var(--foreground);background:var(--accent)}
.o-main{flex:1;min-height:0;display:flex;flex-direction:row;overflow:hidden}
.o-center{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column;overflow:hidden;position:relative}
.o-statusbar{display:flex;align-items:center;height:24px;min-height:24px;padding:0 12px;gap:16px;
  border-top:1px solid var(--border);background:var(--bg-titlebar,var(--card));font-size:12px;user-select:none}
.o-statusbar .seg{display:inline-flex;align-items:center;gap:5px;color:var(--muted-foreground)}
.o-statusbar .seg:hover{color:var(--foreground)}
.o-statusbar .sp{flex:1}

/* ══ 3. 共通部品 ══ */
.o-dot{display:inline-flex;width:12px;height:12px;align-items:center;justify-content:center;flex-shrink:0}
.o-dot i{display:block;width:8px;height:8px;border-radius:999px}
.o-dot.sm{width:10px;height:10px}.o-dot.sm i{width:6px;height:6px}
.o-dot.working i{width:10px;height:10px;background:none;border:2px solid #eab308;border-top-color:transparent;
  animation:o-spin 1s steps(12,end) infinite}
.o-dot.sm.working i{width:8px;height:8px}
.o-dot.permission i,.o-dot.waiting i{background:#f59e0b}
.o-dot.done i,.o-dot.active i{background:#10b981}
.o-dot.blocked i,.o-dot.interrupted i{background:#ef4444}
.o-dot.idle i,.o-dot.inactive i{background:rgba(115,115,115,.4)}
.o-dot.done.check{color:#10b981}
@keyframes o-spin{to{transform:rotate(360deg)}}
@keyframes o-spin-s{to{transform:rotate(360deg)}}
.o-spin{animation:o-spin-s 1s linear infinite}
.o-badge{display:inline-flex;align-items:center;height:16px;padding:0 6px;border-radius:6px;font-size:10px;
  border:1px solid color-mix(in srgb,var(--foreground) 20%,transparent);color:color-mix(in srgb,var(--foreground) 70%,transparent)}
.o-menu{position:fixed;z-index:10010;min-width:208px;background:var(--popover);color:var(--popover-foreground);
  border:1px solid var(--border);border-radius:10px;box-shadow:0 12px 40px rgba(0,0,0,.25);padding:4px;font-size:12px}
.o-menu .mi{display:flex;align-items:center;gap:8px;width:100%;padding:6px 8px;border-radius:7px;text-align:left}
.o-menu .mi:hover{background:var(--accent)}
.o-menu .mi.danger{color:var(--destructive)}
.o-menu .sep{height:1px;background:var(--border);margin:4px 6px}
.o-menu .mlabel{padding:4px 8px;font-size:11px;color:var(--muted-foreground)}
.o-gutter-x{width:4px;cursor:col-resize;flex-shrink:0;background:transparent;transition:background .15s}
.o-gutter-x:hover{background:color-mix(in srgb,var(--ring) 20%,transparent)}
.o-gutter-x.drag{background:color-mix(in srgb,var(--ring) 30%,transparent)}
.o-empty{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;flex:1;
  color:var(--muted-foreground);font-size:12px;text-align:center;padding:24px}
#adeScreen ::-webkit-scrollbar{width:10px;height:10px}
#adeScreen ::-webkit-scrollbar-thumb{background:rgba(180,180,185,.4);border-radius:5px;border:2px solid transparent;background-clip:content-box}
#adeScreen ::-webkit-scrollbar-thumb:hover{background:rgba(180,180,185,.6);background-clip:content-box;border:2px solid transparent}
#adeScreen ::-webkit-scrollbar-track{background:transparent}
`;

/* ══ 4. 状態 ══ */
var A = window.ADE = {
  state: null,            // /api/ade/state の生スナップショット(3秒ポーリング)
  ports: [],              // /api/ade/ports の生スナップショット(表示中のみ低頻度ポーリング)
  gitStatus: {},          // worktreePath -> {status, branch}(source-control 用キャッシュ)
  sel: null,              // 選択中 worktree key(= worktreePath か repoRoot)
  view: 'terminal',       // terminal | tasks | automations | activity | settings
  layouts: {},            // scope key -> {node, groups:{gid:{tabs,active}}, focus:gid}（scope ごとに1本・どの worktree の agent タブも同居）
  unread: {},             // handle -> true(working→非working 遷移で立て、表示で消す)
  lastAgentState: {},     // handle -> state(unread 判定用)
  sidebarOpen: true, rightOpen: true, rightTab: 'explorer',
  mounted: false, pollTimer: null, host: null,
  els: {},                // 主要 DOM 参照
};
/* 選択の保存キーは repo scope ごと(owner 2026-07-09: 別 repo の URL に前の選択〔消えた ade-w1 等〕が
   漏れて Explorer が開けなくなっていた)── /<repo名> ごとに独立。 */
var SELKEY = 'ade-sel' + (window.IVY_SCOPE ? ':' + window.IVY_SCOPE.name : ':all');
try {
  A.sidebarOpen = localStorage.getItem('ade-sb') !== '0';
  A.rightOpen = localStorage.getItem('ade-rb') !== '0';
  A.sel = localStorage.getItem(SELKEY) || null;
} catch(e){}

function esc(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function el(tag, cls, html){ var d = document.createElement(tag); if (cls) d.className = cls; if (html != null) d.innerHTML = html; return d; }
function age(ms){
  var s = Math.floor((Date.now() - ms) / 1000);
  if (s < 60) return 'just now';
  var m = Math.floor(s/60); if (m < 60) return m + 'm ago';
  var h = Math.floor(m/60); if (h < 24) return h + 'h ago';
  return Math.floor(h/24) + 'd ago';
}
A.esc = esc; A.el = el; A.age = age;

/* ══ 5. API 層(daemon /api/ade/* proxy + ivy-serve 直の口)══ */
function api(rest){ return fetch('/api/ade/' + rest).then(function(r){ return r.json(); }); }
function apiPost(rest, body){
  return fetch('/api/ade/' + rest, {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(body || {})}).then(function(r){ return r.json(); });
}
function ivyPost(path, body){
  return fetch(path, {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(body || {})}).then(function(r){ return r.json(); });
}
A.api = api; A.apiPost = apiPost; A.ivyPost = ivyPost;

/* agent の tmux 名は ade-<handle>(spawn 時の規約)── 生キー送信・kill はこの名で */
A.tmuxName = function(handle){ return 'ade-' + handle; };
A.sendKeys = function(handle, keys){ return ivyPost('/api/agentsend', {name: A.tmuxName(handle), keys: keys}); };
A.sendText = function(handle, text){ return apiPost('steer', {handle: handle, text: text}); };
A.interrupt = function(handle){ return ivyPost('/api/agentkill', {name: A.tmuxName(handle), mode: 'interrupt'}); };

/* ══ 6. モデル: /state → project / worktree / agent の木(orca sidebar の形)══ */
/* project = repoRoot、worktree = worktreePath(無ければ repoRoot 自身が primary)、
   agent = terminal(hook 状態つき)。orca useDashboardData の「hook で報告された agent だけ」に倣い、
   状態不明の端末は shell 扱いで agent 行に出すが dot は idle。 */
A.model = function(){
  var s = A.state || {};
  var terms = s.terminals || [];
  /* 永続 registry(orca の登録 repo)── worker がいなくても Project は居続ける(owner 2026-07-09) */
  var registered = A.projects || [];
  var agents = {};
  (s.agents || []).forEach(function(a){ agents[a.handle] = a; });
  var projects = {};   // repoRoot -> {root, name, worktrees:{key:{...}}}
  registered.forEach(function(root){
    projects[root] = {root: root, name: root.split('/').pop(), worktrees: {}};
    projects[root].worktrees[root] = {key: root, path: root, primary: true, branch: '',
      name: root.split('/').pop(), agents: []};
  });
  terms.forEach(function(t){
    var root = t.repoRoot || '(no repo)';
    var p = projects[root] || (projects[root] = {root: root, name: root.split('/').pop(), worktrees: {}});
    var wkey = t.worktreePath || root;
    var w = p.worktrees[wkey] || (p.worktrees[wkey] = {
      key: wkey, path: wkey, primary: !t.worktreePath, branch: t.branch || '',
      name: t.worktreePath ? wkey.split('/').pop() : p.name, agents: []
    });
    if (t.branch && !w.branch) w.branch = t.branch;
    var ag = agents[t.handle] || {};
    w.agents.push({
      handle: t.handle, title: t.title || t.handle, createdAt: t.createdAt || 0,
      state: ag.state || 'idle', at: ag.at || t.createdAt || 0, event: ag.event || ''
    });
  });
  /* lineage の worktree(端末が閉じた後も)を拾う ── lineage は dict(worktreeId → WorktreeLineage) */
  var lin = s.lineage || {};
  Object.keys(lin).forEach(function(k){
    var l = lin[k] || {};
    var wkey = l.worktreePath;
    if (!wkey) return;
    var root = l.parentWorktreeId || l.repoRoot || '(no repo)';
    var p = projects[root] || (projects[root] = {root: root, name: String(root).split('/').pop(), worktrees: {}});
    if (!p.worktrees[wkey]) p.worktrees[wkey] = {
      key: wkey, path: wkey, primary: false, branch: l.branch || '',
      name: wkey.split('/').pop(), agents: []
    };
  });
  return projects;
};
/* worktree 状態 = orca resolveWorktreeStatus の優先順(permission > working > done > inactive) */
A.worktreeStatus = function(w){
  var st = 'inactive';
  w.agents.forEach(function(a){
    if (a.state === 'permission') st = 'permission';
    else if (a.state === 'working' && st !== 'permission') st = 'working';
    else if ((a.state === 'waiting' || a.state === 'done') && st !== 'permission' && st !== 'working') st = 'done';
  });
  return st;
};
A.dotHtml = function(state, sm, title){
  if (state === 'done') return '<span class="o-dot done check' + (sm ? ' sm' : '') + '" title="' + esc(title || 'Done') + '">' + adeIcon('circle-check', sm ? 10 : 12) + '</span>';
  return '<span class="o-dot ' + esc(state) + (sm ? ' sm' : '') + '" title="' + esc(title || state) + '"><i></i></span>';
};
A.stateLabel = function(st){
  return ({working:'Working', blocked:'Blocked', waiting:'Waiting for input', interrupted:'Interrupted',
           done:'Done', idle:'Idle', permission:'Needs attention', dispatched:'Working',
           active:'Active', inactive:'Inactive', listening:'Idle'})[st] || st;
};

/* ══ 7. ポーリング(表示中のみ 3秒)+ 未読/attention ══ */
function poll(){
  api('state').then(function(s){
    A.state = s;
    /* orca createAgentStatusTracker: working → 非 working で未読を立てる */
    (s.agents || []).forEach(function(a){
      var prev = A.lastAgentState[a.handle];
      if (prev === 'working' && a.state !== 'working') A.unread[a.handle] = true;
      A.lastAgentState[a.handle] = a.state;
    });
    try {
      if (A._deepSel){ var d = A._deepSel; A._deepSel = null; A.select(d); }
      else pruneSel();
      /* ポーリングでは全再描画しない ── 3秒ごとの innerHTML 総入れ替えはチカチカ+スクロール喪失の
         原因だった(owner 2026-07-09 朝)。state の要約が変わった時だけ sidebar/statusbar を描き直す。
         center(タブ/pane)と rightbar はユーザー操作時のみ描く(chat pane は自前ポーリング)。 */
      if (!A._deepSel && A.mounted && A.visible()){
        var sig = stateSig(s);
        if (sig !== A._sig){
          A._sig = sig;
          if (A.renderSidebar && A.sidebarOpen) A.renderSidebar();
          if (A.renderStatusbar) A.renderStatusbar();
        }
      }
      updateAttention(s);
    } catch (err) {
      console.error('[ade] render error:', err);   // 握り潰すと「空のまま沈黙」になる(2026-07-08 実測)
    }
  }).catch(function(){ /* daemon 落ち: statusbar が表示する */ });
  A._projTick = (A._projTick || 0) + 1;
  if (A._projTick % 5 === 1) api('projects').then(function(j){
    var next = j.projects || [];
    if (JSON.stringify(next) !== JSON.stringify(A.projects || [])){
      A.projects = next;
      A._sig = '';
      if (A.mounted && A.visible() && A.renderSidebar && A.sidebarOpen) A.renderSidebar();   // 次 poll を待たず即描く
    }
  }).catch(function(){});
  /* ports は重い(daemon 側で lsof)ので 3 tick に 1 回・画面表示中のみ */
  A._portTick = (A._portTick || 0) + 1;
  if (A.visible() && A._portTick % 3 === 1) A.refreshPorts();
  A.pollTimer = setTimeout(poll, 3000);
}
/* 消えた worktree への選択残留を掃除(owner 2026-07-09: 旧 ade-w1 が別 repo の Explorer に出ていた)──
   選択が今のモデル(scope 内)に実在しなければ捨てる。 */
function pruneSel(){
  if (!A.sel) return;
  /* 一時的に空の state(daemon 立ち上げ直後・台帳読み損ね)で選択を破棄しない ──
     「worktree が消えた」と断定できるのは terminal/lineage が1件でも載っている state だけ。
     ここで消すと localStorage(選択)ごと飛び、reload 後の画面が空になる(bugs/ 2026-07-09)。 */
  var s = A.state || {};
  if (!(s.terminals || []).length && !Object.keys(s.lineage || {}).length) return;
  var projects = A.model();
  if (window.IVY_SCOPE){
    Object.keys(projects).forEach(function(r){ if (r !== window.IVY_SCOPE.path) delete projects[r]; });
  }
  var ok = Object.keys(projects).some(function(r){ return !!projects[r].worktrees[A.sel]; });
  if (!ok){
    A.sel = null;
    try{ localStorage.setItem(SELKEY, ''); }catch(e){}
    A._sig = '';
    if (A.mounted && A.visible() && A.renderAll) A.renderAll();
  }
}
/* 「見た目に効く state」だけの要約 ── これが変わらない限り再描画しない */
function stateSig(s){
  return JSON.stringify({
    a: (s.agents || []).map(function(a){ return a.handle + ':' + a.state; }),
    t: (s.terminals || []).map(function(t){ return t.handle + ':' + (t.title || ''); }),
    g: (s.gates || []).filter(function(g){ return g.status === 'pending'; }).map(function(g){ return g.id; }),
    r: (s.runs || []).map(function(r){ return (r.runId || '') + ':' + (r.status || ''); }),
    u: Object.keys(A.unread).length
  });
}
A.refreshPorts = function(){
  return api('ports').then(function(j){
    A.ports = j.ports || [];
    if (A.mounted && A.visible()){
      if (A.renderStatusbar) A.renderStatusbar();
      if (A.rightTab === 'ports' && A.rightOpen && A.view === 'terminal' && A.renderRightbar) A.renderRightbar();
    }
  }).catch(function(){});
};
/* 画面タブの glow(要対応 agent がいれば注記画面にいても光る)── shell の .screen-tab を直接叩く */
function updateAttention(s){
  var need = (s.agents || []).some(function(a){ return a.state === 'permission'; }) ||
             (s.gates || []).some(function(g){ return g.status === 'pending'; }) ||   // worker の質問も要対応
             Object.keys(A.unread).length > 0;
  var tab = document.querySelector('.screen-tab[data-screen="ade"]');
  if (tab) tab.classList.toggle('glow', need);
  var t = document.title.replace(/^● /, '');
  document.title = need ? '● ' + t : t;
}
A.visible = function(){ return A.host && A.host.style.display !== 'none'; };

/* ══ 8. mount / show / hide(shell との契約)══ */
function mount(){
  if (A.mounted) return;
  A.mounted = true;
  /* scope 付き workbench(/<repo名>)では scope repo を registry に自動登録 ──
     Explorer/spawn がその repo で即使える(owner 2026-07-09「explore が開けない」の是正)。 */
  if (window.IVY_SCOPE) apiPost('project', {op: 'add', path: window.IVY_SCOPE.path}).catch(function(){});
  /* deep-link: #ade=<worktreePath> で選択込みで開く(検証・共有用) */
  try {
    var m = decodeURIComponent(location.hash || '').match(/^#ade=(.+)$/);
    if (m){ A.sel = m[1]; A._deepSel = m[1]; }   // 初回 state 到着後に select し直す(自動タブ用)
  } catch(e){}
  var st = document.createElement('style'); st.textContent = ADE_CSS; document.head.appendChild(st);
  /* 各モジュールが adeCssParts に足した CSS も注入 */
  (window.adeCssParts || []).forEach(function(css){
    var s2 = document.createElement('style'); s2.textContent = css; document.head.appendChild(s2);
  });
  A.host = document.getElementById('adeScreen');
  A.host.innerHTML =
    '<div class="o-titlebar">' +
      '<button type="button" class="o-tbtn" id="oSbToggle" title="Toggle sidebar (⌘B)">' + adeIcon('panel-left', 16) + '</button>' +
      '<span class="o-app-name">ADE</span>' +
      '<span style="flex:1"></span>' +
      '<span id="oViewBtns"></span>' +
      '<button type="button" class="o-tbtn" id="oRbToggle" title="Toggle right sidebar">' + adeIcon('panel-right', 16) + '</button>' +
    '</div>' +
    '<div class="o-main">' +
      '<div id="oSidebar"></div>' +
      '<div class="o-gutter-x" id="oSbGutter"></div>' +
      '<div class="o-center" id="oCenter"></div>' +
      '<div class="o-gutter-x" id="oRbGutter"></div>' +
      '<div id="oRightbar"></div>' +
    '</div>' +
    '<div class="o-statusbar" id="oStatusbar"></div>';
  A.els = {
    sidebar: document.getElementById('oSidebar'),
    center: document.getElementById('oCenter'),
    rightbar: document.getElementById('oRightbar'),
    statusbar: document.getElementById('oStatusbar'),
    viewBtns: document.getElementById('oViewBtns'),
  };
  document.getElementById('oSbToggle').onclick = function(){
    A.sidebarOpen = !A.sidebarOpen;
    try{ localStorage.setItem('ade-sb', A.sidebarOpen ? '1' : '0'); }catch(e){}
    A.renderAll();
  };
  document.getElementById('oRbToggle').onclick = function(){
    A.rightOpen = !A.rightOpen;
    try{ localStorage.setItem('ade-rb', A.rightOpen ? '1' : '0'); }catch(e){}
    A.renderAll();
  };
  /* サイドバー幅ドラッグ(orca: 220-500px、右: 220px-) */
  installXDrag(document.getElementById('oSbGutter'), A.els.sidebar, 220, 500, 'ade-sbw');
  installXDrag(document.getElementById('oRbGutter'), A.els.rightbar, 220, 900, 'ade-rbw', true);
  /* view 切替ボタン(orca の activeView: terminal/tasks/automations/activity) */
  renderViewBtns();
  A.installKeys();     // 20-tabs が定義
  poll();
}
function renderViewBtns(){
  var defs = [['terminal','square-terminal','Workspace'],['tasks','list-checks','Tasks'],
              ['automations','calendar-clock','Automations'],['activity','bell','Agents']];
  A.els.viewBtns.innerHTML = defs.map(function(d){
    return '<button type="button" class="o-tbtn' + (A.view === d[0] ? ' on' : '') + '" data-v="' + d[0] + '" title="' + d[2] + '">' +
      adeIcon(d[1], 15) + '<span style="font-size:11px">' + d[2] + '</span></button>';
  }).join('');
  A.els.viewBtns.querySelectorAll('button').forEach(function(b){
    b.onclick = function(){ A.setView(b.dataset.v); };
  });
}
A.setView = function(v){ A.view = v; renderViewBtns(); A.renderAll(); };
A.select = function(wkey){
  A.sel = wkey; A.view = 'terminal';
  try{ localStorage.setItem(SELKEY, wkey || ''); }catch(e){}
  renderViewBtns(); A.renderAll();
  /* orca 同様: 空の workbench なら worktree の先頭 agent の chat タブを自動で開く。
     タブ空間は scope 単一化されたので「空」は稀 ── deep-link/初回で効く保険。 */
  if (wkey && A.layout){
    var lay = A.layout();
    var empty = Object.keys(lay.groups).every(function(g){ return !lay.groups[g].tabs.length; });
    if (empty){
      var projects = A.model();
      for (var r in projects){
        var w = projects[r].worktrees[wkey];
        if (w && w.agents.length){ A.openTab({type: 'chat', handle: w.agents[0].handle, title: w.agents[0].title || w.agents[0].handle, wkey: wkey}); break; }
      }
    }
  }
};
/* A.sel を静かに更新(view 切替も全再描画もしない)── active タブの worktree 追従で使う。
   実際の再描画は呼び出し側(20-tabs の commitFocus)が変わった面だけ行う。 */
A.setSelSilent = function(wkey){
  A.sel = wkey;
  try{ localStorage.setItem(SELKEY, wkey || ''); }catch(e){}
};
function installXDrag(g, target, min, max, storeKey, fromRight){
  try { var saved = localStorage.getItem(storeKey); if (saved) target.style.width = saved + 'px'; } catch(e){}
  g.addEventListener('mousedown', function(ev){
    ev.preventDefault();
    g.classList.add('drag');
    var startX = ev.clientX, startW = target.getBoundingClientRect().width;
    function mv(e2){
      var d = e2.clientX - startX; if (fromRight) d = -d;
      var w = Math.max(min, Math.min(max, startW + d));
      target.style.width = w + 'px';
    }
    function up(){
      g.classList.remove('drag');
      document.removeEventListener('mousemove', mv); document.removeEventListener('mouseup', up);
      try{ localStorage.setItem(storeKey, Math.round(target.getBoundingClientRect().width)); }catch(e){}
    }
    document.addEventListener('mousemove', mv); document.addEventListener('mouseup', up);
  });
}

/* ══ 9. renderAll(面ごとの描画は各モジュールが A に生やす)══ */
A.renderAll = function(){
  if (!A.mounted) return;
  if (A.state) A._sig = stateSig(A.state);   // 直後の poll が二重描画しないように
  A.els.sidebar.style.display = A.sidebarOpen ? '' : 'none';
  document.getElementById('oSbGutter').style.display = A.sidebarOpen ? '' : 'none';
  var showRight = A.rightOpen && A.view === 'terminal';
  A.els.rightbar.style.display = showRight ? '' : 'none';
  document.getElementById('oRbGutter').style.display = showRight ? '' : 'none';
  if (A.renderSidebar) A.renderSidebar();
  if (A.renderCenter) A.renderCenter();
  if (A.renderRightbar && showRight) A.renderRightbar();
  if (A.renderStatusbar) A.renderStatusbar();
};

/* ══ 10. 共通 UI: コンテキストメニュー / tooltip ══ */
A.showMenu = function(anchorOrEvent, items){
  var old = document.querySelector('.o-menu'); if (old) old.remove();
  var m = el('div', 'o-menu');
  items.forEach(function(it){
    if (it === '-'){ m.appendChild(el('div', 'sep')); return; }
    if (it.label && it.header){ m.appendChild(el('div', 'mlabel', esc(it.label))); return; }
    var b = el('button', 'mi' + (it.danger ? ' danger' : ''),
      (it.icon ? adeIcon(it.icon, 14) : '') + '<span>' + esc(it.label) + '</span>' +
      (it.hint ? '<span style="margin-left:auto;font-size:10px;color:var(--muted-foreground)">' + esc(it.hint) + '</span>' : ''));
    b.type = 'button';
    b.onclick = function(){ m.remove(); it.go(); };
    m.appendChild(b);
  });
  (window.ADE.host || document.body).appendChild(m);   // #adeScreen 内に置く ── CSS 変数(--popover 等)のスコープを届かせる
  var x, y;
  if (anchorOrEvent.clientX != null){ x = anchorOrEvent.clientX; y = anchorOrEvent.clientY; }
  else { var r = anchorOrEvent.getBoundingClientRect(); x = r.left; y = r.bottom + 4; }
  m.style.left = Math.min(x, innerWidth - m.offsetWidth - 8) + 'px';
  m.style.top = Math.min(y, innerHeight - m.offsetHeight - 8) + 'px';
  setTimeout(function(){
    document.addEventListener('mousedown', function h(e2){
      if (!m.contains(e2.target)){ m.remove(); document.removeEventListener('mousedown', h); }
    });
  }, 0);
};

/* ══ 11. shell 契約 ══ */
window.AdeScreen = {
  show: function(){ mount(); A.renderAll(); },
  hide: function(){ /* ポーリングは visible() ガードで自然停止相当(state 取得のみ継続・描画停止) */ }
};
})();
