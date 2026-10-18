# Human Input Queue: stale owner inputs reach the main session

## Scope

Apply d-ah-20261019-020713. The owner said: 「あとなんで私の判断が残っている方は結構腐っているんだ？これも大問題だな.これはscriptでmainに気づかせるようにするべきだ.」

On 2026-10-19 `python3 scripts/todo_v3.py inputs` listed five pending LANDING inputs. Three concern rows already done (t-ah-20261018-000115, t-ah-20261018-045618, t-ah-20261018-050948): round.py registered one LANDING input per row on an ok verdict, the main session registered another by hand, and landing consumed only the one passed to `integrate.sh --owner-input`. Two are identical inputs for t-ah-20261018-042228. Nothing closes the other pending inputs of a landed row, and nothing tells the main session.

Finished behaviour:

- A pending input whose rows are all done or dropped is detected by a script, and the main session is told about it by that script without asking for it.
- Registering an input is refused while another pending input of the same type exists for any of the same rows, so a duplicate cannot be created. The owner said: 「重複を見つけることはできなさそう」
- Landing a row leaves no pending LANDING input for that row.
- The four stale or duplicate inputs present on 2026-10-19 (three for done rows, one of the two identical inputs for t-ah-20261018-042228) are no longer pending, and their records stay in docs/human-input.jsonl.

## Owned paths

- `scripts/todo_v3.py`
- `harness/farm/integrate.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/config/hooks.toml`
- `docs/human-input.jsonl`

## Acceptance

`bash -c 'test "$(python3 scripts/todo_v3.py inputs | python3 -c "import json,sys; print(len(json.load(sys.stdin)))")" -le 1'`
