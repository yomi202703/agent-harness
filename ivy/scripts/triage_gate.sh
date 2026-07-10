#!/bin/sh
# 回収 triage の前段 sensor。usage: sh scripts/triage_gate.sh <worktreePath>
# worktree の .ivy/gate.sh(repo 定義の安価な green gate)を流し、
# GATE: pass|fail(exit N)|none を出力。exit code は gate に追従(none は 0)。

if [ -z "$1" ] || [ ! -d "$1" ]; then
  echo "usage: sh scripts/triage_gate.sh <worktreePath>" >&2
  exit 64
fi

if [ ! -f "$1/.ivy/gate.sh" ]; then
  echo "GATE: none (.ivy/gate.sh 無し)"
  exit 0
fi

out="$(mktemp)"
(cd "$1" && sh .ivy/gate.sh) >"$out" 2>&1
rc=$?

if [ "$rc" -eq 0 ]; then
  echo "GATE: pass"
else
  echo "GATE: fail(exit $rc)"
fi
tail -n 20 "$out"
rm -f "$out"
exit $rc
