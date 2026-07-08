# gen_ok の窓読みが刺し層の成長と競争して再発(2026-07-08・2件目)

## 症状
gen=6 に rebake 済みの decision-ivy-dogfooding.html が workbench の選択 box で再び「⚠旧世代」。
配信(curl)は gen=6 を返すのに /api/repos の gen_ok=False。

## 原因
1件目(2026-07-08_gen-ok-head-only-false-stale.md)の修正 = 頭16KB+末尾32KB の窓読み。
だが開始マーカー <!-- ivy:strike-layer gen=N --> は「層 script の直前」にあり、
層自身が gen=6 で 35.6KB に育った時点で末尾32KB 窓の外に落ちた。
窓幅の定数が、測ろうとしている対象(層のサイズ)の関数になっていた ── 修正が同じ軸で再発する形。

## 修正
窓読みをやめて全読み(上限 2MB・単一 HTML の床)。view_gen_ok は repo scan の短期キャッシュ配下で
呼ばれるので全読みコストは無視できる。

## 教訓
「大きさに依存する定数窓」で「成長する対象」を探すな。境界検知は全読みか、対象サイズに追随する窓で。
