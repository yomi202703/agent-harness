# Owned paths are derived mechanically

## Scope

Apply d-ah-20261019-012614 and d-ah-20261019-030409. The owner said: 「書く、をmainsessionが決めていること自体がおかしい。これは機械化できる対象だ.」, then 「1作る。 2そもそも最初に満足に与えていないのが間違いに見える.」

Today the main session writes a spec's `## Owned paths` by hand, `todo_v3.py contract` copies it, and `todo_v3.py validate` accepts paths that match no file. On 2026-10-19 the hand-written list for docs/specs/guard-removal.md named three test files that did not exist and left out scripts/new_todo.py, which imports scripts/check_todo.py; the lane had to be closed and reopened.

Finished behaviour:

- `python3 scripts/todo_v3.py owned --spec PATH` prints, one per line, the Owned paths derived from the spec: the repository files the spec's Scope names, plus every tracked file that refers to one of those files (callers, importers, tests and documentation that name it), excluding `docs/decisions/**`, `contracts/**` and archived material.
- Every derived path exists in the repository, except a path the Scope explicitly names as a file to create.
- `python3 scripts/todo_v3.py validate --spec PATH` refuses an Owned path that matches no tracked file unless the Scope names it as a file to create.
- `python3 scripts/todo_v3.py admit` writes the derived paths into the spec's `## Owned paths` instead of taking them from the caller.

## Owned paths

- `scripts/todo_v3.py`
- `docs/specs/todo-v3.md`
- `docs/specs/spec-writing.md`

## Acceptance

`bash -c 'out=$(python3 scripts/todo_v3.py owned --spec docs/specs/guard-removal.md) && echo "$out" | grep -qx scripts/new_todo.py && echo "$out" | grep -qx scripts/check_todo.py && ! echo "$out" | grep -qx tests/test_check_todo.py && ! echo "$out" | grep -q "^docs/decisions/"'`
