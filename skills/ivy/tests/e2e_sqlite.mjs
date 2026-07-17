// e2e: .sqlite/.db の読取専用ビューア(/api/sqlite + workbench の sqlite 顔)を実 Chrome(CDP)で検証。
// 実ファイル(使い捨て fixture DB)を作り自前 ivy-serve を別 port で立てるため .ivy/gate.sh の外 ──
// e2e_tree と同じ扱いで手で流す(:8090 の常駐には触らない)。
//
// ツリー根は fixture に固定する(window.IVY_ROOT を navigate 前に注入 ── e2e_tree と同じ seam)。
// 素で開くと根が HOME になり、人の HOME を触りうる(bugs/2026-07-15_e2e-tree-writes-into-home.md)。
// この test は書き込みをしない(sqlite は読取専用)が、根の固定は残す ── ツリーに fixture DB が
// 出ること自体が根固定の前提。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir, homedir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IVY_PORT = 8097, DBG_PORT = 9358;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

mkdirSync(join(homedir(), '.cache'), { recursive: true });
const ROOT = mkdtempSync(join(homedir(), '.cache', 'ivy-sqltest-'));

// fixture DB を python3(stdlib sqlite3)で作る ── 複数テーブル+ビュー・1000行級・BLOB・日本語・
// 巨大表(cap)・壊れDB・WAL。node に sqlite は保証されないので生成は python に任せる。
const BUILD = `
import sqlite3, os
root = ${JSON.stringify(ROOT)}
db = os.path.join(root, "fixture.sqlite")
c = sqlite3.connect(db); cur = c.cursor()
cur.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, note TEXT, score REAL, avatar BLOB)")
rows = []
for i in range(1, 1201):
    blob = ("画像%d" % i).encode("utf-8") if i % 3 == 0 else None
    rows.append((i, "田中さん%d号" % i, "日本語メモ「%d」" % i, i*1.5, blob))
cur.executemany("INSERT INTO people VALUES (?,?,?,?,?)", rows)
cur.execute("CREATE TABLE tags (id INTEGER, label TEXT)")
cur.executemany("INSERT INTO tags VALUES (?,?)", [(i, "タグ%d" % i) for i in range(1,6)])
cur.execute("CREATE VIEW v_people AS SELECT id, name FROM people")
cur.execute("CREATE TABLE big (n INTEGER)")
cur.executemany("INSERT INTO big VALUES (?)", ((i,) for i in range(100001)))
c.commit(); c.close()
# WAL モード DB
w = sqlite3.connect(os.path.join(root, "wal.db"))
w.execute("PRAGMA journal_mode=WAL"); w.execute("CREATE TABLE t (a TEXT)")
w.executemany("INSERT INTO t VALUES (?)", [("値%d" % i,) for i in range(40)])
w.commit(); w.close()
# 壊れた DB(sqlite でないバイト列)
open(os.path.join(root, "broken.db"), "wb").write(b"NOT A SQLITE FILE \\x00\\x01" * 30)
print("built")
`;
const BUILD_PY = join(ROOT, '_build.py');
writeFileSync(BUILD_PY, BUILD);
execSync(`python3 ${JSON.stringify(BUILD_PY)}`, { stdio: 'ignore' });

function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
  return (method, params = {}) => new Promise((resolve) => { const mid = ++id; pending.set(mid, resolve); ws.send(JSON.stringify({ id: mid, method, params })); });
}

const FLOW = `(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const errs = []; window.addEventListener('error', e => errs.push(String(e.message)));
  const ROOT = ${JSON.stringify(ROOT)};
  const tree = document.getElementById('filesTree');
  if (!tree) return {ok:false, step:'no filesTree'};
  for (let i=0;i<80 && tree.querySelectorAll('.tree-row').length===0;i++) await s(200);
  const rows = () => Array.from(tree.querySelectorAll('.tree-row')).filter(r => r.offsetParent!==null);
  if (!rows().length) return {ok:false, step:'no rows', errs};
  const stray = rows().find(r => !r.dataset.path.startsWith(ROOT + '/'));
  if (stray) return {ok:false, step:'根が fixture に固定されていない: ' + stray.dataset.path, errs};
  const rowFor = (base) => rows().find(r => r.dataset.path.endsWith('/' + base));
  const openRow = async (base) => {
    const r = rowFor(base);
    if (!r) return '行が無い: ' + base;
    r.click();   // single = プレビューで開く(sqlite は表の顔へ routing)
    return null;
  };
  const waitWrap = async () => {
    for (let i=0;i<80;i++){ await s(150);
      const w = document.querySelector('.sqlite-wrap'); if (w && w.querySelector('.grid th')) return w; }
    return null;
  };

  // 1) fixture.sqlite を開く
  let e = await openRow('fixture.sqlite'); if (e) return {ok:false, step:e, errs};
  let wrap = await waitWrap(); if (!wrap) return {ok:false, step:'sqlite-wrap が出ない', errs};
  const readonly = !!wrap.querySelector('.sqlite-ro');
  const tabNames = Array.from(wrap.querySelectorAll('.sqlite-tabs .sheet-tab')).map(b => b.textContent);
  const hasTables = ['people','tags','v_people','big'].every(n => tabNames.some(t => t.indexOf(n)===0 || t.indexOf(n)>=0));
  const cols = () => Array.from(wrap.querySelectorAll('.grid th')).map(t => t.textContent);
  const tabByPrefix = (p) => Array.from(wrap.querySelectorAll('.sqlite-tabs .sheet-tab')).find(b => b.textContent.indexOf(p)===0);
  // 既定で開く表は名前順で先頭(big)── people を明示して人固有の検査へ
  const pTab = tabByPrefix('people'); if (!pTab) return {ok:false, step:'people タブが無い: ' + JSON.stringify(tabNames), errs};
  pTab.click();
  for (let i=0;i<40;i++){ await s(150); const c = cols(); if (c[0]==='id' && c[1]==='name'){ break; } }
  const peopleCols = cols();
  const bodyText = () => wrap.querySelector('.sqlite-body').textContent;
  const jp = /田中さん\\d+号/.test(bodyText());
  const blob = /BLOB \\d+ bytes/.test(bodyText());
  const foot1 = wrap.querySelector('.sqlite-foot').textContent;
  const total1200 = /\\/\\s*1200/.test(foot1);

  // 2) 頁めくり(次→前)
  const footSpan = () => (wrap.querySelector('.sqlite-foot span') || {}).textContent || '';
  wrap.querySelector('.sqlite-foot .sq-next').click();
  let paged = false;
  for (let i=0;i<40;i++){ await s(150); if (/^501[–-]1000/.test(footSpan().trim())){ paged=true; break; } }
  wrap.querySelector('.sqlite-foot .sq-prev').click();
  let backed = false;
  for (let i=0;i<40;i++){ await s(150); if (/^1[–-]500/.test(footSpan().trim())){ backed=true; break; } }

  // 3) テーブル切替 → tags(columns が変わる)
  const tagsTab = Array.from(wrap.querySelectorAll('.sqlite-tabs .sheet-tab')).find(b => b.textContent.indexOf('tags')===0);
  if (!tagsTab) return {ok:false, step:'tags タブが無い: ' + JSON.stringify(tabNames), errs};
  tagsTab.click();
  let switched = false;
  for (let i=0;i<40;i++){ await s(150); const c = cols(); if (c.length===2 && c[0]==='id' && c[1]==='label'){ switched=true; break; } }

  // 4) 巨大表 big ── cap 表示・固まらず描画
  const bigTab = Array.from(wrap.querySelectorAll('.sqlite-tabs .sheet-tab')).find(b => b.textContent.indexOf('big')===0);
  bigTab.click();
  let bigOk = false;
  for (let i=0;i<60;i++){ await s(150); const f = wrap.querySelector('.sqlite-foot').textContent; if (/100000\\+/.test(f)){ bigOk=true; break; } }

  // 5) WAL DB も開ける
  await openRow('wal.db');
  let walOk = false;
  for (let i=0;i<60;i++){ await s(150); const w = document.querySelector('.sqlite-wrap');
    if (w && /a\\b/.test((w.querySelector('.grid th')||{}).textContent||'') && /値\\d+/.test((w.querySelector('.sqlite-body')||{}).textContent||'')){ walOk=true; break; } }

  // 6) 壊れた DB ── 理由が面に出る(空にしない・固まらない)
  await openRow('broken.db');
  let brokenReason = '';
  for (let i=0;i<60;i++){ await s(150); const r = document.querySelector('.sqlite-wrap .ef-reason, .tab-body .ef-reason');
    if (r && /開けない/.test(r.textContent)){ brokenReason = r.textContent; break; } }

  return {ok:true, readonly, tabNames, hasTables, peopleCols, jp, blob, total1200,
          paged, backed, switched, bigOk, walOk, brokenReason,
          errs: errs.filter(x => !/ResizeObserver/.test(x))};
})()`;

async function main() {
  const server = spawn('python3', [join(SKILL, 'templates', 'ivy-serve.py'), String(IVY_PORT)], { cwd: join(SKILL, '.ivy'), stdio: 'ignore' });
  const prof = mkdtempSync(join(tmpdir(), 'sql-'));
  let chrome, val = null, ok = false;
  try {
    for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${IVY_PORT}/`); await r.arrayBuffer(); if(r.ok) break; } catch {} await sleep(200); }
    chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${DBG_PORT}`, `--user-data-dir=${prof}`, '--no-first-run', '--no-default-browser-check', 'about:blank'], { stdio: 'ignore' });
    let t; for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${DBG_PORT}/json`); const l=await r.json(); t=l.find(x=>x.type==='page'&&x.webSocketDebuggerUrl); if(t) break; } catch {} await sleep(250); }
    if (!t) throw new Error('no CDP target');
    const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r, { once: true }));
    const send = cdp(ws);
    await send('Page.enable'); await send('Runtime.enable');
    await send('Page.addScriptToEvaluateOnNewDocument', { source: `window.IVY_ROOT = ${JSON.stringify(ROOT)};` });
    await send('Page.navigate', { url: `http://127.0.0.1:${IVY_PORT}/workbench.html` });
    for (let i=0;i<60;i++){
      const r = await send('Runtime.evaluate', { expression: 'document.readyState', returnByValue: true });
      if (r.result && r.result.result && r.result.result.value === 'complete') break;
      await sleep(200);
    }
    await sleep(400);
    const res = await send('Runtime.evaluate', { expression: FLOW, awaitPromise: true, returnByValue: true });
    val = res.result && res.result.result && res.result.result.value;
    ws.close();
    ok = val && val.ok && val.readonly && val.hasTables && val.jp && val.blob && val.total1200
         && val.peopleCols && val.peopleCols.length===5 && val.peopleCols[1]==='name'
         && val.paged && val.backed && val.switched && val.bigOk && val.walOk
         && /開けない/.test(val.brokenReason || '') && (!val.errs || val.errs.length===0);
  } finally {
    try { chrome && chrome.kill('SIGKILL'); } catch {}
    try { rmSync(prof, { recursive: true, force: true }); } catch {}
    try { server.kill('SIGKILL'); } catch {}
    try { execSync(`lsof -ti:${IVY_PORT} | xargs kill 2>/dev/null; true`, { stdio: 'ignore', shell: '/bin/sh' }); } catch {}
    try { rmSync(ROOT, { recursive: true, force: true }); } catch {}
  }
  if (ok) { console.log('E2E SQLITE OK — 表示/読取専用/テーブル切替/頁めくり/BLOB/日本語/巨大cap/WAL/壊れDB理由 + JS エラー0'); process.exit(0); }
  console.error('E2E SQLITE FAIL —', JSON.stringify(val)); process.exit(1);
}
main().catch(e => { console.error('E2E SQLITE FAIL —', e.message); process.exit(1); });
