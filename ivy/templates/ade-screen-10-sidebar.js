/* ADE sidebar ── orca components/sidebar の写し(仕様書き起こし 2026-07-08)。
   Projects 見出し → repo 見出し(sticky・hover アクション)→ worktree カード(状態ドット/branch/agent 行)
   → 下部ツールバー。データは A.model()(project=repoRoot / worktree=worktreePath / agent=terminal)。 */
(function(){
'use strict';
var A = window.ADE;
var esc = A.esc, el = A.el;

(window.adeCssParts = window.adeCssParts || []).push(`
#oSidebar{width:280px;min-width:220px;max-width:500px;display:flex;flex-direction:column;overflow:hidden;
  background:var(--worktree-sidebar);color:var(--worktree-sidebar-foreground);flex-shrink:0}
.sb-nav{display:flex;flex-direction:column;gap:2px;padding:8px 8px 4px}
.sb-nav .nb{display:flex;width:100%;align-items:center;gap:8px;border-radius:6px;padding:6px 8px;text-align:left;
  font-size:13px;font-weight:500;letter-spacing:-.01em;color:color-mix(in srgb,var(--worktree-sidebar-foreground) 60%,transparent)}
.sb-nav .nb:hover{background:color-mix(in srgb,var(--worktree-sidebar-foreground) 8%,transparent)}
.sb-nav .nb.on{background:var(--worktree-sidebar-accent);color:var(--worktree-sidebar-accent-foreground)}
.sb-search{display:flex;align-items:center;gap:6px;height:28px;border-radius:6px;padding:0 8px;
  border:1px solid color-mix(in srgb,var(--worktree-sidebar-border) 70%,transparent);
  background:color-mix(in srgb,var(--worktree-sidebar-foreground) 5%,transparent);
  color:color-mix(in srgb,var(--worktree-sidebar-foreground) 45%,transparent);font-size:12px;width:100%;text-align:left}
.sb-search .kbd{margin-left:auto;font-size:10px;border:1px solid var(--worktree-sidebar-border);border-radius:4px;padding:0 4px}
.sb-header{margin-top:8px;display:flex;height:32px;align-items:center;justify-content:space-between;padding:0 8px;gap:8px}
.sb-header .ttl{padding-left:8px;font-size:12px;font-weight:600;color:color-mix(in srgb,var(--muted-foreground) 80%,transparent);user-select:none}
.sb-header .acts{display:flex;align-items:center;gap:6px}
.sb-ib{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:6px;color:var(--muted-foreground)}
.sb-ib:hover{background:var(--worktree-sidebar-accent);color:var(--worktree-sidebar-accent-foreground)}
.sb-list{flex:1;overflow-y:auto;overflow-x:hidden;padding-left:4px}
.sb-repo{position:sticky;top:0;z-index:20;background:var(--worktree-sidebar);display:flex;height:28px;width:100%;
  align-items:center;gap:6px;padding:0 8px 0 10px;text-align:left;cursor:pointer}
.sb-repo .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px;font-weight:600}
.sb-repo .racts{display:flex;align-items:center;gap:2px;opacity:0;background:var(--worktree-sidebar)}
.sb-repo:hover .racts{opacity:1}
.sb-card{position:relative;display:flex;flex-direction:column;margin:0 6px 2px 4px;padding:5px 6px 6px 8px;border-radius:8px;
  border:1px solid transparent;cursor:pointer}
.sb-card:hover{background:color-mix(in srgb,var(--worktree-sidebar-foreground) 5%,transparent)}
.sb-card.sel{background:rgba(0,0,0,.08);border-color:rgba(0,0,0,.015);box-shadow:0 1px 2px rgba(0,0,0,.06)}
@media (prefers-color-scheme: dark){ .sb-card.sel{background:rgba(255,255,255,.10);border-color:color-mix(in srgb,var(--border) 40%,transparent)} }
.sb-card .row1{display:flex;min-width:0;align-items:center;gap:6px}
.sb-card .ttl{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px;line-height:20px}
.sb-card .meta{display:flex;align-items:center;gap:6px;min-width:0;padding-left:18px;font-size:11px;color:var(--muted-foreground)}
.sb-card .meta .br{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sb-card .cacts{position:absolute;right:6px;top:5px;display:none;gap:2px;background:inherit}
.sb-card:hover .cacts{display:flex}
.sb-agent{display:flex;align-items:center;gap:6px;height:24px;margin-left:10px;padding:0 8px 0 6px;border-radius:4px;
  font-size:11px;cursor:grab;min-width:0}
.sb-agent:active{cursor:grabbing}
.sb-agent:hover{background:var(--worktree-sidebar-accent)}
.sb-agent.dragging{opacity:.4}
.sb-agent .tx{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--muted-foreground)}
.sb-agent.unread .tx{font-weight:600;color:var(--foreground)}
.sb-agent .tm{font-size:10px;color:color-mix(in srgb,var(--muted-foreground) 60%,transparent);flex-shrink:0}
/* フラット agent 行(既定 ── 1 worktree に agent 1体の時。行=状態dot+agent名+worktree名(小)+経過)*/
.sb-arow{position:relative;display:flex;align-items:center;gap:6px;height:30px;margin:0 6px 2px 4px;
  padding:0 6px 0 8px;border-radius:6px;font-size:12px;cursor:grab;min-width:0;border:1px solid transparent}
.sb-arow:active{cursor:grabbing}
.sb-arow:hover{background:color-mix(in srgb,var(--worktree-sidebar-foreground) 6%,transparent)}
.sb-arow.dragging{opacity:.4}
.sb-arow.sel{background:rgba(0,0,0,.08);border-color:rgba(0,0,0,.015)}
@media (prefers-color-scheme: dark){ .sb-arow.sel{background:rgba(255,255,255,.10);border-color:color-mix(in srgb,var(--border) 40%,transparent)} }
.sb-arow .nm4{min-width:0;flex-shrink:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--muted-foreground)}
.sb-arow.unread .nm4{font-weight:600;color:var(--foreground)}
.sb-arow .wt{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  font-size:10px;color:color-mix(in srgb,var(--muted-foreground) 70%,transparent)}
.sb-arow .tm{font-size:10px;color:color-mix(in srgb,var(--muted-foreground) 60%,transparent);flex-shrink:0}
.sb-arow .amenu{display:none;flex-shrink:0;width:20px;height:20px;border-radius:4px;
  align-items:center;justify-content:center;color:var(--muted-foreground)}
.sb-arow:hover .amenu{display:inline-flex}
.sb-arow .amenu:hover{background:var(--worktree-sidebar-accent);color:var(--foreground)}
.sb-toolbar{margin-top:auto;flex-shrink:0;display:flex;align-items:center;justify-content:space-between;
  border-top:1px solid var(--worktree-sidebar-border);padding:6px 8px}
.sb-empty{padding:24px 12px;text-align:center;font-size:11px;color:var(--muted-foreground)}
`);

A.renderSidebar = function(){
  var host = A.els.sidebar;
  var projects = A.model();
  /* URL scope(/<repo名>)── ADE もその repo だけに絞る(owner 2026-07-09) */
  if (window.IVY_SCOPE){
    Object.keys(projects).forEach(function(r2){
      if (r2 !== window.IVY_SCOPE.path) delete projects[r2];
    });
  }
  var roots = Object.keys(projects).sort();
  var h = '';

  /* nav(orca SidebarNav: Automations / Agents / Search)*/
  h += '<div class="sb-nav">' +
    '<button type="button" class="nb' + (A.view === 'automations' ? ' on' : '') + '" data-nav="automations">' +
      adeIcon('calendar-clock', 16) + 'Automations</button>' +
    '<button type="button" class="nb' + (A.view === 'activity' ? ' on' : '') + '" data-nav="activity">' +
      adeIcon('bell', 16) + 'Agents' + unreadBadge() + '</button>' +
    '<button type="button" class="sb-search" data-nav="palette">' + adeIcon('search', 12) +
      'Search<span class="kbd">⌘J</span></button>' +
  '</div>';

  /* header ── scope 付き(/<repo名>)では project は URL で決まっているので Projects 階層を出さない
     (owner 2026-07-09「projects すでに指定されていますよね」)── Workspaces 直載せ+新規だけ。 */
  if (window.IVY_SCOPE){
    h += '<div class="sb-header"><span class="ttl">Workspaces</span><div class="acts">' +
      '<button type="button" class="sb-ib" data-act="scopemenu" title="Project actions">' + adeIcon('ellipsis', 14) + '</button>' +
      '<button type="button" class="sb-ib" data-act="newws" title="New workspace">' + adeIcon('plus', 14) + '</button>' +
    '</div></div>';
  } else {
    h += '<div class="sb-header"><span class="ttl">Projects</span><div class="acts">' +
      '<button type="button" class="sb-ib" data-act="addproj" title="Add Project">' + adeIcon('folder-plus', 14) + '</button>' +
      '<button type="button" class="sb-ib" data-act="newws" title="New workspace">' + adeIcon('plus', 14) + '</button>' +
    '</div></div>';
  }

  /* worktree list */
  h += '<div class="sb-list">';
  if (!roots.length){
    h += '<div class="sb-empty">No workspaces found<br><br>右上の ＋ か下の「New workspace」で<br>agent 入りの worktree を作れます</div>';
  }
  roots.forEach(function(root){
    var p = projects[root];
    /* scope 付きでは repo 見出し行も冗長(1 repo 固定)── worktree カードを直載せ */
    if (!window.IVY_SCOPE){
      h += '<div class="sb-repo" data-root="' + esc(root) + '">' +
        '<span style="display:inline-flex;width:16px;justify-content:center">' + adeIcon('folder-tree', 14) + '</span>' +
        '<span class="nm">' + esc(p.name) + '</span>' +
        '<span class="racts">' +
          '<button type="button" class="sb-ib" data-ract="menu" title="Project actions">' + adeIcon('ellipsis', 14) + '</button>' +
          '<button type="button" class="sb-ib" data-ract="new" title="Create workspace for ' + esc(p.name) + '">' + adeIcon('plus', 12) + '</button>' +
        '</span></div>';
    }
    var wkeys = Object.keys(p.worktrees).sort(function(a, b){
      return (p.worktrees[a].primary ? 0 : 1) - (p.worktrees[b].primary ? 0 : 1) || a.localeCompare(b);
    });
    wkeys.forEach(function(wkey){
      var w = p.worktrees[wkey];
      var agents = w.agents.slice().sort(function(a, b){ return (a.createdAt || 0) - (b.createdAt || 0); });
      /* 既定はフラット: 1 worktree に agent 1体なら、行そのものを agent 行にする(worktree 名は小さく添える)。
         agent が2体以上いる時だけ、その worktree を見出しにした入れ子(旧カード)で出す。0体は器として見出しで残す。 */
      if (agents.length === 1){
        var a = agents[0];
        h += '<div class="sb-arow' + (A.unread[a.handle] ? ' unread' : '') + (A.sel === wkey ? ' sel' : '') +
            '" data-agent="' + esc(a.handle) + '" data-wkey="' + esc(wkey) + '" draggable="true">' +
          A.dotHtml(a.state, true, A.stateLabel(a.state) + (a.event ? ' · ' + a.event : '')) +
          adeIcon('square-terminal', 13) +
          '<span class="nm4">' + esc(a.title || a.handle) + '</span>' +
          '<span class="wt" title="' + esc(wkey) + '">' + esc(w.name) + (w.branch && !w.primary ? ' · ' + esc(w.branch) : '') + '</span>' +
          '<span class="tm">' + (a.at ? esc(shortAge(a.at)) : '') + '</span>' +
          '<button type="button" class="amenu" data-wtmenu="' + esc(wkey) + '" title="Workspace actions">' + adeIcon('ellipsis', 14) + '</button>' +
        '</div>';
        return;
      }
      var st = A.worktreeStatus(w);
      h += '<div class="sb-card' + (A.sel === wkey ? ' sel' : '') + '" data-wkey="' + esc(wkey) + '">' +
        '<div class="row1">' + A.dotHtml(st, false, A.stateLabel(st)) +
          '<span class="ttl">' + esc(w.name) + '</span>' +
          (w.primary ? '<span class="o-badge" title="Primary worktree (original clone directory)">primary</span>' : '') +
        '</div>' +
        (w.branch && !w.primary ? '<div class="meta">' + adeIcon('git-branch', 11) + '<span class="br">' + esc(w.branch) + '</span></div>' : '') +
        '<div class="cacts">' +
          '<button type="button" class="sb-ib" data-cact="menu" title="Workspace actions">' + adeIcon('ellipsis', 14) + '</button>' +
        '</div>';
      /* 入れ子 agent 行(orca DashboardAgentRow: dot + identity + テキスト + 時刻)*/
      agents.forEach(function(a){
        h += '<div class="sb-agent' + (A.unread[a.handle] ? ' unread' : '') + '" data-agent="' + esc(a.handle) + '" data-wkey="' + esc(wkey) + '">' +
          A.dotHtml(a.state, true, A.stateLabel(a.state) + (a.event ? ' · ' + a.event : '')) +
          adeIcon('square-terminal', 13) +
          '<span class="tx">' + esc(a.title || a.handle) + '</span>' +
          '<span class="tm">' + (a.at ? esc(shortAge(a.at)) : '') + '</span></div>';
      });
      h += '</div>';
    });
  });
  h += '</div>';

  /* footer toolbar(Settings / Help | Crosshair)*/
  h += '<div class="sb-toolbar"><div style="display:flex;gap:4px">' +
    '<button type="button" class="sb-ib" data-act="settings" title="Settings">' + adeIcon('settings', 14) + '</button>' +
    '<button type="button" class="sb-ib" data-act="help" title="Help">' + adeIcon('circle-help', 14) + '</button>' +
  '</div><div style="display:flex;gap:4px">' +
    '<button type="button" class="sb-ib" data-act="locate" title="現在の workspace へスクロール">' + adeIcon('crosshair', 14) + '</button>' +
  '</div></div>';

  /* スクロール位置を再描画で失わない(3秒 poll 由来の再描画でも同じ) */
  var oldList = host.querySelector('.sb-list');
  var keepScroll = oldList ? oldList.scrollTop : 0;
  host.innerHTML = h;
  var newList = host.querySelector('.sb-list');
  if (newList) newList.scrollTop = keepScroll;

  /* ── ハンドラ ── */
  host.querySelectorAll('[data-nav]').forEach(function(b){
    b.onclick = function(){
      var v = b.dataset.nav;
      if (v === 'palette'){ A.openPalette(); return; }
      A.setView(v);
    };
  });
  host.querySelectorAll('[data-act]').forEach(function(b){
    b.onclick = function(){
      if (b.dataset.act === 'addproj') A.openComposer({addProject: true});
      else if (b.dataset.act === 'newws') A.openComposer(window.IVY_SCOPE ? {root: window.IVY_SCOPE.path} : {});
      else if (b.dataset.act === 'scopemenu'){
        var sroot = window.IVY_SCOPE.path;
        A.showMenu(b, [
          {label: 'Project', header: true},
          {label: 'Copy Path', icon: 'copy', go: function(){ navigator.clipboard.writeText(sroot); }},
          {label: 'Open in Finder', icon: 'external-link', go: function(){ A.ivyPost('/api/open', {path: sroot}); }},
          '-',
          {label: 'Create workspace', icon: 'plus', go: function(){ A.openComposer({root: sroot}); }},
        ]);
      }
      else if (b.dataset.act === 'settings') A.setView('settings');
      else if (b.dataset.act === 'help') A.showHelp();
      else if (b.dataset.act === 'locate'){
        var sel = host.querySelector('.sb-card.sel'); if (sel) sel.scrollIntoView({block: 'center'});
      }
    };
  });
  host.querySelectorAll('.sb-repo').forEach(function(r){
    var root = r.dataset.root;
    r.querySelector('[data-ract="new"]').onclick = function(e2){ e2.stopPropagation(); A.openComposer({root: root}); };
    r.querySelector('[data-ract="menu"]').onclick = function(e2){
      e2.stopPropagation();
      A.showMenu(e2.target.closest('button'), [
        {label: 'Project', header: true},
        {label: 'Copy Path', icon: 'copy', go: function(){ navigator.clipboard.writeText(root); }},
        {label: 'Open in Finder', icon: 'external-link', go: function(){ A.ivyPost('/api/open', {path: root}); }},
        '-',
        {label: 'Create workspace', icon: 'plus', go: function(){ A.openComposer({root: root}); }},
      ]);
    };
  });
  host.querySelectorAll('.sb-card').forEach(function(c){
    var wkey = c.dataset.wkey;
    c.onclick = function(e2){
      if (e2.target.closest('.sb-agent') || e2.target.closest('.cacts')) return;
      A.select(wkey);
    };
    c.oncontextmenu = function(e2){ e2.preventDefault(); cardMenu(e2, wkey); };
    var mb = c.querySelector('[data-cact="menu"]');
    if (mb) mb.onclick = function(e2){ e2.stopPropagation(); cardMenu(mb, wkey); };
  });
  /* agent 行(フラット .sb-arow / 入れ子 .sb-agent の両方)── クリック=タブ追加/フォーカス(VSCode の
     Explorer と同じ)。画面全体は切り替えない。右パネルの worktree 追従は openTab→commitFocus が行う。 */
  host.querySelectorAll('.sb-agent, .sb-arow').forEach(function(a2){
    /* 中央ペイン木へドラッグ ── 既存タブ DnD(20-tabs)の 5ゾーンを再利用して chat タブを開く/並べる */
    a2.draggable = true;
    a2.addEventListener('dragstart', function(ev){
      a2.classList.add('dragging');
      if (A.agentDragStart) A.agentDragStart(ev, {handle: a2.dataset.agent, title: agentTitle(a2.dataset.agent), wkey: a2.dataset.wkey});
    });
    a2.addEventListener('dragend', function(){ a2.classList.remove('dragging'); });
    a2.onclick = function(e2){
      if (e2.target.closest('[data-wtmenu]')) return;   // フラット行の … は worktree メニュー(別処理)
      e2.stopPropagation();
      delete A.unread[a2.dataset.agent];
      if (A.view !== 'terminal') A.setView('terminal');   // タブは terminal 面でしか見えないので合わせる
      /* 既定=terminal(worker の実画面)。chat 既定は空の「Start a chat」ばかり見せて
         worker の様子が確認できない(owner 2026-07-10・二度目の同摩擦)。chat は右クリック
         メニュー/タブ右肩の swap で開く。⌘/Ctrl クリックは重複を許して新タブで開く。 */
      A.openTab({type: 'terminal', handle: a2.dataset.agent, title: agentTitle(a2.dataset.agent), wkey: a2.dataset.wkey}, e2.metaKey || e2.ctrlKey);
    };
    a2.oncontextmenu = function(e2){
      e2.preventDefault(); e2.stopPropagation();
      var handle = a2.dataset.agent, wkey = a2.dataset.wkey;
      A.showMenu(e2, [
        {label: 'Agent ' + handle, header: true},
        {label: 'Open chat', icon: 'message-square', go: function(){ if (A.view !== 'terminal') A.setView('terminal'); A.openTab({type: 'chat', handle: handle, title: agentTitle(handle), wkey: wkey}); }},
        {label: 'Open terminal', icon: 'square-terminal', go: function(){ if (A.view !== 'terminal') A.setView('terminal'); A.openTab({type: 'terminal', handle: handle, title: agentTitle(handle), wkey: wkey}); }},
        '-',
        {label: 'Interrupt (Esc)', icon: 'square', go: function(){ A.interrupt(handle); }},
        {label: 'Mark Read', icon: 'bell-off', go: function(){ delete A.unread[handle]; A.renderAll(); }},
      ]);
    };
  });
  /* フラット行の … = その worktree の操作メニュー(adopt/cleanup 等)*/
  host.querySelectorAll('[data-wtmenu]').forEach(function(b){
    b.onclick = function(e2){ e2.stopPropagation(); cardMenu(b, b.dataset.wtmenu); };
  });

  function cardMenu(anchor, wkey){
    var isPrimary = !findWorktree(wkey) || findWorktree(wkey).primary;
    A.showMenu(anchor, [
      {label: 'Workspace', header: true},
      {label: '＋ Agent をこの worktree に追加', icon: 'plus', go: function(){ A.openComposer({worktreePath: wkey}); }},
      {label: 'Copy Path', icon: 'copy', go: function(){ navigator.clipboard.writeText(wkey); }},
      {label: 'Open in Finder', icon: 'external-link', go: function(){ A.ivyPost('/api/open', {path: wkey}); }},
      '-',
      {label: 'Commit（全 stage）', icon: 'check', go: function(){
        var msg = prompt('commit message'); if (!msg) return;
        A.apiPost('gitops', {worktreePath: wkey, action: 'commit', message: msg}).then(function(j){
          alert(j.error || ('committed ' + (j.head || ''))); });
      }},
      {label: 'Push', icon: 'arrow-up', go: function(){
        A.apiPost('gitops', {worktreePath: wkey, action: 'push'}).then(function(j){ alert(j.error || 'pushed'); });
      }},
      {label: '回収（親 repo へ no-ff merge）', icon: 'git-merge', go: function(){
        if (!confirm('この worktree の branch を親 repo に merge しますか?')) return;
        A.apiPost('adopt', {worktreePath: wkey}).then(function(j){ alert(j.error || 'merged'); });
      }},
      '-',
      {label: isPrimary ? 'Remove Project from ADE' : 'Delete', icon: 'trash-2', danger: true, go: function(){
        if (!confirm('worktree とその tmux session を削除します。よろしいですか?')) return;
        A.apiPost('cleanup', {worktreePath: wkey}).then(function(j){
          if (j.error) alert(j.error);
          if (A.sel === wkey) A.select(null);
        });
      }},
    ]);
  }
  function findWorktree(wkey){
    var projects2 = A.model();
    for (var r2 in projects2){ if (projects2[r2].worktrees[wkey]) return projects2[r2].worktrees[wkey]; }
    return null;
  }
  function agentTitle(handle){
    var s = A.state || {};
    var t = (s.terminals || []).filter(function(x){ return x.handle === handle; })[0];
    return (t && t.title) || handle;
  }
  function shortAge(ms){
    var m = Math.floor((Date.now() - ms) / 60000);
    if (m < 1) return 'now'; if (m < 60) return m + 'm';
    var hh = Math.floor(m/60); if (hh < 24) return hh + 'h';
    return Math.floor(hh/24) + 'd';
  }
  function unreadBadge(){
    var n = Object.keys(A.unread).length;
    return n ? '<span style="margin-left:auto;background:var(--primary);color:var(--primary-foreground);' +
      'border-radius:999px;font-size:10px;padding:0 6px;line-height:16px">' + n + '</span>' : '';
  }
};

/* help overlay(orca SidebarSettingsHelpMenu 相当の最小)*/
A.showHelp = function(){
  A.showMenu({clientX: 60, clientY: innerHeight - 220}, [
    {label: 'Keyboard Shortcuts', header: true},
    {label: '⌘J パレット / ⌘T 端末 / ⌘W タブを閉じる', icon: 'keyboard', go: function(){}},
    {label: '⌘D 右に分割 / ⌘⇧D 下に分割 / ⌘] [ ペイン移動', icon: 'keyboard', go: function(){}},
    '-',
    {label: '流れ: 左で workspace を作る → agent が走る → 右の Source Control で diff を見て commit/回収', icon: 'circle-help', go: function(){}},
    {label: 'ドット: 黄回転=作業中 / 琥珀=要応答 / 緑=完了 / 灰=待機', icon: 'circle-help', go: function(){}},
  ]);
};
})();
