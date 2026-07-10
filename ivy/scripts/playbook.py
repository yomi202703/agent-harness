#!/usr/bin/env python3
# ivy playbook — genre 作法の必要時開示(Q-lv-playbook 決着 (b) 2026-07-08)。
# lavish-axi の playbook パターンの翻訳: 引数なしで「id + いつ使うか」の索引だけを出し、
# 該当 id を指定した時だけ本文(reference/*.md)を出す ── 全 reference の常時読み込みを避ける token 削減口。
# 使い方:
#   python3 ~/.claude/skills/ivy/scripts/playbook.py            # 索引(1行/id)
#   python3 ~/.claude/skills/ivy/scripts/playbook.py grill      # 該当 doctrine の全文
import os, sys

REF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reference")

PLAYBOOKS = {
    "grill":       ("grill-genre.md",    "決めごとを問いの木にする(gate 先行・履歴つき・推し禁止・settle 凍結)"),
    "logic":       ("logic-genre.md",    "いま動く仕組みを1枚の報告様式にする(実構造・逐語プロンプト・平易語)"),
    "design":      ("design.md",         "読む面の様式ハーネス(template 選び・部品 kit・原則・禁則台帳)── view を焼く前に読む"),
    "poll":        ("poll-mechanism.md", "配信・刺し・watcher/lavish poll・畳み・3点検証(全 genre 共通の仕組み)"),
    "aggregation": ("aggregation.md",    "全 repo の view server を lsof で1画面に寄せる(scan・ポート規約)"),
    "migration":   ("migration.md",      "旧様式の view を報告様式へ1枚ずつ移行する手順"),
    "onboarding":  ("onboarding.md",     "新規 repo を ivy に載せる bootstrap 手順(.ivy 作成→server→初 view→watcher→集約確認)"),
}

def main():
    if len(sys.argv) < 2:
        for pid, (_, use_when) in PLAYBOOKS.items():
            print(f"{pid:12s} {use_when}")
        print("\n該当 id を引数に渡すと本文を出す。複数 genre に跨る作業は該当を全部開く。")
        return 0
    pid = sys.argv[1]
    if pid not in PLAYBOOKS:
        print(f"unknown id: {pid}(有効: {', '.join(PLAYBOOKS)})", file=sys.stderr)
        return 1
    path = os.path.join(REF, PLAYBOOKS[pid][0])
    try:
        sys.stdout.write(open(path, encoding="utf-8").read())
    except OSError as e:
        print(f"読めない: {path}({e})", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
