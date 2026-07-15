# ADE daemon が古いコードを載せ続ける(in-process module cache)

## 症状
runtime.ts の `=` prefix バグを修正した後も、実 run で「隔離できないので中止」が出続けた。
daemon(node ade/server.ts)は起動時に runtime.ts を import して常駐する ── 後からファイルを
編集しても、生きている daemon プロセスは古い版をメモリに載せたまま。proxy は「port が LISTEN
していれば立て直さない」ので、古い daemon が居座る限り新コードが反映されない。

## 根治
- ade/server.ts を編集したら daemon を kill して再起動する(`kill $(cat ~/.ivy-ade/daemon.pid)`)。
- 開発中の号令: 「ade/ を触ったら daemon を落とす」。orca も daemon-bundle-staleness を検出する
  仕組みを持つ(src/main/daemon/daemon-bundle-staleness.test.ts)── 同じ問題。
- 将来: proxy の ensure に「daemon が載せている vendor commit と現行の PROVENANCE を突き合わせ、
  ズレていれば自動再起動」を足す余地(orca の staleness 検出の翻訳)。今は手動。

## 教訓
定数窓バグ(gen_ok)と同型 ── 「生きている常駐が古い状態を握り続ける」。編集=再起動を1単位に。
