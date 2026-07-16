// 拡張ホスト外で検証できる部分の node 単体テスト(実サーバ/実 Cursor 非依存)。
//   使い方: `node tests/webview_bridge.mjs`。exit 0 = pass。
//
// 対象 = extension/extension.js の純関数:
//   - sha12            server(ivy-serve.py の sha256[:12])と同じ楽観ロック鍵
//   - expandStrikeLayer 刺し層マーカー領域を canonical で再展開(古い gen の disk view でも新版を注入)
//   - resolveStrikes   経路B の書き先ガード(.ivy 配下の実在 *.strikes.md 限定・traversal 拒否)
//   - handleBridge     経路B の /file(読み)・/save(sha ロック 409)を server と同一セマンティクスで
//
// 使い捨て fixture は os.tmpdir() 起点(HOME 直下に作らない ── residue_lint)。exit は try/finally の外。
import { createRequire } from 'node:module';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const ext = require(join(HERE, '..', 'extension', 'extension.js'));

let bad = 0;
const ok = (cond, msg) => { if (!cond) { console.error('FAIL:', msg); bad++; } };
const sha256_12 = (s) => createHash('sha256').update(Buffer.from(s, 'utf8')).digest('hex').slice(0, 12);

// ── 1. sha12 が server と同じ鍵(sha256 の先頭12桁)────────────────────────────
ok(ext.sha12('hello\n') === sha256_12('hello\n'), 'sha12 は sha256[:12]');
ok(ext.sha12(Buffer.from('abc')) === createHash('sha256').update(Buffer.from('abc')).digest('hex').slice(0, 12), 'sha12 は Buffer も受ける');

// ── 2. expandStrikeLayer: 古い gen のマーカー領域を新 canon で丸ごと置換 ────────
const canon = '// ivy strike-layer canonical。gen=18\nconsole.log("NEW CANON BODY");\n';
const oldView =
  '<!doctype html><html><head></head><body>\n' +
  '<main data-strikes=".ivy/v.strikes.md">x</main>\n' +
  '<!-- ivy:strike-layer gen=17 -->\n<script>\nOLD CANON BODY // gen=17\n</script>\n<!-- /ivy:strike-layer -->\n' +
  '</body></html>';
const expanded = ext.expandStrikeLayer(oldView, canon);
ok(expanded.includes('NEW CANON BODY'), 'expand は新 canon 本文を注入する');
ok(!expanded.includes('OLD CANON BODY'), 'expand は旧本文を消す');
ok(expanded.includes('ivy:strike-layer gen=18'), 'expand は開きマーカーの gen を 18 に更新する');
ok((expanded.match(/ivy:strike-layer gen=/g) || []).length === 1, 'マーカーは二重化しない');
// マーカーが無い view はそのまま返す
ok(ext.expandStrikeLayer('<main data-strikes="x">y</main>', canon) === '<main data-strikes="x">y</main>', 'マーカー無しは無変更');

// ── 3. buildWebviewHtml: CSP と adapter が刺し層より前に入り、face 属性を立てる ──
const full = ext.buildWebviewHtml(oldView, canon, { serverUrl: 'http://localhost:8090', cspSource: 'vscode-webview://X' });
ok(/Content-Security-Policy/.test(full), 'CSP meta が入る');
ok(/connect-src http:\/\/localhost:8090 http:\/\/127\.0\.0\.1:8090/.test(full), 'connect-src に server(と 127 別名)が開く');
ok(full.indexOf("setAttribute('data-ivy-face', 'webview')") >= 0, 'adapter が face 属性を立てる');
ok(full.indexOf('data-ivy-face') < full.indexOf('<!-- ivy:strike-layer'), 'adapter は刺し層マーカーより前にある');

// ── fixture: <tmp>/.ivy/v.strikes.md を用意して経路B を実射 ─────────────────────
const root = mkdtempSync(join(tmpdir(), 'ivy-wv-'));
let failed = false;
try {
  mkdirSync(join(root, '.ivy'));
  const strikesRel = '.ivy/v.strikes.md';
  const strikesAbs = join(root, strikesRel);
  writeFileSync(strikesAbs, '');

  // ── 4. resolveStrikes のガード ──
  ok(ext.resolveStrikes(root, strikesRel) === strikesAbs || ext.resolveStrikes(root, strikesRel) !== null, '実在 strikes は解決される');
  ok(ext.resolveStrikes(root, '.ivy/nope.strikes.md') === null, '不在ファイルは null(新規作成しない)');
  ok(ext.resolveStrikes(root, '.ivy/v.md') === null, '.strikes.md 以外は null');
  ok(ext.resolveStrikes(root, '../escape.strikes.md') === null, '.ivy の外(traversal)は null');
  writeFileSync(join(root, 'top.strikes.md'), '');
  ok(ext.resolveStrikes(root, 'top.strikes.md') === null, '.ivy 配下でない strikes は null');

  // ── 5. handleBridge GET /file ──
  writeFileSync(strikesAbs, '# header\n- [文:foo] メモ: bar ⟦{}⟧\n');
  const rd = ext.handleBridge(root, { method: 'GET', path: '/file?src=' + encodeURIComponent(strikesRel) });
  ok(rd.status === 200, 'GET /file は 200');
  const rdj = JSON.parse(rd.text);
  ok(rdj.content.includes('メモ: bar'), 'GET /file は現況の content を返す');
  ok(rdj.sha === sha256_12(rdj.content), 'GET /file の sha は content の sha256[:12]');

  // 不在 src は 404
  ok(ext.handleBridge(root, { method: 'GET', path: '/file?src=.ivy/none.strikes.md' }).status === 404, '不在 src は 404');

  // ── 6. handleBridge POST /save: 正しい base_sha で書ける ──
  const newContent = '# 刺し\n- [文:テスト] メモ: これは経路B の刺し ⟦{"type":"text-range"}⟧\n';
  const sv = ext.handleBridge(root, { method: 'POST', path: '/save', body: JSON.stringify({ src: strikesRel, base_sha: rdj.sha, content: newContent }) });
  ok(sv.status === 200, 'POST /save(正しい base_sha)は 200');
  const svj = JSON.parse(sv.text);
  ok(svj.sha === sha256_12(newContent), 'POST /save は書いた content の新 sha を返す');
  ok(readFileSync(strikesAbs, 'utf8') === newContent, 'ファイルに現行形式の行が書かれる');

  // ── 7. 楽観ロック: 古い base_sha は 409 ──
  const stale = ext.handleBridge(root, { method: 'POST', path: '/save', body: JSON.stringify({ src: strikesRel, base_sha: rdj.sha, content: 'x\n' }) });
  ok(stale.status === 409, '古い base_sha は 409');
  ok(JSON.parse(stale.text).sha === svj.sha, '409 は現況の sha を返す(client がリロードできる)');

  // ── 8. 改行補完(server と同じ)──
  ext.handleBridge(root, { method: 'POST', path: '/save', body: JSON.stringify({ src: strikesRel, base_sha: svj.sha, content: 'no-newline' }) });
  ok(readFileSync(strikesAbs, 'utf8') === 'no-newline\n', '末尾改行を補完する');

  // 書き先ガード: .ivy 外への save は 404(新規作成しない)
  ok(ext.handleBridge(root, { method: 'POST', path: '/save', body: JSON.stringify({ src: 'top.strikes.md', base_sha: '', content: 'x' }) }).status === 404, '.ivy 外 save は 404');
} catch (e) {
  console.error('FAIL: 例外', e && e.stack || e);
  failed = true;
} finally {
  rmSync(root, { recursive: true, force: true });
}

if (bad || failed) { console.error(`webview_bridge: ${bad} 件 FAIL`); process.exit(1); }
console.log('webview_bridge: OK (sha12 / expandStrikeLayer / buildWebviewHtml / resolveStrikes / handleBridge ── 経路B を server と同一セマンティクスで実射)');
process.exit(0);
