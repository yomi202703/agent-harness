// ivy strike-layer — 刺し層の canonical(単一ソース)。gen=4
// 焼き時(ivy/scripts/rebake.py)/配信時(ivy/templates/ivy-serve.py)に
// <!-- ivy:strike-layer gen=N --> マーカー内へインライン展開される。手写しコピーは禁止。
// gen=3: lavish-axi 配信下では沈黙+送信成功時に入力欄クリア(復活防止)
// gen=4: lavish 代替の自前化(2026-07-08 夜間 yolo v2)──
//        text-range 刺し(選択文字列+range anchor)/ layout 監査(overflow・clipped-text →
//        /api/layoutreport・strikes と混ぜない)/ live reload(SSE /api/viewevents・scroll 復元)。
//        selector 生成・range anchor・監査判定は lavish-axi(MIT, Copyright (c) 2026 Kun Chen)からの移植。
// genre 差は <main> の data 属性で渡す ── コード分岐・派生コピーを持たない:
//   data-strike-header  strikes 先頭行(既定: logic 図向け)
//   data-sent-msg       送信成功メッセージ(既定: 「直す」)
//   data-serve-cmd      復旧手順に埋める serve コマンド(既定: sh .lavish/serve.sh)
//   data-strike-alt     "1" = ⌥クリックの時だけ刺し欄を開く(通常クリックが操作のアプリ面用)
//   data-strike-float   "1" = 自由記述を浮きパネル(free-wrap+✎トグル)にする(アプリ面用)
(function(){
  var main = document.querySelector('main[data-strikes]');
  if (!main) return;                               // data-strikes を剥がした凍結ページは沈黙のまま
  var src = main.getAttribute('data-strikes');
  if (!src || src.charAt(0) === '(') return; // プレースホルダ未差し替え
  if (window.lavish) return;                 // lavish-axi 配信下 ── 注記面は lavish SDK が持つ。二重層にしない
  var P = {
    header: main.getAttribute('data-strike-header') || '# 刺し — この図への刺し(AI は起きた時に読み、ソースと突き合わせて view に畳み、空にする)',
    sent: main.getAttribute('data-sent-msg') || '送信した — agent が起きて直す。ページが変わったら Cmd-R',
    serve: main.getAttribute('data-serve-cmd') || 'sh ~/.claude/skills/ivy/.ivy/serve.sh',
    alt: main.getAttribute('data-strike-alt') === '1',
    float: main.getAttribute('data-strike-float') === '1'
  };
  function dead(msg){                              // poll 不能の明示警告 — 小バッジだけで無音に落ちない
    var d = document.querySelector('.poll-dead');
    if (!d) { d = document.createElement('div'); d.className = 'poll-dead'; document.body.prepend(d); }
    d.textContent = '⚠ poll 不能 — ' + msg;
  }
  if (location.protocol !== 'http:' && location.protocol !== 'https:') {
    dead('file:// で開いている。repo で ' + P.serve + ' を実行し、localhost から開き直すと送信できる');
    return;
  }
  var DKEY = 'anno-draft:' + location.pathname;
  var badge = document.createElement('div');
  badge.className = 'strike-save';
  badge.style.display = 'none';                    // 常設文言は出さない — 送信の結果だけ知らせる
  document.body.appendChild(badge);
  var baseSha = null, freeTa = null, state = {};   // state[key] = {note, ui}

  // ivy workbench の一括連携: 'ivy:send' を受けたら、書いたものがある時だけ送信(空撃ちで watcher を起こさない)
  window.addEventListener('message', function(ev){
    if (ev.data !== 'ivy:send') return;
    var has = freeTa && freeTa.value.trim();
    if (!has) {
      Object.keys(state).some(function(k){
        var s = state[k];
        var n = s.ui ? s.ui.noteEl.value.trim() : (s.note || '');
        if (n) { has = true; return true; }
        return false;
      });
    }
    if (has) doSave();
  });

  fetch('/file?src=' + encodeURIComponent(src))
    .then(function(r){ if (!r.ok) throw r.status; return r.json(); })
    .then(function(j){ baseSha = j.sha; init(parse(j.content)); })
    .catch(function(st){
      if (window.lavish) return;             // SDK 注入がこの IIFE より遅れた場合の再検知 ── lavish 下では警告も出さない
      badge.textContent = '保存サーバー停止中 — 読むだけ'; badge.classList.add('off'); badge.style.display = '';
      dead(st === 404
        ? 'strikes ファイル(' + src + ')が読めない(404)。空 strikes の焼き忘れか、serve の cwd がずれている。' + P.serve + ' で立て直す'
        : '保存サーバーに届かない。repo で ' + P.serve + ' を実行してから開き直す');
    });

  function parse(text){
    var st = {rows: {}, free: ''};
    var parts = text.split(/^## 自由記述\s*$/m);
    if (parts.length > 1) st.free = parts[1].replace(/^\n/, '').trim();
    parts[0].split('\n').forEach(function(line){
      var m = line.match(/^- \[(.+?)\] メモ: (.*)$/);
      if (!m) return;
      var note = m[2], range = null;
      var m2 = note.match(/^(.*?)\s*⟦(.*)⟧\s*$/);   // text-range の機械部(serialize と対)
      if (m2) { note = m2[1]; range = m2[2]; }
      st.rows[m[1]] = {note: note, range: range};
    });
    return st;
  }

  /* ── selector / range anchor(lavish-axi artifact-sdk.js からの移植・MIT)── */
  function cssSelector(el){
    if (!el || !el.tagName) return '';
    var parts = [], node = el;
    while (node && node.nodeType === 1 && parts.length < 5) {
      var part = node.tagName.toLowerCase();
      if (node.id) { parts.unshift(part + '#' + CSS.escape(node.id)); break; }
      var parent = node.parentElement;
      if (parent) {
        var same = Array.prototype.filter.call(parent.children, function(x){ return x.tagName === node.tagName; });
        if (same.length > 1) part += ':nth-of-type(' + (same.indexOf(node) + 1) + ')';
      }
      parts.unshift(part);
      node = parent;
    }
    return parts.join(' > ');
  }
  function closestElement(node){
    if (!node) return document.body;
    if (node.nodeType === 1) return node;
    return node.parentElement || document.body;
  }
  function nodePath(node, root){
    var path = [], current = node;
    while (current && current !== root) {
      var p = current.parentNode;
      if (!p) break;
      path.unshift(Array.prototype.indexOf.call(p.childNodes, current));
      current = p;
    }
    return path;
  }
  function rangeBoundary(node, offset){
    var el = closestElement(node);
    return {selector: cssSelector(el), path: nodePath(node, el), offset: Number(offset) || 0};
  }
  function textSelectionContext(selection){
    if (!selection || selection.rangeCount === 0) return null;
    var range = selection.getRangeAt(0);
    var text = selection.toString().trim().replace(/\s+/g, ' ');
    if (range.collapsed || !text) return null;
    var ancestor = closestElement(range.commonAncestorContainer);
    if (ancestor.closest && ancestor.closest('.anno-ui, input, textarea, button, select')) return null;
    return {
      text: text,
      element: ancestor,
      target: {type: 'text-range', text: text, selector: cssSelector(ancestor),
               start: rangeBoundary(range.startContainer, range.startOffset),
               end: rangeBoundary(range.endContainer, range.endOffset)}
    };
  }
  function draft(){
    var d = {rows: {}, free: freeTa ? freeTa.value : ''};
    Object.keys(state).forEach(function(k){
      var s = state[k];
      var n = s.ui ? s.ui.noteEl.value : (s.note || '');
      if (n && n.trim()) d.rows[k] = n;
    });
    try { localStorage.setItem(DKEY, JSON.stringify(d)); } catch (e) {}
  }
  function keyFor(el){
    var kEl = el.closest('[data-k]');
    if (kEl) return {key: kEl.getAttribute('data-k'), host: kEl};
    var host = el.closest('div,p,li,h1,h2,footer,header,span,pre,details') || el;
    var txt = (host.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 24);
    return {key: '任意:' + (txt || host.tagName), host: host};
  }
  function openUI(host, key, focus){
    var s = state[key] = state[key] || {};
    if (s.ui) { s.ui.box.style.display = s.ui.box.style.display === 'none' ? '' : 'none'; return; }
    var box = document.createElement('div'); box.className = 'anno-ui';
    var note = document.createElement('input'); note.className = 'snote';
    note.placeholder = '答え / 一言(' + key + ')'; note.value = s.note || '';
    box.appendChild(note);
    if (host.appendChild) host.appendChild(box);
    s.ui = {box: box, noteEl: note};
    note.addEventListener('input', draft);
    box.addEventListener('click', function(e){ e.stopPropagation(); });
    if (focus) note.focus();
  }
  function init(st){
    document.body.classList.add('anno');
    var saved = null;
    try { saved = JSON.parse(localStorage.getItem(DKEY) || 'null'); } catch (e) {}
    if (saved) {
      Object.keys(saved.rows || {}).forEach(function(k){
        st.rows[k] = st.rows[k] || {};
        if (!st.rows[k].note) st.rows[k].note = saved.rows[k];
      });
      if (!st.free && saved.free) st.free = saved.free;
    }
    Object.keys(st.rows).forEach(function(key){
      state[key] = {note: st.rows[key].note, range: st.rows[key].range};
      var el = null;
      try { el = document.querySelector('[data-k="' + key.replace(/"/g, '\\"') + '"]'); } catch (e) {}
      if (el) openUI(el, key, false);   // 要素に紐づかない指しも state に残り、送信で消えない
    });
    var ignoreNextClick = false;        // 選択刺しの mouseup 直後の click を1回だけ握り潰す(lavish の共存パターン)
    document.addEventListener('mouseup', function(e){
      if (P.alt && !e.altKey) return;
      if (e.target.closest && e.target.closest('a, button, input, textarea, .anno-ui, summary')) return;
      var ctx = textSelectionContext(window.getSelection());
      if (!ctx) return;
      ignoreNextClick = true;
      var key = '文:' + ctx.text.slice(0, 40);
      var s = state[key] = state[key] || {};
      s.range = JSON.stringify(ctx.target);
      openUI(ctx.element, key, true);
    });
    document.addEventListener('click', function(e){
      if (ignoreNextClick) { ignoreNextClick = false; return; }
      if (P.alt && !e.altKey) return;
      if (e.target.closest('a, button, input, textarea, .anno-ui, summary')) return;
      var t = keyFor(e.target);
      openUI(t.host, t.key, true);
    });
    var h = document.createElement('h2');
    h.textContent = '自由記述';
    freeTa = document.createElement('textarea'); freeTa.className = 'sfree'; freeTa.value = st.free;
    freeTa.addEventListener('input', draft);
    if (P.float) {
      // アプリ面: 常設の帯でなく浮きパネルに畳む(✎ トグルで開閉、下書きがあれば開いて復元)
      var wrap = document.createElement('div'); wrap.className = 'free-wrap';
      wrap.appendChild(h); wrap.appendChild(freeTa); main.appendChild(wrap);
      if (st.free) wrap.classList.add('show');
      var ft = document.createElement('button');
      ft.type = 'button'; ft.className = 'free-toggle'; ft.textContent = '✎ 自由記述';
      ft.addEventListener('click', function(){ wrap.classList.toggle('show'); });
      document.body.appendChild(ft);
    } else {
      main.appendChild(h); main.appendChild(freeTa);
    }
    var send = document.createElement('button');
    send.type = 'button'; send.className = 'send'; send.textContent = '送信 ↩';
    send.addEventListener('click', doSave);
    document.body.appendChild(send);
  }
  function serialize(){
    var out = [P.header];
    Object.keys(state).forEach(function(key){
      var s = state[key];
      var n = s.ui ? s.ui.noteEl.value.trim() : (s.note || '');
      if (n) out.push('- [' + key + '] メモ: ' + n + (s.range ? ' ⟦' + s.range + '⟧' : ''));
    });
    out.push('## 自由記述');
    out.push(freeTa.value.trim());
    return out.join('\n') + '\n';
  }
  function flash(msg, bad){
    badge.textContent = msg; badge.classList.toggle('off', !!bad); badge.style.display = '';
  }
  async function doSave(){
    var r = null;
    try {
      r = await fetch('/save', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({src: src, base_sha: baseSha, content: serialize()})});
    } catch (e2) {}
    if (r && r.ok) {
      baseSha = (await r.json()).sha;
      try { localStorage.removeItem(DKEY); } catch (e3) {}
      var d = document.querySelector('.poll-dead'); if (d) d.remove();
      // 送った=手元から出た ── 入力欄と state を空にする(畳んだ刺しが次の送信で復活するのを防ぐ)
      Object.keys(state).forEach(function(k){
        var s = state[k];
        s.note = ''; s.range = null;
        if (s.ui) s.ui.noteEl.value = '';
      });
      if (freeTa) freeTa.value = '';
      // ivy workbench 内なら親へ通知 ── 親が自由記述(workbench の刺し)を同時に流す
      try { if (window.parent !== window) window.parent.postMessage('ivy:sent', '*'); } catch (e4) {}
      flash(P.sent);
    }
    else if (r && r.status === 409) { flash('送信拒否 — ファイルが別の場所で変わっている。再読込して', true); }
    else {
      flash('送信失敗 — サーバーに届かない', true);
      dead('送信がサーバーに届かない。serve が落ちている。' + P.serve + ' で立て直して再送(入力は下書きとして自動保持済み)');
    }
  }

  /* ── live reload(SSE /api/viewevents・gen=4)── agent が畳んだら手を触れずに新しい版が出る。
     scroll は sessionStorage で復元。lavish 配信下はここに来ない(冒頭で沈黙済み)。 */
  var VIEW_NAME = location.pathname.replace(/^\//, '').split('?')[0];
  try {
    var sc = JSON.parse(sessionStorage.getItem('ivy-scroll:' + VIEW_NAME) || 'null');
    if (sc) window.scrollTo(sc.x || 0, sc.y || 0);
  } catch (eR) {}
  try {
    var es = new EventSource('/api/viewevents?name=' + encodeURIComponent(VIEW_NAME));
    es.addEventListener('reload', function(){
      try { sessionStorage.setItem('ivy-scroll:' + VIEW_NAME, JSON.stringify({x: window.scrollX, y: window.scrollY})); } catch (eS) {}
      location.reload();
    });
  } catch (eE) {}

  /* ── layout 監査(gen=4・lavish artifact-sdk の縮退移植: page/element overflow・clipped-text。
     overlapping-text は v1 で見送り)── 所見は /api/layoutreport へ(strikes と混ぜない)。
     error があればページ上部に黄バナー。同一所見の再送はしない(signature)。 */
  var AUDIT_EPS = 1, AUDIT_ERR_PX = 4, lastAuditSig = null;
  function isScroller(el){
    var o = getComputedStyle(el).overflowX;
    return o === 'auto' || o === 'scroll';
  }
  function auditLayout(){
    var findings = [], seen = {};
    var vw = document.documentElement.clientWidth;
    var pageOver = document.documentElement.scrollWidth - vw;
    if (pageOver > AUDIT_EPS) {
      findings.push({selector: 'html', kind: 'page-horizontal-overflow', overflowPx: Math.round(pageOver * 10) / 10,
                     viewportWidth: vw, severity: pageOver > AUDIT_ERR_PX ? 'error' : 'warning'});
    }
    var els = document.querySelectorAll('body *');
    for (var i = 0; i < els.length && i < 800; i++) {
      var el = els[i];
      if (el.closest && el.closest('.anno-ui, .strike-save, .send, .poll-dead, .free-wrap')) continue;
      var cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') continue;
      var r = el.getBoundingClientRect();
      if (r.width * r.height <= 0) continue;
      var hasText = (el.innerText || '').trim().length > 0;
      var truncated = cs.textOverflow === 'ellipsis' || parseInt(cs.webkitLineClamp) > 0;
      // 水平
      var hx = el.scrollWidth - el.clientWidth;
      if (el.clientWidth > 0 && hx > AUDIT_EPS && !isScroller(el)) {
        var node = el.parentElement, inScroller = false;
        while (node && node !== document.body) { if (isScroller(node)) { inScroller = true; break; } node = node.parentElement; }
        if (!inScroller) {
          var clips = hasText && (cs.overflowX === 'hidden' || cs.overflowX === 'clip') && !truncated;
          var kind = clips ? 'clipped-text' : 'element-scroll-overflow';
          var k = kind + ':' + cssSelector(el);
          if (!seen[k]) {
            seen[k] = 1;
            findings.push({selector: cssSelector(el), kind: kind, overflowPx: Math.round(hx * 10) / 10,
                           viewportWidth: vw, severity: clips || hx > AUDIT_ERR_PX ? 'error' : 'warning'});
          }
        }
      }
      // 垂直(clipped-text のみ・スクロール可能は意図とみなす)
      var vy = el.scrollHeight - el.clientHeight;
      var oy = cs.overflowY;
      if (el.clientHeight > 0 && vy > AUDIT_EPS && hasText && !truncated && (oy === 'hidden' || oy === 'clip')) {
        var k2 = 'clipped-text:' + cssSelector(el);
        if (!seen[k2]) {
          seen[k2] = 1;
          findings.push({selector: cssSelector(el), kind: 'clipped-text', overflowPx: Math.round(vy * 10) / 10,
                         viewportWidth: vw, severity: 'error'});
        }
      }
    }
    return findings;
  }
  function runAudit(){
    var findings = auditLayout();
    var sig = JSON.stringify(findings);
    if (sig === lastAuditSig) return;
    lastAuditSig = sig;
    var errs = findings.filter(function(f){ return f.severity === 'error'; });
    var b = document.getElementById('ivy-layout-banner');
    if (errs.length) {
      if (!b) {
        b = document.createElement('div');
        b.id = 'ivy-layout-banner';
        b.style.cssText = 'position:sticky;top:0;z-index:98;background:#fff8e6;color:#8a6d1a;border-bottom:1px solid #efd98a;font-size:12px;padding:6px 24px;cursor:pointer';
        b.title = 'クリックで消す';
        b.addEventListener('click', function(){ b.remove(); });
        document.body.prepend(b);
      }
      b.textContent = '⚠ layout: ' + errs.length + ' 件(' + errs[0].kind + ' 等)── agent へ報告済み';
    } else if (b) { b.remove(); }
    fetch('/api/layoutreport', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name: VIEW_NAME, findings: findings})}).catch(function(){});
  }
  function scheduleAudit(){
    (document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve())
      .catch(function(){})
      .then(function(){
        requestAnimationFrame(function(){ requestAnimationFrame(runAudit); });
      });
  }
  scheduleAudit();
  window.addEventListener('load', scheduleAudit, {once: true});
  var auditRz = 0;
  window.addEventListener('resize', function(){
    clearTimeout(auditRz);
    auditRz = setTimeout(scheduleAudit, 300);
  }, {passive: true});
})();
