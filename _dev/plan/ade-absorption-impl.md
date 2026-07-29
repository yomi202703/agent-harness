# ADE 吸収 実装 plan(cmux 置換: WezTerm + Herdr + firstmate)

> For agentic workers: REQUIRED SUB-SKILL: superpowers:executing-plans または superpowers:subagent-driven-development でタスク単位に実行。チェックボックスで進捗管理。対話型 harness の起動を伴うステップは「owner 操作」と明記してあり、agent は準備と検証だけを行う。

設計: `_dev/plan/ade-absorption.md`(承認済み)。一次情報は動画字幕・firstmate clone(docs/configuration.md, docs/herdr-backend.md)・kunchenguid/dotfiles clone で確認済み。

Goal: cmux を Herdr + firstmate の2層に置換し、開発作業の主入口を captain 1体にする。

Architecture: WezTerm(端末)→ Herdr(agent 対応 multiplexer・brew core 0.7.4)→ firstmate(agent distro・clone = 導入)→ treehouse worktree(firstmate が同意の上で pinned installer により導入)→ no-mistakes(project mode)。

Tech stack: brew / zsh / Lua(wezterm)/ TOML(herdr)/ firstmate の config ファイル群(gitignored local)。

## Global constraints(全タスクに適用)

- leak-check の pre-commit / pre-push hook を無効化・迂回しない。
- crewmate のモデルは opus / sonnet に固定(Fable 系 NG)。`config/crew-dispatch.json` で強制。
- cmux.app は削除しない(検収完了 + 2週間安定まで残置)。
- firstmate repo 本体(clone した tree)は改変しない。書くのは gitignored な `config/` 配下のみ。
- ~/.claude/CLAUDE.md への Kun ルール反映は本 plan の範囲外(提案ベースで別途)。
- 人向け doc は日本語・no em-dash・no bold(owner 家風)。
- 確認済み事実: gh 認証済み(yomi202703)、jq = /usr/bin/jq、wezterm/tmux は brew 導入済み、~/.config/wezterm/wezterm.lua に既存カスタム(workspace 宣言 + claude 自動起動)あり、~/dotfiles は bootstrap.sh + Brewfile 構成。

---

### Task 1: WezTerm 設定の dotfiles 移管と Kun 基盤の合成

Files:
- Create: `~/dotfiles/wezterm/wezterm.lua`
- Modify: `~/dotfiles/Brewfile`(font 追記)
- Replace: `~/.config/wezterm/` → symlink 化(既存 wezterm.lua は取り込んで退避)

Interfaces:
- Produces: `~/.config/wezterm/wezterm.lua`(symlink 経由)。Task 4 で workspace `firstmate` を使う。

- [ ] Step 1: 既存設定を退避し dotfiles 側へ合成ファイルを作る

```bash
mkdir -p ~/dotfiles/wezterm
cp ~/.config/wezterm/wezterm.lua ~/dotfiles/wezterm/wezterm.lua.pre-ade.bak
```

`~/dotfiles/wezterm/wezterm.lua` を新規作成。内容 = Kun の基盤(実物、下記)+ 既存の workspace 宣言ブロックを統合。workspace リストに firstmate を追加:

```lua
local wezterm = require 'wezterm'
local mux = wezterm.mux
local act = wezterm.action

local config = wezterm.config_builder()

-- Kun Chen dotfiles 由来の基盤(home/.config/wezterm/wezterm.lua 実物)
config.color_scheme = 'rose-pine-moon'
config.font = wezterm.font('Hack Nerd Font')
config.font_size = 15.0
config.window_background_opacity = 0.8
config.macos_window_background_blur = 50
config.hide_tab_bar_if_only_one_tab = true
config.window_decorations = 'RESIZE'

-- 既存の workspace 宣言(A案)を維持 + firstmate を先頭に追加
local workspaces = {
  { name = 'firstmate', path = '~/harness/firstmate' },
  { name = 'skills',   path = '~/.claude/skills' },
  { name = 'akatsuki', path = '~/Projects/lab_akatsuki_pipeline' },
  { name = 'ai-wiki',  path = '~/ai-wiki' },
}

wezterm.on('gui-startup', function()
  for _, ws in ipairs(workspaces) do
    local _, pane, _ = mux.spawn_window {
      workspace = ws.name,
      cwd = ws.path,
    }
    -- firstmate workspace では captain(claude)を起動。他は素のシェル。
    if ws.name == 'firstmate' then
      pane:send_text 'claude\n'
    end
  end
  mux.set_active_workspace(workspaces[1].name)
end)

config.keys = {
  {
    key = ' ',
    mods = 'CTRL|SHIFT',
    action = act.ShowLauncherArgs { flags = 'FUZZY|WORKSPACES' },
  },
}

wezterm.on('update-right-status', function(window, _)
  window:set_right_status(' ' .. window:active_workspace() .. ' ')
end)

return config
```

注: 既存設定にあった「全 workspace で claude 自動起動」は captain 一本化の思想と衝突するため firstmate のみに絞る。skills/akatsuki/ai-wiki の自動起動を残したい場合は owner 判断で if を外す(その場合も captain 運用は成立する)。

- [ ] Step 2: symlink 化

```bash
rm ~/.config/wezterm/wezterm.lua
rmdir ~/.config/wezterm
ln -s ~/dotfiles/wezterm ~/.config/wezterm
```

- [ ] Step 3: font を Brewfile に追記して導入

`~/dotfiles/Brewfile` に追記:

```ruby
cask "font-hack-nerd-font"
```

```bash
brew install --cask font-hack-nerd-font
```

- [ ] Step 4: 検証

```bash
readlink ~/.config/wezterm            # → ~/dotfiles/wezterm
wezterm ls-fonts --list-system | grep -i "hack nerd" | head -1   # → Hack Nerd Font が出る
wezterm --config-file ~/dotfiles/wezterm/wezterm.lua ls-fonts >/dev/null && echo CONFIG_OK
# → CONFIG_OK(Lua が構文/実行エラーなく評価できた)
```

owner 操作: WezTerm を再起動し、rose-pine-moon + フレームレス表示と CTRL+SHIFT+Space の workspace 切替を目視確認。

- [ ] Step 5: commit

```bash
cd ~/dotfiles && git add wezterm/ Brewfile && git commit -m "Adopt Kun Chen wezterm base, merge existing workspaces, add firstmate entry"
```

---

### Task 2: Herdr 導入と設定

Files:
- Create: `~/dotfiles/herdr/config.toml`
- Modify: `~/dotfiles/Brewfile`
- Create: symlink `~/.config/herdr`

Interfaces:
- Produces: PATH 上の `herdr`(protocol 16 / 0.7.4)。Task 3 の `config/backend=herdr` が前提にする。

- [ ] Step 1: install(brew core に formula あり・firstmate 検証済み版と同じ 0.7.4)

```bash
brew install herdr
```

`~/dotfiles/Brewfile` に追記:

```ruby
brew "herdr"
```

- [ ] Step 2: 設定(Kun の config.toml 実物をそのまま採用 ── tmux 互換 prefix)

`~/dotfiles/herdr/config.toml` を作成:

```toml
[keys]
prefix = "ctrl+b"
focus_pane_left  = "prefix+h"
focus_pane_down  = "prefix+j"
focus_pane_up    = "prefix+k"
focus_pane_right = "prefix+l"
split_horizontal = "prefix+double_quote"
split_vertical    = "prefix+percent"
new_tab   = "prefix+c"
close_tab = "prefix+ampersand"
workspace_picker = "prefix+w"
goto             = "prefix+g"
copy_mode  = "prefix+y"

[ui]
agent_panel_sort = "spaces"
```

```bash
ln -s ~/dotfiles/herdr ~/.config/herdr
```

- [ ] Step 3: 検証

```bash
herdr --version    # → 0.7.4(protocol 14 以上であること。firstmate の spawn ゲート条件)
readlink ~/.config/herdr   # → ~/dotfiles/herdr
```

owner 操作: WezTerm 内で `herdr` を起動し、左サイドパネル表示・prefix+c で新タブ・detach 後の再 attach を一度なぞる。

- [ ] Step 4: commit

```bash
cd ~/dotfiles && git add herdr/ Brewfile && git commit -m "Add herdr agent multiplexer with Kun Chen tmux-compatible keybinds"
```

---

### Task 3: firstmate 導入と captain 初回起動

Files:
- Clone: `~/harness/firstmate`
- Create: `~/harness/firstmate/config/backend`(gitignored local)
- Create: `~/harness/firstmate/config/crew-dispatch.json`(gitignored local)

Interfaces:
- Consumes: Task 2 の herdr。
- Produces: 稼働する captain。Task 4-5 は captain との対話で進む。

- [ ] Step 1: clone(gh 認証は確認済み)

```bash
git clone https://github.com/kunchenguid/firstmate ~/harness/firstmate
cd ~/harness/firstmate
```

- [ ] Step 2: backend を herdr に固定(docs/herdr-backend.md の正規手順)

```bash
mkdir -p config
printf 'herdr\n' > config/backend
```

- [ ] Step 3: crewmate のモデル固定(Agent model policy: 判断 = opus / 機械 = sonnet / Fable NG)

同梱の実例をコピーして編集する(スキーマを推測で書かない):

```bash
cp docs/examples/crew-dispatch.json config/crew-dispatch.json
```

編集方針: 全 profile の `harness` を `claude` にし、`model` を次で統一 ── default profile は `sonnet`、調査/設計/レビュー系 rule は `opus`。`opus`/`sonnet` 以外の model 値が残っていないことを確認:

```bash
jq -r '.. | .model? // empty' config/crew-dispatch.json | sort -u
# → opus と sonnet のみが出力されること
```

- [ ] Step 4: captain 初回起動(owner 操作)

WezTerm の firstmate workspace(または `cd ~/harness/firstmate`)で:

```bash
FM_BOOTSTRAP_VERBOSE_FACTS=1 claude
```

- AGENTS.md が接収し bootstrap が走る。不足 toolchain(treehouse 等)は同意を求めてくるので承認する(firstmate 自身の pinned installer `bin/fm-install-treehouse.sh` が入れる。floating latest ではない)。
- `BOOTSTRAP_INFO: crew dispatch active config/crew-dispatch.json` が出ること。`CREW_DISPATCH: invalid` が出たら Step 3 の JSON を修正。

- [ ] Step 5: 検証

```bash
cat config/backend                    # → herdr
command -v treehouse && treehouse --version   # → bootstrap 同意後に PATH にある
```

captain チャットで `/bearings` を実行し、状態レポートが `data/` 配下に生成されることを確認。

fallback(設計の名前付き代替): crew の起動 / 監視 / 回収のいずれかが再現性をもって壊れたら `printf 'tmux\n' > config/backend` で reference backend に切替える。tmux は導入済みなので追加作業なし。切替えたら事象を `_dev/plan/ade-absorption.md` に追記。

commit なし(config/ は firstmate 側で gitignored の local ファイル。これが上流の規約)。

---

### Task 4: パイロット並列走行(受け入れ基準 1・2・4)

Files:
- Create(GitHub): `yomi202703/fm-pilot`(private)

Interfaces:
- Consumes: Task 3 の captain。
- Produces: 受け入れ基準 1・2・4 の合否記録(Task 6 が台帳へ書く)。

- [ ] Step 1: パイロット repo 作成

```bash
gh repo create yomi202703/fm-pilot --private --add-readme
```

- [ ] Step 2: 並列2タスク投入(owner 操作、captain チャットへ)

投入例(ship 1本 + scout 1本):

```
ahoy! look at my github project yomi202703/fm-pilot.
1) ship: README に Purpose / Usage / Layout の3節を書き足して PR にして
2) scout: この repo の構成を監査して、足りない基本ファイル(license, gitignore 等)を報告して
```

- [ ] Step 3: 観察と検証

- Herdr サイドパネルに `fm-<id>` タブが2つ現れ、working / blocked / done の状態遷移がパネルだけで追えること(受け入れ 2)。
- owner は captain 以外のペインに入力せず完了まで到達すること(受け入れ 1)。ship は PR、scout は `data/<id>/report.md` が成果物。
- 走行中に detach し、別シェルから attach し直して crew が生存していること(受け入れ 4)。attach せず覗くなら captain 経由で `bin/fm-peek.sh fm-<id>`。

- [ ] Step 4: 後片付け確認

タスク完了後に worktree が teardown されること(treehouse worktree が残置されない)。

---

### Task 5: no-mistakes ゲートと leak-check 共存(受け入れ基準 3・5)

Interfaces:
- Consumes: Task 4 の fm-pilot。
- Produces: 「検知 → 修正」1周の証跡と hook 生存確認。

- [ ] Step 1: fm-pilot の project mode を no-mistakes に設定(owner 操作)

captain チャットで fm-pilot の mode を `no-mistakes` に指定し、わざと荒い変更(テストなしのロジック追加など)を ship 投入。ゲートが指摘 → crewmate が修正 → 通過、の1周が起きることを確認(受け入れ 3)。ゲートの指摘内容を1件以上記録する。

- [ ] Step 2: leak-check hooks の生存確認(受け入れ 5)

hook 導入済みの実 repo(例: agent-harness)で:

```bash
cd ~/harness/agent-harness
bash skills/leak-check/leak_scan.sh --tracked   # → 正常終了(hit なし)
```

hook が導入されている repo を列挙し、hook ファイルが無傷であることを確認:

```bash
grep -l leak_scan ~/harness/*/.git/hooks/pre-* ~/*/.git/hooks/pre-* 2>/dev/null
```

さらに crewmate の worktree でも hook が効くことを確認する: git worktree は `.git/hooks` を共有するため、hook のある repo を firstmate 経由で触った場合も pre-commit が発火する。fm-pilot は hook なしなので、この確認は hook 導入済み repo を1度 firstmate に触らせた時に行う(初回の実務投入時でよい。その旨を台帳に残す)。

- [ ] Step 3: 干渉の記録

no-mistakes(merge 前ゲート)と leak-check(commit/push 時ゲート)の実行順を観察し、二重報告や衝突があれば `_dev/plan/ade-absorption.md` の「触ってはいけない線」節に追記。

---

### Task 6: 記録と運用切替

Files:
- Create: `~/dotfiles/docs/ade.md`
- Modify: agent-harness の decisions 台帳(AGENTS.md が指す正規の場所に追記)
- Modify: agent-harness の TODO(Deferred 追記)

- [ ] Step 1: repo 側ドキュメント作成(owner 指示事項)

`~/dotfiles/docs/ade.md` を作成し、以下を記載:

- 本セットアップの構成(WezTerm + Herdr + firstmate + treehouse + no-mistakes)と各設定ファイルの所在。
- 異種 harness crewmate の可能性: firstmate は Grok / Pi / Codex / OpenCode も crewmate にできる(Grok は co-primary 推奨)。定額 plan の CLI を crewmate に混ぜれば quota をそちらへ逃がして頭数を増やせる。経路は tmux/Herdr のペイン操縦(send-keys / capture-pane / Herdr socket API)・非対話モード・ACP(acpx)。owner は Grok 定額 plan 未加入のため未検証、加入時に `config/crew-dispatch.json` に grok profile を足して試す。認証は事前の手動 login が前提。

- [ ] Step 2: decisions 追記

agent-harness の decisions 台帳(`docs/decisions/` に日付付きファイルで追加、例 `docs/decisions/2026-07-XX-ade-firstmate-adoption.md`)へ1エントリ: 「開発作業の主入口を orchestrate から firstmate captain に切替(設計 `_dev/plan/ade-absorption.md`)。cmux は2週間安定確認まで残置」。

- [ ] Step 3: TODO へ Deferred 追記

「cmux 引退(app 削除 + Brewfile から除去)[firstmate 実運用2週間安定後]」。

- [ ] Step 4: commit

```bash
cd ~/dotfiles && git add docs/ade.md && git commit -m "Document ADE setup and cross-harness crewmate option"
cd ~/harness/agent-harness && git add -A && git commit -m "Record firstmate adoption decision and cmux retirement trigger"
# 注: _dev は gitignored。decisions/TODO が公開 tree 側にある場合のみ commit が発生する。
```

- [ ] Step 5: 受け入れ基準の全数照合

`_dev/plan/ade-absorption.md` の受け入れ基準 1-6 を1つずつ照合し、合否と証跡(PR URL / report パス / ゲート指摘の内容)を同 plan 末尾に追記する。基準 6(モデル固定)は Task 4-5 の走行タスクの task meta に `model=opus|sonnet` が記録されていることで確認する。
