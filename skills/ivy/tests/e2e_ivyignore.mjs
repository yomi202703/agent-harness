// 表示/非表示の選択モード(.ivyignore = gitignore の人間版)の runtime e2e。実 Chrome + 実 :8090。gate 外。
//   使い方: :8090 が上がっている状態で `node skills/ivy/tests/e2e_ivyignore.mjs`。exit 0 = pass。
//
// owner 裁定 2026-07-15: 真実は <treeRoot>/.ivyignore(gitignore と同じ書き味・人が直接編集できる)/
// 選ぶのは「隠す側」(既定は全部見える)/ ファイル名検索も同じ隠しに従う。
//
// この test が固定するのは5つ:
//   1. チェックを外すと .ivyignore に行が書かれ、ツリーから消える
//   2. 検索(⌘P 相当)からも消える ── 見せない物が検索に出るのは矛盾
//   3. 選択モード中は隠した物も出る(取り消せる)
//   4. チェックを戻すと .ivyignore から行が消え、ツリーに戻る
//   5. 人が手で書いたパターン(*.log 等)や注釈を UI が壊さない
import { mkdtempSync, writeFileSync, readFileSync, rmSync, existsSync, mkdirSync } from 'node:fs';
import { tmpdir, homedir } from 'node:os';
import { join } from 'node:path';
import { withPage, report } from '../../webcheck/lib/cdp.mjs';

// HOME 配下でないと server が弾く(under_home)。ただし要求は「配下」であって「直下」ではない
// (ivy-serve.py の under_home() = HOME 自身か HOME + sep 始まり)ので部分ディレクトリで足りる。
// HOME 直下に置くと、漏れた時に人のツリーの根へ直接出る ── bugs/2026-07-15_test-residue-in-home.md。
mkdirSync(join(homedir(), '.cache'), { recursive: true });
const ROOT = mkdtempSync(join(homedir(), '.cache', 'ivy-igtest-'));
mkdirSync(join(ROOT, 'keepdir'));
mkdirSync(join(ROOT, 'hidedir'));
writeFileSync(join(ROOT, 'keepdir', 'inner.txt'), 'inner');
writeFileSync(join(ROOT, 'hidedir', 'secret.txt'), 'secret');
writeFileSync(join(ROOT, 'keep_me.txt'), 'keep');
writeFileSync(join(ROOT, 'hide_me.txt'), 'hide');
writeFileSync(join(ROOT, 'noisy.log'), 'log');
// 人が手で書いた .ivyignore(注釈 + パターン)── UI がこれを壊さないことを見る
const HAND = '# 人が書いた注釈(消えてはいけない)\n*.log\n';
writeFileSync(join(ROOT, '.ivyignore'), HAND);

const URL = process.env.IVY_URL || 'http://localhost:8090/';
const names = (j) => (j.entries || []).map((e) => e.name).sort();

// exit は try/finally を抜けてから撃つ ── try の中で process.exit するとスタックが巻き戻されず
// finally の後始末が飛ぶ(他の e2e と同じ形)。gate = tests/residue_lint_fake.ts。
let code = 1;
try {
  const out = await withPage(URL, async (p) => {
    const api = (path, init) => p.eval(
      `(async () => { const r = await fetch(${JSON.stringify(path)}${init ? ', ' + init : ''}); return await r.json(); })()`);

    // 0. 前提: 手書きの *.log が最初から効いている(noisy.log は出ない)
    const first = await api(`/api/ls?path=${encodeURIComponent(ROOT)}&root=${encodeURIComponent(ROOT)}`);
    const handPatternWorks = !names(first).includes('noisy.log') && names(first).includes('hide_me.txt');

    // 1. hide → .ivyignore に行が入り、ツリーから消える
    await api('/api/ivyignore', `{method:'POST',headers:{'Content-Type':'application/json'},
      body: JSON.stringify({root: ${JSON.stringify(ROOT)}, hide: [${JSON.stringify(join(ROOT, 'hide_me.txt'))}, ${JSON.stringify(join(ROOT, 'hidedir'))}]})}`);
    const afterHide = await api(`/api/ls?path=${encodeURIComponent(ROOT)}&root=${encodeURIComponent(ROOT)}`);
    const hiddenFromTree = !names(afterHide).includes('hide_me.txt') && !names(afterHide).includes('hidedir')
      && names(afterHide).includes('keep_me.txt') && names(afterHide).includes('keepdir');

    // 2. 検索からも消える(索引が .ivyignore を尊重し、mtime 変化でキャッシュが効かない)
    const sHide = await api(`/api/search?q=hide_me&scope=${encodeURIComponent(ROOT)}`);
    const sSecret = await api(`/api/search?q=secret&scope=${encodeURIComponent(ROOT)}`);   // 隠した dir の中身
    const sKeep = await api(`/api/search?q=keep_me&scope=${encodeURIComponent(ROOT)}`);
    const hiddenFromSearch = (sHide.matches || []).length === 0 && (sSecret.matches || []).length === 0
      && (sKeep.matches || []).length === 1;

    // 3. 選択モード(showhidden=1)では隠した物も出て、hidden 印が付く
    const shown = await api(`/api/ls?path=${encodeURIComponent(ROOT)}&root=${encodeURIComponent(ROOT)}&showhidden=1`);
    const hm = (shown.entries || []).find((e) => e.name === 'hide_me.txt');
    const km = (shown.entries || []).find((e) => e.name === 'keep_me.txt');
    const visibleInPickMode = !!hm && hm.hidden === true && !!km && !km.hidden;

    // 4. unhide → ツリーに戻る
    await api('/api/ivyignore', `{method:'POST',headers:{'Content-Type':'application/json'},
      body: JSON.stringify({root: ${JSON.stringify(ROOT)}, unhide: [${JSON.stringify(join(ROOT, 'hide_me.txt'))}]})}`);
    const afterUnhide = await api(`/api/ls?path=${encodeURIComponent(ROOT)}&root=${encodeURIComponent(ROOT)}`);
    const restored = names(afterUnhide).includes('hide_me.txt') && !names(afterUnhide).includes('hidedir');

    // 5. UI(👁)が実在し、押すと選択モードのバーが出る
    const modeUi = await p.eval(`(() => {
      const b = document.getElementById('pickVisBtn'), bar = document.getElementById('visBar');
      if (!b || !bar) return 'ボタン or バーが無い';
      b.click();
      const on = bar.style.display !== 'none';
      b.click();
      return on && bar.style.display === 'none';
    })()`);

    return { handPatternWorks, hiddenFromTree, hiddenFromSearch, visibleInPickMode, restored, modeUi,
             errors: p.errors() };
  });

  // 5(続き). 人の記述を壊していない ── 注釈と *.log が残り、UI の行だけが足し引きされている
  const final = readFileSync(join(ROOT, '.ivyignore'), 'utf8');
  const keptComment = final.includes('# 人が書いた注釈(消えてはいけない)');
  const keptPattern = final.includes('*.log');
  const uiLineGone = !final.includes('/hide_me.txt');
  const uiLineKept = final.includes('/hidedir/');
  const handRespected = keptComment && keptPattern && uiLineGone && uiLineKept;

  const ok = out.handPatternWorks && out.hiddenFromTree && out.hiddenFromSearch
    && out.visibleInPickMode && out.restored && out.modeUi === true && handRespected
    && out.errors.length === 0;
  code = report('e2e_ivyignore', ok, { ...out, handRespected, final }) ? 0 : 1;
} finally {
  try { rmSync(ROOT, { recursive: true, force: true }); } catch { /* */ }
}
process.exit(code);
