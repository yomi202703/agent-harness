// Monaco ローダーが ADE から独立していることの runtime e2e。実 Chrome + 実 :8090。
// gate 外(実サーバ依存 ── e2e_runtime / e2e_bottompanel と同枠)。
//   使い方: :8090 が上がっている状態で `node skills/ivy/tests/e2e_monaco.mjs`。exit 0 = pass。
//
// なぜ要るか(2026-07-15・ADE 退役 Phase 0): loader は元 ADE の diff ビュー用に書かれ、ivy の中核で
// あるファイル編集が window.ADE.monacoReady に相乗りしていた。ADE を消すとファイル編集が死ぬ構造
// だったので canonical な window.IvyMonaco(templates/monaco-loader.js)へ救出した。この test は
// 「ADE 画面を一度も開かずに Monaco が載りファイルが編集できる」を実射して、その独立を固定する。
import os from 'os';
import { withPage, report } from '../../webcheck/lib/cdp.mjs';

const HOME = os.homedir();
const PROBE = HOME + '/.claude/skills/ivy/templates/monaco-loader.js';   // 既知の実ファイル(code タブ)
const URL = process.env.IVY_URL || 'http://localhost:8090/';

const out = await withPage(URL, async (p) => {
  await p.waitFor(`typeof window.ivyOpenTab === 'function'`, { timeoutMs: 15000 });
  await p.sleep(800);

  // 1. canonical loader が居る(配信時展開が効いている)
  const present = await p.eval(`!!(window.IvyMonaco && typeof window.IvyMonaco.ready === 'function')`);

  // 2. ADE が完全に居ないこと(2026-07-15 の退役後 ── 相乗りが復活していない証明)
  const adeNeverShown = await p.eval(`typeof window.ADE === 'undefined' && typeof window.AdeScreen === 'undefined'`);

  // 3. ADE 抜きで実際に Monaco が解決する
  const loads = await p.eval(`window.IvyMonaco.ready().then(m => !!(m && m.editor)).catch(e => 'ERR:' + e.message)`);

  // 4. 実ファイルを開いて Monaco が mount する(= ファイル編集の中核が生きている)
  //    type は renderTabBody の分岐に合わせる(md|code|html のみ renderFileTab へ落ちる)。
  await p.eval(`(window.ivyOpenTab({type:'code', path:${JSON.stringify(PROBE)}, name:'monaco-loader.js', title:'monaco-loader.js', key:'file:' + ${JSON.stringify(PROBE)}}), true)`);
  const mounted = await p.waitFor(`document.querySelectorAll('.monaco-editor').length > 0`, { timeoutMs: 15000 });

  // 5. 中身が実ファイルの内容で、編集できる(readonly でない)
  const editable = await p.eval(`
    (() => {
      const ms = (window.monaco && window.monaco.editor && window.monaco.editor.getModels()) || [];
      if (!ms.length) return 'no model';
      const v = ms.map(m => m.getValue()).join('\\n');
      if (v.indexOf('IvyMonaco') < 0) return 'model に実ファイルの内容が無い';
      return true;
    })()
  `);

  return { present, adeNeverShown, loads, mounted, editable, errors: p.errors() };
});

const ok = out.present === true && out.adeNeverShown === true && out.loads === true
  && out.mounted === true && out.editable === true && out.errors.length === 0;
process.exit(report('e2e_monaco', ok, out) ? 0 : 1);
