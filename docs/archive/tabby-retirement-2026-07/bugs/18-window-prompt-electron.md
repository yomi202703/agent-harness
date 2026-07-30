# B18 — ペイン名の dblclick 改名が無言で効かない(Electron の window.prompt 非サポート)

## 症状
2階層 workspace のペイン切替ボタンをダブルクリックしても名前変更ダイアログが出ず、何も起きない。console にエラーが出る場合もあるが UI は無反応。

## 原因
`renamePane` が `window.prompt()` で入力を取っていた。Electron renderer は `window.prompt` を非サポートで、呼ぶとエラーを投げる/空を返すため、`if (next == null) return` で無言終了していた。Tabby ネイティブのタブ改名も prompt でなく RenameTabModal(モーダル)を使っている。

## ガード
`window.prompt`/`window.alert`/`window.confirm` を renderer で使わない。改名は ws-bar 内でボタンを インライン `<input>`(`*ngIf` で差し替え、Enter=commit / Escape=cancel / blur=commit)にした。NgbModal を DI で引き込まず自己完結。focus は差し替え後 `setTimeout(…,0)` で `this.element.nativeElement.querySelector('.ws-pane-edit')` を focus/select。

## ガードの所在(シンボル)
`WorkspaceTabComponent`: template の `ws-pane-edit` input / `editingPane` / `editingValue` / `renamePane` / `commitRename` / `cancelRename`(src/index.ts)。

## 再発チェック
- renderer コードで `window.prompt/alert/confirm` を使っていないか。ダイアログが要るときは Tabby の Modal(NgbModal + PromptModalComponent)かインライン input で出す。
- commit は Enter と blur の二重発火があるが、`commitRename` の先頭で `editingPane=null` にしパイプ二回目は `!pane` で早期 return する(Escape→cancel→blur も同様に無害)。この早期 return を消すと二重書込みになる。
- `pane.customTitle` 書換は B10 の「attention 残骸を色/タイトルに残さない」に抵触しない(ユーザー命名であって注意表現ではない)。glow は pid∈litPids 駆動で customTitle と無関係。

## →decisions
2026-07-01 — ペイン改名を window.prompt からインライン input へ(Electron 非サポート回避)
