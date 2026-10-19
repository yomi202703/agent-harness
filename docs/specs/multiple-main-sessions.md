## Scope

The owner said: 「これは私の勝手なメモだが知識を蓄積するためにはやっぱagent-harnessだけで会話した方が良いよねぇってね.感じた。そこで複数mainを起動して別々の作業をさせるみたいな感じ. mainは1つじゃなくていい」 and then: 「このめもを今度考えるとtodoに残しておいて」

Facts known when this was written (2026-10-19):

- `docs/TODO.jsonl` and `docs/human-input.jsonl` are committed straight to main by whichever session writes them.
- The history rewrite planned in `_dev/explore/history-rewrite/report.md` needs every session that commits to main to be stopped while it runs; during that investigation another session committed to main four times.

Finished behaviour: not settled yet. This row is a note to think about later; the Acceptance stays the placeholder until the owner settles what several main sessions should look like.

## Owned paths

- `docs/human-input.jsonl`
- `docs/specs/controller.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-v3-after-landing.md`
- `scripts/check_repo_shape.py`
- `scripts/todo_v3.py`

## Acceptance

`python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261019-224528`

## Source text

# Several main sessions working in agent-harness at once

## Scope

The owner said: 「これは私の勝手なメモだが知識を蓄積するためにはやっぱagent-harnessだけで会話した方が良いよねぇってね.感じた。そこで複数mainを起動して別々の作業をさせるみたいな感じ. mainは1つじゃなくていい」 and then: 「このめもを今度考えるとtodoに残しておいて」

Facts known when this was written (2026-10-19):

- `docs/TODO.jsonl` and `docs/human-input.jsonl` are committed straight to main by whichever session writes them.
- The history rewrite planned in `_dev/explore/history-rewrite/report.md` needs every session that commits to main to be stopped while it runs; during that investigation another session committed to main four times.

Finished behaviour: not settled yet. This row is a note to think about later; the Acceptance stays the placeholder until the owner settles what several main sessions should look like.

## Owned paths

## Acceptance

## Execution notes
