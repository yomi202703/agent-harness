// 拡張ホスト外で検証できる部分の node 単体テスト(実サーバ/実 Cursor 非依存)。
//   使い方: `node tests/webview_bridge.mjs`。exit 0 = pass。
//
// 対象 = extension/extension.js の純関数:
//   - sha12             server(ivy-serve.py の sha256[:12])と同じ楽観ロック鍵
//   - expandStrikeLayer 刺し層マーカー領域を canonical で再展開(古い gen の disk view でも新版を注入)
//   - buildAdapter/Html 経路B 一本(経路A 撤去)・connect-src 'none'・face 属性を刺し層より前に立てる
//   - resolveStrikes    経路B の書き先ガード(.ivy 配下の実在 *.strikes.md 限定・traversal 拒否)
//   - handleBridge      経路B の /file(読み・二重 decode しない)・/save(sha ロック 409・content 欠落 400)
//   - viewFreshness     rebake の data-hash-src 規約と同一計算で fresh/stale/判定不能
//   - countStrikeLines  刺しミラーの数え(`- [` 行)
//   - listViews/tallyStrikes  view 列挙(重複排除・.seen.html 除外)と刺し集計
//
// 使い捨て fixture は os.tmpdir() 起点(HOME 直下に作らない ── residue_lint)。exit は try/finally の外。
import { createRequire } from 'node:module';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync, symlinkSync } from 'node:fs';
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
const canon = '// ivy strike-layer canonical。gen=19\nconsole.log("NEW CANON BODY");\n';
const oldView =
  '<!doctype html><html><head></head><body>\n' +
  '<main data-strikes=".ivy/v.strikes.md">x</main>\n' +
  '<!-- ivy:strike-layer gen=17 -->\n<script>\nOLD CANON BODY // gen=17\n</script>\n<!-- /ivy:strike-layer -->\n' +
  '</body></html>';
const expanded = ext.expandStrikeLayer(oldView, canon);
ok(expanded.includes('NEW CANON BODY'), 'expand は新 canon 本文を注入する');
ok(!expanded.includes('OLD CANON BODY'), 'expand は旧本文を消す');
ok(expanded.includes('ivy:strike-layer gen=19'), 'expand は開きマーカーの gen を 19 に更新する');
ok((expanded.match(/ivy:strike-layer gen=/g) || []).length === 1, 'マーカーは二重化しない');
ok(ext.expandStrikeLayer('<main data-strikes="x">y</main>', canon) === '<main data-strikes="x">y</main>', 'マーカー無しは無変更');

// ── 3. buildWebviewHtml: CSP と adapter が刺し層より前に入り、face 属性を立てる ──
//    経路A 撤去 ── connect-src は 'none'(server への絶対 fetch は張らない)。
const full = ext.buildWebviewHtml(oldView, canon, { cspSource: 'vscode-webview://X' });
ok(/Content-Security-Policy/.test(full), 'CSP meta が入る');
ok(/connect-src 'none';/.test(full), "connect-src は 'none'(経路A 撤去)");
ok(!/localhost:8090/.test(full), '経路A の宛先(localhost:8090)は残っていない');
ok(full.indexOf("setAttribute('data-ivy-face', 'webview')") >= 0, 'adapter が face 属性を立てる');
ok(full.indexOf('data-ivy-face') < full.indexOf('<!-- ivy:strike-layer'), 'adapter は刺し層マーカーより前にある');

// ── 4. buildAdapter: 経路B のみ(経路A の nativeFetch(SERVER+url)分岐が無い)──
const adapter = ext.buildAdapter();
ok(/__ivy: 'req'/.test(adapter), 'adapter は postMessage(経路B)で bridge する');
ok(!/aTry|aOk|aFail/.test(adapter), '経路A のカウンタ(aTry/aOk/aFail)は撤去済み');
ok(!/nativeFetch\(SERVER/.test(adapter), '経路A の絶対 fetch(SERVER + url)は撤去済み');

// ── 5. countStrikeLines: `- [` 行を数える ──────────────────────────────────────
ok(ext.countStrikeLines('') === 0, '空は 0');
ok(ext.countStrikeLines('# header\n- [文:a] メモ: x\n- [任意:b] メモ: y\n') === 2, '刺し 2 行を数える');
ok(ext.countStrikeLines('# header だけ\n本文\n') === 0, '刺し行が無ければ 0');

// ── fixture: <tmp>/.ivy/v.strikes.md を用意して経路B/列挙/集計を実射 ─────────────
const root = mkdtempSync(join(tmpdir(), 'ivy-wv-'));
let failed = false;
try {
  mkdirSync(join(root, '.ivy'));
  const strikesRel = '.ivy/v.strikes.md';
  const strikesAbs = join(root, strikesRel);
  writeFileSync(strikesAbs, '');

  // ── 6. resolveStrikes のガード ──
  ok(ext.resolveStrikes(root, strikesRel) !== null, '実在 strikes は解決される');
  ok(ext.resolveStrikes(root, '.ivy/nope.strikes.md') === null, '不在ファイルは null(新規作成しない)');
  ok(ext.resolveStrikes(root, '.ivy/v.md') === null, '.strikes.md 以外は null');
  ok(ext.resolveStrikes(root, '../escape.strikes.md') === null, '.ivy の外(traversal)は null');
  writeFileSync(join(root, 'top.strikes.md'), '');
  ok(ext.resolveStrikes(root, 'top.strikes.md') === null, '.ivy 配下でない strikes は null');

  // ── 7. handleBridge GET /file(src の二重 decode をしない)──
  writeFileSync(strikesAbs, '# header\n- [文:foo] メモ: bar ⟦{}⟧\n');
  const rd = ext.handleBridge(root, { method: 'GET', path: '/file?src=' + encodeURIComponent(strikesRel) });
  ok(rd.status === 200, 'GET /file は 200');
  const rdj = JSON.parse(rd.text);
  ok(rdj.content.includes('メモ: bar'), 'GET /file は現況の content を返す');
  ok(rdj.sha === sha256_12(rdj.content), 'GET /file の sha は content の sha256[:12]');
  ok(ext.handleBridge(root, { method: 'GET', path: '/file?src=.ivy/none.strikes.md' }).status === 404, '不在 src は 404');

  // ── 8. handleBridge POST /save: 正しい base_sha で書ける ──
  const newContent = '# 刺し\n- [文:テスト] メモ: これは経路B の刺し ⟦{"type":"text-range"}⟧\n';
  const sv = ext.handleBridge(root, { method: 'POST', path: '/save', body: JSON.stringify({ src: strikesRel, base_sha: rdj.sha, content: newContent }) });
  ok(sv.status === 200, 'POST /save(正しい base_sha)は 200');
  const svj = JSON.parse(sv.text);
  ok(svj.sha === sha256_12(newContent), 'POST /save は書いた content の新 sha を返す');
  ok(readFileSync(strikesAbs, 'utf8') === newContent, 'ファイルに現行形式の行が書かれる');

  // ── 9. 楽観ロック: 古い base_sha は 409 ──
  const stale = ext.handleBridge(root, { method: 'POST', path: '/save', body: JSON.stringify({ src: strikesRel, base_sha: rdj.sha, content: 'x\n' }) });
  ok(stale.status === 409, '古い base_sha は 409');
  ok(JSON.parse(stale.text).sha === svj.sha, '409 は現況の sha を返す(client がリロードできる)');

  // ── 10. 改行補完 + content 欠落は 400(文字列 "undefined" を書かない)──
  ext.handleBridge(root, { method: 'POST', path: '/save', body: JSON.stringify({ src: strikesRel, base_sha: svj.sha, content: 'no-newline' }) });
  ok(readFileSync(strikesAbs, 'utf8') === 'no-newline\n', '末尾改行を補完する');
  const noContent = ext.handleBridge(root, { method: 'POST', path: '/save', body: JSON.stringify({ src: strikesRel, base_sha: sha256_12('no-newline\n') }) });
  ok(noContent.status === 400, 'content 欠落は 400(server と同じ ── "undefined" を書かない)');
  ok(readFileSync(strikesAbs, 'utf8') === 'no-newline\n', 'content 欠落 save はファイルを変えない');
  ok(ext.handleBridge(root, { method: 'POST', path: '/save', body: JSON.stringify({ src: 'top.strikes.md', base_sha: '', content: 'x' }) }).status === 404, '.ivy 外 save は 404');

  // ── 11. countStrikeLines / tallyStrikes をファイルで実射 ──
  writeFileSync(strikesAbs, '# 刺し\n- [文:a] メモ: x\n- [文:b] メモ: y\n');
  writeFileSync(join(root, '.ivy', 'w.strikes.md'), '# 刺し\n- [任意:c] メモ: z\n');
  writeFileSync(join(root, '.ivy', 'empty.strikes.md'), '');
  const tally = ext.tallyStrikes([root]);
  ok(tally.total === 3, 'tallyStrikes は非空 strikes の刺し行を合計する(2+1=3)');
  ok(tally.files.length === 2, '空 strikes(0 行)は files に載らない');

  // ── 12. viewFreshness: data-hash-src 規約と同一計算 ──
  writeFileSync(join(root, 'srcA.txt'), 'AAA');
  writeFileSync(join(root, 'srcB.txt'), 'BBB');
  const hashNow = sha256_12('AAABBB');   // 連結順どおり
  const mkView = (rev) =>
    '<!doctype html><main data-strikes=".ivy/v.strikes.md" data-hash-src="srcA.txt srcB.txt">x</main>\n' +
    '<span class="rev">' + rev + '</span>';
  const freshView = join(root, '.ivy', 'fresh.html');
  writeFileSync(freshView, mkView(hashNow));
  ok(ext.viewFreshness(freshView) === 'fresh', 'rev が現況ハッシュと一致 → fresh');
  const staleView = join(root, '.ivy', 'stale.html');
  writeFileSync(staleView, mkView('000000000000'));
  ok(ext.viewFreshness(staleView) === 'stale', 'rev が食い違う → stale');
  const noHashView = join(root, '.ivy', 'nohash.html');
  writeFileSync(noHashView, '<main data-strikes=".ivy/v.strikes.md">no hash-src</main>');
  ok(ext.viewFreshness(noHashView) === null, 'data-hash-src が無い view は null(嘘の freshness を出さない)');
  const missingSrcView = join(root, '.ivy', 'missing.html');
  writeFileSync(missingSrcView, '<main data-hash-src="gone.txt">x</main><span class="rev">abcabcabcabc</span>');
  ok(ext.viewFreshness(missingSrcView) === null, '参照元が読めない → null(近似しない)');

  // ── 13. listViews: .seen.html 除外・実パスで重複排除 ──
  const views = ext.listViews([root]);
  const names = views.map((v) => v.name);
  ok(names.includes('fresh.html') && names.includes('stale.html'), 'listViews は *.html を拾う');
  ok(!names.some((n) => n.endsWith('.seen.html')), '.seen.html は除外(まだ無いが規約の確認)');
  // 同じ root を2回渡しても重複しない(実パス排除)
  ok(ext.listViews([root, root]).length === ext.listViews([root]).length, '同一 root の二重渡しは重複排除される');
  // symlink で別 root から同じ .ivy を指しても重複しない
  const root2 = join(root, 'alias');
  symlinkSync(join(root, '.ivy'), join(root, 'aliasivy'));
  mkdirSync(root2);
  symlinkSync(join(root, '.ivy'), join(root2, '.ivy'));
  const union = ext.listViews([root, root2]);
  ok(union.length === views.length, '別 root が symlink で同じ .ivy を指しても実パスで重複排除される');
} catch (e) {
  console.error('FAIL: 例外', e && e.stack || e);
  failed = true;
} finally {
  rmSync(root, { recursive: true, force: true });
}

if (bad || failed) { console.error(`webview_bridge: ${bad} 件 FAIL`); process.exit(1); }
console.log('webview_bridge: OK (sha12 / expandStrikeLayer / buildAdapter+Html〔経路B 一本〕/ resolveStrikes / handleBridge / countStrikeLines / tallyStrikes / viewFreshness / listViews)');
process.exit(0);
