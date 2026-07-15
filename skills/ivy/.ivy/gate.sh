#!/bin/sh
# ivy の green gate ── 安価な e2e のみ(実サーバ/実 Chrome に依存しないもの)。
# 実サーバ依存の e2e(e2e_monaco / e2e_bottompanel / e2e_tree / e2e_term / e2e_annotate / e2e_watch)は
# :8090 が上がっている前提なので gate 外 ── 手で流す。
# 2026-07-15 の ADE 退役で e2e_fake(ADE core loop)と guard_fake(worker guard)は対象ごと消えた。
cd "$(dirname "$0")/.." && node tests/repro_gate_fake.ts && node tests/mutate_gate_fake.ts && node tests/rebake_lint_fake.ts
