// ivy strike webview PoC ── Cursor(VS Code fork)の webview で刺し層を生かせるかの最小実証。
// build 無し・npm 依存ゼロ(vscode API + node builtin のみ)。
//
// 設計(main が確定・T1 brief):
//  1. 設定 ivy.root(既定 ~/.claude/skills/ivy)配下の .ivy/*.html を webview panel で表示。
//  2. 表示時に view HTML のマーカー領域を templates/strike-layer.js の現物で再展開する
//     ── disk の view が古い gen でも常に canonical(gen=18〜 webview 分岐入り)を注入する。
//     展開規約は scripts/rebake.py / templates/ivy-serve.py と同一(逐語踏襲)。
//  3. 刺し層より前に adapter を注入:
//       (a) main[data-strikes] に data-ivy-face="webview" を立て、gen=18 の protocol ガードを迂回。
//       (b) /file と /save の2経路だけ fetch を shim。
//           経路A = http://localhost:8090 への絶対 fetch(webview CSP の connect-src で許可)を先に試す。
//           経路B = ネットワーク/CORS 失敗時に postMessage → 拡張ホストが fs で読み書き(sha12 楽観ロック)。
//  4. 経路B のホスト側は <ivy.root>/.ivy/ 配下の実在 *.strikes.md 限定・新規作成しない・traversal 拒否。
//
// このファイルの純関数(sha12 / expandStrikeLayer / resolveStrikes / handleBridge / buildAdapter /
// buildWebviewHtml)は vscode を参照しないので node 単体テストから require できる。vscode は activate()
// 内で遅延 require する ── 拡張ホスト外(node --check / 単体テスト)では読み込まれない。

'use strict';

const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

// ── sha12: server(ivy-serve.py の sha12)と同一の楽観ロック鍵 = sha256 の先頭12桁 ──────────────
function sha12(buf) {
  const b = Buffer.isBuffer(buf) ? buf : Buffer.from(String(buf), 'utf8');
  return crypto.createHash('sha256').update(b).digest('hex').slice(0, 12);
}

// ── マーカー再展開: view HTML の刺し層マーカー領域を canonical(strike-layer.js)の今の版で焼き直す ──
//    rebake.py 步4 / ivy-serve.py _serve_workbench と同一の置換(逐語踏襲)。gen は canon 冒頭から読む。
function currentGen(canonJs) {
  const m = /gen=(\d+)/.exec(canonJs.slice(0, 1024));
  return m ? m[1] : null;
}
function expandStrikeLayer(html, canonJs) {
  const gen = currentGen(canonJs);
  // 開き〜閉じマーカーを丸ごと、今の canon で置換。閉じは行頭のものだけに掛ける(rebake と同じ ^ 防御 ──
  // canon 内コメントに閉じ文字列が現れても早期終了しない)。マーカー文字列は組み立てて regex にする
  // (canonical の掟に倣い、この source に閉じマーカーの逐語を置かない)。
  const OPEN = '<!-- ivy:strike-layer';
  const CLOSE = '<!-- /ivy:strike-layer -->';
  const re = new RegExp(escapeRe(OPEN) + '[^>]*-->[\\s\\S]*?^' + escapeRe(CLOSE), 'm');
  const replacement = OPEN + ' gen=' + gen + ' -->\n<script>\n' + canonJs + '</script>\n' + CLOSE;
  if (!re.test(html)) return html; // マーカーが無い view はそのまま(rebake と同じく黙って飛ばす)
  return html.replace(re, () => replacement);
}
function escapeRe(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

// ── 経路B(postMessage + fs)ホスト側の書き先解決 ──────────────────────────────────────────────
//    <ivy.root>/.ivy/ 配下の実在 *.strikes.md 限定・新規作成しない・traversal 拒否。
//    src は ivy.root からの相対(例 ".ivy/logic-ivy.strikes.md"・server の resolve_md と同じ基準)。
function resolveStrikes(ivyRoot, src) {
  if (!src || typeof src !== 'string' || !src.endsWith('.strikes.md')) return null;
  let ivyDir, real;
  try {
    ivyDir = fs.realpathSync(path.join(ivyRoot, '.ivy'));
  } catch (e) {
    return null; // .ivy が無い root は対象外
  }
  const abs = path.resolve(ivyRoot, src);
  try {
    real = fs.realpathSync(abs); // 実在必須(新規作成しない)── 無ければ throw → null
  } catch (e) {
    return null;
  }
  // 正規化後に .ivy 配下へ収まることを照合(../ traversal と symlink 逃げを弾く)
  if (real !== ivyDir && !real.startsWith(ivyDir + path.sep)) return null;
  if (!real.endsWith('.strikes.md')) return null;
  try {
    if (!fs.statSync(real).isFile()) return null;
  } catch (e) {
    return null;
  }
  return real;
}

// server(ivy-serve.py の /file・/save)と同一のセマンティクスで応答本体を作る。
// 返り値 {status, text}(text は JSON 文字列)── adapter が Response に包む。
function handleBridge(ivyRoot, msg) {
  const method = (msg && msg.method) || 'GET';
  const p = (msg && msg.path) || '';
  const j = (status, obj) => ({ status, text: JSON.stringify(obj) });
  // /file?src=<rel> ── {content, sha}
  if (p.indexOf('/file') === 0 && method === 'GET') {
    const src = decodeURIComponent(queryParam(p, 'src') || '');
    const real = resolveStrikes(ivyRoot, src);
    if (!real) return j(404, { error: 'not a strikes file' });
    const data = fs.readFileSync(real);
    return j(200, { content: data.toString('utf8'), sha: sha12(data) });
  }
  // /save {src, base_sha, content} ── sha12 楽観ロック(古ければ 409)
  if (p.indexOf('/save') === 0 && method === 'POST') {
    let req;
    try {
      req = JSON.parse(msg.body);
    } catch (e) {
      return j(400, { error: 'bad request body' });
    }
    const real = resolveStrikes(ivyRoot, req && req.src);
    if (!real) return j(404, { error: 'not a strikes file' });
    const current = fs.readFileSync(real);
    if (sha12(current) !== req.base_sha) {
      return j(409, { error: 'file changed on disk', sha: sha12(current) });
    }
    let content = String(req.content);
    if (!content.endsWith('\n')) content += '\n';
    const out = Buffer.from(content, 'utf8');
    fs.writeFileSync(real, out);
    return j(200, { sha: sha12(out) });
  }
  return j(404, { error: 'unknown bridge path' });
}

function queryParam(urlPath, key) {
  const q = urlPath.indexOf('?');
  if (q < 0) return null;
  const params = new URLSearchParams(urlPath.slice(q + 1));
  return params.get(key);
}

// ── webview 内 adapter(刺し層より前に走る)──────────────────────────────────────────────────
//    IIFE 文字列を返す。serverUrl は経路A の宛先。data-ivy-face を立て、/file・/save だけ fetch を shim。
function buildAdapter(serverUrl) {
  return "(function(){\n" +
    "  var SERVER = " + JSON.stringify(serverUrl) + ";\n" +
    "  var vscode = null; try { vscode = acquireVsCodeApi(); } catch (e) {}\n" +
    "  window.__ivyRoute = window.__ivyRoute || {aTry:0, aOk:0, aFail:0, bTry:0, bOk:0, bFail:0, lastErrA:null};\n" +
    "  var main = document.querySelector('main[data-strikes]');\n" +
    "  if (main) main.setAttribute('data-ivy-face', 'webview');\n" +
    "  var seq = 0, waiting = {};\n" +
    "  window.addEventListener('message', function(ev){\n" +
    "    var m = ev.data; if (!m || m.__ivy !== 'reply') return;\n" +
    "    var w = waiting[m.id]; if (!w) return; delete waiting[m.id]; w(m);\n" +
    "  });\n" +
    "  function bridge(method, path, body){\n" +
    "    window.__ivyRoute.bTry++;\n" +
    "    return new Promise(function(resolve, reject){\n" +
    "      if (!vscode) { window.__ivyRoute.bFail++; reject(new Error('no vscode api')); return; }\n" +
    "      var id = ++seq;\n" +
    "      waiting[id] = function(m){\n" +
    "        if (m.error) { window.__ivyRoute.bFail++; reject(new Error(m.error)); return; }\n" +
    "        window.__ivyRoute.bOk++;\n" +
    "        resolve(new Response(m.text, {status: m.status, headers: {'Content-Type': 'application/json'}}));\n" +
    "      };\n" +
    "      vscode.postMessage({__ivy: 'req', id: id, method: method, path: path, body: body});\n" +
    "      setTimeout(function(){ if (waiting[id]) { delete waiting[id]; window.__ivyRoute.bFail++; reject(new Error('bridge timeout')); } }, 5000);\n" +
    "    });\n" +
    "  }\n" +
    "  var nativeFetch = window.fetch ? window.fetch.bind(window) : null;\n" +
    "  window.fetch = function(input, init){\n" +
    "    var url = typeof input === 'string' ? input : (input && input.url);\n" +
    "    if (url && (url.indexOf('/file') === 0 || url.indexOf('/save') === 0)) {\n" +
    "      var method = (init && init.method) || 'GET';\n" +
    "      var body = init && init.body;\n" +
    "      var runB = function(){ return bridge(method, url, body); };\n" +
    "      if (!nativeFetch) return runB();\n" +
    "      window.__ivyRoute.aTry++;\n" +
    "      return nativeFetch(SERVER + url, init).then(function(r){\n" +
    "        window.__ivyRoute.aOk++; return r;\n" +
    "      }).catch(function(errA){\n" +
    "        window.__ivyRoute.aFail++; window.__ivyRoute.lastErrA = String(errA && errA.message || errA); return runB();\n" +
    "      });\n" +
    "    }\n" +
    "    return nativeFetch ? nativeFetch(input, init) : Promise.reject(new Error('no fetch'));\n" +
    "  };\n" +
    "})();\n";
}

// ── 最終 webview HTML: CSP を差し込み、刺し層マーカーの直前へ adapter を注入する ─────────────────
//    cspSource は panel.webview.cspSource(node テストではプレースホルダ可)。serverUrl は connect-src に開ける。
function buildWebviewHtml(viewHtml, canonJs, opts) {
  opts = opts || {};
  const serverUrl = opts.serverUrl || 'http://localhost:8090';
  const cspSource = opts.cspSource || '';
  let html = expandStrikeLayer(viewHtml, canonJs);
  // CSP: 経路A の connect-src に serverUrl(と 127.0.0.1 別名)を開ける。inline script/style は PoC ゆえ許可。
  const connectSrc = [serverUrl, serverUrl.replace('localhost', '127.0.0.1')].join(' ');
  const csp = "default-src 'none'; " +
    "img-src " + cspSource + " https: data: blob:; " +
    "style-src " + cspSource + " 'unsafe-inline'; " +
    "font-src " + cspSource + " data:; " +
    "script-src " + cspSource + " 'unsafe-inline'; " +
    "connect-src " + connectSrc + ";";
  const cspMeta = '<meta http-equiv="Content-Security-Policy" content="' + csp + '">';
  if (/<head[^>]*>/i.test(html)) {
    html = html.replace(/<head[^>]*>/i, (m) => m + '\n' + cspMeta);
  } else {
    html = cspMeta + '\n' + html;
  }
  // adapter を刺し層マーカーの直前へ(刺し層より先に走らせる)。マーカーが無ければ </body> 直前。
  const adapter = '<script>\n' + buildAdapter(serverUrl) + '</script>\n';
  const OPEN = '<!-- ivy:strike-layer';
  if (html.indexOf(OPEN) >= 0) {
    html = html.replace(OPEN, adapter + OPEN);
  } else if (/<\/body>/i.test(html)) {
    html = html.replace(/<\/body>/i, adapter + '</body>');
  } else {
    html = html + adapter;
  }
  return html;
}

function defaultRoot() {
  return path.join(require('node:os').homedir(), '.claude', 'skills', 'ivy');
}

// ── vscode 拡張エントリ(拡張ホストでのみ実行)── vscode は遅延 require ──────────────────────────
function activate(context) {
  const vscode = require('vscode');

  // env 種(e2e 用の seam ── e2e_tree の IVY_ROOT と同格。人の導線/UI は増やさない):
  //   IVY_POC_ROOT     ivy.root の上書き(使い捨て fixture root を差す)
  //   IVY_POC_SERVER   ivy.server の上書き(経路A の宛先)
  //   IVY_POC_AUTOOPEN 起動時に自動で開く view 名(QuickPick を介さず決定的に開く)
  function resolveRoot() {
    if (process.env.IVY_POC_ROOT) return process.env.IVY_POC_ROOT;
    const cfg = vscode.workspace.getConfiguration('ivy').get('root');
    return cfg && cfg.trim() ? cfg.trim() : defaultRoot();
  }
  function resolveServer() {
    if (process.env.IVY_POC_SERVER) return process.env.IVY_POC_SERVER;
    const cfg = vscode.workspace.getConfiguration('ivy').get('server');
    return cfg && cfg.trim() ? cfg.trim() : 'http://localhost:8090';
  }
  // canonical strike-layer.js は ivy.root/templates/strike-layer.js(disk view が古くても常にこれを注入)
  function readCanon(root) {
    const p = path.join(root, 'templates', 'strike-layer.js');
    return fs.readFileSync(p, 'utf8');
  }

  const disposable = vscode.commands.registerCommand('ivy.openView', async () => {
    const root = resolveRoot();
    const ivyDir = path.join(root, '.ivy');
    let views;
    try {
      views = fs.readdirSync(ivyDir).filter((f) => f.endsWith('.html') && !f.endsWith('.seen.html')).sort();
    } catch (e) {
      vscode.window.showErrorMessage('ivy.root 配下に .ivy/ が無い: ' + ivyDir);
      return;
    }
    if (!views.length) {
      vscode.window.showErrorMessage('.ivy/ に view(*.html)が無い: ' + ivyDir);
      return;
    }
    const pick = await vscode.window.showQuickPick(views, { placeHolder: 'Ivy view を選ぶ' });
    if (!pick) return;
    openViewPanel(vscode, context, root, ivyDir, pick, resolveServer());
  });
  context.subscriptions.push(disposable);

  // e2e seam: 起動時に指定 view を自動で開く(QuickPick を経ずに決定的に開く)。
  if (process.env.IVY_POC_AUTOOPEN) {
    const root = resolveRoot();
    const ivyDir = path.join(root, '.ivy');
    try {
      openViewPanel(vscode, context, root, ivyDir, process.env.IVY_POC_AUTOOPEN, resolveServer());
    } catch (e) {
      vscode.window.showErrorMessage('IVY_POC_AUTOOPEN 失敗: ' + (e && e.message || e));
    }
  }
}

function openViewPanel(vscode, context, root, ivyDir, viewName, serverUrl) {
  const panel = vscode.window.createWebviewPanel(
    'ivyView', 'Ivy: ' + viewName, vscode.ViewColumn.One,
    { enableScripts: true, retainContextWhenHidden: true }
  );
  const canonJs = fs.readFileSync(path.join(root, 'templates', 'strike-layer.js'), 'utf8');
  const viewHtml = fs.readFileSync(path.join(ivyDir, viewName), 'utf8');
  panel.webview.html = buildWebviewHtml(viewHtml, canonJs, {
    serverUrl, cspSource: panel.webview.cspSource,
  });
  // 経路B のホスト: adapter からの {__ivy:'req'} を受け、fs で読み書きして {__ivy:'reply'} を返す。
  panel.webview.onDidReceiveMessage((m) => {
    if (!m || m.__ivy !== 'req') return;
    let reply;
    try {
      reply = handleBridge(root, m);
    } catch (e) {
      reply = { status: 500, text: JSON.stringify({ error: String(e && e.message || e) }) };
    }
    reply.__ivy = 'reply';
    reply.id = m.id;
    panel.webview.postMessage(reply);
  }, undefined, context.subscriptions);
  return panel;
}

function deactivate() {}

module.exports = {
  activate,
  deactivate,
  // 単体テスト用の純関数
  sha12,
  currentGen,
  expandStrikeLayer,
  resolveStrikes,
  handleBridge,
  buildAdapter,
  buildWebviewHtml,
  defaultRoot,
};
