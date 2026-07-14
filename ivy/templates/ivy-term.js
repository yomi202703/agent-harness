/* ivy:ivy-term ── in-page xterm.js 端末(canonical 単一ソース)。
   VS Code / Cursor と同じ設計: xterm.js を workbench が in-page で所有し、/api/termws の
   WebSocket が PTY(tmux attach)を配る。旧 ttyd + 別オリジン iframe を退役(2026-07-14)。
   真実は依然 tmux session(host-owned)── この面は stateless view。
   window.IvyTerm.mount(el, {name, cwd, claude}) が端末を貼り handle({dispose,fit,term,ws})を返す。
   claude=true は宣言的 workspace 端末で server に初回1回の `claude` spawn を要求する(/api/termws?claude=1)。
   workbench の中央 term タブと ADE の terminal ペイン/floating が共用する(手写しコピー禁止)。 */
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
                  '/vendor/xterm/addon-unicode11.js'];  // Unicode 11 幅表(全角/曖昧幅の桁ズレ是正)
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
      term.open(el);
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

      var proto = location.protocol === 'https:' ? 'wss' : 'ws';
      // opts.claude=true ── 宣言的 workspace 端末: server が session 初回確保時に cwd で `claude` を1回投入する
      // (name=main は server 側で常に投入・ここでは非 main の workspace 端末が明示要求する経路)。
      var url = proto + '://' + location.host + '/api/termws?name=' + encodeURIComponent(name)
              + (opts.cwd ? '&cwd=' + encodeURIComponent(opts.cwd) : '')
              + (opts.claude ? '&claude=1' : '');
      var ws = new WebSocket(url);
      ws.binaryType = 'arraybuffer';
      handle.ws = ws;
      var enc = new TextEncoder();

      function sendResize(){                   // fit で cols/rows を実寸へ → tmux が window-size latest で追従
        if (handle.disposed) return;
        try { fitAddon.fit(); } catch(e){}
        if (ws.readyState === 1) ws.send(JSON.stringify({ t:'r', c: term.cols, r: term.rows }));
      }
      handle.fit = sendResize;

      ws.onopen = function(){ sendResize(); term.focus(); };
      ws.onmessage = function(ev){
        if (typeof ev.data === 'string') term.write(ev.data);
        else term.write(new Uint8Array(ev.data));
      };
      ws.onclose = function(){
        if (!handle.disposed) term.write('\r\n\x1b[2m[端末が切れました ── タブを開き直すと再接続]\x1b[0m\r\n');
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
      try { handle.ro && handle.ro.disconnect(); } catch(e){}
      try { handle.ws && handle.ws.close(); } catch(e){}
      try { handle.term && handle.term.dispose(); } catch(e){}
    };
    return handle;
  }

  window.IvyTerm = { mount: mount, ready: load };
})();
