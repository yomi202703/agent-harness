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

## Execution notes

Lane `owned-derive-1` implements `owned` and admission-time derivation in
`scripts/todo_v3.py`. Scope supplies existing full paths or bare filenames and
explicit creation clauses. Derivation takes one reference step over tracked,
present files, recognizing literal paths, relative links, filenames and Python
imports (including qualified, relative and package imports). Results are sorted
and deduplicated. Decision records, contracts, archive directories and swept
TODO history are excluded. No wildcard ownership is invented when Scope names
no files. New files use explicit clauses such as `Create scripts/new_guard.py`;
negated creation and mere missing-path mentions do not qualify.

Admission replaces an existing Owned paths section or supplies it with missing
execution headings; the CLI no longer accepts `--owned-path`. Complete specs
retain their other sections. Headerless replies supply Scope without
paraphrasing and retain the original under Source text. Explicit validation
checks each ownership glob against tracked files, allowing exact Scope creation
declarations. General spec readers retain their existing structural behavior,
so acceptance, reconciliation and historical migration do not gain an unrelated
whole-queue prerequisite. The current writing and execution docs now describe
derivation before lane opening and reopening for an ownership gap.

The specified Acceptance passes, including through the normal acceptance
adapter. Disposable Git repositories exercised direct references and imports,
relative links, exclusions, missing files, explicit creation, unmatched-path
rejection, admission of complete/partial/headerless replies, source retention
and idempotent admission. The existing governance completion/receipt regression
passed. No permanent tests, TODO changes or decision records were added.

Review round 1 kept the tracked-match check on `validate --spec` only, as
Scope states; whole-queue `validate` had turned red on nine pre-existing
unmatched paths in six specs outside this lane (retired `skills/grill-run/**`,
missing test/manual paths, and `harness/hooks/human_input_stale.py` without a
creation clause), which the controller may correct through their hand-offs.
A headerless reply that already holds a level-two execution heading such as
Acceptance no longer fails admission with a duplicate heading: its headings are
demoted inside the supplied Scope. Acceptance does not authorize landing.

Review round 2: a creation clause qualifies only a path with an alphabetic
extension or an existing parent directory, so option names, subcommands and
versions are not derived or exempted, and a non-relative token is skipped
rather than aborting derivation. A bare filename seeds or matches only when no
other present, non-excluded file shares it, and imports are read only from
Python files. The todo-v3 authority table now gives the Controller mechanical
re-derivation rather than path adjustment; section 10.3 describes historical
v2 migration and is unchanged.

Review round 3: a full path spelled through a checkout directory of this
repository, such as `~/harness/agent-harness/<path>` in the global layer,
now counts as a reference and a Scope name.

Review round 4: derivation also excludes the live queue `docs/TODO.jsonl` and
`_dev/plan/**`, which the Controller writes or v3 keeps unchanged. Rerunning
`admit` on an admitted spec rewrites its derived Owned paths without a new row
or decision, so a corrected hand-off needs no hand edit. Creation clauses no
longer take `write`, and negation counts only directly before the creation
verb. A headerless reply's level-two headings after its own `## Source text`
are demoted too.

Review round 5: a creation verb governs every member of a list after it, as
in `Create scripts/a.py and scripts/b.py`; `cannot` negates it. A root-level
extensionless file to create must be conventional, as `Makefile` or `LICENSE`
are, so prose words are not taken as files. Any repository path, root-level
and dot paths included, counts when spelled through a checkout; a bare
filename does not.

Review round 6: a creation clause qualifies an extension only when a tracked
file already uses it, and a dotted module path such as `harness.farm.spec` is
not a file, so identifiers like `numpy.ndarray` are neither derived nor
exempted. A spelling with no directory, whether a root path, a root module
name or a same-directory relative name, references a seed only when no other
file shares that filename. Section 10.3 of todo-v3.md now has migrated Specs
readmitted for derived ownership instead of narrowed by hand.

Review round 7: a file to create counts toward bare-name uniqueness, so its
bare filename and module name reference it, and an ambiguous root path or
`./` spelling neither seeds nor references. A root module name joins imports
only when unique. `Add` creates only with `new`, `file`, `script` or
`module`; a single line break no longer ends a creation clause, and a root
dotfile such as `.gitignore` may be created. Imports after `;` or a one-line
compound header count. A reply with Non-goals, Owned paths or an empty Scope
but no nonempty Scope is refused rather than read whole as Scope.

Review round 8: a migrated Spec's Scope delegates to its Source text, so
derivation and the creation check read that Source text too, and readmission
narrows a migrated `**` ownership where the text names files; otherwise
admission is refused and the whole-repository lane remains. Readmission that
would change Owned paths is refused while the row has an open lane.

Review round 9: admission fills an empty Owned paths heading in place, keeping
Non-goals and the rest of a complete reply. A colon may introduce created
paths, as in `Create a new file: scripts/new_guard.py` or a bulleted list after
`Create the following files:`. A path with a directory and an alphabetic
extension qualifies for creation even in a new directory; a path declared
`as a directory` does not. Readmission that changes Owned paths records its
reason in Execution notes (todo-v3.md 2.6).

Review round 10: a root path in Scope, such as `README.md`, seeds the root
file even when other files share its filename; elsewhere that spelling stays
ambiguous and references nothing. Readmission replaces only the glob bullets
of Owned paths, keeping prose there such as todo-v3.md's. A copied non-git
rehearsal root, which `queue_lock` supports, derives from the files it holds.
Section 2.3 of todo-v3.md now states the creation rule `created_paths` applies.

Review round 11: an unquoted member of a creation list must be path-like or a
conventional root file, so a prose word cannot carry the verb to a later path.
A file to create spelled through a checkout counts as its repository path, and
a home or absolute path outside every checkout is skipped. Path boundaries are
ASCII, so `scripts/check_todo.pyを変更する` names that file, and
backslash-continued imports count.

Review round 12: `execution_header` requires the derived paths, so no caller
can fall back to an old or empty Owned paths body. A candidate whose Owned
paths literally name an open lane's Spec, as derivation does for a Spec that
mentions a seed, conflicts with that lane; a wildcard such as `docs/specs/**`
still does not.

Review round 13: a checkout is matched by its actual location, absolute or
home-relative, so `/tmp/agent-harness/...` or `~/other/agent-harness/...` is
skipped. A lane whose Owned paths literally name a candidate's Spec conflicts
with it too. A creation list may follow its colon after blank lines, a
`./` spelling is created as its repository path, and only named conventional
root files such as `Makefile` or `LICENSE` qualify, not any capitalized word.

Review round 14: a candidate's own Spec, which derivation lists, is its
notes-only grant and no longer collides with an open lane's covering glob such
as `docs/specs/**`. Section 5.4 of todo-v3.md keeps its rule that no Owner
question is created for an ownership gap (d-ah-20261019-012754 routes it to
the main session). Other Specs that name a seed stay derived, as Scope's
"every tracked file that refers" requires; 2.6 still governs their meaning.

Review round 15: a caller that builds a seed's path from a root expression,
as `"$ROOT/scripts/check_todo.py"`, `$(git rev-parse --show-toplevel)/...`,
`$(dirname "$0")/check_todo.py` or `f"{ROOT}/..."`, now refers to it; a
directory name before the slash still names another file.

Review round 16: readmission, the Controller's re-derivation, no longer needs
`--owner-words`; a new row still does. Readmission replaces annotated path
bullets in Owned paths too. A Scope naming no file is still refused, not given
`**`, and a candidate's own Spec stays its notes grant as an open lane's is.

Review round 17: the lane-validation comment no longer cites hand narrowing
of the contract, which sections 2.6 and 5.4 now revoke; an older contract may
still be narrower, so changed paths must fall within both.

Review round 18: a root expression counts only at the start of a path, so
`skills/{name}/scripts/check_todo.py` names another file, and `$HOME`,
`$TMPDIR` and similar home or temporary prefixes are not the repository root.

Review round 19: a Japanese creation clause counts, as in
`scripts/new_guard.py を新規作成する`, a list joined by `と` or `、` before
`を作成する`, or `新規ファイル:` before the path; a verb negated after it, as
`作成しない` or `作らない`, does not, and `。` ends a clause.

Review round 20: section 10.3 of todo-v3.md again states that a Spec with the
three required headings is kept in place except for replacing Owned paths,
matching section 2.2 and `execution_header`.

Review round 21: a file's own directory resolves a bare sibling name, so a
script importing `_common` or naming `"$(dirname "$0")/_common.py"` refers to
its sibling `_common.py` even when that filename recurs elsewhere.

Review round 22: a variable prefix such as `$ROOT/` or `f"{ROOT}/"` counts as
the repository root only when the same file assigns it from a root expression
(`git rev-parse --show-toplevel`, `dirname`, `pwd`, `__file__` or a checkout
path), so `$SKILL_DIR/scripts/check_todo.py` names another file. Section 2.3
of todo-v3.md now states the sibling and root-variable references.

Review round 23: a `$(...)` prefix or a variable assigned from one resolves
to a directory, counting `dirname`, `__file__`, `.parent`, `parents[k]` and
`..` from the referring file, and a path after it is read relative to that
directory, so `HERE=$(dirname "$0")` in `skills/x/scripts/` makes
`$HERE/scripts/check_todo.py` name another file; levels from another path,
as `$(dirname "$CFG")`, anchor nothing. An extensionless executable with a
Python shebang is read for imports, and `creates`, `creating` and
`introduces` declare a file to create as `create` does.

Review round 24: a literal path after a root expression or variable's
anchor, as `HOOKS="$(dirname "$0")/hooks"` or
`Path(__file__).parents[2] / "scripts"`, now places that variable in the
named subdirectory. The literal-Spec lane conflict of rounds 12 and 13 is
withdrawn: section 5.4 keeps the existing conflict checks, and that rule held
rows unready behind every lane whose Spec merely names a seed; a candidate's
own Spec stays its notes grant (round 14).

Review round 25: a derived file name holding glob syntax is written as a
glob matching it: `*` and `?` as a one-character class, and a bracket,
backslash or backtick, which a bullet cannot spell, as `?`.

Review round 26: lane validation limits another open lane's Spec to
Execution notes changes within the lane's ownership, so a derived reference
to a running Spec grants no edit to its requirements (sections 2.6, 5.4). Readmission that would change a done or dropped row's Spec
is refused, as that row is terminal (section 3.7).

Review round 27: `owned` prints each derived path as the glob `admit`
writes, so a file name holding glob syntax prints escaped, as in Owned paths.

Review round 28: the open-lane Spec gate of round 26 is withdrawn, as
section 9.2 grants only a lane's own Spec notes and section 14.5 bars new
gates; lane validation is again as before this lane, and reviewers judge
another Spec's meaning (section 9.3). Terminal readmission stays refused.

Review round 29: `owned` reads a headerless reply's own words as Scope, as
`admit` does, so it previews the list `admit` writes. Readmission also drops
a replaced bullet's wrapped or indented continuation lines, its annotation.

Review round 30: a reply with nonempty Scope and Acceptance but no Owned
paths heading, the shape spec-writing.md now requests, is kept in place;
admission inserts only the derived Owned paths section before Acceptance
instead of moving the reply, Non-goals included, under Source text (2.2).

Reconciliation 84e883ce3d0b270ad92550d0467b0984835d6988 t-ah-20261019-030433 DONE: Landed owned-derive-1; round 30 ok

