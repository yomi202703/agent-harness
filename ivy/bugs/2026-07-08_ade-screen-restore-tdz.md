# ADE 画面の復元が welcome/タブ群を silent に殺す(宣言順の罠)

## 症状
ivy-screen=ade を記憶した状態でページを開くと、中央のタブ群(welcome ガイド含む)が描かれない。
タブを1枚開くと直る。例外はどこにも出ない。

## 原因
IIFE 序盤の「画面復元」`try{ setScreen('ade') }catch(e){}` が、後方で `var adeGroups = [...]` と
初期化される変数に mountAde→renderAdeGroups 経由で触れる。var は hoist されるが初期化は
ソース順なので undefined.forEach で TypeError → 復元を包む try が握りつぶす。
adeSkeleton の dataset.ready は立ってしまうので、以後 skeleton は再実行されない。

## 是正
復元を setTimeout(…,0) で IIFE 完了後に遅延(同 commit)。

## 教訓
「後で定義される物に触る初期化コード」+「広い try/catch」= 症状だけ残して原因が消える。
復元/自動実行系は必ず全定義後(イベントループ次周)に置く。
