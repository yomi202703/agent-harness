# bug: 旧世代の焼き済み view が現行 poll 機構と不整合のまま表に出る

日付: 2026-07-07 / 発見者: owner(workbench の grill ペインで実地)/ 状態: 事例は修正済み・ガードは未実装

## 症状
- workbench の右 grill ペインで開いた decision view(lab_akatsuki_pipeline/decision-konkyo-taiwa.html、2026-07-03 焼き)の相互作用が現行と不整合:
  - 刺すトグル(07-04 廃止)・Cmd+S 保存(現行は送信ボタン)・推し表示+推し色(現行テンプレは選択肢のみ)・重要度ランク(廃止)が残存。
  - serialize ヘッダが旧ループ「AI は毎ターン冒頭で読み」── watcher 起床の現行ループに乗らない。送信は書けるが誰も起きない。
- owner の体感 =「grill の自由記述が poll 送信に対応していない」。

## 原因
- 焼き済み view はテンプレ世代を焼き込みで持つ静的成果物。テンプレ/機構(P0 堅牢化・問いの木転換)が進化しても、過去に焼いた view は再焼きされない。
- 鮮度ハッシュはソース内容のドリフトを検出するが、テンプレ世代のドリフトは検出しない(検出対象外)。
- ivy の /api/scan は稼働 server の *.html を無差別に列挙するため、旧世代 view が現行機構の顔をして workbench に出る。集約(ivy)によって初めて他 repo の旧世代が人の前に並ぶようになった ── 集約が母数を広げた分、必ず再発する。

## 修正(この事例)
- decision-konkyo-taiwa.html を現行 grill-me 形式へ焼き直し: CSS/JS は grill-me/templates/briefing.html の逐語(機械 diff 0)、決定の中身(決着済み11項・開いた問い8つ)は旧版から不変で問いの木に組み替え。推し文は選択肢の1つとして中立化。
- 検証: headless Chrome で send=1・poll-dead 0・旧 UI(sbtn/Cmd+S/推し=)0。

## 再発ガード(候補・未実装 → TODO P2)
- workbench の scan 側で世代検査: view の HTML に現行 poll 層の指紋(送信ボタン生成コード・serialize ヘッダ形)が無ければ左バーで ⚠ 旧世代 と表示する。
- テンプレに世代番号を焼き込み、rebake.py / 焼き手順の機械検証(P0 の3点確認)に世代一致を足す。

## 同根の未解決 gap
- per-view 配線ゆえ、他 repo の view への送信はその repo の session(watcher)が無いと誰も起きない。今回は ivy session が手動で lab の strikes に watcher を張って代行した。ivy server が発見済み view の strikes を横断で見張る中央 watcher は P2 候補。
