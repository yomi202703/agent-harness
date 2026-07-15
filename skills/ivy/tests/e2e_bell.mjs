// 完了 glow(端末ベル駆動)の runtime e2e。実 Chrome + 実 :8090 + 実 PTY。gate 外。
//   使い方: :8090 が上がっている状態で `node skills/ivy/tests/e2e_bell.mjs`。exit 0 = pass。
//
// なぜ要るか(2026-07-15): glow は元々「claude を --settings 付きで ivy 自身が起動 → hook が state file
// を書く → /api/termstate を 4 秒 poll」だった。ivy が起動を所有する時しか効かない設計で、端末を素シェル化
// (claude は owner が自分で打つ)した途端に全滅した。owner の指摘「tabby では自分で開いた claude でも
// 光っている」が正しく、端末ベル(BEL)は誰がどう起動したかに依存しない汎用の合図。
// この test が固定するのは3つ: 実 PTY のベルで光る / 見ているタブは光らない / 見たら消える。
import { withPage, report } from '../../webcheck/lib/cdp.mjs';

const URL = process.env.IVY_URL || 'http://localhost:8090/';

const out = await withPage(URL, async (p) => {
  await p.waitFor(`typeof window.ivyOpenTab === 'function'`, { timeoutMs: 15000 });
  await p.sleep(600);

  // 端末を2枚。b1 でベルを鳴らし、b2 を active にして「見ていない」状態を作る。
  await p.eval(`window.ivyOpenTab({type:'term', name:'bell1', title:'bell1', key:'term:bell1'})`);
  await p.waitFor(`document.querySelectorAll('#bottomRoot .xterm').length > 0`, { timeoutMs: 15000 });
  await p.sleep(1500);
  await p.eval(`window.ivyOpenTab({type:'term', name:'bell2', title:'bell2', key:'term:bell2'})`);
  await p.sleep(1800);
  const twoTerms = await p.eval(`document.querySelectorAll('.tab[data-term-name]').length >= 2`);
  const b2Active = await p.eval(`!!document.querySelector('.tab[data-term-name="bell2"].active')`);

  // 1. 実 PTY からのベルで光る ── shell に printf '\a' を打鍵させる(onData → WS → PTY → 出力 → BEL)。
  //    paste() は使わない ── bracketed paste では shell が改行を実行せず、コマンドが行に残るだけになる
  //    (実測 2026-07-15)。input() は「人が打った」経路そのもの。
  await p.eval(`(() => {
    const b = Array.from(document.querySelectorAll('.tab-body')).find(x => x._ivyTerm);
    b._ivyTerm.term.input("printf '\\\\a'\\r");
    return true; })()`);
  const glowFromPty = await p.waitFor(
    `!!document.querySelector('.tab[data-term-name="bell1"].tab-glow')`, { timeoutMs: 8000 })
    .catch(() => false);

  // 2. 見ているタブ(active)は鳴っても光らない
  await p.eval(`(() => {
    const hs = Array.from(document.querySelectorAll('.tab-body')).map(x => x._ivyTerm).filter(Boolean);
    hs[hs.length - 1].term.write('\\x07');      // active な bell2 へ直接 BEL
    return true; })()`);
  await p.sleep(700);
  const activeStaysDark = await p.eval(`!document.querySelector('.tab[data-term-name="bell2"].tab-glow')`);

  // 3. 見たら消える(bell1 を active にすると glow が落ちる)
  await p.eval(`(document.querySelector('.tab[data-term-name="bell1"]') || {click(){}}).click()`);
  await p.sleep(700);
  const clearedOnView = await p.eval(`!document.querySelector('.tab[data-term-name="bell1"].tab-glow')`);

  // 4. server への glow poll(/api/termstate)を張っていない ── 旧経路が消えたことの確認
  const noPoll = await p.eval(`performance.getEntriesByType('resource')
    .filter(e => e.name.indexOf('/api/termstate') >= 0).length === 0`);

  return { twoTerms, b2Active, glowFromPty, activeStaysDark, clearedOnView, noPoll, errors: p.errors() };
});

const ok = out.twoTerms && out.b2Active && out.glowFromPty === true && out.activeStaysDark
  && out.clearedOnView && out.noPoll && out.errors.length === 0;
process.exit(report('e2e_bell', ok, out) ? 0 : 1);
