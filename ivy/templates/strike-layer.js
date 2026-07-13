// ivy strike-layer — 刺し層の canonical(単一ソース)。gen=15
// gen=15(owner 刺し 2026-07-11「md や左バーでの刺しが Conversation のほうに届かないから送信できない」):
//        APP_FACE(workbench 本体)の刺しの送信先を workbench.strikes.md → 殻の Conversation に一本化。
//        左下 pill バーは queue 表示のまま、送信は Conversation(選んだ repo の agent-chat)へ相乗り ──
//        刺し+自由文を1通で送る。口 = window.ivyStrikeList/ivyStrikeRemove/ivyStrikeClear と
//        'ivy:strikes-changed'/'ivy:strike-send' イベント。殻が window.__ivyConversationSink を立てる。
// gen=14(owner 刺し 2026-07-09「html を切り替えると Conversation が消える。横断的に刺したいので
//        全 html に対応してほしい」): Conversation を view ごとの <view>.chat.md から repo 1枚の
//        agent-chat.md(strikes と同じディレクトリ)に一本化 ── どの view でも同じ会話が続く。
//        送信した自由記述は /api/chatappend で 'you' として同ログへ追記(strikes には従来どおり入る)。
// 焼き時(ivy/scripts/rebake.py)/配信時(ivy/templates/ivy-serve.py)に
// <!-- ivy:strike-layer gen=N --> マーカー内へインライン展開される。手写しコピーは禁止。
// gen=13(owner 刺し 2026-07-09「treeを潰す感じではなく上にかぶるような感じの方が良い」):
//        Conversation パネルを本文を押しのける形(body margin-right)から、本文の上に浮く
//        overlay(影付き)に変更 ── 画面を最大限使える。
//        同時に owner 2026-07-09「謎の左下の添付機能削除が優先。そこに添付することはない」──
//        app 面(workbench)の pill への添付経路(📎/カード D&D/window.ivyUploadToPill)を全廃。
//        view 内 Conversation の composer 添付は別物で存続。
// gen=12(owner 刺し 2026-07-08「スクロールバーが一番右で操作しづらい」): 上部バーの逃げを
//        margin-top → padding-top+border-box に変更 ── view 側が body{height:100vh;overflow:hidden}+
//        main スクロールの「本文右肩スクロールバー」型を採れるように(バー分のはみ出しを消す)。
// gen=11(owner 刺し 2026-07-08「実ファイルを左側で開けるように。リンク設計は全範囲適用」):
//        view 内の data-open="絶対パス" 要素のクリック → 親 workbench にファイルを開かせる
//        (postMessage {ivy:'open'})。直接開き(親なし)は /api/open(OS アプリ)へ fallback。
//        view を焼く側の作法: ファイル参照(通話ID・ソース名等)には data-open を付ける。
// gen=10(owner 刺し 2026-07-08): 「問い N」チップをクリックで次の開いた問いへ順に飛ぶ(flash 付き)・
//        pill クリックで刺し先へ飛ぶ・「刺し M」は開いた問いへの刺しだけを数える
//        (別の場所への刺しで増えるのは微妙、の是正)。
// gen=9(owner 決定 2026-07-08): 自由記述を完全退役 ── 紐づかない話は Conversation・添付は pill
//        (どこに落としても/📎/カード D&D)・送信は左下 pill バー。範囲選択→⌥クリックで選択全文を刺す。
//        lv-bar に「問い N・刺し M」カウント。外部から刺しを積む口 = window.ivyQueueStrike/ivyUploadToPill。
// gen=8(owner 刺し 2026-07-08「repo の file 表示のところも lavish の box に」): app 面(workbench)の
//        ⌥クリックを inline 小欄 → lavish カード+queue pill に置換。トリガは ⌥ のまま
//        (workbench は操作面 ── hover 支配は自前 UI と喧嘩するので document view と違えている)。
// gen=7(owner 刺し 2026-07-08): IME 変換確定の Enter を queue と誤認しない(isComposing)・
//        composer(lvFree)へのファイル D&D = /api/upload して参照を挿入・⌘Enter で Send to Agent。
// gen=6: Conversation パネルを閉じられるように(owner 刺し 2026-07-08「閉じれる元の状態のほうがよい」)──
//        lv-bar の 💬 トグル・狭幅(<900px)は既定閉・localStorage 持続・Queue で自動開。
//        chat の clear(/api/chatclear ── archive へ退避して空に)。
// gen=5: lavish chrome の完全移植(owner 指示 2026-07-08「lavish の操作画面を完全移植・ivy は html の型程度」)──
//        上部バー(Annotate/Explore トグル ⌘I)・hover 黄 outline・注記カード(textarea+Queue)・
//        text-range の黄 highlight・queue pill・右 Conversation パネル(bubble+composer+Send to Agent)・
//        presence バナー(waiting/listening/working)。transport は ivy の truth(strikes md+watcher+/save)に写像。
//        app 面(data-strike-alt/float)は従来の最小層を維持(workbench 自身が壊れないため)。
//        UI/判定の設計は lavish-axi(MIT, Copyright (c) 2026 Kun Chen)chrome-client.js/artifact-sdk.js からの移植。
// gen=4: text-range 刺し・layout 監査(/api/layoutreport)・live reload(SSE /api/viewevents)
// gen=3: lavish-axi 配信下では沈黙+送信成功時に入力欄クリア
(function(){
  var main = document.querySelector('main[data-strikes]');
  if (!main) return;                               // data-strikes を剥がした凍結ページは沈黙のまま
  var src = main.getAttribute('data-strikes');
  if (!src || src.charAt(0) === '(') return;       // プレースホルダ未差し替え
  if (window.lavish) return;                       // lavish-axi 配信下 ── 注記面は lavish SDK が持つ
  var P = {
    header: main.getAttribute('data-strike-header') || '# 刺し — この図への刺し(AI は起きた時に読み、ソースと突き合わせて view に畳み、空にする)',
    sent: main.getAttribute('data-sent-msg') || '送信した — agent が起きて直す',
    serve: main.getAttribute('data-serve-cmd') || 'sh ~/.claude/skills/ivy/.ivy/serve.sh',
    alt: main.getAttribute('data-strike-alt') === '1',
    float: main.getAttribute('data-strike-float') === '1'
  };
  var APP_FACE = P.alt || P.float;                 // workbench 等のアプリ面 = 最小層(chrome を出さない)
  function dead(msg){
    var d = document.querySelector('.poll-dead');
    if (!d) { d = document.createElement('div'); d.className = 'poll-dead'; document.body.prepend(d); }
    d.textContent = '⚠ poll 不能 — ' + msg;
  }
  if (location.protocol !== 'http:' && location.protocol !== 'https:') {
    dead('file:// で開いている。repo で ' + P.serve + ' を実行し、localhost から開き直すと送信できる');
    return;
  }
  // view への D&D でブラウザが遷移しないよう封じる(iframe 内の view に落とした事故の防止・
  // owner 刺し 2026-07-08)。黙って無効化だけする(pill 添付は gen=13 で全廃)。
  if (!APP_FACE) {
    document.addEventListener('dragover', function(e){ e.preventDefault(); });
    document.addEventListener('drop', function(e){ e.preventDefault(); });
  }
  var VIEW_NAME = location.pathname.replace(/^\//, '').split('?')[0];
  var DKEY = 'anno-draft:' + location.pathname;
  var baseSha = null, state = {};                  // state[key] = {note, range, text}
  var freeText = '';                               // 自由記述(composer)
  var presence = 'waiting';                        // waiting | listening | working

  /* ── selector / range anchor(lavish artifact-sdk 移植・MIT)── */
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
    if (ancestor.closest && ancestor.closest('[data-ivy-ui], input, textarea, button, select')) return null;
    return {
      text: text, element: ancestor, rects: Array.prototype.slice.call(range.getClientRects()),
      target: {type: 'text-range', text: text, selector: cssSelector(ancestor),
               start: rangeBoundary(range.startContainer, range.startOffset),
               end: rangeBoundary(range.endContainer, range.endOffset)}
    };
  }

  /* ── strikes md の読み書き(ivy truth・不変)── */
  function parse(text){
    var st = {rows: {}, free: ''};
    var parts = text.split(/^## 自由記述\s*$/m);
    if (parts.length > 1) st.free = parts[1].replace(/^\n/, '').trim();
    parts[0].split('\n').forEach(function(line){
      var m = line.match(/^- \[(.+?)\] メモ: (.*)$/);
      if (!m) return;
      var note = m[2], range = null;
      var m2 = note.match(/^(.*?)\s*⟦(.*)⟧\s*$/);
      if (m2) { note = m2[1]; range = m2[2]; }
      st.rows[m[1]] = {note: note, range: range};
    });
    return st;
  }
  function serialize(){
    var out = [P.header];
    Object.keys(state).forEach(function(key){
      var s = state[key];
      if (s.note && s.note.trim()) out.push('- [' + key + '] メモ: ' + s.note.trim() + (s.range ? ' ⟦' + s.range + '⟧' : ''));
    });
    out.push('## 自由記述');
    out.push(freeText.trim());
    return out.join('\n') + '\n';
  }
  function draft(){
    try {
      var d = {rows: {}, free: freeText};
      Object.keys(state).forEach(function(k){ if (state[k].note) d.rows[k] = state[k].note; });
      localStorage.setItem(DKEY, JSON.stringify(d));
    } catch (e) {}
  }
  function keyFor(el){
    var kEl = el.closest('[data-k]');
    if (kEl) return {key: kEl.getAttribute('data-k'), host: kEl};
    var host = el.closest('div,p,li,h1,h2,footer,header,span,pre,details,td,th') || el;
    var txt = (host.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 24);
    return {key: '任意:' + (txt || host.tagName), host: host};
  }

  /* ================= app 面(workbench 等)= lavish カード(gen=8〜)=================
     gen=8: ⌥クリック → lavish カード(textarea+Queue)+pill(owner「file 表示のところも lavish の box に」)。
     gen=9: 自由記述を完全退役(owner 決定 2026-07-08)── 紐づかない話は view の Conversation。
     gen=13: pill への添付経路を全廃(owner 2026-07-09「そこに添付することはない」)── pill は
     ⌥クリック刺しの queue 専用。送信は左下の pill バー。
     範囲選択→⌥クリックで選択全文を刺せる(文章1個分しか拾えない問題の是正)。 */
  if (APP_FACE) {
    var appCss = document.createElement('style'); appCss.setAttribute('data-ivy-ui', '1');
    appCss.textContent = [
      '.lv-card{position:absolute;z-index:3001;background:#fff;border:1px solid #e7e9ee;border-radius:12px;box-shadow:0 14px 36px rgba(18,24,40,.16);padding:12px;width:304px;font-family:-apple-system,BlinkMacSystemFont,sans-serif}',
      '.lv-card .tg{font-size:12.5px;color:#596270;margin-bottom:7px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-family:ui-monospace,Menlo,monospace}',
      '.lv-card textarea{width:100%;box-sizing:border-box;min-height:58px;border:1px solid #e7e9ee;border-radius:8px;padding:8px 10px;font-family:inherit;font-size:12.5px;outline:none;transition:border-color .14s,box-shadow .14s}',
      '.lv-card textarea:focus{border-color:#4c6ef5;box-shadow:0 0 0 3px rgba(76,110,245,.14)}',
      '.lv-card .row{display:flex;gap:6px;justify-content:flex-end;margin-top:8px}',
      '.lv-card button{border-radius:8px;padding:5px 13px;font-size:12.5px;cursor:pointer;font-family:inherit;border:1px solid #e7e9ee;background:#fff;transition:background .14s,border-color .14s}',
      '.lv-card button:hover{background:#f3f4f6}',
      '.lv-card button.q{background:#16181d;color:#fff;border-color:#16181d;font-weight:600}',
      '.lv-card button.q:hover{background:#2a2d36}',
      '.app-pills{position:fixed;left:14px;bottom:44px;width:340px;max-width:60vw;z-index:2999;font-family:-apple-system,BlinkMacSystemFont,sans-serif}',
      '.app-pill{display:flex;align-items:center;gap:7px;background:#fdf7e9;border:1px solid #ecdcb2;border-radius:9px;padding:6px 10px;margin:5px 0;font-size:12.5px;color:#7a5a1e;cursor:pointer;box-shadow:0 1px 2px rgba(18,24,40,.05);transition:border-color .14s}',
      '.app-pill:hover{border-color:#d9c084}',
      '.lv-flash{outline:3px solid #f4c95d !important;outline-offset:3px}',
      '.app-pill .t{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.app-pill .x{cursor:pointer;color:#b08a30;font-weight:700;padding:0 2px}',
      '.app-bar{display:flex;gap:6px;margin-top:6px}',
      '.app-bar button{border:1px solid #e7e9ee;background:#fff;border-radius:8px;padding:6px 13px;font-size:12.5px;cursor:pointer;font-family:inherit;transition:background .14s}',
      '.app-bar button.send{background:#16181d;color:#fff;border-color:#16181d;font-weight:600;flex:1;box-shadow:0 2px 6px rgba(18,24,40,.18)}',
      '.app-bar button.send:hover:not(:disabled){background:#2a2d36}',
      '.app-bar button.send:disabled{opacity:.4;cursor:default;box-shadow:none}'
    ].join('\n');
    document.head.appendChild(appCss);
    var badge = document.createElement('div');
    badge.className = 'strike-save'; badge.style.display = 'none';
    document.body.appendChild(badge);
    var pillsBox = document.createElement('div'); pillsBox.className = 'app-pills'; pillsBox.setAttribute('data-ivy-ui', '1');
    var pillsList = document.createElement('div');
    var appBar = document.createElement('div'); appBar.className = 'app-bar';
    appBar.innerHTML = '<button type="button" class="send" disabled>送信</button>';
    pillsBox.appendChild(pillsList); pillsBox.appendChild(appBar);
    document.body.appendChild(pillsBox);
    var sendBtnApp = appBar.querySelector('.send');
    function hasPayload(){
      return Object.keys(state).some(function(k){ return (state[k].note || '').trim(); });
    }
    // 送信は Conversation に一本化(gen=15・owner 2026-07-11「md や左バーでの刺しが Conversation に
    // 届かない」)── 左下 pill バーは刺しの queue 表示のまま、送信は殻(workbench)の Conversation へ委ねる。
    // 殻の Conversation が ivyStrikeList を読み、選んだ repo の agent-chat へ刺し+自由文を1通で送り、
    // 送信後に ivyStrikeClear で queue を空にする。殻が居ない APP_FACE(現状 workbench のみ)なら
    // 従来どおり workbench.strikes.md へ appSave する fallback を残す。
    sendBtnApp.addEventListener('click', function(){
      if (!hasPayload()) return;
      if (window.__ivyConversationSink) window.dispatchEvent(new CustomEvent('ivy:strike-send'));
      else appSave();
    });
    // 外(workbench 本体の D&D 経路・生成促し)から刺しを積む公式の口
    function queueStrike(key, note){
      if (!note || !String(note).trim()) return;
      state[key] = state[key] || {};
      state[key].note = state[key].note ? state[key].note + '\n' + note : String(note);
      renderAppPills(); draft();
    }
    window.ivyQueueStrike = queueStrike;
    // 殻(Conversation)が queue を読む/畳む口(gen=15)── 送信先は Conversation なので
    // ここでの clear はメモリ+下書きだけ(workbench.strikes.md には元々未書き込み)。
    window.ivyStrikeList = function(){
      return Object.keys(state).filter(function(k){ return (state[k].note || '').trim(); })
        .map(function(k){ return {key: k, note: state[k].note}; });
    };
    window.ivyStrikeRemove = function(key){ if (state[key]) { delete state[key]; renderAppPills(); draft(); } };
    window.ivyStrikeClear = function(){ state = {}; renderAppPills(); draft(); };
    window.addEventListener('message', function(ev){
      if (ev.data !== 'ivy:send') return;
      if (!hasPayload()) return;
      if (window.__ivyConversationSink) window.dispatchEvent(new CustomEvent('ivy:strike-send'));  // 相乗りも Conversation へ(gen=15)
      else appSave();
    });
    fetch('/file?src=' + encodeURIComponent(src))
      .then(function(r){ if (!r.ok) throw r.status; return r.json(); })
      .then(function(j){ baseSha = j.sha; appInit(parse(j.content)); })
      .catch(function(st){
        badge.textContent = '保存サーバー停止中 — 読むだけ'; badge.classList.add('off'); badge.style.display = '';
        dead(st === 404 ? 'strikes ファイル(' + src + ')が読めない(404)。' + P.serve + ' で立て直す'
                        : '保存サーバーに届かない。' + P.serve + ' を実行してから開き直す');
      });
    function renderAppPills(){
      pillsList.innerHTML = '';
      Object.keys(state).forEach(function(key){
        var s = state[key];
        if (!s.note || !s.note.trim()) return;
        var pill = document.createElement('div'); pill.className = 'app-pill';
        pill.title = 'Target: ' + key + '\n\n' + s.note + '\n(クリックで刺し先へ飛ぶ)';
        pill.innerHTML = '<span class="t"></span><span class="x" title="取り消す">×</span>';
        pill.querySelector('.t').textContent = key.replace(/^任意:/, '') + ' — ' + s.note;
        pill.querySelector('.x').addEventListener('click', function(e){ e.stopPropagation(); delete state[key]; renderAppPills(); draft(); });
        pill.addEventListener('click', function(){                     // 刺し先へ飛ぶ(gen=10)
          var el = null;
          try { el = document.querySelector('[data-k="' + key.replace(/"/g, '\\"') + '"]'); } catch (e) {}
          if (!el && s.range) { try { var tg = JSON.parse(s.range); if (tg.selector) el = document.querySelector(tg.selector); } catch (e2) {} }
          if (!el) return;
          el.scrollIntoView({behavior: 'smooth', block: 'center'});
          el.classList.add('lv-flash');
          setTimeout(function(){ el.classList.remove('lv-flash'); }, 1600);
        });
        pillsList.appendChild(pill);
      });
      sendBtnApp.disabled = !hasPayload();
      try { window.dispatchEvent(new CustomEvent('ivy:strikes-changed')); } catch (e) {}  // 殻の Conversation が queue を映す(gen=15)
    }
    var cardEl = null;
    function closeCard(){ if (cardEl) { cardEl.remove(); cardEl = null; } }
    function openCardApp(key, rect, rangeJson){
      closeCard();
      cardEl = document.createElement('div'); cardEl.className = 'lv-card'; cardEl.setAttribute('data-ivy-ui', '1');
      cardEl.innerHTML = '<div class="tg"></div><textarea placeholder="この場所への指摘・答え…"></textarea>' +
        '<div class="row"><button type="button" class="c">Cancel</button><button type="button" class="q">Queue</button></div>';
      cardEl.querySelector('.tg').textContent = key;
      var ta = cardEl.querySelector('textarea');
      if (state[key] && state[key].note) ta.value = state[key].note;
      cardEl.style.top = Math.min(window.scrollY + rect.bottom + 8, window.scrollY + window.innerHeight - 180) + 'px';
      cardEl.style.left = Math.min(Math.max(8, window.scrollX + rect.left), window.scrollX + window.innerWidth - 320) + 'px';
      function queue(){
        var v = ta.value.trim();
        if (v) { state[key] = state[key] || {}; state[key].note = v; if (rangeJson) state[key].range = rangeJson; }
        renderAppPills(); draft(); closeCard();
      }
      cardEl.querySelector('.q').addEventListener('click', queue);
      cardEl.querySelector('.c').addEventListener('click', closeCard);
      ta.addEventListener('keydown', function(e){
        if (e.isComposing || e.keyCode === 229) return;    // IME 変換確定は queue しない
        if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); queue(); }
        if (e.key === 'Escape') closeCard();
      });
      cardEl.addEventListener('click', function(e){ e.stopPropagation(); });
      document.body.appendChild(cardEl);
      ta.focus();
    }
    function appInit(st){
      document.body.classList.add('anno');
      var saved = null;
      try { saved = JSON.parse(localStorage.getItem(DKEY) || 'null'); } catch (e) {}
      Object.keys(st.rows).forEach(function(k){ state[k] = {note: st.rows[k].note, range: st.rows[k].range}; });
      if (saved) Object.keys(saved.rows || {}).forEach(function(k){ state[k] = state[k] || {}; if (!state[k].note) state[k].note = saved.rows[k]; });
      renderAppPills();
      // 範囲選択の刺し(gen=9・owner「文章1個分しか拾えない。範囲選択したところは全部拾いたい」)──
      // 選択の mouseup で文脈を控えておき、直後の ⌥クリックがあればそれを刺す
      // (クリックの mousedown で選択が消えるため、その場で拾えない)。
      var lastSel = null;
      document.addEventListener('mouseup', function(){
        var ctx = textSelectionContext(window.getSelection());
        if (ctx) lastSel = {ctx: ctx, at: Date.now()};
      });
      document.addEventListener('click', function(e){
        if (P.alt && !e.altKey) return;
        if (e.target.closest('a, button, input, textarea, select, summary, [data-ivy-ui]')) return;
        if (lastSel && Date.now() - lastSel.at < 8000) {
          var ctx = lastSel.ctx; lastSel = null;
          var r = ctx.rects[ctx.rects.length - 1] || ctx.element.getBoundingClientRect();
          openCardApp('文:' + ctx.text.slice(0, 40), r, JSON.stringify(ctx.target));
          return;
        }
        var t = keyFor(e.target);
        // pane 容器(#centerRoot「中:タブ」や左 sidebar 節)は node 刺し(Option+click)の対象外 ──
        // 中央/左枠を Option+click した時にカードが量産される誤発火の是正(owner 07-14「謎 chatbox が複数」)。
        // 大枠を丸ごと刺すのは無意味。text 選択刺し(上の lastSel 枝)はこの前で return 済みなので無傷。
        if (t.host && t.host.closest && t.host.closest('[data-strike-skip]')) return;
        openCardApp(t.key, t.host.getBoundingClientRect(), null);
      });
      // 自由記述は完全退役(owner 決定 2026-07-08)── 紐づかない話は view の Conversation。
      // 復元した旧下書きの自由文だけは pill に移して失わない。
      var legacyFree = st.free || (saved && saved.free) || '';
      if (legacyFree.trim()) queueStrike('自由記述(旧)', legacyFree.trim());
    }
    function appSave(){
      fetch('/save', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({src: src, base_sha: baseSha, content: serialize()})})
        .then(function(r){ if (!r.ok) throw r.status; return r.json(); })
        .then(function(j){
          baseSha = j.sha;
          try { localStorage.removeItem(DKEY); } catch (e) {}
          state = {};
          renderAppPills();
          try { if (window.parent !== window) window.parent.postMessage('ivy:sent', '*'); } catch (e2) {}
          badge.textContent = P.sent; badge.classList.remove('off'); badge.style.display = '';
        })
        .catch(function(){ badge.textContent = '送信失敗'; badge.classList.add('off'); badge.style.display = ''; });
    }
    return;   // app 面はここまで(chrome・監査・reload は document view 専用)
  }

  /* ================= document view = lavish chrome(完全移植)================= */
  var css = document.createElement('style');
  css.setAttribute('data-ivy-ui', '1');
  css.textContent = [
    ':root{--lv-line:#e7e9ee;--lv-ink:#1a1c23;--lv-mut:#596270;--lv-amber:#f4c95d;--lv-dark:#16181d;--lv-accent:#4c6ef5}',
    'body{padding-top:44px !important;box-sizing:border-box}',   // margin だと height:100vh の view で 44px はみ出す(gen=12)
    /* gen=13: パネルは本文を押しのけず上にかぶる(overlay)── margin-right の押し出しは廃止 */
    'body:not(.lv-open) .lv-panel{display:none}',
    '.lv-cnt{font-size:12.5px;color:var(--lv-mut);white-space:nowrap;font-family:ui-monospace,Menlo,monospace}',
    '.lv-pbtn{border:1px solid var(--lv-line);background:#fff;border-radius:8px;padding:4px 11px;font-size:12.5px;cursor:pointer;font-family:inherit;color:var(--lv-ink);transition:background .14s,border-color .14s}',
    '.lv-pbtn:hover{background:#f3f4f6;border-color:#c8ccd4}',
    '.lv-pbtn.on{background:var(--lv-dark);color:#fff;border-color:var(--lv-dark)}',
    '.lv-clear{float:right;border:0;background:none;color:var(--lv-mut);font-size:12.5px;cursor:pointer;font-family:inherit;padding:2px 4px}',
    '.lv-clear:hover{color:var(--lv-ink)}',
    '.lv-bar{position:fixed;top:0;left:0;right:0;height:44px;background:rgba(255,255,255,.86);backdrop-filter:saturate(1.6) blur(10px);-webkit-backdrop-filter:saturate(1.6) blur(10px);border-bottom:1px solid var(--lv-line);display:flex;align-items:center;gap:12px;padding:0 14px;z-index:1000;font-family:-apple-system,BlinkMacSystemFont,sans-serif;font-size:13px;color:var(--lv-ink)}',
    '.lv-brand{font-weight:700;letter-spacing:-.01em}.lv-brand span{font-weight:400;color:var(--lv-mut)}',
    '.lv-path{color:var(--lv-mut);font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1;font-family:ui-monospace,Menlo,monospace}',
    '.lv-switch{display:flex;align-items:center;gap:7px;cursor:pointer;user-select:none;font-weight:600}',
    '.lv-track{width:34px;height:19px;border-radius:10px;background:var(--lv-accent);position:relative;transition:background .15s}',
    '.lv-track.off{background:#d0d4dc}',
    '.lv-knob{position:absolute;top:2px;left:17px;width:15px;height:15px;border-radius:50%;background:#fff;transition:left .15s;box-shadow:0 1px 2px rgba(0,0,0,.2)}',
    '.lv-track.off .lv-knob{left:2px}',
    '.lv-panel{position:fixed;top:44px;right:0;bottom:0;width:344px;background:#fff;border-left:1px solid var(--lv-line);box-shadow:-14px 0 36px rgba(18,24,40,.14);display:flex;flex-direction:column;z-index:999;font-family:-apple-system,BlinkMacSystemFont,sans-serif}',
    '.lv-panel h2{font-size:13px;font-weight:700;margin:0;padding:13px 16px 9px;color:var(--lv-ink);letter-spacing:-.01em}',
    '.lv-scroll{flex:1;overflow-y:auto;padding:0 16px}',
    '.lv-bubble{border-radius:12px;padding:9px 12px;margin:7px 0;font-size:12.5px;line-height:1.55;white-space:pre-wrap;word-break:break-word}',
    '.lv-bubble.agent{background:#f3f4f6;color:var(--lv-ink);border:1px solid #eceef2}',
    '.lv-bubble.you{background:var(--lv-dark);color:#fff;margin-left:28px}',
    '.lv-bubble.working{background:#f3f4f6;color:var(--lv-mut);font-style:italic}',
    '.lv-pill{display:flex;align-items:center;gap:7px;background:#fdf7e9;border:1px solid #ecdcb2;border-radius:9px;padding:6px 10px;margin:5px 0;font-size:12.5px;color:#7a5a1e;cursor:default}',
    '.lv-pill .t{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
    '.lv-pill .x{cursor:pointer;color:#b08a30;font-weight:700;padding:0 2px}',
    '.lv-composer{border-top:1px solid var(--lv-line);padding:11px 16px 15px}',
    '.lv-banner{background:#fef3c7;color:#92400e;font-size:12.5px;border-radius:8px;padding:7px 11px;margin-bottom:9px;border:1px solid #f6e4a8}',
    '.lv-ta{width:100%;box-sizing:border-box;min-height:64px;border:1px solid var(--lv-line);border-radius:9px;padding:9px 11px;font-family:inherit;font-size:12.5px;resize:vertical;outline:none;transition:border-color .14s,box-shadow .14s}',
    '.lv-ta:focus{border-color:var(--lv-accent);box-shadow:0 0 0 3px rgba(76,110,245,.14)}',
    '.lv-send{margin-top:9px;width:100%;background:var(--lv-dark);color:#fff;border:0;border-radius:9px;padding:10px 0;font-size:13px;font-weight:600;cursor:pointer;font-family:inherit;box-shadow:0 2px 8px rgba(18,24,40,.18);transition:background .14s}',
    '.lv-send:hover:not(:disabled){background:#2a2d36}',
    '.lv-send:disabled{opacity:.4;cursor:default;box-shadow:none}',
    '.lv-card{position:absolute;z-index:1001;background:#fff;border:1px solid var(--lv-line);border-radius:12px;box-shadow:0 14px 36px rgba(18,24,40,.16);padding:12px;width:304px;font-family:-apple-system,BlinkMacSystemFont,sans-serif}',
    '.lv-card .tg{font-size:12.5px;color:var(--lv-mut);margin-bottom:7px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-family:ui-monospace,Menlo,monospace}',
    '.lv-card textarea{width:100%;box-sizing:border-box;min-height:58px;border:1px solid var(--lv-line);border-radius:8px;padding:8px 10px;font-family:inherit;font-size:12.5px;outline:none;transition:border-color .14s,box-shadow .14s}',
    '.lv-card textarea:focus{border-color:var(--lv-accent);box-shadow:0 0 0 3px rgba(76,110,245,.14)}',
    '.lv-card .row{display:flex;gap:6px;justify-content:flex-end;margin-top:8px}',
    '.lv-card button{border-radius:8px;padding:5px 13px;font-size:12.5px;cursor:pointer;font-family:inherit;border:1px solid var(--lv-line);background:#fff;transition:background .14s}',
    '.lv-card button:hover{background:#f3f4f6}',
    '.lv-card button.q{background:var(--lv-dark);color:#fff;border-color:var(--lv-dark);font-weight:600}',
    '.lv-card button.q:hover{background:#2a2d36}',
    '.lv-hl{position:fixed;background:rgba(244,201,93,.4);pointer-events:none;z-index:998;border-radius:2px}',
    '.lv-flash{outline:3px solid var(--lv-amber) !important;outline-offset:3px}',
    '.lv-pill{cursor:pointer}',
    '[data-open]{color:var(--lv-accent);cursor:pointer;text-decoration:underline dotted;text-underline-offset:2px}',
    '.lv-hover{outline:2px solid var(--lv-amber) !important;outline-offset:2px}',
    '@media print{.lv-bar,.lv-panel,.lv-card,.lv-hl{display:none}body{padding:0 !important}}'
  ].join('\n');
  document.head.appendChild(css);

  // ファイル参照リンク(gen=11)── data-open="絶対パス" のクリックで実ファイルを開く。
  // iframe(workbench の右ペイン)なら親に開かせ(中央タブに出る)、直接開きなら OS アプリへ。
  // capture 段で拾い、annotate のカードより先に処理する。
  document.addEventListener('click', function(e){
    var lk = e.target.closest && e.target.closest('[data-open]');
    if (!lk) return;
    e.preventDefault(); e.stopPropagation();
    var p = lk.getAttribute('data-open');
    if (window.parent !== window) {
      try { window.parent.postMessage({ivy: 'open', path: p}, '*'); return; } catch (err) {}
    }
    fetch('/api/open', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({path: p})});
  }, true);

  // 上部バー
  var bar = document.createElement('div'); bar.className = 'lv-bar'; bar.setAttribute('data-ivy-ui', '1');
  bar.innerHTML = '<div class="lv-brand">Ivy <span>view</span></div><div class="lv-path"></div>' +
    '<span class="lv-cnt" id="lvCnt" title="青(開いた問い)の数と、いま queue 済みの刺しの数"></span>' +
    '<div class="lv-switch" id="lvSwitch" title="Annotate/Explore(⌘I)"><span class="lv-track"><span class="lv-knob"></span></span><span class="lv-lb">Annotate</span></div>' +
    '<button type="button" class="lv-pbtn" id="lvPanelBtn" title="Conversation を開閉">💬</button>';
  bar.querySelector('.lv-path').textContent = VIEW_NAME;
  document.body.appendChild(bar);
  // 問い/刺しカウント(gen=9→10・owner「青いもののうち指している数とかを上部で見えると良い」)──
  // 青 = grill 木の open ノード。「刺し」は開いた問いへの刺しだけ数える(gen=10・
  // owner「別のとこを刺しても刺し数が増えるからそれが微妙」)。チップをクリックすると
  // 次の開いた問いへ順に飛ぶ(owner「どこなのかをスクロールしないといけないのが not good」)。
  var cntEl = bar.querySelector('#lvCnt');
  function elForKey(k){
    var el = null;
    try { el = document.querySelector('[data-k="' + k.replace(/"/g, '\\"') + '"]'); } catch (e) {}
    if (!el && state[k] && state[k].range) {
      try { var tg = JSON.parse(state[k].range); if (tg.selector) el = document.querySelector(tg.selector); } catch (e2) {}
    }
    return el;
  }
  function flashTo(el){
    if (!el) return;
    el.scrollIntoView({behavior: 'smooth', block: 'center'});
    el.classList.add('lv-flash');
    setTimeout(function(){ el.classList.remove('lv-flash'); }, 1600);
  }
  function updateCnt(){
    var open = document.querySelectorAll('.node.open').length;
    var queued = Object.keys(state).filter(function(k){
      if (!(state[k].note || '').trim()) return false;
      var el = elForKey(k);
      return !!(el && el.closest('.node.open'));
    }).length;
    cntEl.textContent = (open ? '問い ' + open : '') + (open && queued ? ' · ' : '') + (queued ? '刺し ' + queued : '');
    cntEl.style.cursor = open ? 'pointer' : '';
  }
  var cntIdx = -1;
  cntEl.addEventListener('click', function(){
    var opens = document.querySelectorAll('.node.open');
    if (!opens.length) return;
    cntIdx = (cntIdx + 1) % opens.length;
    flashTo(opens[cntIdx]);
  });

  // 右 Conversation パネル(閉じられる ── owner 刺し 2026-07-08。狭幅=右ペイン iframe は既定閉)
  var panel = document.createElement('div'); panel.className = 'lv-panel'; panel.setAttribute('data-ivy-ui', '1');
  panel.innerHTML = '<h2>Conversation<button type="button" class="lv-clear" id="lvClear" title="この会話面を空にする(履歴は .chat.archive.md に退避)">clear</button></h2>' +
    '<div class="lv-scroll"><div id="lvChat"></div><div id="lvPills"></div></div>' +
    '<div class="lv-composer"><div class="lv-banner" id="lvBanner" style="display:none"></div>' +
    '<textarea class="lv-ta" id="lvFree" placeholder="agent へのメッセージ…(注記と一緒に送られる)"></textarea>' +
    '<button type="button" class="lv-send" id="lvSend">Send to Agent</button></div>';
  document.body.appendChild(panel);
  var chatEl = panel.querySelector('#lvChat'), pillsEl = panel.querySelector('#lvPills');
  var bannerEl = panel.querySelector('#lvBanner'), freeTa2 = panel.querySelector('#lvFree'), sendBtn = panel.querySelector('#lvSend');
  freeTa2.addEventListener('input', function(){ freeText = freeTa2.value; draft(); });

  // パネル開閉 ── 既定は幅で決める(狭い右ペイン=閉・全幅=開)。人の選択は localStorage が勝つ。
  var PKEY = 'lv-panel:' + location.pathname;
  var panelBtn = bar.querySelector('#lvPanelBtn');
  var panelOpen = window.innerWidth >= 900;
  try { var pSaved = localStorage.getItem(PKEY); if (pSaved !== null) panelOpen = pSaved === '1'; } catch (e) {}
  function setPanel(open, remember){
    panelOpen = open;
    document.body.classList.toggle('lv-open', open);
    panelBtn.classList.toggle('on', open);
    if (remember) { try { localStorage.setItem(PKEY, open ? '1' : '0'); } catch (e) {} }
  }
  setPanel(panelOpen, false);
  panelBtn.addEventListener('click', function(){ setPanel(!panelOpen, true); });

  // ⌘Enter = Send to Agent(owner 刺し 2026-07-08)
  freeTa2.addEventListener('keydown', function(e){
    if (e.isComposing || e.keyCode === 229) return;      // IME 変換確定は素通し
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); if (!sendBtn.disabled) doSave(); }
  });

  // composer へのファイル D&D = /api/upload に保存して参照を挿入(owner 刺し 2026-07-08
  // 「スクリーンショットをこの box に入れる実装が機能していない」── gen=6 の全面遷移封じは維持し、
  // composer だけを受け口として開ける)
  var composerEl = panel.querySelector('.lv-composer');
  composerEl.addEventListener('dragover', function(e){ e.preventDefault(); e.stopPropagation(); });
  composerEl.addEventListener('drop', function(e){
    e.preventDefault(); e.stopPropagation();
    var files = (e.dataTransfer && e.dataTransfer.files) || [];
    Array.prototype.forEach.call(files, function(f){
      var reader = new FileReader();
      reader.onload = function(){
        var b64 = String(reader.result).replace(/^data:[^,]*;base64,/, '');
        fetch('/api/upload', {method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({name: f.name, data_b64: b64})})
          .then(function(r){ if (!r.ok) throw r; return r.json(); })
          .then(function(j){
            var ref = /\.(png|jpe?g|gif|svg|webp)$/i.test(f.name) ? '![添付](' + j.rel + ')' : '[添付 ' + f.name + '](' + j.rel + ')';
            freeTa2.value += (freeTa2.value ? '\n' : '') + ref;
            freeText = freeTa2.value; draft(); updateSend();
          })
          .catch(function(){ bannerEl.style.display = ''; bannerEl.textContent = '添付が保存できない(この repo の server が /api/upload を持たない可能性 ── server を立て直す)'; });
      };
      reader.readAsDataURL(f);
    });
  });

  // Annotate/Explore トグル(⌘I ── lavish の作法)
  var annotate = true;
  var switchEl = bar.querySelector('#lvSwitch');
  function setMode(on){
    annotate = on;
    switchEl.querySelector('.lv-track').classList.toggle('off', !on);
    switchEl.querySelector('.lv-lb').textContent = on ? 'Annotate' : 'Explore';
    document.body.style.cursor = '';
  }
  switchEl.addEventListener('click', function(){ setMode(!annotate); });
  document.addEventListener('keydown', function(e){
    if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === 'i') { e.preventDefault(); setMode(!annotate); }
  });

  // queue pill(未送信の刺し一覧)
  function renderPills(){
    pillsEl.innerHTML = '';
    Object.keys(state).forEach(function(key){
      var s = state[key];
      if (!s.note || !s.note.trim()) return;
      var pill = document.createElement('div'); pill.className = 'lv-pill';
      pill.title = 'Target: ' + key + '\n\n' + s.note + '\n(クリックで刺し先へ飛ぶ)';
      pill.innerHTML = '<span class="t"></span><span class="x" title="取り消す">×</span>';
      pill.querySelector('.t').textContent = key.replace(/^(任意|文):/, '') + ' — ' + s.note;
      pill.querySelector('.x').addEventListener('click', function(e){ e.stopPropagation(); delete state[key]; renderPills(); draft(); updateSend(); });
      pill.addEventListener('click', function(){ flashTo(elForKey(key)); });   // 刺し先へ飛ぶ(gen=10)
      pillsEl.appendChild(pill);
    });
    updateSend();
    updateCnt();
  }
  function updateSend(){
    var has = (freeTa2.value || '').trim() || Object.keys(state).some(function(k){ return (state[k].note || '').trim(); });
    sendBtn.disabled = presence === 'working' ? true : !has;
  }
  freeTa2.addEventListener('input', updateSend);

  // 注記カード(要素/選択の両方から)
  var cardEl = null;
  function closeCard(){ if (cardEl) { cardEl.remove(); cardEl = null; } clearHl(); }
  var hls = [];
  function clearHl(){ hls.forEach(function(h){ h.remove(); }); hls = []; }
  function showHl(rects){
    clearHl();
    (rects || []).forEach(function(r){
      if (r.width <= 0 || r.height <= 0) return;
      var d = document.createElement('div'); d.className = 'lv-hl'; d.setAttribute('data-ivy-ui', '1');
      d.style.cssText += ';left:' + r.left + 'px;top:' + r.top + 'px;width:' + r.width + 'px;height:' + r.height + 'px';
      document.body.appendChild(d); hls.push(d);
    });
  }
  function openCard(key, anchorRect, rangeJson){
    closeCard();
    cardEl = document.createElement('div'); cardEl.className = 'lv-card'; cardEl.setAttribute('data-ivy-ui', '1');
    cardEl.innerHTML = '<div class="tg"></div><textarea placeholder="この場所への指摘・答え…"></textarea>' +
      '<div class="row"><button type="button" class="c">Cancel</button><button type="button" class="q">Queue</button></div>';
    cardEl.querySelector('.tg').textContent = key;
    var ta = cardEl.querySelector('textarea');
    if (state[key] && state[key].note) ta.value = state[key].note;
    var top = Math.min(window.scrollY + anchorRect.bottom + 8, window.scrollY + window.innerHeight - 180);
    var left = Math.min(Math.max(8, window.scrollX + anchorRect.left), window.scrollX + window.innerWidth - 660);
    cardEl.style.top = top + 'px'; cardEl.style.left = left + 'px';
    function queue(){
      var v = ta.value.trim();
      if (v) { state[key] = state[key] || {}; state[key].note = v; if (rangeJson) state[key].range = rangeJson; }
      renderPills(); draft(); closeCard();
      if (v && !panelOpen) setPanel(true, false);   // queue した pill と送信ボタンが見えるように
    }
    cardEl.querySelector('.q').addEventListener('click', queue);
    cardEl.querySelector('.c').addEventListener('click', closeCard);
    ta.addEventListener('keydown', function(e){
      if (e.isComposing || e.keyCode === 229) return;    // IME 変換確定の Enter は queue しない(owner 刺し 2026-07-08)
      if (e.key === 'Enter' && !e.shiftKey && !(e.metaKey || e.ctrlKey)) { e.preventDefault(); queue(); }
      if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); queue(); doSave(); }   // ⌘Enter=queue+send(lavish 作法)
      if (e.key === 'Escape') closeCard();
    });
    document.body.appendChild(cardEl);
    ta.focus();
  }

  // hover 黄 outline(annotate 時・lavish 作法)
  var hovered = null;
  document.addEventListener('mouseover', function(e){
    if (!annotate) return;
    if (e.target.closest('[data-ivy-ui], [data-open], a, button, input, textarea, select, summary')) return;
    if (hovered) hovered.classList.remove('lv-hover');
    hovered = keyFor(e.target).host;
    if (hovered) hovered.classList.add('lv-hover');
  }, true);
  document.addEventListener('mouseout', function(){ if (hovered) { hovered.classList.remove('lv-hover'); hovered = null; } }, true);

  var ignoreNextClick = false;
  document.addEventListener('mouseup', function(e){
    if (!annotate) return;
    if (e.target.closest && e.target.closest('[data-ivy-ui]')) return;
    var ctx = textSelectionContext(window.getSelection());
    if (!ctx) return;
    ignoreNextClick = true;
    var key = '文:' + ctx.text.slice(0, 40);
    showHl(ctx.rects);
    var r = ctx.rects[ctx.rects.length - 1] || ctx.element.getBoundingClientRect();
    openCard(key, r, JSON.stringify(ctx.target));
  });
  document.addEventListener('click', function(e){
    if (ignoreNextClick) { ignoreNextClick = false; return; }
    if (!annotate) return;
    if (e.target.closest('[data-ivy-ui], a, button, input, textarea, select, summary')) return;
    var t = keyFor(e.target);
    openCard(t.key, t.host.getBoundingClientRect(), null);
  });

  // presence(waiting=誰も聞いていない / listening=watcher 生存 / working=未畳みの刺しが residency)
  function setPresence(p){
    presence = p;
    if (p === 'waiting') { bannerEl.style.display = ''; bannerEl.textContent = 'Agent is not listening ── watcher が居ない。agent 側で watch_strikes.sh を起こしてもらう。'; }
    else if (p === 'working') { bannerEl.style.display = ''; bannerEl.textContent = 'Working… ── 刺しは届いた。agent が畳むとこのページが自動で新しくなる。'; }
    else bannerEl.style.display = 'none';
    updateSend();
  }
  function refreshPresence(){
    fetch('/api/watcherstatus').then(function(r){ return r.json(); })
      .then(function(j){
        if (!j.alive) return setPresence('waiting');
        // strikes が非空 = agent がまだ畳んでいない = working
        fetch('/file?src=' + encodeURIComponent(src)).then(function(r){ return r.ok ? r.json() : null; })
          .then(function(f){
            if (f && /- \[/.test(f.content || '')) setPresence('working');
            else setPresence('listening');
          }).catch(function(){ setPresence('listening'); });
      }).catch(function(){ setPresence('waiting'); });
  }

  // Conversation の bubble ── repo 横断の1枚(agent-chat.md・strikes と同じディレクトリ)。
  // view ごとの <view>.chat.md は gen=14 で退役(owner「html を切り替えると消える」)── 無ければ静かに空。
  var CHAT_SRC = src.replace(/[^\/]+$/, 'agent-chat.md');
  function refreshChat(){
    fetch('/file?src=' + encodeURIComponent(CHAT_SRC)).then(function(r){ return r.ok ? r.json() : null; })
      .then(function(j){
        chatEl.innerHTML = '';
        if (!j) return;
        var parts = (j.content || '').split(/^##\s+(agent|you)\s*$/m);
        for (var i = 1; i < parts.length - 1; i += 2) {
          var b = document.createElement('div');
          b.className = 'lv-bubble ' + (parts[i] === 'agent' ? 'agent' : 'you');
          b.textContent = parts[i + 1].trim();
          if (b.textContent) chatEl.appendChild(b);
        }
      }).catch(function(){});
  }

  // clear = 会話面の退避(削除ではない ── server が .chat.archive.md へ移す。owner 刺し 2026-07-08)
  panel.querySelector('#lvClear').addEventListener('click', function(){
    if (!confirm('Conversation を空にする?(履歴は .chat.archive.md に退避される)')) return;
    fetch('/api/chatclear', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({src: CHAT_SRC})})
      .then(function(r){ return r.json(); })
      .then(function(j){ if (j.ok) refreshChat(); else alert('clear 失敗: ' + (j.error || '不明')); })
      .catch(function(){ alert('clear がサーバーに届かない'); });
  });

  // 送信 = pills+composer を strikes md へ(truth は ivy のまま)
  function doSave(){
    var payload = serialize();
    fetch('/save', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({src: src, base_sha: baseSha, content: payload})})
      .then(function(r){ if (!r.ok) throw r; return r.json(); })
      .then(function(j){
        baseSha = j.sha;
        try { localStorage.removeItem(DKEY); } catch (e) {}
        // 送った=手元から出た+楽観遷移 listening→working(lavish 作法)
        var sentFree = freeText.trim();
        if (sentFree) {
          var b = document.createElement('div'); b.className = 'lv-bubble you'; b.textContent = sentFree; chatEl.appendChild(b);
          // 横断ログ(agent-chat.md)にも 'you' として残す(gen=14 ── view を切り替えても消えない)
          fetch('/api/chatappend', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({src: CHAT_SRC, role: 'you', text: sentFree})}).catch(function(){});
        }
        state = {}; freeText = ''; freeTa2.value = '';
        renderPills(); setPresence('working');
        try { if (window.parent !== window) window.parent.postMessage('ivy:sent', '*'); } catch (e2) {}
      })
      .catch(function(r){
        if (r && r.status === 409) { bannerEl.style.display = ''; bannerEl.textContent = '送信拒否 ── ファイルが別の場所で変わった。再読込して。'; }
        else dead('送信がサーバーに届かない。' + P.serve + ' で立て直して再送(下書きは保持)');
      });
  }
  sendBtn.addEventListener('click', doSave);
  window.addEventListener('message', function(ev){
    if (ev.data !== 'ivy:send') return;
    var has = freeText.trim() || Object.keys(state).some(function(k){ return (state[k].note || '').trim(); });
    if (has) doSave();
  });

  // 初期ロード(strikes 現況+下書き復元)
  fetch('/file?src=' + encodeURIComponent(src))
    .then(function(r){ if (!r.ok) throw r.status; return r.json(); })
    .then(function(j){
      baseSha = j.sha;
      var st = parse(j.content);
      Object.keys(st.rows).forEach(function(k){ state[k] = {note: st.rows[k].note, range: st.rows[k].range}; });
      var saved = null;
      try { saved = JSON.parse(localStorage.getItem(DKEY) || 'null'); } catch (e) {}
      if (saved) {
        Object.keys(saved.rows || {}).forEach(function(k){ state[k] = state[k] || {}; if (!state[k].note) state[k].note = saved.rows[k]; });
        if (saved.free) { freeText = saved.free; freeTa2.value = saved.free; }
      }
      renderPills(); refreshPresence(); refreshChat();
    })
    .catch(function(st){
      dead(st === 404 ? 'strikes ファイル(' + src + ')が読めない(404)。空 strikes の焼き忘れか serve の cwd ずれ。' + P.serve + ' で立て直す'
                      : '保存サーバーに届かない。' + P.serve + ' を実行してから開き直す');
    });
  document.addEventListener('visibilitychange', function(){
    if (document.visibilityState === 'visible') { refreshPresence(); refreshChat(); }
  });

  /* ── live reload(SSE)+ scroll 復元(gen=4 から継続)── */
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

  /* ── layout 監査(gen=4 から継続・所見は /api/layoutreport)── */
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
      if (el.closest && el.closest('[data-ivy-ui], .poll-dead')) continue;
      var cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') continue;
      var r = el.getBoundingClientRect();
      if (r.width * r.height <= 0) continue;
      var hasText = (el.innerText || '').trim().length > 0;
      var truncated = cs.textOverflow === 'ellipsis' || parseInt(cs.webkitLineClamp) > 0;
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
    if (errs.length) { bannerEl.style.display = ''; bannerEl.textContent = '⚠ layout: ' + errs.length + ' 件 ── agent へ報告済み(' + errs[0].kind + ' 等)'; }
    fetch('/api/layoutreport', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name: VIEW_NAME, findings: findings})}).catch(function(){});
  }
  function scheduleAudit(){
    (document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve())
      .catch(function(){})
      .then(function(){ requestAnimationFrame(function(){ requestAnimationFrame(runAudit); }); });
  }
  scheduleAudit();
  window.addEventListener('load', scheduleAudit, {once: true});
  var auditRz = 0;
  window.addEventListener('resize', function(){ clearTimeout(auditRz); auditRz = setTimeout(scheduleAudit, 300); }, {passive: true});
})();
