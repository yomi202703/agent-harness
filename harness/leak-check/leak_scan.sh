#!/bin/sh
# leak_scan.sh ── commit に PII/secret/実データを巻き込まないかの事前ゲート。
# usage:
#   sh leak_scan.sh                # 既定: staged 集合(git diff --cached)。無ければ tracked 全体。
#   sh leak_scan.sh --tracked      # 追跡ファイル全体を監査
#   sh leak_scan.sh --staged       # staged のみ(commit 直前ゲート・pre-commit hook 向け)
#   sh leak_scan.sh <file>...       # 明示ファイル群
#   sh leak_scan.sh --records-from <f>  # pre-push hook 用: mode/oid 付きレコード(push される blob を読む)
#   sh leak_scan.sh --files-from <f>    # 旧 hook 互換: path 一覧(中身は作業ツリー)
#   sh leak_scan.sh doctor         # この repo の gate の配線を読む(hook 解決・identity・宣言ファイル・opt-out)。変更しない
#   sh leak_scan.sh install [--copy]  # 配線する: core.hooksPath(--copy なら .git/hooks へ cp+chmod)・global denylist の初期化・doctor
# Run scans in the target repository; its Git context and denylist apply.
# Refusals print ERROR and NEXT as well as the existing GATE verdict.
# Only a rerun after repair can clear a failure; unread content is not a pass.
# The emergency hook bypass is git commit --no-verify.
#
# 検出(高信号・保守側=疑わしきは warn/fail に倒す):
#   [SECRET]   API key/token・sk-/ghp_/AKIA・PEM 秘密鍵・api_key= 形       → fail(exit 1)
#   [EMAIL]    個人 email(noreply/example/invalid は除外)                → fail
#   [HOMEPATH] 絶対ホームパス /Users/<名> ・/home/<名> ・C:\Users\<名>      → fail(placeholder 名は除外)
#              commit 時(hooks/pre-commit)は hard hit が全部自機ホームの HOMEPATH なら、hook が
#              relativize.py で相対パスへ書き換えて通す(scanner 自身は書かない・HOMEPATH-OWN 行で知らせる)
#   [DATAFILE] 追跡下の binary データ(xlsx/pdf/docx 等・中身は未走査)      → warn(実/顧客データでないか確認)
#   [DATAFILE_TEXT] 追跡下の csv/tsv(実質テキスト・中身は走査済み)         → warn(確認済みは .leak-dataok で抑制可)
#   [DENY]     ローカル denylist(実名・勤務先・顧客名 等)の語             → fail
#   [VENDORED] 上の4種の hit のうち、NOTICE.md を持つ package の            → warn(fail にしない)
#              `skills/<pkg>/vendor/` 配下に在るもの。byte-identical で
#              再配布する木は直せないので gate を止める力だけ外し、件数と
#              file 名は必ず出す。NOTICE.md の無い `vendor/` は免除しない。
#
# denylist: 2スコープを合成する(どちらも1行1語・# コメント可・gitignore 必須=それ自体が PII)。
#   global = このディレクトリの .leak-denylist       ── マシン上の全 repo に効く
#   repo   = <repo root>/.leak-denylist              ── その repo だけに効く
#   実名・勤務先・顧客名など「generic パターンでは拾えない自分固有の語」をここに置くと fail 検出できる。
#   語は既定で平文部分一致。`re:<正規表現>` と書くとその repo 固有の形(申込番号13桁 等)を pattern で張れる。
#   repo 側 denylist が tracked だと GATE: error(それ自体が PII の平文台帳なので追跡してはならない)。
# denyexempt: <repo root>/.leak-denyexempt(1行1語・# コメント可・gitignore 必須=それ自体が PII)。
#   global の語を「この repo だけ」外す。顧客名を global に置くと全 repo を予防的に守れるが、
#   その顧客の仕事そのものを持つ repo では台帳の見出し行にまで正当に載るので commit が構造的に
#   不可能になる(MSprimary で実測・2026-07-30)。語を global から抜くと全 repo で守りが消え、
#   必要な repo 全部に repo denylist を配ると平文の PII が repo の数だけ増える。だから既定は
#   守りのままにして、例外を「その例外が実在する repo の側」で1語ずつ宣言する形にした。
#   外せるのは global スコープの語だけ ── repo 側 denylist はその repo のために足した語なので、
#   同じ repo が自分で無効化するのは宣言として意味を成さない。
#   `re:` 行は受けない(広い pattern 一発で検出器が丸ごと死ぬため。外すのは逐語の1語ずつ)。
#   抑制は必ず数で見える([DENY-EXEMPT])。当たらなかった宣言は stale として報告する。
# allowhome: <repo root>/.leak-allowhome(1行1ホーム・# コメント可・追跡してよい)。
#   他機を設計する文書は、その機械のホーム(provisioning 先の /home/agent 等)を書かざるを得ない。
#   行内 `leak-ok` はそこでは使えない ── shell block と、実行者がそのまま写す JSON の中に抑制印が
#   混ざり、文書のほうが壊れる。だから宣言を repo 側に置く。安全性は3つで担保する:
#     1. 項目は「ホーム根 + 名前1つ」に限る(/home のような根だけの宣言は検出器を丸ごと無効化する)。
#     2. 走査している機械自身のホームは決して宣言できない ── 自分の家だけは許可できない。
#     3. 抑制は必ず数で見える([ALLOWHOME])。何も抑制していない宣言は stale として報告する。
#   EMAIL のホスト許可リストを退けた判断とは別物である。あちらは「誰も思いつかなかったホストの分だけ
#   静かに狭くなる」グローバルな網の穴だった。こちらは repo が自分の設計対象を1つずつ名指しする。
# dataok: <repo root>/.leak-dataok(1行 = `<path> <blob oid 先頭12桁以上>`・# コメント可・追跡してよい)。
#   csv/tsv の DATAFILE_TEXT warn を「この中身は人が確認済み」と宣言して抑制する。path だけでは
#   宣言できない ── 確認したのは常に「その時の中身」なので blob oid で固定し、中身が変われば
#   warn が再点灯する(warn 行が現在の oid を提示するので、再確認後の更新は1行の書き換え)。
#   binary 側(xlsx/pdf 等)は宣言できない: 中身を走査しない class の ack は次の変更を黙って通す
#   穴になる。抑制は必ず数で見える([DATAOK])。何も抑制しない宣言は stale として報告する。
# 出力: カテゴリ別 file:line の fingerprint(len/head/伏せ字)のみ ── マッチした生の値は印字しない
#   (scan 出力は scrollback/transcript に落ちるため、印字自体が再漏洩になる)。処置は file:line から開く。
#   exit 1 = 巻き込み危険あり。
# [SCAN-SET](毎回): 列挙件数・本文を実際に走査した件数・未走査の件数を理由別の内訳で印字し、
#   中身を1バイトも読めなかった path は名指しする。「走査集合が黙って縮んだ」を pass と読み違えない
#   ための計器 ── 検出器が 0 件なのと検査対象が 0 件なのは、件数を出さない限り同じ pass に見える。
#   スキップは全経路が計上される(暗黙の continue を作らない)。列挙があるのに本文を1件も読めず、
#   内容取得不能が1件以上あれば GATE: error(exit 2)── 全盲の走行を pass として通さない
#   (方針上のスキップ = binary・submodule だけで 0 件になった時は warn)。
# 読む中身: commit/push される「その blob」を読む(作業ツリーではなく)。
#   --staged / --auto(staged) = index の blob・--records-from = push される commit の blob。
#   作業ツリーだけを見る gate は、commit 後に手元で消した secret を pass と報告する(監査 F3/D4)。
#   --tracked は作業ツリーを読み、disk に無い時だけ object へ落ちる(sparse checkout)。明示ファイル群と
#   --files-from は oid を持たないので作業ツリーだけ ── 読めなければ未走査として計上・名指しする。
# 抑制印と言及の区別: 抑制するのは引用符/backtick に直接包まれていない `leak-ok` だけ。
#   包まれた形は印ではなく言及として扱い、何も抑制せず全検出器に通す([SCAN-SET] に数を出す)。
#   以前は `SUPPRESS in line` が全てだったので、規則そのものを書いた文 ── 「hit は直す、
#   `leak-ok` で抑制しない」── がその行の検出器を全部黙らせていた。実測 2026-10-01、4 repo の
#   印 208 行のうち 55 行が言及だけで、ivy の数えられた抑制 4 件中 3 件が規則についての文だった。
# [STALE-SUPPRESSION](情報のみ・fail にしない): 抑制印の行を suppress 無効で再検査し、どの検出器にも
#   当たらない行を候補として報告する。言及はそもそも抑制枝に来ないので除外規則は持たない ──
#   その除外が抑制側ではなく報告側に付いていたことが上の defect の見えなさの正体だった。
#
# 反肥大 gate: 判定は決定論の平文パターンのみ。汎用 PII の網羅は狙わず「実際に漏れた種別」を確実に殺す。

set -u
here="$(cd "$(dirname "$0")" && pwd)"
mode="${1:---auto}"
refuse() { printf 'ERROR: %s\nNEXT: %s\n' "$1" "$2"; }

# ── doctor / install ── gate の配線を読む・配線する。走査はしない。
# 以前は reference/gitignore-allowlist.md の手順 3-4 と operating-notes.md「hook の解決」が
# 人に「hook を置け・denylist を初期化しろ・hook の SCAN 解決を一度確かめろ」と求めていた。
# 毎 repo で同じ手を打つ作業は計器の側が持つ ── doctor は読むだけ、install は配線して doctor を呼ぶ。
# 印字する path は $HOME を `~` に畳む(この出力も transcript に落ちる)。
# shellcheck disable=SC2088  # 文字どおりの `~` を印字する(展開はしない)
rel_home() { case "$1" in "$HOME"/*) printf '~/%s' "${1#"$HOME"/}" ;; "$HOME") printf '~' ;; *) printf '%s' "$1" ;; esac; }
count_words() { grep -Ecv '^[[:space:]]*(#|$)' "$1" 2>/dev/null | tr -d ' '; }
abs_under() { # path base ── 相対 path を base に貼る。`~/` は git と同じく $HOME へ展開
  # shellcheck disable=SC2088
  case "$1" in /*) printf '%s' "$1" ;; "~/"*) printf '%s/%s' "$HOME" "${1#"~"/}" ;; *) printf '%s/%s' "$2" "$1" ;; esac
}
d_fail=0; d_warn=0
d_ok()   { printf '  ok    %s\n' "$1"; }
d_warn() { d_warn=$((d_warn+1)); printf '  warn  %s\n' "$1"; }
d_bad()  { d_fail=$((d_fail+1)); printf '  FAIL  %s\n' "$1"; refuse 'leak-check wiring is incomplete' "${2:-$1}"; }  # desc [move]

doctor() {
  top="$(git rev-parse --show-toplevel 2>/dev/null)"
  [ -z "$top" ] && { refuse 'doctor requires a Git repository' 'run leak_scan.sh doctor from the target repository'; echo "DOCTOR: error (git repo の外 ── 配線を読む対象がない)"; return 2; }
  cd "$top" || { refuse 'cannot enter target repository' 'restore repository access and rerun doctor'; return 2; }
  gitdir="$(git rev-parse --absolute-git-dir 2>/dev/null)"
  gitcommon="$(cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd)"
  linked=no; [ -n "$gitdir" ] && [ -n "$gitcommon" ] && [ "$gitdir" != "$gitcommon" ] && linked=yes
  echo "leak-check doctor ── $(rel_home "$top")(linked worktree: $linked)"

  # opt-out(git-gate の PreToolUse hook が見る印。owner の宣言なので FAIL ではなく warn)
  if [ -e "$gitdir/leak-check-optout" ]; then
    d_warn "opt-out: $(rel_home "$gitdir")/leak-check-optout が在る ── git-gate は agent の commit/push を止めない(owner の宣言)"
  else d_ok "opt-out: なし"; fi

  # hooks ── git が実際に見る場所。core.hooksPath は `rev-parse --git-path hooks` が全 level を畳んで返す
  hp_origin="$(git config --show-origin --get core.hooksPath 2>/dev/null | cut -f1)"
  hooksdir="$(abs_under "$(git rev-parse --git-path hooks 2>/dev/null)" "$top")"
  if [ -n "$hp_origin" ]; then echo "  hooks: $(rel_home "$hooksdir")(core.hooksPath ← $(rel_home "${hp_origin#file:}"))"
  else echo "  hooks: $(rel_home "$hooksdir")(.git/hooks)"; fi
  canon="$(cd "$here/hooks" 2>/dev/null && pwd -P)"
  for h in pre-commit pre-push post-commit; do
    f="$hooksdir/$h"
    if [ ! -f "$f" ]; then d_bad "$h: 不在 ── sh leak_scan.sh install"
    elif [ ! -x "$f" ]; then d_bad "$h: 実行ビットが無い(git は黙って飛ばす)── chmod +x $(rel_home "$f")"
    elif ! grep -q 'leak' -- "$f" 2>/dev/null; then d_bad "$h: 在るが leak-check ではない(別 tool の hook が名前を取っている)── その hook から leak-check の hook を呼ぶ"
    elif [ "$(cd "$(dirname "$f")" && pwd -P)" = "$canon" ]; then d_ok "$h: leak-check の hook(canonical)"
    elif cmp -s "$f" "$canon/$h"; then d_ok "$h: leak-check の hook の写し(cp 済み ── 更新は届かない)"
    elif ! cmp -s "$f" "$canon/$h" && grep -q 'leak_scan.sh' -- "$f" 2>/dev/null && ! grep -q 'leak-check/hooks' -- "$f" 2>/dev/null; then
      d_warn "$h: leak-check の hook の古い写し(canonical と中身が違う)── sh leak_scan.sh install --copy で更新"
    else d_ok "$h: leak-check へ委譲する hook"; fi
  done

  # scanner ── hook が SCAN を解決する候補列をそのまま辿り、どこに着地するかを言う(旧世代の hook は
  # 抽出前の path しか見ず、不在を skip で通した。2026-07-23)
  hookhere="$(cd "$hooksdir/.." 2>/dev/null && pwd)"
  scan=""
  install="$(git config --get agent-harness.installRoot 2>/dev/null)"; [ -n "$install" ] || install="$HOME/harness/agent-harness"
  for cand in "$hookhere/leak_scan.sh" "$top/harness/leak-check/leak_scan.sh" \
      "$install/harness/leak-check/leak_scan.sh"; do
    [ -f "$cand" ] && { scan="$cand"; break; }
  done
  if [ -z "$scan" ]; then d_bad "scanner: hook の候補列に leak_scan.sh が無い ── hook は commit/push を止める(検査できない = 安全ではない)" \
    'put leak-check leak_scan.sh beside the hooks directory or at harness/leak-check/ of the repository or of the agent-harness install, then rerun doctor'
  elif grep -q -- '--records-from' "$scan" 2>/dev/null; then d_ok "scanner: $(rel_home "$scan")(--records-from 対応)"
  else d_bad "scanner: $(rel_home "$scan") は古い(--records-from 非対応)── pre-push は push を止める" \
    "replace $(rel_home "$scan") with the current leak-check leak_scan.sh, then rerun doctor"; fi

  # identity ── pre-commit と同じ判定。email そのものは印字しない
  email="$(git config user.email 2>/dev/null)"; allow="$(git config --get leak-check.allowEmail 2>/dev/null)"
  case "$email" in
    "") d_warn "identity: user.email 未設定(git 自身が commit を止める)" ;;
    *@users.noreply.github.com) d_ok "identity: user.email は noreply" ;;
    *.invalid|*.test|*.example|*.localhost|*@example.com|*@example.net|*@example.org) d_ok "identity: user.email は予約ドメイン" ;;
    *) if [ "$allow" = "true" ] || [ "$allow" = "$email" ]; then d_ok "identity: 個人 email だが leak-check.allowEmail で許可済み"
       else d_bad "identity: author に個人 email が焼かれる(pre-commit が止める)── git config user.email '<handle>@users.noreply.github.com'、業務 repo なら git config leak-check.allowEmail true"; fi ;;
  esac

  # 宣言ファイル ── 語は印字しない(件数だけ)
  if [ -f "$here/.leak-denylist" ]; then d_ok "denylist(global): $(count_words "$here/.leak-denylist") 語 ── $(rel_home "$here/.leak-denylist")"
  else d_warn "denylist(global): 未初期化 ── install が .leak-denylist.example から作る(語は owner が書く)"; fi
  repo_deny=0
  if [ -f "$gitcommon/leak-denylist" ]; then repo_deny=1; d_ok "denylist(repo): $(count_words "$gitcommon/leak-denylist") 語 ── \$(git rev-parse --git-common-dir)/leak-denylist"; fi
  if [ -f "$top/.leak-denylist" ]; then
    repo_deny=1
    if git ls-files --error-unmatch .leak-denylist >/dev/null 2>&1; then
      d_bad "denylist(repo 旧位置): .leak-denylist が tracked ── 語そのものが PII。git rm --cached .leak-denylist && echo .leak-denylist >> .gitignore"
    else d_warn "denylist(repo 旧位置): $(count_words "$top/.leak-denylist") 語 ── linked worktree からは見えない。mv .leak-denylist \"\$(git rev-parse --git-common-dir)/leak-denylist\""; fi
  fi
  [ "$repo_deny" = 0 ] && d_ok "denylist(repo): なし(global のみ)"
  for ex in "$gitcommon/leak-denyexempt" "$top/.leak-denyexempt"; do
    [ -f "$ex" ] || continue
    if [ "$ex" = "$top/.leak-denyexempt" ] && git ls-files --error-unmatch .leak-denyexempt >/dev/null 2>&1; then
      d_bad "denyexempt: .leak-denyexempt が tracked ── 語そのものが PII。git rm --cached .leak-denyexempt && echo .leak-denyexempt >> .gitignore"
    elif grep -q '^re:' -- "$ex" 2>/dev/null; then d_bad "denyexempt: re: 行がある(scanner は GATE: error で止まる)── 外すのは逐語の1語ずつ"
    else d_ok "denyexempt: $(count_words "$ex") 語 ── $(basename "$ex")"; fi
  done
  [ -f "$top/.leak-allowhome" ] && d_ok "allowhome: $(count_words "$top/.leak-allowhome") 件"
  pubr="$(git config --get-all leak-check.publicRemote 2>/dev/null | tr '\n' ' ')"
  [ -n "$pubr" ] && d_ok "publicRemote(新規 branch の push で公開済みとみなす remote): $pubr"
  [ -f "$top/.leak-dataok" ] && d_ok "dataok: $(count_words "$top/.leak-dataok") 行"

  # .gitignore の形 ── pre-commit は root commit でだけ warn する。ここも warn 止まり
  if [ ! -f "$top/.gitignore" ]; then d_warn ".gitignore: 無い ── reference/gitignore-allowlist.md のテンプレ"
  elif grep -qx '/\*' "$top/.gitignore"; then d_ok ".gitignore: allow-list 形(/*)"
  else d_warn ".gitignore: deny-list 形(足し忘れた物が漏れる)── root commit の前なら allow-list へ(reference/gitignore-allowlist.md)"; fi

  if [ "$d_fail" = 0 ]; then echo "DOCTOR: ok (配線に欠けなし / warn $d_warn)"; return 0; fi
  echo "DOCTOR: attention (FAIL $d_fail / warn $d_warn ── FAIL は hook か scanner か宣言の欠け。上の行の手順で直す)"
  return 1
}

install_gate() { # [--copy]
  copy=0
  case "${1:-}" in --copy) copy=1 ;; "") : ;; *) refuse 'unknown install argument' 'run leak_scan.sh install [--copy]'; return 2 ;; esac
  top="$(git rev-parse --show-toplevel 2>/dev/null)"
  [ -z "$top" ] && { refuse 'install requires a Git repository' 'enter the target repository or initialize it with git init'; echo "INSTALL: error (git repo の外 ── 先に git init)"; return 2; }
  cd "$top" || { refuse 'cannot enter target repository' 'restore repository access and rerun install'; return 2; }
  want="$(cd "$here/hooks" && pwd -P)"
  if [ "$copy" = 1 ]; then
    # cp + chmod +x。更新が届かないので既定ではない ── 別 tool が hooksPath を持つ repo 向け。
    hooksdir="$(abs_under "$(git rev-parse --git-path hooks 2>/dev/null)" "$top")"
    mkdir -p "$hooksdir" || { refuse 'cannot create hooks directory' 'restore hook directory permissions and rerun install'; return 1; }
    for h in pre-commit pre-push post-commit; do
      f="$hooksdir/$h"
      if [ -f "$f" ] && ! grep -q 'leak' -- "$f" 2>/dev/null; then
        echo "install: $h は別 tool の hook が名前を取っている($(rel_home "$f"))── 上書きしない。その hook から leak-check の hooks/$h を呼ぶ"
        refuse 'another tool owns the hook' "call leak-check hooks/$h from the existing hook and rerun doctor"
        return 1
      fi
    done
    for h in pre-commit pre-push post-commit; do cp "$here/hooks/$h" "$hooksdir/$h" && chmod +x "$hooksdir/$h" || { refuse 'cannot install hook' 'restore hook file access and rerun install --copy'; return 1; }; done
    echo "install: hooks を $(rel_home "$hooksdir") へ cp + chmod +x(更新は届かない ── 既定は core.hooksPath)"
  else
    cur="$(git config --local --get core.hooksPath 2>/dev/null)"
    if [ -n "$cur" ]; then
      curdir="$(cd "$(abs_under "$cur" "$top")" 2>/dev/null && pwd -P)"
      if [ "$curdir" = "$want" ]; then echo "install: core.hooksPath は既に leak-check の hooks ── 変更なし"
      elif grep -q 'leak' -- "$curdir/pre-commit" 2>/dev/null && grep -q 'leak' -- "$curdir/pre-push" 2>/dev/null; then
        echo "install: core.hooksPath は既に $(rel_home "$curdir") で、leak-check へ委譲する hook が在る ── 触らない"
      else
        echo "install: core.hooksPath が既に $(rel_home "$curdir")(leak-check ではない)── 上書きしない。その hook から leak-check の hooks を呼ぶか、--copy で .git/hooks へ置く"
        refuse 'another tool owns core.hooksPath' 'call leak-check hooks from the existing hooks and rerun doctor'
        return 1
      fi
    else
      git config core.hooksPath "$want" || { refuse 'cannot configure core.hooksPath' 'restore Git configuration access and rerun install'; return 1; }
      echo "install: git config core.hooksPath $(rel_home "$want")"
    fi
  fi
  if [ ! -f "$here/.leak-denylist" ] && [ -f "$here/.leak-denylist.example" ]; then
    cp "$here/.leak-denylist.example" "$here/.leak-denylist" || { refuse 'cannot initialize global denylist' 'restore skill directory access and rerun install'; return 1; }
    echo "install: global denylist を .leak-denylist.example から作成 ── 語(実名・勤務先)は owner が書く"
  fi
  echo ""
  doctor
}

case "$mode" in
  doctor) doctor; exit $? ;;
  install) shift; install_gate "$@"; exit $? ;;
esac

# Keep scans free of shell here-documents and filesystem record transport.
# -B prevents bytecode writes; -I -S exclude startup hooks and user imports.
PY="$(command -v python3 || command -v python)"
[ -z "$PY" ] && { refuse 'Python is unavailable' 'install python3 on PATH and rerun the scan'; echo "GATE: error (python3/python 不在 ── leak_scan を動かせない)"; exit 2; }
[ -r "$here/leak_scan.py" ] || { refuse 'scanner implementation is unreadable' 'restore leak_scan.py beside leak_scan.sh and rerun the scan'; echo 'GATE: error (scanner implementation unavailable)'; exit 2; }
# Apply an additional read-only boundary where macOS permits it. An outer
# deny-default sandbox can forbid sandbox_apply;
# probe with no scan work so refusal cannot suppress a verdict or run it twice.
# Inherited output descriptors stay usable. The only writable path openings
# allowed are the three shell/loader startup devices; no code redirects to them.
profile='(version 1) (allow default) (deny file-write*) (allow file-write-data (literal "/dev/null") (literal "/dev/tty") (literal "/dev/dtracehelper")) (deny network*)'
if [ -x /usr/bin/sandbox-exec ] &&
    sandbox_probe="$(/usr/bin/sandbox-exec -p "$profile" /usr/bin/true 2>&1)"; then
  exec /usr/bin/sandbox-exec -p "$profile" \
    "$PY" -B -I -S "$here/leak_scan.py" "$@"
fi
exec "$PY" -B -I -S "$here/leak_scan.py" "$@"
