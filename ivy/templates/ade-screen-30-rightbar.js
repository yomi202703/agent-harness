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

})();
