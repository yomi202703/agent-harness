/* ADE 中央ワークエリア ── orca TabGroupSplitLayout/TabBar/TerminalPane/NativeChat の写し。
   レイアウト = scope ごとに1本の二分木 {leaf,groupId} | {split,direction,first,second,ratio}。
   どの worktree の agent タブも同じ木に同居する(VSCode のタブ空間)。active タブに worktree(t.wkey)が
   紐づいていれば A.sel をそれに追従させ、右パネル(Explorer/Source Control/diff)がそのタブの世界に変わる。
   タブ帯 32px(+上 4px 帯)・タブ min88/max280 flex 1 1 180・active は前景6%mix+下辺2pxマーカー。
   pane 中身: terminal(ttyd iframe)/ chat(native chat 写し)/ browser / editor / diff。
   terminal・chat の実体はタブ移動で再マウントしない(pane cache ── orca のオーバーレイ層の簡約)。 */
(function(){
'use strict';
var A = window.ADE;

(window.adeCssParts = window.adeCssParts || []).push(`
.wb-root{flex:1;min-height:0;display:flex;flex-direction:column}
.wb-node{display:flex;flex:1;min-width:0;min-height:0}
.wb-leaf{display:flex;flex-direction:column;flex:1;min-width:0;min-height:0;overflow:hidden}
.wb-leaf.unfocus{opacity:.95}
.wb-band{height:4px;background:var(--card);flex-shrink:0}
.wb-strip{display:flex;align-items:stretch;height:32px;min-height:32px;background:var(--card);
  border-bottom:1px solid var(--border);user-select:none}
.wb-leaf.focus .wb-strip{border-bottom-color:var(--accent)}
.wb-tabs{display:flex;height:100%;overflow-x:auto;overflow-y:hidden;flex:1;min-width:0;scrollbar-width:none}
.wb-tabs::-webkit-scrollbar{display:none}
.wb-tab{position:relative;display:flex;align-items:center;height:100%;padding:0 6px;font-size:12px;cursor:pointer;
  min-width:88px;max-width:280px;flex:1 1 180px;border-top:1px solid transparent;border-right:1px solid var(--border);
  background:var(--card);color:var(--muted-foreground);gap:4px}
.wb-tab:hover{color:var(--foreground)}
.wb-tab.on{background:color-mix(in srgb,var(--foreground) 6%,var(--card));color:var(--foreground)}
.wb-tab.on::after{content:'';pointer-events:none;position:absolute;left:0;right:0;bottom:0;height:2px;
  background:color-mix(in srgb,var(--foreground) 60%,var(--card));z-index:10}
.wb-tab.attn{background:rgba(245,158,11,.1)}
.wb-tab .lbl{min-width:0;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.wb-tab .x{display:inline-flex;width:16px;height:16px;border-radius:4px;align-items:center;justify-content:center;color:transparent}
.wb-tab:hover .x,.wb-tab.on .x{color:var(--muted-foreground)}
.wb-tab .x:hover{background:var(--accent);color:var(--foreground)}
.wb-tab.dragover-l{box-shadow:inset 2px 0 0 #3b82f6}
.wb-tab.dragover-r{box-shadow:inset -2px 0 0 #3b82f6}
.wb-tab.dragging{opacity:.4}
/* ドラッグゴースト(orca 写し ── 掴んだタブの浮遊小チップ・カーソル追従)*/
.wb-ghost{position:fixed;left:0;top:0;z-index:9999;pointer-events:none;display:flex;align-items:center;gap:6px;
  height:26px;max-width:220px;padding:0 10px;font-size:12px;line-height:26px;border-radius:6px;
  background:var(--popover);color:var(--foreground);border:1px solid var(--border);
  box-shadow:0 6px 18px rgba(0,0,0,.3);opacity:.96;transform:translate(12px,14px)}
.wb-ghost .lbl{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.wb-plus{margin:auto 8px auto 8px;height:28px;width:28px;flex-shrink:0;border-radius:6px;display:inline-flex;
  align-items:center;justify-content:center;color:var(--muted-foreground)}
.wb-plus:hover{background:var(--accent);color:var(--foreground)}
.wb-body{flex:1;min-height:0;position:relative;display:flex;flex-direction:column;overflow:hidden;background:var(--background)}
.wb-hx{width:4px;cursor:col-resize;background:var(--border);flex-shrink:0}
.wb-hy{height:4px;cursor:row-resize;background:var(--border);flex-shrink:0}
.wb-hx:hover,.wb-hy:hover{background:color-mix(in srgb,var(--accent-foreground) 25%,var(--border))}
.wb-drop{position:absolute;z-index:50;background:rgba(59,130,246,.2);border:2px solid rgba(59,130,246,.5);
  border-radius:4px;pointer-events:none;display:none}
.wb-drop .nl{position:absolute;bottom:8px;left:8px;background:var(--popover);border:1px solid var(--border);
  border-radius:4px;padding:2px 6px;font-size:10px}
body.ade-tab-drag iframe{pointer-events:none}
/* pane title bar(orca 24px・mono 13px)*/
.pt-bar{display:flex;align-items:center;height:24px;min-height:24px;padding:0 8px;gap:6px;
  font-size:13px;font-family:var(--font-mono);color:color-mix(in srgb,var(--foreground) 64%,transparent);
  background:var(--card);border-bottom:1px solid var(--border)}
.pt-bar .t{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pt-bar .acts{margin-left:auto;display:flex;gap:2px;opacity:0;transition:opacity .15s}
.wb-leaf.focus .pt-bar .acts,.pt-bar:hover .acts{opacity:1}
.pt-ib{display:inline-flex;width:20px;height:20px;border-radius:4px;align-items:center;justify-content:center;color:var(--muted-foreground)}
.pt-ib:hover{background:var(--accent);color:var(--foreground)}
.pane-el{flex:1;min-height:0;display:none;flex-direction:column;overflow:hidden}
.pane-el.on{display:flex}
.pane-el iframe{flex:1;border:0;width:100%;min-height:0;background:var(--term-bg)}
/* native chat(orca components/native-chat の写し)*/
.nc-list{flex:1;overflow-y:auto;padding:12px 0}
.nc-inner{max-width:768px;margin:0 auto;padding:0 16px;display:flex;flex-direction:column;gap:10px}
.nc-u{align-self:flex-end;max-width:85%;background:var(--secondary);border-radius:14px;padding:7px 12px;
  font-size:13px;white-space:pre-wrap;word-break:break-word}
.nc-a{font-size:13px;line-height:1.55;white-space:pre-wrap;word-break:break-word}
.nc-tool{display:flex;align-items:center;gap:6px;font-size:11px;color:var(--muted-foreground)}
.nc-tool code{font-family:var(--font-mono);font-size:11px}
.nc-think{font-size:11px;color:var(--muted-foreground);font-style:italic}
.nc-typing{display:flex;gap:4px;padding:4px 0}
.nc-typing i{width:6px;height:6px;border-radius:999px;background:color-mix(in srgb,var(--muted-foreground) 70%,transparent);
  animation:nc-b 1.2s infinite}
.nc-typing i:nth-child(2){animation-delay:.16s}.nc-typing i:nth-child(3){animation-delay:.32s}
@keyframes nc-b{0%,60%,100%{transform:translateY(0)}30%{transform:translateY(-4px)}}
.nc-approval{border-top:1px solid var(--border);background:color-mix(in srgb,var(--muted) 30%,transparent);padding:10px 16px}
.nc-approval .in{max-width:768px;margin:0 auto;display:flex;flex-direction:column;gap:8px}
.nc-approval .ttl{display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600}
.nc-approval .btns{display:flex;flex-wrap:wrap;gap:8px}
.nc-approval .ab{border-radius:8px;padding:5px 12px;font-size:12px;border:1px solid var(--border);background:var(--background)}
.nc-approval .ab.pri{background:var(--primary);color:var(--primary-foreground);border-color:transparent}
.nc-composer{flex-shrink:0;background:var(--background);padding:8px 16px 12px}
.nc-composer .frame{max-width:768px;margin:0 auto;border:1px solid var(--input);background:var(--card);
  border-radius:12px;padding:6px;box-shadow:0 1px 2px rgba(0,0,0,.05)}
.nc-composer .frame:focus-within{border-color:var(--ring);box-shadow:0 0 0 3px color-mix(in srgb,var(--ring) 50%,transparent)}
.nc-composer textarea{width:100%;min-height:48px;max-height:112px;resize:none;border:0;outline:0;background:none;
  font-size:13px;padding:4px 6px}
.nc-composer .row{display:flex;align-items:center;gap:6px;padding:0 2px}
.nc-composer .send{margin-left:auto;width:32px;height:32px;border-radius:999px;background:var(--primary);
  color:var(--primary-foreground);display:inline-flex;align-items:center;justify-content:center}
.nc-composer .send.stop{background:var(--secondary);color:var(--secondary-foreground)}
/* browser / editor */
.br-bar{display:flex;gap:6px;padding:6px 8px;border-bottom:1px solid var(--border);background:var(--card)}
.br-bar input{flex:1;height:26px;border:1px solid var(--input);border-radius:6px;background:var(--background);
  padding:0 8px;font-size:12px;outline:0}
.ed-body{flex:1;overflow:auto;padding:16px 20px;font-size:13px;line-height:1.6}
.ed-body pre{font-family:var(--font-mono);font-size:12px;white-space:pre-wrap;word-break:break-word}
.ed-body h1,.ed-body h2,.ed-body h3{margin:14px 0 6px;line-height:1.3}
.ed-body code{font-family:var(--font-mono);font-size:12px;background:var(--muted);border-radius:4px;padding:1px 4px}
.ed-body pre.blk{background:var(--muted);border-radius:8px;padding:10px 12px;margin:8px 0}
.ed-dirty{color:var(--git-decoration-modified)}
`);

/* ══ layout 木(scope ごとに1本)══ */
function newGid(lay){ lay._n = (lay._n || 0) + 1; return 'g' + lay._n; }
/* ADE はグローバル監視面なのでタブ空間も URL に依らず単一 'ade-lay4:all'(SELKEY と同じ理由)。 */
function layKey(){ return 'lay4:all'; }
A.layout = function(){
  var k = layKey();
  if (!A.layouts[k]){
    try { var saved = JSON.parse(localStorage.getItem('ade-' + k) || 'null'); } catch(e){ saved = null; }
    A.layouts[k] = saved || null;
    if (!A.layouts[k]){
      var lay = {node: null, groups: {}, focus: null, _n: 0};
      var gid = newGid(lay);
      lay.node = {type: 'leaf', groupId: gid};
      lay.groups[gid] = {tabs: [], active: -1};
      lay.focus = gid;
      A.layouts[k] = lay;
    }
  }
  return A.layouts[k];
};
function saveLayout(){
  var k = layKey();
  var lay = A.layouts[k];
  if (!lay) return;
  /* iframe を持つ pane は DOM cache が実体なので、tabs のメタだけ保存 */
  try { localStorage.setItem('ade-' + k, JSON.stringify(lay)); } catch(e){}
}
/* タブの focus/active/木を変えた後の共通後処理 ── active タブに worktree(t.wkey)が紐づいていれば
   A.sel をそれに追従させ、変わった時だけ全面(sidebar/右パネル/statusbar)を描き直す。worktree の無い
   タブ(素の terminal 等)は A.sel を維持。保存は必ず行い、変化が無ければ中央だけ描く。 */
function commitFocus(lay){
  var g = lay.groups[lay.focus];
  var t = g && g.active >= 0 ? g.tabs[g.active] : null;
  var changed = false;
  if (t && t.wkey && t.wkey !== A.sel){ if (A.setSelSilent) A.setSelSilent(t.wkey); changed = true; }
  saveLayout();
  if (changed){ A._sig = ''; A.renderAll(); }
  else A.renderCenter();
}
function eachLeaf(node, fn){
  if (!node) return;
  if (node.type === 'leaf'){ fn(node); return; }
  eachLeaf(node.first, fn); eachLeaf(node.second, fn);
}
function removeLeaf(node, gid){
  if (!node || node.type === 'leaf') return node;
  if (node.first.type === 'leaf' && node.first.groupId === gid) return node.second;
  if (node.second.type === 'leaf' && node.second.groupId === gid) return node.first;
  node.first = removeLeaf(node.first, gid);
  node.second = removeLeaf(node.second, gid);
  return node;
}
function replaceLeaf(node, gid, repl){
  if (!node) return node;
  if (node.type === 'leaf') return node.groupId === gid ? repl : node;
  node.first = replaceLeaf(node.first, gid, repl);
  node.second = replaceLeaf(node.second, gid, repl);
  return node;
}

/* ══ tab 操作 ══ */
var paneCache = {};          // tabId -> body element(iframe を再マウントしない)
A.openTab = function(t, forceNew){
  var lay = A.layout();
  /* 既に同じ実体のタブがあれば選択(handle/type/path で同定)。forceNew=⌘クリックで複製を許す */
  var found = null;
  if (!forceNew) for (var gid in lay.groups){
    lay.groups[gid].tabs.forEach(function(x, i){
      if (x.type === t.type && x.handle === t.handle && x.path === t.path && x.taskId === t.taskId) found = {gid: gid, i: i};
    });
  }
  if (found){
    lay.groups[found.gid].active = found.i; lay.focus = found.gid;
  } else {
    t.id = 't' + Date.now() + Math.floor(Math.random() * 1000);
    var g = lay.groups[lay.focus] || lay.groups[Object.keys(lay.groups)[0]];
    g.tabs.push(t); g.active = g.tabs.length - 1;
  }
  commitFocus(lay);   // active タブの worktree に A.sel を追従
};
function closeTab(lay, gid, i){
  var g = lay.groups[gid];
  var t = g.tabs.splice(i, 1)[0];
  if (t && paneCache[t.id]){ paneCache[t.id].remove(); delete paneCache[t.id]; }
  if (g.active >= g.tabs.length) g.active = g.tabs.length - 1;
  if (!g.tabs.length && Object.keys(lay.groups).length > 1){
    delete lay.groups[gid];
    lay.node = removeLeaf(lay.node, gid);
    if (lay.focus === gid) lay.focus = Object.keys(lay.groups)[0];
  }
  commitFocus(lay);   // 閉じた後に active になったタブの worktree へ追従
}
function splitPane(lay, gid, direction){
  var ngid = newGid(lay);
  lay.groups[ngid] = {tabs: [], active: -1};
  var dir = (direction === 'down' || direction === 'up') ? 'vertical' : 'horizontal';
  var leaf = {type: 'leaf', groupId: gid};
  var nleaf = {type: 'leaf', groupId: ngid};
  var first = (direction === 'up' || direction === 'left') ? nleaf : leaf;
  var second = (direction === 'up' || direction === 'left') ? leaf : nleaf;
  lay.node = replaceLeaf(lay.node, gid, {type: 'split', direction: dir, first: first, second: second, ratio: 0.5});
  lay.focus = ngid;
  return ngid;
}
/* タブを新しい分割ペインへ移す(右クリックメニューの Split ── 2026-07-09 owner「分割の自由度が無い」で
   発覚した実装漏れ: 参照だけあって本体が無かった) */
function moveTabToSplit(lay, gid, i, direction){
  var g = lay.groups[gid];
  var t = g.tabs.splice(i, 1)[0];
  if (!t) return;
  if (g.active >= g.tabs.length) g.active = g.tabs.length - 1;
  var ngid = splitPane(lay, gid, direction);
  lay.groups[ngid].tabs.push(t);
  lay.groups[ngid].active = 0;
  /* 元 group が空になったら畳む(1タブを右に割った時に空ペインを残さない) */
  if (!g.tabs.length && Object.keys(lay.groups).length > 2){
    delete lay.groups[gid];
    lay.node = removeLeaf(lay.node, gid);
  }
  commitFocus(lay);
}
/* sidebar からドラッグした agent を pane 木へ落とす ── 既存タブ DnD の 5ゾーン(center/上下左右)を
   そのまま使う。既にその agent の chat タブがあれば重複作成しない:
     center      → そのタブへ移動(複製しない)
     分割ゾーン  → そのタブを新しい分割ペインへ移す
   無ければ新しい chat タブを開く(insertAt は tab 帯 drop の挿入位置・center のみ有効)。 */
function placeAgentTab(lay, gid, zone, a, insertAt){
  var found = null;
  Object.keys(lay.groups).forEach(function(g){
    lay.groups[g].tabs.forEach(function(x, i){
      if (found == null && x.type === 'chat' && x.handle === a.handle) found = {gid: g, i: i};
    });
  });
  if (a.handle) delete A.unread[a.handle];
  if (found){
    if (zone === 'center'){                        // 既存タブへ(移動も複製もしない)
      lay.groups[found.gid].active = found.i; lay.focus = found.gid;
      commitFocus(lay); return;
    }
    var target = splitPane(lay, gid, zone);        // 分割ゾーン → 既存タブを新ペインへ移す
    var src = lay.groups[found.gid];
    var t2 = src.tabs.splice(found.i, 1)[0];
    lay.groups[target].tabs.push(t2); lay.groups[target].active = lay.groups[target].tabs.length - 1;
    lay.focus = target;
    if (!src.tabs.length && Object.keys(lay.groups).length > 1){
      delete lay.groups[found.gid]; lay.node = removeLeaf(lay.node, found.gid);
    } else if (src.active >= src.tabs.length) src.active = src.tabs.length - 1;
    commitFocus(lay); return;
  }
  var tgt = gid;
  if (zone !== 'center') tgt = splitPane(lay, gid, zone);
  var nt = {type: 'chat', handle: a.handle, title: a.title || a.handle, wkey: a.wkey,
            id: 't' + Date.now() + Math.floor(Math.random() * 1000)};
  var grp = lay.groups[tgt];
  if (insertAt != null && zone === 'center'){ grp.tabs.splice(insertAt, 0, nt); grp.active = insertAt; }
  else { grp.tabs.push(nt); grp.active = grp.tabs.length - 1; }
  lay.focus = tgt;
  commitFocus(lay);
}

/* ══ 中央描画 ══ */
A.renderCenter = function(){
  var c = A.els.center;
  if (A.view !== 'terminal'){ A.renderPage(c); return; }   // 40-pages
  var lay = A.layout();
  /* タブ空間は scope 単一化された ── タブが1枚でもあれば worktree 未選択でも木を描く。
     何も無く選択も無い時だけランディング。 */
  var hasTabs = Object.keys(lay.groups).some(function(g){ return lay.groups[g].tabs.length; });
  if (!hasTabs && !A.sel){ A.renderLanding(c); return; }   // 40-pages
  /* pane cache を退避してから作り直す。DOM から外すと全スクロール位置が 0 に戻るため、
     退避前に位置を要素に記録し(detach 中は 0 しか読めないので接続中のみ更新)、
     再マウント後に復元する ── タブ切替のたび全ペインが頭出しされるのを防ぐ。
     chat のように底に張り付いていた scroller は復元も底へ(幅変化で scrollHeight がずれるため)。 */
  Object.keys(paneCache).forEach(function(id){
    var p = paneCache[id];
    if (!p.isConnected) return;
    p.querySelectorAll('*').forEach(function(n){
      if (n.scrollTop > 0 || n.scrollLeft > 0)
        n._scpos = {top: n.scrollTop, left: n.scrollLeft,
                    bottom: n.scrollHeight - n.scrollTop - n.clientHeight < 80};
      else if (n._scpos) delete n._scpos;   // 明示的に頭まで戻した状態も尊重する
    });
  });
  var stash = document.createDocumentFragment();
  Object.keys(paneCache).forEach(function(id){ if (paneCache[id].parentNode) stash.appendChild(paneCache[id]); });
  c.innerHTML = '';
  var root = el('div', 'wb-root');
  root.appendChild(renderNode(lay, lay.node));
  c.appendChild(root);
  Object.keys(paneCache).forEach(function(id){
    var p = paneCache[id];
    if (!p.isConnected) return;
    p.querySelectorAll('*').forEach(function(n){
      if (!n._scpos) return;
      n.scrollTop = n._scpos.bottom ? n.scrollHeight : n._scpos.top;
      n.scrollLeft = n._scpos.left;
    });
  });
};
function renderNode(lay, node){
  if (node.type === 'leaf') return renderLeaf(lay, node.groupId);
  var box = el('div', 'wb-node');
  box.style.flexDirection = node.direction === 'horizontal' ? 'row' : 'column';
  var f = renderNode(lay, node.first), s = renderNode(lay, node.second);
  var r = node.ratio == null ? 0.5 : node.ratio;
  f.style.flex = r + ' 1 0'; s.style.flex = (1 - r) + ' 1 0';
  var h = el('div', node.direction === 'horizontal' ? 'wb-hx' : 'wb-hy');
  h.addEventListener('mousedown', function(ev){
    ev.preventDefault();
    var rect = box.getBoundingClientRect();
    function mv(e2){
      var ratio = node.direction === 'horizontal' ?
        (e2.clientX - rect.left) / rect.width : (e2.clientY - rect.top) / rect.height;
      node.ratio = Math.max(0.15, Math.min(0.85, ratio));
      f.style.flex = node.ratio + ' 1 0'; s.style.flex = (1 - node.ratio) + ' 1 0';
    }
    function up(){ document.removeEventListener('mousemove', mv); document.removeEventListener('mouseup', up); saveLayout(); }
    document.addEventListener('mousemove', mv); document.addEventListener('mouseup', up);
  });
  box.appendChild(f); box.appendChild(h); box.appendChild(s);
  return box;
}
var TAB_ICON = {terminal: 'square-terminal', chat: 'message-square', browser: 'globe',
                editor: 'file-text', diff: 'git-branch', task: 'list-checks'};

/* ── ドラッグゴースト(orca 写し)──
   native の drag image を透明 gif で潰し、自前の小チップを body 直下に浮かせて
   document の dragover で clientX/Y に追従させる。dragend/drop で必ず片付ける。 */
var _ghost = null;
var GHOST_BLANK = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';
function moveGhost(ev){
  if (!_ghost) return;
  if (ev.clientX || ev.clientY){ _ghost.style.left = ev.clientX + 'px'; _ghost.style.top = ev.clientY + 'px'; }
}
function endGhost(){
  document.removeEventListener('dragover', moveGhost);
  document.removeEventListener('dragend', endGhost);
  document.removeEventListener('drop', endGhost);
  document.body.classList.remove('ade-tab-drag');   // agent ドラッグ(sidebar 発)の後始末もここで
  if (_ghost){ _ghost.remove(); _ghost = null; }
}
/* sidebar の agent 行ドラッグ開始 ── タブ DnD と同じゴースト/ドロップ機構を再利用する入口。
   payload は text/ade-agent(既存タブ移動の text/ade-tab とは別枠)。drop 側で分岐する。 */
A.agentDragStart = function(ev, agent){
  ev.dataTransfer.setData('text/ade-agent', JSON.stringify({handle: agent.handle, title: agent.title, wkey: agent.wkey}));
  ev.dataTransfer.effectAllowed = 'copyMove';
  document.body.classList.add('ade-tab-drag');
  startGhost({type: 'chat', title: agent.title || agent.handle}, ev);
};
/* Explorer のファイル行から pane 木へドラッグ。center を端末に落とせばパス挿入、端ゾーンなら分割して
   editor で開く(20-tabs の 5ゾーンをそのまま使う)。 */
A.fileDragStart = function(ev, file){
  ev.dataTransfer.setData('text/ade-file', JSON.stringify({path: file.path, name: file.name, dir: !!file.dir}));
  ev.dataTransfer.effectAllowed = 'copy';
  document.body.classList.add('ade-tab-drag');
  startGhost({type: file.dir ? 'folder' : 'editor', title: file.name}, ev);
};
/* file drop: center かつ端末なら端末へパス挿入(タブは変えない)。それ以外は editor タブを開く
   (端ゾーンなら splitPane で新ペインに)。dir は editor で開けないので常にパス挿入寄り。 */
function placeFileTab(lay, gid, zone, file){
  var grp = lay.groups[gid];
  var act = grp && grp.active >= 0 ? grp.tabs[grp.active] : null;
  if (zone === 'center' && act && act.type === 'terminal' && act.handle){
    A.insertPath(act.handle, file.path); return;
  }
  if (file.dir){                                  // dir は editor で開けない ── center は端末があれば挿入、無ければ何もしない
    if (act && act.type === 'terminal' && act.handle) A.insertPath(act.handle, file.path);
    return;
  }
  var tgt = gid;
  if (zone !== 'center') tgt = splitPane(lay, gid, zone);
  var nt = {type: 'editor', path: file.path, title: file.name,
            id: 't' + Date.now() + Math.floor(Math.random() * 1000)};
  var g2 = lay.groups[tgt];
  g2.tabs.push(nt); g2.active = g2.tabs.length - 1; lay.focus = tgt;
  commitFocus(lay);
}
function startGhost(t, ev){
  endGhost();
  var g = el('div', 'wb-ghost',
    adeIcon(TAB_ICON[t.type] || 'square-terminal', 12) +
    '<span class="lbl">' + esc(t.title || t.type) + '</span>');
  g.style.left = ev.clientX + 'px'; g.style.top = ev.clientY + 'px';
  document.body.appendChild(g);
  _ghost = g;
  try {
    var img = new Image(); img.src = GHOST_BLANK;
    ev.dataTransfer.setDragImage(img, 0, 0);   // native ゴーストを消す
  } catch(e){}
  document.addEventListener('dragover', moveGhost);
  document.addEventListener('dragend', endGhost);
  document.addEventListener('drop', endGhost);
}

function renderLeaf(lay, gid){
  var g = lay.groups[gid];
  var leaf = el('div', 'wb-leaf ' + (lay.focus === gid ? 'focus' : 'unfocus'));
  leaf.appendChild(el('div', 'wb-band'));
  var strip = el('div', 'wb-strip');
  var tabs = el('div', 'wb-tabs');
  g.tabs.forEach(function(t, i){
    var tb = el('div', 'wb-tab' + (i === g.active ? ' on' : '') + (t.handle && A.unread[t.handle] ? ' attn' : ''));
    tb.draggable = true;
    tb.innerHTML = (t.handle && A.unread[t.handle] ? adeIcon('bell', 12) : adeIcon(TAB_ICON[t.type] || 'square-terminal', 12)) +
      '<span class="lbl" title="' + esc(t.title || '') + '">' + esc(t.title || t.type) + '</span>' +
      '<span class="x" title="Close tab (⌘W)">' + adeIcon('x', 12) + '</span>';
    tb.onclick = function(e2){
      if (e2.target.closest('.x')){ closeTab(lay, gid, i); return; }
      g.active = i; lay.focus = gid;
      if (t.handle) delete A.unread[t.handle];
      commitFocus(lay);   // VSCode 同様: タブを選ぶと右パネルがそのタブの worktree に変わる
    };
    tb.oncontextmenu = function(e2){
      e2.preventDefault();
      A.showMenu(e2, [
        {label: 'Split terminal right', icon: 'panel-right-close', hint: '⌘D', go: function(){ moveTabToSplit(lay, gid, i, 'right'); }},
        {label: 'Split terminal down', icon: 'panel-bottom-close', hint: '⌘⇧D', go: function(){ moveTabToSplit(lay, gid, i, 'down'); }},
        '-',
        {label: 'Close tab', icon: 'x', hint: '⌘W', danger: true, go: function(){ closeTab(lay, gid, i); }},
      ]);
    };
    /* DnD: 並べ替え(同 strip)+ 他 pane へは body drop で */
    tb.addEventListener('dragstart', function(ev){
      ev.dataTransfer.setData('text/ade-tab', JSON.stringify({gid: gid, i: i}));
      ev.dataTransfer.effectAllowed = 'move';
      document.body.classList.add('ade-tab-drag');   // iframe がドラッグイベントを飲むのを止める
      startGhost(t, ev);
      tb.classList.add('dragging');
    });
    tb.addEventListener('dragend', function(){
      tb.classList.remove('dragging'); endGhost();
      document.body.classList.remove('ade-tab-drag');
    });
    tb.addEventListener('dragover', function(ev){
      ev.preventDefault();
      var r = tb.getBoundingClientRect();
      tb.classList.toggle('dragover-l', ev.clientX < r.left + r.width / 2);
      tb.classList.toggle('dragover-r', ev.clientX >= r.left + r.width / 2);
    });
    tb.addEventListener('dragleave', function(){ tb.classList.remove('dragover-l', 'dragover-r'); });
    tb.addEventListener('drop', function(ev){
      ev.preventDefault(); ev.stopPropagation(); endGhost();
      tb.classList.remove('dragover-l', 'dragover-r');
      var before = ev.clientX < tb.getBoundingClientRect().left + tb.offsetWidth / 2;
      var ag = JSON.parse(ev.dataTransfer.getData('text/ade-agent') || 'null');
      if (ag){ placeAgentTab(lay, gid, 'center', ag, i + (before ? 0 : 1)); return; }
      var fl = JSON.parse(ev.dataTransfer.getData('text/ade-file') || 'null');
      if (fl){ placeFileTab(lay, gid, 'center', fl); return; }
      var d = JSON.parse(ev.dataTransfer.getData('text/ade-tab') || 'null'); if (!d) return;
      var src = lay.groups[d.gid]; var t2 = src.tabs.splice(d.i, 1)[0];
      var dst = lay.groups[gid];
      var at = i + (before ? 0 : 1) - (d.gid === gid && d.i < i ? 1 : 0);
      dst.tabs.splice(at, 0, t2); dst.active = at; lay.focus = gid;
      if (!src.tabs.length && d.gid !== gid && Object.keys(lay.groups).length > 1){
        delete lay.groups[d.gid]; lay.node = removeLeaf(lay.node, d.gid);
      } else if (src.active >= src.tabs.length) src.active = src.tabs.length - 1;
      commitFocus(lay);
    });
    tabs.appendChild(tb);
  });
  strip.appendChild(tabs);
  var plus = el('button', 'wb-plus', adeIcon('plus', 14));
  plus.type = 'button'; plus.title = 'New tab';
  plus.onclick = function(){ newTabMenu(plus, lay, gid); };
  strip.appendChild(plus);
  leaf.appendChild(strip);
  var body = el('div', 'wb-body');
  /* drop ゾーン(orca resolveDropZone: 中央=移動 / 端 1/3・上下=分割)*/
  var overlay = el('div', 'wb-drop', '<span class="nl">New split</span>');
  body.appendChild(overlay);
  body.addEventListener('dragover', function(ev){
    ev.preventDefault();
    var z = dropZone(body, ev);
    overlay.style.display = 'block';
    positionOverlay(overlay, body, z);
    overlay.querySelector('.nl').style.display = z === 'center' ? 'none' : '';
  });
  body.addEventListener('dragleave', function(ev){ if (!body.contains(ev.relatedTarget)) overlay.style.display = 'none'; });
  body.addEventListener('drop', function(ev){
    ev.preventDefault(); overlay.style.display = 'none'; endGhost();
    var z = dropZone(body, ev);
    var ag = JSON.parse(ev.dataTransfer.getData('text/ade-agent') || 'null');
    if (ag){ placeAgentTab(lay, gid, z, ag); return; }   // sidebar 発の agent ドロップ
    var fl = JSON.parse(ev.dataTransfer.getData('text/ade-file') || 'null');
    if (fl){ placeFileTab(lay, gid, z, fl); return; }     // Explorer 発のファイルドロップ
    var d = JSON.parse(ev.dataTransfer.getData('text/ade-tab') || 'null'); if (!d) return;
    var src = lay.groups[d.gid]; var t2 = src.tabs.splice(d.i, 1)[0]; if (!t2) return;
    var target = gid;
    if (z !== 'center') target = splitPane(lay, gid, z);
    lay.groups[target].tabs.push(t2);
    lay.groups[target].active = lay.groups[target].tabs.length - 1;
    lay.focus = target;
    if (!src.tabs.length && Object.keys(lay.groups).length > 1){
      delete lay.groups[d.gid]; lay.node = removeLeaf(lay.node, d.gid);
    } else if (src.active >= src.tabs.length) src.active = src.tabs.length - 1;
    commitFocus(lay);
  });
  body.addEventListener('mousedown', function(){
    if (lay.focus !== gid){ lay.focus = gid; commitFocus(lay); }
  });
  var t = g.tabs[g.active];
  if (t) body.appendChild(paneFor(t, lay, gid));
  else body.appendChild(el('div', 'o-empty',
    adeIcon('square-split-vertical', 22) +
    '<div>空のペイン</div><div style="font-size:11px">右上の ＋ で新しいタブ、またはタブをここへドラッグ<br>' +
    'タブの右クリックで Split right / down</div>'));
  leaf.appendChild(body);
  return leaf;
}
function dropZone(body, ev){
  var r = body.getBoundingClientRect();
  var x = (ev.clientX - r.left) / r.width, y = (ev.clientY - r.top) / r.height;
  if (x > .1 && x < .9 && y > .1 && y < .9) return 'center';
  if (x < 1/3) return 'left'; if (x > 2/3) return 'right';
  return y < .5 ? 'up' : 'down';
}
function positionOverlay(ov, body, z){
  var m = {center: [0,0,0,0], left: [0,'50%',0,0], right: ['50%',0,0,0], up: [0,0,0,'50%'], down: [0,0,'50%',0]}[z];
  ov.style.left = m[0]; ov.style.right = m[1]; ov.style.top = m[3] || 0; ov.style.bottom = m[2] || 0;
  if (z === 'up'){ ov.style.top = 0; ov.style.bottom = '50%'; }
  if (z === 'down'){ ov.style.top = '50%'; ov.style.bottom = 0; }
}
function newTabMenu(anchor, lay, gid){
  lay.focus = gid;
  A.showMenu(anchor, [
    {label: 'New Terminal', icon: 'square-terminal', hint: '⌘T', go: function(){ A.newShellTab(); }},
    {label: 'New Browser Tab', icon: 'globe', go: function(){ A.openTab({type: 'browser', url: 'http://localhost:3000', title: 'Browser'}); }},
    {label: 'Open Markdown…', icon: 'file-text', go: function(){
      var p = prompt('開くファイルの絶対パス', (A.sel || '') + '/'); if (p) A.openTab({type: 'editor', path: p, title: p.split('/').pop(), wkey: A.sel});
    }},
    '-',
    {label: 'Diff（この worktree）', icon: 'git-branch', go: function(){ A.openTab({type: 'diff', title: 'Diff', wkey: A.sel}); }},
  ]);
}
A.newShellTab = function(){
  var n = 'sh-' + Math.random().toString(36).slice(2, 7);
  A.openTab({type: 'terminal', shell: n, title: 'zsh', cwd: A.sel});
};

/* ══ pane 中身(cache 付き)══ */
function paneFor(t, lay, gid){
  var p = paneCache[t.id];
  if (!p){
    p = el('div', 'pane-el');
    p.dataset.tid = t.id;
    buildPane(p, t);
    paneCache[t.id] = p;
  }
  document.querySelectorAll('.pane-el.on').forEach(function(x){ if (x !== p) x.classList.remove('on'); });
  p.classList.add('on');
  if (t.type === 'chat') pollChat(p, t);
  if (t.type === 'diff') { if (!p.dataset.loaded){ p.dataset.loaded = '1'; loadDiff(p, t); } }
  return p;
}
function titleBar(t, extra){
  return '<div class="pt-bar"><span class="t">' + esc(t.title || '') + '</span>' +
    '<span class="acts">' + (extra || '') +
    '<button type="button" class="pt-ib" data-pt="split" title="Split Terminal Right">' + adeIcon('square-split-vertical', 13) + '</button>' +
    '</span></div>';
}
function wireTitleBar(p, t){
  var b = p.querySelector('[data-pt="split"]');
  if (b) b.onclick = function(){
    var lay = A.layout();
    for (var gid in lay.groups){
      if (lay.groups[gid].tabs.some(function(x){ return x.id === t.id; })){ splitPane(lay, gid, 'right'); commitFocus(lay); return; }
    }
  };
  var tg = p.querySelector('[data-pt="chatswap"]');
  if (tg) tg.onclick = function(){
    var nt = {type: t.type === 'chat' ? 'terminal' : 'chat', handle: t.handle, title: t.title};
    A.openTab(nt);
  };
}
function buildPane(p, t){
  if (t.type === 'terminal'){
    p.innerHTML = titleBar(t, t.handle ?
      '<button type="button" class="pt-ib" data-pt="chatswap" title="Show chat view">' + adeIcon('message-square', 13) + '</button>' : '');
    wireTitleBar(p, t);
    var name = t.handle ? A.tmuxName(t.handle) : ('ade-' + (t.shell || 'sh'));
    var q = '/api/term?name=' + encodeURIComponent(name) + (t.cwd ? '&cwd=' + encodeURIComponent(t.cwd) : '');
    fetch(q).then(function(r){ return r.json(); }).then(function(j){
      if (j.url){ var f = document.createElement('iframe'); f.src = j.url; p.appendChild(f); }
      else p.appendChild(el('div', 'o-empty', esc(j.error || '端末を確保できない')));
    }).catch(function(){ p.appendChild(el('div', 'o-empty', '端末サーバに届かない')); });
  } else if (t.type === 'chat'){
    p.innerHTML = titleBar(t,
      '<button type="button" class="pt-ib" data-pt="chatswap" title="Show terminal">' + adeIcon('square-terminal', 13) + '</button>') +
      '<div class="nc-list"><div class="nc-inner"></div></div>' +
      '<div class="nc-approval" style="display:none"><div class="in">' +
        '<div class="ttl">' + adeIcon('shield-question', 15) + '<span>Agent needs permission</span></div>' +
        '<div class="btns">' +
          '<button type="button" class="ab pri" data-k="Enter">Allow ↵</button>' +
          '<button type="button" class="ab" data-k="1">1</button>' +
          '<button type="button" class="ab" data-k="2">2</button>' +
          '<button type="button" class="ab" data-k="3">3</button>' +
          '<button type="button" class="ab" data-k="Escape">Deny esc</button>' +
        '</div></div></div>' +
      '<div class="nc-composer"><div class="frame">' +
        '<textarea rows="2" placeholder="Send a message…"></textarea>' +
        '<div class="row">' +
          '<button type="button" class="send" title="Send">' + adeIcon('arrow-up', 15) + '</button>' +
        '</div></div></div>';
    wireTitleBar(p, t);
    p.querySelectorAll('.nc-approval .ab').forEach(function(b){
      b.onclick = function(){ A.sendKeys(t.handle, b.dataset.k); };
    });
    var ta = p.querySelector('textarea');
    var send = p.querySelector('.send');
    function doSend(){
      var v = ta.value.trim();
      if (!v){ return; }
      A.sendText(t.handle, v); ta.value = '';
    }
    send.onclick = function(){
      if (send.classList.contains('stop')) A.interrupt(t.handle); else doSend();
    };
    ta.addEventListener('keydown', function(ev){
      if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing){ ev.preventDefault(); doSend(); }
      if (ev.key === 'Escape'){ A.interrupt(t.handle); }
    });
  } else if (t.type === 'browser'){
    p.innerHTML = '<div class="br-bar">' +
      '<button type="button" class="pt-ib" data-br="reload" title="Reload">' + adeIcon('refresh-cw', 13) + '</button>' +
      '<input value="' + esc(t.url || '') + '" placeholder="http://localhost:…">' +
      '<button type="button" class="pt-ib" data-br="ext" title="外部ブラウザで開く">' + adeIcon('external-link', 13) + '</button></div>';
    var fr = document.createElement('iframe'); p.appendChild(fr);
    var inp = p.querySelector('input');
    function go(){ t.url = inp.value; fr.src = inp.value; saveLayout(); }
    inp.addEventListener('keydown', function(ev){ if (ev.key === 'Enter') go(); });
    p.querySelector('[data-br="reload"]').onclick = go;
    p.querySelector('[data-br="ext"]').onclick = function(){ window.open(inp.value, '_blank'); };
    if (t.url) fr.src = t.url;
  } else if (t.type === 'editor'){
    p.innerHTML = titleBar(t) + '<div class="ed-body"><div class="o-empty">読み込み中…</div></div>';
    wireTitleBar(p, t);
    fetch('/api/file?path=' + encodeURIComponent(t.path)).then(function(r){ return r.json(); }).then(function(j){
      var body = p.querySelector('.ed-body');
      if (j.error){ body.innerHTML = '<div class="o-empty">' + esc(j.error) + '</div>'; return; }
      buildEditor(p, body, t, j.content || '');
    });
  } else if (t.type === 'diff'){
    p.innerHTML = titleBar(t) + '<div class="dv-root" style="flex:1;overflow:auto"></div>';
    wireTitleBar(p, t);
  } else if (t.type === 'task'){
    p.innerHTML = titleBar(t) + '<div class="tk-root" style="flex:1;overflow:auto;padding:16px"></div>';
    wireTitleBar(p, t);
    if (A.renderTaskDetail) A.renderTaskDetail(p.querySelector('.tk-root'), t.taskId);
  }
}

/* ── chat: transcript 3秒ポーリング(表示中のみ)── */
function pollChat(p, t){
  if (p.dataset.polling) return;
  p.dataset.polling = '1';
  (function tick(){
    if (!p.classList.contains('on') || !A.visible()){ delete p.dataset.polling; return; }
    fetch('/api/ade/transcript?handle=' + encodeURIComponent(t.handle)).then(function(r){ return r.json(); }).then(function(j){
      var inner = p.querySelector('.nc-inner');
      var list = p.querySelector('.nc-list');
      if (!inner) return;
      var atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 80;
      var h = '';
      (j.events || []).forEach(function(ev){
        if (ev.kind === 'user') h += '<div class="nc-u">' + esc(ev.text || '') + '</div>';
        else if (ev.kind === 'assistant') h += '<div class="nc-a">' + esc(ev.text || '') + '</div>';
        else if (ev.kind === 'thinking') h += '<div class="nc-think">Thinking…</div>';
        else if (ev.kind === 'tool'){
          var label = ev.name === 'Bash' ? 'Ran shell' : (ev.name === 'Edit' || ev.name === 'Write' ? 'Update' : ev.name);
          h += '<div class="nc-tool">' + adeIcon('wrench', 11) + '<code>' + esc(label) + '</code><span>' + esc(ev.detail || '') + '</span>' +
            (ev.ok === false ? '<span style="color:var(--destructive)">✗</span>' : '') + '</div>';
        }
      });
      var st = j.state || 'idle';
      if (st === 'working') h += '<div class="nc-typing"><i></i><i></i><i></i></div>';
      if (!h) h = '<div class="o-empty">' + adeIcon('message-square', 24) + '<div>Start a chat with the agent</div>' +
        '<div style="font-size:11px">Ask the agent to inspect code, explain output, or make a change.</div></div>';
      /* 差分がある時だけ入れ替える ── 3秒ごとの総入れ替えはチカチカ+スクロール喪失の原因
         (owner 2026-07-09 朝)。読んでいる途中(atBottom でない)はスクロール位置を保存して戻す。 */
      if (h !== p._ncLast){
        p._ncLast = h;
        var keep = list.scrollTop;
        inner.innerHTML = h;
        if (atBottom) list.scrollTop = list.scrollHeight;
        else list.scrollTop = keep;
      }
      p.querySelector('.nc-approval').style.display = st === 'permission' ? '' : 'none';
      var send = p.querySelector('.send');
      send.classList.toggle('stop', st === 'working');
      send.innerHTML = st === 'working' ? adeIcon('square', 13) : adeIcon('arrow-up', 15);
      send.title = st === 'working' ? 'Stop the agent' : 'Send';
    }).catch(function(){});
    setTimeout(tick, 3000);
  })();
}

/* ── editor(md render / code + ⌘S 保存)── */
function buildEditor(p, body, t, content){
  var isMd = /\.md$/i.test(t.path || '');
  var mode = isMd ? 'view' : 'code';
  var orig = content;
  function render(){
    if (mode === 'view'){ body.innerHTML = mdHtml(content); }
    else {
      body.innerHTML = '';
      var ta = document.createElement('textarea');
      ta.style.cssText = 'flex:1;width:100%;height:100%;border:0;outline:0;background:var(--editor-surface);' +
        'color:var(--foreground);font-family:var(--font-mono);font-size:12px;line-height:1.5;padding:12px;resize:none';
      ta.value = content;
      ta.addEventListener('input', function(){ content = ta.value; markDirty(); });
      ta.addEventListener('keydown', function(ev){
        if ((ev.metaKey || ev.ctrlKey) && ev.key === 's'){
          ev.preventDefault();
          A.apiPost('file', {op: 'write', path: t.path, content: content}).then(function(j){
            if (j.error) alert(j.error); else { orig = content; markDirty(); }
          });
        }
      });
      body.style.display = 'flex'; body.style.padding = '0';
      body.appendChild(ta);
    }
  }
  function markDirty(){
    var tt = p.querySelector('.pt-bar .t');
    tt.innerHTML = esc(t.title) + (content !== orig ? ' <span class="ed-dirty">M</span>' : '');
  }
  /* title bar に view/code トグル */
  var acts = p.querySelector('.pt-bar .acts');
  var tg = el('button', 'pt-ib', adeIcon('eye', 13));
  tg.type = 'button'; tg.title = 'view/code 切替(⌘S で保存)';
  tg.onclick = function(){ mode = mode === 'view' ? 'code' : 'view'; body.style.padding = mode === 'view' ? '16px 20px' : '0'; render(); };
  acts.insertBefore(tg, acts.firstChild);
  render();
}
function mdHtml(src){
  var out = [], inCode = false, code = [];
  String(src).split('\n').forEach(function(l){
    if (/^```/.test(l)){
      if (inCode){ out.push('<pre class="blk">' + esc(code.join('\n')) + '</pre>'); code = []; }
      inCode = !inCode; return;
    }
    if (inCode){ code.push(l); return; }
    var m;
    if ((m = l.match(/^(#{1,4})\s+(.*)/))) out.push('<h' + m[1].length + '>' + inline(m[2]) + '</h' + m[1].length + '>');
    else if (/^\s*[-*]\s+/.test(l)) out.push('<div>• ' + inline(l.replace(/^\s*[-*]\s+/, '')) + '</div>');
    else if (l.trim() === '') out.push('<div style="height:8px"></div>');
    else out.push('<div>' + inline(l) + '</div>');
  });
  if (code.length) out.push('<pre class="blk">' + esc(code.join('\n')) + '</pre>');
  return out.join('');
  function inline(s){ return esc(s).replace(/`([^`]+)`/g, '<code>$1</code>'); }
}

/* ── diff pane: 30-rightbar の renderDiffView を worktree 全体に対して使う ── */
function loadDiff(p, t){
  var root = p.querySelector('.dv-root');
  if (A.renderDiffView) A.renderDiffView(root, {worktreePath: t.wkey || A.sel});
  else root.innerHTML = '<div class="o-empty">diff モジュール未ロード</div>';
}

/* ══ キーボード(orca keybindings の主要部)══ */
A.installKeys = function(){
  document.addEventListener('keydown', function(ev){
    if (!A.visible()) return;
    var mod = ev.metaKey || ev.ctrlKey;
    if (!mod) return;
    var lay = A.view === 'terminal' ? A.layout() : null;   // タブ空間は scope 単一 ── A.sel 無しでも木はある
    if (ev.key === 'j'){ ev.preventDefault(); A.openPalette(); }
    else if (ev.key === 'b'){ ev.preventDefault(); document.getElementById('oSbToggle').click(); }
    else if (ev.key === 't' && lay){ ev.preventDefault(); A.newShellTab(); }
    else if (ev.key === 'w' && lay){
      var g = lay.groups[lay.focus];
      if (g && g.active >= 0){ ev.preventDefault(); closeTab(lay, lay.focus, g.active); }
    }
    else if (ev.key === 'd' && lay){
      ev.preventDefault(); splitPane(lay, lay.focus, ev.shiftKey ? 'down' : 'right'); commitFocus(lay);
    }
    else if ((ev.key === ']' || ev.key === '[') && lay){
      ev.preventDefault();
      var gids = []; eachLeaf(lay.node, function(n){ gids.push(n.groupId); });
      var idx = gids.indexOf(lay.focus);
      lay.focus = gids[(idx + (ev.key === ']' ? 1 : gids.length - 1)) % gids.length];
      commitFocus(lay);
    }
    else if (/^[1-9]$/.test(ev.key) && lay && ev.ctrlKey){
      var g2 = lay.groups[lay.focus];
      var n2 = parseInt(ev.key, 10) - 1;
      if (g2 && g2.tabs[n2]){ ev.preventDefault(); g2.active = n2; commitFocus(lay); }
    }
  });
};
var esc = A.esc, el = A.el;
})();
