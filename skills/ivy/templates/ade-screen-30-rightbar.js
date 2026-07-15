/* ADE diff ビュー ── 右サイドバー(Explorer/Source Control/Ports/Agents)は撤去済み(owner 2026-07-11)。
   残るのは diff タブ(20-tabs の diff pane)が使う renderDiffView と共通の toast だけ。
   diff は行注記→steer までを orca CombinedDiffViewer 写しで担う。 */
(function(){
'use strict';
var A = window.ADE;
var esc = A.esc, el = A.el;

(window.adeCssParts = window.adeCssParts || []).push(`
/* sc-ib(小さいアイコンボタン)── 40-pages の automations/folder picker と共用 */
.sc-ib{display:inline-flex;width:20px;height:20px;border-radius:4px;align-items:center;justify-content:center;color:var(--muted-foreground)}
.sc-ib:hover{background:color-mix(in srgb,var(--foreground) 10%,transparent);color:var(--foreground)}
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
/* Monaco diff(仮想化・一級 diff editor)── 大 diff の遅さ根治(2026-07-13)。file タブ + 単一 editor。 */
.dvm{display:flex;flex-direction:column;height:100%}
.dvm-tabs{display:flex;gap:2px;overflow-x:auto;border-bottom:1px solid var(--border);padding:4px 6px;flex-shrink:0}
.dvm-tab{display:flex;align-items:center;gap:6px;padding:4px 10px;font-size:11px;border-radius:6px;cursor:pointer;
  white-space:nowrap;color:var(--muted-foreground);flex-shrink:0}
.dvm-tab:hover{background:var(--accent)}
.dvm-tab.on{background:var(--accent);color:var(--foreground)}
.dvm-tab .pm2{font-variant-numeric:tabular-nums}
.dvm-tab .pm2 .a{color:#16a34a}.dvm-tab .pm2 .d{color:#ef4444}
.dvm-host{flex:1;min-height:0}
.dvm-note-glyph{background:rgba(59,130,246,.75);width:5px!important;margin-left:3px;border-radius:2px;cursor:pointer}
.dvm-note-line{background:rgba(59,130,246,.14)}
.dvm-note-ln{background:rgba(59,130,246,.8);width:3px!important;margin-left:2px}
`);

function toast(msg){
  var t = el('div', '', esc(msg));
  t.style.cssText = 'position:fixed;bottom:36px;left:50%;transform:translateX(-50%);z-index:10020;' +
    'background:var(--popover);color:var(--popover-foreground);border:1px solid var(--border);' +
    'border-radius:8px;padding:8px 14px;font-size:12px;box-shadow:0 8px 30px rgba(0,0,0,.25)';
  (window.ADE.host || document.body).appendChild(t);
  setTimeout(function(){ t.remove(); }, 2400);
}
A.toast = toast;

/* ══ diff ビュー(canonical・20-tabs の diff pane が使う)══
   Monaco の一級 diff editor(仮想化)で描く。大 worktree diff の遅さ根治(2026-07-13
   ── 旧 renderDiffView は行ごとに DOM+innerHTML+onclick を作る非仮想化描画で固まった)。
   Monaco 資産(/vendor/monaco)が無い/読めない時は旧 per-line レンダに graceful fallback。
   刺し(行注記→steer)は保持: 変更行のガター/行番号クリックで AI ノート → Send to agent。 */

var _monacoP = null;
function monacoReady(){       // 遅延ロード(1回だけ)・AMD loader を /vendor/monaco から
  if (_monacoP) return _monacoP;
  _monacoP = new Promise(function(resolve, reject){
    if (window.monaco && window.monaco.editor) return resolve(window.monaco);
    window.MonacoEnvironment = { getWorkerUrl: function(){
      var base = location.origin + '/vendor/monaco/vs';
      return 'data:text/javascript;charset=utf-8,' + encodeURIComponent(
        "self.MonacoEnvironment={baseUrl:'" + base + "'};importScripts('" + base + "/base/worker/workerMain.js');");
    }};
    var s = document.createElement('script');
    s.src = '/vendor/monaco/vs/loader.js';
    s.onload = function(){
      try {
        window.require.config({ paths: { vs: '/vendor/monaco/vs' } });
        window.require(['vs/editor/editor.main'], function(){ resolve(window.monaco); }, reject);
      } catch (e){ reject(e); }
    };
    s.onerror = function(){ reject(new Error('monaco loader 404')); };
    document.head.appendChild(s);
  });
  return _monacoP;
}
A.monacoReady = monacoReady;   // workbench の file/code タブも同じ loader を再利用(canonical 単一)

function agentsOf(wt){
  var projects = A.model();
  for (var r in projects){
    var w = projects[r].worktrees[wt];
    if (w) return w.agents;
  }
  return [];
}

/* unified patch を file ごとに割り、各 file の旧/新テキストを再構成する。
   newReal[i] = 再構成 new テキスト i 行目の実ファイル行番号(注記が file:line を指すため)。
   非表示の gap 文脈は落とす(Monaco が両テキストから diff を再計算するので整合は保たれる)。 */
function parsePatch(patch){
  var files = [];
  patch.split('\n').forEach(function(l){
    if (/^diff --git /.test(l)){
      var m = l.match(/ b\/(.*)$/);
      files.push({path: m ? m[1] : l, lines: [], add: 0, del: 0, oldL: [], newL: [], newReal: [], _new: 1});
      return;
    }
    if (!files.length) return;
    var f = files[files.length - 1];
    f.lines.push(l);   // 旧レンダ fallback 用に生行も保持
    if (/^@@/.test(l)){
      var mm = l.match(/@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@/);
      f._new = mm ? parseInt(mm[1], 10) : 1;
    } else if (/^(index |--- |\+\+\+ |\\)/.test(l)){
      /* meta / "\ No newline" は無視 */
    } else if (l[0] === '+'){
      f.add++; f.newL.push(l.slice(1)); f.newReal.push(f._new); f._new++;
    } else if (l[0] === '-'){
      f.del++; f.oldL.push(l.slice(1));
    } else {
      var t = l[0] === ' ' ? l.slice(1) : l;   // 文脈行(両側)
      f.oldL.push(t); f.newL.push(t); f.newReal.push(f._new); f._new++;
    }
  });
  return files;
}

function langOf(path){
  var e = (path.split('.').pop() || '').toLowerCase();
  var map = {js:'javascript', jsx:'javascript', mjs:'javascript', cjs:'javascript',
    ts:'typescript', tsx:'typescript', py:'python', rb:'ruby', go:'go', rs:'rust',
    java:'java', c:'c', h:'c', cpp:'cpp', cc:'cpp', hpp:'cpp', cs:'csharp',
    css:'css', scss:'scss', less:'less', html:'html', htm:'html', xml:'xml', vue:'html',
    json:'json', jsonl:'json', yaml:'yaml', yml:'yaml', toml:'ini', ini:'ini', cfg:'ini',
    md:'markdown', markdown:'markdown', sh:'shell', bash:'shell', zsh:'shell',
    sql:'sql', php:'php', swift:'swift', kt:'kotlin'};
  return map[e] || 'plaintext';
}

function pickTheme(){   // workbench の --background を実 rgb に解決して明暗判定
  try {
    var probe = document.createElement('div');
    probe.style.cssText = 'color:var(--background);display:none';
    (A.host || document.body).appendChild(probe);
    var rgb = getComputedStyle(probe).color; probe.remove();
    var m = rgb.match(/\d+/g);
    if (m && m.length >= 3){
      var lum = 0.299 * +m[0] + 0.587 * +m[1] + 0.114 * +m[2];
      return lum < 128 ? 'vs-dark' : 'vs';
    }
  } catch (e){}
  return 'vs-dark';
}

A.renderDiffView = function(rootEl, opt){
  rootEl.innerHTML = '<div class="o-empty">diff を取得中…</div>';
  var wt = opt.worktreePath || A.sel;
  A.apiPost('gitops', {worktreePath: wt, action: 'diff', file: opt.file || '', staged: !!opt.staged}).then(function(j){
    if (j.error){ rootEl.innerHTML = '<div class="o-empty">' + esc(j.error) + '</div>'; return; }
    var patch = j.patch || '';
    if (!patch.trim()){ rootEl.innerHTML = '<div class="o-empty">No changes to display</div>'; return; }
    var files = parsePatch(patch);
    monacoReady()
      .then(function(monaco){ renderDiffMonaco(rootEl, wt, files, monaco); })
      .catch(function(){ renderDiffLegacy(rootEl, wt, files); });   // 資産不在 → 旧レンダに退避
  });
};

/* Monaco diff: file タブ + 単一 diff editor(仮想化)。刺しは変更行のガタークリック → decoration。 */
function renderDiffMonaco(rootEl, wt, files, monaco){
  rootEl.innerHTML = '';
  var wrap = el('div', 'dvm');
  var tabsEl = el('div', 'dvm-tabs');
  var hostEl = el('div', 'dvm-host');
  var bar = el('div', 'dv-cbar'); bar.style.display = 'none';
  bar.innerHTML = adeIcon('message-square-text', 14) + '<span class="cnt2"></span>' +
    '<span style="flex:1"></span>' +
    '<button type="button" class="cb pri">Send to agent</button>' +
    '<button type="button" class="cb">Clear</button>';
  wrap.appendChild(tabsEl); wrap.appendChild(hostEl); wrap.appendChild(bar);
  rootEl.appendChild(wrap);

  var comments = [];   // {file, line(実新行番号), text}
  var cur = null;      // {file, newReal}
  var origModel = null, modModel = null;
  var de = monaco.editor.createDiffEditor(hostEl, {
    readOnly: true, automaticLayout: true, renderSideBySide: true, glyphMargin: true,
    theme: pickTheme(), fontSize: 12, minimap: {enabled: false},
    scrollBeyondLastLine: false, renderOverviewRuler: false
  });
  var modEd = de.getModifiedEditor();
  var decoIds = [];   // deltaDecorations の id(全 Monaco 版で確実・diff sub-editor でも効く)

  function refreshBar(){
    bar.style.display = comments.length ? 'flex' : 'none';
    bar.querySelector('.cnt2').textContent = comments.length + ' AI note' + (comments.length === 1 ? '' : 's');
  }
  function markDeco(){
    if (!cur) return;
    var realToMod = {};
    cur.newReal.forEach(function(r, i){ if (r) realToMod[r] = i + 1; });
    var ds = comments.filter(function(c){ return c.file === cur.file; }).map(function(c){
      var ml = realToMod[c.line]; if (!ml) return null;
      return { range: new monaco.Range(ml, 1, ml, 1),
        options: { isWholeLine: true, className: 'dvm-note-line',
          linesDecorationsClassName: 'dvm-note-ln', glyphMarginClassName: 'dvm-note-glyph' } };
    }).filter(Boolean);
    decoIds = modEd.deltaDecorations(decoIds, ds);
  }
  modEd.onMouseDown(function(e){
    var T = monaco.editor.MouseTargetType;
    if (e.target.type !== T.GUTTER_GLYPH_MARGIN && e.target.type !== T.GUTTER_LINE_NUMBERS) return;
    var ln = e.target.position && e.target.position.lineNumber;
    if (!ln || !cur) return;
    var real = cur.newReal[ln - 1];
    if (!real){ toast('削除行・文脈行にはノートを付けられない(変更後の行に付ける)'); return; }
    var text = prompt('Line ' + real + ' — Add note for the AI');
    if (!text) return;
    comments.push({file: cur.file, line: real, text: text});
    refreshBar(); markDeco();
  });
  bar.querySelector('.pri').onclick = function(){
    if (!comments.length) return;
    var agents = agentsOf(wt);
    if (!agents.length){ toast('この worktree に agent がいない'); return; }
    var text = 'diff へのレビューコメント(各行に対応して直してください):\n' +
      comments.map(function(c){ return '- ' + c.file + ':' + c.line + ' → ' + c.text; }).join('\n');
    A.sendText(agents[0].handle, text).then(function(){ toast(agents[0].handle + ' に渡した'); });
    comments = []; refreshBar(); decoIds = modEd.deltaDecorations(decoIds, []);
  };
  bar.querySelector('.cb:not(.pri)').onclick = function(){
    comments = []; refreshBar(); decoIds = modEd.deltaDecorations(decoIds, []);
  };

  function selectFile(i){
    var f = files[i];
    cur = {file: f.path, newReal: f.newReal};
    if (origModel) origModel.dispose();
    if (modModel) modModel.dispose();
    var lang = langOf(f.path);
    origModel = monaco.editor.createModel(f.oldL.join('\n'), lang);
    modModel = monaco.editor.createModel(f.newL.join('\n'), lang);
    de.setModel({original: origModel, modified: modModel});
    setTimeout(markDeco, 300);
    Array.prototype.forEach.call(tabsEl.children, function(c, idx){ c.classList.toggle('on', idx === i); });
  }
  files.forEach(function(f, i){
    var tab = el('div', 'dvm-tab');
    tab.title = f.path;
    tab.innerHTML = '<span class="nm">' + esc(f.path.split('/').pop()) + '</span>' +
      '<span class="pm2"><span class="a">+' + f.add + '</span> <span class="d">−' + f.del + '</span></span>';
    tab.onclick = function(){ selectFile(i); };
    tabsEl.appendChild(tab);
  });
  if (files.length) selectFile(0);
}

/* 旧 per-line DOM レンダ ── Monaco 資産が無い環境の保険(挙動は従来どおり)。 */
function renderDiffLegacy(rootEl, wt, files){
  rootEl.innerHTML = '';
  var comments = [];
  var bar = el('div', 'dv-cbar');
  bar.style.display = 'none';
  bar.innerHTML = adeIcon('message-square-text', 14) + '<span class="cnt2"></span>' +
    '<span style="flex:1"></span>' +
    '<button type="button" class="cb pri">Send to agent</button>' +
    '<button type="button" class="cb">Clear</button>';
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
}

})();
