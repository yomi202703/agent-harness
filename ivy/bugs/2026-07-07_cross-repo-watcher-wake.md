# 2026-07-07 HOME 横断 watcher が他 repo の poll を横取りする

## 症状
- ivy session を開始し、CLAUDE.md 手順どおり空 strikes を watch-list に入れて watcher を起動。
- owner が別 repo(lab_akatsuki_pipeline)の grill 木(decision-meigara-master-db)に刺して送信したところ、その repo の stream ではなく ivy session の watcher が起きた。宛先の異なる poll を横取りした。
- lab_akatsuki は自分の view server(:8078)を持ち、その session も自分の strikes を見張っている想定 ── 二重起床/誤起床になる。

## 原因
- ivy/CLAUDE.md の「セッション開始時に必ず(watcher 再起動)」が、各 session に「HOME 配下 depth<=5 の空 *.strikes.md を全 repo ぶん列挙して見張れ」と命じていた。wake 層だけが repo 境界を越えていた。
- 一方で他の二層は既に完全分離できている:
  - view = workbench は他 repo の view を各自のポートから直接 iframe(origin で分離。workbench.html の tab.url / loc.origin)。
  - write-back = strike-layer は相対 `/save` に POST → iframe の origin(配信元サーバ)に戻る。ivy-serve.py の /save は自 ROOT 配下の .md しか書けない(ROOT = os.getcwd() の親)。
- つまり漏れは watcher のスコープ指定のみ。集約 lsof(/api/scan)は display 専用で無関係。

## 修正
- watcher を自 repo の workspace(自分の .ivy/ 配下)だけに scope する。CLAUDE.md の HOME 横断列挙をやめ、ROOT 配下の空 strikes のみ見張る。
- write-back は既に origin/ROOT で分離済みなので、wake を自 repo に閉じれば各 repo が自分の strikes だけを畳む=完全独立になる。view 集約は無害なので残す(owner 判断次第)。

## 再発ガード
- 恒久解の方向は wake を server に寄せること: 各 view server が自分の strikes 変化を検知して自分の session/worker だけを起こす。CLAUDE.md の散文指示に依存する限り、次の session が再び HOME 横断を書き戻すリスクが残る。
- 検証: ivy watcher 起動後、別 repo の strikes に1バイト書いても ivy session が起きないことを1回確認する。
