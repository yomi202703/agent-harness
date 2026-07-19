#!/bin/sh
# restore_mac.sh - 新 Mac で bundle を展開して setup を再構築する。
# 既存 ~/dotfiles/bootstrap.sh に委譲する(brew 導入/bundle/starship/tools.zsh wire を
# 再実装しない)。--dry-run で実変更せず「何をするか」を列挙。
# 使い方: sh restore_mac.sh <tarball> [--dry-run]
set -eu

TARBALL="${1:-}"
DRY=0
[ "${2:-}" = "--dry-run" ] && DRY=1
if [ -z "$TARBALL" ] || [ ! -f "$TARBALL" ]; then
  echo "restore_mac: tarball を渡せ: sh restore_mac.sh <tarball> [--dry-run]" >&2
  exit 2
fi

run() {
  if [ "$DRY" -eq 1 ]; then
    echo "  [dry-run] $*"
  else
    echo "  + $*"
    sh -c "$*"
  fi
}

WORK="$(mktemp -d)"
echo "restore_mac: 展開 -> $WORK"
tar -xzf "$TARBALL" -C "$WORK"
B="$WORK/bundle"
[ -d "$B" ] || { echo "restore_mac: bundle/ が無い -- tarball が壊れている" >&2; exit 1; }

DOTFILES="$HOME/dotfiles"
TABBY_APP="$HOME/Library/Application Support/tabby"
STAMP="$(date +%Y%m%d%H%M%S)"

# 1. dotfiles を配置(既存があれば触らず bootstrap に任せる)。
if [ -d "$DOTFILES" ]; then
  echo "restore_mac: ~/dotfiles は既存 -- そのまま bootstrap を回す"
else
  run "mkdir -p '$DOTFILES' && cp -R '$B/dotfiles/.' '$DOTFILES/'"
fi

# 2. 既存 bootstrap に委譲(brew 導入 -> brew bundle -> starship symlink -> tools.zsh wire)。
if [ -f "$B/dotfiles/bootstrap.sh" ] && [ ! -f "$DOTFILES/bootstrap.sh" ]; then
  run "cp '$B/dotfiles/bootstrap.sh' '$DOTFILES/bootstrap.sh' && chmod +x '$DOTFILES/bootstrap.sh'"
fi
run "sh '$DOTFILES/bootstrap.sh'"

# 3. ~/.claude を clone(既存なら skip)。
if [ -d "$HOME/.claude/.git" ]; then
  echo "restore_mac: ~/.claude は既存 -- clone skip"
else
  run "git clone https://github.com/yomi202703/claude-skills.git '$HOME/.claude'"
fi

# 3c. cmux / Ghostty 設定の復元(常用ターミナル)。既存は backup。
run "mkdir -p '$HOME/.config/ghostty' '$HOME/.config/cmux'"
if [ -f "$B/terminal/ghostty-config" ]; then
  if [ -f "$HOME/.config/ghostty/config" ]; then
    run "cp '$HOME/.config/ghostty/config' '$HOME/.config/ghostty/config.pre-transplant.$STAMP'"
  fi
  run "cp '$B/terminal/ghostty-config' '$HOME/.config/ghostty/config'"
fi
if [ -f "$B/terminal/cmux.json" ]; then
  if [ -f "$HOME/.config/cmux/cmux.json" ]; then
    run "cp '$HOME/.config/cmux/cmux.json' '$HOME/.config/cmux/cmux.json.pre-transplant.$STAMP'"
  fi
  run "cp '$B/terminal/cmux.json' '$HOME/.config/cmux/cmux.json'"
fi

# 4. Tabby 復元(退役予定・過渡期のみ)。
run "mkdir -p '$TABBY_APP'"
if [ -f "$B/tabby/config.yaml" ]; then
  if [ -f "$TABBY_APP/config.yaml" ]; then
    run "cp '$TABBY_APP/config.yaml' '$TABBY_APP/config.yaml.pre-transplant.$STAMP'"
  fi
  run "cp '$B/tabby/config.yaml' '$TABBY_APP/config.yaml'"
fi
# plugins/package.json(自作プラグインの台帳)を戻す。プラグイン source は
# agent-harness の packages/tabby-claude-status/ に同梱されているので、ここでは復元しない。
# ビルドと配置(npm install / file: dep 解決)は agent-harness README「Tabby plugins」節
# の手動手順に従って行う(harness は node/npm を運ばない)。
if [ -f "$B/tabby/plugins/package.json" ]; then
  run "mkdir -p '$TABBY_APP/plugins'"
  run "cp '$B/tabby/plugins/package.json' '$TABBY_APP/plugins/package.json'"
fi

# 5. secret チェックリスト(自動化しない -- 手動 re-auth を促す)。
echo ""
echo "restore_mac: 完了。残りは手動(secret は bundle に無い):"
echo "  1) $B/zshrc.template を参考に ~/.zshrc の WORKER_LLM_API_KEY を実値で埋める"
echo "  2) gh auth login(GitHub CLI OAuth を再取得)"
echo "  3) SSH 鍵が要るなら安全経路で持ち込む"
echo "  4) agent-harness clone の packages/tabby-claude-status/ でプラグインをビルド/配置(README「Tabby plugins」節)"
echo "  5) Tabby を再起動してプラグインの読み込みを確認"
[ "$DRY" -eq 1 ] && echo "  (dry-run だった -- 実変更はしていない)"
