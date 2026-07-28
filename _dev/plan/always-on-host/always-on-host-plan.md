# 常時稼働ホストへの移行: 手順 (2026-07-28)

調査記録は `always-on-host-findings.md`。この文書は実行手順のみ。
保存先は暫定でスクラップパッド。agent-harness の `_dev/plan/` 配下へ移すこと。

## 確定した構成

```structure
┌ ホスト  Windows 11 Home デスクトップ（32GB / Ryzen / RX 7800 XT）
│   ├─ Windows はそのまま。ゲーム（Riot / Steam）は今まで通り
│   │    └─ Riot は Vanguard により Linux 不可。Windows 置き換えは選択肢から除外
│   ├─ VirtualBox に Linux VM。VBoxAutostart で起動時に自動立ち上げ
│   │    └─ Pro / Hyper-V は当面不要。Home のまま無料で組む
│   └─ VM の中に Herdr サーバー + claude + grok + treehouse + no-mistakes
│
├ 経路  Tailscale
│   ├─ Windows 本体（OpenSSH Server を有効化。VM が落ちた時の入口）
│   ├─ Linux VM
│   ├─ MacBook
│   └─ Android
│
├ リポジトリ
│   ├─ PII なし  → GitHub private（既存のまま）
│   └─ PII あり  → デスクトップ上の bare リポジトリ。GitHub には出さない
│        └─ 正本は会社契約の Google Drive。手元は全部作業用の複製
│
├ 端末
│   ├─ MacBook ── 予備として完全な作業環境を維持する。何も減らさない
│   └─ Android ── Claude アプリの遠隔操作＋通知（無料）
│
└ 復旧  スマートプラグ / BIOS 通電時自動起動 / Windows へ SSH
```

## 段階

### 0. 着手前（この Mac だけで完結、無料）

- [ ] remote の無い6本に remote を用意する。これが唯一の前提条件
      - trawl: PII が無ければ GitHub private
      - MSprimary / TDF / pdftomd / recall / personal-recommender: 段階3でデスクトップ側に置く。今は commit だけ済ませる
- [ ] 未 push を減らす。ivy の main が 117 先行、agent-harness の search-methods が 59先行44遅れ
- [ ] MSprimary の `feat/business-app-mock` が MacBook にしかないことを確認（firstmate 側のクローンには無い）
- [ ] デスクトップの実消費電力をワットチェッカーで測る（2,000円程度）
      調査の推定は壁で 55〜85W、月1,200〜1,900円。GPU のアイドルは 12W なので支配的なのは本体側

停止条件: PII を含むかの判定に迷う repo が出たら、そこで止めて確認する。

### 1. デスクトップを常時稼働にする

- [ ] スリープと休止を無効化。電源プランを固定
- [ ] BIOS で「通電時に自動起動（Restore on AC Power Loss = Power On）」を有効化
- [ ] Windows Update: アクティブ時間の設定と一時停止（Home では最大35日）
- [ ] Windows に OpenSSH Server を導入（設定 > オプション機能）
- [ ] Tailscale を導入
- [ ] 仮想マシンプラットフォーム（WSL2 用）を無効化する。有効だと VirtualBox が遅い互換モードになる

確認: MacBook から Tailscale 経由で Windows に SSH で入れること。

### 2. Linux VM を立てる

- [ ] VirtualBox を導入し、Ubuntu LTS の VM を作成
      メモリ配分は 16GB / 16GB を起点に。動的に振りたければ後で調整
- [ ] VBoxAutostart を設定（Oracle 公式マニュアル ch.9 の Windows 手順）
      1. 共有の autostart 設定ファイルを作る
      2. システム環境変数 `VBOXAUTOSTART_CONFIG` を向ける
      3. `VBoxAutostartSvc install --user=<user> --password-file=...`
      4. `VBoxManage modifyvm <VM> --autostart-enabled on`
- [ ] VM に Tailscale を導入

確認（必須）: Windows を再起動して、ログオンせずに VM が自動で立ち上がること。
これが通らなければ先へ進まない。通らない場合は Pro + Hyper-V に切り替える判断をする。

### 3. 道具を入れて認証を通す

```
sudo apt update && sudo apt install -y curl git tmux ca-certificates
curl -fsSL https://claude.ai/install.sh | bash
curl -fsSL https://x.ai/cli/install.sh | bash
curl -fsSL https://herdr.dev/install.sh | sh
curl -fsSL https://kunchenguid.github.io/treehouse/install.sh | sh
curl -fsSL https://raw.githubusercontent.com/kunchenguid/no-mistakes/main/docs/install.sh | sh
# gh は公式 apt リポジトリから
npm i -g gh-axi tasks-axi quota-axi
```

- [ ] claude: `claude` を実行し、表示される URL を手元のブラウザで開いてコードを貼る
      `setup-token` は使わない。遠隔操作が張れなくなる
- [ ] grok: `grok login --device-auth`
- [ ] gh: 装置コード方式、または `GH_TOKEN`
- [ ] `loginctl enable-linger $USER`（no-mistakes のデーモンがログアウトで死ぬのを防ぐ）

運ばないもの: lavish-axi（使用実績1件）、chrome-devtools-axi（Chrome の実体が要る）。
必要になったら足す。

停止条件: 認証がどれか一つでも通らなければ、そこで止める。

### 4. firstmate と作業ツリーを移す

- [ ] firstmate のツリーを移送。14個のワークツリーが1つの `.git` にぶら下がっている構造を壊さない
      うち2つは副長のホーム（`.treehouse/firstmate-7bab20/2` と `/4`）
- [ ] projects 配下を再取得。GitHub にあるものは clone、PII のものは MacBook から直接運ぶ
- [ ] PII の5本について、VM 側に `git init --bare` で置き場を作り、MacBook から push
      MacBook 側の remote は `ssh://<tailnet名>/<path>` 形式
- [ ] no-mistakes を必要な repo だけ `init` し直す
      現在9本繋がっているが、実際に走行があったのは agent-harness / firstmate / fm-pilot の3本。
      3本に絞ってよい。各 repo の git config に macOS 絶対パスが埋まっているため、全て貼り直しになる
- [ ] `config/backend` は `herdr` のまま
- [ ] `config/crew-harness` に grok を設定する（captain.md の方針が未実装のため）

確認: `bin/fm-session-start.sh` が最後まで通ること。

### 5. 端末をつなぐ

- [ ] MacBook: Tailscale 経由で `herdr --remote <host>`、または SSH してから `herdr`
- [ ] Android: Claude アプリを入れ、VM 側で `claude remote-control` を起動
      `/config` で「Push when Claude decides」と「Push when actions required」を有効化
- [ ] 必要なら Moshi の無料版、または Herdr のコミュニティプラグイン AltanS/collie（Tailscale 越しの PWA）

確認: MacBook を閉じて外出し、スマホで判断待ちの通知を受け取れること。

### 6. macOS 依存の置き換え

- [ ] 警報の通知先を macOS の通知から別チャネルへ（`config/wedge-alarm`）
- [ ] quota-axi は Linux では `~/.claude/.credentials.json` を読む。現在の認証エラーは解消するはず

### 7. 不在に耐えるか確かめる（出発前に必須）

- [ ] スマートプラグを導入（2,000〜4,000円）
- [ ] 実地試験: 実際にコンセントを抜いて、自動で全部戻るか確かめる
      BIOS 起動 → Windows 起動 → VM 自動起動 → Herdr サーバー復帰
- [ ] Windows Update の再起動を意図的に起こして、同じ経路で戻るか確かめる
- [ ] 留守中に電源ボタンを押せる人を1人確保する

この2つの試験が通らなければ、Pro + Hyper-V への移行か、中古の小型機（5〜7万円、実測アイドル11〜12W）
の購入を検討する。

### 8. 並走と撤収

- [ ] 1〜2週間、MacBook 側も動く状態を保ったまま並走
- [ ] MacBook は予備として維持し続ける。減らさない
- [ ] 判断点: このまま続けるか、Pro に上げるか、小型機を買うか

## 見送った選択肢と理由

- Linux 置き換え: Riot の Vanguard が Linux で動かない
- WSL2: session 0 から使えず、自動ログオン（レジストリに平文パスワード）が必要になる
- Pro + Hyper-V: 当面不要。VirtualBox の自動起動で同じことができる。段階7で駄目なら移る
- VPS: 3年で約31万円。デスクトップの約4倍。耐久性の基準がノートPCの予備で足りるため割に合わない
- Mac mini / 新品小型機: 買う前に既存の機械で試せる
- 中古小型機: 段階7が通らなかった場合の受け皿として保留
- Oracle Cloud 無料枠: 12GB 上限とアイドル回収
- Hetzner: 東京リージョンなし
- agent-swarm / cindy: firstmate の置き換えであって、この問題を解かない
- デュアルブート: ゲームのたびに艦隊が止まる

## 未解決のまま残るもの

- Herdr は公開4か月の 0.x。数週間の連続稼働の実績がない。版上げでペインが死ぬ場合がある
- no-mistakes のレビュー役は claude か codex のみ。grok が選べず、Claude の週次上限を消費する
- 未コミットの変更はホストが死ぬと取り出せない
- Windows 自体が起動不能になった場合、帰宅まで復旧できない
