# B03 — 全プラグインがセーフモードで無効化

- 症状: 自分のプラグインだけでなく Tabby 全体がセーフモードに入り、全プラグインが無効化される。
- 原因(要約): Tabby は各 ConfigProvider に `platformDefaults[platform]` を読みに行く。これが無いと `undefined['macOS']` で例外→セーフモード。
- ガード: ConfigProvider に `platformDefaults = {}` を必ず置く(空でよい)。
- 所在: ClaudeConfigProvider.platformDefaults(src/index.ts、`= {}`)。
- 再発チェック: ConfigProvider を新設/改修したら platformDefaults が定義されているか。消すと全プラグイン道連れ。
- decisions: コード内コメント(ClaudeConfigProvider 上)が一次。ledger 単独項目は無いがセーフモード回避として記録。
