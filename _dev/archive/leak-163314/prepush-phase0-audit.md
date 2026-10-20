# Phase 0 outgoing-history audit

Execution evidence for `t-ah-20261014-163314`, measured on 2026-10-18.
This is a failed scan of a pinned snapshot, not clearance to publish.

## Snapshot and coverage

- Local main: `0778225b23d79f791ff1ee458d1698aaee6b1967`.
- Origin main: `e2322f9dc3c0cff3dc7e0ae3f7f16b93186b2132`.
- Outgoing commits: 1,679.
- Newly published blobs: 4,326 distinct object IDs, under 4,391 distinct
  `(path, blob)` pairs across the outgoing commit trees.
- Of those pairs, 3,147 are absent from the local tip tree; 3,083 blob IDs
  are absent under every name at the tip.

The existing hook already enumerates the reachable object-set difference,
then supplements it with every newly published filename from the outgoing
commits. No scanner change was necessary. Its latest implementation change
is `5e3b5899` (alternate filename coverage).

The live hook's scanner input was captured using a disposable scanner double.
An independent oracle enumerated every outgoing commit with `git ls-tree -r -z`,
united their `(path, blob)` pairs, and excluded object IDs already reachable
from origin main. The captured set matched exactly: 4,391 pairs, zero missing
and zero extra. This checks intermediate and deleted versions independently
of the hook's `rev-list` and raw-log enumeration.

## Live scan

The installed hook and both scanner files were byte-identical to this lane's
versions. The installed scanner was used to retain its machine denylist.
Repository declarations matched the main worktree: the same `.leak-allowhome`,
no root denylist, denyexempt or dataok file, and no common-dir repo denylist.
The deny detector reported one active global term.

The pre-push hook was invoked directly with the pinned ref-update line on
standard input and `LEAK_CHECK_VERBOSE=1`; no push command ran:

```sh
printf '%s\n' \
  'refs/heads/main 0778225b23d79f791ff1ee458d1698aaee6b1967 refs/heads/main e2322f9dc3c0cff3dc7e0ae3f7f16b93186b2132' |
  LEAK_CHECK_VERBOSE=1 sh ~/.agents/skills/leak-check/hooks/pre-push origin unused
```

Result: exit 1, `GATE: fail`, two HOMEPATH findings:

| Historical path | Line | Blob |
| --- | --- | --- |
| `docs/decisions/units/d-ah-20261001-141212.md` | 10 | `d67a9b0c5fc02774d14e339ddc0417781d966019` |
| `docs/decisions/units/d-ah-20261005-130257.md` | 24 | `f29f137f52ba27cc85e0d28685e649162514b1c1` |

No private matched values are reproduced here. These historical decision
blobs are outside this lane's owned paths. Editing only the current files
would leave their older blobs reachable.

The scanner enumerated 4,392 records: 4,391 blob records and one generated
commit-message/identity file. It inspected 4,374 bodies (4,373 from objects,
one generated file); 18 records were reported as binary skips. There was no
object-read failure or working-tree fallback. Enumeration coverage therefore
does not imply full binary content inspection. The existing suppression policy
also remained active (133 marked lines).

## Checks and remaining work

The two existing guards in `skills/leak-check/tests/test_guards.py` passed,
including deleted-history and alternate-filename coverage. No new guard was
added.

The Spec acceptance command exited 1:

```sh
python3 -c 'exit(__import__("subprocess").run(["git","merge-base","--is-ancestor","f8481bbe","origin/main"]).returncode)'
```

Origin main does not contain `f8481bbe`. The controller must handle the
historical findings beyond this lane's ownership. Main advanced during the
audit; the owner needs a fresh scan of the exact final refs before publishing.
The owner retains the initial fast-forward push. This row remains incomplete.
