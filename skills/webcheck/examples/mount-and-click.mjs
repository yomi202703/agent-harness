// webcheck の使用例 ── ページを開き、コンポーネント定義を待ち、要素数を測り、ボタンを押して
// 状態遷移を確かめ、console error 0 を主張する。実物の check スクリプトはこの形をコピーして書く。
//
//   node examples/mount-and-click.mjs <url>
//   例: node examples/mount-and-click.mjs http://localhost:8090/ivy
import { withPage, report } from '../lib/cdp.mjs';

const url = process.argv[2] || 'http://localhost:8090/ivy';

const out = await withPage(url, async (p) => {
  // (1) 後方 inline script で定義される依存が生えるまで待つ(定義順に頼らない ── mount race を踏まない)
  await p.waitFor(`typeof window.IvyTerm !== 'undefined'`, { timeoutMs: 12000 });
  // (2) 実 DOM を測る ── 「タブは出るが中身が mount しない」を xterm 要素数で検出
  const xtermEls = await p.eval(`document.querySelectorAll('.xterm').length`);
  // (3) ボタンを押して状態遷移を起こし、poll 間隔を跨いで結果を読む
  const clicked = await p.click('#claudeTermBtn');
  await p.sleep(1500);
  const tabCount = await p.eval(`document.querySelectorAll('.tab').length`);
  return { xtermEls, clicked, tabCount, errs: p.errors() };
}, { port: 9361 });

const ok = out.xtermEls >= 1 && out.errs.length === 0;
process.exit(report('MOUNT+CLICK', ok, out) ? 0 : 1);
