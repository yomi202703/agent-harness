// 手動ベンチ: ivy workbench の source⇄表示トグル(renderPreview / setMode)を実測する。
// gate.sh には含まれない(実 Chrome + 実 ivy-serve に依存する e2e 系 ── e2e_term/e2e_tree と同じ扱い)。
// 実行: node tests/bench_toggle.mjs
//
// 方針:
//  - 共有 :8090 は触らない。自前で ivy-serve を別ポート(8099)に立て、env HOME を tmpdir 配下の
//    fake home に向ける ── /api/file の under_home ガードを満たしつつ、実 HOME にファイルを作らない
//    (residue_lint の掟: 使い捨て root は tmpdir() 既定)。fixture・chrome profile も全て tmpdir 配下。
//  - 方向判定(トグルが preview→edit か edit→preview か)は tab-body 要素の `dataset.mode`
//    (workbench.html の setMode が書く 1 行)を読む。隠し方式が display/visibility/opacity のどれでも
//    壊れない seam ── 2026-07-16 round1(display)→round2(visibility)→round3(opacity)で隠し方式が
//    2 回変わり、旧来の `style.display`/`style.visibility` 直読み判定はそのたびに壊れていた
//    (_dev/archive/2026-07-16-p1-toggle/p1-measure-toggle.mjs はその凍結スナップショット・触らない)。
//  - 後始末は自分が spawn した server / chrome の PID だけを kill。lsof 無差別 kill はしない。
//  - 結果はリポジトリに書き出さない(stdout の表のみ)── 必要なら呼び出し側で `> file.json` すること。
import { spawn } from 'node:child_process';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IVY_PORT = 8099, DBG_PORT = 9359;
const N_TOGGLE = 20;              // 10 往復 = 10×toEdit + 10×toPreview
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ── fake HOME + fixture(すべて tmpdir 配下・使い捨て)──────────────────────
const FAKE_HOME = mkdtempSync(join(tmpdir(), 'ivy-bench-toggle-'));
const FIX = join(FAKE_HOME, 'fixtures');
mkdirSync(FIX, { recursive: true });

function para(i) {
  return `これは段落 ${i} で、**強調** と *斜体* と \`inline code\` と [link](http://example.com) を含む。`
    + ` The quick brown fox jumps over the lazy dog. `.repeat(3);
}
function mdDoc(targetBytes) {
  const parts = [];
  let i = 0;
  while (Buffer.byteLength(parts.join('\n'), 'utf8') < targetBytes) {
    parts.push(`# 見出し ${i}`);
    parts.push('');
    parts.push(para(i));
    parts.push('');
    parts.push('- リスト項目 A ' + i);
    parts.push('- リスト項目 B ' + i);
    parts.push('- リスト項目 C ' + i);
    parts.push('');
    parts.push('> 引用ブロック ' + i + ' something noteworthy here.');
    parts.push('');
    parts.push('```js');
    parts.push('function f' + i + '(x){ return x * ' + i + '; }  // code block');
    parts.push('```');
    parts.push('');
    i++;
  }
  return parts.join('\n');
}
function longLineDoc(chars) {
  const unit = 'word_' + 'x'.repeat(3) + ' with **b** and *i* and `c` bits ';
  let s = '';
  while (s.length < chars) s += unit;
  return s.slice(0, chars);
}
function htmlDoc(targetBytes) {
  const head = `<!doctype html><html><head><meta charset="utf-8"><style>
    body{font-family:sans-serif;margin:0;padding:20px;background:#fafafa}
    .card{border:1px solid #ddd;border-radius:8px;padding:12px;margin:8px 0;box-shadow:0 1px 3px rgba(0,0,0,.08)}
    .card h3{margin:0 0 6px;color:#334}
    .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
    .badge{display:inline-block;padding:2px 8px;border-radius:12px;background:#e0e7ff;color:#3730a3;font-size:12px}
  </style></head><body><h1>Realistic HTML fixture</h1><div class="grid">`;
  const tail = `</div><script>
    (function(){
      var cards = document.querySelectorAll('.card');
      var total = 0;
      for (var i=0;i<cards.length;i++){ total += cards[i].querySelectorAll('.badge').length; }
      var out = document.createElement('div'); out.id='summary';
      out.textContent = 'cards=' + cards.length + ' badges=' + total;
      document.body.appendChild(out);
    })();
  <\/script></body></html>`;
  const parts = [head];
  let i = 0;
  while (Buffer.byteLength(parts.join(''), 'utf8') < targetBytes) {
    parts.push(`<div class="card"><h3>Card ${i}</h3>`
      + `<p>Description text for card number ${i} with some filler content to add bytes.</p>`
      + `<span class="badge">tag${i % 5}</span><span class="badge">v${i}</span></div>`);
    i++;
  }
  parts.push(tail);
  return parts.join('');
}
function pyDoc(targetBytes) {
  const parts = ['"""Realistic-ish python fixture for Monaco mount timing."""', 'import os, sys, json', ''];
  let i = 0;
  while (Buffer.byteLength(parts.join('\n'), 'utf8') < targetBytes) {
    parts.push(`def function_${i}(a, b=${i}, *args, **kwargs):`);
    parts.push(`    """Compute something for case ${i}."""`);
    parts.push(`    total = a + b`);
    parts.push(`    for k in range(${i % 7 + 1}):`);
    parts.push(`        total += k * ${i}`);
    parts.push(`    return {"case": ${i}, "total": total, "args": args}`);
    parts.push('');
    parts.push(`class Widget_${i}:`);
    parts.push(`    def __init__(self, name="w${i}"):`);
    parts.push(`        self.name = name`);
    parts.push(`    def render(self):`);
    parts.push(`        return f"<{self.name}>"`);
    parts.push('');
    i++;
  }
  return parts.join('\n');
}

const FILES = [];
function put(name, content, meta) {
  const p = join(FIX, name);
  writeFileSync(p, content);
  FILES.push({ name, path: p, bytes: Buffer.byteLength(content, 'utf8'), ...meta });
}
put('small.md', mdDoc(5 * 1024), { label: '小 md', type: 'md' });
put('medium.md', mdDoc(200 * 1024), { label: '中 md', type: 'md' });
put('large.md', mdDoc(1900 * 1024), { label: '大 md (~1.9MB)', type: 'md' });   // /api/file の 2MB 上限未満
put('longline.md', longLineDoc(100 * 1024), { label: '長行 md (1行~100K字)', type: 'md' });
put('page.html', htmlDoc(100 * 1024), { label: 'html (~100KB)', type: 'html' });
put('code.py', pyDoc(100 * 1024), { label: 'code .py (~100KB)', type: 'code' });

// ── CDP 最小クライアント(e2e_tree.mjs と同型)──────────────────────────────
function cdp(ws) {
  let id = 0; const pending = new Map(); const evHandlers = [];
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    else if (m.method) { evHandlers.forEach((h) => h(m)); }
  });
  const send = (method, params = {}) => new Promise((resolve) => {
    const mid = ++id; pending.set(mid, resolve); ws.send(JSON.stringify({ id: mid, method, params }));
  });
  send.on = (fn) => evHandlers.push(fn);
  return send;
}

// ── page 側ヘルパ(1回だけ install)──────────────────────────────────────────
const INSTALL_HELPERS = `(() => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const raf2 = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r())));
  function activeFileBody() {
    const btn = [...document.querySelectorAll('.ft-toggle')].find(b => b.offsetParent !== null);
    if (btn) return { body: btn.closest('.tab-body'), btn };
    const bodies = [...document.querySelectorAll('.tab-body')].filter(b => b.offsetParent !== null);
    const cb = bodies.find(b => b.querySelector('.ft-edit'));
    return cb ? { body: cb, btn: null } : { body: null, btn: null };
  }
  function bodyRendered(body) {
    if (!body) return false;
    const p = body.querySelector('.ft-preview');
    if (p && (p.querySelector('.md-body') || p.querySelector('iframe.ft-html-iframe'))) return true;
    const e = body.querySelector('.ft-edit');
    if (e && e.querySelector('.monaco-editor, textarea')) return true;
    return false;
  }
  window.__ivyOpenTimed = async (tab) => {
    const t0 = performance.now();
    window.ivyOpenTab(tab);
    let body = null;
    for (let i = 0; i < 1200; i++) {
      const a = activeFileBody(); body = a.body;
      if (bodyRendered(body)) { await raf2(); break; }
      await s(5);
    }
    const t1 = performance.now();
    return { openMs: +(t1 - t0).toFixed(2), rendered: bodyRendered(body) };
  };
  // 既に開いている active file タブで N 回トグルして各回を計測。方向判定は tab-body の
  // dataset.mode(workbench.html setMode が書く)を読む ── 隠し方式(display/visibility/opacity)に
  // 依存しない seam。
  window.__ivyToggleBench = async (N) => {
    const a = activeFileBody();
    const body = a.body, btn = a.btn;
    if (!body) return { error: 'no active file body' };
    if (!btn) return { error: 'no toggle button (code file: preview トグル無し)', codeNoToggle: true };
    const prevEl = body.querySelector('.ft-preview');
    const editEl = body.querySelector('.ft-edit');
    const out = [];
    for (let k = 0; k < N; k++) {
      const wasPreview = body.dataset.mode === 'preview';
      const toEdit = wasPreview;
      const t0 = performance.now();
      btn.click();                      // setMode を同期発火
      const tSync = performance.now();
      let extra = {};
      if (toEdit) {
        let mounted = false;
        for (let i = 0; i < 1000; i++) { if (editEl.querySelector('.monaco-editor, textarea')) { mounted = true; break; } await s(2); }
        await raf2();
        extra.mounted = mounted;
      } else {
        const ifr = prevEl.querySelector('iframe.ft-html-iframe');
        if (ifr) {
          await new Promise((res) => {
            let done = false; const fin = () => { if (!done) { done = true; res(); } };
            try { if (ifr.contentDocument && ifr.contentDocument.readyState === 'complete') return fin(); } catch (_) {}
            ifr.addEventListener('load', fin, { once: true });
            setTimeout(fin, 5000);
          });
        }
        await raf2();
      }
      const tStable = performance.now();
      out.push(Object.assign({
        k, dir: toEdit ? 'toEdit' : 'toPreview',
        syncMs: +(tSync - t0).toFixed(2),
        stableMs: +(tStable - t0).toFixed(2)
      }, extra));
    }
    return { out };
  };
})();`;

async function evalP(send, expression, awaitPromise = false) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise, returnByValue: true });
  if (r.result && r.result.exceptionDetails) throw new Error('page eval: ' + JSON.stringify(r.result.exceptionDetails).slice(0, 400));
  return r.result && r.result.result ? r.result.result.value : undefined;
}

function median(a) { const s = a.slice().sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; }

function printTable(runs) {
  process.stdout.write('\nfixture       dir        COLD    WARM(med)  WARM(max)\n');
  for (const r of runs) {
    const out = r.bench.out;
    if (!out) { process.stdout.write(`${r.file.padEnd(13)} (トグル無し)\n`); continue; }
    for (const dir of ['toPreview', 'toEdit']) {
      const vals = out.filter((o) => o.dir === dir).map((o) => o.stableMs);
      if (!vals.length) continue;
      const cold = vals[0], warm = vals.slice(1);
      process.stdout.write(`${r.file.padEnd(13)} ${dir.padEnd(10)} ${String(cold).padStart(6)}  ${String(median(warm)).padStart(8)}  ${String(Math.max(...warm)).padStart(8)}\n`);
    }
  }
}

async function main() {
  const server = spawn('python3', [join(SKILL, 'templates', 'ivy-serve.py'), String(IVY_PORT)],
    { cwd: join(SKILL, '.ivy'), stdio: 'ignore', env: Object.assign({}, process.env, { HOME: FAKE_HOME }) });
  const prof = mkdtempSync(join(tmpdir(), 'ivy-bench-chrome-'));
  let chrome = null;
  const results = { fixtures: FILES, runs: [] };
  try {
    for (let i = 0; i < 60; i++) { try { const r = await fetch(`http://127.0.0.1:${IVY_PORT}/`); await r.arrayBuffer(); if (r.ok) break; } catch {} await sleep(200); }
    chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${DBG_PORT}`, `--user-data-dir=${prof}`,
      '--no-first-run', '--no-default-browser-check', 'about:blank'], { stdio: 'ignore' });
    let t; for (let i = 0; i < 60; i++) { try { const r = await fetch(`http://127.0.0.1:${DBG_PORT}/json`); const l = await r.json(); t = l.find((x) => x.type === 'page' && x.webSocketDebuggerUrl); if (t) break; } catch {} await sleep(250); }
    if (!t) throw new Error('no CDP target');
    const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise((r) => ws.addEventListener('open', r, { once: true }));
    const send = cdp(ws);
    await send('Page.enable'); await send('Runtime.enable');
    await send('Page.addScriptToEvaluateOnNewDocument', { source: `window.IVY_ROOT = ${JSON.stringify(FAKE_HOME)};` });

    async function freshPage() {
      try { await evalP(send, 'localStorage.clear()'); } catch {}
      await send('Page.navigate', { url: `http://127.0.0.1:${IVY_PORT}/workbench.html` });
      for (let i = 0; i < 80; i++) { const rs = await evalP(send, 'document.readyState'); if (rs === 'complete') break; await sleep(150); }
      await sleep(500);
      await evalP(send, INSTALL_HELPERS);
    }
    const tabFor = (f) => ({ type: f.type, title: f.name, key: 'file:' + f.path, path: f.path, name: f.name });

    for (const f of FILES) {
      await freshPage();
      const openR = await evalP(send, `window.__ivyOpenTimed(${JSON.stringify(tabFor(f))})`, true);
      const benchR = await evalP(send, `window.__ivyToggleBench(${N_TOGGLE})`, true);
      results.runs.push({ scenario: 'single-tab', file: f.name, label: f.label, bytes: f.bytes, open: openR, bench: benchR });
      process.stderr.write(`  measured ${f.name} (open=${openR.openMs}ms rendered=${openR.rendered})\n`);
    }

    ws.close();
  } finally {
    try { chrome && chrome.kill('SIGKILL'); } catch {}
    try { server && server.kill('SIGKILL'); } catch {}
    try { rmSync(prof, { recursive: true, force: true }); } catch {}
    try { rmSync(FAKE_HOME, { recursive: true, force: true }); } catch {}
  }

  printTable(results.runs);
  process.stderr.write('DONE\n');
}
main().catch((e) => { console.error('BENCH FAIL —', e.stack || e.message); process.exit(1); });
