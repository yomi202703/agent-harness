// ivy strike-layer — 刺し層の canonical(単一ソース)。gen=3
// 焼き時(ivy/scripts/rebake.py)/配信時(ivy/templates/ivy-serve.py)に
// <!-- ivy:strike-layer gen=N --> マーカー内へインライン展開される。手写しコピーは禁止。
// gen=3: lavish-axi 配信下では沈黙(注記面は lavish SDK が持つ・(c) 決着 2026-07-08)+
//        送信成功時に入力欄を空にする(畳んだ刺しの復活防止・bugs/2026-07-08_folded-strike-resent-from-browser-state.md)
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
      if (m) (st.rows[m[1]] = st.rows[m[1]] || {}).note = m[2];
    });
    return st;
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
      state[key] = {note: st.rows[key].note};
      var el = null;
      try { el = document.querySelector('[data-k="' + key.replace(/"/g, '\\"') + '"]'); } catch (e) {}
      if (el) openUI(el, key, false);   // 要素に紐づかない指しも state に残り、送信で消えない
    });
    document.addEventListener('click', function(e){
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
      if (n) out.push('- [' + key + '] メモ: ' + n);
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
        s.note = '';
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
})();
