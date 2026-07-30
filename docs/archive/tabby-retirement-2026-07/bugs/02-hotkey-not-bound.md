# B02 — hotkey を割り当ててもバインドされない

- 症状: 新しい hotkey を provide() で出して Settings で割り当てても効かない。
- 原因(要約): config.store は defaults をスキーマにした Proxy。defaults.hotkeys に無い id は config.yaml に書いても store に露出せず HotkeysService が認識しない。
- ガード: 新 hotkey id は必ず `ClaudeConfigProvider.defaults.hotkeys` に宣言する(既定 `[]` で可)。provide() / hotkey$ 購読 / defaults の3か所を揃える。
- 所在: ClaudeConfigProvider.defaults.hotkeys、ClaudeHotkeyProvider.provide()、hotkey$ 購読分岐(src/index.ts)。
- 再発チェック: 新 hotkey を足したら、3か所すべてに同じ id があるか。defaults だけ漏れると静かに無反応。
- decisions: 2026-06-28「追加ペインを上/下方向にも割れる別ホットキーを追加」(地雷回避(1))。
