#!/bin/sh
# ivy の green gate(triage_gate.sh が worktree で流す)── 安価な e2e のみ
cd "$(dirname "$0")/.." && node tests/e2e_fake.ts
