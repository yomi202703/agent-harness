# bug: 二重送信ボタンの重なり ── grill に書いた回答が送信されない(trial Q13 の再発形)

日付: 2026-07-07 / 発見者: owner(grill の問いに多数回答 → 送信 → 自由記述しか届かない)/ 状態: 修正済み・書き込みは無事

## 症状
- workbench の右 grill ペインの問いの木に回答を書き込み、右下の「送信」を押したが、agent に届いたのは workbench の自由記述だけ。grill の回答は送信されなかった(ように見えた)。

## 原因
- 送信ボタンが画面右下に2つ重なっていた: workbench 自身の送信(親ページ・viewport 右下固定・z 上)と、grill iframe 自身の送信(iframe viewport 右下 ≒ ほぼ同座標)。親が上に乗り、押されたのは常に workbench の送信。
- 親の送信は workbench の strikes(.ivy/workbench.strikes.md)だけを serialize する。iframe の中身には(別 origin のため)触れない ── per-view 配線の設計どおりだが、UI が2つの送信を同座標に置いたため「全部送った」ように誤認させた。
- 30問 trial の Q13(split の二重送信ボタン)で一度潰した欠陥の workbench 再発形。trial の決着 =「1画面で紛れない・view 自身の送信を生かす」。

## データ消失なし(重要)
- view の回答欄は入力のたびに localStorage(`anno-draft:<pathname>`・view の origin 側)へ下書き保存される。送信と独立。grill を開き直せば全て復元される ── 消えていない。

## 修正
- workbench 自身の送信クラスタ(送信・バッジ・✎自由記述・浮きパネル)を左下へ退避。右下は「開いている view の送信」の定位置として空ける。
- workbench の送信ラベルを「workbench に送信 ↩」に変更(何が送られるかをボタン自体が言う)。footer に配線の説明(左下=workbench / ペイン右下=view、届く strikes が別)を明記。

## 再発ガード
- position:fixed の操作 UI を持つ view を iframe で束ねる時、ホストの fixed UI と iframe 内の fixed UI が同座標に重なる問題は構造的に再発する。ホスト側の浮き UI は view と衝突しない位置(左下)を定位置とする。
- 恒久解の候補(P2): postMessage で「アクティブな view の送信」をホストから一括で叩ける unified send。canonical 刺し層に listener を足す変更を伴うため、刺し層3枚コピーの共通化と同時に扱う。
