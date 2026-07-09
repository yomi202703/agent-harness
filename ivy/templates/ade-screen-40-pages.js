/* ADE ページ群 ── orca Landing / WorktreeJumpPalette(⌘J)/ NewWorkspaceComposer /
   TaskPage / AutomationsPage / ActivityPrototypePage / StatusBar の写し。 */
(function(){
'use strict';
var A = window.ADE;
var esc = A.esc, el = A.el;

(window.adeCssParts = window.adeCssParts || []).push(`
/* Landing */
.ld-root{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:var(--background)}
.ld-col{width:100%;max-width:32rem;padding:0 24px;display:flex;flex-direction:column;align-items:center;gap:16px}
.ld-logo{display:flex;align-items:center;justify-content:center;width:80px;height:80px;border-radius:16px;
  border:1px solid color-mix(in srgb,var(--border) 80%,transparent);box-shadow:0 10px 30px rgba(0,0,0,.4);
  background:#12181e;color:#fff;font-size:34px}
.ld-h1{font-size:36px;font-weight:700;letter-spacing:-.02em}
.ld-desc{font-size:14px;color:var(--muted-foreground);text-align:center}
.ld-btn{display:inline-flex;align-items:center;gap:6px;background:color-mix(in srgb,var(--secondary) 70%,transparent);
  border:1px solid color-mix(in srgb,var(--border) 80%,transparent);color:var(--foreground);font-weight:500;
  font-size:13px;padding:8px 16px;border-radius:6px}
.ld-btn:hover{background:var(--accent)}
.ld-keys{margin-top:24px;width:100%;max-width:20rem;display:flex;flex-direction:column;gap:8px}
.ld-keys .kr{display:grid;grid-template-columns:1fr auto;align-items:center;gap:12px;font-size:13px;color:var(--muted-foreground)}
.kbd2{border:1px solid var(--border);border-radius:4px;padding:1px 6px;font-size:11px;background:var(--muted)}
/* palette(⌘J)*/
.pl-ovl{position:fixed;inset:0;z-index:10005;background:rgba(0,0,0,.55);backdrop-filter:blur(2px);
  display:flex;justify-content:center;align-items:flex-start}
.pl-box{margin-top:13vh;width:736px;max-width:94vw;border-radius:12px;border:1px solid color-mix(in srgb,var(--border) 70%,transparent);
  background:color-mix(in srgb,var(--background) 96%,transparent);box-shadow:0 26px 84px rgba(0,0,0,.32);
  backdrop-filter:blur(20px);display:flex;flex-direction:column;overflow:hidden;color:var(--foreground)}
.pl-in{margin:12px 12px 0;border-radius:8px;border:1px solid color-mix(in srgb,var(--border) 55%,transparent);
  background:color-mix(in srgb,var(--muted) 28%,transparent);padding:0 14px;display:flex;align-items:center;gap:10px}
.pl-in input{flex:1;height:48px;background:none;border:0;outline:0;font-size:14px}
.pl-list{max-height:min(460px,62vh);overflow-y:auto;padding:8px 10px 10px}
.pl-sec{margin:12px 2px 4px;padding:0 12px;font-size:11px;font-weight:500;text-transform:uppercase;
  letter-spacing:.08em;color:color-mix(in srgb,var(--muted-foreground) 70%,transparent)}
.pl-item{margin:0 2px;display:flex;align-items:center;gap:12px;border-radius:8px;border:1px solid transparent;
  padding:10px 12px;cursor:pointer;width:calc(100% - 4px);text-align:left}
.pl-item.sel2{border-color:var(--border);background:var(--accent)}
.pl-item .t1{font-size:14px;font-weight:600}
.pl-item .t2{font-size:12px;color:color-mix(in srgb,var(--muted-foreground) 88%,transparent);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pl-item .bdg{margin-left:auto;font-size:9px;border:1px solid color-mix(in srgb,var(--border) 60%,transparent);
  border-radius:6px;background:color-mix(in srgb,var(--background) 45%,transparent);padding:1px 6px;flex-shrink:0}
.pl-foot{display:flex;gap:12px;padding:8px 14px;border-top:1px solid var(--border);font-size:11px;color:var(--muted-foreground)}
.pl-foot .fk{border:1px solid color-mix(in srgb,var(--border) 60%,transparent);border-radius:999px;
  background:color-mix(in srgb,var(--muted) 35%,transparent);padding:1px 8px;font-size:10px}
/* composer modal */
.cp-ovl{position:fixed;inset:0;z-index:10006;background:rgba(0,0,0,.45);display:flex;align-items:center;justify-content:center}
.cp-box{width:512px;max-width:92vw;max-height:calc(100vh - 2rem);overflow:auto;border-radius:12px;
  border:1px solid var(--border);background:var(--popover);color:var(--popover-foreground);
  box-shadow:0 30px 90px rgba(0,0,0,.4);padding:20px}
.cp-box h3{font-size:15px;font-weight:600;margin-bottom:12px}
.cp-f{display:flex;flex-direction:column;gap:5px;margin-bottom:14px}
.cp-f label{font-size:12px;font-weight:500}
.cp-f label .opt{color:var(--muted-foreground);font-weight:400}
.cp-f input,.cp-f select,.cp-f textarea{height:36px;border:1px solid var(--input);border-radius:8px;
  background:var(--background);padding:0 10px;font-size:13px;outline:0;color:var(--foreground)}
.cp-f textarea{height:auto;min-height:64px;padding:8px 10px;resize:vertical}
.cp-f :focus{border-color:var(--ring)}
.cp-foot{display:flex;align-items:center;gap:12px;margin-top:6px}
.cp-create{margin-left:auto;display:inline-flex;align-items:center;gap:8px;background:var(--primary);
  color:var(--primary-foreground);border-radius:8px;padding:8px 16px;font-size:13px;font-weight:500}
.cp-create:disabled{opacity:.5}
/* folder picker(Finder 風・owner 依頼 2026-07-08 夜)*/
.fp-ovl{position:fixed;inset:0;z-index:10007;background:rgba(0,0,0,.45);display:flex;align-items:center;justify-content:center}
.fp-box{width:560px;max-width:94vw;height:520px;max-height:calc(100vh - 4rem);border-radius:12px;
  border:1px solid var(--border);background:var(--popover);color:var(--popover-foreground);
  box-shadow:0 30px 90px rgba(0,0,0,.4);display:flex;flex-direction:column;overflow:hidden}
.fp-head{display:flex;align-items:center;gap:8px;padding:12px 16px 8px;font-size:14px;font-weight:600}
.fp-crumb{display:flex;align-items:center;gap:2px;flex-wrap:wrap;padding:0 16px 8px;font-size:12px;
  border-bottom:1px solid var(--border)}
.fp-crumb button{padding:2px 6px;border-radius:5px;color:var(--muted-foreground)}
.fp-crumb button:hover{background:var(--accent);color:var(--foreground)}
.fp-crumb .sep2{color:color-mix(in srgb,var(--muted-foreground) 40%,transparent)}
.fp-list{flex:1;overflow-y:auto;padding:6px 8px}
.fp-sec{padding:8px 10px 4px;font-size:10px;font-weight:600;text-transform:uppercase;letter-spacing:.06em;
  color:color-mix(in srgb,var(--muted-foreground) 70%,transparent)}
.fp-row{display:flex;width:100%;align-items:center;gap:8px;border-radius:6px;padding:6px 10px;text-align:left;
  font-size:13px;cursor:pointer}
.fp-row:hover{background:var(--accent)}
.fp-row .nm4{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fp-row .pth{font-size:11px;color:var(--muted-foreground);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-left:auto;flex-shrink:1}
.fp-row .gitb{font-size:9px;border:1px solid #10b98155;color:#10b981;border-radius:6px;padding:0 5px;flex-shrink:0}
.fp-foot{display:flex;align-items:center;gap:10px;border-top:1px solid var(--border);padding:10px 16px}
.fp-foot .cur{flex:1;min-width:0;font-size:11px;font-family:var(--font-mono);color:var(--muted-foreground);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;direction:rtl;text-align:left}
/* pages 共通 */
.pg-root{flex:1;overflow:auto;padding:20px 28px}
.pg-h{display:flex;align-items:center;gap:10px;margin-bottom:14px}
.pg-h h2{font-size:18px;font-weight:700;letter-spacing:-.01em}
.pg-h .sub{font-size:12px;color:var(--muted-foreground)}
.tk-card{border:1px solid var(--border);border-radius:10px;padding:12px 14px;margin-bottom:10px;cursor:pointer}
.tk-card:hover{background:var(--accent)}
.tk-card .r1{display:flex;align-items:center;gap:8px}
.tk-card .sp1{font-size:13px;font-weight:600;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tk-chip{font-size:10px;border-radius:999px;padding:2px 8px;border:1px solid var(--border);flex-shrink:0}
.tk-chip.working{color:#eab308;border-color:#eab30855}
.tk-chip.completed{color:#10b981;border-color:#10b98155}
.tk-chip.failed,.tk-chip.circuit_broken{color:#ef4444;border-color:#ef444455}
.tk-chip.ready,.tk-chip.pending{color:var(--muted-foreground)}
.tk-card .r2{margin-top:4px;font-size:11px;color:var(--muted-foreground)}
/* activity page */
.ac-root{flex:1;display:flex;min-height:0}
.ac-list{width:480px;min-width:320px;max-width:720px;border-right:1px solid var(--border);display:flex;
  flex-direction:column;overflow:hidden}
.ac-tools{display:flex;gap:6px;align-items:center;padding:8px;border-bottom:1px solid var(--border)}
.ac-tools .ex-q{flex:1}
.ac-gh{position:sticky;top:0;display:flex;align-items:center;gap:8px;border-bottom:1px solid var(--border);
  background:color-mix(in srgb,var(--background) 95%,transparent);backdrop-filter:blur(6px);
  padding:5px 12px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.05em;color:var(--muted-foreground)}
.ac-gh .n2{margin-left:auto;border:1px solid var(--border);background:var(--accent);border-radius:999px;
  font-size:10px;padding:0 7px}
.ac-row{position:relative;display:flex;flex-direction:column;gap:4px;border-bottom:1px solid var(--border);
  padding:10px 12px 12px;cursor:pointer}
.ac-row:hover{background:color-mix(in srgb,var(--accent) 40%,transparent)}
.ac-row.sel3{background:rgba(0,0,0,.08)}
@media (prefers-color-scheme: dark){ .ac-row.sel3{background:rgba(255,255,255,.10)} }
.ac-row.unread::before{content:'';position:absolute;left:0;top:0;bottom:0;width:2px;background:var(--primary)}
.ac-row .r1{display:flex;align-items:center;gap:8px;min-width:0}
.ac-row .tt{flex:1;min-width:0;font-size:12px;line-height:1.4;overflow:hidden;display:-webkit-box;
  -webkit-line-clamp:3;-webkit-box-orient:vertical}
.ac-row.unread .tt{font-weight:600}
.ac-row .r2{padding-left:42px;display:flex;align-items:center;gap:6px;font-size:11px;color:var(--muted-foreground)}
.ac-main{flex:1;min-width:0;display:flex;flex-direction:column}
`);

/* ══ Landing ══ */
A.renderLanding = function(c){
  var hasRepo = Object.keys(A.model()).length > 0;
  /* scope 付き workbench では project は URL で確定 ── Add Project を出さない(owner 2026-07-09) */
  var scoped = !!window.IVY_SCOPE;
  c.innerHTML = '<div class="ld-root"><div class="ld-col">' +
    '<div class="ld-logo">🐋</div>' +
    '<h1 class="ld-h1">ADE</h1>' +
    '<div class="ld-desc">' + (scoped
      ? esc(window.IVY_SCOPE.name) + ' に固定。workspace を選ぶか、worktree を作って worker を配る。'
      : (hasRepo ? 'Select a workspace from the sidebar to begin.' : 'Add a project to get started.')) + '</div>' +
    '<div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center">' +
      (scoped ? '' : '<button type="button" class="ld-btn" data-ld="add">' + adeIcon('folder-plus', 14) + 'Add Project</button>') +
      '<button type="button" class="ld-btn" data-ld="create"' + (hasRepo ? '' : ' disabled title="Add a project first"') + '>' +
        adeIcon('git-branch-plus', 14) + 'Create worktree</button>' +
    '</div>' +
    '<div class="ld-keys">' +
      '<div class="kr"><span>Search everything</span><span class="kbd2">⌘J</span></div>' +
      '<div class="kr"><span>Create worktree + agent</span><span class="kbd2">左上の ＋</span></div>' +
      '<div class="kr"><span>Toggle sidebar</span><span class="kbd2">⌘B</span></div>' +
    '</div>' +
  '</div></div>';
  var addBtn = c.querySelector('[data-ld="add"]');
  if (addBtn) addBtn.onclick = function(){ A.openComposer({addProject: true}); };
  c.querySelector('[data-ld="create"]').onclick = function(){ A.openComposer(scoped ? {root: window.IVY_SCOPE.path} : {}); };
};

/* ══ ⌘J palette ══ */
A.openPalette = function(){
  var old = document.querySelector('.pl-ovl'); if (old){ old.remove(); return; }
  var ovl = el('div', 'pl-ovl');
  ovl.innerHTML = '<div class="pl-box">' +
    '<div class="pl-in">' + adeIcon('search', 16) +
      '<input placeholder="Search worktrees, settings, tabs, and actions..."></div>' +
    '<div class="pl-list"></div>' +
    '<div class="pl-foot"><span><span class="fk">Enter</span> Open</span>' +
      '<span><span class="fk">Esc</span> Close</span><span><span class="fk">↑↓</span> Move</span></div></div>';
  (A.host || document.body).appendChild(ovl);
  var inp = ovl.querySelector('input'), list = ovl.querySelector('.pl-list');
  var items = [], selIdx = 0;
  function collect(q){
    q = (q || '').toLowerCase();
    var out = [];
    var projects = A.model();
    /* Worktrees */
    var ws = [];
    for (var root in projects){
      for (var wkey in projects[root].worktrees){
        var w = projects[root].worktrees[wkey];
        if (!q || w.name.toLowerCase().indexOf(q) >= 0 || (w.branch || '').toLowerCase().indexOf(q) >= 0)
          ws.push({sec: q ? 'Worktrees' : 'Recent Worktrees', t1: w.name, t2: w.branch, bdg: projects[root].name,
                   st: A.worktreeStatus(w), go: (function(k){ return function(){ A.select(k); }; })(wkey)});
      }
    }
    out = out.concat(ws);
    /* Actions */
    var acts = [
      {t1: 'New Terminal Tab', t2: 'Open a terminal tab in the active workspace.', icon: 'square-terminal',
       go: function(){ if (A.sel) A.newShellTab(); }},
      {t1: 'New Browser Tab', t2: 'Open a browser tab in the active workspace.', icon: 'globe',
       go: function(){ if (A.sel) A.openTab({type: 'browser', url: 'http://localhost:3000', title: 'Browser'}); }},
      {t1: 'Create Worktree', t2: 'Start a new worktree.', icon: 'folder-plus', go: function(){ A.openComposer({}); }},
      {t1: 'Tasks', t2: 'Open the orchestration task board.', icon: 'list-checks', go: function(){ A.setView('tasks'); }},
      {t1: 'Automations', t2: 'Scheduled runs.', icon: 'calendar-clock', go: function(){ A.setView('automations'); }},
      {t1: 'Agents', t2: 'Agent activity feed.', icon: 'bell', go: function(){ A.setView('activity'); }},
    ];
    acts.forEach(function(a){
      if (!q || a.t1.toLowerCase().indexOf(q) >= 0) out.push({sec: 'Actions & Settings', t1: a.t1, t2: a.t2, icon: a.icon, bdg: 'Action', go: a.go});
    });
    /* Open tabs */
    if (A.sel){
      var lay = A.layout();
      for (var gid in lay.groups){
        lay.groups[gid].tabs.forEach(function(t){
          if (!q || (t.title || '').toLowerCase().indexOf(q) >= 0)
            out.push({sec: 'Open Tabs', t1: t.title || t.type, t2: t.type, icon: 'square-terminal', bdg: 'Tab',
                      go: function(){ A.openTab(t); }});
        });
      }
    }
    return out;
  }
  function draw(){
    items = collect(inp.value);
    selIdx = Math.min(selIdx, Math.max(0, items.length - 1));
    var h = '', lastSec = null;
    items.forEach(function(it, i){
      if (it.sec !== lastSec){ h += '<div class="pl-sec">' + esc(it.sec) + '</div>'; lastSec = it.sec; }
      h += '<button type="button" class="pl-item' + (i === selIdx ? ' sel2' : '') + '" data-i="' + i + '">' +
        (it.st ? A.dotHtml(it.st, false, '') : adeIcon(it.icon || 'folder-tree', 14)) +
        '<span style="min-width:0"><span class="t1">' + esc(it.t1) + '</span>' +
        (it.t2 ? ' <span class="t2">· ' + esc(it.t2) + '</span>' : '') + '</span>' +
        (it.bdg ? '<span class="bdg">' + esc(it.bdg) + '</span>' : '') + '</button>';
    });
    if (!items.length) h = '<div class="o-empty" style="padding:40px 20px"><div style="font-weight:600;font-size:13px">No results match your search</div>' +
      '<div style="font-size:11px">Try a worktree, project, action, or tab title.</div></div>';
    list.innerHTML = h;
    list.querySelectorAll('.pl-item').forEach(function(b){
      b.onclick = function(){ pick(parseInt(b.dataset.i, 10)); };
    });
    var sel = list.querySelector('.sel2'); if (sel) sel.scrollIntoView({block: 'nearest'});
  }
  function pick(i){
    var it = items[i]; if (!it) return;
    ovl.remove(); it.go();
  }
  inp.addEventListener('input', function(){ selIdx = 0; draw(); });
  inp.addEventListener('keydown', function(ev){
    if (ev.key === 'ArrowDown'){ ev.preventDefault(); selIdx = (selIdx + 1) % items.length; draw(); }
    else if (ev.key === 'ArrowUp'){ ev.preventDefault(); selIdx = (selIdx + items.length - 1) % items.length; draw(); }
    else if (ev.key === 'Enter'){ ev.preventDefault(); pick(selIdx); }
    else if (ev.key === 'Escape'){ ovl.remove(); }
  });
  ovl.addEventListener('mousedown', function(ev){ if (ev.target === ovl) ovl.remove(); });
  draw(); inp.focus();
};

/* ══ folder picker(Finder 風)── /api/ls で HOME 配下を辿り、/api/repos の既知 git repo は一発選択 ══ */
A.pickFolder = function(cb, startPath){
  var old = document.querySelector('.fp-ovl'); if (old) old.remove();
  var ovl = el('div', 'fp-ovl');
  ovl.innerHTML = '<div class="fp-box">' +
    '<div class="fp-head">' + adeIcon('folder-open', 16) + '<span>Choose a folder</span>' +
      '<span style="flex:1"></span><button type="button" class="sc-ib fp-x">' + adeIcon('x', 14) + '</button></div>' +
    '<div class="fp-crumb"></div>' +
    '<div class="fp-list"></div>' +
    '<div class="fp-foot"><span class="cur"></span>' +
      '<button type="button" class="ld-btn fp-cancel">Cancel</button>' +
      '<button type="button" class="cp-create fp-ok" style="margin-left:0">この folder を選ぶ</button></div></div>';
  (A.host || document.body).appendChild(ovl);
  var cur = startPath || '/Users';
  try { cur = localStorage.getItem('ade-fp-last') || cur; } catch(e){}
  var crumb = ovl.querySelector('.fp-crumb'), list = ovl.querySelector('.fp-list'), curEl = ovl.querySelector('.cur');
  var repos = null;
  function close(){ ovl.remove(); }
  function pick(p){
    try { localStorage.setItem('ade-fp-last', p); } catch(e){}
    close(); cb(p);
  }
  ovl.querySelector('.fp-x').onclick = close;
  ovl.querySelector('.fp-cancel').onclick = close;
  ovl.querySelector('.fp-ok').onclick = function(){ pick(cur); };
  ovl.addEventListener('mousedown', function(ev){ if (ev.target === ovl) close(); });
  function draw(){
    curEl.textContent = cur;
    /* パンくず(/Users から) */
    var segs = cur.split('/').filter(Boolean);
    var h = '';
    var acc = '';
    segs.forEach(function(s, i){
      acc += '/' + s;
      h += (i ? '<span class="sep2">/</span>' : '') +
        '<button type="button" data-p="' + esc(acc) + '">' + esc(s) + '</button>';
    });
    crumb.innerHTML = h;
    crumb.querySelectorAll('button').forEach(function(b){
      b.onclick = function(){ cur = b.dataset.p; draw(); };
    });
    list.innerHTML = '<div class="o-empty">…</div>';
    fetch('/api/ls?path=' + encodeURIComponent(cur)).then(function(r){ return r.json(); }).then(function(j){
      list.innerHTML = '';
      /* 既知の git repo(最上部・一発選択)── 初回だけ取得 */
      var addRepos = function(){
        if (!repos || !repos.length) return;
        list.insertBefore(el('div', 'fp-sec', 'Git repos(検出済み・クリックで選択)'), list.firstChild);
        var frag = document.createDocumentFragment();
        var shown = repos.slice(0, 8);   // 多すぎると Browse が埋まる ── 残りは辿って選ぶ
        shown.forEach(function(rp){
          var row = el('button', 'fp-row');
          row.type = 'button';
          row.innerHTML = adeIcon('git-branch', 13) + '<span class="nm4">' + esc(rp.name) + '</span>' +
            '<span class="pth">' + esc(rp.path) + '</span><span class="gitb">git</span>';
          row.onclick = function(){ pick(rp.path); };
          frag.appendChild(row);
        });
        var sec = list.querySelector('.fp-sec');
        list.insertBefore(frag, sec.nextSibling);
        list.insertBefore(el('div', 'fp-sec', 'Browse'), list.children[shown.length + 1] || null);
      };
      var ents = (j.entries || []).filter(function(e2){ return e2.dir && e2.name[0] !== '.'; });
      if (!ents.length) list.appendChild(el('div', 'o-empty', 'サブフォルダなし ── 下の「この folder を選ぶ」で確定'));
      ents.forEach(function(e2){
        var row = el('button', 'fp-row');
        row.type = 'button';
        row.innerHTML = adeIcon('folder', 13) + '<span class="nm4">' + esc(e2.name) + '</span>' +
          adeIcon('chevron-right', 12);
        row.onclick = function(){ cur = cur.replace(/\/$/, '') + '/' + e2.name; draw(); };
        list.appendChild(row);
      });
      if (repos === null){
        fetch('/api/repos').then(function(r){ return r.json(); }).then(function(jr){
          repos = (jr.repos || []).map(function(rp){ return {name: rp.name, path: rp.path}; });
          addRepos();
        }).catch(function(){ repos = []; });
      } else addRepos();
    }).catch(function(){ list.innerHTML = '<div class="o-empty">読めない</div>'; });
  }
  draw();
};

/* ══ New workspace composer ══ */
A.openComposer = function(opt){
  opt = opt || {};
  var old = document.querySelector('.cp-ovl'); if (old) old.remove();
  var roots = Object.keys(A.model());
  var ovl = el('div', 'cp-ovl');
  ovl.innerHTML = '<div class="cp-box">' +
    '<h3>' + (opt.worktreePath ? 'Add agent to workspace' : 'Create worktree') + '</h3>' +
    (opt.worktreePath ? '' :
      '<div class="cp-f"><label>Project</label>' +
      '<select>' + roots.map(function(r2){ return '<option value="' + esc(r2) + '"' + (r2 === opt.root ? ' selected' : '') + '>' + esc(r2) + '</option>'; }).join('') +
        '<option value="__new">（別のパスを入力…）</option></select>' +
      '<div class="newpathrow" style="display:' + (roots.length && !opt.addProject ? 'none' : 'flex') + ';gap:6px">' +
        '<input class="newpath" placeholder="/Users/…/repo（git repo の絶対パス）" style="flex:1">' +
        '<button type="button" class="ld-btn browse" title="Finder 風に選ぶ" style="padding:8px 10px">' + adeIcon('folder-open', 14) + '</button>' +
      '</div>' +
      '</div>' +
      '<div class="cp-f"><label>Name <span class="opt">[Optional]</span></label>' +
      '<input class="nm" placeholder="Type a workspace name"></div>') +
    '<div class="cp-f"><label>最初の指示 <span class="opt">[Optional・空なら素の agent]</span></label>' +
    '<textarea class="pr" placeholder="Write a note — agent への最初のプロンプト"></textarea></div>' +
    '<div class="cp-f"><label>Agent</label>' +
    '<select class="pm"><option value="bypassPermissions">claude — bypassPermissions（yolo）</option>' +
    '<option value="acceptEdits">claude — acceptEdits</option>' +
    '<option value="default">claude — default（許可を訊く）</option>' +
    '<option value="shell">シェルだけ（agent なし）</option></select></div>' +
    '<div class="cp-foot">' +
      '<button type="button" class="ld-btn cancel">Cancel</button>' +
      '<button type="button" class="cp-create">' + (opt.worktreePath ? 'Add agent' : 'Create worktree') +
        '<span class="kbd2" style="background:none;border-color:rgba(255,255,255,.3)">⌘↵</span></button>' +
    '</div></div>';
  (A.host || document.body).appendChild(ovl);
  var sel = ovl.querySelector('select:not(.pm)');
  var newpath = ovl.querySelector('.newpath');
  var newpathrow = ovl.querySelector('.newpathrow');
  if (sel) sel.onchange = function(){ if (newpathrow) newpathrow.style.display = sel.value === '__new' ? 'flex' : 'none'; };
  if (opt.addProject && sel){ sel.value = '__new'; if (newpathrow) newpathrow.style.display = 'flex'; }
  var browse = ovl.querySelector('.browse');
  if (browse) browse.onclick = function(){
    A.pickFolder(function(p){ if (newpath) newpath.value = p; }, newpath && newpath.value.trim() ? newpath.value.trim() : null);
  };
  function create(){
    var btn = ovl.querySelector('.cp-create');
    btn.disabled = true;
    btn.innerHTML = adeIcon('loader-circle', 14, 'o-spin') + ' Creating…';
    var repoRoot = opt.worktreePath ? null : (sel && sel.value !== '__new' ? sel.value : (newpath ? newpath.value.trim() : ''));
    if (opt.worktreePath){
      var projects = A.model();
      for (var r2 in projects){ if (projects[r2].worktrees[opt.worktreePath]) repoRoot = r2; }
    }
    if (!repoRoot){ A.toast('Project のパスが要る'); btn.disabled = false; btn.textContent = 'Create worktree'; return; }
    /* Add Project モード: worker を立てなくても repo を登録できる(orca の Add Repo) */
    if (opt.addProject && !ovl.querySelector('.pr').value.trim()){
      A.apiPost('project', {op: 'add', path: repoRoot}).then(function(j){
        if (j.error){ A.toast(j.error); btn.disabled = false; btn.textContent = 'Create worktree'; return; }
        A.projects = j.projects || []; A._sig = '';
        ovl.remove(); A.toast('project registered'); A.renderAll();
      });
      return;
    }
    var body = {
      repoRoot: repoRoot,
      prompt: ovl.querySelector('.pr').value.trim(),
      permissionMode: ovl.querySelector('.pm').value,
    };
    if (ovl.querySelector('.pm').value === 'shell'){ body.workerCmd = 'exec $SHELL -l'; delete body.permissionMode; }
    var nm = ovl.querySelector('.nm');
    if (nm && nm.value.trim()) body.title = nm.value.trim();
    if (opt.worktreePath) body.worktreePath = opt.worktreePath;
    A.apiPost('spawn', body).then(function(j){
      if (j.error){ A.toast(j.error); btn.disabled = false; btn.textContent = 'Create worktree'; return; }
      ovl.remove();
      A.toast('agent ' + j.handle + ' started');
      setTimeout(function(){
        var s = A.state || {};
        var t = (s.terminals || []).filter(function(x){ return x.handle === j.handle; })[0];
        if (t){ var wk = t.worktreePath || t.repoRoot; A.select(wk); A.openTab({type: 'chat', handle: j.handle, title: t.title || j.handle, wkey: wk}); }
      }, 800);
    });
  }
  ovl.querySelector('.cancel').onclick = function(){ ovl.remove(); };
  ovl.querySelector('.cp-create').onclick = create;
  ovl.addEventListener('keydown', function(ev){
    if ((ev.metaKey || ev.ctrlKey) && ev.key === 'Enter') create();
    if (ev.key === 'Escape') ovl.remove();
  });
  ovl.addEventListener('mousedown', function(ev){ if (ev.target === ovl) ovl.remove(); });
  var first = ovl.querySelector('input, textarea'); if (first) first.focus();
};

/* ══ ページ描画の振り分け ══ */
A.renderPage = function(c){
  if (A.view === 'tasks') return renderTasks(c);
  if (A.view === 'automations') return renderAutomations(c);
  if (A.view === 'activity') return renderActivity(c);
  if (A.view === 'settings') return renderSettings(c);
  c.innerHTML = '<div class="o-empty">?</div>';
};

/* ── Tasks(orca orchestration: run + task DAG)── */
function renderTasks(c){
  var s = A.state || {};
  var tasks = s.tasks || [], runs = s.runs || [], gates = s.gates || [];
  var h = '<div class="pg-root"><div class="pg-h"><h2>Tasks</h2>' +
    '<span class="sub">orchestration 台帳（run が worker を配って DAG を進める）</span>' +
    '<span style="flex:1"></span>' +
    '<button type="button" class="ld-btn" data-t="newtask">' + adeIcon('plus', 13) + 'New task</button>' +
    '<button type="button" class="ld-btn" data-t="newrun">' + adeIcon('play', 13) + 'Start run</button></div>';
  if (gates.length){
    h += '<div style="margin-bottom:14px">';
    gates.forEach(function(g){
      h += '<div class="tk-card" style="border-color:#f59e0b55"><div class="r1">' + adeIcon('shield-question', 14) +
        '<span class="sp1">' + esc(g.question || g.subject || 'gate') + '</span>' +
        '<button type="button" class="ld-btn" data-gate="' + esc(g.id) + '">答える</button></div></div>';
    });
    h += '</div>';
  }
  if (!tasks.length && !runs.length) h += '<div class="o-empty">' + adeIcon('list-checks', 24) +
    '<div>タスクなし。New task で DAG に積み、Start run で worker を配ります。</div></div>';
  runs.slice().reverse().forEach(function(r2){
    h += '<div class="tk-card" data-run="' + esc(r2.runId || '') + '"><div class="r1">' + adeIcon('play', 13) +
      '<span class="sp1">run ' + esc(r2.runId || '') + ' — ' + esc(r2.spec || '') + '</span>' +
      '<span class="tk-chip ' + esc(r2.status || '') + '">' + esc(r2.status || '') + '</span>' +
      (r2.status === 'running' ? '<button type="button" class="ld-btn" data-stop="' + esc(r2.runId) + '">■ stop</button>' : '') +
      '</div><div class="r2">' + esc((r2.logs || []).slice(-1)[0] || '') + '</div></div>';
  });
  tasks.forEach(function(t){
    h += '<div class="tk-card" data-task="' + esc(t.id) + '"><div class="r1">' + adeIcon('list-checks', 13) +
      '<span class="sp1">' + esc(t.title || t.spec || t.id) + '</span>' +
      (t.assignee ? '<span class="tk-chip">' + esc(t.assignee) + '</span>' : '') +
      '<span class="tk-chip ' + esc(t.status) + '">' + esc(taskStatusJa(t.status)) + '</span></div>' +
      '<div class="r2">' + esc(t.id) + (t.deps && t.deps.length ? ' ← 依存: ' + t.deps.join(', ') : '') + '</div></div>';
  });
  h += '</div>';
  c.innerHTML = h;
  c.querySelector('[data-t="newtask"]').onclick = function(){
    var spec = prompt('task spec（worker への指示・1タスク分）'); if (!spec) return;
    A.apiPost('task', {spec: spec}).then(function(){ A.renderAll(); });
  };
  c.querySelector('[data-t="newrun"]').onclick = function(){
    var roots = Object.keys(A.model());
    var repoRoot = A.sel || roots[0];
    if (!repoRoot){ A.toast('先に Project を足してください'); return; }
    var spec = prompt('run spec（この run の目的・coordinator が ready task を worker に配る）\nrepo: ' + repoRoot);
    if (!spec) return;
    A.apiPost('run', {spec: spec, repoRoot: repoRoot, permissionMode: 'bypassPermissions'}).then(function(j){
      A.toast(j.error || ('run ' + j.runId + ' started')); A.renderAll();
    });
  };
  c.querySelectorAll('[data-stop]').forEach(function(b){
    b.onclick = function(e2){ e2.stopPropagation();
      A.apiPost('run/stop', {runId: b.dataset.stop}).then(function(){ A.renderAll(); }); };
  });
  c.querySelectorAll('[data-gate]').forEach(function(b){
    b.onclick = function(){
      var ans = prompt('gate への回答'); if (!ans) return;
      A.apiPost('gate/resolve', {gateId: b.dataset.gate, resolution: ans}).then(function(){ A.renderAll(); });
    };
  });
  function taskStatusJa(st){
    return ({pending: '依存待ち', ready: '準備完了', dispatched: '作業中', completed: '完了',
             failed: '失敗', circuit_broken: '3連続失敗で停止'})[st] || st;
  }
}

/* ── Automations ── */
function renderAutomations(c){
  var autos = (A.state || {}).automations || [];
  var h = '<div class="pg-root"><div class="pg-h"><h2>Automations</h2>' +
    '<span class="sub">時刻で task+run を自動発火（60秒おきに判定）</span>' +
    '<span style="flex:1"></span>' +
    '<button type="button" class="ld-btn" data-a="new">' + adeIcon('plus', 13) + 'New automation</button></div>';
  if (!autos.length) h += '<div class="o-empty">' + adeIcon('calendar-clock', 24) + '<div>まだ無い</div></div>';
  autos.forEach(function(a){
    h += '<div class="tk-card"><div class="r1">' + adeIcon('calendar-clock', 13) +
      '<span class="sp1">' + esc(a.name || a.id) + '</span>' +
      '<span class="tk-chip">' + esc(a.schedule || '') + '</span>' +
      '<button type="button" class="sc-ib" data-del="' + esc(a.id) + '" title="削除">' + adeIcon('trash-2', 13) + '</button></div>' +
      '<div class="r2">' + esc(a.spec || '') + '</div></div>';
  });
  h += '</div>';
  c.innerHTML = h;
  c.querySelector('[data-a="new"]').onclick = function(){
    var name = prompt('automation 名'); if (!name) return;
    var schedule = prompt('時刻（HH:MM・毎日）', '09:00'); if (!schedule) return;
    var spec = prompt('spec（発火時に task 化して run する指示）'); if (!spec) return;
    var repoRoot = A.sel || Object.keys(A.model())[0] || '';
    A.apiPost('automation', {op: 'upsert', name: name, schedule: schedule, spec: spec, repoRoot: repoRoot})
      .then(function(){ A.renderAll(); });
  };
  c.querySelectorAll('[data-del]').forEach(function(b){
    b.onclick = function(){
      if (confirm('削除しますか?')) A.apiPost('automation', {op: 'delete', id: b.dataset.del}).then(function(){ A.renderAll(); });
    };
  });
}

/* ── Activity(agents フィード)── */
var acSel = null, acFilter = '';
function renderActivity(c){
  var projects = A.model();
  var rows = [];
  for (var root in projects){
    for (var wkey in projects[root].worktrees){
      var w = projects[root].worktrees[wkey];
      w.agents.forEach(function(a){
        rows.push({handle: a.handle, wkey: wkey, repo: projects[root].name, wname: w.name,
                   state: a.state, at: a.at, title: a.title || a.handle, unread: !!A.unread[a.handle]});
      });
    }
  }
  if (acFilter) rows = rows.filter(function(r2){
    return (r2.title + r2.repo + r2.wname).toLowerCase().indexOf(acFilter.toLowerCase()) >= 0; });
  var order = ['permission', 'working', 'blocked', 'waiting', 'done', 'idle'];
  var groups = {};
  rows.forEach(function(r2){ (groups[r2.state] = groups[r2.state] || []).push(r2); });
  var h = '<div class="ac-root"><div class="ac-list">' +
    '<div class="ac-tools"><div class="ex-q">' + adeIcon('search', 13) +
      '<input placeholder="Filter..." value="' + esc(acFilter) + '"></div>' +
    '<button type="button" class="sc-ib" data-ac="readall" title="Mark all read">' + adeIcon('bell-off', 13) + '</button></div>' +
    '<div style="flex:1;overflow:auto">';
  order.forEach(function(st){
    var g = groups[st]; if (!g || !g.length) return;
    h += '<div class="ac-gh">' + A.dotHtml(st, true, '') + '<span>' + esc(A.stateLabel(st)) + '</span><span class="n2">' + g.length + '</span></div>';
    g.sort(function(a, b){ return (b.at || 0) - (a.at || 0); }).forEach(function(r2){
      h += '<div class="ac-row' + (r2.unread ? ' unread' : '') + (acSel === r2.handle ? ' sel3' : '') + '" data-h="' + esc(r2.handle) + '" data-w="' + esc(r2.wkey) + '">' +
        '<div class="r1">' + A.dotHtml(r2.state, false, A.stateLabel(r2.state)) +
          adeIcon('square-terminal', 14) + '<span class="tt">' + esc(r2.title) + '</span>' +
          '<span style="font-size:11px;color:var(--muted-foreground);flex-shrink:0">' + (r2.at ? esc(A.age(r2.at)) : '') + '</span></div>' +
        '<div class="r2"><span style="font-weight:600;text-transform:lowercase;font-size:10px">' + esc(r2.repo) + '</span>' +
          '<span>' + esc(r2.wname) + '</span>' +
          '<button type="button" class="sc-ib" data-jump="' + esc(r2.wkey) + '" title="Jump to workspace">' + adeIcon('external-link', 12) + '</button></div></div>';
    });
  });
  if (!rows.length) h += '<div class="o-empty">' + adeIcon('message-square-text', 26) + '<div>No activity yet.</div></div>';
  h += '</div></div><div class="ac-main" id="acMain"></div></div>';
  c.innerHTML = h;
  var inp = c.querySelector('.ac-tools input');
  inp.addEventListener('input', function(){ acFilter = inp.value; renderActivity(c); c.querySelector('.ac-tools input').focus(); });
  c.querySelector('[data-ac="readall"]').onclick = function(){ A.unread = {}; A.renderAll(); };
  c.querySelectorAll('.ac-row').forEach(function(r2){
    r2.onclick = function(e2){
      if (e2.target.closest('[data-jump]')) return;
      acSel = r2.dataset.h; delete A.unread[acSel];
      renderActivity(c);
    };
  });
  c.querySelectorAll('[data-jump]').forEach(function(b){
    b.onclick = function(){
      if (A.view !== 'terminal') A.setView('terminal');
      A.openTab({type: 'chat', handle: b.closest('.ac-row').dataset.h, title: b.closest('.ac-row').dataset.h, wkey: b.dataset.jump});
    };
  });
  var main = c.querySelector('#acMain');
  if (!acSel){
    main.innerHTML = '<div class="o-empty">' + adeIcon('square-terminal', 26) + '<div>Select an agent to view its activity</div></div>';
  } else {
    main.innerHTML = '<div style="flex:1;display:flex;flex-direction:column;overflow:hidden" class="ac-chat"></div>';
    /* chat pane を間借り(20-tabs の transcript 描画と同じ形の簡易版) */
    var box = main.querySelector('.ac-chat');
    box.innerHTML = '<div class="nc-list"><div class="nc-inner"><div class="o-empty">読み込み中…</div></div></div>';
    fetch('/api/ade/transcript?handle=' + encodeURIComponent(acSel)).then(function(r){ return r.json(); }).then(function(j){
      var inner = box.querySelector('.nc-inner');
      var h2 = '';
      (j.events || []).forEach(function(ev){
        if (ev.kind === 'user') h2 += '<div class="nc-u">' + esc(ev.text || '') + '</div>';
        else if (ev.kind === 'assistant') h2 += '<div class="nc-a">' + esc(ev.text || '') + '</div>';
        else if (ev.kind === 'tool') h2 += '<div class="nc-tool">' + adeIcon('wrench', 11) + '<code>' + esc(ev.name || '') + '</code><span>' + esc(ev.detail || '') + '</span></div>';
      });
      inner.innerHTML = h2 || '<div class="o-empty">No activity yet.</div>';
      var list = box.querySelector('.nc-list'); list.scrollTop = list.scrollHeight;
    });
  }
}

/* ── Settings(最小)── */
function renderSettings(c){
  var s = A.state || {};
  c.innerHTML = '<div class="pg-root"><div class="pg-h"><h2>Settings</h2></div>' +
    '<div class="tk-card"><div class="r1"><span class="sp1">ADE daemon</span>' +
      '<span class="tk-chip completed">:8123</span></div>' +
    '<div class="r2">台帳 ~/.ivy-ade/ade.sqlite3 ・ worktrees ~/ivy-worktrees/ ・ agents は tmux(ivy-ade-*)で常駐</div></div>' +
    '<div class="tk-card"><div class="r1"><span class="sp1">既定 permission mode</span>' +
      '<span class="tk-chip">bypassPermissions</span></div>' +
    '<div class="r2">spawn/run の composer で都度選べます。escalation は gate を立てて続行が既定。</div></div>' +
    '<div class="tk-card"><div class="r1"><span class="sp1">端末</span></div>' +
    '<div class="r2">ttyd + tmux(host-owned)。タブを閉じてもプロセスは生きる。真実は tmux session。</div></div></div>';
}

/* ── statusbar ── */
A.renderStatusbar = function(){
  var s = A.state || {};
  var agents = s.agents || [];
  var n = {working: 0, permission: 0, waiting: 0};
  agents.forEach(function(a){ if (n[a.state] != null) n[a.state]++; });
  var runs = (s.runs || []).filter(function(r2){ return r2.status === 'running'; });
  A.els.statusbar.innerHTML =
    '<span class="seg" title="ADE daemon">' + adeIcon('activity', 12) + (s.error ? 'daemon ✗' : 'daemon ✓') + '</span>' +
    '<span class="seg" title="Working">' + A.dotHtml('working', true, '') + n.working + '</span>' +
    '<span class="seg" title="Needs attention">' + A.dotHtml('permission', true, '') + n.permission + '</span>' +
    '<span class="seg" title="Waiting">' + A.dotHtml('waiting', true, '') + n.waiting + '</span>' +
    (runs.length ? '<span class="seg">' + adeIcon('play', 11) + runs.length + ' run</span>' : '') +
    '<span class="sp"></span>' +
    /* orca の Ports(Plug アイコン): agent の dev server 数。クリックで右バー Ports タブ */
    '<button type="button" class="seg" data-sb="ports" title="Listening ports (agent dev servers)">' +
      adeIcon('plug', 13) + (A.ports || []).length + '</button>' +
    '<button type="button" class="seg" data-sb="refresh" title="Refresh">' + adeIcon('refresh-cw', 11) + '</button>' +
    '<button type="button" class="seg" data-sb="float" title="Show Floating Terminal">' + adeIcon('panels-top-left', 13) + '</button>';
  A.els.statusbar.querySelector('[data-sb="ports"]').onclick = function(){
    A.rightTab = 'ports'; A.rightOpen = true;
    if (A.view !== 'terminal') A.setView('terminal'); else A.renderAll();
    A.refreshPorts();
  };
  A.els.statusbar.querySelector('[data-sb="refresh"]').onclick = function(){ A.renderAll(); };
  A.els.statusbar.querySelector('[data-sb="float"]').onclick = toggleFloat;
};
/* floating terminal(orca FloatingTerminalPanel の簡約)*/
function toggleFloat(){
  var old = document.getElementById('adeFloat');
  if (old){ old.remove(); return; }
  var f = el('div');
  f.id = 'adeFloat';
  var W = 560, H = 360;
  f.style.cssText = 'position:fixed;left:0;top:0;width:' + W + 'px;height:' + H + 'px;z-index:10008;' +
    'background:var(--card);border:1px solid var(--border);border-radius:12px;box-shadow:0 24px 80px rgba(0,0,0,.4);' +
    'display:flex;flex-direction:column;overflow:hidden';
  f.innerHTML = '<div class="pt-bar" style="cursor:move"><span class="t">Floating Terminal</span>' +
    '<span class="acts" style="opacity:1"><button type="button" class="pt-ib" data-f="x">' + adeIcon('x', 13) + '</button></span></div>' +
    '<div style="flex:1;display:flex"></div>';
  (A.host || document.body).appendChild(f);
  f.querySelector('[data-f="x"]').onclick = function(){ f.remove(); };
  installFloatDrag(f, f.querySelector('.pt-bar'), W, H);
  fetch('/api/term?name=ade-float' + (A.sel ? '&cwd=' + encodeURIComponent(A.sel) : '')).then(function(r){ return r.json(); }).then(function(j){
    if (j.url){ var fr = document.createElement('iframe'); fr.src = j.url; fr.style.cssText = 'flex:1;border:0'; f.lastElementChild.appendChild(fr); }
  });
}
/* floating terminal を .pt-bar 掴みで移動(installXDrag と同じ mousedown→move→up・localStorage 流儀）。
   位置は left/top で持ち、画面外に出ないよう viewport に clamp。復元時も現在の窓に対して再 clamp。*/
function clampFloat(left, top, w, h){
  var maxL = Math.max(0, window.innerWidth - w), maxT = Math.max(0, window.innerHeight - h);
  return { left: Math.max(0, Math.min(maxL, left)), top: Math.max(0, Math.min(maxT, top)) };
}
function installFloatDrag(f, bar, w, h){
  var pos = null;
  try { var saved = JSON.parse(localStorage.getItem('ade-float-pos') || 'null'); if (saved && typeof saved.left === 'number') pos = saved; } catch(e){}
  if (!pos) pos = { left: window.innerWidth - w - 24, top: window.innerHeight - h - 40 };  /* 既定=旧 right:24/bottom:40 相当 */
  pos = clampFloat(pos.left, pos.top, w, h);
  f.style.left = pos.left + 'px'; f.style.top = pos.top + 'px';
  bar.addEventListener('mousedown', function(ev){
    if (ev.target.closest('.pt-ib')) return;  /* × ボタン等の上では掴まない */
    ev.preventDefault();
    document.body.classList.add('ade-tab-drag');   /* iframe が mousemove を飲むのを止める(タブ DnD と同じ手) */
    var startX = ev.clientX, startY = ev.clientY, startL = pos.left, startT = pos.top;
    function mv(e2){
      pos = clampFloat(startL + (e2.clientX - startX), startT + (e2.clientY - startY), w, h);
      f.style.left = pos.left + 'px'; f.style.top = pos.top + 'px';
    }
    function up(){
      document.removeEventListener('mousemove', mv); document.removeEventListener('mouseup', up);
      document.body.classList.remove('ade-tab-drag');
      try { localStorage.setItem('ade-float-pos', JSON.stringify(pos)); } catch(e){}
    }
    document.addEventListener('mousemove', mv); document.addEventListener('mouseup', up);
  });
}

/* ── task detail(20-tabs の task pane から)── */
A.renderTaskDetail = function(rootEl, taskId){
  var t = ((A.state || {}).tasks || []).filter(function(x){ return x.id === taskId; })[0];
  if (!t){ rootEl.innerHTML = '<div class="o-empty">task が見つからない</div>'; return; }
  rootEl.innerHTML = '<h3 style="font-size:15px;margin-bottom:8px">' + esc(t.title || t.id) + '</h3>' +
    '<div class="tk-chip ' + esc(t.status) + '" style="display:inline-block;margin-bottom:12px">' + esc(t.status) + '</div>' +
    '<pre style="font-family:var(--font-mono);font-size:12px;white-space:pre-wrap;background:var(--muted);' +
      'border-radius:8px;padding:12px">' + esc(t.spec || '') + '</pre>';
};
})();
