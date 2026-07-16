/* ══ Monaco ローダー(canonical 単一ソース)══
   window.IvyMonaco.ready() → Promise<monaco>。AMD loader を /vendor/monaco から遅延ロード(1回だけ)。
   配信時に ivy-serve.py が <!-- ivy:monaco-loader --> マーカーへ展開する(strike-layer と同型)。

   workbench の file/code タブから使い、location.origin と /vendor/monaco だけに依存する。

   資産(/vendor/monaco)が無い/読めない時は reject する ── 呼び側が fallback を持つ
   (workbench = textarea / codeRender)。失敗はキャッシュしない(bugs/2026-07-16_monaco-loader-caches-rejection.md)。 */
(function(){
  var _p = null;
  function ready(){
    if (_p) return _p;
    _p = new Promise(function(resolve, reject){
      if (window.monaco && window.monaco.editor) return resolve(window.monaco);
      window.MonacoEnvironment = { getWorkerUrl: function(){
        // root = 資産の根(vs の親)。worker 内 AMD はモジュール ID 'vs/language/...' を baseUrl から
        // 解決するので baseUrl は vs 自身でなく親を指す。importScripts は実ファイルなので vs/ を含む。
        // この2つを1変数に兼ねると /vendor/monaco/vs/vs/... の 404 になる
        // (bugs/2026-07-15_monaco-worker-baseurl-double-vs.md)。
        var root = location.origin + '/vendor/monaco/';
        return 'data:text/javascript;charset=utf-8,' + encodeURIComponent(
          "self.MonacoEnvironment={baseUrl:'" + root + "'};importScripts('" + root + "vs/base/worker/workerMain.js');");
      }};
      function loadViaRequire(){
        try {
          window.require.config({ paths: { vs: '/vendor/monaco/vs' } });
          window.require(['vs/editor/editor.main'], function(){ resolve(window.monaco); }, reject);
        } catch (e){ reject(e); }
      }
      // 前回の <script> 注入で AMD loader(window.require)は既に居る(loader.js 自体は読めていて、
      // editor.main 側だけが失敗した再試行)── <script> を二重に足さず直接 require する。
      if (window.require && window.require.config) { loadViaRequire(); return; }
      var s = document.createElement('script');
      s.src = '/vendor/monaco/vs/loader.js';
      s.onload = loadViaRequire;
      s.onerror = function(){ reject(new Error('monaco loader 404')); };
      document.head.appendChild(s);
    });
    // 失敗をキャッシュしない ── 一度の読み込み失敗(server 再起動との重なり等)で reload まで
    // 全タブが fallback に固着するのを防ぐ(external-fallback-sticky と同型の穴)。この回の呼び手
    // には rejected をそのまま返し、次の ready() 呼び出しから再試行させる。
    _p.catch(function(){ _p = null; });
    return _p;
  }
  window.IvyMonaco = { ready: ready };
})();
