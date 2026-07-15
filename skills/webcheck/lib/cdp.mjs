// webcheck ── 依存ゼロの CDP 自己テストハーネス(canonical 単一ソース)。
// ヘッドレス(既定)or ヘッド付き Chrome を1つ立て、ページへ navigate し、Runtime.evaluate で
// DOM/JS を実測する。UI の「実ブラウザでのみ出る」不具合(タブは開くが中身が mount しない・
// console error 0 の race・click 後の状態遷移)を静的 check では届かない所まで捕まえる。
//
// 使い方:
//   import { withPage } from '<この lib への絶対/相対パス>';
//   const r = await withPage('http://localhost:8090/ivy', async (p) => {
//     await p.waitFor(`!!window.IvyTerm`);                       // truthy になるまで poll
//     const n = await p.eval(`document.querySelectorAll('.xterm').length`);
//     await p.click('#someBtn');                                 // セレクタで click
//     await p.sleep(4000);                                       // poll 間隔跨ぎ等
//     return { n, errs: p.errors() };                            // 返り値がそのまま withPage の返り
//   });
//
// 設計方針:
// - Chrome の起動/attach/後始末は withPage が全部持つ(呼び手は p.* だけ触る)。
// - eval は awaitPromise+returnByValue ── expr が Promise を返しても解決値を返す。IIFE async で書ける。
// - console.error / 未捕捉例外は p.errors() に溜まる(「error 0」を主張する検収に使う)。
// - node 組込み WebSocket 前提(node 22+)。追加 npm 依存を持たない。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME_CANDIDATES = [
  process.env.WEBCHECK_CHROME,
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Chromium.app/Contents/MacOS/Chromium',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
].filter(Boolean);

function findChrome() {
  for (const c of CHROME_CANDIDATES) {
    try { execSync(`test -x ${JSON.stringify(c)}`); return c; } catch { /* next */ }
  }
  throw new Error('Chrome/Chromium が見つからない ── WEBCHECK_CHROME に実行パスを指定して');
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function makeClient(ws) {
  let id = 0; const pending = new Map(); const events = [];
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    else if (m.method) events.push(m);
  });
  const send = (method, params = {}, sessionId) => new Promise((resolve) => {
    const mid = ++id; pending.set(mid, resolve);
    const msg = { id: mid, method, params }; if (sessionId) msg.sessionId = sessionId;
    ws.send(JSON.stringify(msg));
  });
  return { send, events };
}

// メインエントリ。url を開き、fn(page) を走らせ、その返り値を返す。Chrome は必ず後始末される。
// opts: { port?, headed?, settleMs?, launchTimeoutMs?, chromePath? }
export async function withPage(url, fn, opts = {}) {
  const port = opts.port || (9200 + Math.floor((Date.now() % 700)));  // 呼び手指定推奨(並走時の衝突回避)
  const headed = !!opts.headed;
  const settleMs = opts.settleMs != null ? opts.settleMs : 2200;
  const chrome = findChromeOr(opts.chromePath);
  const dir = mkdtempSync(join(tmpdir(), 'webcheck-'));
  const args = [
    headed ? '--new-window' : '--headless=new',
    '--no-first-run', '--no-default-browser-check',
    `--remote-debugging-port=${port}`, `--user-data-dir=${dir}`, 'about:blank',
  ];
  // --disable-gpu はヘッドレスの時だけ ── headed(GPU あり)で付けると WebGL 等 GPU 依存の描画を
  // 潰して「実 Chrome での見た目/性能」を測れなくなる(headed テストの意味が消える)。
  if (!headed) args.splice(1, 0, '--disable-gpu');
  if (process.env.WEBCHECK_NO_SANDBOX) args.splice(1, 0, '--no-sandbox');
  const proc = spawn(chrome, args, { stdio: 'ignore' });
  try {
    // browser-level WS を探す(起動待ち)
    let browserWs = null;
    const deadline = Date.now() + (opts.launchTimeoutMs || 12000);
    while (!browserWs && Date.now() < deadline) {
      await sleep(300);
      try { browserWs = JSON.parse(execSync(`curl -s http://localhost:${port}/json/version`).toString()).webSocketDebuggerUrl; } catch { /* retry */ }
    }
    if (!browserWs) throw new Error(`Chrome の debug port :${port} に繋がらない(起動失敗?)`);
    const ws = new WebSocket(browserWs);
    await new Promise((res, rej) => { ws.addEventListener('open', res); ws.addEventListener('error', rej); });
    const { send, events } = makeClient(ws);
    // about:blank ターゲットを作って flatten attach → 各 domain enable → navigate(enable 後に navigate
    // することで起動時例外/コンソールも捕捉できる)
    const t = await send('Target.createTarget', { url: 'about:blank' });
    const at = await send('Target.attachToTarget', { targetId: t.result.targetId, flatten: true });
    const sid = at.result.sessionId;
    await send('Runtime.enable', {}, sid);
    await send('Page.enable', {}, sid);

    const evalExpr = async (expr) => {
      const r = await send('Runtime.evaluate', { expression: `(async () => { return (${expr}); })()`, awaitPromise: true, returnByValue: true }, sid);
      if (r.result && r.result.exceptionDetails) {
        const ex = r.result.exceptionDetails;
        throw new Error('eval 例外: ' + (ex.exception && ex.exception.description || ex.text || 'unknown'));
      }
      return r.result && r.result.result ? r.result.result.value : undefined;
    };
    const page = {
      // expr(式)を評価して値を返す。式は同期でも Promise でもよい。
      eval: evalExpr,
      // expr が truthy になるまで poll(既定 15s・250ms 間隔)。返り = 最終値。
      async waitFor(expr, { timeoutMs = 15000, intervalMs = 250 } = {}) {
        const end = Date.now() + timeoutMs;
        while (Date.now() < end) {
          const v = await evalExpr(expr);
          if (v) return v;
          await sleep(intervalMs);
        }
        throw new Error('waitFor がタイムアウト: ' + expr.slice(0, 80));
      },
      // セレクタの要素を click(存在しなければ false を返す)。
      async click(sel) { return evalExpr(`(()=>{var e=document.querySelector(${JSON.stringify(sel)});if(!e)return false;e.click();return true;})()`); },
      // 別 URL へ遷移して settle。
      async navigate(u, ms) { await send('Page.navigate', { url: u }, sid); await sleep(ms != null ? ms : settleMs); },
      sleep,
      // これまでに拾った console.error / 未捕捉例外(要約文字列の配列)。
      errors() {
        return events.filter((m) => m.method === 'Runtime.exceptionThrown'
          || (m.method === 'Runtime.consoleAPICalled' && m.params && m.params.type === 'error'))
          .map((m) => JSON.stringify(m.params).slice(0, 300));
      },
      _send: send, _sid: sid, _events: events,   // 逃げ道(生 CDP が要る特殊検証用)
    };
    await send('Page.navigate', { url }, sid);
    await sleep(settleMs);
    const out = await fn(page);
    ws.close();
    return out;
  } finally {
    try { proc.kill('SIGKILL'); } catch { /* */ }
    try { rmSync(dir, { recursive: true, force: true }); } catch { /* */ }
  }
}

function findChromeOr(p) {
  if (p) { try { execSync(`test -x ${JSON.stringify(p)}`); return p; } catch { throw new Error('指定 Chrome が実行不可: ' + p); } }
  return findChrome();
}

// 小さな assert ヘルパ(check スクリプトの締めに使う ── 失敗で exit 1、成功で exit 0)。
export function report(name, ok, detail) {
  console.log(`${name}: ${JSON.stringify(detail)}`);
  console.log(ok ? `${name} OK` : `${name} FAIL`);
  return ok;
}
