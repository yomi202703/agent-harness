# B16 — workspace 生成が super() DI 引数不足でクラッシュ

- 症状: 「New Claude workspace」→ dir 選択後に無反応。console に `TypeError: Cannot read properties of undefined (reading 'get')`(`BaseTabComponent`→`SplitTabComponent`→`WorkspaceTabComponent`→factory→`TabsService.create`)。2階層 workspace タブが一切生成できない。
- 原因: 実物 `SplitTabComponent` は `(hotkeys, tabsService, tabRecovery, injector)` の4引数で、`BaseTabComponent` が `injector.get(ConfigService)` を呼ぶ。継承側が3引数しか super に渡さず injector=undefined。
- ガード: `@Inject(Injector) injector` を注入し `super(..., injector)` へ渡す。declarations.d.ts に `Injector` 追加。
- ガードの所在: `WorkspaceTabComponent` constructor / super 呼び出し。
- 再発チェック: コンパイル済み core クラスを継承したら、typings でなく実行 dist の constructor 実体で引数の数・順序・末尾 injector を確認する。super 呼び出しの引数個数が dist の定義と一致していること。Angular core 系は末尾に Injector を base へ流すのが定石。
- →decisions: 2026-07-01(2階層モデル実機検証: super() DI 引数不足)
