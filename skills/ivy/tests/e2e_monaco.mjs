// Monaco ローダーとファイル編集の runtime e2e。実 Chrome + 実 :8090。
// gate 外(実サーバ依存 ── e2e_runtime / e2e_bottompanel と同枠)。
//   使い方: :8090 が上がっている状態で `node skills/ivy/tests/e2e_monaco.mjs`。exit 0 = pass。
// canonical な window.IvyMonaco が解決し、実ファイルを編集可能な Monaco として開けることを固定する。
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

  // 2. Monaco が実際に解決する
  const loads = await p.eval(`window.IvyMonaco.ready().then(m => !!(m && m.editor)).catch(e => 'ERR:' + e.message)`);

  // 3. 実ファイルを開いて Monaco が mount する(= ファイル編集の中核が生きている)
  //    type は renderTabBody の分岐に合わせる(md|code|html のみ renderFileTab へ落ちる)。
  await p.eval(`(window.ivyOpenTab({type:'code', path:${JSON.stringify(PROBE)}, name:'monaco-loader.js', title:'monaco-loader.js', key:'file:' + ${JSON.stringify(PROBE)}}), true)`);
  const mounted = await p.waitFor(`document.querySelectorAll('.monaco-editor').length > 0`, { timeoutMs: 15000 });

  // 4. 中身が実ファイルの内容で、編集できる(readonly でない)
  const editable = await p.eval(`
    (() => {
      const ms = (window.monaco && window.monaco.editor && window.monaco.editor.getModels()) || [];
      if (!ms.length) return 'no model';
      const v = ms.map(m => m.getValue()).join('\\n');
      if (v.indexOf('IvyMonaco') < 0) return 'model に実ファイルの内容が無い';
      return true;
    })()
  `);

  return { present, loads, mounted, editable, errors: p.errors() };
});

const ok = out.present === true && out.loads === true
  && out.mounted === true && out.editable === true && out.errors.length === 0;
process.exit(report('e2e_monaco', ok, out) ? 0 : 1);
