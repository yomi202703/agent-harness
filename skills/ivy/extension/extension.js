// ivy-cursor ── ivy の差別化(view 一覧・刺し層・刺しミラー・live reload)を Cursor(VS Code fork)へ
// 移植した拡張本体。段階1 PoC(経路A/B の実証)の決着を受け、経路は B(postMessage + 拡張ホスト fs)
// 一本に畳んだ ── server(:8090)非依存で完結する。build 無し・npm 依存ゼロ(vscode API + node builtin のみ)。
//
// 構成:
//  1. view 一覧 = activity bar の Ivy コンテナ内 TreeView。対象 = workspace folders の .ivy/*.html と
//     設定 ivy.root(既定 ~/.claude/skills/ivy)の union(重複は実パスで排除・.seen.html 除外)。
//     各行に freshness(rebake の data-hash-src 規約と同一計算で fresh/stale)を表示。
//  2. view 表示 = webview panel。表示時に刺し層マーカー領域を canonical(templates/strike-layer.js の
//     今の版)で再展開し(disk が古い gen でも常に webview 分岐入りを注入)、刺し層より前に adapter を
//     注入する。adapter は main[data-ivy-face="webview"] を立てて protocol ガードを迂回し、/file・/save
//     の fetch を postMessage(経路B)へ shim する。
//  3. 刺しミラー = status bar。非空 *.strikes.md の刺し行(`- [` 行)合計を「刺し N」で表示(0 なら非表示・
//     クリックで該当 strikes md を開く)。押し付け層(送信・起床・宛先解決)は持たない ── 表示鮮度のみ。
//  4. live reload = FileSystemWatcher。.ivy/*.html の変更で開いている該当 webview を再構築する
//     (retainContextWhenHidden は使わない ── view は生成物で状態が無く、開き直しで安く再構築。
//     刺し状態は再構築時の /file 再読込で復元される)。
//
// このファイルの純関数(sha12 / currentGen / expandStrikeLayer / resolveStrikes / handleBridge /
// buildAdapter / buildWebviewHtml / viewFreshness / countStrikeLines / listViews / listStrikeFiles /
// defaultRoot)は vscode を参照しないので node 単体テストから require できる。vscode は activate() 内で
// 遅延 require する ── 拡張ホスト外(node --check / 単体テスト)では読み込まれない。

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
  // canon 内コメントに閉じ文字列が現れても早期終了しない)。マーカー文字列はここに逐語で置いてから
  // escapeRe で regex 化する ── このファイルは canonical ではない(canonical = templates/*)ので、
  // 「コメントに逐語を置かない」掟(canonical 限定)には縛られない。組み立ては escape の都合。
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

// ── freshness: rebake.py 步2 の data-hash-src 規約と同一計算で fresh/stale を判定 ──────────────────
//    data-hash-src(repo ルート相対・空白区切り・連結順)のファイルを連結した sha256 先頭12桁が、
//    view 内 <span class="rev">…</span> の値と一致すれば 'fresh'、違えば 'stale'。
//    ハッシュ規約を持たない view(grill/logic-tokens など data-hash-src が無い)や、参照元が読めない
//    (欠損)場合は null を返す ── 嘘の freshness を出さない。
//    root = rebake と同じく realpath(view) の .ivy の親(dirname を2回)。
function viewFreshness(viewRealPath) {
  let html;
  try { html = fs.readFileSync(viewRealPath, 'utf8'); } catch (e) { return null; }
  const srcM = /data-hash-src="([^"()]+)"/.exec(html);
  const revM = /<span class="rev">([0-9a-f]{12})<\/span>/.exec(html);
  if (!srcM || !revM) return null;                     // 鮮度規約を持たない view は判定不能 → 表示しない
  const root = path.dirname(path.dirname(viewRealPath));
  const srcs = srcM[1].split(/\s+/).filter(Boolean);
  const bufs = [];
  for (const s of srcs) {
    try { bufs.push(fs.readFileSync(path.join(root, s))); }
    catch (e) { return null; }                         // 参照元が読めない → 近似せず判定不能
  }
  return sha12(Buffer.concat(bufs)) === revM[1] ? 'fresh' : 'stale';
}

// ── 刺し行の数え: strikes md の `- [` 行(1件1行)を数える。刺しミラー(status bar)の現物 ──────────
//    「焼いた=claude がまだ畳んでいない刺し」= strikes ファイルに残っている刺し行そのもの。
function countStrikeLines(text) {
  if (!text) return 0;
  return (text.match(/^- \[/gm) || []).length;
}

// ── view 列挙: roots(各 root の直下に .ivy/ がある)を走査し .ivy/*.html を集める。──────────────
//    .seen.html は除外・実パスで重複排除(workspace folder と ivy.root が同じ dir を指す時の二重を消す)。
//    返り値 = [{name, path(宣言パス), real(realpath), root}]。root は freshness/strikes の基準に使う。
function listViews(roots) {
  const seen = new Set();
  const out = [];
  for (const root of roots) {
    const ivyDir = path.join(root, '.ivy');
    let files;
    try { files = fs.readdirSync(ivyDir); } catch (e) { continue; }
    for (const f of files.sort()) {
      if (!f.endsWith('.html') || f.endsWith('.seen.html')) continue;
      const abs = path.join(ivyDir, f);
      let real;
      try { real = fs.realpathSync(abs); } catch (e) { continue; }
      if (seen.has(real)) continue;
      seen.add(real);
      out.push({ name: f, path: abs, real, root });
    }
  }
  return out;
}

// ── strikes 列挙: roots の .ivy/*.strikes.md を集める(実パス重複排除)── 刺しミラーの走査源 ──────
function listStrikeFiles(roots) {
  const seen = new Set();
  const out = [];
  for (const root of roots) {
    const ivyDir = path.join(root, '.ivy');
    let files;
    try { files = fs.readdirSync(ivyDir); } catch (e) { continue; }
    for (const f of files.sort()) {
      if (!f.endsWith('.strikes.md')) continue;
      const abs = path.join(ivyDir, f);
      let real;
      try { real = fs.realpathSync(abs); } catch (e) { continue; }
      if (seen.has(real)) continue;
      seen.add(real);
      out.push(real);
    }
  }
  return out;
}

// ── 刺し集計: 非空 strikes の刺し行合計と、刺しのあるファイル一覧を返す。status bar の表示鮮度用。────
function tallyStrikes(roots) {
  let total = 0;
  const files = [];
  for (const real of listStrikeFiles(roots)) {
    let text = '';
    try { text = fs.readFileSync(real, 'utf8'); } catch (e) { continue; }
    const c = countStrikeLines(text);
    if (c > 0) { total += c; files.push({ path: real, count: c }); }
  }
  return { total, files };
}

// ── 経路B(postMessage + fs)ホスト側の書き先解決 ──────────────────────────────────────────────
//    <root>/.ivy/ 配下の実在 *.strikes.md 限定・新規作成しない・traversal 拒否。
//    src は root からの相対(例 ".ivy/logic-ivy.strikes.md"・server の resolve_md と同じ基準)。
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
  // /file?src=<rel> ── {content, sha}。queryParam は URLSearchParams で decode 済み(二重 decode しない)。
  if (p.indexOf('/file') === 0 && method === 'GET') {
    const src = queryParam(p, 'src') || '';
    const real = resolveStrikes(ivyRoot, src);
    if (!real) return j(404, { error: 'not a strikes file' });
    const data = fs.readFileSync(real);
    return j(200, { content: data.toString('utf8'), sha: sha12(data) });
  }
  // /save {src, base_sha, content} ── sha12 楽観ロック(古ければ 409)。
  // content 欠落は 400(server の _save が KeyError → "bad request body" を返すのに揃える ── 文字列
  // "undefined" を書かない)。
  if (p.indexOf('/save') === 0 && method === 'POST') {
    let req;
    try {
      req = JSON.parse(msg.body);
    } catch (e) {
      return j(400, { error: 'bad request body' });
    }
    if (!req || typeof req.content !== 'string') return j(400, { error: 'bad request body' });
    const real = resolveStrikes(ivyRoot, req.src);
    if (!real) return j(404, { error: 'not a strikes file' });
    const current = fs.readFileSync(real);
    if (sha12(current) !== req.base_sha) {
      return j(409, { error: 'file changed on disk', sha: sha12(current) });
    }
    let content = req.content;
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
//    IIFE 文字列を返す。data-ivy-face を立て、/file・/save の fetch を経路B(postMessage)へ shim する。
//    経路A(:8090 への絶対 fetch)は撤去した ── 段階1 で構造的不成立(vscode-webview: origin は server の
//    CORS 反射に載らない)が確定済み。__ivyRoute は経路B の観測(試行/成否)だけを数える。
function buildAdapter() {
  return "(function(){\n" +
    "  var vscode = null; try { vscode = acquireVsCodeApi(); } catch (e) {}\n" +
    "  window.__ivyRoute = window.__ivyRoute || {bTry:0, bOk:0, bFail:0, lastErr:null};\n" +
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
    "      if (!vscode) { window.__ivyRoute.bFail++; window.__ivyRoute.lastErr='no vscode api'; reject(new Error('no vscode api')); return; }\n" +
    "      var id = ++seq;\n" +
    "      waiting[id] = function(m){\n" +
    "        if (m.error) { window.__ivyRoute.bFail++; window.__ivyRoute.lastErr=String(m.error); reject(new Error(m.error)); return; }\n" +
    "        window.__ivyRoute.bOk++;\n" +
    "        resolve(new Response(m.text, {status: m.status, headers: {'Content-Type': 'application/json'}}));\n" +
    "      };\n" +
    "      vscode.postMessage({__ivy: 'req', id: id, method: method, path: path, body: body});\n" +
    "      setTimeout(function(){ if (waiting[id]) { delete waiting[id]; window.__ivyRoute.bFail++; window.__ivyRoute.lastErr='bridge timeout'; reject(new Error('bridge timeout')); } }, 5000);\n" +
    "    });\n" +
    "  }\n" +
    "  var nativeFetch = window.fetch ? window.fetch.bind(window) : null;\n" +
    "  window.fetch = function(input, init){\n" +
    "    var url = typeof input === 'string' ? input : (input && input.url);\n" +
    "    if (url && (url.indexOf('/file') === 0 || url.indexOf('/save') === 0)) {\n" +
    "      var method = (init && init.method) || 'GET';\n" +
    "      return bridge(method, url, init && init.body);\n" +
    "    }\n" +
    "    return nativeFetch ? nativeFetch(input, init) : Promise.reject(new Error('no fetch'));\n" +
    "  };\n" +
    "})();\n";
}

// ── 最終 webview HTML: CSP を差し込み、刺し層マーカーの直前へ adapter を注入する ─────────────────
//    cspSource は panel.webview.cspSource(node テストではプレースホルダ可)。経路A 撤去に伴い
//    connect-src は閉じる('none')── /file・/save は adapter が postMessage へ迂回し、network は張らない。
//    残る fetch/EventSource(/api/viewevents・/api/layoutreport・/api/open)は connect-src 'none' で
//    黙って落ち、刺し層側の try/catch/silent-fail が受ける(live reload はホスト側 watcher が担う)。
function buildWebviewHtml(viewHtml, canonJs, opts) {
  opts = opts || {};
  let html = expandStrikeLayer(viewHtml, canonJs);
  const cspSource = opts.cspSource || '';
  const csp = "default-src 'none'; " +
    "img-src " + cspSource + " https: data: blob:; " +
    "style-src " + cspSource + " 'unsafe-inline'; " +
    "font-src " + cspSource + " data:; " +
    "script-src " + cspSource + " 'unsafe-inline'; " +
    "connect-src 'none';";
  const cspMeta = '<meta http-equiv="Content-Security-Policy" content="' + csp + '">';
  if (/<head[^>]*>/i.test(html)) {
    html = html.replace(/<head[^>]*>/i, (m) => m + '\n' + cspMeta);
  } else {
    html = cspMeta + '\n' + html;
  }
  // adapter を刺し層マーカーの直前へ(刺し層より先に走らせる)。マーカーが無ければ </body> 直前。
  const adapter = '<script>\n' + buildAdapter() + '</script>\n';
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

// ─────────────────────────────────────────────────────────────────────────────────────────────
// vscode 拡張エントリ(拡張ホストでのみ実行)── vscode は遅延 require。
// ─────────────────────────────────────────────────────────────────────────────────────────────
function activate(context) {
  const vscode = require('vscode');

  // env 種(e2e 用の seam ── e2e_tree の IVY_ROOT と同格。人の導線/UI は増やさない):
  //   IVY_POC_ROOT     ivy.root の上書き(使い捨て fixture root を差す)
  //   IVY_POC_AUTOOPEN 起動時に自動で開く view 名(TreeView クリックを介さず決定的に開く)
  function configuredRoot() {
    if (process.env.IVY_POC_ROOT) return process.env.IVY_POC_ROOT;
    const cfg = vscode.workspace.getConfiguration('ivy').get('root');
    return cfg && cfg.trim() ? cfg.trim() : defaultRoot();
  }
  // 走査対象 root の集合 = workspace folders ∪ {ivy.root}(listViews/tallyStrikes が実パスで重複排除)。
  function resolveRoots() {
    const roots = [];
    const folders = vscode.workspace.workspaceFolders || [];
    for (const f of folders) roots.push(f.uri.fsPath);
    roots.push(configuredRoot());
    return roots;
  }
  // canonical strike-layer.js は「今の版」を常に注入する。候補 root の templates/strike-layer.js を順に
  // 探し、最初に読めたものを使う(fixture root → ivy.root → 既定 ~/.claude/skills/ivy の順)。
  function readCanonJs(viewRoot) {
    const cands = [viewRoot, configuredRoot(), defaultRoot()];
    for (const r of cands) {
      const p = path.join(r, 'templates', 'strike-layer.js');
      try { return fs.readFileSync(p, 'utf8'); } catch (e) { /* 次の候補へ */ }
    }
    throw new Error('canonical strike-layer.js が見つからない(templates/strike-layer.js)');
  }

  // 開いている webview パネル: view の realpath → {panel, render}。live reload が render() を呼ぶ。
  const openPanels = new Map();

  function openViewPanel(view) {
    // view = {name, real, root}
    const existing = openPanels.get(view.real);
    if (existing) { existing.panel.reveal(); return existing.panel; }
    const panel = vscode.window.createWebviewPanel(
      'ivyView', 'Ivy: ' + view.name, vscode.ViewColumn.Active,
      { enableScripts: true }   // retainContextWhenHidden は使わない(隠れたら捨てて開き直しで再構築)
    );
    const render = () => {
      let canonJs, viewHtml;
      try {
        canonJs = readCanonJs(view.root);
        viewHtml = fs.readFileSync(view.real, 'utf8');
      } catch (e) {
        panel.webview.html = '<body style="font-family:sans-serif;padding:2rem">view を読めない: ' +
          String(e && e.message || e) + '</body>';
        return;
      }
      panel.webview.html = buildWebviewHtml(viewHtml, canonJs, { cspSource: panel.webview.cspSource });
    };
    // 経路B のホスト: adapter からの {__ivy:'req'} を受け、fs で読み書きして {__ivy:'reply'} を返す。
    panel.webview.onDidReceiveMessage((m) => {
      if (!m || m.__ivy !== 'req') return;
      let reply;
      try {
        reply = handleBridge(view.root, m);
      } catch (e) {
        reply = { status: 500, text: JSON.stringify({ error: String(e && e.message || e) }) };
      }
      reply.__ivy = 'reply';
      reply.id = m.id;
      panel.webview.postMessage(reply);
    }, undefined, context.subscriptions);
    panel.onDidDispose(() => { openPanels.delete(view.real); }, undefined, context.subscriptions);
    openPanels.set(view.real, { panel, render });
    render();
    return panel;
  }

  // ── TreeView(view 一覧 + freshness)──────────────────────────────────────────────────────────
  const treeChanged = new vscode.EventEmitter();
  const treeProvider = {
    onDidChangeTreeData: treeChanged.event,
    getTreeItem(el) { return el; },
    getChildren() {
      const views = listViews(resolveRoots());
      if (!views.length) {
        const empty = new vscode.TreeItem('view が無い(.ivy/*.html)', vscode.TreeItemCollapsibleState.None);
        empty.iconPath = new vscode.ThemeIcon('info');
        return [empty];
      }
      return views.map((v) => {
        const item = new vscode.TreeItem(v.name, vscode.TreeItemCollapsibleState.None);
        const fresh = viewFreshness(v.real);
        if (fresh === 'fresh') {
          item.description = 'fresh';
          item.iconPath = new vscode.ThemeIcon('pass', new vscode.ThemeColor('charts.green'));
        } else if (fresh === 'stale') {
          item.description = 'stale';
          item.iconPath = new vscode.ThemeIcon('warning', new vscode.ThemeColor('charts.yellow'));
        } else {
          item.iconPath = new vscode.ThemeIcon('file');   // 鮮度規約が無い view(嘘の freshness は出さない)
        }
        item.tooltip = v.real + (fresh ? ' — ' + fresh : ' — freshness 判定不能');
        item.resourceUri = vscode.Uri.file(v.real);
        item.command = { command: 'ivy.openViewItem', title: 'Open Ivy view', arguments: [v] };
        return item;
      });
    },
  };
  context.subscriptions.push(vscode.window.registerTreeDataProvider('ivyViews', treeProvider));
  const refreshTree = () => treeChanged.fire();

  // ── 刺しミラー(status bar)────────────────────────────────────────────────────────────────────
  const strikeBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 100);
  strikeBar.command = 'ivy.openStrikes';
  context.subscriptions.push(strikeBar);
  function updateStrikeBar() {
    const { total } = tallyStrikes(resolveRoots());
    if (total > 0) {
      strikeBar.text = '$(pinned) 刺し ' + total;
      strikeBar.tooltip = '未畳みの刺し ' + total + ' 件(クリックで strikes を開く)';
      strikeBar.show();
    } else {
      strikeBar.hide();
    }
  }

  // ── commands ──────────────────────────────────────────────────────────────────────────────────
  context.subscriptions.push(
    vscode.commands.registerCommand('ivy.openViewItem', (v) => { if (v) openViewPanel(v); }),
    vscode.commands.registerCommand('ivy.refresh', () => { refreshTree(); updateStrikeBar(); }),
    vscode.commands.registerCommand('ivy.openView', async () => {
      const views = listViews(resolveRoots());
      if (!views.length) { vscode.window.showErrorMessage('Ivy: view(.ivy/*.html)が無い'); return; }
      const pick = await vscode.window.showQuickPick(
        views.map((v) => ({ label: v.name, description: viewFreshness(v.real) || '', view: v })),
        { placeHolder: 'Ivy view を選ぶ' });
      if (pick) openViewPanel(pick.view);
    }),
    vscode.commands.registerCommand('ivy.openStrikes', async () => {
      const { files } = tallyStrikes(resolveRoots());
      if (!files.length) { vscode.window.showInformationMessage('Ivy: 未畳みの刺しは無い'); return; }
      let target = files[0].path;
      if (files.length > 1) {
        const pick = await vscode.window.showQuickPick(
          files.map((f) => ({ label: path.basename(f.path), description: '刺し ' + f.count, path: f.path })),
          { placeHolder: '刺しのある strikes を開く' });
        if (!pick) return;
        target = pick.path;
      }
      const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(target));
      vscode.window.showTextDocument(doc);
    }),
  );

  // ── FileSystemWatcher: html 変更 → live reload + tree 再描画 / strikes 変更 → 刺しミラー更新 ────────
  //    表示鮮度のためだけの watcher(押し付け層ではない ── 計画が明示的に許容)。root 毎に .ivy/ 直下を
  //    見る(workspace 外の ivy.root も RelativePattern で拾える)。root は実パスで重複排除する。
  const watchedRoots = new Set();
  function watchRoot(root) {
    let realIvy;
    try { realIvy = fs.realpathSync(path.join(root, '.ivy')); } catch (e) { return; }
    if (watchedRoots.has(realIvy)) return;
    watchedRoots.add(realIvy);
    const base = vscode.Uri.file(path.join(root, '.ivy'));
    const htmlW = vscode.workspace.createFileSystemWatcher(new vscode.RelativePattern(base, '*.html'));
    const onHtml = (uri) => {
      refreshTree();
      let real;
      try { real = fs.realpathSync(uri.fsPath); } catch (e) { real = uri.fsPath; }
      const entry = openPanels.get(real);
      if (entry) entry.render();   // 開いている該当 webview を再構築(rebake 後の自動反映)
    };
    htmlW.onDidChange(onHtml); htmlW.onDidCreate(onHtml); htmlW.onDidDelete((u) => { refreshTree(); });
    const strikeW = vscode.workspace.createFileSystemWatcher(new vscode.RelativePattern(base, '*.strikes.md'));
    const onStrike = () => updateStrikeBar();
    strikeW.onDidChange(onStrike); strikeW.onDidCreate(onStrike); strikeW.onDidDelete(onStrike);
    context.subscriptions.push(htmlW, strikeW);
  }
  function refreshWatchers() { for (const r of resolveRoots()) watchRoot(r); }
  refreshWatchers();
  context.subscriptions.push(vscode.workspace.onDidChangeWorkspaceFolders(() => {
    refreshWatchers(); refreshTree(); updateStrikeBar();
  }));

  // 初期化
  updateStrikeBar();

  // e2e seam: 起動時に指定 view を自動で開く(TreeView クリックを経ず決定的に開く)。
  if (process.env.IVY_POC_AUTOOPEN) {
    const target = listViews(resolveRoots()).find((v) => v.name === process.env.IVY_POC_AUTOOPEN);
    if (target) {
      try { openViewPanel(target); }
      catch (e) { vscode.window.showErrorMessage('IVY_POC_AUTOOPEN 失敗: ' + (e && e.message || e)); }
    }
  }
}

function deactivate() {}

module.exports = {
  activate,
  deactivate,
  // 単体テスト用の純関数
  sha12,
  currentGen,
  expandStrikeLayer,
  viewFreshness,
  countStrikeLines,
  listViews,
  listStrikeFiles,
  tallyStrikes,
  resolveStrikes,
  handleBridge,
  buildAdapter,
  buildWebviewHtml,
  defaultRoot,
};
