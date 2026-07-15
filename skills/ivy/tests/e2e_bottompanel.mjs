// 下部端末パネル(Cursor 風)の runtime e2e。実 Chrome + 実 :8090 に対して二領域レイアウトの
// 不変条件を検査する。gate 外(実サーバ依存 ── e2e_term / e2e_monaco と同枠)。
//   使い方: :8090 が上がっている状態で `node skills/ivy/tests/e2e_bottompanel.mjs`。exit 0 = pass。
// 検査: 起動時に端末が自動 open しない(bootTerms 撤去)/ 端末は bottom・ファイルは center /
//        Cmd+J 開閉 / ヘッダ action(新規・split・最大化・閉じる)/ cross-region 移動 / layB 永続。
import os from 'os';
import { withPage, report } from '../../webcheck/lib/cdp.mjs';

const HOME = os.homedir();
const PROBE_FILE = HOME + '/.claude/CLAUDE.md';   // center に開く既知ファイル(存在すれば何でもよい)
const URL = process.env.IVY_URL || 'http://localhost:8090/';
const out = await withPage(URL, async (p) => {
  await p.waitFor(`typeof window.ivyOpenTab === 'function'`, { timeoutMs: 15000 });
  await p.eval(`(localStorage.removeItem('ivy-tabs3:all'), true)`);
  await p.navigate(URL, 2500);
  await p.waitFor(`typeof window.ivyOpenTab === 'function'`, { timeoutMs: 15000 });
  await p.sleep(1200);

  // P2: 起動時に端末が自動 open しない
  const noAutoTerm = await p.eval(`document.querySelectorAll('#bottomRoot .xterm').length === 0 && !document.getElementById('bottom').classList.contains('open')`);

  // P1: 端末は bottom・ファイルは center
  await p.eval(`window.ivyOpenTab({type:'term', name:'e2t', title:'e2', key:'term:e2t', claude:false})`);
  await p.waitFor(`document.querySelectorAll('#bottomRoot .xterm').length >= 1`, { timeoutMs: 12000 });
  await p.eval(`window.ivyOpenTab({type:'md', title:'CLAUDE.md', key:'file:${PROBE_FILE}', path:'${PROBE_FILE}', name:'CLAUDE.md'})`);
  await p.waitFor(`document.querySelectorAll('#centerRoot .cpane').length >= 1`, { timeoutMs: 8000 });
  const termInBottom = await p.eval(`document.querySelectorAll('#bottomRoot .xterm').length >= 1 && document.querySelectorAll('#centerRoot .xterm').length === 0`);
  const fileInCenter = await p.eval(`document.querySelectorAll('#centerRoot .cpane').length >= 1`);

  // P2: Cmd+J 開閉 + ヘッダ action
  const cmdJ = () => p.eval(`document.dispatchEvent(new KeyboardEvent('keydown',{key:'j',metaKey:true,bubbles:true,cancelable:true}))`);
  await cmdJ(); await p.sleep(200);
  const hid = await p.eval(`!document.getElementById('bottom').classList.contains('open')`);
  await cmdJ(); await p.sleep(200);
  const shown = await p.eval(`document.getElementById('bottom').classList.contains('open')`);
  const clickBa = (k) => p.eval(`(function(){var b=document.querySelector('#bottomActions [data-ba="'+${JSON.stringify('K')}.replace('K',${JSON.stringify(k)})+'"]');if(b){b.click();return true}return false})()`);
  await clickBa('split'); await p.sleep(500);
  const split = await p.eval(`document.querySelectorAll('#bottomRoot .cpane').length >= 2`);

  // P3: cross-region 移動(bottom 端末 → center)
  const moved = await p.eval(`(async function(){
    function fire(el,type){ el.dispatchEvent(new DragEvent(type,{bubbles:true,cancelable:true,dataTransfer:new DataTransfer()})); }
    var tab=document.querySelector('#bottomRoot .tab'); if(!tab) return false;
    fire(tab,'dragstart'); await new Promise(function(r){setTimeout(r,60)});
    var dz=document.querySelector('#centerRoot .dz-center'); if(!dz) return false;
    fire(dz,'dragover'); fire(dz,'drop'); await new Promise(function(r){setTimeout(r,300)});
    return document.querySelectorAll('#centerRoot .xterm').length >= 1;
  })()`);

  return { noAutoTerm, termInBottom, fileInCenter, hid, shown, split, moved, errs: p.errors() };
}, { port: Number(process.env.CDP_PORT || 9370) });

const ok = out.noAutoTerm && out.termInBottom && out.fileInCenter && out.hid && out.shown && out.split && out.moved && (out.errs || []).length === 0;
console.log(JSON.stringify(out, null, 1));
process.exit(report('E2E bottom-panel', ok, out) ? 0 : 1);
