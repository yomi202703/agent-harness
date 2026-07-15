#!/bin/sh
# secret_scan.sh - capture の最終ゲート。渡された dir を走査し、既知の secret
# パターンが1件でも見つかれば非0で止まる。パターン台帳は reference/scope.md。
# 使い方: sh secret_scan.sh <走査するディレクトリ>
#
# 注意: パターンごとに個別の grep で当てる(データ駆動ループにすると空白入り regex が
# 単語分割されて誤検出する -- 2026-07-11 の起こしで踏んだ)。private-key は PEM の
# dashes 込みヘッダに厳格化し、ソース中の "PRIVATE KEY" 言及を誤検出しない。
set -eu

DIR="${1:-}"
if [ -z "$DIR" ] || [ ! -d "$DIR" ]; then
  echo "secret_scan: 走査対象ディレクトリを渡せ: sh secret_scan.sh <dir>" >&2
  exit 2
fi

hits=0

# 値は表示しない -- hit したファイル名とパターン名だけ出す。
check() {
  name="$1"; regex="$2"
  files=$(grep -rIlE "$regex" "$DIR" 2>/dev/null || true)
  if [ -n "$files" ]; then
    hits=$((hits + 1))
    echo "secret_scan: [$name] 検出:" >&2
    echo "$files" | sed 's/^/  /' >&2
  fi
}

check "worker-llm-key" 'bytecompute_[A-Za-z0-9]{8,}'
check "github-token"   'gh[pousr]_[A-Za-z0-9]{20,}'
check "aws-access-key" 'AKIA[0-9A-Z]{16}'
check "private-key"    '-----BEGIN [A-Z]+ ?PRIVATE KEY-----'
check "slack-token"    'xox[baprs]-[A-Za-z0-9-]{10,}'

if [ "$hits" -gt 0 ]; then
  echo "secret_scan: $hits 種の secret パターンを検出。bundle を破棄する。" >&2
  exit 1
fi

echo "secret_scan: クリーン($DIR に既知 secret パターン無し)"
exit 0
