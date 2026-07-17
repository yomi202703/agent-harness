#!/bin/sh
# ivy の green gate ── 安価な e2e のみ(実サーバ/実 Chrome に依存しないもの)。
# 実サーバ依存の e2e(e2e_monaco / e2e_tree / e2e_annotate / e2e_watch)は
# :8090 が上がっている前提なので gate 外 ── 手で流す。
cd "$(dirname "$0")/.." && node tests/repro_gate_fake.ts && node tests/mutate_gate_fake.ts && node tests/rebake_lint_fake.ts && node tests/rebake_date_fake.ts && node tests/residue_lint_fake.ts && python3 tests/search_repro.py && python3 tests/stream_view_repro.py && python3 tests/selfmodel_repro.py && python3 tests/sqlite_repro.py
