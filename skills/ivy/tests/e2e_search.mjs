// 左サイドバーのファイル名検索(⌘P 相当)の runtime e2e。実 Chrome + 実 :8090。gate 外。
//   使い方: :8090 が上がっている状態で `node skills/ivy/tests/e2e_search.mjs`。exit 0 = pass。
//
// なぜ要るか(2026-07-15・owner「精度が酷い・異様に遅い」): 旧実装は rg の全文 grep + scope 既定 HOME
// で、毎回 8 秒の timeout に達して例外を握り潰し matches:[] を返し、client がそれを「一致なし」と
// 表示していた(実測 HOME 8.03s/0件・repo 0.03s/115件)。owner 裁定でファイル名検索へ切替。
// この test が固定するのは4つ: 名前で当たる / 正規表現として解釈しない / クリックで開く /
// 0件を黙らず「一致なし」と言う。加えて索引が効いて2回目が速いことを API で見る。
//
// 注意(この test 自身の落とし穴): 検索結果は前のクエリの DOM が残るので、単に「.sr-hit が出るまで
// 待つ」と前の結果を掴んで即返る。必ず結果を空にしてから打ち、期待する中身が出るまで待つ。
import os from 'os';
import { withPage, report } from '../../webcheck/lib/cdp.mjs';

const HOME = os.homedir();
const URL = process.env.IVY_URL || 'http://localhost:8090/';
const SCOPE = HOME + '/.claude/skills/ivy';

const out = await withPage(URL, async (p) => {
  await p.waitFor(`typeof window.ivyOpenTab === 'function'`, { timeoutMs: 15000 });
  await p.sleep(800);

  // 打つ前に結果を空にし、DOM が「新しく」埋まるまで待つ(前の結果を掴まない)
  const type = async (q) => {
    await p.eval(`(() => {
      document.getElementById('searchResults').innerHTML = '';
      const el = document.getElementById('searchIn');
      el.value = ${JSON.stringify(q)}; el.dispatchEvent(new Event('input')); return true; })()`);
    await p.waitFor(`document.querySelectorAll('#searchResults .sr-hit').length > 0
                     || !!document.querySelector('#searchResults .sr-note')`, { timeoutMs: 25000 });
    return p.eval(`Array.from(document.querySelectorAll('#searchResults .sr-hit'))
      .map(r => r.querySelector('.tx').textContent)`);
  };

  // 1. 名前で当たり、名前の一致が上位に来る(全文 grep なら本文行が返っていた)
  const n1 = await type('monaco-loader');
  const byName = n1.length > 0 && n1[0] === 'monaco-loader.js';

  // 2. 素直なクエリが素直に当たる(順位)
  const n2 = await type('workbench');
  const ranked = n2.length > 0 && n2[0] === 'workbench.html';

  // 3. 正規表現として解釈しない(旧挙動では "." が任意文字だった)
  const n3 = await type('e2e_search.mjs');
  const exact = n3.length > 0 && n3[0] === 'e2e_search.mjs';

  // 4. 一致しない時は黙らず「一致なし」と言う(0件を空欄にしない)
  await p.eval(`(() => { document.getElementById('searchResults').innerHTML = '';
    const el = document.getElementById('searchIn');
    el.value = 'zzz_no_such_file_zzz_9x8'; el.dispatchEvent(new Event('input')); return true; })()`);
  const emptyNote = await p.waitFor(
    `(() => { const n = document.querySelector('#searchResults .sr-note');
      return n && n.textContent.indexOf('一致なし') >= 0 ? n.textContent : false; })()`,
    { timeoutMs: 25000 });
  const saysEmpty = typeof emptyNote === 'string';

  // 5. クリックでファイルが開く
  await type('monaco-loader.js');
  await p.eval(`(document.querySelector('#searchResults .sr-hit') || {click(){}}).click()`);
  const opened = await p.waitFor(`(() => { const b = document.querySelector('.tab-body:not([style*="none"]) .monaco-editor');
    return !!(b && b.textContent && b.textContent.indexOf('IvyMonaco') >= 0); })()`, { timeoutMs: 15000 });

  // 6. server 契約: 索引が効いて2回目が速い + 面に出せる形(name/rel)で返る
  const api = await p.eval(`(async () => {
    const u = '/api/search?q=monaco&scope=' + encodeURIComponent(${JSON.stringify(SCOPE)});
    await fetch(u);                                   // 索引を温める
    const t0 = performance.now();
    const j = await (await fetch(u)).json();
    return { ms: Math.round(performance.now() - t0), n: (j.matches||[]).length,
             hasFields: !!(j.matches[0] && j.matches[0].name && j.matches[0].rel !== undefined),
             truncated: !!j.truncated };
  })()`);

  return { byName, ranked, exact, saysEmpty, emptyNote, opened, api, errors: p.errors() };
});

const ok = out.byName && out.ranked && out.exact && out.saysEmpty && out.opened === true
  && out.api.n > 0 && out.api.hasFields && out.api.ms < 1000 && out.errors.length === 0;
process.exit(report('e2e_search', ok, out) ? 0 : 1);
