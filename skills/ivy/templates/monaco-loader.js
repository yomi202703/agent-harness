/* ══ Monaco ローダー(canonical 単一ソース)══
   window.IvyMonaco.ready() → Promise<monaco>。AMD loader を /vendor/monaco から遅延ロード(1回だけ)。
   配信時に ivy-serve.py が <!-- ivy:monaco-loader --> マーカーへ展開する(strike-layer と同型)。

   2026-07-15 に ADE(ade-screen-30-rightbar.js)から救出した。元は ADE の diff ビュー用に書かれ、
   workbench の file/code タブが window.ADE.monacoReady() として相乗りしていた ── ivy の中核である
   ファイル編集が ADE に依存する形で、ADE 退役の障害になっていた(_dev/plan/ade-retirement.md Phase 0)。
   このモジュールは ADE にも workbench にも依存しない(location.origin と /vendor/monaco だけ)。

   資産(/vendor/monaco)が無い/読めない時は reject する ── 呼び側が fallback を持つ
   (workbench = textarea / codeRender)。 */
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
    return _p;
  }
  window.IvyMonaco = { ready: ready };
})();
