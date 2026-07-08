#!/usr/bin/env python3
"""orca の実行系コードを ivy/ade/vendor/ に逐語 vendoring する。

owner 決定 2026-07-08(Q-ade-scope=(b)): orca のコードをそのまま持ち込む。
方針:
- ファイル本文は逐語コピー。唯一の機械変換 = 相対 import 指定子に .ts を付ける
  (Node の native TS 実行は拡張子必須。意味は変えない)。
- shared/runtime-types.ts と shared/types.ts は型連鎖が深すぎるため全文は持ち込まず、
  必要な export ブロックだけを「原文から機械抽出」した shim を書く(抽出も逐語)。
- 実行ごとに PROVENANCE.md を書き直す(orca commit・ファイル一覧・変換規則)。

usage: python3 scripts/vendor_orca.py <orca-clone-path>
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # ivy skill root
DEST = os.path.join(HERE, "ade", "vendor")

# 逐語コピーするファイル(src/ を剥いだ相対パス)
VERBATIM = [
    "main/runtime/orchestration/types.ts",
    "main/runtime/orchestration/db.ts",
    "main/runtime/orchestration/coordinator.ts",
    "main/runtime/orchestration/preamble.ts",
    "main/runtime/orchestration/lifecycle-reconciliation.ts",
    "main/runtime/orchestration/formatter.ts",
    "main/runtime/orchestration/groups.ts",
    "main/sqlite/sync-database.ts",
    "shared/orchestration-task-display.ts",
    "shared/agent-hook-types.ts",
    "shared/agent-hook-endpoint-file.ts",
]

# 原文から抽出して shim を作るもの: (原文パス, 出力パス, 抽出する export 名のリスト)
EXTRACT = [
    (
        "shared/runtime-types.ts",
        "shared/runtime-types.ts",
        ["RuntimeTerminalSummary"],
    ),
    (
        "shared/types.ts",
        "shared/worktree-lineage-types.ts",
        [
            "WorktreeLineageOrigin",
            "WorktreeLineageCaptureConfidence",
            "WorktreeLineageCaptureSource",
            "WorktreeLineageCapture",
            "WorktreeLineage",
            "WorktreeLineageWarningCode",
            "WorktreeLineageWarning",
        ],
    ),
]

REL_IMPORT = re.compile(r"""(from\s+['"])(\.\.?/[^'"]+)(['"])""")


def rewrite_imports(text: str) -> str:
    def fix(m):
        spec = m.group(2)
        if not spec.endswith(".ts"):
            spec += ".ts"
        return m.group(1) + spec + m.group(3)

    return REL_IMPORT.sub(fix, text)


def extract_export_block(src_text: str, name: str) -> str:
    """`export type <name> =` から次の top-level 宣言直前までを逐語で切り出す。"""
    lines = src_text.split("\n")
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"export (type|const) {re.escape(name)}\b", ln):
            start = i
            break
    if start is None:
        raise SystemExit(f"extract: {name} not found")
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if re.match(r"(export |// ─|/\* ─)", lines[j]) and not lines[j].startswith("export }"):
            end = j
            break
    return "\n".join(lines[start:end]).rstrip() + "\n"


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    src_root = os.path.join(os.path.abspath(sys.argv[1]), "src")
    if not os.path.isdir(src_root):
        raise SystemExit(f"not an orca clone (src/ missing): {sys.argv[1]}")

    commit = subprocess.run(
        ["git", "-C", sys.argv[1], "rev-parse", "HEAD"],
        capture_output=True, text=True,
    ).stdout.strip() or "(unknown)"

    copied = []
    for rel in VERBATIM:
        src = os.path.join(src_root, rel)
        dst = os.path.join(DEST, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(src, encoding="utf-8") as f:
            text = f.read()
        with open(dst, "w", encoding="utf-8") as f:
            f.write(rewrite_imports(text))
        copied.append(rel)

    for src_rel, out_rel, names in EXTRACT:
        with open(os.path.join(src_root, src_rel), encoding="utf-8") as f:
            src_text = f.read()
        blocks = [extract_export_block(src_text, n) for n in names]
        header = (
            f"// shim: orca src/{src_rel} から下記 export を逐語抽出(型連鎖が深く全文は持ち込まない)\n"
            f"// 抽出対象: {', '.join(names)}\n\n"
        )
        dst = os.path.join(DEST, out_rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w", encoding="utf-8") as f:
            f.write(header + "\n".join(blocks))
        copied.append(out_rel + " (shim)")

    with open(os.path.join(DEST, "PROVENANCE.md"), "w", encoding="utf-8") as f:
        f.write(
            "# vendor 出自\n\n"
            f"- source: https://github.com/stablyai/orca @ {commit}\n"
            "- 変換: 相対 import 指定子に .ts を付加(Node native TS の拡張子必須要件)。本文は逐語。\n"
            "- shim 2枚のみ抽出(runtime-types / worktree-lineage-types)── 理由は各ファイル冒頭。\n"
            "- 再生成: `python3 scripts/vendor_orca.py <orca-clone>`\n\n"
            + "".join(f"- {c}\n" for c in copied)
        )
    print(f"vendored {len(copied)} files from orca@{commit[:12]} -> {DEST}")


if __name__ == "__main__":
    main()
