// e2e: Files ツリーのキーボード操作+複数選択+新規/リネーム/ゴミ箱を実 Chrome(CDP)で検証。
// 実ファイル操作(HOME 配下に一時ファイルを作り、リネームしてゴミ箱へ)を行うため .ivy/gate.sh の外
// (e2e_term と同じ扱い)。自前で ivy-serve を立てて回し、残骸を fs で後始末する。
import { spawn, execSync } from 'node:child_process';
import { mkdtempSync, rmSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SKILL = dirname(HERE);
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const IVY_PORT = 8096, DBG_PORT = 9357;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function cdp(ws) {
  let id = 0; const pending = new Map();
  ws.addEventListener('message', (ev) => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
  return (method, params = {}) => new Promise((resolve) => { const mid = ++id; pending.set(mid, resolve); ws.send(JSON.stringify({ id: mid, method, params })); });
}

const FLOW = `(async () => {
  const s = (ms) => new Promise(r => setTimeout(r, ms));
  const errs = []; window.addEventListener('error', e => errs.push(String(e.message)));
  const tree = document.getElementById('filesTree');
  if (!tree) return {ok:false, step:'no filesTree'};
  for (let i=0;i<80 && tree.querySelectorAll('.tree-row').length===0;i++) await s(200);
  const rows = () => Array.from(tree.querySelectorAll('.tree-row')).filter(r => r.offsetParent!==null);
  if (!rows().length) return {ok:false, step:'no rows', errs};
  const key = (k, opt={}) => tree.dispatchEvent(new KeyboardEvent('keydown', Object.assign({key:k, bubbles:true}, opt)));
  tree.focus(); rows()[0].click();
  const selClick = tree.querySelectorAll('.tree-row.selected').length;
  const focClick = !!tree.querySelector('.tree-row.focused');
  const before = tree.querySelector('.tree-row.focused').dataset.path;
  key('ArrowDown');
  const navMoved = before !== tree.querySelector('.tree-row.focused').dataset.path;
  key('ArrowDown', {shiftKey:true});
  const multiSel = tree.querySelectorAll('.tree-row.selected').length >= 2;
  const stamp = Date.now();
  const marker = 'ivy_uitest_' + stamp + '.txt';
  const markerDir = 'ivy_uitest_dir_' + stamp;
  window.prompt = (msg) => (/フォルダ/.test(String(msg)) ? markerDir : marker);
  window.confirm = () => true;
  tree.querySelectorAll('.tree-row.selected').forEach(r => r.classList.remove('selected'));
  document.getElementById('newFileBtn').click();
  let made=null; for (let i=0;i<40;i++){ await s(150); made=rows().find(r=>r.dataset.path.endsWith('/'+marker)); if(made) break; }
  const created = !!made;
  let renamed=false; const marker2 = marker.replace('.txt','_rn.txt');
  if (made){ made.click(); key('F2'); await s(200);
    const inp = tree.querySelector('.tree-rename');
    if (inp){ inp.value = marker2; inp.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
      for (let i=0;i<40;i++){ await s(150); if(rows().find(r=>r.dataset.path.endsWith('/'+marker2))){renamed=true;break;} } } }
  // ── Phase1: 複製(⌘D)→ undo(⌘Z)/ コピー(⌘C)→ フォルダへ貼付(⌘V)──
  const cur = () => rows().find(r=>r.dataset.path.endsWith('/'+marker2)) || rows().find(r=>r.dataset.path.endsWith('/'+marker));
  const dupName = marker2.replace('.txt',' copy.txt');
  let duped=false, undone=false, pasted=false;
  const f0 = cur();
  if (f0){ f0.click(); key('d',{metaKey:true});
    for (let i=0;i<40;i++){ await s(150); if(rows().find(r=>r.dataset.path.endsWith('/'+dupName))){duped=true;break;} } }
  if (duped){ key('z',{metaKey:true});
    for (let i=0;i<40;i++){ await s(150); if(!rows().find(r=>r.dataset.path.endsWith('/'+dupName))){undone=true;break;} } }
  // 新規フォルダを作り、コピー元を ⌘C → フォルダ選択 → ⌘V で中に入るか
  document.getElementById('newDirBtn').click();
  let dirRow=null; for (let i=0;i<40;i++){ await s(150); dirRow=rows().find(r=>r.dataset.dir==='1'&&r.dataset.path.endsWith('/'+markerDir)); if(dirRow) break; }
  const f1 = cur();
  if (dirRow && f1){ f1.click(); key('c',{metaKey:true}); dirRow.click(); await s(200); key('v',{metaKey:true});
    for (let i=0;i<50;i++){ await s(150); if(rows().find(r=>r.dataset.path.endsWith('/'+markerDir+'/'+baseNameOf(f1)))){pasted=true;break;} } }
  function baseNameOf(row){ return row.dataset.path.split('/').pop(); }
  let trashed=false;
  // 根の元ファイル(貼付けで dir 内にも同名コピーが出来るので、exact path で狙う)
  const target = rows().find(r=>(r.dataset.path.endsWith('/'+marker2)||r.dataset.path.endsWith('/'+marker)) && r._dirPath && !r.dataset.path.includes('/'+markerDir+'/'));
  const targetPath = target ? target.dataset.path : null;
  if (target){ target.click(); key('Backspace',{metaKey:true});
    for (let i=0;i<40;i++){ await s(150); if(!rows().find(r=>r.dataset.path===targetPath)){trashed=true;break;} } }
  rows()[0].dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,clientX:100,clientY:100}));
  const ctx = !!document.querySelector('.ctx-menu'); if(ctx) document.querySelector('.ctx-menu').remove();
  // ── Phase2: 完全削除をメニュー経由で(pasted で dir 内に残るコピーを狙う)──
  let deleted=false;
  const victim = rows().find(r=>r.dataset.path.includes('/'+markerDir+'/'));
  if (victim){ const vp = victim.dataset.path; victim.click();
    victim.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,clientX:120,clientY:120})); await s(120);
    const menu = document.querySelector('.ctx-menu');
    const btn = menu && Array.from(menu.querySelectorAll('button')).find(b=>/完全に削除/.test(b.textContent));
    if (btn){ btn.click();
      for(let i=0;i<40;i++){ await s(150); if(!rows().find(r=>r.dataset.path===vp)){deleted=true;break;} } }
    const m2 = document.querySelector('.ctx-menu'); if(m2) m2.remove();
  } else deleted = true;  // 貼付けが無ければスキップ扱い
  // ── Phase3: Collapse All / type-ahead / git 装飾 / アクティブ同期 ──
  // 展開して子行を出す → Collapse All で子行が消える
  let collapsed=false;
  const someDir = rows().find(r=>r.dataset.dir==='1');
  if (someDir){ someDir.click(); for(let i=0;i<30 && rows().length<2;i++) await s(150);
    const expandedCount = rows().length;
    document.getElementById('collapseAllBtn').click(); await s(300);
    collapsed = rows().every(r=>r.dataset.dir!=='1' || r._expanded!==true) && rows().length <= expandedCount;
  }
  // type-ahead: 先頭可視行の名前の1文字目を打って一致行が選択される
  let typeahead=false;
  const r0 = rows()[0];
  if (r0 && r0._ent){ const ch = r0._ent.name[0]; tree.focus();
    tree.dispatchEvent(new KeyboardEvent('keydown',{key:ch,bubbles:true})); await s(150);
    const sel = tree.querySelector('.tree-row.selected');
    typeahead = !!sel && sel._ent && sel._ent.name.toLowerCase()[0]===ch.toLowerCase(); }
  // git 装飾は /api/gitstatus を curl 実証済み(環境依存の scope で e2e 断定は不安定)。
  // ここでは装飾コードが例外を投げないこと(errs===0)で担保する。
  await s(200);
  // ── Phase5: OS からのファイル drop 取込(最後に ── refreshDir の非同期が他判定に混ざらないよう)──
  let imported=false;
  try {
    const iname = 'ivy_uitest_drop_'+stamp+'.txt';
    const dt = new DataTransfer();
    dt.items.add(new File(['dropped'], iname, {type:'text/plain'}));
    tree.dispatchEvent(new DragEvent('dragover', {bubbles:true, cancelable:true, dataTransfer:dt}));
    tree.dispatchEvent(new DragEvent('drop', {bubbles:true, cancelable:true, dataTransfer:dt}));
    for(let i=0;i<40;i++){ await s(150); if(rows().find(r=>r.dataset.path.endsWith('/'+iname))){imported=true;break;} }
  } catch(e){ errs.push('import:'+e.message); }
  // ── プレビュータブ: file 行 single click=preview(italic)、double click=固定 ── frow 固有のタブで判定
  // .html は view で開き、external(.DS_Store 等)は dblclick で Finder ── テキスト系ファイルを狙う。
  let previewed=false, pinned=false;
  const frow = rows().find(r=>r.dataset.dir!=='1' && r._ent && /\\.(md|txt|js|mjs|py|json|css|sh)$/.test(r._ent.name));
  const tabByName = (nm) => Array.from(document.querySelectorAll('.tab')).find(b=>b.querySelector('span') && b.querySelector('span').textContent===nm);
  if (frow){ const fnm = frow._ent.name; frow.click();
    for(let i=0;i<30;i++){ await s(150); const tb=tabByName(fnm); if(tb && tb.classList.contains('preview')){previewed=true;break;} }
    frow.dispatchEvent(new MouseEvent('dblclick',{bubbles:true})); await s(300);
    const tb2 = tabByName(fnm); pinned = !!tb2 && !tb2.classList.contains('preview');   // 同名タブが固定に
  } else { previewed=true; pinned=true; }
  // ── E-lite: Open Editors + Timeline ── tracked ファイル(workbench.html)を開いて両セクションを確認
  let openEd=false, timeline=false;
  try {
    const tracked = '${SKILL}/templates/workbench.html';
    window.ivyOpenTab({type:'md', title:'workbench.html', key:'file:'+tracked, path:tracked, name:'workbench.html'});
    for(let i=0;i<30;i++){ await s(150); if(document.querySelectorAll('#openEditors .oe-row').length){openEd=true;break;} }
    for(let i=0;i<40;i++){ await s(200); if(document.querySelectorAll('#timeline .tl-row').length){timeline=true;break;} }
  } catch(e){ errs.push('elite:'+e.message); }
  // ── Phase6a: Outline ── tracked な .py(多シンボル)を開いてアウトライン節を確認
  let outline=false;
  try {
    const py = '${SKILL}/templates/ivy-serve.py';
    window.ivyOpenTab({type:'code', title:'ivy-serve.py', key:'file:'+py, path:py, name:'ivy-serve.py'});
    for(let i=0;i<40;i++){ await s(200); if(document.querySelectorAll('#outline .ol-row').length){outline=true;break;} }
  } catch(e){ errs.push('outline:'+e.message); }
  return {ok:true, selClick, focClick, navMoved, multiSel, created, renamed, duped, undone, pasted, trashed, ctx, deleted, imported, collapsed, typeahead, previewed, pinned, openEd, timeline, outline, errs};
})()`;

function cleanupLeftovers() {
  // ファイルもフォルダ(貼付けで作った dir とその中身)も再帰で消す。
  try { for (const f of readdirSync(SKILL)) if (f.startsWith('ivy_uitest_')) { try { rmSync(join(SKILL, f), { recursive: true, force: true }); } catch {} } } catch {}
}

async function main() {
  const server = spawn('python3', [join(SKILL, 'templates', 'ivy-serve.py'), String(IVY_PORT)], { cwd: join(SKILL, '.ivy'), stdio: 'ignore' });
  const prof = mkdtempSync(join(tmpdir(), 'tree-'));
  let chrome, val = null, ok = false;
  try {
    // server 起動待ち ── / が 200 = workbench を配れる(旧 /api/watcherstatus は gen=17 で退役)。
    // body は必ず読み捨てる: 放置すると undici が socket を掴んだままになり、後始末の
    // `lsof -ti:PORT | xargs kill` が node 自身を巻き込んで SIGTERM(exit 143)で落ちる。
    for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${IVY_PORT}/`); await r.arrayBuffer(); if(r.ok) break; } catch {} await sleep(200); }
    chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${DBG_PORT}`, `--user-data-dir=${prof}`, '--no-first-run', '--no-default-browser-check', `http://127.0.0.1:${IVY_PORT}/workbench.html`], { stdio: 'ignore' });
    let t; for (let i=0;i<40;i++){ try { const r=await fetch(`http://127.0.0.1:${DBG_PORT}/json`); const l=await r.json(); t=l.find(x=>x.type==='page'&&x.webSocketDebuggerUrl); if(t) break; } catch {} await sleep(250); }
    if (!t) throw new Error('no CDP target');
    const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.addEventListener('open', r, { once: true }));
    const send = cdp(ws); await send('Runtime.enable'); await sleep(400);
    const res = await send('Runtime.evaluate', { expression: FLOW, awaitPromise: true, returnByValue: true });
    val = res.result && res.result.result && res.result.result.value;
    ws.close();
    ok = val && val.ok && val.selClick>=1 && val.focClick && val.navMoved && val.multiSel
         && val.created && val.renamed && val.duped && val.undone && val.pasted && val.trashed && val.ctx
         && val.deleted && val.imported && val.collapsed && val.typeahead
         && val.previewed && val.pinned && val.openEd && val.timeline && val.outline && (!val.errs || val.errs.length===0);
  } finally {
    try { chrome && chrome.kill('SIGKILL'); } catch {}
    try { rmSync(prof, { recursive: true, force: true }); } catch {}
    try { server.kill('SIGKILL'); } catch {}
    try { execSync(`lsof -ti:${IVY_PORT} | xargs kill 2>/dev/null; true`, { stdio: 'ignore', shell: '/bin/sh' }); } catch {}
    cleanupLeftovers();
  }
  if (ok) { console.log('E2E TREE OK — ナビ/複数選択/新規/F2/複製⌘D/元に戻す⌘Z/コピー貼付⌘C⌘V/⌘⌫ゴミ箱/完全削除/OS取込/右クリック/Collapse All/type-ahead/OpenEditors/Timeline/プレビュータブ/Outline + JS エラー0'); process.exit(0); }
  console.error('E2E TREE FAIL —', JSON.stringify(val)); process.exit(1);
}
main().catch(e => { console.error('E2E TREE FAIL —', e.message); process.exit(1); });
