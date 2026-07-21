#!/bin/sh
# leak_scan.sh ── commit に PII/secret/実データを巻き込まないかの事前ゲート(rika-chan の commit 前に挟む)。
# usage:
#   sh leak_scan.sh                # 既定: staged 集合(git diff --cached)。無ければ tracked 全体。
#   sh leak_scan.sh --tracked      # 追跡ファイル全体を監査
#   sh leak_scan.sh --staged       # staged のみ(commit 直前ゲート・pre-commit hook 向け)
#   sh leak_scan.sh <file>...       # 明示ファイル群
#
# 検出(高信号・保守側=疑わしきは warn/fail に倒す):
#   [SECRET]   API key/token・sk-/ghp_/AKIA・PEM 秘密鍵・api_key= 形       → fail(exit 1)
#   [EMAIL]    個人 email(noreply/example/invalid は除外)                → fail
#   [HOMEPATH] 絶対ホームパス /Users/<名> ・/home/<名> ・C:\Users\<名>      → fail(placeholder 名は除外)
#   [DATAFILE] 追跡下の binary データ(xlsx/pdf/docx/csv 等)               → warn(実/顧客データでないか確認)
#   [DENY]     ローカル denylist(実名・勤務先・顧客名 等)の語             → fail
#
# denylist: このディレクトリの .leak-denylist(1行1語・# コメント可・gitignore 必須=それ自体が PII)。
#   実名・勤務先・顧客名など「generic パターンでは拾えない自分固有の語」をここに置くと fail 検出できる。
# 出力: カテゴリ別 file:line の fingerprint(len/head/伏せ字)のみ ── マッチした生の値は印字しない
#   (scan 出力は scrollback/transcript に落ちるため、印字自体が再漏洩になる)。処置は file:line から開く。
#   exit 1 = 巻き込み危険あり。
# [STALE-SUPPRESSION](情報のみ・fail にしない): `leak-ok` 行を suppress 無効で再検査し、どの検出器にも
#   当たらない行を候補として報告する。引用符/backtick 内の `leak-ok`(定義・doc の言及)は対象外。
#
# 反肥大 gate: 判定は決定論の平文パターンのみ。汎用 PII の網羅は狙わず「実際に漏れた種別」を確実に殺す。

set -u
here="$(cd "$(dirname "$0")" && pwd)"
mode="${1:---auto}"

# --- 走査対象ファイルの決定 ---
if [ "$mode" = "--tracked" ]; then
  files="$(git ls-files 2>/dev/null)"
elif [ "$mode" = "--staged" ]; then
  files="$(git diff --cached --name-only --diff-filter=ACM 2>/dev/null)"
elif [ "$mode" = "--files-from" ]; then
  files="$(cat "$2" 2>/dev/null)"   # pre-push hook 用: 走査ファイル一覧をファイルで受ける(特殊文字対策)
elif [ "$mode" = "--auto" ]; then
  files="$(git diff --cached --name-only --diff-filter=ACM 2>/dev/null)"
  [ -z "$files" ] && files="$(git ls-files 2>/dev/null)"
else
  files="$(printf '%s\n' "$@")"   # 明示ファイル群は1行1ファイル("$*" だと space 連結の1行になり全滅する)
fi
if [ -z "$files" ]; then
  echo "GATE: pass (走査対象ファイルなし)"; exit 0
fi

deny="$here/.leak-denylist"

# python は python3 優先・無ければ python(Windows は python3 が無いことがある ── windows-share A3)
PY="$(command -v python3 || command -v python)"
[ -z "$PY" ] && { echo "GATE: error (python3/python 不在 ── leak_scan を動かせない)"; exit 2; }

# ファイルリストは temp 経由で渡す(heredoc が stdin を占有するため pipe は使えない)。
flist="$(mktemp)"
printf '%s\n' "$files" > "$flist"
"$PY" - "$deny" "$flist" <<'PY'
import re, sys, os

deny_path = sys.argv[1]
files = [l for l in open(sys.argv[2], encoding='utf-8', errors='replace').read().splitlines() if l.strip()]

# denylist(ローカル・個人固有語)
deny_terms = []
if os.path.exists(deny_path):
    for ln in open(deny_path, encoding='utf-8', errors='ignore'):
        t = ln.strip()
        if t and not t.startswith('#'):
            deny_terms.append(t)

EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
EMAIL_OK = ('users.noreply.github.com', 'example.com', 'example.org', 'example.net', '.invalid', 'localhost')
HOME = re.compile(r'/Users/([^/\s"\'`)]+)|/home/([^/\s"\'`)]+)|[A-Za-z]:\\Users\\([^\\\s"\'`]+)')
HOME_OK = {'victim', 'you', 'user', 'username', 'USERNAME', 'me', 'name', 'someone', 'alice', 'bob'}
# 明らかに秘密でない placeholder 値(example/dummy/POC 等)は SECRET から除外し FP を抑える
PLACEHOLDER_VAL = re.compile(r'(?i)(example|dummy|placeholder|changeme|redacted|sample|do-not-leak|POC|<[a-z_]|\{\{|xxxx|your[-_])')
SUPPRESS = 'leak-ok'   # この文字列を含む行は全カテゴリで除外(既知 FP の明示的抑制)
SECRET = [
    ('sk- key', re.compile(r'sk-[A-Za-z0-9]{16,}')),
    ('gh token', re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}')),
    ('AWS key', re.compile(r'AKIA[0-9A-Z]{16}')),
    ('PEM 秘密鍵', re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----')),
    ('secret 代入', re.compile(r'(?i)\b(?:api[_-]?key|secret|token|password|passwd|authorization|bearer)\b\s*[:=]\s*["\'][^"\']{12,}["\']')),
]
DATA_EXT = re.compile(r'\.(xlsx|xls|pdf|docx|doc|pptx|ppt|csv|zip|db|sqlite3?)$', re.I)
TEXT_EXT = re.compile(r'\.(md|py|ts|js|tsx|jsx|sh|json|yml|yaml|txt|html|css|toml|cfg|ini|env|example)$', re.I)

hits = {'SECRET': [], 'EMAIL': [], 'HOMEPATH': [], 'DENY': [], 'DATAFILE': []}
stale = []
QUOTED_SUPPRESS = re.compile(r"['\"`]" + SUPPRESS + r"['\"`]")

def matches_any(line):
    for _, rx in SECRET:
        m = rx.search(line)
        if m and not PLACEHOLDER_VAL.search(m.group(0)):
            return True
    for m in EMAIL.finditer(line):
        e = m.group(0)
        if not any(ok in e for ok in EMAIL_OK) and 'noreply' not in e:
            return True
    for m in HOME.finditer(line):
        name = next((g for g in m.groups() if g), '')
        if name and re.match(r'^[A-Za-z0-9._-]{2,}$', name) and name not in HOME_OK and not name.startswith('.'):
            return True
    return any(t in line for t in deny_terms)

for f in files:
    if not os.path.exists(f):
        continue
    # binary データファイルは中身を読まず名前で拾う
    if DATA_EXT.search(f):
        hits['DATAFILE'].append(f)
        continue
    if not TEXT_EXT.search(f):
        # 未知拡張子は軽く判定(NUL 混じりは binary 扱いでスキップ)
        try:
            head = open(f, 'rb').read(2048)
            if b'\x00' in head:
                continue
        except Exception:
            continue
    try:
        lines = open(f, encoding='utf-8', errors='replace').read().splitlines()
    except Exception:
        continue
    for i, line in enumerate(lines, 1):
        if SUPPRESS in line:
            # stale 監査: 抑制が何も抑制していない行は候補として報告(引用符/backtick 内の言及は対象外)
            if not QUOTED_SUPPRESS.search(line) and not matches_any(line):
                stale.append(f'{f}:{i}')
            continue
        # 出力は fingerprint のみ(生の値を印字しない ── 出力自体が transcript へ落ちて再漏洩するため)
        for label, rx in SECRET:
            m = rx.search(line)
            if m and not PLACEHOLDER_VAL.search(m.group(0)):
                g = m.group(0)
                hits['SECRET'].append(f'{f}:{i}  [{label}]  len={len(g)} head={g[:4]}...')
        for m in EMAIL.finditer(line):
            e = m.group(0)
            if not any(ok in e for ok in EMAIL_OK) and 'noreply' not in e:
                local, _, dom = e.partition('@')
                hits['EMAIL'].append(f'{f}:{i}  {local[:2]}***@{dom}')
        for m in HOME.finditer(line):
            name = next((g for g in m.groups() if g), '')
            # 実ユーザ名は英数字系のみ ── placeholder 記法(<名>・…・regex 断片 ([^ 等)を弾く
            if name and re.match(r'^[A-Za-z0-9._-]{2,}$', name) and name not in HOME_OK and not name.startswith('.'):
                hits['HOMEPATH'].append(f'{f}:{i}  {m.group(0).replace(name, name[:1] + "***")}')
        for t in deny_terms:
            if t in line:
                hits['DENY'].append(f'{f}:{i}  <denylist: {t[:1]}***({len(t)})>')

hard = sum(len(hits[k]) for k in ('SECRET', 'EMAIL', 'HOMEPATH', 'DENY'))
warn = len(hits['DATAFILE'])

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
dump('DATAFILE', 'binary データ ── 実/顧客データでないか確認(問題なら .gitignore へ)')

if stale:
    print(f'\n[STALE-SUPPRESSION] `leak-ok` が何も抑制していない行(候補・情報のみ・fail にしない)  ({len(stale)})')
    for h in stale[:25]:
        print('  ' + h)
    if len(stale) > 25:
        print(f'  … 他 {len(stale) - 25} 件')

print()
if hard:
    print(f'GATE: fail (巻き込み危険 {hard} 件 ── 上を redact / placeholder / .gitignore で処置してから commit)')
    if hits['DATAFILE']:
        print('  ※ DATAFILE(warn)も併せて確認')
    print('  .gitignore 追記案(実データ/秘密はローカル退避先を gitignore):')
    for f in hits['DATAFILE'][:10]:
        print(f'    {f}')
    sys.exit(1)
elif warn:
    print(f'GATE: warn (binary データ {warn} 件 ── 実/顧客データでなければ通してよい)')
    sys.exit(0)
else:
    print('GATE: pass (PII/secret/実データの巻き込みなし)')
    sys.exit(0)
PY
rc=$?
rm -f "$flist"
exit $rc
