/* ADE 右サイドバー ── orca right-sidebar の写し(Explorer / Source Control / activity bar)。
   Explorer: Names(ファイル名)/Contents(全文)トグル・ツリー行 16px/段・git 状態色。
   Source Control: Staged/Changes/Untracked セクション・ファイル単位 stage/unstage/discard・
   commit textarea + split ボタン。diff ビュー(A.renderDiffView)はここが canonical(20-tabs も使う)。 */
(function(){
'use strict';
var A = window.ADE;
var esc = A.esc, el = A.el;

(window.adeCssParts = window.adeCssParts || []).push(`
#oRightbar{width:280px;min-width:220px;display:flex;flex-direction:row;overflow:hidden;flex-shrink:0;
  background:var(--sidebar);color:var(--sidebar-foreground);border-left:1px solid var(--sidebar-border)}
.rb-panel{flex:1;min-width:0;display:flex;flex-direction:column;overflow:hidden}
.rb-head{display:flex;align-items:center;justify-content:space-between;height:36px;min-height:36px;
  padding:0 12px;border-bottom:1px solid var(--border)}
.rb-head .t{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.05em}
.rb-abar{display:flex;flex-direction:column;align-items:center;width:40px;min-width:40px;
  background:var(--sidebar);border-left:1px solid var(--border)}
.rb-ab{position:relative;width:40px;height:40px;display:inline-flex;align-items:center;justify-content:center;
  color:color-mix(in srgb,var(--muted-foreground) 60%,transparent)}
.rb-ab:hover{color:var(--muted-foreground)}
.rb-ab.on{color:var(--foreground)}
.rb-ab.on::after{content:'';position:absolute;right:0;top:25%;bottom:25%;width:2px;background:var(--foreground)}
.ex-toolbar{display:flex;height:32px;min-height:32px;align-items:center;gap:8px;border-bottom:1px solid var(--border);padding:0 8px}
.ex-toolbar .nm{min-width:0;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px;font-weight:500}
.ex-strip{border-bottom:1px solid var(--border);padding:6px 8px;display:flex;flex-direction:column;gap:4px}
.ex-switch{display:flex;height:28px;width:100%;align-items:center;gap:2px;border-radius:6px;
  background:color-mix(in srgb,var(--input) 40%,transparent);padding:2px}
.ex-switch button{flex:1;height:100%;border-radius:5px;font-size:11px;color:var(--muted-foreground)}
.ex-switch button.on{background:var(--background);font-weight:500;color:var(--foreground);box-shadow:0 1px 2px rgba(0,0,0,.06)}
.ex-q{display:flex;height:28px;align-items:center;gap:4px;border-radius:4px;border:1px solid var(--border);
  background:color-mix(in srgb,var(--input) 50%,transparent);padding:0 6px}
.ex-q:focus-within{border-color:var(--ring)}
.ex-q input{flex:1;min-width:0;background:none;border:0;outline:0;font-size:12px;padding:2px 0}
.ex-q input::placeholder{color:color-mix(in srgb,var(--muted-foreground) 50%,transparent)}
.ex-tree{flex:1;overflow:auto;padding:8px 0}
.ex-row{display:flex;width:100%;align-items:center;gap:4px;border-radius:4px;padding:4px 8px;text-align:left;
  font-size:12px;cursor:pointer;color:var(--foreground)}
.ex-row:hover{background:var(--accent)}
.ex-row .nm2{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ex-row .st{margin-left:auto;margin-right:8px;font-size:10px;font-weight:600;letter-spacing:.03em}
.sr-sum{padding:4px 8px;font-size:10px;color:var(--muted-foreground);border-bottom:1px solid var(--border)}
.sr-file{display:flex;width:100%;align-items:center;gap:4px;padding:2px 8px;font-size:12px;text-align:left;cursor:pointer}
.sr-file:hover{background:var(--accent)}
.sr-file .cnt{margin-left:auto;font-size:10px;background:color-mix(in srgb,var(--muted) 80%,transparent);border-radius:999px;padding:0 6px}
.sr-match{display:flex;width:100%;gap:6px;min-height:18px;padding:1px 8px 1px 28px;font-size:11px;text-align:left;
  cursor:pointer;font-family:var(--font-mono);white-space:pre;overflow:hidden}
.sr-match:hover{background:var(--accent)}
.sr-match .ln{color:var(--muted-foreground);font-variant-numeric:tabular-nums;flex-shrink:0}
.sr-match mark{background:rgba(245,158,11,.3);color:var(--foreground);border-radius:2px}
/* source control */
.sc-root{flex:1;display:flex;flex-direction:column;overflow:hidden}
.sc-list{flex:1;overflow:auto}
.sc-sec{padding:12px 12px 4px 4px}
.sc-sec .sh{display:flex;align-items:center;gap:4px;border-radius:6px;padding:2px 4px;cursor:pointer}
.sc-sec .sh:hover{background:var(--accent)}
.sc-sec .sh .t{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.05em;
  color:color-mix(in srgb,var(--foreground) 70%,transparent)}
.sc-sec .sh .n{font-size:11px;font-variant-numeric:tabular-nums;color:var(--muted-foreground)}
.sc-sec .sh .sacts{margin-left:auto;display:none;gap:2px}
.sc-sec .sh:hover .sacts{display:flex}
.sc-row{position:relative;display:flex;align-items:center;gap:4px;padding:4px 12px 4px 20px;font-size:12px;cursor:pointer}
.sc-row:hover{background:color-mix(in srgb,var(--accent) 40%,transparent)}
.sc-row .nm3{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sc-row .pm{font-size:10px;font-variant-numeric:tabular-nums;margin-left:auto;flex-shrink:0}
.sc-row .stc{width:16px;text-align:center;font-size:10px;font-weight:700;flex-shrink:0}
.sc-row .racts2{position:absolute;right:0;top:0;bottom:0;display:none;align-items:center;gap:4px;
  background:var(--accent);padding:0 12px 0 8px}
.sc-row:hover .racts2{display:flex}
.sc-ib{display:inline-flex;width:20px;height:20px;border-radius:4px;align-items:center;justify-content:center;color:var(--muted-foreground)}
.sc-ib:hover{background:color-mix(in srgb,var(--foreground) 10%,transparent);color:var(--foreground)}
.sc-commit{padding:0 12px 10px}
.sc-commit textarea{margin-top:2px;min-height:56px;width:100%;resize:none;border-radius:6px;
  border:1px solid var(--input);background:var(--background);box-shadow:0 1px 2px rgba(0,0,0,.04);
  padding:6px 8px;font-size:12px;outline:0}
.sc-commit textarea:focus{border-color:var(--ring)}
.sc-split{display:flex;margin-top:6px}
.sc-split .main{flex:1;display:inline-flex;align-items:center;justify-content:center;gap:6px;height:26px;
  border:1px solid var(--border);border-radius:6px 0 0 6px;font-size:11px;background:var(--background)}
.sc-split .main:hover{background:var(--accent)}
.sc-split .chev{display:inline-flex;align-items:center;height:26px;padding:0 5px;border:1px solid var(--border);
  border-left:0;border-radius:0 6px 6px 0;background:var(--background)}
.sc-split .chev:hover{background:var(--accent)}
/* diff view(orca CombinedDiffViewer 写し・Monaco 既定色)*/
.dv-file{border-bottom:1px solid var(--border)}
.dv-fh{position:sticky;top:0;z-index:10;background:var(--background);display:flex;align-items:center;gap:6px;
  width:100%;padding:6px 12px;font-size:12px;cursor:pointer}
.dv-fh:hover{background:var(--accent)}
.dv-fh .p{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--muted-foreground)}
.dv-fh .pm2{font-variant-numeric:tabular-nums;flex-shrink:0}
.dv-fh .pm2 .a{color:#16a34a}.dv-fh .pm2 .d{color:#ef4444}
.dv-lines{font-family:var(--font-mono);font-size:12px;line-height:1.5;overflow-x:auto}
.dv-l{display:flex;white-space:pre}
.dv-l .no{width:44px;min-width:44px;text-align:right;padding-right:8px;color:var(--muted-foreground);
  user-select:none;font-variant-numeric:tabular-nums;flex-shrink:0;cursor:pointer;position:relative}
.dv-l .no:hover::after{content:'+';position:absolute;left:4px;top:0;width:16px;height:16px;line-height:16px;
  text-align:center;background:var(--primary);color:var(--primary-foreground);border-radius:4px;font-size:12px}
.dv-l .tx2{flex:1;padding-right:12px}
.dv-l.ins{background:var(--diff-ins)}
.dv-l.del{background:var(--diff-del)}
.dv-l.hunk{background:color-mix(in srgb,var(--muted) 60%,transparent);color:var(--muted-foreground)}
.dv-l.cmt-on{outline:1.5px solid rgba(59,130,246,.5);outline-offset:-1.5px}
.dv-cbar{position:sticky;bottom:0;display:flex;align-items:center;gap:8px;background:var(--popover);
  border-top:1px solid var(--border);padding:8px 12px;font-size:12px}
.dv-cbar .cb{border-radius:6px;padding:4px 10px;font-size:11px;border:1px solid var(--border)}
.dv-cbar .cb.pri{background:var(--primary);color:var(--primary-foreground);border-color:transparent}
`);

/* ══ activity bar + panel 切替 ══ */
A.renderRightbar = function(){
  var host = A.els.rightbar;
  var tab = A.rightTab;
  host.innerHTML = '<div class="rb-panel">' +
    '<div class="rb-head"><span class="t">' + ({explorer: 'Explorer', sc: 'Source Control', agents: 'Agents', ports: 'Ports'})[tab] + '</span>' +
    '<button type="button" class="sc-ib" data-rb="close" title="Toggle right sidebar">' + adeIcon('panel-right', 15) + '</button></div>' +
    '<div class="rb-body" style="flex:1;display:flex;flex-direction:column;overflow:hidden"></div></div>' +
    '<div class="rb-abar">' +
      abBtn('explorer', 'files', 'Explorer') + abBtn('sc', 'git-branch', 'Source Control') + abBtn('agents', 'bell', 'Agents') +
      abBtn('ports', 'plug', 'Ports') +
    '</div>';
  host.querySelector('[data-rb="close"]').onclick = function(){ document.getElementById('oRbToggle').click(); };
  host.querySelectorAll('.rb-ab').forEach(function(b){
    b.onclick = function(){ A.rightTab = b.dataset.t; A.renderRightbar(); };
  });
  var body = host.querySelector('.rb-body');
  if (tab === 'ports'){ renderPortsPanel(body); return; }   // ports は machine 横断 ── worktree 選択に依存しない
  if (!A.sel){ body.innerHTML = '<div class="o-empty">Select a workspace to browse files</div>'; return; }
  if (tab === 'explorer') renderExplorer(body);
  else if (tab === 'sc') renderSourceControl(body);
  else renderAgentsPanel(body);
  function abBtn(t, icon, title){
    return '<button type="button" class="rb-ab' + (tab === t ? ' on' : '') + '" data-t="' + t + '" title="' + title + '">' +
      adeIcon(icon, 18) + '</button>';
  }
};

/* ══ Explorer(Names/Contents)══ */
var exState = {mode: 'files', q: '', open: {}};
function renderExplorer(body){
  var root = A.sel;
  body.innerHTML =
    '<div class="ex-toolbar"><span class="nm">' + esc(root.split('/').pop()) + '</span>' +
      '<button type="button" class="sc-ib" data-ex="refresh" title="Refresh Explorer">' + adeIcon('refresh-cw', 12) + '</button></div>' +
    '<div class="ex-strip">' +
      '<div class="ex-q">' + adeIcon(exState.mode === 'files' ? 'list-filter' : 'search', 13) +
        '<input placeholder="' + (exState.mode === 'files' ? 'Find files' : 'Search') + '" value="' + esc(exState.q) + '"></div>' +
      '<div class="ex-switch">' +
        '<button type="button" class="' + (exState.mode === 'files' ? 'on' : '') + '" data-m="files">Names</button>' +
        '<button type="button" class="' + (exState.mode === 'search' ? 'on' : '') + '" data-m="search">Contents</button></div>' +
    '</div>' +
    '<div class="ex-tree"></div>';
  var tree = body.querySelector('.ex-tree');
  var inp = body.querySelector('input');
  body.querySelector('[data-ex="refresh"]').onclick = function(){ renderExplorer(body); };
  body.querySelectorAll('.ex-switch button').forEach(function(b){
    b.onclick = function(){ exState.mode = b.dataset.m; renderExplorer(body); body.querySelector('input').focus(); };
  });
  inp.addEventListener('input', function(){ exState.q = inp.value; if (exState.mode === 'files') drawTree(); });
  inp.addEventListener('keydown', function(ev){
    if (ev.key === 'Enter' && exState.mode === 'search') doSearch();
  });
  if (exState.mode === 'files') drawTree();
  else tree.innerHTML = '<div class="o-empty">Press Enter to search</div>';

  function drawTree(){
    tree.innerHTML = '';
    gitColors(root, function(colors){
      addDir(tree, root, 0, colors);
    });
  }
  function addDir(container, dir, depth, colors){
    fetch('/api/ls?path=' + encodeURIComponent(dir)).then(function(r){ return r.json(); }).then(function(j){
      var ents = (j.entries || []).filter(function(e2){ return e2.name !== '.git'; });
      ents.sort(function(a, b){ return (b.dir ? 1 : 0) - (a.dir ? 1 : 0) || a.name.localeCompare(b.name); });
      var frag = document.createDocumentFragment();
      ents.forEach(function(e2){
        var full = dir + '/' + e2.name;
        if (exState.q && !e2.dir && e2.name.toLowerCase().indexOf(exState.q.toLowerCase()) < 0) return;
        var row = el('button', 'ex-row');
        row.type = 'button';
        row.style.paddingLeft = (depth * 16 + 8) + 'px';
        /* 端末へパス drag / 端ゾーンへ drag して editor 分割(20-tabs の 5ゾーン DnD を使う)*/
        row.draggable = true;
        row.addEventListener('dragstart', function(ev){
          ev.stopPropagation();
          if (A.fileDragStart) A.fileDragStart(ev, {path: full, name: e2.name, dir: e2.dir});
        });
        row.addEventListener('dragend', function(){ document.body.classList.remove('ade-tab-drag'); });
        var rel = full.slice(root.length + 1);
        var color = colors[rel];
        row.innerHTML = (e2.dir ?
            adeIcon(exState.open[full] ? 'chevron-down' : 'chevron-right', 12) + adeIcon(exState.open[full] ? 'folder-open' : 'folder', 12) :
            '<span style="width:12px"></span>' + adeIcon('file-text', 12)) +
          '<span class="nm2"' + (color ? ' style="color:var(--git-decoration-' + color.k + ')"' : '') + '>' + esc(e2.name) + '</span>' +
          (color ? '<span class="st" style="color:var(--git-decoration-' + color.k + ')">' + color.c + '</span>' : '');
        var sub = el('div');
        row.onclick = function(){
          if (e2.dir){
            exState.open[full] = !exState.open[full];
            if (exState.open[full]){ addDir(sub, full, depth + 1, colors); }
            else sub.innerHTML = '';
            row.replaceWith(row); drawTree();
          } else {
            A.openTab({type: 'editor', path: full, title: e2.name});
          }
        };
        frag.appendChild(row); frag.appendChild(sub);
        if (e2.dir && exState.open[full]) addDir(sub, full, depth + 1, colors);
      });
      if (!ents.length && depth === 0) container.innerHTML = '<div class="o-empty">No files in this workspace</div>';
      container.appendChild(frag);
    });
  }
  function doSearch(){
    tree.innerHTML = '<div class="o-empty">searching…</div>';
    A.apiPost('search', {root: root, query: exState.q}).then(function(j){
      if (j.error){ tree.innerHTML = '<div class="o-empty">' + esc(j.error) + '</div>'; return; }
      var byFile = {};
      (j.results || []).forEach(function(r2){ (byFile[r2.file] = byFile[r2.file] || []).push(r2); });
      var files = Object.keys(byFile);
      var total = (j.results || []).length;
      tree.innerHTML = '<div class="sr-sum">' + total + ' result' + (total === 1 ? '' : 's') + ' in ' +
        files.length + ' file' + (files.length === 1 ? '' : 's') + (j.truncated ? ' (results truncated)' : '') + '</div>';
      files.forEach(function(f){
        var fb = el('button', 'sr-file');
        fb.type = 'button';
        fb.innerHTML = adeIcon('chevron-down', 12) + adeIcon('file-text', 13) +
          '<span class="nm2">' + esc(f.split('/').pop()) + '</span>' +
          '<span style="font-size:11px;color:var(--muted-foreground);overflow:hidden;text-overflow:ellipsis">' + esc(f) + '</span>' +
          '<span class="cnt">' + byFile[f].length + '</span>';
        tree.appendChild(fb);
        var wrap = el('div');
        byFile[f].forEach(function(m){
          var mb = el('button', 'sr-match');
          mb.type = 'button';
          var t = esc(m.text);
          var qi = m.text.toLowerCase().indexOf(exState.q.toLowerCase());
          if (qi >= 0) t = esc(m.text.slice(0, qi)) + '<mark>' + esc(m.text.slice(qi, qi + exState.q.length)) + '</mark>' + esc(m.text.slice(qi + exState.q.length));
          mb.innerHTML = '<span class="ln">' + m.line + '</span><span style="overflow:hidden;text-overflow:ellipsis">' + t + '</span>';
          mb.onclick = function(){ A.openTab({type: 'editor', path: root + '/' + m.file, title: m.file.split('/').pop()}); };
          wrap.appendChild(mb);
        });
        tree.appendChild(wrap);
        fb.onclick = function(){ wrap.style.display = wrap.style.display === 'none' ? '' : 'none'; };
      });
      if (!files.length) tree.innerHTML += '<div class="o-empty">No results match your search</div>';
    });
  }
}
/* porcelain → {rel: {k: cssKey, c: letter}} */
function gitColors(root, cb){
  A.apiPost('gitops', {worktreePath: root, action: 'status'}).then(function(j){
    var map = {};
    String(j.status || '').split('\n').forEach(function(l){
      if (!l) return;
      var x = l[0], y = l[1], p = l.slice(3);
      var k = 'modified', c = 'M';
      if (x === '?' || y === '?'){ k = 'untracked'; c = 'U'; }
      else if (x === 'A' || y === 'A'){ k = 'added'; c = 'A'; }
      else if (x === 'D' || y === 'D'){ k = 'deleted'; c = 'D'; }
      else if (x === 'R'){ k = 'renamed'; c = 'R'; }
      map[p] = {k: k, c: c};
    });
    A.gitStatus[root] = j;
    cb(map);
  }).catch(function(){ cb({}); });
}

/* ══ Source Control ══ */
function renderSourceControl(body){
  var root = A.sel;
  body.innerHTML = '<div class="sc-root"><div class="sc-list"><div class="o-empty">読み込み中…</div></div>' +
    '<div class="sc-commit">' +
      '<textarea placeholder="Message" aria-label="Commit message"></textarea>' +
      '<div class="sc-split">' +
        '<button type="button" class="main">' + adeIcon('check', 13) + '<span>Commit</span></button>' +
        '<button type="button" class="chev" title="More actions" aria-label="More commit and remote actions">' + adeIcon('chevron-down', 13) + '</button>' +
      '</div></div></div>';
  var list = body.querySelector('.sc-list');
  var ta = body.querySelector('textarea');
  body.querySelector('.main').onclick = function(){ doCommit(false); };
  body.querySelector('.chev').onclick = function(e2){
    A.showMenu(e2.target.closest('button'), [
      {label: 'Commit', hint: 'staged のみ', go: function(){ doCommit(false); }},
      {label: 'Commit & Push', go: function(){ doCommit(true); }},
      '-',
      {label: 'Push', go: function(){ A.apiPost('gitops', {worktreePath: root, action: 'push'}).then(function(j){ toast(j.error || 'pushed'); }); }},
      {label: '回収（親 repo へ merge）', go: function(){
        if (confirm('この worktree の branch を親 repo に merge しますか?'))
          A.apiPost('adopt', {worktreePath: root}).then(function(j){ toast(j.error || 'merged'); });
      }},
    ]);
  };
  function doCommit(push){
    var msg = ta.value.trim();
    if (!msg){ ta.focus(); return; }
    A.apiPost('gitops', {worktreePath: root, action: 'commit', message: msg}).then(function(j){
      if (j.error){ toast(j.error); return; }
      ta.value = '';
      if (push) return A.apiPost('gitops', {worktreePath: root, action: 'push'}).then(function(j2){ toast(j2.error || 'committed & pushed'); refresh(); });
      toast('committed ' + (j.head || '')); refresh();
    });
  }
  function refresh(){
    A.apiPost('gitops', {worktreePath: root, action: 'status'}).then(function(j){
      if (j.error){ list.innerHTML = '<div class="o-empty">' + esc(j.error) + '</div>'; return; }
      var secs = {staged: [], unstaged: [], untracked: []};
      String(j.status || '').split('\n').forEach(function(l){
        if (!l) return;
        var x = l[0], y = l[1], p = l.slice(3);
        if (x === '?' ){ secs.untracked.push({p: p, c: 'U', k: 'untracked'}); return; }
        if (x !== ' ' && x !== '?') secs.staged.push({p: p, c: x, k: letterKey(x)});
        if (y !== ' ' && y !== '?') secs.unstaged.push({p: p, c: y, k: letterKey(y)});
      });
      list.innerHTML = '';
      section('Changes', secs.unstaged, 'unstaged');
      section('Staged Changes', secs.staged, 'staged');
      section('Untracked Files', secs.untracked, 'untracked');
      if (!secs.staged.length && !secs.unstaged.length && !secs.untracked.length)
        list.innerHTML = '<div class="o-empty">No changes to display</div>';
    });
    function letterKey(c){
      return ({M: 'modified', A: 'added', D: 'deleted', R: 'renamed', C: 'copied'})[c] || 'modified';
    }
    function section(title, items, area){
      if (!items.length) return;
      var sec = el('div', 'sc-sec');
      var acts = area === 'unstaged' || area === 'untracked' ?
        '<button type="button" class="sc-ib" data-sa="stageall" title="Stage all">' + adeIcon('plus', 13) + '</button>' :
        '<button type="button" class="sc-ib" data-sa="unstageall" title="Unstage all">' + adeIcon('minus', 13) + '</button>';
      sec.innerHTML = '<div class="sh">' + adeIcon('chevron-down', 13) +
        '<span class="t">' + title + '</span><span class="n">' + items.length + '</span>' +
        '<span class="sacts">' + acts + '</span></div>';
      var rows = el('div');
      items.forEach(function(it){
        var r2 = el('div', 'sc-row');
        r2.innerHTML = adeIcon('file-text', 13) +
          '<span class="nm3" style="color:var(--git-decoration-' + it.k + ')">' + esc(it.p) + '</span>' +
          '<span class="stc" style="color:var(--git-decoration-' + it.k + ')">' + it.c + '</span>' +
          '<span class="racts2">' +
            (area === 'staged' ?
              '<button type="button" class="sc-ib" data-a="unstage" title="Unstage">' + adeIcon('minus', 13) + '</button>' :
              '<button type="button" class="sc-ib" data-a="discard" title="' + (area === 'untracked' ? 'Delete untracked file' : 'Discard changes') + '">' + adeIcon('trash-2', 13) + '</button>' +
              '<button type="button" class="sc-ib" data-a="stage" title="Stage">' + adeIcon('plus', 13) + '</button>') +
          '</span>';
        r2.onclick = function(e2){
          if (e2.target.closest('.racts2')) return;
          openFileDiff(it.p, area === 'staged');
        };
        r2.querySelectorAll('[data-a]').forEach(function(b){
          b.onclick = function(){
            var a = b.dataset.a;
            if (a === 'discard'){
              if (area === 'untracked'){ toast('untracked は削除しない(手で消してください)'); return; }
              if (!confirm(it.p + ' の変更を捨てますか?')) return;
            }
            A.apiPost('gitops', {worktreePath: root, action: a, file: it.p}).then(refresh);
          };
        });
        rows.appendChild(r2);
      });
      sec.appendChild(rows);
      sec.querySelector('.sh').onclick = function(e2){
        if (e2.target.closest('.sacts')) return;
        rows.style.display = rows.style.display === 'none' ? '' : 'none';
      };
      var sa = sec.querySelector('[data-sa]');
      if (sa) sa.onclick = function(){
        A.apiPost('gitops', {worktreePath: root, action: sa.dataset.sa === 'stageall' ? 'stage' : 'unstage', file: '.'}).then(refresh);
      };
      list.appendChild(sec);
    }
  }
  function openFileDiff(file, staged){
    A.openTab({type: 'diff', title: 'Diff: ' + file.split('/').pop(), file: file, staged: staged});
    setTimeout(function(){
      var pane = document.querySelector('.pane-el.on .dv-root');
      if (pane) A.renderDiffView(pane, {worktreePath: root, file: file, staged: staged});
    }, 50);
  }
  refresh();
}
function toast(msg){
  var t = el('div', '', esc(msg));
  t.style.cssText = 'position:fixed;bottom:36px;left:50%;transform:translateX(-50%);z-index:10020;' +
    'background:var(--popover);color:var(--popover-foreground);border:1px solid var(--border);' +
    'border-radius:8px;padding:8px 14px;font-size:12px;box-shadow:0 8px 30px rgba(0,0,0,.25)';
  (window.ADE.host || document.body).appendChild(t);
  setTimeout(function(){ t.remove(); }, 2400);
}
A.toast = toast;

/* ══ diff ビュー(canonical・20-tabs の diff pane も使う)══
   orca CombinedDiffViewer: sticky ファイルヘッダ + ±N + unified 行 + 行番号ホバー「+」→ 注記 → agent へ。 */
A.renderDiffView = function(rootEl, opt){
  rootEl.innerHTML = '<div class="o-empty">diff を取得中…</div>';
  var wt = opt.worktreePath || A.sel;
  var comments = [];   // {file, line, text}
  A.apiPost('gitops', {worktreePath: wt, action: 'diff', file: opt.file || '', staged: !!opt.staged}).then(function(j){
    if (j.error){ rootEl.innerHTML = '<div class="o-empty">' + esc(j.error) + '</div>'; return; }
    var patch = j.patch || '';
    if (!patch.trim()){ rootEl.innerHTML = '<div class="o-empty">No changes to display</div>'; return; }
    rootEl.innerHTML = '';
    /* patch をファイルごとに割る */
    var files = [];
    patch.split('\n').forEach(function(l){
      if (/^diff --git /.test(l)){
        var m = l.match(/ b\/(.*)$/);
        files.push({path: m ? m[1] : l, lines: [], add: 0, del: 0});
      } else if (files.length){
        var f = files[files.length - 1];
        f.lines.push(l);
        if (/^\+[^+]/.test(l) || l === '+') f.add++;
        else if (/^-[^-]/.test(l) || l === '-') f.del++;
      }
    });
    files.forEach(function(f){
      var box = el('div', 'dv-file');
      box.innerHTML = '<div class="dv-fh">' + adeIcon('chevron-down', 13) +
        '<span class="p" title="Copy path">' + esc(f.path) + '</span>' +
        '<span class="pm2"><span class="a">+' + f.add + '</span> <span class="d">−' + f.del + '</span></span></div>';
      var lines = el('div', 'dv-lines');
      var newNo = 0;
      f.lines.forEach(function(l){
        if (/^(index |--- |\+\+\+ )/.test(l)) return;
        var cls = '', no = '';
        if (/^@@/.test(l)){
          cls = 'hunk';
          var m2 = l.match(/\+(\d+)/); newNo = m2 ? parseInt(m2[1], 10) - 1 : 0;
        }
        else if (l[0] === '+'){ cls = 'ins'; newNo++; no = newNo; }
        else if (l[0] === '-'){ cls = 'del'; }
        else { newNo++; no = newNo; }
        var row = el('div', 'dv-l ' + cls);
        row.innerHTML = '<span class="no" title="Add note for the AI">' + (no || '') + '</span>' +
          '<span class="tx2">' + esc(l) + '</span>';
        if (no){
          row.querySelector('.no').onclick = function(){
            var text = prompt('Line ' + no + ' — Add note for the AI\n' + l.slice(0, 120));
            if (!text) return;
            comments.push({file: f.path, line: no, text: text});
            row.classList.add('cmt-on');
            bar.style.display = 'flex';
            bar.querySelector('.cnt2').textContent = comments.length + ' AI note' + (comments.length === 1 ? '' : 's');
          };
        }
        lines.appendChild(row);
      });
      box.querySelector('.dv-fh').onclick = function(e2){
        if (e2.target.closest('.p')){ navigator.clipboard.writeText(f.path); toast('copied'); return; }
        lines.style.display = lines.style.display === 'none' ? '' : 'none';
      };
      box.appendChild(lines);
      rootEl.appendChild(box);
    });
    /* AI notes bar(agent へ渡す)*/
    var bar = el('div', 'dv-cbar');
    bar.style.display = 'none';
    bar.innerHTML = adeIcon('message-square-text', 14) + '<span class="cnt2"></span>' +
      '<span style="flex:1"></span>' +
      '<button type="button" class="cb pri">Send to agent</button>' +
      '<button type="button" class="cb">Clear</button>';
    bar.querySelector('.pri').onclick = function(){
      if (!comments.length) return;
      var agents = agentsOf(wt);
      if (!agents.length){ toast('この worktree に agent がいない'); return; }
      var text = 'diff へのレビューコメント(各行に対応して直してください):\n' +
        comments.map(function(c){ return '- ' + c.file + ':' + c.line + ' → ' + c.text; }).join('\n');
      A.sendText(agents[0].handle, text).then(function(){ toast(agents[0].handle + ' に渡した'); });
      comments = []; bar.style.display = 'none';
      rootEl.querySelectorAll('.cmt-on').forEach(function(x){ x.classList.remove('cmt-on'); });
    };
    bar.querySelector('.cb:not(.pri)').onclick = function(){
      comments = []; bar.style.display = 'none';
      rootEl.querySelectorAll('.cmt-on').forEach(function(x){ x.classList.remove('cmt-on'); });
    };
    rootEl.appendChild(bar);
  });
  function agentsOf(wt2){
    var projects = A.model();
    for (var r2 in projects){
      var w = projects[r2].worktrees[wt2];
      if (w) return w.agents;
    }
    return [];
  }
};

/* ══ Ports panel(右バー: 走行中 agent の LISTEN ポート ── orca Ports タブの写し)══
   データは daemon /ports(tmux pane の子孫 + cwd フォールバックで handle に帰属)。
   行クリック = ブラウザで http://localhost:<port> を開く。 */
function renderPortsPanel(body){
  var ports = A.ports || [];
  var h = '<div class="ex-toolbar"><span class="nm">' + ports.length + ' port' + (ports.length === 1 ? '' : 's') + ' detected</span>' +
    '<button type="button" class="sc-ib" data-pt="refresh" title="Refresh ports">' + adeIcon('refresh-cw', 12) + '</button></div>' +
    '<div style="flex:1;overflow:auto;padding:8px 0">';
  if (!ports.length){
    h += '<div class="o-empty">' + adeIcon('plug', 24) + '<div>No listening ports detected.<br>agent が dev server を立てるとここに出ます。</div></div>';
  } else {
    /* worktree(=agent)ごとに束ねる */
    var byHandle = {};
    ports.forEach(function(p){ (byHandle[p.handle] = byHandle[p.handle] || []).push(p); });
    Object.keys(byHandle).sort().forEach(function(hd){
      var list = byHandle[hd];
      h += '<div class="sc-sec"><div class="sh"><span class="t">' + esc(hd) +
        (list[0].title ? ' — ' + esc(list[0].title) : '') + '</span><span class="n">' + list.length + '</span></div></div>';
      list.forEach(function(p){
        h += '<div class="sc-row pt-row" data-port="' + p.port + '" title="Open http://localhost:' + p.port + '/" style="padding-left:20px">' +
          adeIcon('plug', 13) +
          '<span class="nm3" style="font-variant-numeric:tabular-nums;font-weight:600">' + p.port + '</span>' +
          '<span class="nm3" style="color:var(--muted-foreground)">' + esc(p.command) + '</span>' +
          '<span class="racts2">' +
            '<button type="button" class="sc-ib" data-a="copy" title="Copy URL">' + adeIcon('link', 13) + '</button>' +
            '<button type="button" class="sc-ib" data-a="open" title="Open in browser">' + adeIcon('external-link', 13) + '</button>' +
          '</span></div>';
      });
    });
  }
  h += '</div>';
  body.innerHTML = h;
  body.querySelector('[data-pt="refresh"]').onclick = function(){ A.refreshPorts(); };
  body.querySelectorAll('.pt-row').forEach(function(r2){
    var url = 'http://localhost:' + r2.dataset.port + '/';
    r2.onclick = function(e2){
      if (e2.target.closest('[data-a="copy"]')){ navigator.clipboard.writeText(url); toast('copied ' + url); return; }
      window.open(url, '_blank');
    };
  });
}

/* ══ Agents panel(右バー: 稼働中 agent 一覧)══ */
function renderAgentsPanel(body){
  var projects = A.model();
  var h = '<div style="flex:1;overflow:auto;padding:8px 0">';
  var any = false;
  for (var root in projects){
    for (var wkey in projects[root].worktrees){
      projects[root].worktrees[wkey].agents.forEach(function(a){
        any = true;
        h += '<div class="sc-row" data-h="' + esc(a.handle) + '" data-w="' + esc(wkey) + '" style="padding-left:12px">' +
          A.dotHtml(a.state, true, A.stateLabel(a.state)) +
          '<span class="nm3">' + esc(a.title || a.handle) + '</span>' +
          '<span class="pm" style="color:var(--muted-foreground)">' + esc(A.stateLabel(a.state)) + '</span></div>';
      });
    }
  }
  h += any ? '' : '<div class="o-empty">' + adeIcon('message-square-text', 24) + '<div>No activity yet.</div></div>';
  h += '</div>';
  body.innerHTML = h;
  body.querySelectorAll('.sc-row').forEach(function(r2){
    r2.onclick = function(){
      if (A.view !== 'terminal') A.setView('terminal');
      A.openTab({type: 'chat', handle: r2.dataset.h, title: r2.dataset.h, wkey: r2.dataset.w});
    };
  });
}
})();
