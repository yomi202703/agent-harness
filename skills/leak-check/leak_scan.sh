#!/bin/sh
# leak_scan.sh ── commit に PII/secret/実データを巻き込まないかの事前ゲート(rika-chan の commit 前に挟む)。
# usage:
#   sh leak_scan.sh                # 既定: staged 集合(git diff --cached)。無ければ tracked 全体。
#   sh leak_scan.sh --tracked      # 追跡ファイル全体を監査
#   sh leak_scan.sh --staged       # staged のみ(commit 直前ゲート・pre-commit hook 向け)
#   sh leak_scan.sh <file>...       # 明示ファイル群
#   sh leak_scan.sh --records-from <f>  # pre-push hook 用: mode/oid 付きレコード(push される blob を読む)
#   sh leak_scan.sh --files-from <f>    # 旧 hook 互換: path 一覧(中身は作業ツリー)
#   sh leak_scan.sh doctor         # この repo の gate の配線を読む(hook 解決・identity・宣言ファイル・opt-out)。変更しない
#   sh leak_scan.sh install [--copy]  # 配線する: core.hooksPath(--copy なら .git/hooks へ cp+chmod)・global denylist の初期化・doctor
#
# 検出(高信号・保守側=疑わしきは warn/fail に倒す):
#   [SECRET]   API key/token・sk-/ghp_/AKIA・PEM 秘密鍵・api_key= 形       → fail(exit 1)
#   [EMAIL]    個人 email(noreply/example/invalid は除外)                → fail
#   [HOMEPATH] 絶対ホームパス /Users/<名> ・/home/<名> ・C:\Users\<名>      → fail(placeholder 名は除外)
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
d_bad()  { d_fail=$((d_fail+1)); printf '  FAIL  %s\n' "$1"; }

doctor() {
  top="$(git rev-parse --show-toplevel 2>/dev/null)"
  [ -z "$top" ] && { echo "DOCTOR: error (git repo の外 ── 配線を読む対象がない)"; return 2; }
  cd "$top" || return 2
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
  for h in pre-commit pre-push; do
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
  for cand in "$hookhere/leak_scan.sh" "$top/skills/leak-check/leak_scan.sh" \
      "$HOME/.claude/skills/leak-check/leak_scan.sh" \
      "$top/skills/rika-chan/reference/leak_scan.sh" "$HOME/.claude/skills/rika-chan/reference/leak_scan.sh"; do
    [ -f "$cand" ] && { scan="$cand"; break; }
  done
  if [ -z "$scan" ]; then d_bad "scanner: hook の候補列に leak_scan.sh が無い ── hook は commit/push を止める(検査できない = 安全ではない)"
  elif grep -q -- '--records-from' "$scan" 2>/dev/null; then d_ok "scanner: $(rel_home "$scan")(--records-from 対応)"
  else d_bad "scanner: $(rel_home "$scan") は古い(--records-from 非対応)── pre-push は push を止める"; fi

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
  case "${1:-}" in --copy) copy=1 ;; "") : ;; *) echo "install: 未知の引数 $1(受けるのは --copy だけ)"; return 2 ;; esac
  top="$(git rev-parse --show-toplevel 2>/dev/null)"
  [ -z "$top" ] && { echo "INSTALL: error (git repo の外 ── 先に git init)"; return 2; }
  cd "$top" || return 2
  want="$(cd "$here/hooks" && pwd -P)"
  if [ "$copy" = 1 ]; then
    # cp + chmod +x。更新が届かないので既定ではない ── 別 tool が hooksPath を持つ repo 向け。
    hooksdir="$(abs_under "$(git rev-parse --git-path hooks 2>/dev/null)" "$top")"
    mkdir -p "$hooksdir"
    for h in pre-commit pre-push; do
      f="$hooksdir/$h"
      if [ -f "$f" ] && ! grep -q 'leak' -- "$f" 2>/dev/null; then
        echo "install: $h は別 tool の hook が名前を取っている($(rel_home "$f"))── 上書きしない。その hook から leak-check の hooks/$h を呼ぶ"
        return 1
      fi
    done
    for h in pre-commit pre-push; do cp "$here/hooks/$h" "$hooksdir/$h" && chmod +x "$hooksdir/$h" || return 1; done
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
        return 1
      fi
    else
      git config core.hooksPath "$want" || return 1
      echo "install: git config core.hooksPath $(rel_home "$want")"
    fi
  fi
  if [ ! -f "$here/.leak-denylist" ] && [ -f "$here/.leak-denylist.example" ]; then
    cp "$here/.leak-denylist.example" "$here/.leak-denylist" && echo "install: global denylist を .leak-denylist.example から作成 ── 語(実名・勤務先)は owner が書く"
  fi
  echo ""
  doctor
}

case "$mode" in
  doctor) doctor; exit $? ;;
  install) shift; install_gate "$@"; exit $? ;;
esac

# 走査対象一覧は temp file 経由で python へ渡す(heredoc が stdin を占有するため pipe は使えない)。
# 中身は NUL 区切りの git 構造レコード ── path に改行/タブが入ってもレコードが割れない。
flist="$(mktemp)"
trap 'rm -f "$flist"' EXIT HUP INT TERM

# --- 走査対象の決定 ---
# 列挙は必ず core.quotePath=false と -z の両方で受ける。
#   quotePath は git の既定が true で、非 ASCII を含む path を "\346\227\245..." と octal escape した
#   別文字列で返す。その文字列は disk に存在しないので対象が黙って走査集合から落ち、検査していない
#   のに GATE: pass と出る(実測で 842 中 664 件 = 79% が escape される repo があった)。
#   quotePath=false だけでは足りない ── tab は git 2.50 でも C-quote されるので -z が要る。
#   repo/machine の git config に依存させて直すのは不可: 設定の無い machine で計器が無言で死ぬ、
#   というのが元の欠陥そのもの。
# path だけでなく mode と blob oid も一緒に受ける。
#   mode = gitlink(160000)を「親からは中身が見えない submodule」として名指しするため
#   oid  = 作業ツリーではなく commit/push される中身そのものを読むため
# fmt: records = git の構造出力(ls-files -s / ls-tree / diff --raw) / names = 素の path 列
# src: object = blob を読む(commit/push される中身) / worktree = disk を読む
gitq() { git -c core.quotePath=false "$@" 2>/dev/null; }
fmt=records
src=worktree

# 列挙コマンドの exit status は必ず捕まえる。失敗した git も読めなかった file も空を返すので、
# status を見ないと「列挙が壊れた」と「対象が本当に 0 件」が同じ空集合に潰れ、無検査の pass になる。
enum_err=""

# 列挙の第二経路。-s 無しの `ls-files -z`(--tracked)/ `--name-only -z`(--staged)で NUL を数え、
# python 側が構造レコードから数えた `列挙 N` と突き合わせる。同じ git を別の出力形式で読むので、
# レコードの parse が黙って落とした分(想定外の形・split の誤り)だけがここに出る。
# 一致しなければ GATE: error ── 「列挙側の故障で hit 0 件」を clean と読ませない。
expect_n=""
count_nul() { tr -cd '\0' < "$1" | wc -c | tr -d ' '; }
second_route() { # cmd... ── 失敗したら空(照合しない・enum_err は本経路が持つ)
  f2="$(mktemp)"
  if gitq "$@" > "$f2"; then expect_n="$(count_nul "$f2")"; else expect_n=""; fi
  rm -f "$f2"
}

case "$mode" in
  --tracked)
    gitq ls-files -s -z > "$flist" || enum_err="git ls-files -s (--tracked)"
    [ -z "$enum_err" ] && second_route ls-files -z ;;
  --staged)
    # commit されるのは作業ツリーではなく index の中身なので index blob を読む。
    # R/T も拾う ── ACM だけだと rename だけの commit が空集合になり、無検査の pass になる。
    src=object
    gitq diff --cached --raw -z --no-abbrev --diff-filter=ACMRT > "$flist" || enum_err="git diff --cached (--staged)"
    [ -z "$enum_err" ] && second_route diff --cached --name-only -z --diff-filter=ACMRT ;;
  --records-from)
    # pre-push hook 用: mode/oid 付きレコードを受け、push される blob を読む
    src=object
    cat "${2:-/dev/null}" > "$flist" 2>/dev/null || enum_err="レコード file を読めない (--records-from ${2:-/dev/null})" ;;
  --files-from)
    # 旧 hook 互換: path 一覧(NUL 区切りでも改行区切りでも読む)。中身は作業ツリーから。
    fmt=names
    cat "${2:-/dev/null}" > "$flist" 2>/dev/null || enum_err="path 一覧を読めない (--files-from ${2:-/dev/null})" ;;
  --auto)
    # staged が空なのは正常(そのまま tracked 全体へ落ちる)。空でも status が非 0 なら故障。
    src=object
    gitq diff --cached --raw -z --no-abbrev --diff-filter=ACMRT > "$flist" || enum_err="git diff --cached (--auto)"
    if [ -z "$enum_err" ] && [ ! -s "$flist" ]; then
      src=worktree
      gitq ls-files -s -z > "$flist" || enum_err="git ls-files -s (--auto)"
      [ -z "$enum_err" ] && second_route ls-files -z
    else
      [ -z "$enum_err" ] && second_route diff --cached --name-only -z --diff-filter=ACMRT
    fi ;;
  *)
    fmt=names
    printf '%s\0' "$@" > "$flist" ;;   # 明示ファイル群(改行区切りだと path 中の改行で割れる)
esac

# 列挙の失敗を「走査対象なし」と読ませない ── 計器が動かなかった走行は pass でも 0 件でもない。
if [ -n "$enum_err" ]; then
  echo "GATE: error (走査対象の列挙に失敗 ── $enum_err)"
  echo "  空の列挙を「対象なし」と読むと検査せずに pass になる。repo 外での実行か git の故障を疑う"
  exit 2
fi

# 試験用の継ぎ目: 第二経路の値を差し替える。合わない値は error にしかならないので緩める向きには使えない。
[ -n "${LEAK_SCAN_EXPECT_N:-}" ] && expect_n="$LEAK_SCAN_EXPECT_N"

if [ ! -s "$flist" ]; then
  if [ -n "$expect_n" ] && [ "$expect_n" != 0 ]; then
    echo "[SCAN-SET] 列挙 0 件 / 第二経路 $expect_n 件 ── 照合 NG"
    echo "GATE: error (走査集合の照合が合わない ── 列挙 0 件に対し第二経路が $expect_n 件。列挙側の故障で、hit 0 件は clean の意味ではない)"
    exit 2
  fi
  echo "[SCAN-SET] 列挙 0 件 / 本文走査 0 ── 走査対象なし"
  echo "GATE: pass (走査対象ファイルなし)"; exit 0
fi

deny="$here/.leak-denylist"

# repo スコープの宣言の在り処。gitignore される2種(denylist・denyexempt)は git common dir を
# 正とする。2026-07-30 実測: linked worktree では作業ツリー根の宣言が存在しないので DENY 検出器が
# 黙って狭まり(語 2 件 → 1 件)、語入りの blob が pass で着地した。common dir は通常の worktree でも
# --separate-git-dir でも両 worktree から同一の値を返した唯一のアンカーで、作業ツリーの外なので
# tracked になり得ない。`dirname(--git-common-dir)` と `git worktree list` の先頭 entry はどちらも
# separate-git-dir で本体 worktree を指さなかったので採らない。
# .leak-allowhome は移さない ── あれは「この repo は他機のホームを書く」という公開可能な宣言で
# 意図的に tracked、つまり linked worktree にも checkout で付いてくる(実測)。
gitcommon="$(git rev-parse --git-common-dir 2>/dev/null)"
[ -n "$gitcommon" ] && gitcommon="$(cd "$gitcommon" 2>/dev/null && pwd)"
gitdir="$(git rev-parse --git-dir 2>/dev/null)"
[ -n "$gitdir" ] && gitdir="$(cd "$gitdir" 2>/dev/null && pwd)"
linked_wt=0
[ -n "$gitdir" ] && [ -n "$gitcommon" ] && [ "$gitdir" != "$gitcommon" ] && linked_wt=1

deny_common=""
[ -n "$gitcommon" ] && [ -f "$gitcommon/leak-denylist" ] && deny_common="$gitcommon/leak-denylist"
exempt_common=""
[ -n "$gitcommon" ] && [ -f "$gitcommon/leak-denyexempt" ] && exempt_common="$gitcommon/leak-denyexempt"

# 旧位置 <repo root>/.leak-* も読み続ける(移行)。追跡されていたら error で止める
# (denylist は語そのものが PII の平文列挙なので、tracked = 漏洩そのもの)。
deny_repo=""
top="$(git rev-parse --show-toplevel 2>/dev/null)"
if [ -n "$top" ] && [ -f "$top/.leak-denylist" ]; then
  deny_repo="$top/.leak-denylist"
  if git -C "$top" ls-files --error-unmatch ".leak-denylist" >/dev/null 2>&1; then
    echo "GATE: error (repo denylist が tracked ── .leak-denylist は語そのものが PII)"
    echo "  git rm --cached .leak-denylist && echo .leak-denylist >> .gitignore"
    exit 2
  fi
fi

# repo スコープの denyexempt ── <repo root>/.leak-denyexempt。global の語をこの repo だけ外す。
# denylist と同じく語そのものが PII なので、追跡されていたら error で止める。
deny_exempt=""
if [ -n "$top" ] && [ -f "$top/.leak-denyexempt" ]; then
  deny_exempt="$top/.leak-denyexempt"
  if git -C "$top" ls-files --error-unmatch ".leak-denyexempt" >/dev/null 2>&1; then
    echo "GATE: error (denyexempt が tracked ── .leak-denyexempt は語そのものが PII)"
    echo "  git rm --cached .leak-denyexempt && echo .leak-denyexempt >> .gitignore"
    exit 2
  fi
fi

# repo スコープの allowhome ── <repo root>/.leak-allowhome。denylist と違い追跡してよい
# (語そのものは PII ではなく、むしろ「この repo は他機のホームを書く」という公開可能な宣言)。
allow_repo=""
if [ -n "$top" ] && [ -f "$top/.leak-allowhome" ]; then
  allow_repo="$top/.leak-allowhome"
fi

# repo スコープの dataok ── <repo root>/.leak-dataok。csv/tsv の DATAFILE warn を
# 「この中身は人が確認済み」と blob oid 固定で宣言する。path と oid だけの列挙で PII を
# 含まないので追跡してよい(allowhome と同じ公開可能な宣言)。
dataok_repo=""
if [ -n "$top" ] && [ -f "$top/.leak-dataok" ]; then
  dataok_repo="$top/.leak-dataok"
fi

# python は python3 優先・無ければ python(Windows は python3 が無いことがある)
PY="$(command -v python3 || command -v python)"
[ -z "$PY" ] && { echo "GATE: error (python3/python 不在 ── leak_scan を動かせない)"; exit 2; }

LEAK_SCAN_SELF="$here/leak_scan.sh" \
"$PY" - "$deny" "$flist" "$deny_repo" "$fmt" "$src" "$allow_repo" "$deny_exempt" \
  "$deny_common" "$exempt_common" "$linked_wt" "$dataok_repo" "$expect_n" <<'PY'
import re, sys, os, subprocess, unicodedata, zipfile, io

# path は disk 上の実バイトを surrogateescape で保持するので、印字が UnicodeEncodeError で
# 落ちうる。gate が traceback で死ぬより escape して出しきるほうが良い。
try:
    sys.stdout.reconfigure(errors='backslashreplace')
except Exception:
    pass

deny_path = sys.argv[1]
deny_repo_path = sys.argv[3] if len(sys.argv) > 3 else ''
fmt = sys.argv[4] if len(sys.argv) > 4 else 'names'
src_pref = sys.argv[5] if len(sys.argv) > 5 else 'worktree'
allow_repo_path = sys.argv[6] if len(sys.argv) > 6 else ''
deny_exempt_path = sys.argv[7] if len(sys.argv) > 7 else ''
# git common dir 側(全 worktree 共有・正)。旧位置と両方読む ── 移行中の repo を落とさない。
deny_common_path = sys.argv[8] if len(sys.argv) > 8 else ''
exempt_common_path = sys.argv[9] if len(sys.argv) > 9 else ''
linked_worktree = (sys.argv[10] if len(sys.argv) > 10 else '0') == '1'
dataok_path = sys.argv[11] if len(sys.argv) > 11 else ''
# 列挙の第二経路が数えた件数(--tracked/--staged/--auto のみ。無ければ '' = 照合しない)。
expect_n = sys.argv[12] if len(sys.argv) > 12 else ''

# --- 走査対象レコードの読み取り ---
# 1レコード = (path, mode, blob oid)。NUL 区切りで受ける(改行/タブを含む path で割れないため)。
# NUL が1つも無いファイルは旧来の改行区切りとみなす(--files-from の後方互換)。
LSFILES = re.compile(rb'^([0-7]{6}) ([0-9a-f]{40,}) [0-3]\t(.*)$', re.S)   # ls-files -s
LSTREE = re.compile(rb'^([0-7]{6}) (?:blob|tree|commit) ([0-9a-f]{40,})\t(.*)$', re.S)
ALLZERO = re.compile(rb'^0+$')

def parse_records(raw, fmt):
    fields = raw.split(b'\0') if b'\0' in raw else raw.split(b'\n')
    recs, i = [], 0
    while i < len(fields):
        fl = fields[i]
        i += 1
        if fmt == 'names':
            fl = fl.rstrip(b'\r')
        if not fl.strip():
            continue
        if fmt == 'names':
            recs.append((fl, None, None))
            continue
        if fl.startswith(b':'):
            # diff --raw -z: ':<srcmode> <dstmode> <srcoid> <dstoid> <status>' の後に path が別 field
            # (rename/copy は src と dst の2つ続く ── 走査したいのは dst 側)
            p = fl[1:].split(b' ')
            if len(p) < 5:
                continue
            npath = 2 if p[4][:1] in (b'R', b'C') else 1
            paths = fields[i:i + npath]
            i += npath
            if paths and paths[-1]:
                recs.append((paths[-1], p[1], p[3]))
            continue
        m = LSFILES.match(fl) or LSTREE.match(fl)
        if m:
            recs.append((m.group(3), m.group(1), m.group(2)))
        else:
            recs.append((fl, None, None))   # 想定外の形は path として扱う(黙って落とさない)
        continue
    return recs

records, _seen = [], set()
for _p, _m, _o in parse_records(open(sys.argv[2], 'rb').read(), fmt):
    # os.fsdecode = disk 上の実バイトを保つ復号(不正 UTF-8 も surrogateescape で往復する)。
    # ここを普通の decode にすると、その path で open できず対象が黙って落ちる。
    f = os.fsdecode(_p)
    oid = None if (_o is None or ALLZERO.match(_o)) else _o.decode('ascii')
    fmode = _m.decode('ascii') if _m else ''
    # object を読む時は同じ path の別 blob(複数 ref の push)を別物として扱う
    key = (f, oid) if src_pref == 'object' else f
    if key in _seen:
        continue
    _seen.add(key)
    records.append((f, fmode, oid))

# 走査集合の自己照合。shell 側が別の出力形式(-s 無し / --name-only)で数えた件数と、構造レコードを
# parse して重複を除いた件数を突き合わせる。以前は SKILL.md が「`git ls-files -z | tr -cd '\\0' | wc -c`
# と 列挙 N を自分で照合せよ」と人に求めていた ── 毎回やる照合は計器の側が持つ。
# --staged の rename は --raw でも --name-only でも 1 record なので両経路は一致する。
# 重複除去は object 読みでは (path, oid) の組、作業ツリー読みでは path で行い、どちらも
# ls-files / diff --cached の出力に同じ組は現れないので、除去で件数が動くのは parse の故障だけ。
if expect_n != '':
    try:
        _expect = int(expect_n)
    except ValueError:
        _expect = None
    if _expect is not None and _expect != len(records):
        print(f'[SCAN-SET] 列挙 {len(records)} 件 / 第二経路 {_expect} 件 ── 照合 NG')
        print(f'GATE: error (走査集合の照合が合わない ── 列挙 {len(records)} 件に対し第二経路が {_expect} 件。'
              '列挙側の故障で、hit 0 件は clean の意味ではない)')
        sys.exit(2)

# binary 判定は先頭 SNIFF_N バイトだけで足りる。全体を読んでから捨てると、追跡下の
# 大きな binary(png/mp4/so 等)を毎回まるごと RAM に載せることになる。
SNIFF_N = 2048
CHUNK = 65536
BINARY = object()   # 「先頭に NUL ── binary としてスキップ」を表す番兵(None = 読めなかった とは別物)

def utf16_encoding(head):
    """先頭が UTF-16 に見えれば encoding 名、でなければ None。
    BOM があればそれ。無ければ NUL の並び方で読む: UTF-16 の本文は ASCII 1 文字ごとに NUL を
    片側の parity(LE なら奇数位置・BE なら偶数位置)に置き、もう片側にはほぼ置かない(U+3000 の
    全角空白のような U+xx00 だけが逆側に落ちる)。binary は NUL を両側にばら撒く。
    2026-09-19 まで UTF-16 の本文は NUL 混じりとして binary skip に落ちるか、utf-8 として
    読まれて 1 文字おきに U+FFFD が挟まり、どの検出器にも当たらなかった(GAP cell で数えていた穴)。"""
    h = head[:SNIFF_N]
    if h.startswith(b'\xff\xfe'):
        return 'utf-16-le'
    if h.startswith(b'\xfe\xff'):
        return 'utf-16-be'
    if len(h) < 4 or b'\x00' not in h:
        return None
    odd, even = h[1::2].count(0), h[0::2].count(0)
    if odd >= 4 and odd >= 8 * even:
        return 'utf-16-le'
    if even >= 4 and even >= 8 * odd:
        return 'utf-16-be'
    return None

def is_binary_head(head):
    return b'\x00' in head[:SNIFF_N] and utf16_encoding(head) is None

def decode_text(data):
    """本文の復号。UTF-8 が既定、UTF-16 に見える本文はそちらで読む(strict ── 壊れていれば
    UTF-8 側へ落とす。当て推量の encoding で読んだ文字列は検出器の指し先を壊す)。"""
    enc = utf16_encoding(data[:SNIFF_N])
    if enc:
        body = data[2:] if data[:2] in (b'\xff\xfe', b'\xfe\xff') else data
        try:
            return body.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode('utf-8', errors='replace')

# --- blob 読み出し ── git cat-file --batch を1本だけ立てる ---
# 入力は oid のみ。16進なので改行も NUL も含みえず、path で protocol が壊れない。
class Blobs:
    def __init__(self):
        self.p, self.dead = None, False

    def _proc(self):
        if self.p is None and not self.dead:
            try:
                self.p = subprocess.Popen(
                    ['git', 'cat-file', '--batch'],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except Exception:
                self.dead = True
        return self.p

    def _kill(self):
        # pipe の同期を失った reader は捨てる。読み進めた位置が分からないまま続けると、
        # 以降の全ファイルが別の object の中身とすり替わって黙って誤判定になる。
        self.dead = True
        p, self.p = self.p, None
        if p is not None:
            try:
                p.stdin.close()
                p.stdout.close()
                p.wait(timeout=5)
            except Exception:
                pass

    def read(self, oid, sniff=False):
        """blob の中身を返す。sniff=True なら先頭に NUL がある時点で BINARY を返す
        (payload は同期のため最後まで読み捨てる)。blob でない object は None。"""
        p = self._proc()
        if p is None:
            return None
        try:
            p.stdin.write((oid + '\n').encode('ascii'))
            p.stdin.flush()
            hdr = p.stdout.readline().split()
            if len(hdr) == 2 and hdr[1] in (b'missing', b'ambiguous'):
                return None      # 本文が続かない形 ── pipe は同期したまま
            if len(hdr) < 3 or not hdr[2].isdigit():
                self._kill()     # 何バイト読み飛ばせばよいか分からない = 当て推量は禁物
                return None
            n = int(hdr[2])
            # blob 以外(commit/tag)でも git は既に <size> バイト + LF を書いている。
            # 読み捨てずに抜けると pipe がずれ、次の read が中身を header として解釈する。
            drop = hdr[1] != b'blob'
            got, out, binary = 0, [], False
            while got < n:
                chunk = p.stdout.read(min(CHUNK, n - got))
                if not chunk:
                    self._kill()
                    return None
                got += len(chunk)
                if drop or binary:
                    continue     # 同期のために読むだけ ── 保持しない
                out.append(chunk)
                if sniff and len(out) == 1 and is_binary_head(chunk):
                    binary, out = True, []
            p.stdout.read(1)     # 末尾 LF
            if drop:
                return None
            return BINARY if binary else b''.join(out)
        except Exception:
            self._kill()
            return None

    def close(self):
        if self.p is not None:
            try:
                self.p.stdin.close()
                self.p.wait(timeout=5)
            except Exception:
                pass

blobs = Blobs()

def read_worktree(f, sniff=False):
    try:
        with open(f, 'rb') as fh:
            head = fh.read(SNIFF_N)
            if sniff and is_binary_head(head):
                return BINARY, None      # 本文は読まない(大きな binary を RAM に載せない)
            if len(head) < SNIFF_N:
                return head, None
            return head + fh.read(), None
    except FileNotFoundError:      # broken symlink もここ
        return None, 'disk に無い'
    except IsADirectoryError:
        return None, 'ディレクトリ'
    except Exception:
        return None, '読取不能'

def get_content(f, oid, prefer, sniff=False):
    """(bytes|BINARY, 出所, 注記) を返す。読めなければ (None, None, 理由)。どの経路も必ず理由を返す。"""
    if prefer == 'object' and oid:
        data = blobs.read(oid, sniff)
        if data is not None:
            return data, 'object', None
        data, why = read_worktree(f, sniff)
        if data is not None:
            return data, 'worktree', 'object-fallback'
        return None, None, f'blob 読取不能 / {why}'
    data, why = read_worktree(f, sniff)
    if data is not None:
        return data, 'worktree', None
    if oid:
        blob = blobs.read(oid, sniff)
        if blob is not None:
            return blob, 'object', f'worktree-fallback:{why}'
    return None, None, why

# denylist(ローカル・個人固有語)。global(skill 直下)と repo(<repo root>/.leak-denylist)を合成する。
# 語の形: 既定は平文部分一致 / `re:<正規表現>` はその repo 固有の形(申込番号 13桁 等)を張るための pattern。
# 各項は (scope, 表示用の長さ, 判定関数) ── 生の語は出力に出さない。
#
# 照合は正規化して畳んだ側で行う。宣言ファイルの綴りは触らない ── 直すのは比較であって
# owner が書いた語ではない。理由は2つとも実測(2026-07-30):
#   NFC で宣言した日本語名が NFD の本文に当たらない。macOS の filesystem は NFD を返し、
#   他ツール由来のテキストは NFC で来るので、同じ名前が両方の形で repo に入る。
#   `Tanaka` と宣言して `tanaka` が通る。部分一致なので case を畳んでも網の形は変わらない。
# `re:` の pattern には IGNORECASE を足さない ── 書いた人の pattern の意味を黙って変える方が
# 危ない。case を畳みたい pattern は書き手が `(?i)` を付ける(SKILL.md に明記)。
def _deny_norm(s):
    return unicodedata.normalize('NFC', s)

def _deny_fold(s):
    return _deny_norm(s).casefold()

deny_terms = []
bad_patterns = []

# denyexempt(repo スコープ)── global の語をこの repo だけ外す。語そのものは出力に出さない。
# 逐語の1語ずつだけを受ける: `re:` を許すと広い pattern 一発で検出器が丸ごと死ぬ。
exempt_terms = {}
bad_exempt = []
for _ep in (exempt_common_path, deny_exempt_path):
  if _ep and os.path.exists(_ep):
    for ln in open(_ep, encoding='utf-8', errors='ignore'):
        t = ln.strip()
        if not t or t.startswith('#'):
            continue
        if t.startswith('re:'):
            bad_exempt.append('re: 行は受けない(外すのは逐語の1語ずつ)')
            continue
        # denylist 側の語と突き合わせるので、同じ正規形に寄せる。片方が NFC・片方が NFD だと
        # 宣言した例外が黙って効かず、その repo では正当な語で gate が落ち続ける。
        # 検出と同じ段で畳む。norm だけで持つと、大小だけ違う宣言が membership を外し、
        # 宣言した例外が黙って効かないまま検出器は case を畳んで撃ち続ける ── denyexempt が
        # 解くはずの「commit が構造的に不可能」をそのまま作る(2026-07-30 に実測)。
        exempt_terms[_deny_fold(t)] = 0

def load_denylist(path, scope):
    if not path or not os.path.exists(path):
        return
    for ln in open(path, encoding='utf-8', errors='ignore'):
        t = ln.strip()
        if not t or t.startswith('#'):
            continue
        # 外せるのは global の語だけ。repo 側 denylist はこの repo のために足した語なので、
        # 同じ repo が自分で無効化するのは宣言として意味を成さない。
        if scope == 'global' and _deny_fold(t) in exempt_terms:
            exempt_terms[_deny_fold(t)] += 1
            continue
        if t.startswith('re:'):
            pat = _deny_norm(t[3:].strip())
            if not pat:
                continue
            try:
                rx = re.compile(pat)
            except re.error as e:
                # 壊れた pattern を黙って no-op にしない ── 張ったつもりの網が無いのが最悪
                bad_patterns.append(f'{scope}: re: 行がコンパイルできない ({e})')
                continue
            # pattern は畳まない側の行に当てる(書き手の pattern の意味を変えないため)
            deny_terms.append((scope, len(pat), False, rx.search))
        else:
            needle = _deny_fold(t)
            deny_terms.append((scope, len(t), True, lambda folded, n=needle: n in folded))

load_denylist(deny_path, 'global')
load_denylist(deny_common_path, 'repo')
load_denylist(deny_repo_path, 'repo')

# 1行につき畳んだ形は1回だけ作る(語ごとに作り直さない)。逐語の語は畳んだ側に、
# `re:` の pattern は生の行に当てる。
def deny_hits(line):
    folded = None
    for scope, tlen, needs_fold, hit in deny_terms:
        if needs_fold:
            if folded is None:
                folded = _deny_fold(line)
            if hit(folded):
                yield scope, tlen
        elif hit(line):
            yield scope, tlen

if bad_patterns:
    print('GATE: error (denylist の pattern が不正 ── 張ったつもりの網が無効になる)')
    for b in bad_patterns:
        print('  ' + b)
    sys.exit(2)

if bad_exempt:
    print('GATE: error (.leak-denyexempt の項目が不正 ── 検出器を無効化しかねない)')
    for b in bad_exempt:
        print('  ' + b)
    sys.exit(2)

# --- allowhome(repo スコープ) ------------------------------------------------
# 「ホーム根 + 名前1つ」だけを受ける。根だけ(/home)や配下(/home/agent/.ssh)は形が違う
# ので弾かれる ── 根だけを許すと検出器が丸ごと死に、配下を許すと同じ名前の別の行が
# 素通りする。HOME の match は根+名前ちょうどで止まるので、比較は等値でよい。
ALLOW_HOME_SHAPE = re.compile(r'^(?:/Users/|/home/|[A-Za-z]:\\Users\\)[A-Za-z0-9._-]{2,}$')


def load_allowhome(path):
    """Return ({home: 0}, [(entry, why), ...]) from <repo root>/.leak-allowhome."""
    homes, bad = {}, []
    if not path or not os.path.exists(path):
        return homes, bad
    own = os.path.expanduser('~').rstrip('/\\')
    with open(path, encoding='utf-8', errors='replace') as fh:
        for raw in fh:
            entry = raw.split('#', 1)[0].strip().rstrip('/\\')
            if not entry:
                continue
            if not ALLOW_HOME_SHAPE.match(entry):
                bad.append((entry, 'ホーム根 + 名前1つ の形でない'))
            elif entry.lower() == own.lower():
                # 自分の家だけは許可できない。これを許すと、この機械の本物のホームパスが
                # 宣言ひとつで全部素通りする ── allowhome の存在意義がそこで消える。
                bad.append((entry, '走査しているこの機械自身のホーム'))
            else:
                homes[entry] = 0
    return homes, bad


allow_homes, bad_allow = load_allowhome(allow_repo_path)
if bad_allow:
    print('GATE: error (.leak-allowhome の項目が不正 ── 検出器を無効化しかねない)')
    for entry, why in bad_allow:
        print(f'  {entry}  ── {why}')
    sys.exit(2)

EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
# 除外は domain の suffix 一致と RFC 2606 の予約 TLD、それに noreply の local part / domain label。
# 2026-09-19 まで `any(ok in e for ok in EMAIL_OK)` の部分一致で、`example.com` を「含むだけ」の
# 実 domain(`example.<会社>.jp` の形)が除外側に落ちていた(GAP cell で数えていた穴)。
# noreply は local part の先頭か区切り済みの token で見る ── 部分一致だと `xnoreplyx@` まで除外する。
# 予約 TLD の集合は hooks/pre-commit の identity 判定と同じ(.invalid .test .example .localhost)。
EMAIL_OK = ('users.noreply.github.com', 'example.com', 'example.org', 'example.net')
EMAIL_OK_TLD = ('invalid', 'test', 'example', 'localhost')

def _email_excluded(e):
    local, _, dom = e.rpartition('@')
    local, dom = local.lower(), dom.lower().rstrip('.')
    if any(dom == d or dom.endswith('.' + d) for d in EMAIL_OK):
        return True
    if dom.rsplit('.', 1)[-1] in EMAIL_OK_TLD:
        return True
    if local.startswith(('noreply', 'no-reply', 'no_reply')):
        return True
    return 'noreply' in re.split(r'[._+-]', local) or 'noreply' in dom.split('.')
# SSH remote URL shape (git@host:path) is not a mail address. Classified per match, not by
# adding the host to EMAIL_OK: a host allowlist goes silently narrow by every host nobody
# thought of, and it would also excuse a genuine address at an excluded host (same move as
# HOMEPATH's post-match path-shape classifier, not a lookbehind or a name list). Both
# conditions are required: the local part must be exactly 'git' AND the character right
# after the matched domain must be ':' -- 'git@example.org' with no colon and
# 'someone@host:' with a non-git local part must both still fire.
# scheme 形(`ssh://git@host/path`・`ssh://git@host:22/path`)も同じ shape: local part が `git` で、
# match の直前が `://`、直後が `/` か `:`。userinfo 一般(`https://<誰か>@host/`)は除外しない ──
# local part が `git` でない URL の userinfo は資格情報の形であり、撃つ側に残す(2026-09-19 まで
# scheme 形は GAP cell で数えていた誤検出)。
def _email_is_ssh_remote(line, m):
    local = m.group(0).split('@', 1)[0]
    if local != 'git':
        return False
    nxt = line[m.end()] if m.end() < len(line) else ''
    if nxt == ':':
        return True
    return nxt == '/' and line[:m.start()].endswith('://')
# HOMEPATH rootedness: match unanchored, then classify the path SHAPE (post-match,
# pre-report). Lead: santhreal/keyhog encodes path-ness as a prefix-class /
# post-match classifier rather than a single-character lookbehind, because a
# one-char lookbehind cannot separate -I/home/<n> (must fire) from
# $case_dir/home/config (must stay clean) -- both have a word char immediately
# before the slash (I vs r). Two earlier rounds proved that conflict.
# Polarity is inverted from keyhog (they reject path-shaped secrets; we fire on
# rooted homes), but the move is the same: stop inspecting the single character
# before the match and classify the whole left shape instead.
#
# Classes the classifier knows:
#   FIRE  - line start; introducer (ws/quote/=/:/(/[/{/</>/|/&/,/;); flag glued
#           (-I/home, -isystem/home, gcc "-I/home") at a token boundary that is
#           NOT a diff marker position; +|- glued to the root unless it is the
#           tail of a word (foo-/home), so indented and quoted diffs fire;
#           redirects < /home and > /home; Windows drive at a token boundary,
#           including the \\?\ and \\.\ extended-length prefixes (strict
#           absolute, keyhog is_windows_absolute spirit).
#   CLEAN - mid-path word (foo/home, case_dir/home); ./ ../ ~ $ % \ ) ] };
#           glob * / **; bare-word commands (cd/home -- same shape as foo/home;
#           the bare-word/command conflict is proven, not a knob); '-word' whose
#           dash sits in diff marker position (foo/home/bar with a diff '-' in
#           front, at any indent or quote depth).
# One definition of "marker position" (_home_marker_position) serves both the
# bare-marker branch and the flag-glue branch, so a diff '-' and its '+' twin
# can never classify differently: the asymmetry is structural, not a rule to
# restate per context.
# Unknown punctuation fails closed (FIRE). A leak gate takes the loud false
# positive over the silent false negative: the '>' class fires on both the doc
# placeholder tail (<world> glued to /home/<n>) and a real path inside markup
# (<li>/home/<n>), because nothing local separates them. The FP side is counted
# in SKILL.md 誤爆.
# 名前の切り出しは、path の境界になり得る文字では必ず止める。止めないと名前がその1文字を
# 飲み、`_home_name_ok` の charset から外れて行ごと clean と読まれる ── 最悪の形は
# `/etc/passwd` の行そのもの(`<名>:x:1000:1000::/home/<名>:/bin/bash` の captured name が
# `<名>:` になる)。閉じ tag(`<code>/home/<名></code>`)と読点(`/home/<名>, then`)も同じ。
# これは path shape の話ではなく capture の話なので、mid-path の `foo/home/bar` を撃つ側へ
# 倒す必要は無い ── 根付きかどうかは `_home_is_rooted` が別に決めており、ここを直しても
# あちらの判定は動かない。停止集合は introducer(= path を導き得る文字)と閉じ括弧と、
# JSON エスケープ区切りの `\` の合併: 境界として読む文字が名前の中に立てるのは矛盾している。
# placeholder は今までどおり落ちる(`/home/<名>` は `<` で止まって捕獲が空になり、空の名前は
# `_home_name_ok` が撃たない)。JSON の `\/Users\/<名>\/` は `/Users/` の literal を持たない
# ので、区切りそのものを `\/` としても受け、名前は次の `\` で止める。
_HOME_NAME_STOP = ''.join(sorted(set(' \t\n\r"\'`=;|&<>,([{:' + '/)]}\\')))
_HOME_NAME_CLASS = '[^' + re.escape(_HOME_NAME_STOP) + ']+'
HOME = re.compile(
    r'(?:/Users/|\\/Users\\/)(' + _HOME_NAME_CLASS + r')'
    r'|(?:/home/|\\/home\\/)(' + _HOME_NAME_CLASS + r')'
    r'|([A-Za-z]):\\Users\\([^\\\s"\'`]+)')
HOME_OK = {'victim', 'you', 'user', 'username', 'USERNAME', 'me', 'name', 'someone', 'alice', 'bob'}
# Path introducers: the slash after these is a path root. ')' '}' ']' stay out --
# they continue a path / close an expansion ($(pwd)/home stays clean). '<' and
# '>' are both in, so cat </home/n and echo >/home/n fire.
_HOME_INTRODUCER = set(' \t\n\r"\'`=;|&<>,([{:')

def _home_marker_position(line, i):
    """True when line[i] sits exactly where a diff marker sits.

    Only indent, or a quote / '>' quote that is itself in marker position, may
    stand behind it -- a quote anywhere mid-line is an ordinary token boundary,
    not a diff context. This is the single definition of the position, so a '-'
    and a '+' in the same spot are always classified alike.
    """
    while True:
        k = i - 1
        while k >= 0 and line[k] in ' \t':
            k -= 1
        if k < 0:
            return True
        if line[k] not in '>"\'`':
            return False
        i = k

def _home_flag_glued(line, start):
    """Option flag glued to the path: -I/home, -isystem/home, CFLAGS+=-I/home.

    The leading '-' must sit at a token boundary that is not a diff marker
    position, so word-I/home stays mid-path (honest residual of
    flag-not-at-token-start; not recoverable without the refuted token rule's
    false positives). A '-' in marker position is a diff marker, not a flag:
    '-' in front of foo/home/bar is a diff-removed relative path and is
    indistinguishable from '-I/home/<n>' locally, so it classifies exactly like
    the '+' twin of the same line at every indent and quote depth. A quote that
    is not itself in marker position is an ordinary token boundary, so
    gcc "-I/home/<n>" and CC="-I/home/<n>" stay flags and fire.
    """
    j = start - 1
    if j < 0 or not (line[j].isalnum() or line[j] in '._'):
        return False
    k = j
    while k >= 0 and (line[k].isalnum() or line[k] in '._'):
        k -= 1
    if k < 0 or line[k] != '-':
        return False
    flag_start = k - 1 if k >= 1 and line[k - 1] == '-' else k
    if _home_marker_position(line, flag_start):
        return False
    prev = line[flag_start - 1]
    if prev == '+':
        return not _home_marker_position(line, flag_start - 1)
    return prev in _HOME_INTRODUCER

def _home_is_rooted(line, start, kind):
    """Post-match path-shape classifier. kind: 'posix' | 'windows'."""
    if kind == 'windows':
        # Strict absolute: drive letter itself must be at a token boundary.
        # Prevents reading the last letter of a word as a drive (unanchored gap).
        if start == 0:
            return True
        prev = line[start - 1]
        if prev == '\\':
            # Extended-length / device namespace prefix (\\?\C:\, \\.\C:\): only
            # separators and the namespace selector may stand between the token
            # boundary and the drive letter, so the drive is still rooted.
            k = start - 1
            while k >= 0 and line[k] in '\\?.':
                k -= 1
            return k < 0 or line[k] in _HOME_INTRODUCER
        if prev.isalnum() or prev in '._$%~/':
            return False
        return True
    if start == 0:
        return True
    j = start - 1
    ch = line[j]
    if _home_flag_glued(line, start):
        return True
    if ch in '+-*':
        if ch == '*':
            return False  # glob */ **
        # A marker glued straight to the root is a prefix (diff marker, bullet,
        # flag, redirect target), and the path behind it is still rooted. Only a
        # word character IMMEDIATELY behind makes it the tail of a component:
        # foo-/home is mid-token, foo -/home is a free-standing marker.
        if j == 0:
            return True
        prev = line[j - 1]
        return not (prev.isalnum() or prev in '._')
    # Mid-path / relative / expansion / env (includes bare ) ] } so $(pwd)/home
    # and ${TMPDIR}/home stay clean without treating closers as boundaries).
    if ch.isalnum() or ch in '._~$%\\)]}':
        return False
    return True  # introducer, or unknown punctuation failing closed

def _home_name_ok(name):
    # 名前の charset は Unicode の語構成文字(\w)+ `.` `-`。ASCII に限ると日本語名のホーム
    # (`/Users/<姓名>`)が行ごと clean と読まれた(2026-09-19 まで GAP cell で数えていた穴)。`$USER` `%USERNAME%`
    # `<名>` `…` はどれも \w に入らないので、placeholder の落ち方は変わらない。
    return bool(
        name
        and re.match(r'^[\w.-]{2,}$', name)
        and name not in HOME_OK
        and not name.startswith('.')
    )

def home_hits(line):
    """Yield (match, name) for each rooted absolute home path in line."""
    for m in HOME.finditer(line):
        if m.group(3) is not None:
            name = m.group(4)
            kind = 'windows'
        else:
            name = m.group(1) or m.group(2)
            kind = 'posix'
        if not _home_name_ok(name):
            continue
        if _home_is_rooted(line, m.start(), kind):
            # allowhome は rootedness の後で見る。前で見ると、そもそも fire しない
            # 出現まで抑制数に数えてしまい、stale 判定が効かなくなる。
            if m.group(0) in allow_homes:
                allow_homes[m.group(0)] += 1
                continue
            yield m, name
# 明らかに秘密でない placeholder 値(example/dummy/POC 等)は SECRET から除外し FP を抑える。
# 2026-08-05 追加(key 側の widening で実際に当たった tracked 行と、held-out corpus の
# 誤検出2件から。どちらも「key 名が引っ掛かった test fixture」で、正しく死ぬべき場所は
# key の pattern ではなく placeholder 側だった):
#   `replaced?[-_]` = `REPLACED_BY_INSTALLER` `replace-me` ── `changeme` と同じ class。
#   `\$\{` `\{<語>:` = `${VAR}` `{env:VAR}` の補間参照。literal ではなく参照なので secret ではない。
#   同じ字の連続 = `aaaaaaaa` `00000000`。既存の `xxxx` は `x` だけを見ていたので、
#     文字を固定しない形へ一般化する。ただし「値全体が1文字の繰り返し」に限る:
#     区切りから始まり区切りで終わることを要求する。最初の実装は値の内部の連なりも
#     見ていて、`github_pat_11AAAAAAA0123...` の `AAAAAAA` を placeholder と誤読し、
#     ab_detectors の fine-grained PAT cell を pass にしてしまった(実測して直した)。
#     vendor prefix 付きの本物の token は内部に何連があっても撃たねばならない。
#   `fake` `bogus` `not a real` `no such` = 値が「本物ではない」と語で自称している形。
#     `test` は入れない ── 本物の資格情報が test アカウントに実在するため(`sk_test_` は撃つ)。
#   末尾の `...` / `…` = 表示のために切り落とした値。2026-10-01 追加。`--tracked` が
#     docs/decisions/units/d-ah-20260805-002.md:4 で撃っていた値は `"Bearer eyJ..."` ──
#     leak gate の欠陥を記録するために、その欠陥が読み違えた shape を引用している行で、
#     `eyJ...` は省略記号そのものである。完全な資格情報は `...` で終わらない(JWT の `.`
#     は区切りで、末尾3点は「ここで切った」という人間向けの記法)。末尾に限る理由は
#     内部の点を許すと `abc...def` のような実在しうる値まで落ちるため ── 値の終端
#     (引用符・空白・行末)の直前だけを省略と認める。
# 注: 外側の group は非捕獲へ変えた。捕獲のままだと後から足す `\1` が外側を指してしまう。
PLACEHOLDER_VAL = re.compile(
    r'(?i)(?:example|dummy|placeholder|changeme|replaced?[-_]|redacted|sample|do-not-leak|POC'
    r'|fake|bogus|not[-_ ]?a?[-_ ]?real|no[-_ ]?such'
    r'|<[a-z_]|\{\{|\$\{|\{[a-z]+:|xxxx|your[-_]'
    r'|(?:\.\.\.|\u2026)(?=["\'\s]|$)'
    r'|(?:^|[\s"\'=:])([A-Za-z0-9])\1{5,}(?=["\'\s]|$))')
SUPPRESS = 'leak-ok'   # この文字列を含む行は全カテゴリで除外(既知 FP の明示的抑制)

# --- 代入の key 側(2026-08-05 に widen)---------------------------------------
# `\b` だけでは `db_password` `SECRET_KEY` が取れない ── `_` は word 文字なので `_` と
# 英字の間に `\b` が立たない。実測(6行の再現): JSON の credentials 相当4行と
# `db_password=...` が素通りし、6件中1件しか捕まらなかった。
# かといって前後に任意の英数字を許すと `tokenizer` `max_tokens` `subtoken` まで当たる。
# 採ったのは境界つきの widening ── affix と認めるのは区切りが `_` `.` `-` の時だけ:
#   当たる:     db_password / my_api_key / user-token / self.password / AUTH_TOKEN / SECRET_KEY
#   当たらない: tokenizer / tokens / max_tokens / subtoken / token_count / secret_santa
# suffix 側は prefix より危ない(`token_count` `password_hint` `tokens_used` は fleet の
# code と AI 論文の abstract に大量にある)。だから suffix は資格情報を表す語の閉じた集合
# だけに限る。prefix 側は任意の segment を許す ── `<なにか>_password` はどう名づけても
# password だが、`token_<なにか>` は token の属性であることのほうが多い、という非対称。
# 量化子は上限つき(segment 6 個・各 40 字)。上限の無い `(?:X+[_.-])*` は病的な行で
# backtrack が伸びる形で、gate は全 commit の経路上にあるので刻んでおく。
_KEY_TRIGGER = r'(?:api[_.-]?key|secret|token|password|passwd|authorization|bearer)'
# suffix の閉じた集合。widening の根拠は「vendor が doc に書いている実在の変数名で、
# trigger 語の後ろに来る語」だけ ── 一般に開かず、実例のある語だけを1つずつ足す。
#   access    AWS_SECRET_ACCESS_KEY / aws_secret_access_key(AWS CLI・SDK reference)
#   base      SECRET_KEY_BASE(Rails::Application#secret_key_base)
#   fallbacks SECRET_KEY_FALLBACKS(Django settings reference)
#   hash      MARIADB_ROOT_PASSWORD_HASH(mariadb image ── hash も秘匿対象)
# この検出器は「全 suffix segment が集合に入っていること」を要求する(右境界が
# 集合外の segment を許さない)。だから `access` `base` のような一般語を足しても
# `TOKEN_ACCESS_LOG` `API_KEY_BASE_URL` は `log` `url` で落ちたままになる。
# `_FILE` は入れない ── `POSTGRES_PASSWORD_FILE` 等は path であって秘密ではない
# (postgres/mysql/mariadb/mongo の image doc がいずれも明記)。
_KEY_SUFFIX = (r'(?:[_.-](?:key|secret|token|password|passwd|pass|pwd'
               r'|access|base|fallbacks|hash)){0,4}')
# camelCase の key(`clientSecret` `accessToken` `apiKey`)。JSON/JS/TS の設定はこの綴りで
# 書くので、snake だけ通すと JS 側の credentials が丸ごと落ちる。区切りが `_` ではなく
# 大文字なので、camel hump そのものを境界として認める。`Key` だけは単独で許すと
# `primaryKey` `sortKey` を巻き込むため、資格情報を表す語が直前に来る時に限る。
# 右境界は snake と共通なので `maxTokens` `accessTokenExpiry` はそこで落ちる。
# 先頭は小文字始まりに限る(`(?-i:` で大小を固定)── PascalCase `MySecret` は取らない。
# PascalCase は「trigger 語が最後の segment である時だけ」受ける。除外していた
# `accessTokenExpiry` の class は trigger の後ろに非資格情報語が続く形なので、右境界が
# それを落とす ── つまり大文字始まりを許してもあの class は戻ってこない。
#   当たる:     ClientSecret / AccessToken / AccessTokenSecret / MySecret
#   当たらない: AccessTokenExpiry / PasswordHash / TokenCount
_KEY_CAMEL = (
    r'(?-i:[a-z][a-z0-9]{0,38}(?:Secret|Token|Password|Passwd|Authorization|Bearer))'
    r'|(?-i:(?:[A-Z][a-z0-9]{1,20}){1,4}(?:Secret|Token|Password|Passwd|Authorization|Bearer))'
    r'|(?-i:[a-z0-9]{0,24}(?i:api|secret|private|access|auth|client|app)Key)'
)
_KEY = (
    r'(?<![A-Za-z0-9_.])'                 # 左境界。`-` は許す(`--token=` `access-token`)
    r'(?:[A-Za-z0-9]{1,40}[_.-]){0,6}'    # prefix segment(db_ / my_api_ / self.)
    r'(?:' + _KEY_TRIGGER + r'|' + _KEY_CAMEL + r')' + _KEY_SUFFIX +
    r'(?![A-Za-z0-9_.-])'                 # 右境界。`tokenizer` `token_count` はここで落ちる
)
# key と separator の間の閉じ引用符。JSON/TOML/quoted-YAML は `"key": value` と書くので、
# ここを許さないと credentials.json が丸ごと素通りする。backtick は入れない ──
# 散文の `` `token`: 説明 `` が当たるようになるだけで、backtick で括る記法は設定に無い。
_KEY_SEP = r'\s*["\']?\s*[:=]\s*'
# HTTP 認証ヘッダの資格情報。scheme 語のあとに空白で区切って credential が来る形は
# 代入ではないので、代入検出器の widening では届かない(値 charset が scheme 語の
# 6 文字で止まる)。別項として立てる。
_CRED = r'[A-Za-z0-9._~+/=-]'

SECRET = [
    # `\b` が要る: hyphen を許した瞬間 `risk-management-...` の `sk-` が当たる。
    ('sk- key', re.compile(r'\bsk-[A-Za-z0-9][A-Za-z0-9_-]{15,}')),
    ('gh token', re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}')),
    # fine-grained PAT は gh[pousr]_ の形ではない(`github_pat_`)ので別項が要る。
    ('gh fine-grained PAT', re.compile(r'\bgithub_pat_[A-Za-z0-9_]{20,}')),
    ('AWS key', re.compile(r'AKIA[0-9A-Z]{16}')),

    # --- vendor prefix(2026-08-05 追加)---------------------------------------
    # 方針: vendor が自分の doc で公開している prefix だけを固定し、長さは緩く取る。
    # 長さを固定した検出器は vendor が伸ばした日に黙って死ぬ ── Slack は
    # 「token 長はこれまで文書化してこなかった。255 文字まで想定せよ」と自分で書いている。
    # 下の各項は tracked 2051 file / 719k 行で FP 0 件を実測してから入れた。
    #
    # Slack: prefix のみ文書化。長さ・alphabet は非公開(上記の通り vendor が明言)。
    #   xoxa/xoxr/xoxo/xoxs は archive でしか読めない旧 token。xoxe. は rotation 系。
    ('Slack token', re.compile(r'\b(?:xoxe\.)?(?:xox[abeoprs]|xapp|xwfp)-[A-Za-z0-9-]{10,}')),
    # Stripe: prefix のみ文書化(sk_/pk_/rk_ の live/test、および sk_org_)。
    #   alphabet も長さも Stripe は書いていないので、tail は緩い形でしか張れない。
    ('Stripe key', re.compile(r'\b(?:sk|pk|rk)_(?:live|test|org)_[A-Za-z0-9]{16,}')),
    # Google API key: 出典が弱い項。Google は形式を規定しておらず、根拠は doc に載る
    #   example key 2 本(いずれも `AIza` 始まりの 39 字)だけ。規範ではないと承知で張る。
    ('Google API key', re.compile(r'\bAIza[A-Za-z0-9_-]{30,}')),
    # Twilio: Account SID / API Key SID。`^AC[0-9a-fA-F]{32}$` は Twilio 自身が
    #   API schema で公開している regex。auth token 側は形式が非公開なので張れない
    #   (schema 上も制約なしの string)── SID だけでは資格情報の片側しか見ていない。
    ('Twilio SID', re.compile(r'\b(?:AC|SK)[0-9a-fA-F]{32}\b')),
    # SendGrid: `SG.<api_key_id>.<secret>` の 3 segment だけが公開されている。
    #   各 segment の alphabet と長さは非公開(出回っている「69 文字」は裏が取れない)。
    ('SendGrid key', re.compile(r'\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}')),
    # npm: prefix `npm_` と Base62 は公開。全長は非公開(178 bit + CRC32 6 字からの
    #   逆算で 40 字になるが、それは算術であって文書ではない)ので下限だけ張る。
    ('npm token', re.compile(r'\bnpm_[A-Za-z0-9]{30,}')),
    # .npmrc の auth 行。`//<host>[/<path>]/:_authToken=<値>` が文書化された形で、
    #   `_auth`(base64 の user:pass)と `_password` も同じ scope 記法を取る。
    #   先頭が `_` なので上の代入 key(英数字始まり)では届かない。`__author__` を
    #   巻き込まないよう語の右境界を張る。
    ('npmrc auth 行', re.compile(
        r'(?i)(?<![A-Za-z0-9_])_(?:authtoken|auth|password)(?![A-Za-z0-9_])\s*=\s*\S{8,}')),
    # 接続文字列の userinfo。scheme は各 vendor の doc に載っている綴りだけ:
    #   postgresql/postgres(PostgreSQL が両方明記)・mysql/mysqlx(+srv は mysqlx のみ)
    #   redis/rediss・mongodb/mongodb+srv・amqp/amqps。
    #   userinfo の文法は RFC 3986 の `user[:password]@`。`${VAR}` 展開は PLACEHOLDER_VAL 側で落ちる。
    ('接続文字列の password', re.compile(
        r'(?i)\b(?:postgresql|postgres|mysqlx?|rediss?|mongodb|amqps?)(?:\+srv)?'
        r'://[^\s:@/]{0,64}:[^\s:@/]{1,128}@')),
    # .netrc の password 行。netrc の token は改行でも区切れるので、実ファイルでは
    #   `password <値>` が単独行で立つ。行頭から `password` で始まる行だけを取る ──
    #   前に何か置ける緩い形は散文の "shell without password prompt" 等に当たり、
    #   実測で tracked 4 行を撃った(だからその形は採らなかった)。
    ('netrc password 行', re.compile(r'(?i)^\s*password\s+\S{6,}\s*$')),
    # Set-Cookie の session token。cookie 名は問わず、値が 16 字以上の credential 形の時だけ。
    ('Set-Cookie session', re.compile(
        r'(?i)\bset-cookie\s*:\s*[A-Za-z0-9_.-]{1,40}=[A-Za-z0-9._~+/-]{16,}')),
    # command line の資格情報 flag。curl は `-u/--user <user:password>`、
    #   docker は `login ... -p/--password`。値が `$VAR` 参照で始まる形は除く(literal でない)。
    ('curl -u 資格情報', re.compile(
        r'(?i)\bcurl\b[^\n]{0,200}?\s-{1,2}(?:user|u)[=\s]+["\']?'
        r'[^\s:"\']{1,64}:[^\s"\'$][^\s"\']{2,127}')),
    ('docker login -p', re.compile(
        r'(?i)\bdocker\b[^\n]{0,120}?\blogin\b[^\n]{0,200}?\s-{1,2}(?:password|p)[=\s]+'
        r'["\']?[^\s"\'$]\S{2,}')),
    # PEM/armor の header。旧実装 `(?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----` は
    # PGP の分岐が構造的に死んでいた ── OpenPGP の armor header は語が2つ多い
    # (`BEGIN PGP PRIVATE KEY BLOCK`)ので、`PRIVATE KEY` の直後が dash にならない。
    # ここに header をそのまま書くと自分の検出器に当たるため dash は省いて記す。
    # label を列挙し直すのではなく RFC 7468 の label 文法(§3 の labelchar は大文字語を
    # 空白/hyphen で繋いだ形)で受ける: 列挙は「誰も思いつかなかった label の分だけ黙って
    # 狭くなる」形だった。これで規範の 2 label(PRIVATE KEY / ENCRYPTED PRIVATE KEY)に
    # 加え、RFC の外で実在する RSA / EC / DSA(OpenSSL) と OPENSSH(sshkey.c) と
    # PGP ... BLOCK(RFC 9580 §6.2.1)が同時に入る。CERTIFICATE と PUBLIC KEY は入らない。
    ('PEM 秘密鍵', re.compile(r'-----BEGIN (?:[A-Z0-9][A-Z0-9 .-]{0,40} )?PRIVATE KEY(?: BLOCK)?-----')),
    ('secret 代入', re.compile(r'(?i)' + _KEY + _KEY_SEP + r'["\'][^"\']{12,}["\']')),
    # 引用符なしの値(.env 形)。値側は空白と行内コメント記号で切る。PLACEHOLDER_VAL が
    # `<your-token>` `changeme` 等を落とすのは引用符つきと同じ経路。
    ('secret 代入(引用符なし)', re.compile(r'(?i)' + _KEY + _KEY_SEP + r'[A-Za-z0-9_+-]{12,}(?![A-Za-z0-9_+.(\[-])')),
    # HTTP 認証ヘッダ。bare の scheme 語は `Bearer` だけを受ける ── `Basic` `Digest` は
    # 散文の頭に立ちうる語で、`Basic authentication_layer` のような行が当たってしまう。
    # 他の scheme は `Authorization:` header を伴う時だけ。credential 側は 16 字以上かつ
    # 数字か `.` `/` `+` `=` を1つ以上含むこと ── これが無いと散文の
    # `bearer responsibility-shifting` を拾う(語だけの run は credential ではない)。
    ('HTTP 認証ヘッダ', re.compile(
        r'(?i)(?:\b(?:proxy-)?authorization\s*["\']?\s*[:=]\s*["\']?\s*'
        r'(?:bearer|basic|digest|negotiate|token|apikey)|\bbearer)'
        r'\s+(?=' + _CRED + r'{16,})' + _CRED + r'*[0-9./+=]' + _CRED + r'*')),
]

# --- 散文の中の見出しコロンを SECRET から外す post-match classifier ------------
# 実測した誤検出(2026-08-05): 論文題名
#   "Capability Gates Are Not Authorization: Confused-Deputy Failures in LLM Agent Frameworks"
# が引用符なし代入に当たる。`Authorization` の直後が `: ` で、続く `Confused-Deputy` が
# 値の charset [A-Za-z0-9_+-] でちょうど 15 文字あるため。JSON へ入れる限り逃げ道が無い
# ── indent/separators/ensure_ascii を変えても4通りとも当たり、行内 `leak-ok` は JSON の
# 中では使えない(header 36-40: 読んだ人がその印までそのまま写す)。
#
# entropy 床は採らなかった。この検体で反証されている(Shannon・実測値):
#   "Confused-Deputy"          3.640 bit/char(散文・撃ってはならない側)
#   "hunter2hunter2hunter2"    2.807 bit/char(撃たねばならない側)
#   "deadbeefdeadbeefdeadbeef" 2.156 bit/char(撃たねばならない側)
# 散文のほうが entropy が高い。反復のある secret ほど低く出るので、床をどこに置いても
# 順序が逆で、短い文字列の char entropy は secret 性をまったく測っていない。
#
# 代わりに3条件の AND で、しかも既定は撃つ側(fail closed)に倒して外す。3つとも真の時だけ黙る:
#   1. separator が `:` である。`=` は代入の形そのものなので一切触らない
#      (`export PASSWORD=...` `API_KEY=...` は無条件で撃ち続ける)。
#   2. key が「散文位置」にある = 直前が空白1つ以上で、その手前の whitespace 区切りの語が
#      丸ごと英字(CJK も可)である。行頭・indent だけ・`"` `{` `,` `|` `#` `-` に接している
#      key は代入位置なので撃つ ── YAML の `token: ...` と .env は行頭なので影響を受けない。
#   3. 値が「語の形」である = 英字と単一 hyphen だけ、各 run が全小文字か Capitalized で
#      2文字以上。数字・`_`・`+`・run 内の大小混在・全大文字が1つでもあれば撃つ。
#
# この fix が cover しないもの(意図的に残す):
#   - 行頭に trigger 語が立つ散文(`Secret: Uninterpretable` / `bearer: responsibility-shifting`)。 leak-ok: 撃たない残余を示す実例であって秘密ではない(この行が撃つと本文書が commit できない)
#     YAML/env の `secret: <値>` と局所には同一の形で、分ける手掛かりが行内に無い。
#   - 見出し記号や箇条書きに続く散文(`# Password: Recovery-Procedures` / `-- Password: ...`)。 leak-ok: 撃たない残余を示す実例であって秘密ではない(この行が撃つと本文書が commit できない)
#     `#` を散文の導入とみなすと、コメントアウトされた config の secret が丸ごと素通りする。
#   - 逆側の残差: 散文位置に置かれた本物の secret で、値が全小文字の英字だけのもの
#     (`the password: correcthorsebattery`)は撃たなくなる。行頭・`=`・数字/`_`/大小混在の leak-ok: 撃たない残余を示す実例であって秘密ではない(この行が撃つと本文書が commit できない)
#     いずれか1つでもあれば撃つので、実際の secret 記法はここに落ちない。
#   - CJK は空白の有無どちらも散文とみなす(`認証 Authorization:` `認証Authorization:`)。
#     日本語は分かち書きしないので、空白の有無を代入と散文の別に使えない。
# run の最小長は 1。2 にしていたのは「1 字の run は語ではない」という思い込みで、
# 英語の散文は `a` `I` を単語として含む ── `Password: How-To-Reset-A-Password` の `A` で
# 値が「語の形」から外れ、行頭 slug の規則に届かないまま撃っていた(held-out corpus に
# 最後まで残っていた誤検出がこれ)。全大文字の run(2 字以上)は今までどおり語とみなさない。
_PROSE_RUN = re.compile(r'^(?:[a-z]+|[A-Z][a-z]*)$')
# 代入を導く語。散文の語と同じ「英字1語 + 空白」の形なので、語で名指しして代入側へ戻す。
_ASSIGN_LEAD = frozenset({
    'export', 'set', 'setenv', 'env', 'declare', 'local', 'readonly',
    'const', 'let', 'var', 'define', 'sudo', 'echo', 'printf',
})


def _secret_value_is_word_shaped(val):
    """True when val is only dictionary-shaped alphabetic runs joined by single hyphens."""
    if not val or val.startswith('-') or val.endswith('-') or '--' in val:
        return False
    return all(_PROSE_RUN.match(r) for r in val.split('-'))


def _secret_key_in_prose(line, start):
    """True when the key at `start` is preceded by a whole word + space (mid-sentence).

    Line start, indent only, and any non-word neighbour (quote, brace, comma,
    pipe, '#', '-', '.', '=') all classify as ASSIGNMENT position and keep firing:
    that is where YAML, .env, JSON and HTTP header dumps put the key.
    """
    j = start - 1
    if j < 0:
        return False                      # 行頭 = 代入位置
    # CJK が直結する形は散文。日本語は分かち書きしないので空白を手掛かりにできない。
    # ASCII の字が直結する形はここへ来ない(key 側の左境界が先に落としている)。
    if line[j].isalpha() and not line[j].isascii():
        return True
    if line[j] not in ' \t':
        return False                      # 記号に接している = 代入位置
    while j >= 0 and line[j] in ' \t':
        j -= 1
    if j < 0:
        return False                      # indent だけ = 代入位置
    k = j
    while k >= 0 and (line[k].isalpha() or line[k] == "'"):
        k -= 1
    if k == j:
        return False                      # 直前の語が英字で終わっていない(`#` `-` `,` 等)
    if k >= 0 and line[k] not in ' \t':
        return False                      # 語の丸ごとではない(`-e` `--header` `obj.token`)
    word = line[k + 1:j + 1]
    if not any(c.isalpha() for c in word):
        return False
    return word.lower() not in _ASSIGN_LEAD


def secret_is_prose(line, m):
    """Post-match classifier: True = 散文の見出しコロンなので SECRET として報告しない。

    Shape が `<key> : <value>` ちょうどに割れない match(sk-/ghp_/AKIA/PEM・引用符つき
    代入)は常に False ── 判定できない形は撃つ側へ落とす。
    """
    key, sep, val = m.group(0).partition(':')
    if not sep:
        return False                      # `=` 代入・key/value の形でない match
    if '"' in key or "'" in key:
        # key が引用符で閉じられている = JSON/TOML/quoted-YAML の代入。散文は key を
        # 引用符で閉じない。key が quote できるようになった以上ここは明示的に断つ。
        return False
    val = val.strip()
    if not _secret_value_is_word_shaped(val):
        return False
    if _secret_key_in_prose(line, m.start()):
        return True                       # 文中位置: 語の形であれば散文
    # 行頭位置。ここは YAML/env の代入と局所的に同型なので、語の形だけでは足りない。
    # 分けるのは run の数 ── 英単語 3 つ以上を単一 hyphen で繋いだ slug は題名・見出し・
    # UI 文言の形で、資格情報はこの形をほとんど取らない(下の実測を参照)。
    # 2 run 以下(`Secret: Uninterpretable` `bearer: responsibility-shifting`)は leak-ok: 撃たない残余を示す実例であって秘密ではない(この行が撃つと本文書が commit できない)
    # 依然として撃つ ── そこは分けられない。
    return val.count('-') >= 2


# 名前で中身を読まないと決める側。csv/tsv はここから外した ── 実質テキストなので、
# 中の secret/email/home path/denylist 語が名前 warn だけで素通りしていた(2026-07-30)。
DATA_EXT = re.compile(r'\.(xlsx|xls|pdf|docx|doc|pptx|ppt|zip|db|sqlite3?)$', re.I)
# 実質テキストのデータファイル。DATAFILE として名指しは続ける(実/顧客データかは人が見る)が、
# 中身も検出器に通し、未走査には数えない。
DATA_EXT_TEXT = re.compile(r'\.(csv|tsv)$', re.I)
TEXT_EXT = re.compile(r'\.(md|py|ts|js|tsx|jsx|sh|json|yml|yaml|txt|html|css|toml|cfg|ini|env|example)$', re.I)

# --- dataok(repo スコープ) ---------------------------------------------------
# csv/tsv の DATAFILE warn を「この中身は人が確認して実/顧客データではない」と宣言して
# 黙らせる。path だけの宣言は受けない ── ファイルは変わるので、確認したのは常に
# 「その時の中身」であって path ではない。項目は `<repo-root 相対 path> <blob oid 先頭12桁以上>`
# (oid は scan の warn 行がそのまま提示する)。中身が変われば oid が外れて warn が再点灯し、
# 再確認して oid を書き直すのが正しい再 ack になる。
# binary 側(xlsx/pdf/zip 等)は宣言できない ── 中身を走査しない class の ack は、
# 次の変更を黙って通す穴そのものになる。抑制は [DATAOK] の数で必ず見え、
# 何も抑制しなかった宣言は stale として報告する(allowhome と同じ作法)。
DATAOK_OID = re.compile(r'^[0-9a-f]{12,64}$')

def load_dataok(path):
    """Return ({NFC path: [[oid_prefix, hits], ...]}, [(entry, why), ...])."""
    entries, bad = {}, []
    if not path or not os.path.exists(path):
        return entries, bad
    for raw in open(path, encoding='utf-8', errors='replace'):
        t = raw.split('#', 1)[0].strip()
        if not t:
            continue
        parts = t.rsplit(None, 1)
        if len(parts) != 2 or not DATAOK_OID.match(parts[1]):
            bad.append((t, 'path + blob oid(先頭12桁以上・16進) の形でない'))
            continue
        p, oid_pfx = parts
        if DATA_EXT.search(p):
            bad.append((t, 'binary データは宣言できない(中身を走査しない class の ack は次の変更を黙って通す)'))
            continue
        if not DATA_EXT_TEXT.search(p):
            bad.append((t, 'csv/tsv 以外は DATAFILE warn の対象外なので宣言も対象外'))
            continue
        entries.setdefault(unicodedata.normalize('NFC', p), []).append([oid_pfx, 0])
    return entries, bad

dataok, bad_dataok = load_dataok(dataok_path)
dataok_seen = set()   # 走査集合に現れた csv/tsv path(NFC)。stale 判定の分母
if bad_dataok:
    print('GATE: error (.leak-dataok の項目が不正 ── 検出器を無効化しかねない)')
    for entry, why in bad_dataok:
        print(f'  {entry}  ── {why}')
    sys.exit(2)

hits = {'SECRET': [], 'EMAIL': [], 'HOMEPATH': [], 'DENY': [], 'DATAFILE': [], 'DATAFILE_TEXT': [],
        'VENDORED': [], 'SUBMODULE': []}
stale = []
# 散文と判定して撃たなかった箇所。抑制は必ず数と場所で見えるようにする ── 検出器が
# 黙って狭まったのを pass と読み違えない([SCAN-SET] と同じ役目)。
prose_skips = []
QUOTED_SUPPRESS = re.compile(r"['\"`]" + SUPPRESS + r"['\"`]")

def suppression_marker(line):
    """True when the line carries a suppression MARKER, not a mention of one.

    `SUPPRESS in line` used to be the whole test, so a sentence that merely
    named the marker switched every detector off for that line. The documents
    where such sentences live are the governance ones -- the rule itself is
    written as "a hit is fixed, never suppressed with `leak-ok`" -- which made
    writing the rule down the most reliable way to disable the instrument that
    enforces it. QUOTED_SUPPRESS already existed and was used only to keep
    those same lines OUT of [STALE-SUPPRESSION], so the one check that notices
    a suppression doing nothing was specifically blind to this case: the
    suppression fired and nothing reported it. Measured 2026-10-01 over four
    repositories, 55 of 208 marker lines were mentions only, and 3 of ivy's
    4 counted suppressions were sentences about the rule.

    A marker is an occurrence that is not immediately wrapped in a quote or a
    backtick. Narrow on purpose: the trailing-comment form (`# leak-ok`,
    `<!-- leak-ok -->`) is how 153 of the 208 are written and keeps working,
    while prose cites the marker the way prose always does. The error
    direction is deliberate -- a wrapped marker now gets scanned instead of
    skipped, so a mistake here costs a false hit to reword, never a leak that
    passes.
    """
    spans = [m.span() for m in QUOTED_SUPPRESS.finditer(line)]
    start = 0
    while True:
        at = line.find(SUPPRESS, start)
        if at < 0:
            return False
        end = at + len(SUPPRESS)
        if not any(qs <= at and end <= qe for qs, qe in spans):
            return True
        start = end


def matches_any(line):
    for _, rx in SECRET:
        m = rx.search(line)
        if m and not PLACEHOLDER_VAL.search(m.group(0)) and not secret_is_prose(line, m):
            return True
    for m in EMAIL.finditer(line):
        if _email_is_ssh_remote(line, m):
            continue
        if not _email_excluded(m.group(0)):
            return True
    for _m, _name in home_hits(line):
        return True
    return any(True for _ in deny_hits(line))

# 走査集合の計器。列挙された数と実際に本文を読んだ数が「どこで」乖離したかを理由別に持つ。
# 「検出器が 0 件」と「検査対象が 0 件」は出力上まったく同じ pass に見える ── その差を出すのがこれ。
# 不変条件: このループのどの continue も、必ずどれかのカウンタを上げてから抜ける(暗黙の skip を作らない)。
n_enumerated = len(records)
n_scanned = 0       # 本文を実際に読んで照合した
n_from_object = 0   # そのうち blob(commit/push される中身)から読んだ
n_from_wt = 0       # そのうち作業ツリーから読んだ
n_wt_absent = 0     # disk に無く object から読んだ(sparse checkout・削除済み)
n_obj_fallback = 0  # blob が読めず作業ツリーで代替した
n_datafile = 0      # 拡張子で binary データと判定(DATAFILE で報告)
n_datafile_opened = 0  # そのうち zip 容器として展開し text member を走査した
n_binary = 0        # 未知拡張子で NUL 混じり = binary としてスキップ
n_submodule = 0     # gitlink ── 親 repo から中身が見えない
n_unread = 0        # 中身を1バイトも取れなかった
n_suppressed = 0    # `leak-ok` で全検出器を通さなかった行
n_mentioned = 0     # `leak-ok` に言及しただけの行(抑制せず全検出器に通した)
n_dataok = 0        # .leak-dataok で warn を抑制した csv/tsv(中身の走査は行う)
# 「対象を見ていない record」の実数。理由別カウンタは1 record で2つ立ちうる(blob を読めず
# 作業ツリーへ落ちた binary 等)ので、合算ではなくループ内で record ごとに1だけ上げる。
# 計器の総数が列挙数を超えたら、その時点で数え方のほうが壊れている。
n_unscanned = 0
unread_paths = []   # 未走査 path は名指しで出す(件数だけだとどれか分からない)
submodule_paths = []      # 中身を見られなかった gitlink(checkout されていない・commit が手元に無い)
submodule_runs = []       # (path, rc, 出力) ── 中身を走査した gitlink
n_submodule_scanned = 0
wt_fallback_paths = []
obj_fallback_paths = []

def scan_lines(f, lines):
    """1 本文を全検出器に通す。f は報告に出る名前(zip の member は `<path>!<member>`)。"""
    global n_suppressed, n_mentioned
    for i, line in enumerate(lines, 1):
        if suppression_marker(line):
            n_suppressed += 1
            # stale 監査: 抑制が何も抑制していない行は候補として報告。引用符/backtick 内の言及は
            # もうこの枝へ来ないので除外は要らない ── その除外が抑制側ではなく報告側に付いていた
            # のが defect で、言及による抑制だけが数にも stale にも出ないまま効いていた。
            if not matches_any(line):
                stale.append(f'{f}:{i}')
            continue
        if SUPPRESS in line:
            # 言及であって印ではない。何も抑制せず全検出器に通し、数だけ面に出す。
            n_mentioned += 1
        # 出力は fingerprint のみ(生の値を印字しない ── 出力自体が transcript へ落ちて再漏洩するため)
        for label, rx in SECRET:
            m = rx.search(line)
            if m and not PLACEHOLDER_VAL.search(m.group(0)):
                if secret_is_prose(line, m):
                    prose_skips.append(f'{f}:{i}')
                    continue
                g = m.group(0)
                hits['SECRET'].append(f'{f}:{i}  [{label}]  len={len(g)} head={g[:4]}...')
        for m in EMAIL.finditer(line):
            if _email_is_ssh_remote(line, m):
                continue
            e = m.group(0)
            if not _email_excluded(e):
                local, _, dom = e.partition('@')
                hits['EMAIL'].append(f'{f}:{i}  {local[:2]}***@{dom}')
        for m, name in home_hits(line):
            # fingerprint only: real username is masked
            hits['HOMEPATH'].append(f'{f}:{i}  {m.group(0).replace(name, name[:1] + "***")}')
        for scope, tlen in deny_hits(line):
            hits['DENY'].append(f'{f}:{i}  <denylist/{scope}: ***({tlen})>')

def scan_submodule(f, oid):
    """gitlink の中身を submodule 自身の repo で走査する。(rc, 出力) か、見られなければ None。"""
    self_path = os.environ.get('LEAK_SCAN_SELF')
    if not oid or not self_path or not os.path.isdir(f):
        return None
    def g(*args):
        return subprocess.run(['git', '-c', 'core.quotePath=false', '-C', f] + list(args),
                              capture_output=True)
    if g('rev-parse', '--git-dir').returncode != 0:
        return None
    if g('cat-file', '-e', oid + '^{commit}').returncode != 0:
        return None            # 記録された commit が手元に無い(fetch されていない)
    tree = g('ls-tree', '-r', '-z', oid)
    if tree.returncode != 0:
        return None
    import tempfile
    with tempfile.NamedTemporaryFile(delete=False) as tf:
        tf.write(tree.stdout)
        rec = tf.name
    try:
        r = subprocess.run(['sh', self_path, '--records-from', rec], cwd=f,
                           capture_output=True, text=True, errors='backslashreplace')
    finally:
        os.unlink(rec)
    return r.returncode, r.stdout + (r.stderr if r.returncode == 2 else '')

# zip 容器(xlsx/docx/pptx/zip は PK 署名の zip)は member を展開し、text member を上と同じ検出器に
# 通す。2026-09-19 まで DATA_EXT は名前で名指しするだけで中身を読まず、sharedStrings.xml の email が
# 素通りだった(GAP cell で数えていた穴)。DATAFILE の warn(実データかは人が確認)はそのまま。
# 展開しないもの: 暗号化 member・読めない member・NUL 混じりの binary member・宣言サイズが
# ARCHIVE_MEMBER_MAX を超える member(zip bomb を RAM に載せない)。件数は名指しに出す。
ARCHIVE_MEMBER_MAX = 50 * 1024 * 1024

def scan_archive(f, data):
    """(走査した text member 数, 未走査 member 数) を返す。zip として開けなければ None。"""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, zipfile.LargeZipFile):
        return None
    n_text = n_skip = 0
    for info in z.infolist():
        if info.is_dir():
            continue
        if info.file_size > ARCHIVE_MEMBER_MAX:
            n_skip += 1
            continue
        try:
            body = z.read(info)
        except Exception:      # 暗号化・壊れた member
            n_skip += 1
            continue
        if is_binary_head(body[:SNIFF_N]):
            n_skip += 1
            continue
        n_text += 1
        scan_lines(f'{f}!{info.filename}', decode_text(body).split('\n'))
    return n_text, n_skip

for f, fmode, oid in records:
    if fmode == '160000':
        # gitlink。checkout 済みで記録された commit が手元にあれば、その commit の tree を submodule
        # 自身の object store から列挙し、この scanner を --records-from で再帰的に回す(submodule の
        # denylist・宣言はその repo のものが効く)。2026-09-19 まで gitlink は名指しだけで中身を読まず、
        # submodule の blob の secret が素通りだった(GAP cell で数えていた穴)。見られない gitlink は
        # 従来どおり名指しで未走査に計上する ── 走査したふりをしない。
        n_submodule += 1
        run = scan_submodule(f, oid)
        if run is None:
            n_unscanned += 1
            submodule_paths.append(f)
            continue
        n_submodule_scanned += 1
        n_scanned += 1
        n_from_object += 1
        rc, out = run
        submodule_runs.append((f, rc, out))
        if rc == 1:
            hits['SUBMODULE'].append(f)
        elif rc != 0:
            n_unread += 1
            n_unscanned += 1
            unread_paths.append(f'{f}  (submodule の走査が error で止まった ── 下の [SUBMODULE] を見る)')
        continue
    # binary データファイルは名前で拾う。zip 容器なら member を展開して text member を走査する
    # (DATAFILE の warn は残す ── 実データかどうかは人が確認する)。開けない形は中身を読まない。
    if DATA_EXT.search(f):
        n_datafile += 1
        data, origin, note = get_content(f, oid, src_pref, sniff=False)
        members = None
        if data is not None and data is not BINARY and data[:4] == b'PK\x03\x04':
            members = scan_archive(f, data)
        if members is None:
            hits['DATAFILE'].append(f)
            n_unscanned += 1
            continue
        n_datafile_opened += 1
        hits['DATAFILE'].append(f'{f}  (zip 展開: text member {members[0]} 件を走査・未走査 member {members[1]} 件)')
        n_scanned += 1
        if origin == 'object':
            n_from_object += 1
        else:
            n_from_wt += 1
        if note == 'object-fallback':
            n_obj_fallback += 1
            n_unscanned += 1
            obj_fallback_paths.append(f)
        continue
    # csv/tsv は名指ししたうえで中身も読む。名前 warn だけで通すと、実質テキストの中の
    # secret/email/home path/denylist 語が検出器に一度も当たらない。
    # binary(DATAFILE)とは別カテゴリで報告する ── 「binary データ」の名で走査済みの
    # テキストを名指しすると、warn の意味(中身は見ていない/見た)が読めなくなる。
    if DATA_EXT_TEXT.search(f):
        dataok_seen.add(unicodedata.normalize('NFC', f))
        acks = dataok.get(unicodedata.normalize('NFC', f))
        matched = None
        if acks and oid:
            for a in acks:
                if oid.startswith(a[0]):
                    matched = a
                    break
        if matched:
            matched[1] += 1
            n_dataok += 1
        elif acks and oid:
            hits['DATAFILE_TEXT'].append(
                f'{f}  (宣言の oid と不一致 ── 中身が変わった。再確認して更新: {f} {oid[:12]})')
        elif oid:
            hits['DATAFILE_TEXT'].append(
                f'{f}  (確認済みなら .leak-dataok へ1行: {f} {oid[:12]})')
        else:
            hits['DATAFILE_TEXT'].append(f'{f}  (oid 不明の走査 ── dataok は照合できない)')
    # 未知拡張子は先頭だけ嗅いで判定する(NUL 混じりは binary 扱いでスキップ・本文は読まない)
    sniff = not TEXT_EXT.search(f)
    data, origin, note = get_content(f, oid, src_pref, sniff)
    if data is None:
        n_unread += 1
        n_unscanned += 1
        unread_paths.append(f'{f}  ({note})')
        continue
    off_subject = note == 'object-fallback'
    if note and note.startswith('worktree-fallback:'):
        n_wt_absent += 1
        wt_fallback_paths.append(f'{f}  ({note.split(":", 1)[1]})')
    elif off_subject:
        n_obj_fallback += 1
        obj_fallback_paths.append(f)
    if data is BINARY:
        n_binary += 1
        n_unscanned += 1
        continue
    if off_subject:
        n_unscanned += 1
    # split('\n') であって splitlines() ではない。splitlines() は \v \f \x1c-\x1e \x85
    # U+2028 U+2029 でも行を切るが、それらを行区切りと数える外部ツールは無い ── git も sed も
    # エディタも \n だけを見る。実測 2026-08-05: 論文プールの JSON に U+2028 が 2 つ入っていて、
    # 以降の報告行が全部 +2 ずれた。抑制報告が指した行は隣のレコードの無害なフィールドで、
    # 監査は本来見るべきタイトル行を見ないまま通っていた。検出の可否ではなく検出の指し先が
    # 壊れる欠陥なので、本物を撃ったときに「その行は無害だった」で棄却される (d-ah-20260805-006)。
    # 末尾 \n で空要素が 1 つ増えるが、行番号の一致の方が重要で、空行はどの検出器も撃たない。
    lines = decode_text(data).split('\n')
    n_scanned += 1
    if origin == 'object':
        n_from_object += 1
    else:
        n_from_wt += 1
    scan_lines(f, lines)

blobs.close()

# --- 宣言された vendored donor tree ------------------------------------------
# byte-identical で再配布する木は 1 バイトも直せないので、この gate を通す道が
# 今まで無かった。行内 `leak-ok` は donor の改変になって NOTICE.md の
# 「Modifications: none」を嘘にし、`.leak-denyexempt` は deny 語しか外さない。
# 実際に詰まったのは vendored な Cloudflare Workers の自動生成型定義で、
# URLPatternResult 型の password フィールド宣言が「引用符なし secret 代入」に
# 当たり、残る手が「donor を直す」か「gate を迂回する」の2つしか無かった
# (2026-08-17)。宣言の綴りをここへ逐語で貼ると自分の検出器が拾うので貼らない
# ── 貼った版は実際に自分自身を fail させた。
#
# 免除は path ではなく宣言に効かせる。`skills/<pkg>/vendor/` の下で、かつ
# `skills/<pkg>/NOTICE.md` が在る時だけ。NOTICE.md は出所・commit・licence を
# 持つ file で、それが在ることが「この木は他人の物でこちらは直せない」の宣言に
# なる。NOTICE.md を持たない `vendor/` は免除しない ── fail closed。`vendor` が
# package 直下の第1成分であることも要求する(d-ah-20260809-001 が skillctl に
# 入れた述語と同じ狭さで、`internal/vendor/` のような紛れを拾わせない)。
#
# 外すのは gate を止める力だけで、報告は消さない。donor の中の秘密は「owner の
# 秘密ではない」であって「秘密ではない」ではないので、件数も file 名も必ず出す。
try:
    _top = subprocess.run(['git', 'rev-parse', '--show-toplevel'],
                          capture_output=True, text=True).stdout.strip() or os.getcwd()
except Exception:
    _top = os.getcwd()

_vendor_notice = {}

def _vendor_root(path):
    """宣言された vendored 木の根を返す。宣言が無ければ None(=免除しない)。"""
    parts = path.split('/')
    if len(parts) < 4 or parts[0] != 'skills' or parts[2] != 'vendor':
        return None
    pkg = '/'.join(parts[:2])
    if pkg not in _vendor_notice:
        _vendor_notice[pkg] = os.path.isfile(os.path.join(_top, parts[0], parts[1], 'NOTICE.md'))
    return pkg + '/vendor/' if _vendor_notice[pkg] else None

for _k in ('SECRET', 'EMAIL', 'HOMEPATH', 'DENY'):
    _keep = []
    for _h in hits[_k]:
        _root = _vendor_root(_h.split(':', 1)[0])
        if _root:
            hits['VENDORED'].append(f'{_h}  <{_k} ── {_root} は NOTICE.md 宣言下の donor>')
        else:
            _keep.append(_h)
    hits[_k] = _keep

hard = sum(len(hits[k]) for k in ('SECRET', 'EMAIL', 'HOMEPATH', 'DENY', 'SUBMODULE'))
warn = len(hits['DATAFILE']) + len(hits['DATAFILE_TEXT']) + len(hits['VENDORED'])

def dump(k, title, cap=25):
    if hits[k]:
        print(f'\n[{k}] {title}  ({len(hits[k])})')
        for h in hits[k][:cap]:
            print('  ' + h)
        if len(hits[k]) > cap:
            print(f'  … 他 {len(hits[k]) - cap} 件')

dump('SECRET', 'API key/token/秘密鍵 ── commit 厳禁')
dump('EMAIL', '個人 email ── placeholder/noreply へ')
dump('HOMEPATH', '絶対ホームパス ── ~ / $HOME へ相対化')
dump('DENY', 'denylist 語(実名/勤務先/顧客名)── redact か除外')
dump('DATAFILE', 'binary データ(中身は未走査)── 実/顧客データでないか確認(問題なら .gitignore へ)')
dump('DATAFILE_TEXT', 'テキストデータ csv/tsv(中身は走査済み)── 実/顧客データでないか人が確認')
dump('VENDORED', 'NOTICE.md 宣言下の donor tree の hit(fail にしない)'
                 '── 直せないので通すが、本物の credential でないかは人が見る')

if dataok:
    used = [(p, a[0], a[1]) for p, acks in sorted(dataok.items()) for a in acks if a[1]]
    # stale は「走査集合に現れたのに一致しなかった」宣言だけ。staged のような部分集合の
    # 走査で「今回その file を触っていない」だけの宣言を stale と呼ぶと、無関係な commit
    # 全部に警告が出て、警告を読む習慣のほうが先に死ぬ(hr-agent で実測 2026-08-07)。
    # 全数走査(worktree 起点 = --tracked / --auto の fallback)では「集合に居ない」も
    # stale に含める ── file が消えた/改名された宣言はそこでだけ見える。
    unused = [(p, a[0]) for p, acks in sorted(dataok.items()) for a in acks
              if not a[1] and (p in dataok_seen or src_pref == 'worktree')]
    if used:
        print(f'\n[DATAOK] .leak-dataok が確認済みとして抑制した csv/tsv  ({sum(u[2] for u in used)})')
        for p, pfx, n in used:
            print(f'  {p}  {pfx[:12]}  {n} 件')
    if unused:
        print(f'\n[STALE-DATAOK] 何も抑制していない宣言(候補・情報のみ・fail にしない)  ({len(unused)})')
        for p, pfx in unused:
            print(f'  {p}  {pfx[:12]}  ── 中身が変わったか、path が走査集合に居ない')

if allow_homes:
    used = {e: n for e, n in allow_homes.items() if n}
    unused = sorted(e for e, n in allow_homes.items() if not n)
    if used:
        print(f'\n[ALLOWHOME] .leak-allowhome が抑制した HOMEPATH  ({sum(used.values())})')
        for e in sorted(used):
            print(f'  {e}  {used[e]} 件')
    if unused:
        print(f'\n[STALE-ALLOWHOME] 何も抑制していない宣言(候補・情報のみ・fail にしない)  ({len(unused)})')
        for e in unused:
            print('  ' + e)

if stale:
    print(f'\n[STALE-SUPPRESSION] `leak-ok` が何も抑制していない行(候補・情報のみ・fail にしない)  ({len(stale)})')
    for h in stale[:25]:
        print('  ' + h)
    if len(stale) > 25:
        print(f'  … 他 {len(stale) - 25} 件')

print()
# 走査集合の可視化 ── hit 0 件の pass が「検査して clean」なのか「そもそも検査していない」なのかは
# 件数を出さない限り区別できない。未走査は理由別に必ず内訳へ出し、path も名指しする。
# n_unscanned はループ内で record ごとに1だけ上がっている(理由別カウンタの合算ではない)。
# object-fallback(公開される blob を読めず作業ツリーで代替した)もそこに入る ──
# 別の中身を読んだ走行は「対象を見た」ことにならないので、未走査と同じく pass を warn に落とす。
origin = []
if n_from_object:
    origin.append(f'object {n_from_object}')
if n_from_wt:
    origin.append(f'作業ツリー {n_from_wt}')
origin_s = f'(読んだ中身: {", ".join(origin)})' if origin else ''
print(f'[SCAN-SET] 列挙 {n_enumerated} 件 / 本文走査 {n_scanned} {origin_s}'.rstrip())
if expect_n != '':
    print(f'  照合: 第二経路(-s 無し / --name-only の NUL 数)も {expect_n} 件 ── 列挙は一致')

reasons = []
if n_datafile - n_datafile_opened:
    reasons.append(f'binary データ {n_datafile - n_datafile_opened}(名前で判定・DATAFILE で報告)')
if n_binary:
    reasons.append(f'binary skip {n_binary}(NUL 混じり)')
if n_submodule - n_submodule_scanned:
    reasons.append(f'submodule {n_submodule - n_submodule_scanned}(checkout されていない / commit が手元に無い)')
if n_unread:
    reasons.append(f'内容取得不能 {n_unread}')
if n_obj_fallback:
    reasons.append(f'対象ずれ {n_obj_fallback}(blob を読めず作業ツリーで代替)')
if reasons:
    print(f'  未走査/対象ずれ {n_unscanned} 件(record 実数)── 理由別: ' + ' / '.join(reasons))
    print('  この件数が黙って増えるのが「検査せずに pass」── pass を clean と読む前にここを見る')
for p in submodule_paths[:10]:
    print(f'  [UNSCANNED submodule] {p}')
if len(submodule_paths) > 10:
    print(f'  … 他 {len(submodule_paths) - 10} 件')
# 走査した submodule は、その repo での結末をそのまま(字下げして)出す ── hit の file:line は
# submodule 内の相対 path で、親の path を前に付けて読む。
for p, rc, out in submodule_runs:
    tail = next((ln for ln in reversed(out.splitlines()) if ln.startswith('GATE:')), f'exit {rc}')
    print(f'  [SUBMODULE] {p} ── {tail}')
    for ln in out.splitlines():
        if ln.startswith('GATE:') or not ln.strip():
            continue
        print(f'    {p}/ {ln}' if ln[:1] != ' ' and ln[:1] != '[' else f'    {ln}')
for p in unread_paths[:10]:
    print(f'  [UNSCANNED] {p}')
if len(unread_paths) > 10:
    print(f'  … 他 {len(unread_paths) - 10} 件')
if n_wt_absent:
    # 以前はここが黙って skip だった(sparse checkout・削除済み・権限なしで丸ごと未走査)
    print(f'  作業ツリーから読めず object から読んだ: {n_wt_absent} 件')
    for p in wt_fallback_paths[:10]:
        print(f'    {p}')
    if len(wt_fallback_paths) > 10:
        print(f'    … 他 {len(wt_fallback_paths) - 10} 件')
if n_obj_fallback:
    print(f'  blob を読めず作業ツリーで代替した: {n_obj_fallback} 件(公開される中身とは限らない)')
    for p in obj_fallback_paths[:10]:
        print(f'    [SUBJECT-MISMATCH] {p}')
    if len(obj_fallback_paths) > 10:
        print(f'    … 他 {len(obj_fallback_paths) - 10} 件')
if n_suppressed:
    print(f'  `leak-ok` で全検出器を通さなかった行: {n_suppressed}')
if n_mentioned:
    print(f'  `leak-ok` に言及しただけで抑制しなかった行: {n_mentioned}(引用符/backtick 内 ── 印ではない)')
if n_dataok:
    print(f'  .leak-dataok で DATAFILE warn を抑制した csv/tsv: {n_dataok}(中身の走査は実施)')
if prose_skips:
    # 検出器を狭めた分は必ず面に出す。ここが黙って増えるのが「散文と読み違えて通した」。
    print(f'  散文の見出しコロンと判定して SECRET を撃たなかった箇所: {len(prose_skips)}')
    for p in prose_skips[:10]:
        print(f'    [SECRET-PROSE] {p}')
    if len(prose_skips) > 10:
        print(f'    … 他 {len(prose_skips) - 10} 件')

# DENY は denylist が空だと「検査して 0 件」ではなく「検出器が動いていない」。
# 差が出力に見えないと、不活性な gate の pass を clean と読み違える。
if deny_terms:
    scopes = sorted({s for s, _, _, _ in deny_terms})
    print(f'[DENY-INSTRUMENT] 検出器 active ── 語 {len(deny_terms)} 件 (scope: {", ".join(scopes)})')
else:
    print('[DENY-INSTRUMENT] 検出器 inactive ── denylist に有効語なし(実名/顧客名は未検査。0 件は clean の意味ではない)')
    print('  repo 単位で張る: $(git rev-parse --git-common-dir)/leak-denylist (`re:` で pattern も可)')

# linked worktree で common dir 側に宣言が無い時だけ出す。ここは「宣言が無い」と
# 「本体 worktree の旧位置にある宣言が届いていない」を局所には区別できない位置で、
# 前者は大多数の repo の正常な状態なので error にはしない(fail closed にすると
# repo denylist を持たない全 repo の linked worktree が毎回止まり、--no-verify を教える)。
# 区別できないこと自体を面に出すのがここの役目。
if linked_worktree and not deny_common_path and not exempt_common_path:
    print('[DENY-SCOPE] linked worktree ── repo スコープの宣言が git common dir に無い')
    print('  本体 worktree の <repo root>/.leak-* はここからは読めない。宣言があるなら')
    print('  $(git rev-parse --git-common-dir)/leak-denylist へ移すと全 worktree で効く')

# 抑制は必ず数で見せる ── 黙って外れた語があると、pass が何を検査した pass なのか読めない。
if exempt_terms:
    hit = {t: n for t, n in exempt_terms.items() if n}
    stale = [t for t, n in exempt_terms.items() if not n]
    if hit:
        print(f'[DENY-EXEMPT] この repo が global から外した語  ({len(hit)})')
        for t in hit:
            print(f'  ***({len(t)})  <.leak-denyexempt>')
    if stale:
        print(f'[STALE-DENYEXEMPT] global に無い宣言(候補・情報のみ・fail にしない)  ({len(stale)})')
        for t in stale:
            print(f'  ***({len(t)})  global denylist に該当語なし ── 語が変わったか、宣言が要らなくなった')
if hard:
    print(f'GATE: fail (巻き込み危険 {hard} 件 ── 上を redact / placeholder / .gitignore で処置してから commit)')
    if hits['DATAFILE'] or hits['DATAFILE_TEXT']:
        print('  ※ DATAFILE(warn)も併せて確認')
    print('  .gitignore 追記案(実データ/秘密はローカル退避先を gitignore):')
    for f in (hits['DATAFILE'] + [h.split('  (', 1)[0] for h in hits['DATAFILE_TEXT']])[:10]:
        print(f'    {f}')
    sys.exit(1)
# 列挙はあるのに1件も読めず、かつ理由が方針上のスキップ(binary/submodule)でない ── 全盲の走行。
# 元の quotePath 欠陥はまさにこの形(全 path が disk に無い)で GATE: pass を出していた。
if n_scanned == 0 and n_unread > 0:
    print(f'GATE: error (列挙 {n_enumerated} 件のうち1件も中身を読めていない ── 検査できていない = 安全ではない)')
    print('  上の [UNSCANNED] を見る。列挙側(git の path 出力)か読み取り側の故障で、0 件 hit は clean の意味ではない')
    sys.exit(2)
if warn or n_unscanned:
    bits = []
    if hits['DATAFILE']:
        bits.append(f'binary データ {len(hits["DATAFILE"])} 件(zip 展開 {n_datafile_opened} 件は member を走査・他は未走査)')
    if hits['DATAFILE_TEXT']:
        bits.append(f'テキストデータ {len(hits["DATAFILE_TEXT"])} 件(走査済み・確認済みなら .leak-dataok)')
    if hits['VENDORED']:
        bits.append(f'donor tree の hit {len(hits["VENDORED"])} 件(NOTICE.md 宣言下・直せない)')
    if n_unscanned - (n_datafile - n_datafile_opened) > 0:
        bits.append(f'未走査/対象ずれ {n_unscanned - (n_datafile - n_datafile_opened)} 件')
    print(f'GATE: warn ({" / ".join(bits)} ── 実/顧客データでなく、未走査が想定どおりなら通してよい)')
    sys.exit(0)
print(f'GATE: pass (PII/secret/実データの巻き込みなし ── {n_scanned} 件を全数走査)')
sys.exit(0)
PY
exit $?
