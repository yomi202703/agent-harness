/* ivy:ivy-term ── in-page xterm.js 端末(canonical 単一ソース)。
   VS Code / Cursor と同じ設計: xterm.js を workbench が in-page で所有し、/api/termws の
   WebSocket が PTY を配る。旧 ttyd + 別オリジン iframe を退役(2026-07-14)。
   window.IvyTerm.mount(el, {name, cwd, claude}) が端末を貼り handle({dispose,fit,term,ws})を返す。
   claude=true は宣言的 workspace 端末で server に初回1回の `claude` spawn を要求する(/api/termws?claude=1)。
   workbench の中央 term タブと ADE の terminal ペイン/floating が共用する(手写しコピー禁止)。

   transport(de-tmux ── server と byte 単位で対になる。片側だけ変えない):
   - 出力(binary): [8B BE u64 startOffset][payload]。renderedThrough = startOffset + payload 長を
     term.write の callback(= 実際に描けた時点)で進める ── これが ACK の意味。
   - ACK(text): {"t":"ack","through":N} を 64KiB 毎 + 30ms アイドルで返す(server の credit 解放)。
   - hello(text): 接続直後に {"t":"hello","through":N} ── N は復元 checkpoint の renderedThrough(無ければ 0)。
     server は through 以降の tail を replay する。
   - 制御(text): {"t":"reset"} / {"t":"exit","code":N}。
   - 入力(binary)/ resize(text {"t":"r","c","r"})。
   リロード忠実性: sessionStorage['ivy-term-ckpt:<name>'] = {serialized, renderedThrough}
   (serialize addon の吐く画面 + その時点の offset)。 */
(function(){
  if (window.IvyTerm) return;

  var _ready = null;
  function load(){                         // xterm 資産を1回だけロード(monacoReady と同型)
    if (_ready) return _ready;
    _ready = new Promise(function(res, rej){
      if (!document.getElementById('ivy-xterm-css')){
        var l = document.createElement('link');
        l.id = 'ivy-xterm-css'; l.rel = 'stylesheet'; l.href = '/vendor/xterm/xterm.css';
        document.head.appendChild(l);
      }
      // Monaco の AMD loader(window.define + define.amd)がページに居ると、xterm/addon の UMD ラッパは
      // 「global へ付与」でなく「匿名 AMD define」の経路に流れ、window.Terminal が生えず
      // 「Terminal is not a constructor」で落ちる(owner 2026-07-14 ── md を Monaco ソース表示で
      // 開いた後に端末を開くと再現)。xterm 一式を読む間だけ define を退避し UMD を global-attach に強制する。
      // 順次ロード(define を隠す窓を最短化 ── 間に Monaco の module 定義を挟ませない)。
      var savedDefine = window.define;
      var srcs = ['/vendor/xterm/xterm.js',            // Terminal を先に(addon が依存)
                  '/vendor/xterm/addon-fit.js',
                  '/vendor/xterm/addon-webgl.js',
                  '/vendor/xterm/addon-unicode11.js',   // Unicode 11 幅表(全角/曖昧幅の桁ズレ是正)
                  '/vendor/xterm/addon-serialize.js'];  // 画面を ESC 列へ書き戻す(リロード復元の checkpoint)
      function restore(){ window.define = savedDefine; }
      function step(i){
        if (i >= srcs.length){ restore(); res(window.Terminal); return; }
        var s = document.createElement('script');
        s.src = srcs[i];
        s.onload = function(){ step(i + 1); };
        s.onerror = function(){ restore(); rej(new Error('load ' + srcs[i])); };
        window.define = undefined;                     // この script 実行時に AMD 経路を避ける
        document.head.appendChild(s);
      }
      step(0);
    });
    return _ready;
  }

  // ivy の暗い面に寄せた端末テーマ(ADE token 近似の黒基調・詳細は view-style/design には縛られない)。
  var THEME = {
    background: '#0b0e14', foreground: '#c8ccd4', cursor: '#c8ccd4', cursorAccent: '#0b0e14',
    selectionBackground: '#33415588',
    black:'#1b1f27', red:'#e06c75', green:'#98c379', yellow:'#e5c07b', blue:'#61afef',
    magenta:'#c678dd', cyan:'#56b6c2', white:'#c8ccd4',
    brightBlack:'#5c6370', brightRed:'#e06c75', brightGreen:'#98c379', brightYellow:'#e5c07b',
    brightBlue:'#61afef', brightMagenta:'#c678dd', brightCyan:'#56b6c2', brightWhite:'#ffffff'
  };

  function mount(el, opts){
    opts = opts || {};
    var name = opts.name || 'main';
    var handle = { disposed: false, term: null, ws: null, ro: null, fit: function(){}, redrawAtlas: function(){} };

    load().then(function(Terminal){
      if (handle.disposed) return;
      el.classList.add('ivy-term-host');
      var term = new Terminal({
        fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
        fontSize: 12, cursorBlink: true, scrollback: 10000,
        allowProposedApi: true, macOptionIsMeta: true, theme: THEME
      });
      handle.term = term;
      var fitAddon = new window.FitAddon.FitAddon();
      term.loadAddon(fitAddon);
      try {                                    // Unicode 11 幅表を term.unicode へ(loadAddon は open 前でよい)
        var uni11 = new window.Unicode11Addon.Unicode11Addon();
        term.loadAddon(uni11);
        term.unicode.activeVersion = '11';     // 幅計算を Unicode 11 表へ(全角/East Asian Ambiguous)
      } catch(e){ /* unicode11 未取得 → 既定の幅表のまま */ }
      var serializeAddon = null;
      try {                                    // 画面 → ESC 列(checkpoint 用・無ければ復元を諦めるだけ)
        serializeAddon = new window.SerializeAddon.SerializeAddon();
        term.loadAddon(serializeAddon);
      } catch(e){ serializeAddon = null; }
      term.open(el);
      /* 完了ベル ── 端末で走る物(claude / 長いビルド等)が終わる時に鳴らす BEL(\x07)を拾う。
         ベルは端末エミュレータなら何でも受け取れる汎用の合図で、誰がどう起動したかに依存しない
         (owner の指摘 2026-07-15「tabby では自分で開いた claude でも光っている」)。
         以前は claude を `--settings` 付きで ivy 自身が起動した時だけ hook が state file を書き、
         server 経由で glow していた ── 端末を素シェル化して claude を owner が打つようにした途端に
         全滅した。所有を手放しても届くベルが正しい層(decisions 2026-07-15「完了 glow は端末ベルで拾う」)。 */
      try {
        term.onBell(function(){
          if (handle.disposed) return;
          if (typeof opts.onBell === 'function') opts.onBell(name);
        });
      } catch (e){ /* onBell 非対応の xterm なら glow が出ないだけ ── 端末自体は動く */ }
      var webgl = null;
      try {                                    // GPU レンダラ(Cursor 相当の滑らかさ)── 不可なら既定へ
        webgl = new window.WebglAddon.WebglAddon();
        webgl.onContextLoss(function(){ try { webgl.dispose(); } catch(e){} webgl = null; });
        term.loadAddon(webgl);
      } catch(e){ webgl = null; /* WebGL 不可 → canvas/dom レンダラのまま */ }

      // atlas 腐り(WebGL グリフキャッシュ破損)の手動再描画。clearTextureAtlas() があればそれ+
      // 全行 refresh、無ければ webgl を作り直す(dispose→新規 loadAddon)。WebGL 不可時は全行 refresh のみ。
      handle.redrawAtlas = function(){
        try {
          if (webgl && typeof webgl.clearTextureAtlas === 'function'){
            webgl.clearTextureAtlas();
          } else if (webgl){
            try { webgl.dispose(); } catch(e){}
            webgl = new window.WebglAddon.WebglAddon();
            webgl.onContextLoss(function(){ try { webgl.dispose(); } catch(e){} webgl = null; });
            term.loadAddon(webgl);
          }
          term.refresh(0, term.rows - 1);
        } catch(e){ /* 再描画失敗は無害に握り潰す(次のスクロールで自然回復) */ }
      };

      // 再描画ホットキー = Cmd+Shift+K(mac)/ Ctrl+Shift+K。理由: xterm はキーの多くを PTY へ渡すが
      // Cmd(metaKey)は既定でアプリへ渡さない ── tmux(Ctrl+B 前提)や shell の bind と衝突しない安全帯。
      // Shift 併用で「K でクリア系」の誤爆域からも離す。handler が true を返すと xterm が処理、false で握る。
      term.attachCustomKeyEventHandler(function(e){
        if (e.type === 'keydown' && (e.metaKey || e.ctrlKey) && e.shiftKey
            && (e.key === 'K' || e.key === 'k')){
          handle.redrawAtlas();
          try { e.preventDefault(); } catch(_){}
          return false;                        // PTY へ送らない(K の入力を消す)
        }
        return true;
      });

      // ── checkpoint 復元。リロードは同じ name の画面を継ぐ: 保存済み ESC 列を書き戻し、
      // その時点の renderedThrough を hello に載せる(server はその先の tail だけ replay する)。
      var CKPT_KEY = 'ivy-term-ckpt:' + name;
      var renderedThrough = 0;                 // 「描き終えた」byte 数 ── ACK と hello の単位
      try {
        var raw = sessionStorage.getItem(CKPT_KEY);
        if (raw){
          var ck = JSON.parse(raw);
          if (ck && typeof ck.renderedThrough === 'number'){
            if (ck.serialized) term.write(ck.serialized);
            renderedThrough = ck.renderedThrough;
          }
        }
      } catch(e){ renderedThrough = 0; /* 壊れた checkpoint → 素で開く(server が全部 replay) */ }
      // 連番検査は renderedThrough でなく専用のカウンタで見る。renderedThrough は write の callback
      // (非同期・xterm が batch する)でしか進まないので、credit の許す限り server が連投した2枚目は
      // 1枚目の callback より先に着く ── renderedThrough と突き合わせると健全な接続を seq で切る。
      // expectedOffset は parse 時に同期で進む「受け取った所まで」。ACK は renderedThrough のまま。
      var expectedOffset = renderedThrough;

      var ckptTimer = null, lastCkptAt = 0;
      function saveCheckpoint(){
        if (handle.disposed || !serializeAddon) return;
        try {
          sessionStorage.setItem(CKPT_KEY, JSON.stringify({
            // scrollback を 1000 行に絞る ── 10000 行の全直列化は claude の連続再描画下で main thread を固める
            // (入力/選択ラグ・たまの激重の主因)。reload で戻すのは可視画面+直近履歴で足りる割り切り。
            serialized: serializeAddon.serialize({ scrollback: 1000 }), renderedThrough: renderedThrough
          }));
          lastCkptAt = Date.now();
        } catch(e){ /* quota / serialize 失敗 → 次回は素で開くだけ(無害) */ }
      }
      // 出力毎の checkpoint は crash 用の低頻度バックアップに徹する(最短 8s 間隔・idle で焼く)。通常の
      // reload/タブ切替/閉じは下の hidden/pagehide が離脱の瞬間に1回焼くので、連続再描画中は serialize しない。
      function scheduleCheckpoint(){
        if (ckptTimer) return;                 // 予約済みなら積み増さない(1frame 毎に timer を張り直さない)
        var wait = Math.max(0, 8000 - (Date.now() - lastCkptAt));
        ckptTimer = setTimeout(function(){
          ckptTimer = null;
          if (window.requestIdleCallback) requestIdleCallback(saveCheckpoint, { timeout: 2000 });
          else saveCheckpoint();
        }, wait);
      }
      // 離脱経路は debounce を待てない ── hidden / pagehide で即座に焼く(bfcache/タブ切替/閉じ)。
      var onHidden = function(){ if (document.visibilityState === 'hidden') saveCheckpoint(); };
      document.addEventListener('visibilitychange', onHidden);
      window.addEventListener('pagehide', saveCheckpoint);
      handle._detachCkpt = function(){
        document.removeEventListener('visibilitychange', onHidden);
        window.removeEventListener('pagehide', saveCheckpoint);
        if (ckptTimer){ clearTimeout(ckptTimer); ckptTimer = null; }
      };

      var proto = location.protocol === 'https:' ? 'wss' : 'ws';
      // opts.claude=true ── 宣言的 workspace 端末: server が session 初回確保時に cwd で `claude` を1回投入する
      // (name=main は server 側で常に投入・ここでは非 main の workspace 端末が明示要求する経路)。
      // token: server がページに注入する global。無ければ付けない(検査は server 側の責務)。
      var tok = window.__IVY_WS_TOKEN;
      var url = proto + '://' + location.host + '/api/termws?name=' + encodeURIComponent(name)
              + (opts.cwd ? '&cwd=' + encodeURIComponent(opts.cwd) : '')
              + (opts.claude ? '&claude=1' : '')
              + (tok ? '&token=' + encodeURIComponent(tok) : '');  // leak-ok ── 値でなく実行時 global の参照
      var ws = new WebSocket(url);
      ws.binaryType = 'arraybuffer';
      handle.ws = ws;
      var enc = new TextEncoder();

      function sendResize(){                   // fit で cols/rows を実寸へ → server が PTY を追従させる
        if (handle.disposed) return;
        try { fitAddon.fit(); } catch(e){}
        if (ws.readyState === 1) ws.send(JSON.stringify({ t:'r', c: term.cols, r: term.rows }));
      }
      handle.fit = sendResize;

      // ── ACK(backpressure)。server は credit を握り、こちらが「描けた」と言った分だけ流す。
      // 送る閾値は 2つ: 64KiB 溜まったら即・出力が 30ms 止んだら trailing timer で(最後の小片が
      // credit を返さず固まるのを防ぐ)。連続ストリーム中は timer が伸び続けるが 64KiB 側が回す。
      var ACK_BYTES = 64 * 1024, ACK_IDLE_MS = 30;
      var lastAckSent = renderedThrough;       // 復元時は checkpoint 値が起点(0 から数え直さない)
      var ackTimer = null;
      function sendAck(){
        if (ackTimer){ clearTimeout(ackTimer); ackTimer = null; }
        if (handle.disposed || ws.readyState !== 1) return;
        if (renderedThrough <= lastAckSent) return;
        ws.send(JSON.stringify({ t:'ack', through: renderedThrough }));
        lastAckSent = renderedThrough;
      }
      function afterRender(){
        if (renderedThrough - lastAckSent >= ACK_BYTES){ sendAck(); return; }
        if (ackTimer) clearTimeout(ackTimer);
        ackTimer = setTimeout(sendAck, ACK_IDLE_MS);
      }

      var resetPending = false;                // {"t":"reset"} を受けた ── 次の出力 frame が食う
      function onControl(text){
        var m = null;
        try { m = JSON.parse(text); } catch(e){ return; }
        if (!m || !m.t) return;
        if (m.t === 'reset'){
          try { term.reset(); } catch(e){}
          resetPending = true;                 // offset の飛びを次 frame で許す印
        } else if (m.t === 'exit'){
          term.write('\r\n\x1b[2m[process exited: ' + m.code + ']\x1b[0m\r\n');
          saveCheckpoint();                    // 閉じない ── buffer は読めるまま残す
        }
      }

      ws.onopen = function(){
        ws.send(JSON.stringify({ t:'hello', through: renderedThrough }));
        sendResize(); term.focus();
      };
      ws.onmessage = function(ev){
        if (typeof ev.data === 'string'){ onControl(ev.data); return; }
        var buf = ev.data;
        if (!buf || buf.byteLength < 8) return;          // header 未満 = 出力 frame でない
        var dv = new DataView(buf);
        // BE u64 を 2つの u32 で読む(offset は実用上 2^53 未満 ── Number で足りる)。
        var startOffset = dv.getUint32(0, false) * 4294967296 + dv.getUint32(4, false);
        var payload = new Uint8Array(buf, 8);
        if (startOffset !== expectedOffset){
          if (!resetPending){                             // 連続性が切れた = 取りこぼし。黙って描かない。
            try { ws.close(1011, 'seq'); } catch(e){}
            return;
          }
          try { term.reset(); } catch(e){}                // reset 直後の飛びは正当 ── 新しい原点として受ける
          renderedThrough = startOffset;
          lastAckSent = startOffset;                      // ACK の起点も原点へ(差分が負に振れない)
        }
        resetPending = false;
        var end = startOffset + payload.byteLength;
        expectedOffset = end;                             // 受領は同期で進む(描画待ちしない)
        term.write(payload, function(){                   // callback = 画面に出た時点 → ここで初めて進む
          renderedThrough = end;
          afterRender();
          scheduleCheckpoint();
        });
      };
      ws.onclose = function(){
        if (ackTimer){ clearTimeout(ackTimer); ackTimer = null; }
        if (!handle.disposed){
          saveCheckpoint();
          term.write('\r\n\x1b[2m[端末が切れました ── タブを開き直すと再接続]\x1b[0m\r\n');
        }
      };
      // 日本語 IME の二重入力対策(Phase 4)── 変換中(compositionstart〜compositionend)は onData を
      // PTY へ流さない。確定文字列は xterm 自身が compositionend で onData に1回だけ流すので、それだけを送る。
      // 二重入力の主因は「変換中に romaji/keydown が onData に漏れて、確定文字列と二重に届く」こと(keyCode 229
      // 前提の脆さ ── Tabby tabby-ime-fix と同型の問題)。composing フラグで変換中の漏れを落とす。
      // 重要: compositionend は capture フェーズで掴む ── xterm 自身の compositionend リスナ(bubble・open 時登録)が
      // 確定文字列を onData へ流すより「先に」composing=false へ戻す必要がある(capture は常に bubble より先に走る)。
      // これを怠ると確定文字列の onData が composing=true で落ち、日本語が一切送れなくなる。
      // ASCII 入力(IME off)は compositionstart が発火しないので composing は常に false ── 挙動は不変(安全)。
      var composing = false;
      if (term.textarea){
        term.textarea.addEventListener('compositionstart', function(){ composing = true; }, true);
        term.textarea.addEventListener('compositionend', function(){ composing = false; }, true);
      }
      term.onData(function(d){                                                          // キーストローク=binary
        if (composing) return;                       // 変換中の漏れは送らない(確定は compositionend 後に来る)
        if (ws.readyState === 1) ws.send(enc.encode(d));
      });
      term.onResize(function(){ if (ws.readyState === 1) ws.send(JSON.stringify({ t:'r', c: term.cols, r: term.rows })); });

      var ro = new ResizeObserver(function(){ sendResize(); });   // gutter ドラッグ/分割/窓変化に追従
      ro.observe(el);
      handle.ro = ro;
      requestAnimationFrame(sendResize);        // open 直後はレイアウト未確定のことがある
    }).catch(function(e){
      el.textContent = '端末アセットの読み込みに失敗: ' + (e && e.message || e);
    });

    handle.dispose = function(){
      handle.disposed = true;
      try { handle._detachCkpt && handle._detachCkpt(); } catch(e){}
      try { handle.ro && handle.ro.disconnect(); } catch(e){}
      try { handle.ws && handle.ws.close(); } catch(e){}
      try { handle.term && handle.term.dispose(); } catch(e){}
    };
    return handle;
  }

  window.IvyTerm = { mount: mount, ready: load };
})();
