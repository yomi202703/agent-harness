# personal-ops-skill ── 別 PC セットアップ段取り

この repo は `pattern-coach` / `personal-ops` / `self-model` の3 skill を持ち、`~/.claude/skills/` からシンボリックリンクで参照されている。`~/.claude`(= GitHub の `claude-skills`)を別 PC で clone しても、この3 skill はリンク切れになる。理由は2つ。

- git はリンク先の中身でなくリンク(パス文字列)を保存するため、別 PC には実体が無い。
- そもそも `claude-skills` 側ではこのリンクを追跡していない(意図的に除外)。

よってこの repo を別 PC で独立に clone し、同じ場所へリンクを張り直す必要がある。

## 前提: この repo に remote を付ける(初回だけ・今の Mac で)

まだ remote 未設定。GitHub に private repo を作ってから:

```sh
cd ~/Projects/personal-ops-skill
git remote add origin https://github.com/<github-user>/personal-ops-skill.git
git push -u origin main
```

private 推奨。個人ログ・自己モデル系の skill であり、公開 repo に置くものではない。

## 別 PC 側の手順

### 1. この repo を clone

`~/.claude/skills/` のリンク先は絶対パス `/Users/<user>/Projects/personal-ops-skill/...`。リンクを張り直すので clone 先は任意だが、同じ相対構成に揃えると楽。

```sh
mkdir -p ~/Projects
git clone https://github.com/<github-user>/personal-ops-skill.git ~/Projects/personal-ops-skill
```

### 2. `~/.claude/skills/` にリンクを張る

`claude-skills` を clone した後、この repo の skill 3つへリンクを作る。

```sh
cd ~/.claude/skills
for s in pattern-coach personal-ops self-model; do
  ln -sfn ~/Projects/personal-ops-skill/skills/$s ./$s
done
ls -la | grep -E 'pattern-coach|personal-ops|self-model'   # -> 相手先が表示されればOK
```

`ln -sfn` の `-n` はリンク先が既存ディレクトリでも中に潜らず張り替える指定。ユーザ名が違う Mac / Windows でも、リンク先を実際の clone 先に合わせれば同じ。

### 3. 確認

Claude Code を起動し、`/pattern-coach` などが認識されればリンク成立。リンク切れなら `readlink ~/.claude/skills/personal-ops` で指している先を確認し、clone 先と一致させる。

## 更新フロー(両 PC 共通)

3 skill の中身を触ったら、リンク経由でなくこの repo で commit / push する(`claude-skills` には入らない)。

```sh
cd ~/Projects/personal-ops-skill
git add -A && git commit -m "..." && git push
# 別 PC 側は git pull で追従(リンクはそのまま)
```

## 注意

- `_dev/` や個人データは `.gitignore` を確認してから push。income / 実ログ / PII を公開 repo に載せない。
- Windows は symlink に管理者権限 or developer mode が要る場合がある。ダメなら junction(`mklink /J`)で代替。
