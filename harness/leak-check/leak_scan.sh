#!/bin/sh

set -u
here="$(cd "$(dirname "$0")" && pwd)"
mode="${1:---auto}"
refuse() { printf 'ERROR: %s\nNEXT: %s\n' "$1" "$2"; }

rel_home() { case "$1" in "$HOME"/*) printf '~/%s' "${1#"$HOME"/}" ;; "$HOME") printf '~' ;; *) printf '%s' "$1" ;; esac; }
count_words() { grep -Ecv '^[[:space:]]*(#|$)' "$1" 2>/dev/null | tr -d ' '; }
d_fail=0; d_warn=0
d_ok()   { printf '  ok    %s\n' "$1"; }
d_warn() { d_warn=$((d_warn+1)); printf '  warn  %s\n' "$1"; }
d_bad()  { d_fail=$((d_fail+1)); printf '  FAIL  %s\n' "$1"; refuse 'leak-check declaration is wrong' "${2:-$1}"; }

doctor() {
  top="$(git rev-parse --show-toplevel 2>/dev/null)"
  [ -z "$top" ] && { refuse 'doctor requires a Git repository' 'run leak_scan.sh doctor from the target repository'; echo "DOCTOR: error (git repo の外 ── 宣言を読む対象がない)"; return 2; }
  cd "$top" || { refuse 'cannot enter target repository' 'restore repository access and rerun doctor'; return 2; }
  gitdir="$(git rev-parse --absolute-git-dir 2>/dev/null)"
  gitcommon="$(cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd)"
  linked=no; [ -n "$gitdir" ] && [ -n "$gitcommon" ] && [ "$gitdir" != "$gitcommon" ] && linked=yes
  echo "leak-check doctor ── $(rel_home "$top")(linked worktree: $linked)"

  email="$(git config user.email 2>/dev/null)"
  case "$email" in
    "") d_warn "identity: user.email 未設定(git 自身が commit を止める)" ;;
    *@users.noreply.github.com) d_ok "identity: user.email は noreply" ;;
    *.invalid|*.test|*.example|*.localhost|*@example.com|*@example.net|*@example.org) d_ok "identity: user.email は予約ドメイン" ;;
    *) d_warn "identity: author に個人 email が焼かれる(何も止めない)── git config user.email '<handle>@users.noreply.github.com'" ;;
  esac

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
  [ -f "$top/.leak-dataok" ] && d_ok "dataok: $(count_words "$top/.leak-dataok") 行"

  if [ ! -f "$top/.gitignore" ]; then d_warn ".gitignore: 無い ── ~/harness/agent-harness/scripts/setup_repo.py --root <repo> --hosting local|github|bitbucket が書く"
  else d_ok ".gitignore: あり"; fi

  if [ "$d_fail" = 0 ]; then echo "DOCTOR: ok (欠けなし / warn $d_warn)"; return 0; fi
  echo "DOCTOR: attention (FAIL $d_fail / warn $d_warn ── FAIL は宣言の欠け。上の行の手順で直す)"
  return 1
}

install_gate() {
  [ "$#" = 0 ] || { refuse 'unknown install argument' 'run leak_scan.sh install'; return 2; }
  top="$(git rev-parse --show-toplevel 2>/dev/null)"
  [ -z "$top" ] && { refuse 'install requires a Git repository' 'enter the target repository or initialize it with git init'; echo "INSTALL: error (git repo の外 ── 先に git init)"; return 2; }
  cd "$top" || { refuse 'cannot enter target repository' 'restore repository access and rerun install'; return 2; }
  if [ ! -f "$here/.leak-denylist" ] && [ -f "$here/.leak-denylist.example" ]; then
    cp "$here/.leak-denylist.example" "$here/.leak-denylist" || { refuse 'cannot initialize global denylist' 'restore skill directory access and rerun install'; return 1; }
    echo "install: global denylist を .leak-denylist.example から作成 ── 語(実名・勤務先・顧客名)は owner が書く"
  fi
  echo ""
  doctor
}

case "$mode" in
  doctor) doctor; exit $? ;;
  install) shift; install_gate "$@"; exit $? ;;
esac

PY="$(command -v python3 || command -v python)"
[ -z "$PY" ] && { refuse 'Python is unavailable' 'install python3 on PATH and rerun the scan'; echo "GATE: error (python3/python 不在 ── leak_scan を動かせない)"; exit 2; }
[ -r "$here/leak_scan.py" ] || { refuse 'scanner implementation is unreadable' 'restore leak_scan.py beside leak_scan.sh and rerun the scan'; echo 'GATE: error (scanner implementation unavailable)'; exit 2; }
profile='(version 1) (allow default) (deny file-write*) (allow file-write-data (literal "/dev/null") (literal "/dev/tty") (literal "/dev/dtracehelper")) (deny network*)'
if [ -x /usr/bin/sandbox-exec ] &&
    sandbox_probe="$(/usr/bin/sandbox-exec -p "$profile" /usr/bin/true 2>&1)"; then
  exec /usr/bin/sandbox-exec -p "$profile" \
    "$PY" -B -I -S "$here/leak_scan.py" "$@"
fi
exec "$PY" -B -I -S "$here/leak_scan.py" "$@"
