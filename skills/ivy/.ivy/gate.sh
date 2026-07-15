#!/bin/sh
# ivy の green gate(triage_gate.sh が worktree で流す)── 安価な e2e のみ
# (e2e_runtime は実 worktree を作るため重く、gate からは除外)
cd "$(dirname "$0")/.." && node tests/e2e_fake.ts && node tests/guard_fake.ts && node tests/repro_gate_fake.ts && node tests/mutate_gate_fake.ts && node tests/rebake_lint_fake.ts
