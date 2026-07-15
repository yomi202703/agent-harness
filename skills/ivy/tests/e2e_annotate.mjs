// e2e: 汎用刺し(どのファイルでも選択→✎刺す→Queue で strikes ファイルへ焼く・pull 型)を実ブラウザで検証する。
// puppeteer 不要 ── Chrome の remote-debugging(CDP)を node 組込 WebSocket で直接叩く。
// 前提: ivy-serve が :8090 で稼働。使い方: node tests/e2e_annotate.mjs [file-path]
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir, homedir } from 'node:os';
import { join } from 'node:path';

const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const PORT = 9345;
const IVY = 'http://localhost:8090/ivy';
// 既定は ivy 自身の _dev/TODO.md(~ 相対 ── 絶対ホームパスを埋め込まない・四役で TODO は _dev 配下)。
// 第1引数で上書き可。実在する md を渡すこと(不在だと external-pane に落ちて Monaco が出ない)。
const FILE = process.argv[2] || join(homedir(), '.claude/skills/ivy/_dev/TODO.md');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function cdp(ws) {
  let id = 0;
  const pending = new Map();
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  });
  return (method, params = {}, sessionId) => new Promise((resolve) => {
    const mid = ++id;
    pending.set(mid, resolve);
    const msg = { id: mid, method, params };
    if (sessionId) msg.sessionId = sessionId;
    ws.send(JSON.stringify(msg));
  });
}

// ページ内で回す本体(実コードを実 DOM で駆動)。JSON を返す。
const FLOW = (path) => `(async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 80 && typeof window.ivyOpenTab !== 'function'; i++) await sleep(200);
  if (typeof window.ivyOpenTab !== 'function')
    return {ok:false, step:'no ivyOpenTab', href:location.href, ready:document.readyState};
  window.ivyOpenTab({type:'md', title:'e2e.md', key:'file:'+${JSON.stringify(path)}, path:${JSON.stringify(path)}});
  // md は既定レンダ表示(owner 2026-07-13)── 右上チップ「</> ソース」で編集(Monaco)へ切り替えてから刺す。
  await sleep(500);
  for (let i = 0; i < 30; i++) {
    const tb = [].slice.call(document.querySelectorAll('.tab-body')).find(x => x.style.display !== 'none');
    const chip = tb && tb.querySelector('.ft-toggle');
    if (chip && /ソース/.test(chip.textContent)) { chip.click(); break; }   // preview → edit
    await sleep(150);
  }
  let ed = null;
  for (let i = 0; i < 70; i++) {
    await sleep(200);
    const es = (window.monaco && window.monaco.editor && window.monaco.editor.getEditors) ? window.monaco.editor.getEditors() : [];
    if (es.length) { ed = es[es.length - 1]; break; }
  }
  if (!ed) return {ok:false, step:'no monaco editor'};
  await sleep(500);
  // ヘッダの「✎ 刺す」トグルで刺しモードを ON にできるか(owner: 端末ボタンの左)
  const hb = document.getElementById('strikeBtn');
  if (!hb) return {ok:false, step:'no header strikeBtn'};
  hb.click();
  const armed = window.ivyStrikeArmed === true;
  const model = ed.getModel();
  const lastLine = Math.min(2, model.getLineCount());
  ed.setSelection(new monaco.Range(1, 1, lastLine, Math.max(2, model.getLineMaxColumn(lastLine))));
  const quote = model.getValueInRange(ed.getSelection());
  const before = document.querySelectorAll('.app-pill').length;
  // 刺し(⌘⇧K と同経路)── strikeSelection が「選択位置に刺しカードを出す」ようになった。
  // カードに出たら textarea にメモを書いて Queue を押す → ivyQueueStrike → strikes ファイルへ焼く(pull・pill に映る)。
  ed.getAction('ivy.strike').run();
  let card = null;
  for (let i = 0; i < 30 && !card; i++) { await sleep(100); card = document.querySelector('.ivy-scard'); }
  if (!card) return {ok:false, step:'no strike card', armed};
  const ta = card.querySelector('textarea');
  ta.value = 'e2e-note'; ta.dispatchEvent(new Event('input', {bubbles:true}));
  const qShown = (card.querySelector('.sc-q') || {}).textContent || '';
  card.querySelector('.sc-q-btn').click();     // Queue
  await sleep(400);
  const cardGone = !document.querySelector('.ivy-scard');
  // pull 型: 刺しは Queue で strikes ファイルへ焼かれ、左下 pill(.app-pill)に現物ミラーされる。
  // ivyStrikeList は退役したので pill の title(= 'Target: <key>\\n\\n<note>\\n(クリック…)')から {key,note} を復元する。
  const NL = String.fromCharCode(10);
  const after = [].slice.call(document.querySelectorAll('.app-pill')).map(p => {
    const title = p.title || '';
    const key = title.replace(/^Target: /, '').split(NL)[0] || '';
    let note = title.split(NL + NL)[1] || '';
    const ci = note.indexOf(NL + '(クリック');
    if (ci >= 0) note = note.slice(0, ci);
    return {key, note};
  });
  const mine = after.filter(s => s.key && s.key.indexOf(${JSON.stringify(path)}) === 0);
  return {
    ok: armed && cardGone && mine.length >= 1
        && (mine[0].note || '').indexOf('e2e-note') >= 0 && (mine[0].note || '').indexOf('>') >= 0,
    armed, cardShown: true, cardGone, before, after: after.length,
    mineKey: mine[0] && mine[0].key,
    noteHasNote: !!(mine[0] && (mine[0].note || '').indexOf('e2e-note') >= 0),
    noteHasQuote: !!(mine[0] && (mine[0].note || '').indexOf('>') >= 0),
    qShownLen: qShown.length, quoteLen: quote.length
  };
})()`;

async function main() {
  const dir = mkdtempSync(join(tmpdir(), 'ivy-e2e-'));
  const chrome = spawn(CHROME, [
    '--headless', '--disable-gpu', '--no-sandbox',
    `--remote-debugging-port=${PORT}`, `--user-data-dir=${dir}`, 'about:blank',
  ], { stdio: 'ignore' });
  let ok = false;
  try {
    // browser ws を掴む → 新規 target を作って attach(安定した実行コンテキストで評価する)
    let browserWs = null;
    for (let i = 0; i < 30 && !browserWs; i++) {
      await sleep(300);
      try { browserWs = JSON.parse(execSync(`curl -s http://localhost:${PORT}/json/version`).toString()).webSocketDebuggerUrl; }
      catch { /* まだ */ }
    }
    if (!browserWs) throw new Error('browser ws not found');
    const ws = new WebSocket(browserWs);
    await new Promise((res, rej) => { ws.addEventListener('open', res); ws.addEventListener('error', rej); });
    const raw = cdp(ws);
    const t = await raw('Target.createTarget', { url: IVY });
    const at = await raw('Target.attachToTarget', { targetId: t.result.targetId, flatten: true });
    const sid = at.result.sessionId;
    await raw('Runtime.enable', {}, sid);
    await sleep(1500);   // 初期ナビゲーション完了を待つ(FLOW 側も ivyOpenTab を待つ)
    const r = await raw('Runtime.evaluate', { expression: FLOW(FILE), awaitPromise: true, returnByValue: true }, sid);
    if (r.result && r.result.exceptionDetails) {
      console.log('E2E EVAL EXCEPTION:', JSON.stringify(r.result.exceptionDetails).slice(0, 500));
    }
    if (r.error) console.log('E2E CDP ERROR:', JSON.stringify(r.error));
    const val = r.result && r.result.result && r.result.result.value;
    console.log('E2E ANNOTATE result:', JSON.stringify(val));
    ok = !!(val && val.ok);
    ws.close();
  } finally {
    chrome.kill('SIGKILL');
    try { rmSync(dir, { recursive: true, force: true }); } catch { /* chrome lock */ }
  }
  if (ok) { console.log('E2E ANNOTATE OK'); process.exit(0); }
  else { console.log('E2E ANNOTATE FAIL'); process.exit(1); }
}
main().catch((e) => { console.error('E2E ERROR', e.message); process.exit(2); });
