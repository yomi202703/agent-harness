# The status line says that its quota percentages are what remains

## Scope

On 2026-10-31 the owner said: 「ワーカー画面の使用量表示では、7 日間の上限の 99% を使っています　という指摘が結構あって、これ実は残り99%なんだけど、こういうのってagentはどうやって認識しているんだ？齟齬をなくすためにはこれを残り、と表示させるようにするべきだと思うが。これもあとでやるtodoとして残しておいて.」

`harness/quota/statusline.py` is the Claude Code status line (`~/.claude/statusline.py` links to it), and it is the line shown at the bottom of every worker screen. Its `fmt_window` prints the remaining percentage of a quota window as a bare number, for example `5h 80% · 7d 99% (3d4h)` and `Codex 7d 99% (3d4h)`. The same line prints the context window as `ctx 50k 25%`, where the percentage is what has been used. An agent reading a worker screen therefore reads the quota number as used, and reports a nearly full 7-day allowance as nearly spent. `harness/quota/agent-quota.py` already prints the remaining value as `99% left`.

When this work is finished, every quota percentage the status line prints for Claude's 5-hour and 7-day windows and for Codex's 7-day window carries the word `left` after the number, for example `7d 99% left (3d4h)`. The number stays the remaining percentage. The placeholder `—` for an unknown value, the reset suffix and the context-window segment are unchanged.

`tests/test_statusline_remaining.py` will be created. It renders the Claude and Codex segments from fixed rate-limit inputs and fails when a quota percentage is printed without `left`.

## Owned paths

- `_dev/sources.md`
- `harness/config/settings.toml`
- `harness/quota/agent-quota.py`
- `harness/quota/governor.py`
- `harness/quota/quota_common.py`
- `harness/quota/statusline.py`
- `scripts/harnessctl.py`
- `tests/test_harnessctl.py`
- `tests/test_statusline_remaining.py`

## Acceptance

`python3 -m pytest -q tests/test_statusline_remaining.py`
