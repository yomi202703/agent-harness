# TODO — windows-share

## Active

## Deferred

- Evaluate consolidating with no-mistakes: both are static preflight gates sharing one detect -> confidence-gate (auto-fix / 確信あり(一意) vs ask-user / 要判断(意図依存)) -> verify -> report skeleton, differing only in axis (windows-share = portability/encoding, no-mistakes = correctness/CI). Decide whether to extract a shared gate, fold one into the other, or keep as peers. [trigger: owner revisits skill consolidation, or next substantial edit to either skill]
