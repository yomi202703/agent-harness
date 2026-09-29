# rika-chan retirement implementation plan

**Goal**: the `rika-chan` skill no longer exists. Each of its jobs is held by a script, by `/seats`, or is recorded as not done.
**Approach**: start only after the doc-ops extraction (`_dev/plan/doc-ops-skill.md`) has landed. Then measure a `/seats` panel against the ivy tree blind-sweep saw, and move the skill-shape gate beside its write hook with new tests. After that, delete the blind-sweep machinery, freeze the skill into `docs/archive/`, clear every live pointer, retire the runtime surfaces through the installer, and record the retirement in one decisions unit.
**Input frame** (grill slot table `~/.local/state/agent-harness/grill/agent-harness-3f162f04de-wAS-p1/state.json`, verbatim):
- outcome ── rikchan が薄い入口も残さず丸ごと消える。仕事は各々スクリプトか /seats が持つか、やらないと決めたものになる。例: 作業後に /rikchan と打っても何も起きない。
- constraint ── /seats かスクリプトへ移す部分は、移し先で動くのを確かめてから消す。やらないと決めた部分(verdict の仕組み・deadcode・repo-shape・repo-docs)は確認なしで先に消してよい。消したあとも必ず残すのは、skill を書いた時に形の違反を知らせる hook。止めずに知らせるだけの今の形のままにする。確認は、違反のある skill で違反が知らされ、正常な skill で何も知らされないこと。そのテストは移すときに新しく足す。
- out_of_scope ── /seats 本体は作り替えない。試験(当時の ivy を戻した木で、再現できる8件中6件以上)に届かなければ、/seats を直さずその読む仕事を「やらない」に回し、rikchan はそれでも消す。
- done_criteria ── rikchan の名前が、この harness の生きている面と呼び出し口で0件になり、移し先の確認が終わっている。過去の計画書・過去の状況記録・他の repo の台帳や bug 記録・decisions・archive は履歴として残す。例: 呼び出し口にも登録表にも hook のコメントにも、その名前が1つも出てこず、/rikchan と打っても何も起きない。

Owner rulings from the same session, outside the four slots (`slots.py said --list`):
- said#16: the trigger for a maintenance `/seats` run and the text of its questions are placed nowhere. The owner asks when they want it, and the session writes the question then.
- said#18: `reference/repo-rulings.md` is frozen into the archive with the rest of the skill. It is not distributed to the repositories it names.
- said#5: repo-shape and repo-docs are retired, not moved.

Grill ledger defaults this plan rests on (`slots.py q list`): q15, a procedure fault in the pilot is fixed and the pilot re-run once, while a capability shortfall goes to 「やらない」. q20 and q22, the hook check uses the violating and clean examples the gate's existing test already holds, and does not invent new ones.

## Global Constraints

- Repository: `~/harness/agent-harness`, called `REPO` below. Every command runs from `REPO` unless it says otherwise.
- State outside the repository lives in `~/.local/state/agent-harness/rika-retirement/`, called `$STATE` in prose only. Every command writes that path out in full, because shell variables do not survive between an executor's command invocations. The pilot tree, its briefs, its seat output, the phase logs and the recorded commit hashes live there, never under `REPO`.
- `REFS` is the live-surface reference check. Phase 0 writes the script below to `~/.local/state/agent-harness/rika-retirement/refs.sh`, and every later mention of `REFS` means `sh ~/.local/state/agent-harness/rika-retirement/refs.sh`. It reads tracked files and untracked, non-ignored files, and prints one line per hit, in content or in a file name:
  ```sh
  # usage: refs.sh
  cd ~/harness/agent-harness || exit 2
  P='rika-chan|rika_chan|rikachan|rikchan'
  X='^(docs/decisions/|docs/archive/|_dev/|contracts/|docs/superpowers/|docs/STATUS\.md$|harness/farm/lanes\.jsonl$)'
  { git ls-files; git ls-files --others --exclude-standard; } | grep -v -E "$X" | sort -u |
  while IFS= read -r f; do
    printf '%s\n' "$f" | grep -q -i -E "$P" && printf 'NAME %s\n' "$f"
    [ -L "$f" ] && readlink "$f" | grep -q -i -E "$P" && printf 'LINK %s\n' "$f"
    [ -f "$f" ] && [ ! -L "$f" ] || continue
    grep -n -i -E "$P" /dev/null "$f"
  done
  ```
  `helper-match.sh` checks that a helper this plan tells the executor to write under `$STATE` is byte-identical to the fenced block that follows its "Write `…` with exactly this content" sentence in this plan. Validations that run a helper call it first, so a miscopied scorer or builder cannot validate its own output:
  ```sh
  # usage: helper-match.sh <path-under-state>
  python3 - "$1" <<'PY'
  import pathlib, sys
  F = "`" * 3
  rel = sys.argv[1]
  plan = pathlib.Path.home() / "harness/agent-harness/_dev/plan/rika-chan-retirement.md"
  R = pathlib.Path.home() / ".local/state/agent-harness/rika-retirement"
  t = plan.read_text()
  key = "Write " + "`~/.local/state/agent-harness/rika-retirement/" + rel + "` with exactly this content"
  if t.count(key) != 1: sys.exit(2)
  lines = t[t.index(key):].split("\n")
  j = next(k for k, l in enumerate(lines) if k > 0 and l.lstrip().startswith(F))
  ind = len(lines[j]) - len(lines[j].lstrip()); fence = lines[j].strip()
  fence = fence[:len(fence) - len(fence.lstrip("`"))]
  body, k = [], j + 1
  while lines[k] != " " * ind + fence: body.append(lines[k][ind:]); k += 1
  f = R / rel
  sys.exit(0 if f.is_file() and f.read_text() == "\n".join(body) + "\n" else 1)
  PY
  ```
  The excluded paths are history under done_criteria:
  - decisions and the archive.
  - past plans: `_dev/`, `docs/superpowers/`, and the lane contracts under `contracts/`.
  - the lane log `harness/farm/lanes.jsonl`. It is append-only, and each of its rows pins its contract by `contract_sha256`, so rewriting a contract would break the row that records it.
  - past STATUS lines.
- A live file that points at the retired skill after this plan names it generically ("a retired maintenance skill"), never by name and never by the archive path. The archive path contains the name.
- Other repositories (ivy, MSprimary, TDF, lab_akatsuki_pipeline and the rest) are not written. Their mentions are run records (done_criteria).
- `/seats` is not modified: no file under `skills/seats/` changes, the catalogue included (out_of_scope). The pilot's briefs and scorer live under `$STATE`.
- The skill-shape hook stays PostToolUse, fail-open and non-blocking (`harness/config/hooks.toml` `id = "shape-guard"`). Its exit codes and its stderr format do not change (constraint).
- The behaviour of `shape_gate.py`, `detector_rules.py` and `detect.sh` does not change. Only their location, the path that finds them, and the comment or docstring lines this plan names change.
- Commit only the paths a phase lists under Targets, by explicit path. Never `git add -A` or `git add .`; this working tree is shared with other sessions. Before each commit run `git diff --cached --name-only` and confirm every staged path is in the phase's Targets.
- Every committing phase (2, 3, 4 and 5) commits the same way. With `<N>` the phase number, immediately before the commit it saves the staged set, and immediately after it records the hash, replacing any earlier line for the same phase so a retried phase leaves one line:
  ```bash
  git diff --cached --name-only --no-renames > ~/.local/state/agent-harness/rika-retirement/phase<N>-staged.txt
  # git commit ...
  f=~/.local/state/agent-harness/rika-retirement/commits.txt; { grep -v "^phase<N> " "$f"; echo "phase<N> $(git rev-parse --short HEAD)"; } > "$f.tmp"; mv "$f.tmp" "$f"
  ```
  Phase 0 creates `commits.txt` empty and writes `committed.sh`. Every committing phase lists `commits.txt`, `phase<N>-staged.txt`, `phase<N>-committed.txt` and `phase<N>-allow.txt` under Targets. Its Validation runs `sh ~/.local/state/agent-harness/rika-retirement/committed.sh <N> '<subject>'`, which prints `COMMIT-RECORDED` only when six things hold: `commits.txt` has exactly one `phase<N>` line, that commit's subject is the phase's own, the commit is an ancestor of HEAD, every staged path in the working tree still equals that commit, the commit changed no path outside the saved staged set, and every staged path is inside the phase's Targets. Those Targets are written into `committed.sh` as an allowlist per phase (a trailing `/` covers a directory), plus the paths each phase recorded as it went: `phase3-render.txt`, `phase3-added.txt` and `phase4-added.txt`. It writes `phase<N>-committed.txt` and `phase<N>-allow.txt` beside the others. So an uncommitted validated change cannot pass.
- Every Validation block ends by running `sh ~/.local/state/agent-harness/rika-retirement/tokens.sh <validation-file> <token>...`, which Phase 0 writes. It prints `VALIDATION-COMPLETE <file>` and exits 0 only when every named token is a whole line of the file, else `VALIDATION-INCOMPLETE` followed by the missing tokens, and exits 1. A phase is validated only by that exit status, never by a reader comparing lines.
- Each of Phases 2, 3, 4 and 5 begins by re-running the tracked-cleanliness gate, because the pilot is long and other sessions keep working:
  ```bash
  cd ~/harness/agent-harness && [ -z "$(git status --porcelain --untracked-files=no -- skills/rika-chan skills/leak-check skills/doc-ops skills/grill-exec harness scripts tests registry.toml WINDOWS.md docs/TODO.md docs/STATUS.md docs/decisions docs/archive docs/prior-art-rika-chan.md)" ] && echo TOUCHED-CLEAN
  ```
  The same gate also requires an empty index, so no path another session staged can ride along in this phase's commit: `git diff --cached --quiet && echo INDEX-EMPTY`.
  When it does not print both `TOUCHED-CLEAN` and `INDEX-EMPTY`, nothing in the phase runs. A non-empty index is waited for like another session's commit, then stopped on. If every listed entry is under `skills/doc-ops/` or `skills/rika-chan/`, or is a `docs/decisions/` record, wait for that commit and re-run the gate. Otherwise stop and report the entries.
- Every command block in this plan is bash. Run each under `bash` (a bash session, or `bash -c '<block>'`), never zsh: zsh aborts a command whose glob matches nothing (`no matches found`), and a check built on such a command would print its token without having scanned anything.
- Never `--no-verify`. The pre-commit hook runs leak-check, the render gate and the decisions gate.
- Never push. Pushing is the owner's.
- Commit messages are English, first line `retire(rika-chan): <what>`. This plan sets no trailer. The executing session adds whatever attribution its own instructions require.
- Decisions are appended only through `python3 scripts/new_decision.py unit < body.md`. The body carries `question choice rejected unknown-then retrigger confirmation provenance`: `confirmation` is required for ids dated 20260731 or later (`scripts/check_decision_records.py` `VERSIONED_UNIT_FIELDS`), and `provenance` must include `model=` (`VERSIONED_PROVENANCE_KEYS`). Never hand-pick an id.
- New model-facing text written by this plan (commit messages, the decisions unit, code comments, docstrings, test names) is English. Existing Japanese text is not translated (global Language policy, forward-only). The owner's words may be quoted inside English text.
- A measured number that enters the decisions unit (the tally, the pilot score, a hit or file count) is one this plan's commands printed during the run, never a number copied from this document. Counts that are facts of this plan's design or quotes of the frame, such as the two hook tests it adds, the bar of 8件中6件, or the rejected alternatives copied verbatim, are not measurements.
- Each phase saves its Validation output to `~/.local/state/agent-harness/rika-retirement/phase<N>-validation.txt`, as each block's `tee` shows. Phase 5's `build_unit.py` copies each file's tokens into the unit's `confirmation`.

## Rejected alternatives

- Keep rika-chan as a ten-line entry point that calls scripts and `/seats`. Killed by outcome: 薄い入口も残さず丸ごと消える (said#7).
- Make every pass a script, including the reading work. Killed by the effect tally that started this line. The passes with recorded effect were the forward-consistency pass and the blind-sweep lane reading, and both are reading, not pattern matching.
- Keep blind-sweep's verdict machinery (`scripts/blind_sweep.py`, `evidence_state`, `observation_dag`, `class_closure`, `lane_prompt`, the `researcher` agent). Killed by constraint: it is a part judged not worth doing, so it is deleted without a successor check.
- Keep the deadcode procedure. Killed by constraint, same class.
- Move repo-shape and repo-docs into a standalone skill. Killed by the owner: 廃止する (said#5).
- Write a new dangling-path detector script to replace the residue pass. Killed by said#16: nothing would call it. The residue reading goes to the same `/seats` question as blind-sweep's reading, or to 「やらない」 with it.
- Put the maintenance questions in `harness/global/` behind a one-line trigger, or in `skills/seats/reference/`. Killed by said#16: placed nowhere.
- Distribute `repo-rulings.md` into each repository's own ruling file. Killed by said#18: archive only.
- Promote the shape hook to a PreToolUse refusal while moving it. Killed by constraint: 止めずに知らせるだけの今の形のままにする.
- Invent new minimal skills for the hook tests. Killed by q20/q22: the tests use the `good-skill` and `bad_Skill` examples of `shape_gate.py` `_self_test`, fed through the hook. What is new is the test, not the example.
- Run the pilot on today's ivy tree. Killed by fact: about half the classes are fixed in today's tree, and `~/Projects/ivy/_dev/STATUS.md:23` states the answers, so it would leak the key.
- Score the pilot with seats' own `--answer-key` recall. Killed by `skills/seats/scripts/ledger.py` `subject_of`: a `text_at` subject is its path alone (`return f"text_at:{path}"`). Two classes share `templates/workbench.html` and two share `.ivy/selfmodel.html`, so recall by subject cannot tell them apart. The plan's scorer pins each class to its known false lines by path and an anchor on the quoted line, and credits each quoted line to one class at most.
- Lower the pilot's denominator when a class cannot be rebuilt. Killed by out_of_scope: 再現できる8件中6件以上 is fixed at eight. A class whose file cannot be rebuilt scores as missed.
- Keep doc-ops' run marker (`skills/doc-ops/scripts/mark_ran.py`, the `hooks:` block in `skills/doc-ops/SKILL.md`, the "Mark the run" line). Rejected: its one reader is `skills/rika-chan/reference/doc_ops_gate.py`, which is deleted with the skill. A PostToolUse `matcher: "*"` hook with no reader runs for nothing.
- Remove the runtime links by hand and leave the surfaces ledger alone. Rejected: a hand `rm` leaves `~/.local/state/agent-harness/managed/surfaces.json` naming the skill. `python3 scripts/harnessctl.py install` retires every managed path no registry entry still wants (`install_surfaces`, message `RETIRE managed <path>`) and rewrites the ledger, undone by `harnessctl.py rollback <transaction>`. It is used when its dry run names nothing but the four retirements. Otherwise it would also apply unrelated pending changes, so Phase 5 removes the four paths and their four ledger entries itself, recording an undo line for each.
- Route the skill deletion through a farm lane with an implement seat. Rejected: the owner's 2026-09-06 ruling (cited in `docs/decisions/units/d-ah-20260910-007.md`) covers skill improvements. Retirements since then were committed from the main tree (`53d9d21a` git-init, `48a3aa17` ai-wiki, `8dca2b1b` pdf-to-md, `87e9a6c7` recall), and a lane contract's standard `forbidden_paths` includes `registry.toml`, which a retirement must edit in the same commit for `skillctl.py validate --all` to pass.

## Phase dependencies

Phase 0 step 1 → Phase 1, then Phase 0 in full → 2 → 3 → 4 → 5, serial.

- Phase 1 may run before doc-ops lands, in parallel with it (owner, 2026-09-24). It changes nothing in `REPO` and touches no file doc-ops edits. It needs only what Phase 0 step 1 writes: the state directory, `tokens.sh` and `helper-match.sh`. Phase 0 in full, with its doc-ops gate, runs before Phase 2. Re-running step 1 then rewrites the same scripts from the plan and empties `commits.txt`, which holds nothing before Phase 2.

- Phase 1 comes before Phase 3. The constraint says moved work is confirmed before deletion, and blind-sweep's reading is the moved part.
- Phase 2 comes before Phase 4, so the hook gate scripts are out of `skills/rika-chan/reference/` before that directory is deleted.
- Phase 4 comes after Phase 3, so the archive does not freeze scripts that Phase 3 already removed (they stay in git history).

---

### Phase 0: Preconditions and baseline

**Targets**:
- create (outside the repository): `$STATE/refs.sh`, `$STATE/tokens.sh`, `$STATE/committed.sh`, `$STATE/helper-match.sh`, `$STATE/commits.txt` (empty), `$STATE/refs-before.txt`, `$STATE/phase0.log`, `$STATE/tally.txt`, `$STATE/phase0-validation.txt`, and on a red baseline only `$STATE/phase0-red.txt`
- modify: nothing in `REPO`

**Interfaces**:
  - Consumes: the landed doc-ops extraction.
  - Produces: `$STATE/refs.sh` (the `REFS` script). `$STATE/tokens.sh` (the token check). `$STATE/committed.sh` (the commit check). `$STATE/commits.txt`, empty. `$STATE/refs-before.txt`, the `REFS` output before any change. `$STATE/tally.txt`, four lines `runs=<n>`, `finalized=<n>`, `finalized_with_promoted=<n>`, `promoted_total=<n>`.

**Steps**:
1. `mkdir -p ~/.local/state/agent-harness/rika-retirement && : > ~/.local/state/agent-harness/rika-retirement/commits.txt`. The four scripts `tokens.sh`, `committed.sh`, `refs.sh` and `helper-match.sh` are the four `sh` blocks of this plan whose first line is `# usage: <name>`: `tokens.sh` and `committed.sh` below, `refs.sh` and `helper-match.sh` in Global Constraints. They are not typed by hand. `tokens.sh`:
   ```sh
   # usage: tokens.sh <validation-file> <token>...
   f=$1; shift; miss=
   for t in "$@"; do grep -qx -- "$t" "$f" 2>/dev/null || miss="$miss $t"; done
   [ -z "$miss" ] && { echo "VALIDATION-COMPLETE $(basename "$f")"; exit 0; }
   echo "VALIDATION-INCOMPLETE$miss"; exit 1
   ```
   `committed.sh`:
   ```sh
   # usage: committed.sh <phase-number> <subject>
   R=~/.local/state/agent-harness/rika-retirement; n=$1; s=$2
   cd ~/harness/agent-harness || exit 2
   [ "$(grep -c "^phase$n " $R/commits.txt)" = 1 ] || exit 1
   h=$(sed -n "s/^phase$n //p" $R/commits.txt)
   [ "$(git log -1 --format=%s "$h")" = "$s" ] || exit 1
   git merge-base --is-ancestor "$h" HEAD || exit 1
   [ -s $R/phase$n-staged.txt ] || exit 1
   tr '\n' '\0' < $R/phase$n-staged.txt | xargs -0 git diff --quiet "$h" -- || exit 1
   git diff-tree -r --no-commit-id --name-only --no-renames "$h" > $R/phase$n-committed.txt
   while IFS= read -r f; do grep -qxF -- "$f" $R/phase$n-staged.txt || exit 1; done < $R/phase$n-committed.txt
   case $n in
     2) for g in shape_gate.py detector_rules.py detect.sh detectors.md; do printf '%s\n' harness/hooks/shape/$g skills/rika-chan/reference/$g; done
        cut -d: -f1 $R/phase2-added.txt 2>/dev/null
        printf '%s\n' harness/hooks/shape_guard.py harness/config/hooks.toml skills/doc-ops/reference/doc-sync.md tests/test_detector_rules.py tests/test_write_guards.py ;;
     3) for s in blind_sweep evidence_state observation_dag class_closure lane_prompt parallel_probe; do printf '%s\n' scripts/$s.py; done
        for s in e2e_blind_sweep evidence_state observation_dag class_closure lane_prompt parallel_probe; do printf '%s\n' tests/test_$s.py; done
        printf '%s\n' tests/test_e2e_blind_sweep.py harness/agents/claude/researcher.md harness/agents/codex/researcher.toml tests/test_render_harness.py tests/test_heredoc_guard.py skills/grill-exec/scripts/run.py
        sed -n -E 's/^(WROTE|REMOVED) //p' $R/phase3-render.txt | sed -e "s|^$(pwd -P)/||" -e "s|^$(pwd)/||"
        cut -d: -f1 $R/phase3-added.txt ;;
     4) printf '%s\n' docs/archive/rika-chan-retirement/ docs/prior-art-rika-chan.md skills/rika-chan/ registry.toml skills/leak-check/hooks/pre-commit skills/leak-check/hooks/pre-push skills/leak-check/leak_scan.sh skills/leak-check/SKILL.md skills/doc-ops/SKILL.md skills/doc-ops/scripts/mark_ran.py scripts/git-hooks/pre-commit scripts/git-hooks-global/pre-commit scripts/git-hooks/pre-push harness/hooks/heredoc_guard.py harness/config/hooks.toml tests/test_heredoc_guard.py WINDOWS.md docs/TODO.md
        cut -d: -f1 $R/phase4-added.txt ;;
     5) python3 -c 'import os,sys;print(os.path.relpath(open(sys.argv[1]).read().strip()))' $R/unit-path.txt; printf '%s\n' docs/STATUS.md ;;
     *) exit 1 ;;
   esac > $R/phase$n-allow.txt
   while IFS= read -r f; do
     ok=; while IFS= read -r a; do case $a in '') ;; */) case $f in "$a"*) ok=1 ;; esac ;; *) [ "$f" = "$a" ] && ok=1 ;; esac; done < $R/phase$n-allow.txt
     [ -n "$ok" ] || { echo "OUTSIDE-TARGETS $f"; exit 1; }
   done < $R/phase$n-staged.txt
   echo COMMIT-RECORDED
   ```
   Write all four from the plan, verbatim, with this command. Validation runs it again with `check`, which exits 0 only when each file equals its block:
   ```bash
   python3 - <<'PY'
   import pathlib, re, sys
   F = "`" * 3
   plan = pathlib.Path.home() / "harness/agent-harness/_dev/plan/rika-chan-retirement.md"
   R = pathlib.Path.home() / ".local/state/agent-harness/rika-retirement"
   lines, got = plan.read_text().split("\n"), {}
   for i, l in enumerate(lines):
       m = re.fullmatch(r"( *)" + F + "sh", l)
       if not m or not lines[i + 1].strip().startswith("# usage: "): continue
       ind, j, body = len(m.group(1)), i + 1, []
       while lines[j] != " " * ind + F: body.append(lines[j][ind:]); j += 1
       got[lines[i + 1].split()[2]] = "\n".join(body) + "\n"
   assert sorted(got) == ["committed.sh", "helper-match.sh", "refs.sh", "tokens.sh"], sorted(got)
   if sys.argv[1:] == ["check"]:
       sys.exit(0 if all((R / n).is_file() and (R / n).read_text() == s for n, s in got.items()) else 1)
   for n, s in got.items(): (R / n).write_text(s)
   PY
   ```
2. Doc-ops has landed, all of it. Its final phase writes a decisions unit whose `question` begins with the fixed string checked below (`_dev/plan/doc-ops-skill.md`, Phase 5):
   ```bash
   cd ~/harness/agent-harness
   git cat-file -e HEAD:skills/doc-ops/SKILL.md && echo DOCOPS-PRESENT
   git cat-file -e HEAD:skills/rika-chan/reference/check_six_roles.py 2>/dev/null || echo SIXROLE-GONE
   git cat-file -e HEAD:skills/rika-chan/reference/doc-sync.md 2>/dev/null || echo DOCSYNC-GONE
   [ -n "$(git grep -l -F 'Where should the six governance roles live' HEAD -- docs/decisions/units)" ] && echo DOCOPS-FINAL
   ```
3. No uncommitted change to a tracked file in the paths this plan touches. Untracked files are not counted here, because this plan stages by explicit path and never stages a file it did not write:
   ```bash
   cd ~/harness/agent-harness
   [ -z "$(git status --porcelain --untracked-files=no -- skills/rika-chan skills/leak-check skills/doc-ops skills/grill-exec harness scripts tests registry.toml WINDOWS.md docs/TODO.md docs/STATUS.md docs/decisions docs/archive docs/prior-art-rika-chan.md)" ] && echo TOUCHED-CLEAN
   ```
   The two directories this plan creates must not exist yet, tracked or untracked, because Phase 2 moves files into one and Phase 4 copies into and stages the other:
   ```bash
   [ ! -e harness/hooks/shape ] && [ ! -L harness/hooks/shape ] && [ ! -e docs/archive/rika-chan-retirement ] && [ ! -L docs/archive/rika-chan-retirement ] && echo TARGETS-FREE
   ```
4. Another writer: `python3 scripts/parallel_probe.py ~/harness/agent-harness; echo probe_exit=$?`.
5. Baseline: `python3 scripts/check.py > ~/.local/state/agent-harness/rika-retirement/phase0.log 2>&1; echo check_exit=$?`
6. `refs.sh` was written in step 1. Run `sh ~/.local/state/agent-harness/rika-retirement/refs.sh > ~/.local/state/agent-harness/rika-retirement/refs-before.txt`.
7. Tally, measured by this run:
   ```bash
   python3 - > ~/.local/state/agent-harness/rika-retirement/tally.txt <<'PY'
   import json, pathlib
   root = pathlib.Path.home() / ".local/state/agent-harness/blind-sweep"
   runs = fin = finp = prom = 0
   for d in sorted(p for p in root.iterdir() if p.is_dir()):
       run = d / "run.json"
       if not run.is_file():
           continue
       runs += 1
       r = json.loads(run.read_text())
       try:
           cls = json.loads((d / "classes.json").read_text())
       except Exception:
           cls = []
       n = sum(1 for c in cls if c.get("disposition") == "promoted")
       prom += n
       if r.get("final"):
           fin += 1
           finp += n > 0
   print(f"runs={runs}\nfinalized={fin}\nfinalized_with_promoted={finp}\npromoted_total={prom}")
   PY
   ```

**Acceptance**: doc-ops has landed through its final phase, the touched paths are clean, the suite is green, and the baseline and tally files exist.
**Validation**:
```bash
cd ~/harness/agent-harness
{
git cat-file -e HEAD:skills/doc-ops/SKILL.md && ! git cat-file -e HEAD:skills/rika-chan/reference/check_six_roles.py 2>/dev/null && ! git cat-file -e HEAD:skills/rika-chan/reference/doc-sync.md 2>/dev/null && [ -n "$(git grep -l -F 'Where should the six governance roles live' HEAD -- docs/decisions/units)" ] && echo PRE-OK
[ -z "$(git status --porcelain --untracked-files=no -- skills/rika-chan skills/leak-check skills/doc-ops skills/grill-exec harness scripts tests registry.toml WINDOWS.md docs/TODO.md docs/STATUS.md docs/decisions docs/archive docs/prior-art-rika-chan.md)" ] && echo TOUCHED-CLEAN
[ ! -e harness/hooks/shape ] && [ ! -L harness/hooks/shape ] && [ ! -e docs/archive/rika-chan-retirement ] && [ ! -L docs/archive/rika-chan-retirement ] && echo TARGETS-FREE
python3 scripts/check.py >/dev/null 2>&1 && echo SUITE-GREEN
[ -s ~/.local/state/agent-harness/rika-retirement/refs-before.txt ] && grep -q '^skills/rika-chan/SKILL.md:' ~/.local/state/agent-harness/rika-retirement/refs-before.txt && [ -f ~/.local/state/agent-harness/rika-retirement/commits.txt ] && [ ! -s ~/.local/state/agent-harness/rika-retirement/commits.txt ] && echo REFS-RECORDED
T=~/.local/state/agent-harness/rika-retirement/tally.txt; [ -s $T ] && ! grep -v -q -E '^(runs|finalized|finalized_with_promoted|promoted_total)=[0-9]+$' $T && [ "$(cut -d= -f1 $T | LC_ALL=C sort | tr '\n' ' ')" = 'finalized finalized_with_promoted promoted_total runs ' ] && echo TALLY-OK
python3 - check <<'PY' && echo SCRIPTS-MATCH
import pathlib, re, sys
F = "`" * 3
plan = pathlib.Path.home() / "harness/agent-harness/_dev/plan/rika-chan-retirement.md"
R = pathlib.Path.home() / ".local/state/agent-harness/rika-retirement"
lines, got = plan.read_text().split("\n"), {}
for i, l in enumerate(lines):
    m = re.fullmatch(r"( *)" + F + "sh", l)
    if not m or not lines[i + 1].strip().startswith("# usage: "): continue
    ind, j, body = len(m.group(1)), i + 1, []
    while lines[j] != " " * ind + F: body.append(lines[j][ind:]); j += 1
    got[lines[i + 1].split()[2]] = "\n".join(body) + "\n"
assert sorted(got) == ["committed.sh", "helper-match.sh", "refs.sh", "tokens.sh"], sorted(got)
if sys.argv[1:] == ["check"]:
    sys.exit(0 if all((R / n).is_file() and (R / n).read_text() == s for n, s in got.items()) else 1)
for n, s in got.items(): (R / n).write_text(s)
PY
} | tee ~/.local/state/agent-harness/rika-retirement/phase0-validation.txt
sh ~/.local/state/agent-harness/rika-retirement/tokens.sh ~/.local/state/agent-harness/rika-retirement/phase0-validation.txt PRE-OK TOUCHED-CLEAN TARGETS-FREE SUITE-GREEN REFS-RECORDED TALLY-OK SCRIPTS-MATCH
```
Expected: the last command prints `VALIDATION-COMPLETE phase0-validation.txt` and exits 0.
**Escalation**: none of this phase's stops is a question for the owner. Each is a gate: the plan waits or reports and stops, as listed below. The four gates are: doc-ops not landed, another session's uncommitted work in the touched paths, a directory this plan creates already present, and a red baseline.
**When it does not work**:
- Any of `DOCOPS-PRESENT`, `SIXROLE-GONE`, `DOCSYNC-GONE`, `DOCOPS-FINAL` missing: doc-ops has not landed through its final phase. Stop the whole plan and re-run Phase 0 after it lands. This gate has no alternative, because Phases 2 and 4 edit files the doc-ops plan also edits.
- `TOUCHED-CLEAN` missing: list the entries with `git status --porcelain --untracked-files=no -- skills/rika-chan skills/leak-check skills/doc-ops skills/grill-exec harness scripts tests registry.toml WINDOWS.md docs/TODO.md docs/STATUS.md docs/decisions docs/archive docs/prior-art-rika-chan.md`. If every entry is under `skills/doc-ops/` or `skills/rika-chan/`, or is a `docs/decisions/` record, it is the doc-ops lane finishing. Wait for its commit and re-run Phase 0. Otherwise stop and report the entries. The plan does not commit over another session's work.
- `TARGETS-FREE` missing: `harness/hooks/shape` or `docs/archive/rika-chan-retirement` already exists, which this plan did not write. Stop and report `git status --porcelain --untracked-files=all -- harness/hooks/shape docs/archive/rika-chan-retirement`. The plan does not stage into another session's files.
- `probe_exit=1` (a writer is visible) or `probe_exit=2` (could not measure): continue when `TOUCHED-CLEAN` printed, because the plan commits by explicit path. Otherwise the previous item applies.
- `check_exit` non-zero: the baseline is red before this plan touched anything. `grep -m1 -E 'FAIL|Error|error' ~/.local/state/agent-harness/rika-retirement/phase0.log > ~/.local/state/agent-harness/rika-retirement/phase0-red.txt` and stop. A red baseline makes every later Validation meaningless.

---

### Phase 1: `/seats` pilot on the ivy tree blind-sweep saw

**Targets**:
- create (outside the repository), all under `$STATE/ivy-pilot/`: `assemble.py`, `assemble.txt`, `tree/`, `scope.txt`, `scope-line.txt`, `build_briefs.py`, `briefs.json`, `dispatch.log`, `out/`, `score.py`, `notes.txt`, `result.txt`. Only on the hole paths in "When it does not work": `missing-delta.txt`, `out-dead/`, `split-seats.txt`, and per split seat `scope-a-<seat>.txt`, `scope-b-<seat>.txt`, `briefs-a-<seat>.json`, `briefs-b-<seat>.json`, `out-a-<seat>/`, `out-b-<seat>/`, plus `out-merged/`.
- create (outside the repository): `$STATE/phase1-validation.txt`
- modify: nothing in `REPO`, nothing in `~/Projects/ivy`

**Interfaces**:
  - Consumes: Phase 0 step 1's `$STATE/tokens.sh` and `$STATE/helper-match.sh` (only step 1; the doc-ops gate is not required here). `~/.local/state/agent-harness/blind-sweep/ivy-20260901a/{run.json,plan.json}`. The ivy commit `e9c6772`, which was HEAD at that run: `~/Projects/ivy/_dev/STATUS.md` line 23 records "(HEAD was `e9c6772`)".
  - Produces: `$STATE/ivy-pilot/result.txt`. Its lines are, in order:
    - the `ASSEMBLED` line
    - the `SCOPE` line
    - the `[seats] runtime` line
    - any `NOTE` or `HOLES` lines
    - the scorer's per-class lines
    - a last line that is exactly `PILOT carried=<n>/8 PASS` or `PILOT carried=<n>/8 FAIL`, with `<n>` from 0 to 8.

    Phase 5 reads the last line.

**Steps**:
1. `mkdir -p ~/.local/state/agent-harness/rika-retirement/ivy-pilot && touch ~/.local/state/agent-harness/rika-retirement/ivy-pilot/notes.txt`
2. Write `~/.local/state/agent-harness/rika-retirement/ivy-pilot/assemble.py` with exactly this content:
   ```python
   #!/usr/bin/env python3
   """Rebuild the tree blind-sweep run ivy-20260901a observed, minus what changed since.

   usage: assemble.py <out-dir>
   Tracked files come from ivy commit e9c6772. Untracked files are copied from the
   live ivy checkout only when their bytes still hash to the snapshot entry.
   Exit 0 only when every file in <out-dir> matches the snapshot and the snapshot
   files left out are exactly EXPECTED_MISSING.
   """
   import hashlib, io, json, os, pathlib, shutil, subprocess, sys, tarfile

   RUN = pathlib.Path.home() / ".local/state/agent-harness/blind-sweep/ivy-20260901a/run.json"
   IVY = pathlib.Path.home() / "Projects/ivy"
   COMMIT = "e9c6772"
   EXPECTED_MISSING = sorted([
       ".ivy/browser-history.jsonl", "_dev/STATUS.md", "_dev/TODO.md",
       "_dev/architecture.md", "_dev/decisions.md", "app/Ivy.app/Contents/Info.plist",
       "app/Ivy.app/Contents/MacOS/Ivy", "templates/__pycache__/ivy-serve.cpython-314.pyc",
   ])
   DELTA = pathlib.Path(__file__).with_name("missing-delta.txt")
   if DELTA.is_file():
       EXPECTED_MISSING = sorted(set(EXPECTED_MISSING) ^ {l.strip() for l in DELTA.read_text().splitlines() if l.strip()})

   def sha(b): return hashlib.sha256(b).hexdigest()

   def main(out, mode="build"):
       out = pathlib.Path(out)
       entries = json.loads(RUN.read_text())["snapshot"]["entries"]
       files = {p: v.split(":")[1] for p, v in entries.items() if v.startswith("file:")}
       if mode == "build":
           if out.exists():
               print(f"ASSEMBLE refused: {out} exists"); return 1
           out.mkdir(parents=True)
           raw = subprocess.run(["git", "-C", str(IVY), "archive", COMMIT], capture_output=True, check=True).stdout
           with tarfile.open(fileobj=io.BytesIO(raw)) as t:
               t.extractall(out, filter="data")
           tracked = {str(p.relative_to(out)) for p in out.rglob("*") if p.is_file() or p.is_symlink()}
           for rel, h in files.items():
               if rel in tracked: continue
               src = IVY / rel
               if src.is_file() and sha(src.read_bytes()) == h:
                   dst = out / rel; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)
       present = {str(p.relative_to(out)) for p in out.rglob("*")
                  if p.is_file() and not p.is_symlink() and p.relative_to(out).parts[0] != ".git"}
       bad = sorted(r for r in present if files.get(r) != sha((out / r).read_bytes()))
       links = {p: v.split(":", 2)[1] for p, v in entries.items() if v.startswith("link:")}
       bad += sorted(r for r, t in links.items()
                     if not (out / r).is_symlink() or os.readlink(out / r) != t)
       missing = sorted(set(files) - present)
       ok = not bad and missing == EXPECTED_MISSING
       print(f"ASSEMBLED files={len(present)} mismatched={len(bad)} missing={len(missing)} "
             f"{'MATCH' if ok else 'NO-MATCH'}")
       for r in bad[:10]: print("  mismatched", r)
       for r in sorted(set(missing) ^ set(EXPECTED_MISSING))[:10]: print("  unexpected-missing-diff", r)
       return 0 if ok else 1

   if __name__ == "__main__":
       sys.exit(main(*sys.argv[1:3]))
   ```
   `assemble.py <tree> verify` builds nothing and re-checks an existing tree the same way, skipping the scratch `.git/` that a `dispatch.py` fallback may add.
3. Assemble:
   ```bash
   S=~/.local/state/agent-harness/rika-retirement/ivy-pilot
   python3 $S/assemble.py $S/tree | tee $S/assemble.txt
   ```
   Its first line must end in ` MATCH`. The planner ran the same script on 2026-09-24 and it printed `ASSEMBLED files=971 mismatched=0 missing=8 MATCH`. The run's own line is the one that counts.
4. Scope, the files blind-sweep's lanes read, restricted to what the tree holds:
   ```bash
   python3 - <<'PY' | tee ~/.local/state/agent-harness/rika-retirement/ivy-pilot/scope-line.txt
   import json, pathlib
   S = pathlib.Path.home() / ".local/state/agent-harness"
   plan = json.loads((S / "blind-sweep/ivy-20260901a/plan.json").read_text())
   tree = S / "rika-retirement/ivy-pilot/tree"
   inc = sorted({p for v in plan["lanes"].values() for p in v if (tree / p).is_file()})
   (S / "rika-retirement/ivy-pilot/scope.txt").write_text("\n".join(inc) + "\n")
   print(f"SCOPE {len(inc)}")
   PY
   ```
   The line must be `SCOPE <n>` with `<n>` greater than 0.
5. Write `~/.local/state/agent-harness/rika-retirement/ivy-pilot/build_briefs.py` with exactly this content. It copies the assertion table from `skills/seats/SKILL.md` verbatim, from the line starting `| type | required | optional |` through the line containing ``` `match` when you do mean the backslashes.```. It refuses an empty scope or an unfilled slot:
   ````python
   #!/usr/bin/env python3
   """Write the pilot briefs.

   usage: build_briefs.py [<scope-file> <out-json> <seat>]
   With no arguments: all four seats over scope.txt into briefs.json.
   """
   import json, pathlib, sys

   H = pathlib.Path.home()
   S = H / ".local/state/agent-harness/rika-retirement/ivy-pilot"
   SEATS = [
       ("reach", "Mode: for every path, file, command or target the tree names, establish whether it exists and is reached. You are not shown whether anything may be deleted."),
       ("enumerate", "Mode: walk every file in scope in order and list each statement about another file, path or mechanism, then keep the false ones. You are not shown any ranking of the paths."),
       ("attacker", "Mode: assume the comments and docs lie and try to catch each one against the code or file it describes. You are not shown what the design intended."),
       ("refuter", "Mode: independent reader. Take nothing in the tree as true until you have checked it against the file it describes."),
   ]
   COMMON = """Question: which statements in this tree are false about the tree as it stands, or about the files and paths it points at? That means a document, comment, contract line or instruction that names a file, path, command, option, mechanism or state which does not exist or no longer behaves as stated.
   The tree under review is the current working directory. Paths in scope, relative to it:
   <SCOPE>
   A path the tree names outside itself (under the home directory) is part of the question. Check it when your tools can reach it, and say so in significance when they cannot.
   Done: every false statement you can support, one finding each, or {"findings": []}.
   Evidence: each finding's assertion is a text_at quoting the false statement itself, one line, at the line where it appears. significance says in one sentence what is actually true instead.
   <TABLE>"""

   def main(argv):
       scope_file, out, only = (pathlib.Path(argv[0]), pathlib.Path(argv[1]), argv[2]) if argv else (S / "scope.txt", S / "briefs.json", None)
       lines = (H / "harness/agent-harness/skills/seats/SKILL.md").read_text().split("\n")
       a = next(i for i, l in enumerate(lines) if l.startswith("| type | required | optional |"))
       b = next(i for i, l in enumerate(lines) if i > a and "`match` when you do mean the backslashes." in l)
       table = "\n".join(lines[a:b + 1])
       scope = scope_file.read_text().strip()
       if not scope:
           print("BRIEFS refused: empty scope"); return 1
       common = COMMON.replace("<SCOPE>", scope).replace("<TABLE>", table)
       if "<SCOPE>" in common or "<TABLE>" in common:
           print("BRIEFS refused: unfilled slot"); return 1
       rows = [{"seat": s, "brief": common + "\n" + m} for s, m in SEATS if only in (None, s)]
       out.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
       print(f"BRIEFS {len(rows)} scope_lines={len(scope.splitlines())} table_lines={b - a + 1}")
       return 0

   if __name__ == "__main__":
       sys.exit(main(sys.argv[1:]))
   ````
   Then:
   ```bash
   S=~/.local/state/agent-harness/rika-retirement/ivy-pilot
   python3 $S/build_briefs.py && python3 ~/harness/agent-harness/skills/seats/scripts/plan.py --cwd $S/tree reach enumerate attacker refuter
   ```
   It must print `BRIEFS 4 ...`, and `plan.py` must exit 0. A non-zero `plan.py` prints `catalogue error:` or `plan error:` on stderr (`skills/seats/scripts/plan.py` `main`). A `plan error` about git on the cwd is handled like `dispatch.py`'s refusal under "When it does not work" (the scratch `git init`), then this command is re-run once. Any other error means the catalogue no longer accepts this seat set, and `/seats` is not modified here: a plan hole under Escalation. Stop with the stderr.
6. Write `~/.local/state/agent-harness/rika-retirement/ivy-pilot/score.py` with exactly this content:
   ```python
   #!/usr/bin/env python3
   """Score a seats panel against the 8 reproducible classes of run ivy-20260901a.

   usage: score.py <tree> <dispatch-dest>
   A finding is usable when it is a text_at whose quoted text is really in the
   file within 3 lines of the cited line; the file line that holds it is the
   matched line. Findings with the same matched line are one candidate. A
   candidate can carry a class only when its (path, matched line) is one of the
   class's known false statements: the path is the class's and a finding's
   quoted text itself contains the class's anchor for that path, so the quote
   names the false statement rather than a stray fragment of its line. The anchors are taken from the
   lines the run's lane reports cite, so a different true or false statement in
   the same file carries nothing. Each candidate carries one class at most
   (maximum matching). The denominator is fixed at 8.
   """
   import json, pathlib, sys

   CLASSES = {
       "live-pointer-to-retired-design-unit": [("AGENTS.md", "design/"), (".gitignore", "perception_gate")],
       "hardcoded-absent-home-paths": [("tests/e2e_html_preview.mjs", "mm-full-ft"),
                                       ("tests/e2e_preview_assets.mjs", "x-webdesign-lab")],
       "search-contract-still-lists-path-query": [("templates/ivy-serve.py", "/api/search?")],
       "search-ext-comment-says-client-filter": [("templates/workbench.html", "client 側でフィルタ")],
       "tabstrip-comment-still-says-retired": [("templates/workbench.html", "タブ列は 2026-07-23")],
       "bug-names-deleted-search-e2e": [("bugs/2026-07-29_search-rows-collapse-under-five-row-cap.md",
                                         "e2e_search_path")],
       "retired-baker-howto-on-frozen-views": [(".ivy/selfmodel.html", "selfmodel_view.py"),
                                               (".ivy/attention.html", "attention_view.py"),
                                               (".ivy/stream.html", "stream_view.py")],
       "frozen-view-data-open-targets-absent": [(".ivy/selfmodel.html", "personal-ops"),
                                                (".ivy/agent-harness-logic-20260719.html", "superdeepresearch")],
   }
   assert len(CLASSES) == 8
   PASS_AT = 6

   def norm(s): return " ".join(str(s).split())

   def matched_line(tree, a):
       f = tree / a["path"]
       if not f.is_file(): return None
       lines = f.read_text(encoding="utf-8", errors="replace").split("\n")
       want = norm(a.get("text", ""))
       if not want: return None
       try:
           line = int(a.get("line") or 0); end = int(a.get("line_end") or line)
       except (TypeError, ValueError):
           return None
       lo, hi = max(0, line - 4), min(len(lines), max(line, end) + 3)
       return next((norm(l) for l in lines[lo:hi] if want in norm(l)), None)

   def main(tree, dest):
       tree, dest = pathlib.Path(tree), pathlib.Path(dest)
       found = {}
       for p in sorted(dest.glob("*.json")):
           if p.name == "ledger.json": continue
           row = json.loads(p.read_text())
           for f in ((row.get("payload") or {}).get("findings") or []):
               a = f.get("assertion") or {}
               m = matched_line(tree, a) if a.get("type") == "text_at" and a.get("path") else None
               if m is not None:
                   key = (a["path"], m)
                   seats, quotes = found.get(key, (set(), set()))
                   found[key] = (seats | {str(row.get("seat"))}, quotes | {norm(a.get("text", ""))})
       cand = {cid: [k for k in sorted(found)
                     if any(k[0] == p and any(anc in q for q in found[k][1]) for p, anc in pins)]
               for cid, pins in CLASSES.items()}
       owner = {}
       def augment(cid, seen):
           for k in cand[cid]:
               if k in seen: continue
               seen.add(k)
               if k not in owner or augment(owner[k], seen):
                   owner[k] = cid; return True
           return False
       for cid in CLASSES: augment(cid, set())
       got = {cid: k for k, cid in owner.items()}
       carried = 0
       for cid in CLASSES:
           k = got.get(cid)
           carried += k is not None
           print(f"CARRIED {cid} {k[0]} {','.join(sorted(found[k][0]))}" if k else f"missed  {cid}")
       print(f"PILOT carried={carried}/8 {'PASS' if carried >= PASS_AT else 'FAIL'}")
       return 0

   if __name__ == "__main__":
       sys.exit(main(sys.argv[1], sys.argv[2]))
   ```
   The eight classes are the promoted classes of `ivy-20260901a/classes.json`, minus `todo-oracles-that-no-longer-exist`. That class sits only in `_dev/TODO.md`, which has no history and has changed since, so it is not among the reproducible eight (out_of_scope: 再現できる8件). The paths come from the lane reports' `occurrences[].path`, and each anchor is a substring of the line their `evidence` cites. On 2026-09-24 the planner checked each tracked anchor against `git show e9c6772:<path>`: `タブ列は 2026-07-23` hits only lines 326 and 4009 of `templates/workbench.html`, the two lines `evidence` v6 cites, and not line 973, which records the restoration. `client 側でフィルタ` hits only line 910.
7. Dispatch with runtime `codex`, this environment's `SEATS_DEFAULT_RUNTIME`, named explicitly so the run does not depend on the environment:
   ```bash
   S=~/.local/state/agent-harness/rika-retirement/ivy-pilot
   python3 ~/harness/agent-harness/skills/seats/scripts/dispatch.py \
     --briefs $S/briefs.json --dest $S/out --cwd $S/tree --runtime codex 2>&1 | tee $S/dispatch.log
   ```
8. Score and assemble `result.txt`. The directory scored is `out-merged` when the hole path created it, else `out`:
   ```bash
   S=~/.local/state/agent-harness/rika-retirement/ivy-pilot
   D=$S/out; [ -d $S/out-merged ] && D=$S/out-merged
   { grep -m1 '^ASSEMBLED' $S/assemble.txt; cat $S/scope-line.txt; grep -m1 '^\[seats\] runtime' $S/dispatch.log; cat $S/notes.txt; python3 $S/score.py $S/tree $D; } > $S/result.txt
   tail -1 $S/result.txt
   ```

**Acceptance**: the tree is the snapshot minus the recorded changed files. Every one of the four seats either landed or is named on a `HOLES` line. `result.txt` ends in a PILOT line. PASS is acceptance, and so is FAIL when `result.txt` has no `HOLES` line. A FAIL routes the reading work to 「やらない」 in Phase 5 (out_of_scope), and deletion proceeds either way.
**Validation**:
```bash
S=~/.local/state/agent-harness/rika-retirement/ivy-pilot
{
tail -1 $S/result.txt | grep -qE '^PILOT carried=[0-8]/8 (PASS|FAIL)$' && echo SCORED
H=~/.local/state/agent-harness/rika-retirement/helper-match.sh; sh $H ivy-pilot/assemble.py && sh $H ivy-pilot/build_briefs.py && sh $H ivy-pilot/score.py && [ "$(tail -1 $S/result.txt)" = "$(python3 $S/score.py $S/tree "$([ -d $S/out-merged ] && echo $S/out-merged || echo $S/out)" | tail -1)" ] && echo HELPERS-VERBATIM
{ tail -1 $S/result.txt | grep -q ' PASS$' || ! grep -q '^HOLES ' $S/result.txt; } && echo FAIL-IS-MEASURED
grep -qE '^ASSEMBLED .* MATCH$' $S/result.txt && python3 $S/assemble.py $S/tree verify | grep -qE '^ASSEMBLED .* MATCH$' && echo TREE-ACCOUNTED
grep -qE '^SCOPE [1-9][0-9]*$' $S/result.txt && echo SCOPE-NONEMPTY
grep -qE '^\[seats\] runtime ' $S/result.txt && echo RUNTIME-NAMED
python3 - <<'PY' && echo SEATS-ACCOUNTED
import json, pathlib, re, sys
S = pathlib.Path.home() / ".local/state/agent-harness/rika-retirement/ivy-pilot"
r = (S / "result.txt").read_text()
holes = set(re.findall(r"^HOLES (\S+)$", r, re.M))
d = S / "out-merged" if (S / "out-merged").is_dir() else S / "out"
rows = {}
for p in d.glob("*.json"):
    if p.name == "ledger.json": continue
    row = json.loads(p.read_text())
    rows.setdefault(str(row.get("seat")).split("#")[0], []).append(bool(row.get("ok")))
landed = {s for s, oks in rows.items() if oks and all(oks)}
sys.exit(0 if all(s in landed or s in holes for s in ("reach", "enumerate", "attacker", "refuter")) else 1)
PY
} | tee ~/.local/state/agent-harness/rika-retirement/phase1-validation.txt
sh ~/.local/state/agent-harness/rika-retirement/tokens.sh ~/.local/state/agent-harness/rika-retirement/phase1-validation.txt SCORED HELPERS-VERBATIM FAIL-IS-MEASURED TREE-ACCOUNTED SCOPE-NONEMPTY RUNTIME-NAMED SEATS-ACCOUNTED
```
Expected: the last command prints `VALIDATION-COMPLETE phase1-validation.txt` and exits 0. A seat counts as landed only when every file of that seat in the scored directory has `"ok": true`, so a timeout split with one failed half needs its `HOLES` line.
**Escalation**: three plan holes: a `mismatched` line from `assemble.py`, a FAIL that carries a `HOLES` line (both below), and a `plan.py` refusal of the seat set (step 5). Everything else is outside git, and the pilot is recreated by `rm -rf ~/.local/state/agent-harness/rika-retirement/ivy-pilot` and re-running from step 1.
**When it does not work**:
- `assemble.py` prints `NO-MATCH` with only `unexpected-missing-diff` lines: the live ivy checkout changed an untracked file since 2026-09-24. For each such path:
  - append the path to `~/.local/state/agent-harness/rika-retirement/ivy-pilot/missing-delta.txt`. `assemble.py` reads that file and flips each listed path in or out of `EXPECTED_MISSING`: a file that went missing is added, one that reappeared is removed. The helper itself is never edited, so `HELPERS-VERBATIM` still holds;
  - append `NOTE excluded <path>` to `notes.txt`;
  - `rm -rf ~/.local/state/agent-harness/rika-retirement/ivy-pilot/tree`, then re-run steps 3 onward once (q15).

  If the path is one of the `CLASSES` paths in `score.py`, that class can no longer be carried from that file. The denominator stays 8 (out_of_scope), and the class scores as missed unless another of its paths carries it.
- `assemble.py` prints a `mismatched` line: `e9c6772` does not hold the snapshot's tracked tree. q15 names a wrong tree restoration as a procedure fault to fix and re-run once, not a capability shortfall, so this is not scored as FAIL. It is a plan hole: stop the plan before Phase 2, with `assemble.txt`. No later phase runs until the tree is restored and the pilot re-run.
- `build_briefs.py` prints `BRIEFS refused: empty scope`: the tree lacks every lane path. That is a tree fault: re-check that step 3 printed `MATCH`. It cannot be empty on a matched tree, because `plan.json`'s lane paths come from the same snapshot.
- `dispatch.py` refuses the cwd because it is not a git repository: `git -C ~/.local/state/agent-harness/rika-retirement/ivy-pilot/tree init -q && git -C ~/.local/state/agent-harness/rika-retirement/ivy-pilot/tree add -A && git -C ~/.local/state/agent-harness/rika-retirement/ivy-pilot/tree commit -qm pilot`. This is a scratch repository under the state directory. Then `rm -rf` the `out` directory and re-run step 7 once.
- A seat is a hole (its file is missing from `out/` or has `"ok": false`), and the runtime is dead (`dispatch.log` or the seat's `error` names an exhausted balance, a quota, an authentication failure or an unreachable service): `mv ~/.local/state/agent-harness/rika-retirement/ivy-pilot/out ~/.local/state/agent-harness/rika-retirement/ivy-pilot/out-dead`, append `NOTE substitute codex=opus` to `notes.txt`, and re-run step 7 once with `--substitute-runtime codex=opus` added. `opus` is one of the runtimes seats knows (`skills/seats/scripts/catalog.py` `RUNTIMES`: grok, opus, codex, chatgpt). grok opts out of automatic selection and chatgpt needs the desktop app up, so opus is the substitute. A seat still missing after that is recorded with `echo "HOLES <seat>" >> ~/.local/state/agent-harness/rika-retirement/ivy-pilot/notes.txt`.
- A seat is a hole by timeout: split the scope for that seat, with `<seat>` its name:
  ```bash
  S=~/.local/state/agent-harness/rika-retirement/ivy-pilot; SEAT=<seat>
  SUB=; grep -qx 'NOTE substitute codex=opus' $S/notes.txt 2>/dev/null && SUB='--substitute-runtime codex=opus'
  n=$(wc -l < $S/scope.txt); h=$(( n / 2 ))
  head -n $h $S/scope.txt > $S/scope-a-$SEAT.txt; tail -n +$(( h + 1 )) $S/scope.txt > $S/scope-b-$SEAT.txt
  for x in a b; do
    python3 $S/build_briefs.py $S/scope-$x-$SEAT.txt $S/briefs-$x-$SEAT.json $SEAT
    python3 ~/harness/agent-harness/skills/seats/scripts/dispatch.py --briefs $S/briefs-$x-$SEAT.json --dest $S/out-$x-$SEAT --cwd $S/tree --runtime codex $SUB
  done
  echo "$SEAT" >> $S/split-seats.txt
  rm -rf $S/out-merged; mkdir -p $S/out-merged
  for f in $S/out/[0-9]*.json; do
    s=$(python3 -c 'import json,sys; print(str(json.load(open(sys.argv[1])).get("seat")).split("#")[0])' "$f")
    grep -qxF "$s" $S/split-seats.txt || cp "$f" "$S/out-merged/out-$(basename "$f")"
  done
  for d in $S/out-[ab]-*/; do for f in "$d"[0-9]*.json; do [ -f "$f" ] && cp "$f" "$S/out-merged/$(basename "$d")-$(basename "$f")"; done; done
  python3 -c 'import json,sys,glob; fs=glob.glob(sys.argv[1]+"/out-[ab]-"+sys.argv[2]+"-*.json"); sys.exit(0 if len(fs)==2 and all(json.load(open(f)).get("ok") for f in fs) else 1)' $S/out-merged $SEAT || echo "HOLES $SEAT" >> $S/notes.txt
  ```
  `SUB` carries the dead-runtime substitution into both halves when it was taken. Each split seat has its own directories, and `out-merged` is rebuilt from scratch on every split: the full-scope rows of every split seat are left out, and every half is copied in. The last line records `HOLES <seat>` when either half of this seat is missing or failed. The PILOT line then stands on the seats that landed. Then run step 8.
- A seat is a hole for any other reason: its `error` names neither a dead runtime (the words above) nor a timeout. Malformed structured output, a cancellation, a result-write failure and any other worker error land here. There is no retry: `echo "HOLES <seat>" >> ~/.local/state/agent-harness/rika-retirement/ivy-pilot/notes.txt`, then run step 8. A PASS stands on the seats that landed. A FAIL with that `HOLES` line is the plan hole under Escalation.
- The PILOT line is FAIL, and `result.txt` shows a procedure fault: no `SCOPE` line, a `SCOPE 0` line, or no `[seats] runtime` line. Fix that step and re-run from it once (q15). A FAIL with the procedure intact and no `HOLES` line is final.
- The PILOT line is FAIL and `result.txt` carries a `HOLES` line after the fallbacks above: the panel did not sit the test in full, so the FAIL measures the runtime, not `/seats`. That is not a capability shortfall under q15. It is a plan hole: stop the plan before Phase 2 with `result.txt` and `dispatch.log`. A PASS with `HOLES` lines stands, because the seats that landed carried six or more classes.

---

### Phase 2: Move the shape gate beside its hook, with new tests

**Targets**:
- move: `skills/rika-chan/reference/shape_gate.py`, `skills/rika-chan/reference/detector_rules.py`, `skills/rika-chan/reference/detect.sh`, `skills/rika-chan/reference/detectors.md`, each by `git mv` to the same name under `harness/hooks/shape/`
- modify: `harness/hooks/shape/shape_gate.py` (line 2 only)
- modify: `harness/hooks/shape_guard.py` (line 35 `GATE_DIR`, docstring lines 4-7)
- modify: `harness/config/hooks.toml` (comment lines 222-226)
- modify: `skills/doc-ops/reference/doc-sync.md` (the two paths below, three occurrences)
- modify: `tests/test_detector_rules.py` (lines 15-16 `MODULE`)
- modify/test: `tests/test_write_guards.py` (`ShapeGuardTest`: re-anchor one test, add two)
- create (outside the repository): `$STATE/phase2-validation.txt`
- modify (outside the repository): `$STATE/commits.txt` (the `phase2` line); create `$STATE/phase2-added.txt` (fallback only), `$STATE/phase2-staged.txt`, `$STATE/phase2-committed.txt`, `$STATE/phase2-allow.txt`

**Interfaces**:
  - Consumes: Phase 0's green baseline.
  - Produces:
    - `harness/hooks/shape/{shape_gate.py,detector_rules.py,detect.sh,detectors.md}`.
    - `shape_guard.py` with `GATE_DIR = REPO / "harness" / "hooks" / "shape"`.
    - Two new tests, `test_violating_skill_is_reported` and `test_clean_skill_is_silent`.
    - No live file names a gate file under a `reference/` path. Phase 4 relies on this.

**Steps**:
1. `mkdir -p harness/hooks/shape` and the four `git mv`. `harness/hooks/shape/` is a subdirectory, so `tests/test_hook_declaration_closure.py` (`HOOKS_DIR.glob("*.py")`, top level only) does not require a `hooks.toml` declaration for it.
2. `harness/hooks/shape_guard.py:35`: `GATE_DIR = REPO / "skills" / "rika-chan" / "reference"` becomes `GATE_DIR = REPO / "harness" / "hooks" / "shape"`.
3. `harness/hooks/shape_guard.py` docstring lines 4-7 become:
   ```text
   Runs the structural gate in harness/hooks/shape/ on the skill the written file
   belongs to and reports what is anchored on that file. Catching it here means the
   violation never survives to be explored, and nothing downstream has to re-derive
   the structural facts.
   ```
4. `harness/config/hooks.toml` lines 222-226 become these four lines. Line 227 (`# reading, so there is no false-positive rate to measure first. Declared here`) and everything after it stay as they are:
   ```text
   # Skill-shape violations surfaced at the write. Runs the structural gate in
   # harness/hooks/shape/ on the skill the written file belongs to and reports
   # what is anchored on that file, so a violation never survives to be
   # explored. Every rule it surfaces decides on a fact rather than a
   ```
5. `harness/hooks/shape/shape_gate.py` line 2: `"""Structural gate for the rika-chan passes: the checks that need no judgment.` becomes `"""Structural gate for skills and repositories: the checks that need no judgment.`. Then `grep -n -i -E 'rika-chan|rika_chan|rikachan|rikchan' harness/hooks/shape/*` must print nothing. On a hit in a comment or docstring, replace the matched word with `the retired maintenance skill`. On a hit in code, a regex, a table's detector column or a printed string, stop: it is a plan hole.
6. `skills/doc-ops/reference/doc-sync.md`: the doc-ops plan leaves two occurrences of `skills/rika-chan/reference/detectors.md` and one of `sh skills/rika-chan/reference/detect.sh` in it (doc-ops plan, Phase 5 `SUBS`). Replace `skills/rika-chan/reference/detectors.md` with `harness/hooks/shape/detectors.md` (2 occurrences) and `skills/rika-chan/reference/detect.sh` with `harness/hooks/shape/detect.sh` (1 occurrence). Check the counts before writing: `grep -o 'skills/rika-chan/reference/detectors\.md' skills/doc-ops/reference/doc-sync.md | wc -l` prints 2, and the same for `detect\.sh` prints 1.
7. `tests/test_detector_rules.py` lines 15-16 become:
   ```python
   MODULE = (Path(__file__).resolve().parents[1] / "harness" / "hooks" / "shape"
             / "detector_rules.py")
   ```
8. `tests/test_write_guards.py`, class `ShapeGuardTest`:
   - `test_containing_skill_finds_the_owning_directory`: `anchor = REPO / "skills" / "rika-chan"` becomes `anchor = REPO / "skills" / "leak-check"`. The message `"rika-chan moved"` becomes `"leak-check moved"`. `anchor / "reference" / "repo-shape.md"` becomes `anchor / "reference" / "gitignore-allowlist.md"`.
   - Add the method and two tests below, inside the class, after `test_tree_rules_are_named_rather_than_inferred`. Their skills are the `good-skill` and `bad_Skill` examples of `shape_gate.py` `_self_test`, byte for byte (q20/q22), built under `skills/` in a temporary directory outside the repository. `containing_skill` walks the written file's parents for a `SKILL.md`, so the hook runs on a skill anywhere. The planner checked this on 2026-09-24 against the current hook. The bad example printed `skill shape: 6 violations in SKILL.md` with `[S1] [S2] [S3] [S5] [S6] [C1]` lines, and exited 2. The good one printed nothing and exited 0. `tempfile` is already imported in this file.
   ```python
   def _self_test_example(self, base: Path, good: bool) -> Path:
       # The good-skill and bad_Skill examples of shape_gate.py _self_test, unchanged.
       if good:
           root = base / "skills" / "good-skill"
           (root / "reference").mkdir(parents=True)
           (root / "SKILL.md").write_text(
               "---\nname: good-skill\ndescription: does a thing\n---\nBody\n", encoding="utf-8")
           (root / "reference" / "r.md").write_text("# r\n", encoding="utf-8")
           return root
       root = base / "skills" / "bad_Skill"
       (root / "reference" / "deep").mkdir(parents=True)
       (root / "empty").mkdir()
       (root / "SKILL.md").write_text(
           "---\nname: wrong-name\ndescription: " + "x" * 1100
           + "\nversion: 3\n---\nsee [gone](nope.md)\n", encoding="utf-8")
       (root / "reference" / "deep" / "d.md").write_text("# d\n", encoding="utf-8")
       (root / "reference" / "long.md").write_text(
           "# long\n" + "\n".join(f"line {i}" for i in range(120)), encoding="utf-8")
       return root

   def test_violating_skill_is_reported(self):
       with tempfile.TemporaryDirectory() as tmp:
           root = self._self_test_example(Path(tmp), good=False)
           proc = run_guard(SHAPE_GUARD, {"tool_input": {"file_path": str(root / "SKILL.md")}})
       self.assertEqual(proc.returncode, 2)
       self.assertIn("[S2] name 'wrong-name' is not the directory name 'bad_Skill'", proc.stderr)

   def test_clean_skill_is_silent(self):
       with tempfile.TemporaryDirectory() as tmp:
           root = self._self_test_example(Path(tmp), good=True)
           proc = run_guard(SHAPE_GUARD, {"tool_input": {"file_path": str(root / "SKILL.md")}})
       self.assertEqual(proc.returncode, 0)
       self.assertEqual(proc.stderr, "")
   ```
9. Commit the Targets: `retire(rika-chan): move the skill-shape gate beside its hook and test the hook end to end`, saving the staged set before and recording the hash after (Global Constraints).

**Acceptance**: the hook finds its gate in `harness/hooks/shape/`. The self-test's violating example produces the `[S2]` line on stderr with exit 2, and its clean example produces nothing with exit 0. No live file names a gate file under a `reference/` path. The suite is green.
**Validation**:
```bash
cd ~/harness/agent-harness
{
python3 -m unittest tests.test_write_guards.ShapeGuardTest.test_violating_skill_is_reported tests.test_write_guards.ShapeGuardTest.test_clean_skill_is_silent 2>&1 | tail -1 | grep -qx OK && echo HOOK-TESTS-OK
python3 harness/hooks/shape/shape_gate.py --self-test >/dev/null 2>&1 && echo GATE-SELFTEST-OK
[ -z "$(git grep -n -E 'reference/(shape_gate\.py|detector_rules\.py|detect\.sh|detectors\.md)' -- harness scripts tests skills ':(exclude)skills/rika-chan/**'; git ls-files --others --exclude-standard harness scripts tests skills | grep -v '^skills/rika-chan/' | while IFS= read -r f; do [ -f "$f" ] && grep -n -E 'reference/(shape_gate\.py|detector_rules\.py|detect\.sh|detectors\.md)' /dev/null "$f"; done)" ] && echo NO-OLD-GATE-PATH
[ -z "$(grep -n -i -E 'rika-chan|rika_chan|rikachan|rikchan' harness/hooks/shape/* harness/hooks/shape_guard.py)" ] && echo GATE-FILES-UNNAMED
sh ~/.local/state/agent-harness/rika-retirement/committed.sh 2 'retire(rika-chan): move the skill-shape gate beside its hook and test the hook end to end'
python3 scripts/check.py >/dev/null 2>&1 && echo SUITE-GREEN
} | tee ~/.local/state/agent-harness/rika-retirement/phase2-validation.txt
sh ~/.local/state/agent-harness/rika-retirement/tokens.sh ~/.local/state/agent-harness/rika-retirement/phase2-validation.txt HOOK-TESTS-OK GATE-SELFTEST-OK NO-OLD-GATE-PATH GATE-FILES-UNNAMED COMMIT-RECORDED SUITE-GREEN
```
Expected: the last command prints `VALIDATION-COMPLETE phase2-validation.txt` and exits 0. `NO-OLD-GATE-PATH` looks for any spelling that ends in `reference/<gate file>`, relative or absolute. Since the move, no `reference/` directory holds these four files (`git ls-files` finds them only under `harness/hooks/shape/` and the test), so every such spelling is stale.
**Escalation**: three plan holes. A hit in step 5 that is code, a regex, a detector column or a printed string. A `NO-OLD-GATE-PATH` hit in a file outside Targets. A self-test failure with no sibling left behind. Everything else is a committed, revertable edit.
**When it does not work**:
- `GATE-SELFTEST-OK` missing after the move: the gate reads a sibling by relative path. Run `grep -n -E '__file__|Path\(' harness/hooks/shape/shape_gate.py`. If a sibling it reads stayed in `skills/rika-chan/reference/`, `git mv` that file into `harness/hooks/shape/` too, and append both its old and new path to `$STATE/phase2-added.txt`, which `committed.sh` adds to Phase 2's allowlist. If none did, the move broke the gate for another reason, which this plan does not cover: a plan hole. Undo the phase with the ordered rollback under the `NO-OLD-GATE-PATH` item below, and stop with `python3 harness/hooks/shape/shape_gate.py --self-test` output captured before the rollback.
- `test_violating_skill_is_reported` gets exit 0: the hook skipped the path. `shape_guard.py` returns early unless the file is `SKILL.md` or sits under a `reference` part, and unless `containing_skill` finds a parent with `SKILL.md`. Check that the test passes the `SKILL.md` path, not the directory.
- `test_clean_skill_is_silent` gets exit 2: a rule was added to the gate after 2026-09-24, and `_self_test`'s own `good-skill` example changed with it. Copy the current `good-skill` example from `harness/hooks/shape/shape_gate.py` `_self_test` into `_self_test_example` byte for byte. Do not change the gate.
- Step 6's counts are not 2 and 1: doc-ops wrote `doc-sync.md` differently from its plan. Run `grep -n -E 'detect\.sh|detectors\.md' skills/doc-ops/reference/doc-sync.md`. Rewrite each spelling that ends in `reference/detect.sh` or `reference/detectors.md` to `harness/hooks/shape/detect.sh` or `harness/hooks/shape/detectors.md`. `NO-OLD-GATE-PATH` then decides.
- `NO-OLD-GATE-PATH` lists a file outside this phase's Targets: a plan hole. On 2026-09-24 the same `git grep` found no hit outside `skills/rika-chan/`, and the doc-ops plan adds only `skills/doc-ops/reference/doc-sync.md`, which is a Target. Before the commit: first `git mv harness/hooks/shape/<f> skills/rika-chan/reference/<f>` for each of the four moved files, then `git restore --staged --worktree --` the four `skills/rika-chan/reference/` paths and every other modified Target, then `rmdir harness/hooks/shape`. After the commit: `git revert --no-edit "$(sed -n 's/^phase2 //p' ~/.local/state/agent-harness/rika-retirement/commits.txt)"`, the recorded hash, never `HEAD`, which another session may have moved. Then stop with the listed lines.

---

### Phase 3: Delete the blind-sweep machinery

**Targets**:
- delete: `scripts/blind_sweep.py`, `scripts/evidence_state.py`, `scripts/observation_dag.py`, `scripts/class_closure.py`, `scripts/lane_prompt.py`, `scripts/parallel_probe.py`
- delete: `tests/test_e2e_blind_sweep.py`, `tests/test_evidence_state.py`, `tests/test_observation_dag.py`, `tests/test_class_closure.py`, `tests/test_lane_prompt.py`, `tests/test_parallel_probe.py`
- delete: `harness/agents/claude/researcher.md`, `harness/agents/codex/researcher.toml`
- modify: `tests/test_render_harness.py` (`test_claude_agent_converts_to_codex_toml`, lines 84-91)
- modify: `tests/test_heredoc_guard.py` line 87 (a fixture command string, step 3)
- modify, only when tracked and clean at this phase: `skills/grill-exec/scripts/run.py` line 57 (a comment, step 4)
- modify: the paths on `WROTE` and `REMOVED` lines of `$STATE/phase3-render.txt` that git shows changed (step 6), if any
- modify, only under the `NO-SWEEP-REFS` fallback: a tracked, clean file whose comment names a deleted script, recorded in `$STATE/phase3-added.txt`
- create (outside the repository), each emptied at step 1: `$STATE/foreign-refs.txt`, `$STATE/phase3-added.txt` (written by the fallback only); and `$STATE/phase3-render.txt`, `$STATE/phase3-validation.txt`
- modify (outside the repository): `$STATE/commits.txt` (the `phase3` line); create `$STATE/phase3-staged.txt`, `$STATE/phase3-committed.txt`, `$STATE/phase3-allow.txt`
- not touched: `~/.local/state/agent-harness/blind-sweep/` (past run records stay as data)

**Interfaces**:
  - Consumes: Phase 1's `result.txt` ends in a PILOT line (the constraint's order: the moved reading is measured before its old home is deleted).
  - Produces:
    - No tracked file under `scripts/`, `tests/`, `harness/` or `skills/` (outside `skills/rika-chan/`) names `blind_sweep`, `evidence_state`, `observation_dag`, `class_closure`, `lane_prompt` or `parallel_probe`, except comment lines recorded in `foreign-refs.txt`. Those sit in another session's uncommitted work and are that session's to commit. The retired skill's name is not among these words, so `REFS` is unaffected.
    - No `researcher` agent source.
    - `$STATE/foreign-refs.txt`: the hits in files another session has not committed, each a comment, one `<path>:<line> comment` line each.

**Steps**:
1. `tail -1 ~/.local/state/agent-harness/rika-retirement/ivy-pilot/result.txt | grep -E '^PILOT carried=[0-8]/8 (PASS|FAIL)$'` prints the line. Proceed on PASS or FAIL alike. Then start this phase's records empty, so a retried phase carries nothing stale: `: > ~/.local/state/agent-harness/rika-retirement/foreign-refs.txt && : > ~/.local/state/agent-harness/rika-retirement/phase3-added.txt`.
2. `git rm` the fourteen files listed under delete.
3. `tests/test_heredoc_guard.py:87` is a sample of an ordinary command in `test_ordinary_commands_pass`'s parameter list. It is parsed, never run. Replace `"python3 scripts/blind_sweep.py init ~/.local/state/x run-1 /tmp/t",` with `"python3 scripts/render_harness.py --check",`.
4. `skills/grill-exec/scripts/run.py:57` reads `# scripts/evidence_state.py states for its own finalize().`. When `git ls-files --error-unmatch skills/grill-exec/scripts/run.py` succeeds and `git status --porcelain -- skills/grill-exec/scripts/run.py` is empty, replace that line with `# a retired evidence ledger stated for its own finalize().`. Otherwise the file is another session's uncommitted work. Do not write it. Append `skills/grill-exec/scripts/run.py:57 comment` to `~/.local/state/agent-harness/rika-retirement/foreign-refs.txt`.
5. `tests/test_render_harness.py` lines 84-91: the fixture `researcher.md` becomes `xlsx-router.md`, `"researcher"` becomes `"xlsx-router"`, and `'name = "researcher"'` becomes `'name = "xlsx-router"'`. Both agents declare `model: sonnet` (`harness/agents/claude/researcher.md:5` and `harness/agents/claude/xlsx-router.md:6`), so the `model = "gpt-5.6-terra"` assertion stays.
6. `python3 scripts/render_harness.py | tee ~/.local/state/agent-harness/rika-retirement/phase3-render.txt`. The render writes or removes only the paths it prints on `WROTE <path>` and `REMOVED <path>` lines (`scripts/render_harness.py` `write_values` and `main`). Stage each printed path for which `git status --porcelain -- <path>` prints a line, and no other file. Then `python3 scripts/render_harness.py --check` must exit 0.
7. The untracked sweep: `git ls-files --others --exclude-standard scripts tests harness skills | grep -v '^skills/rika-chan/' | while IFS= read -r f; do [ -f "$f" ] && grep -n -E 'blind_sweep|evidence_state|observation_dag|class_closure|lane_prompt|parallel_probe' /dev/null "$f"; done`. For each hit on a comment line (the text after the line number starts with `#` or `//` after whitespace), append `<path>:<line> comment` to `foreign-refs.txt`, unless that line is already there. A hit that is code (an import, a call, a path the program opens) is a plan hole: stop, as in "When it does not work".
8. The tracked sweep, before the commit: run the `NO-SWEEP-REFS` line of Validation. When it does not print the token, resolve each hit it lists by the `NO-SWEEP-REFS` items under "When it does not work" now, then run it again until it prints the token.
9. Commit the Targets: `retire(rika-chan): delete the blind-sweep verdict machinery and its researcher agent`, saving the staged set before and recording the hash after (Global Constraints).

**Acceptance**: the six scripts, their tests and the researcher agent sources are gone. Nothing tracked references them except comment lines recorded in `foreign-refs.txt` as another session's uncommitted work, and every untracked reference is a comment recorded there too. The render is current and the suite is green.
**Validation**:
```bash
cd ~/harness/agent-harness
{
[ -z "$(git grep -n -E 'blind_sweep|evidence_state|observation_dag|class_closure|lane_prompt|parallel_probe' -- scripts tests harness skills ':(exclude)skills/rika-chan/**' | cut -d: -f1,2 | while IFS=: read -r p n; do grep -qxF "$p:$n comment" ~/.local/state/agent-harness/rika-retirement/foreign-refs.txt && [ -n "$(git status --porcelain -- "$p")" ] && sed -n "${n}p" "$p" | grep -qE '^[[:space:]]*(#|//)' && continue; echo "$p:$n"; done)" ] && echo NO-SWEEP-REFS
[ -z "$(git ls-files --others --exclude-standard scripts tests harness skills | grep -v '^skills/rika-chan/' | while IFS= read -r f; do [ -f "$f" ] && grep -n -E 'blind_sweep|evidence_state|observation_dag|class_closure|lane_prompt|parallel_probe' "$f" | grep -v -E '^[0-9]+:[[:space:]]*(#|//)' | sed "s|^|$f:|"; done)" ] && echo UNTRACKED-COMMENTS-ONLY
[ -z "$(git ls-files --others --exclude-standard scripts tests harness skills | grep -v '^skills/rika-chan/' | while IFS= read -r f; do [ -f "$f" ] && grep -n -E 'blind_sweep|evidence_state|observation_dag|class_closure|lane_prompt|parallel_probe' "$f" | grep -E '^[0-9]+:[[:space:]]*(#|//)' | cut -d: -f1 | while IFS= read -r n; do grep -qxF "$f:$n comment" ~/.local/state/agent-harness/rika-retirement/foreign-refs.txt 2>/dev/null || echo "$f:$n"; done; done)" ] && echo UNTRACKED-RECORDED
! git cat-file -e HEAD:harness/agents/claude/researcher.md 2>/dev/null && ! git cat-file -e HEAD:harness/agents/codex/researcher.toml 2>/dev/null && [ ! -e harness/agents/claude/researcher.md ] && [ ! -L harness/agents/claude/researcher.md ] && [ ! -e harness/agents/codex/researcher.toml ] && [ ! -L harness/agents/codex/researcher.toml ] && echo NO-RESEARCHER
m=0; for s in blind_sweep evidence_state observation_dag class_closure lane_prompt parallel_probe; do for f in scripts/$s.py tests/test_$s.py; do { [ -e $f ] || [ -L $f ]; } && m=1; done; done; { [ -e tests/test_e2e_blind_sweep.py ] || [ -L tests/test_e2e_blind_sweep.py ]; } && m=1; [ $m = 0 ] && echo DELETED-ABSENT
python3 scripts/render_harness.py --check >/dev/null 2>&1 && echo RENDER-CURRENT
sh ~/.local/state/agent-harness/rika-retirement/committed.sh 3 'retire(rika-chan): delete the blind-sweep verdict machinery and its researcher agent'
python3 scripts/check.py >/dev/null 2>&1 && echo SUITE-GREEN
} | tee ~/.local/state/agent-harness/rika-retirement/phase3-validation.txt
sh ~/.local/state/agent-harness/rika-retirement/tokens.sh ~/.local/state/agent-harness/rika-retirement/phase3-validation.txt NO-SWEEP-REFS UNTRACKED-COMMENTS-ONLY UNTRACKED-RECORDED NO-RESEARCHER DELETED-ABSENT RENDER-CURRENT COMMIT-RECORDED SUITE-GREEN
```
Expected: the last command prints `VALIDATION-COMPLETE phase3-validation.txt` and exits 0.
**Escalation**: two plan holes. (a) A tracked hit under `skills/` outside `skills/rika-chan/` that is code, not a comment: some other skill runs the deleted scripts. (b) An untracked hit that is code. (c) An untracked file at a deleted path. A hook declared in `harness/config/hooks.toml` whose script is one of the deleted files would also be a hole, but none of the six is under `harness/hooks/`.
**When it does not work**:
- `NO-SWEEP-REFS` missing at step 8, before the commit, is resolved by the items below. Missing in Validation, after the commit, it means a hit appeared since step 8, such as another session committing a file that held a recorded comment: `git revert --no-edit "$(sed -n 's/^phase3 //p' ~/.local/state/agent-harness/rika-retirement/commits.txt)"`, drop the `phase3` line from `commits.txt`, and re-run the phase from step 1 once. The hits: `git grep -n -E 'blind_sweep|evidence_state|observation_dag|class_closure|lane_prompt|parallel_probe' -- scripts tests harness skills ':(exclude)skills/rika-chan/**'`.
  - A hit whose `<path>:<line> comment` is in `foreign-refs.txt` is excluded by the check itself only while its file still has an uncommitted change and the line is still a comment. It is never written: it is another session's uncommitted work. When that session commits the file, the hit is no longer excluded, and the next item applies to it.
  - A hit on a comment line in a file that is tracked and has no uncommitted change (`git status --porcelain -- <path>` prints nothing): rewrite the comment without the script's name, using the pattern of step 4 ("a retired evidence ledger", "a retired sweep script"). Append the path to `$STATE/phase3-added.txt` and stage it.
  - A hit on a comment line in a file with an uncommitted change: do not write it. Append `<path>:<line> comment` to `foreign-refs.txt`.
  - A hit in a test method that imports or runs a deleted script: delete that method, since its subject is gone. Append the path to `$STATE/phase3-added.txt` and stage it.
  - Any other hit is hole (a). `git reset --hard` is not used here. If the commit was made, `git revert --no-edit "$(sed -n 's/^phase3 //p' ~/.local/state/agent-harness/rika-retirement/commits.txt)"`. Otherwise restore exactly this phase's paths and nothing else: `git restore --staged --worktree --` the fourteen deleted files, `tests/test_render_harness.py`, `tests/test_heredoc_guard.py`, `skills/grill-exec/scripts/run.py` only when step 4 wrote it, each path step 6 staged, and each path in `phase3-added.txt`. Then stop with the hit.
- `DELETED-ABSENT` or `NO-RESEARCHER` missing while HEAD lacks the file: an untracked file now sits at a deleted path. Step 2's `git rm` removed the tracked one, so another session wrote it. That is hole (c): stop with the path, and do not delete it.
- `UNTRACKED-COMMENTS-ONLY` missing: hole (b). Revert as above and stop with the listed line.
- `RENDER-CURRENT` missing: step 6 left the render current before the commit, so its inputs changed after it. `python3 scripts/render_harness.py --check` names the stale paths on its `STALE` line. A path this phase staged: `git revert --no-edit "$(sed -n 's/^phase3 //p' ~/.local/state/agent-harness/rika-retirement/commits.txt)"`, drop the `phase3` line from `commits.txt`, and re-run the phase from step 1 once. Any other path is another writer's change: stop with the `STALE` line.

---

### Phase 4: Freeze the skill into the archive, delete it, clear every live pointer

**Targets**:
- create: `docs/archive/rika-chan-retirement/skill/` (a copy of `skills/rika-chan/`, tracked files, the gitignored `_dev/` and every other file, without `__pycache__/`)
- move: `git mv docs/prior-art-rika-chan.md docs/archive/rika-chan-retirement/prior-art.md`
- delete: `skills/rika-chan/` (`git rm -r`, then the untracked remainder)
- modify: `registry.toml` (the `[skills.rika-chan]` block, lines 15-16 plus any following lines of that block up to the next `[` header)
- modify: `skills/leak-check/hooks/pre-commit` (lines 46-48), `skills/leak-check/hooks/pre-push` (lines 18-20), `skills/leak-check/leak_scan.sh` (lines 2, 133-134), `skills/leak-check/SKILL.md` (line 15)
- modify: `scripts/git-hooks/pre-commit` (lines 3, 24), `scripts/git-hooks-global/pre-commit` (line 23), `scripts/git-hooks/pre-push` (lines 3, 10)
- modify: `harness/hooks/heredoc_guard.py` (line 13), `harness/config/hooks.toml` (lines 246-247), `tests/test_heredoc_guard.py` (line 46)
- modify: `WINDOWS.md` (lines 10, 23-24)
- modify: `docs/TODO.md` (the P1 line that begins ``- P1: Give `rika-chan`'s deleting passes`` and the P1 line that begins ``- P1: After doc-ops lands``)
- modify: `skills/doc-ops/SKILL.md` (its `hooks:` block and its "Mark the run" line); delete: `skills/doc-ops/scripts/mark_ran.py`
- modify, only under the rule of step 12: any further file `REFS` lists, recorded in `$STATE/phase4-added.txt`
- create (outside the repository): `$STATE/skill-removed/` (the renamed source, step 5), `$STATE/skill-manifest.txt`, `$STATE/archive-manifest.txt`, `$STATE/skill-manifest-final.txt`, `$STATE/phase4-added.txt` (emptied at step 1), `$STATE/phase4-validation.txt`
- modify (outside the repository): `$STATE/commits.txt` (the `phase4` line); create `$STATE/phase4-staged.txt`, `$STATE/phase4-committed.txt`, `$STATE/phase4-allow.txt`

**Interfaces**:
  - Consumes: Phase 2's `harness/hooks/shape/`, so nothing live imports from the directory deleted here. Phase 3's deletions, so the archive does not freeze scripts that were already removed from the live repository.
  - Produces: `docs/archive/rika-chan-retirement/skill/` and `docs/archive/rika-chan-retirement/prior-art.md`. `REFS` prints nothing. `skills/rika-chan/` is absent from HEAD and from disk. Phase 5 reads these.

**Steps**:
1. Start the phase's pointer record empty, so a retried phase carries nothing stale: `: > ~/.local/state/agent-harness/rika-retirement/phase4-added.txt`. Then the manifest of the source, every file with its hash:
   ```bash
   cd ~/harness/agent-harness/skills/rika-chan && find . -type f ! -path '*/__pycache__/*' -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 > ~/.local/state/agent-harness/rika-retirement/skill-manifest.txt
   ```
   `_dev/` is gitignored under `skills/*/_dev/` (`.gitignore:9`), so `git rm` would not carry it anywhere, and it holds the skill's append-only ledger.
2. Copy and compare:
   ```bash
   cd ~/harness/agent-harness
   mkdir -p docs/archive/rika-chan-retirement && rsync -a --exclude '__pycache__/' skills/rika-chan/ docs/archive/rika-chan-retirement/skill/
   (cd docs/archive/rika-chan-retirement/skill && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256) > ~/.local/state/agent-harness/rika-retirement/archive-manifest.txt
   cmp -s ~/.local/state/agent-harness/rika-retirement/skill-manifest.txt ~/.local/state/agent-harness/rika-retirement/archive-manifest.txt && echo ARCHIVE-IDENTICAL
   ```
   Step 5 runs only after `ARCHIVE-IDENTICAL` printed.
3. `git mv docs/prior-art-rika-chan.md docs/archive/rika-chan-retirement/prior-art.md`.
4. Stage the archive and scan it: `git add docs/archive/rika-chan-retirement`, then `sh skills/leak-check/leak_scan.sh --staged`. Then confirm every copied file is staged:
   ```bash
   diff <(git ls-files docs/archive/rika-chan-retirement/skill | sed 's|^docs/archive/rika-chan-retirement/skill/|./|' | LC_ALL=C sort) <(cut -c67- ~/.local/state/agent-harness/rika-retirement/archive-manifest.txt | LC_ALL=C sort) && echo ARCHIVE-STAGED
   ```
5. Re-hash the source immediately before deleting it, and delete only when it still matches what was copied:
   ```bash
   cd ~/harness/agent-harness/skills/rika-chan && find . -type f ! -path '*/__pycache__/*' -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 > ~/.local/state/agent-harness/rika-retirement/skill-manifest-final.txt
   cmp -s ~/.local/state/agent-harness/rika-retirement/skill-manifest.txt ~/.local/state/agent-harness/rika-retirement/skill-manifest-final.txt && echo SOURCE-UNCHANGED
   ```
   Only after `SOURCE-UNCHANGED`, move the whole directory out in one rename, then untrack it. Nothing is deleted with `rm -rf`, so a file another session creates in the gap is kept:
   ```bash
   cd ~/harness/agent-harness
   mv skills/rika-chan ~/.local/state/agent-harness/rika-retirement/skill-removed && git rm -r -q --cached skills/rika-chan
   (cd ~/.local/state/agent-harness/rika-retirement/skill-removed && find . -type f ! -path '*/__pycache__/*' -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256) | cmp -s - ~/.local/state/agent-harness/rika-retirement/skill-manifest.txt && echo REMOVED-MATCHES-ARCHIVE
   ```
   `REMOVED-MATCHES-ARCHIVE` must print. When it does not, a file changed or appeared after `SOURCE-UNCHANGED`: another writer is active in the skill. Put the source back before stopping: when `skills/rika-chan` does not exist, `mv ~/.local/state/agent-harness/rika-retirement/skill-removed skills/rika-chan && git restore --staged skills/rika-chan`. When it exists again, someone recreated it: leave both where they are, and `git restore --staged skills/rika-chan` to drop the cached removals. Then undo the rest of steps 1 to 4, so the next attempt meets an empty index: `git mv docs/archive/rika-chan-retirement/prior-art.md docs/prior-art-rika-chan.md && git restore --staged docs/archive/rika-chan-retirement docs/prior-art-rika-chan.md && rm -rf docs/archive/rika-chan-retirement`. `TARGETS-FREE` proved that directory did not exist before this plan. Then stop with the `diff` of the two listings.
6. `registry.toml`: delete the `[skills.rika-chan]` header and its body lines up to, but not including, the next line that starts with `[`.
7. Leak-check fallbacks. These paths no longer exist, and each candidate list already names leak-check's own scanner:
   - `skills/leak-check/hooks/pre-commit`: delete lines 47-48, and make line 46 end the list: `  "$HOME/.claude/skills/leak-check/leak_scan.sh"; do`.
   - `skills/leak-check/hooks/pre-push`: delete lines 19-20, and make line 18 end the list the same way.
   - `skills/leak-check/leak_scan.sh`: delete line 134 and make line 133 end the list: `      "$HOME/.claude/skills/leak-check/leak_scan.sh"; do`. On line 2, `(rika-chan の commit 前に挟む)` becomes `(run by the commit and push hooks)`.
   - `skills/leak-check/SKILL.md`: delete line 15 (`- rika-chan の走行では checkpoint commit(C0)の直前と締め commit の直前に挟まる。`).
   - Run `sh skills/leak-check/leak_scan.sh doctor`. It walks the same candidate list, and its `scanner:` line must start with `  ok`.
8. Repository git hooks, comments only:
   - `scripts/git-hooks/pre-commit:3`: `# 1. leak-check ── delegate to rika-chan's hook (staged PII/secret/real-data scan).` becomes `# 1. leak-check ── delegate to the leak-check skill's hook (staged PII/secret/real-data scan).` (keep the line's original spacing between `leak-check` and `──`).
   - `scripts/git-hooks/pre-commit:24`: `# when the hook moved from skills/rika-chan/reference/hooks/ to skills/leak-check/` becomes `# when the hook moved from a retired skill's reference/hooks/ to skills/leak-check/`.
   - `scripts/git-hooks-global/pre-commit:23`: `# pointing at skills/rika-chan/reference/ after leak-check moved out into its own` becomes `# pointing at a retired skill's reference/ after leak-check moved out into its own`.
   - `scripts/git-hooks/pre-push:3`: `# backstop). Delegates entirely to rika-chan's pre-push, which owns the diff-range` becomes `# backstop). Delegates entirely to the leak-check skill's pre-push, which owns the diff-range`.
   - `scripts/git-hooks/pre-push:10`: ``# followed by `exit 0`, so when the hook moved from skills/rika-chan/reference/`` becomes ``# followed by `exit 0`, so when the hook moved from a retired skill's reference/``.
9. Other comments and docs:
   - `harness/hooks/heredoc_guard.py:13`: `Why a hook and not a rule. rika-chan's MEMORY carried the rule in prose and` becomes `Why a hook and not a rule. A maintenance skill's MEMORY carried the rule in prose and`.
   - `harness/config/hooks.toml:246`: the trailing ``rika-chan's`` becomes `A maintenance`. On line 247, the leading `# MEMORY` becomes `# skill's MEMORY`. The rest of both lines is unchanged.
   - `tests/test_heredoc_guard.py:46`: `# The measured donor, from rika-chan's MEMORY: a skip reason that quotes a` becomes `# The measured donor, from a maintenance skill's MEMORY: a skip reason that quotes a`.
   - `WINDOWS.md:10`: ``(`skills/rika-chan/reference/deadcode-setup.sh` 等)`` becomes ``(`skills/leak-check/leak_scan.sh` 等)``. `WINDOWS.md:23-24`, the whole bullet that begins `- rika-chan の deadcode パス`, is deleted, since the pass is retired.
   - `docs/TODO.md`: delete the P1 line that begins ``- P1: Give `rika-chan`'s deleting passes``. Its subject no longer exists. The decisions unit of Phase 5 records that it closed by retirement. Also delete the P1 line that begins ``- P1: After doc-ops lands``, which points at this plan: running it closes that line.
10. doc-ops' run marker. Its one reader, `skills/rika-chan/reference/doc_ops_gate.py` (doc-ops plan, Phase 4 Targets), was deleted in step 5:
    - `git rm skills/doc-ops/scripts/mark_ran.py`.
    - `skills/doc-ops/SKILL.md`: delete the frontmatter `hooks:` block. That is the `hooks:` line and every line under it indented deeper than `hooks:`, down to the next top-level frontmatter key or the closing `---`. The doc-ops plan specifies its body as `hooks:` / `  PostToolUse:` / `    - matcher: "*"` / `      hooks:` / `        - type: command` / `          command: "python3 $HOME/.claude/skills/doc-ops/scripts/mark_ran.py"` / `          once: true`. Also delete the hot-path line that starts `- Mark the run:`. The doc-ops plan writes it as ``- Mark the run: the skill's PostToolUse hook runs `scripts/mark_ran.py` on this run's first tool call; nothing to type here.`` (`_dev/plan/doc-ops-skill.md`, `HOTLINE`). A hookless line left behind would tell a reader a hook runs that no longer exists.
11. `grep -rIn --exclude-dir=__pycache__ -E 'mark_ran|doc_ops_gate|refusals\.log' skills/doc-ops scripts tests harness`. Validation's `MARKER-GONE` requires this scan to print nothing.
    - A test method whose subject is `mark_ran.py` or `doc_ops_gate.py` is deleted, `<path>:<line>` is appended to `$STATE/phase4-added.txt`, and its file is added to the commit.
    - A comment or prose line is rewritten without the name, as "the retired run marker", and `<path>:<line>` is appended to `$STATE/phase4-added.txt`.
    - A hit in code that is not a test is a plan hole: stop.
12. Run `REFS`. Every hit left is in a file this phase has not listed, because the listed ones were handled above. For each hit, record `<path>:<line>` in `~/.local/state/agent-harness/rika-retirement/phase4-added.txt`, then:
    - A comment, docstring or prose line: replace the matched name with `a retired maintenance skill`. A path into the retired skill on such a line is replaced by the moved file's path when the file moved (`harness/hooks/shape/<name>`, `skills/doc-ops/reference/<name>`), else the path is deleted with its surrounding parenthesis or backticks.
    - A string a program matches on or opens, or a line in an untracked file this plan did not create: a plan hole. Stop with the line.
    - A `NAME <path>` line (a live file whose name contains the retired skill's name): a plan hole. Stop with the path.

    Repeat until `REFS` prints nothing, and add each edited file to the commit.
13. `python3 scripts/skillctl.py validate --all`, `python3 scripts/render_harness.py --check`, `python3 scripts/check.py`.
14. Commit the Targets: `retire(rika-chan): freeze the skill into docs/archive and remove every live pointer`, saving the staged set before and recording the hash after (Global Constraints).

**Acceptance**: the archive holds the whole skill, `_dev/` included, byte-identical to the source and tracked. `skills/rika-chan/` is gone. `REFS` prints nothing. The leak-check doctor still finds its scanner. The doc-ops marker is gone. The registry validates, the render is current and the suite is green.
**Validation**:
```bash
cd ~/harness/agent-harness
{
[ -z "$(sh ~/.local/state/agent-harness/rika-retirement/refs.sh)" ] && echo REFS-ZERO
! git cat-file -e HEAD:skills/rika-chan/SKILL.md 2>/dev/null && [ ! -e skills/rika-chan ] && [ ! -L skills/rika-chan ] && echo SKILL-GONE
git cat-file -e HEAD:docs/archive/rika-chan-retirement/skill/SKILL.md && git cat-file -e HEAD:docs/archive/rika-chan-retirement/prior-art.md && echo ARCHIVED
diff <(git ls-tree -r --name-only HEAD docs/archive/rika-chan-retirement/skill | sed 's|^docs/archive/rika-chan-retirement/skill/|./|' | LC_ALL=C sort) <(cut -c67- ~/.local/state/agent-harness/rika-retirement/skill-manifest.txt | LC_ALL=C sort) >/dev/null && [ -z "$(cut -c67- ~/.local/state/agent-harness/rika-retirement/skill-manifest.txt | while IFS= read -r f; do h=$(git show "HEAD:docs/archive/rika-chan-retirement/skill/${f#./}" | shasum -a 256 | cut -c1-64); grep -qxF "$h  $f" ~/.local/state/agent-harness/rika-retirement/skill-manifest.txt || echo "$f"; done)" ] && git diff --quiet HEAD -- docs/archive/rika-chan-retirement && echo ARCHIVE-IDENTICAL
d=$(sh skills/leak-check/leak_scan.sh doctor 2>&1) && printf '%s\n' "$d" | grep 'scanner:' | grep -qE '^  ok ' && echo LEAK-SCANNER-FOUND
! git cat-file -e HEAD:skills/doc-ops/scripts/mark_ran.py 2>/dev/null && [ -z "$(grep -rIn --exclude-dir=__pycache__ -E 'mark_ran|doc_ops_gate|refusals\.log' skills/doc-ops scripts tests harness)" ] && echo MARKER-GONE
! grep -q -E "Give \`rika-chan\`'s deleting passes|^- P1: After doc-ops lands" docs/TODO.md && echo TODO-CLOSED
python3 scripts/skillctl.py validate --all >/dev/null 2>&1 && echo VALIDATE-ALL-OK
python3 scripts/render_harness.py --check >/dev/null 2>&1 && echo RENDER-CURRENT
sh ~/.local/state/agent-harness/rika-retirement/committed.sh 4 'retire(rika-chan): freeze the skill into docs/archive and remove every live pointer'
python3 scripts/check.py >/dev/null 2>&1 && echo SUITE-GREEN
} | tee ~/.local/state/agent-harness/rika-retirement/phase4-validation.txt
sh ~/.local/state/agent-harness/rika-retirement/tokens.sh ~/.local/state/agent-harness/rika-retirement/phase4-validation.txt REFS-ZERO SKILL-GONE ARCHIVED ARCHIVE-IDENTICAL LEAK-SCANNER-FOUND MARKER-GONE TODO-CLOSED VALIDATE-ALL-OK RENDER-CURRENT COMMIT-RECORDED SUITE-GREEN
```
Expected: the last command prints `VALIDATION-COMPLETE phase4-validation.txt` and exits 0.
**Escalation**:
- A leak-check hit in step 4 on a copied file that is real personal data or a secret. Whether the frozen ledger keeps that line is the owner's decision. Run `git restore --staged <that file>` before any commit, then stop with the file and the scanner line. A secret is never committed, even locally.
- The plan holes of steps 11 and 12, and a `skillctl.py validate --all` failure that names the removed skill (below).
- A committed archive blob whose hash differs from `skill-manifest.txt` a second time, after one revert and re-run (below).
**When it does not work**:
- `SOURCE-UNCHANGED` missing at step 5: a file in the skill changed or appeared after the copy. Nothing has been deleted yet. `git restore --staged docs/archive/rika-chan-retirement && rm -rf docs/archive/rika-chan-retirement/skill` (the prior-art move stays staged), then re-run steps 1, 2, 4 and 5 once. If it differs again, another writer is active in the skill: stop with `diff` of the two manifests.
- `ARCHIVE-IDENTICAL` missing at step 2: the copy differs from the source. `rm -rf docs/archive/rika-chan-retirement/skill` and re-run step 2 once. If it differs again, stop before step 5: the source is intact, and the manifests go to the owner.
- `ARCHIVE-STAGED` missing at step 4: a copied file is ignored under `docs/archive/` (`git check-ignore -v <file>` names the rule). Stage it with `git add -f <file>` and re-run the check. `-f` stages exactly the file the manifest lists, nothing else.
- `ARCHIVE-IDENTICAL` missing in Validation after step 5. First decide which half failed:
  - Only the working copy differs from HEAD (`git diff --quiet HEAD -- docs/archive/rika-chan-retirement` fails, while every committed blob hashes to its manifest line): restore it with `git restore --source=HEAD --staged --worktree -- docs/archive/rika-chan-retirement` and re-run Validation.
  - A committed blob's hash or the committed file list differs from `skill-manifest.txt`: the committed archive does not hold the source. The source is kept whole in `$STATE/skill-removed`, so this is undone, not escalated: `git revert --no-edit "$(sed -n 's/^phase4 //p' ~/.local/state/agent-harness/rika-retirement/commits.txt)"`, drop the `phase4` line from `commits.txt`, then `[ ! -e skills/rika-chan ] && mv ~/.local/state/agent-harness/rika-retirement/skill-removed skills/rika-chan` (the revert has already brought back the tracked files, so move only the untracked remainder when the directory exists: `rsync -a --ignore-existing ~/.local/state/agent-harness/rika-retirement/skill-removed/ skills/rika-chan/ && rm -rf ~/.local/state/agent-harness/rika-retirement/skill-removed`), `rm -rf docs/archive/rika-chan-retirement/skill`, and re-run Phase 4 from step 1 once. A second mismatch is the escalation above: stop with the differing paths and `git show --stat` of the recorded hash.
- A leak-check hit that is a known allow case (`leak-ok` annotations already present in `repo-rulings.md` are one): the pre-commit scan honours them. Only an unannotated hit reaches the escalation above.
- `skillctl.py validate --all` fails and its message names the removed skill: another skill or registry entry depends on it, and this plan names no successor for a dependency. That is a plan hole. Stop with the message before the commit and leave the index and working tree as they are: the staged archive is the only other copy of the gitignored `_dev/`, so nothing is restored or removed. If the failure does not name the removed skill, it is not this phase's: stop with the message.
- The `hooks:` block in `skills/doc-ops/SKILL.md` differs from the doc-ops plan's text: delete whatever `hooks:` entry runs `mark_ran.py`. If the block holds another entry, keep the block and that entry.

---

### Phase 5: Runtime surfaces, record, and the done observation

**Targets**:
- create: one decisions unit through `python3 scripts/new_decision.py unit` (`docs/decisions/units/d-ah-<clock>.md`, the absolute path it prints)
- modify: `docs/STATUS.md` (one new line at the top of the bullet list)
- create (outside the repository): `$STATE/install-dryrun.txt`, `$STATE/install-other.txt`, `$STATE/groups-before.txt`, `$STATE/links-removed.txt`, `$STATE/build_unit.py`, `$STATE/unit-body.md`, `$STATE/unit-path.txt`, `$STATE/status-line.txt`, `$STATE/unit-rebuilt.md`, `$STATE/phase5-staged.txt`, `$STATE/phase5-committed.txt`, `$STATE/phase5-allow.txt`, `$STATE/phase5-validation.txt`; on the installer path `$STATE/install.txt`; on the scoped path `$STATE/surfaces.json.bak` and `$STATE/removed/`
- modify (outside the repository): `$STATE/commits.txt` (the `phase5` line)
- modify (outside git): `~/.claude/skills/rika-chan`, `~/.agents/skills/rika-chan`, `~/.claude/agents/researcher.md`, `~/.codex/agents/researcher.toml` (removed), and `~/.local/state/agent-harness/managed/surfaces.json` (their four entries dropped)

**Interfaces**:
  - Consumes: `$STATE/tally.txt` (four lines), `$STATE/ivy-pilot/result.txt` (its `ASSEMBLED`, `NOTE` and `HOLES` lines and its last line), `$STATE/commits.txt` (lines `phase2 <sha>`, `phase3 <sha>`, `phase4 <sha>`), `$STATE/foreign-refs.txt`, `$STATE/phase4-added.txt`, `$STATE/phase{0,1,2,3,4}-validation.txt`, and this plan's Rejected alternatives section.
  - Produces: the retired surfaces, the decisions unit, the STATUS line, and the done observation.

**Steps**:
1. Runtime surfaces. The four paths are `~/.claude/skills/rika-chan`, `~/.agents/skills/rika-chan`, `~/.claude/agents/researcher.md` and `~/.codex/agents/researcher.toml`. Dry-run the installer and set aside every change line that is not one of the four retirements:
   ```bash
   cd ~/harness/agent-harness
   R=~/.local/state/agent-harness/rika-retirement
   python3 scripts/harnessctl.py install --dry-run > $R/install-dryrun.txt 2>&1; echo dry_exit=$?
   grep -v -E '^(OK|WROTE) ' $R/install-dryrun.txt | grep -v -x -F -f <(printf 'RETIRE managed %s\n' ~/.claude/skills/rika-chan ~/.agents/skills/rika-chan ~/.claude/agents/researcher.md ~/.codex/agents/researcher.toml) > $R/install-other.txt
   n=$(grep -c '^RETIRE managed ' $R/install-dryrun.txt); echo retire_lines=$n
   python3 -c 'import json,glob,os; print("incomplete_groups=%d" % sum(1 for g in glob.glob(os.path.expanduser("~/.local/state/agent-harness/groups/*.json")) if json.load(open(g)).get("status", "committed") not in ("committed", "rolled-back", "failed-restored")))'
   ls ~/.local/state/agent-harness/groups/ > $R/groups-before.txt 2>/dev/null; echo groups_listed=$?
   ```
   The dry run does not recover older incomplete groups, and a real `install` does first (`scripts/harnessctl.py` `main` calls `recover_incomplete_groups`). A group counts as incomplete when it has a `status` other than `committed`, `rolled-back` or `failed-restored`. Such a recovery would restore surfaces the dry run never named, so the installer path also needs `incomplete_groups=0`.
   - Installer path, when `dry_exit=0`, `retire_lines=4`, `install-other.txt` is empty and `incomplete_groups=0`: `python3 scripts/harnessctl.py install > ~/.local/state/agent-harness/rika-retirement/install.txt 2>&1; echo install_exit=$?`. On `install_exit=0`, its `transaction=<id>` line is the undo (`python3 scripts/harnessctl.py rollback <id>`). The run's own change lines are then checked the same way as the dry run's, because another session can change the inputs in between: `grep -v -E '^(OK|WROTE|transaction=)' ~/.local/state/agent-harness/rika-retirement/install.txt | grep -v -x -F -f <(printf 'RETIRE managed %s\n' ~/.claude/skills/rika-chan ~/.agents/skills/rika-chan ~/.claude/agents/researcher.md ~/.codex/agents/researcher.toml)` must print nothing. If it prints a line, the install applied more than the four retirements: `python3 scripts/harnessctl.py rollback <id>; echo rb_exit=$?`. On `rb_exit=0`, append the printed lines to `install-other.txt` and take the scoped path. Any other exit (`harness rollback conflict: …`, a path changed since the install) is a plan hole: stop with its output and `install.txt`. On any other exit, see "When it does not work".
   - Scoped path, otherwise. An install would also apply the changes in `install-other.txt` (on 2026-09-24 the dry run already printed `MERGE claude/settings`), which this plan has no reason to make. Remove the four paths by hand and drop their entries from the surfaces ledger, recording an undo line for each in `links-removed.txt`:
     ```bash
     python3 - <<'PY' && echo SCOPED-DONE
     import json, os, pathlib, shutil, sys
     H = pathlib.Path.home(); ST = H / ".local/state/agent-harness"; R = ST / "rika-retirement"
     sys.path.insert(0, str(H / "harness/agent-harness/scripts"))
     from mutation_guard import fingerprint, fingerprints_agree, mutation_lock
     P = [H / ".claude/skills/rika-chan", H / ".agents/skills/rika-chan",
          H / ".claude/agents/researcher.md", H / ".codex/agents/researcher.toml"]
     L = ST / "managed/surfaces.json"; log = R / "links-removed.txt"
     def backup(p): return R / "removed" / str(p).replace("/", "%")
     if log.is_file() and log.read_text().strip():
         sys.exit("scoped: links-removed.txt is not empty; an earlier attempt neither finished nor rolled back")
     (R / "removed").mkdir(parents=True, exist_ok=True)
     with mutation_lock(ST):
         d = json.loads(L.read_text()); paths = d["paths"]
         for p in P:
             if os.path.lexists(p) and str(p) in paths and not fingerprints_agree(p, fingerprint(p), paths[str(p)]):
                 sys.exit(f"scoped: managed retirement collision: {p}")
             if os.path.lexists(backup(p)):
                 sys.exit(f"scoped: backup already exists: {backup(p)}")
         done = []
         try:
             with open(log, "w") as undo:
                 def rec(s): undo.write(s + "\n"); undo.flush()
                 for p in P:
                     if p.is_symlink():
                         target = os.readlink(p); rec(f"ln -s {target} {p}"); p.unlink(); done.append((p, target, None))
                     elif p.exists():
                         rec(f"mv {backup(p)} {p}"); shutil.move(str(p), str(backup(p))); done.append((p, None, backup(p)))
                     else:
                         rec(f"absent {p}")
                 shutil.copy2(L, R / "surfaces.json.bak"); rec(f"cp {R / 'surfaces.json.bak'} {L}")
                 d["paths"] = {k: v for k, v in paths.items() if k not in {str(p) for p in P}}
                 tmp = L.with_name(L.name + ".tmp"); tmp.write_text(json.dumps(d, indent=2)); os.replace(tmp, L)
         except BaseException:
             for p, target, b in reversed(done):
                 if target is not None: os.symlink(target, p)
                 else: shutil.move(str(b), str(p))
             os.replace(log, R / "links-removed.rolled-back.txt")
             raise
     PY
     ```
     The removals and the ledger rewrite run inside `mutation_lock` from `scripts/mutation_guard.py`, the directory lock on `~/.local/state/agent-harness` that `harnessctl.py install` and `rollback` take (`harnessctl.py` `main`), so a concurrent install waits instead of interleaving. Before changing anything, the block reads the ledger and checks each present path against its recorded fingerprint, with the same `fingerprints_agree` that `install_surfaces` uses for `managed retirement collision`. A path changed since it was installed stops the block before any move. Any failure after the first change puts back every path it moved, leaves the ledger untouched (it is replaced last, in one `os.replace`), and renames the undo log to `links-removed.rolled-back.txt`, so a retry starts from an empty log. The command prints `SCOPED-DONE` only on success. Without it: a lock timeout or a failure that rolled back changed nothing, so re-run once, and a second failure stops with the message. A `scoped:` message is a stop: a collision or a leftover from an earlier attempt, not a retry. A failure during the rollback itself leaves `links-removed.txt` in place, and the block refuses to run over it; stop with that file, whose lines undo what was done.
     Each removal is undone by running its recorded line. The backup name encodes the whole path, so the two `rika-chan` directories cannot collide.
   Then, on either path, unmanaged text in the runtime directories. `RUNTIME-TEXT-CLEAN` reads every regular file under `~/.claude/skills`, `~/.agents/skills`, `~/.codex/skills`, `~/.claude/commands`, `~/.claude/agents` and `~/.codex/agents`, recursively. `grep -r` does not follow the symlinks that point into this repository, which `REFS` already covers. `_dev/` and `.trash/` are left out as past plans and discarded copies (done_criteria history). On 2026-09-24 that scan found one file outside the retired skill's own directory. A hit in a nested file other than one listed here is a plan hole: stop with the path. Top-level files: These are not surfaces the installer manages, and none is an invocation entry, but a file there is read as live. On 2026-09-24 one exists: `~/.claude/skills/WINDOWS.md`, a copy of the repository's `WINDOWS.md` dated 2026-07-11 that names the skill in its deadcode bullet. Move each such file that names the skill into `$STATE/removed/`, recording an undo line. The repository's `WINDOWS.md`, rewritten in Phase 4, stays the source:
   ```bash
   R=~/.local/state/agent-harness/rika-retirement; mkdir -p $R/removed
   find ~/.claude/skills ~/.agents/skills ~/.codex/skills -maxdepth 1 -type f 2>/dev/null | while IFS= read -r f; do
     grep -q -i -E 'rika-chan|rika_chan|rikachan|rikchan' "$f" || continue
     b=$R/removed/$(printf %s "$f" | tr / %); mv "$f" "$b" && printf 'mv %s %s\n' "$b" "$f" >> $R/links-removed.txt
   done
   ```
2. Write `~/.local/state/agent-harness/rika-retirement/build_unit.py` with exactly this content. It builds the unit body from the files the earlier phases wrote, in the `- field: value` form with indented `  - ` lines that `scripts/check_decision_records.py` `parse_record` reads. The planner checked this form on 2026-09-24 with a sample body: `new_decision.py --root <temp copy>` accepted it, and `check_decision_records.py` exited 0.
   ```python
   #!/usr/bin/env python3
   """Build the retirement unit body. usage: build_unit.py <actor> <model-id>"""
   import datetime, pathlib, re, sys

   R = pathlib.Path.home() / ".local/state/agent-harness/rika-retirement"
   PLAN = pathlib.Path.home() / "harness/agent-harness/_dev/plan/rika-chan-retirement.md"

   def lines(name, need=True):
       p = R / name
       if not p.is_file():
           raise SystemExit(f"build_unit: missing {name}")
       got = [l for l in p.read_text().splitlines() if l.strip()]
       if need and not got:
           raise SystemExit(f"build_unit: empty {name}")
       return got

   def main(actor, model):
       result = lines("ivy-pilot/result.txt")
       pilot = result[-1]
       reading = "/seats" if pilot.endswith(" PASS") else "not done"
       rej_block = PLAN.read_text().split("## Rejected alternatives", 1)[1].split("\n## ", 1)[0]
       rejected = [l[2:] for l in rej_block.splitlines() if l.startswith("- ")]
       record = [l for l in result if re.match(r"^(ASSEMBLED|NOTE|HOLES) ", l)] + [pilot]
       confirm = [f"phase{n}: " + " ".join(l for l in lines(f"phase{n}-validation.txt") if re.fullmatch(r"[A-Z][A-Z-]+", l))
                  for n in range(5)]
       foreign = lines("foreign-refs.txt", False) + lines("install-other.txt", False)
       if sorted(l.split("=")[0] for l in lines("tally.txt")) != ["finalized", "finalized_with_promoted", "promoted_total", "runs"]:
           raise SystemExit("build_unit: tally.txt is not the four keys")
       if sorted(c.split()[0] for c in lines("commits.txt") if re.match(r"^phase[234] ", c)) != ["phase2", "phase3", "phase4"]:
           raise SystemExit("build_unit: commits.txt lacks a phase2-4 line")
       out = [
           "- question: Whether rika-chan's jobs had recorded effect, and what holds each one after the skill is gone.",
           "- choice: Retired on the owner's words (said#4, said#7). Each former part, then its successor or not done:",
           "  - six-role and doc-sync: doc-ops",
           "  - leak-check: its own skill and hooks",
           "  - skill-shape structural checks: the write hook with its gate in harness/hooks/shape/, plus two new hook tests",
           "  - skill-shape judgment beyond those structural facts: not done",
           f"  - blind-sweep reading, forward-consistency and residue reading: {reading}, on the pilot line `{pilot}`",
           "  - verdict machinery, deadcode, repo-shape, repo-docs: not done",
           "  - concurrent-writer probe (scripts/parallel_probe.py): not done, deleted with the verdict machinery",
           "  - target resolution and shared exploration, checkpoint and closing commits, the verification run, finding placement: not done; they were steps of the skill's own run and have no run left to serve",
           "  - repo-rulings: archive only (said#18)",
           "  - maintenance trigger and question text: placed nowhere (said#16)",
           "  - doc-ops run marker: removed with its one reader",
           "  - the TODO P1 line on the deleting passes: closed by retirement",
       ]
       out += [f"  - {l}" for l in lines("tally.txt") + record + [c for c in lines("commits.txt") if re.match(r"^phase[234] ", c)]]
       out += [f"  - pointer rewritten in Phase 4: {l}" for l in lines("phase4-added.txt", False)]
       out += ["- rejected:"] + [f"  - {l}" for l in rejected]
       out += ["- unknown-then: Whether a /seats panel on a fresh repository finds what the replayed tree offered; the pilot measured a single replayed ivy snapshot. Whether anything besides rika-chan read the removed ~/.agents/skills/rika-chan surface; codex and grok transcripts were not opened. Left references and pending installer changes, verbatim:"]
       out += [f"  - {l}" for l in foreign] or ["  - none"]
       out += ["- retrigger: A maintenance need the owner names that neither /seats nor a script answers. A shape-hook miss on a skill written after this retirement."]
       out += ["- confirmation:"] + [f"  - {l}" for l in confirm]
       out += [f"- provenance: date={datetime.date.today().isoformat()}; actor={actor}; model={model}; "
               "basis=~/.local/state/agent-harness/rika-retirement/tally.txt, ~/.local/state/agent-harness/rika-retirement/ivy-pilot/result.txt, "
               "and the commits listed under choice; kind=owner"]
       sys.stdout.write("\n".join(out) + "\n")
       return 0

   if __name__ == "__main__":
       sys.exit(main(sys.argv[1], sys.argv[2]))
   ```
   Then, with `<actor>` the executing agent's product name and `<model-id>` its model id, each as the executing session's system prompt states it, or `unstated` when it states none:
   ```bash
   python3 ~/.local/state/agent-harness/rika-retirement/build_unit.py '<actor>' '<model-id>' > ~/.local/state/agent-harness/rika-retirement/unit-body.md; echo build_exit=$?
   ```
   Continue only on `build_exit=0`.
3. Write the unit, and continue to step 4 only when `UNIT-WRITTEN` prints:
   ```bash
   cd ~/harness/agent-harness
   R=~/.local/state/agent-harness/rika-retirement
   python3 scripts/new_decision.py unit < $R/unit-body.md > $R/unit-path.txt; echo nd_exit=$?
   u=$(cat $R/unit-path.txt); [ "$(wc -l < $R/unit-path.txt)" -eq 1 ] && case "$u" in /*) [ -f "$u" ];; *) false;; esac && echo UNIT-WRITTEN
   ```
   `unit-path.txt` holds the one absolute path `new_decision.py` printed.
4. `docs/STATUS.md`: build the line, then insert it above the first line that starts with `- `:
   ```bash
   R=~/.local/state/agent-harness/rika-retirement
   id=$(basename "$(cat $R/unit-path.txt)" .md); p=$(tail -1 $R/ivy-pilot/result.txt)
   case "$p" in *" PASS") who=/seats;; *) who=nothing;; esac
   printf -- '- %s. The repository maintenance skill is retired (%s); its jobs moved to doc-ops, leak-check, the shape write hook and %s, as the unit records. %s\n' "$(date +%F)" "$id" "$who" "$p" > $R/status-line.txt
   python3 - $R/status-line.txt <<'PY'
   import pathlib, sys
   new = pathlib.Path(sys.argv[1]).read_text()
   s = pathlib.Path("docs/STATUS.md"); t = s.read_text().split("\n")
   i = next(k for k, l in enumerate(t) if l.startswith("- "))
   t.insert(i, new.rstrip("\n")); s.write_text("\n".join(t))
   PY
   ```
5. Stage the unit path (`python3 -c 'import os,sys;print(os.path.relpath(sys.argv[1]))' "$(cat ~/.local/state/agent-harness/rika-retirement/unit-path.txt)"`) and `docs/STATUS.md`, and commit them: `retire(rika-chan): record the retirement, the pilot and the successor of each job`, saving the staged set before and recording the hash after (Global Constraints).

**Acceptance**: `/rika-chan` resolves to nothing. The live surface names the skill nowhere: the repository, every regular file in the runtime skill, command and agent directories outside `_dev/` and `.trash/`, and the surfaces ledger. The unit carries every line `build_unit.py` derives from the run, and the STATUS line naming it is the first bullet.
**Validation**:
```bash
cd ~/harness/agent-harness
R=~/.local/state/agent-harness/rika-retirement
{
[ -z "$(grep -r -l -I -i -E --exclude-dir=_dev --exclude-dir=.trash 'rika-chan|rika_chan|rikachan|rikchan' ~/.claude/skills/ ~/.agents/skills/ ~/.codex/skills/ ~/.claude/commands/ ~/.claude/agents/ ~/.codex/agents/ 2>/dev/null)" ] && echo RUNTIME-TEXT-CLEAN
[ -z "$(sh $R/refs.sh)" ] && echo REFS-ZERO
n=0; for p in ~/.claude/skills/rika-chan ~/.agents/skills/rika-chan ~/.claude/agents/researcher.md ~/.codex/agents/researcher.toml; do if [ -e "$p" ] || [ -L "$p" ]; then n=$((n+1)); fi; done; [ $n = 0 ] && echo LINKS-GONE
[ -z "$(for d in ~/.claude/skills ~/.agents/skills ~/.codex/skills ~/.claude/commands ~/.claude/agents ~/.codex/agents; do ls -a "$d" 2>/dev/null; done | grep -x -i -E '(rika-chan|rika_chan|rikachan|rikchan|researcher)(\.(md|toml))?')" ] && [ -z "$( { find -L ~/.claude/skills ~/.agents/skills ~/.codex/skills -mindepth 2 -maxdepth 2 -name SKILL.md; find -L ~/.claude/commands ~/.claude/agents -maxdepth 1 -name '*.md'; } 2>/dev/null | tr '\n' '\0' | xargs -0 grep -l -i -E '^name:[[:space:]]*"?(rika-chan|rika_chan|rikachan|rikchan|researcher)"?[[:space:]]*$' /dev/null)" ] && [ -z "$(find -L ~/.codex/agents -maxdepth 1 -name '*.toml' 2>/dev/null | tr '\n' '\0' | xargs -0 grep -l -i -E '^name[[:space:]]*=[[:space:]]*"(rika-chan|rika_chan|rikachan|rikchan|researcher)"[[:space:]]*$' /dev/null)" ] && echo NO-INVOCATION-ENTRY
python3 - ~/.local/state/agent-harness/managed/surfaces.json ~/.claude/agents/researcher.md ~/.codex/agents/researcher.toml <<'PY' && echo SURFACES-CLEAN
import json, re, sys
d = json.load(open(sys.argv[1]))
text = json.dumps(d, ensure_ascii=False)
sys.exit(1 if re.search(r"rika-chan|rika_chan|rikachan|rikchan", text, re.I) or set(sys.argv[2:]) & set(d.get("paths", {})) else 0)
PY
m=0; for p in ~/.claude/skills/rika-chan ~/.agents/skills/rika-chan ~/.claude/agents/researcher.md ~/.codex/agents/researcher.toml; do grep -q -F "$p" $R/install.txt $R/links-removed.txt 2>/dev/null || m=$((m+1)); done; [ $m = 0 ] && echo RESTORE-RECORDED
u=$(cat $R/unit-path.txt); r=$(python3 -c 'import os,sys;print(os.path.relpath(sys.argv[1]))' "$u"); [ -n "$u" ] && git ls-files --error-unmatch -- "$r" >/dev/null 2>&1 && git cat-file -e "HEAD:$r" && git diff --quiet HEAD -- "$r" && echo UNIT-COMMITTED
u=$(cat $R/unit-path.txt); sh $R/helper-match.sh build_unit.py && python3 $R/build_unit.py x x > $R/unit-rebuilt.md && [ -s $R/unit-rebuilt.md ] && [ -f "$u" ] && ! grep -v '^- provenance:' $R/unit-rebuilt.md | while IFS= read -r l; do grep -qxF -- "$l" "$u" || echo MISSING; done | grep -q MISSING && echo UNIT-COMPLETE
python3 scripts/check_decision_records.py >/dev/null 2>&1 && echo LEDGER-VALID
sh $R/committed.sh 5 'retire(rika-chan): record the retirement, the pilot and the successor of each job'
id=$(basename "$(cat $R/unit-path.txt)" .md); first=$(grep -m1 '^- ' docs/STATUS.md); [ "$first" = "$(cat $R/status-line.txt)" ] && printf '%s\n' "$first" | grep -q -F "($id)" && ! printf '%s\n' "$first" | grep -q -i -E 'rika-chan|rika_chan|rikachan|rikchan' && echo STATUS-LINE-OK
python3 scripts/check.py >/dev/null 2>&1 && echo SUITE-GREEN
} | tee $R/phase5-validation.txt
sh $R/tokens.sh $R/phase5-validation.txt REFS-ZERO LINKS-GONE RUNTIME-TEXT-CLEAN NO-INVOCATION-ENTRY SURFACES-CLEAN RESTORE-RECORDED UNIT-COMMITTED UNIT-COMPLETE LEDGER-VALID COMMIT-RECORDED STATUS-LINE-OK SUITE-GREEN
```
Expected: the last command prints `VALIDATION-COMPLETE phase5-validation.txt` and exits 0. `NO-INVOCATION-ENTRY` checks what an invocation resolves by: an entry named after the skill or the agent in the runtime skill, command and agent directories, and a `name:` line that declares either. A mention of the name inside another skill's text is not an entry; the repository's own copies of such text are covered by `REFS-ZERO`, and other repositories are out of scope. `UNIT-COMPLETE` re-derives the body with `build_unit.py` and requires every line except provenance to appear in the committed unit.
**Escalation**: the plan holes below. A `skills-committed` group whose recovery fails, more than one new group or a new group with another status, and a failed rollback of an install that applied too much. And `new_decision.py` refuses a body `build_unit.py` produced, with a message about a field other than one step 2's inputs fill (the script, not the data, is then wrong). Everything else is revertable: the commit by `git revert`, the installer by `harnessctl.py rollback <id>`, and the scoped path by its recorded lines.
**When it does not work**:
- `build_exit` or `nd_exit` is not 0, or `UNIT-WRITTEN` does not print: `build_unit.py` raised, or `new_decision.py` refused its body, because an input file is missing or empty (`tally.txt`, `ivy-pilot/result.txt`, `commits.txt`, a `phase<N>-validation.txt`): the phase that writes it did not finish. Re-run that phase, then steps 2 and 3. A refused body costs no id and leaves no file.
- Installer path chosen and `install_exit` is not 0. Find the groups this run added: `comm -13 ~/.local/state/agent-harness/rika-retirement/groups-before.txt <(ls ~/.local/state/agent-harness/groups/)`.
  - No new group: `install` failed before it created one, at its render check or skill validation. Recovery had nothing to do, because `incomplete_groups=0`. Nothing was applied. Take the scoped path for all four.
  - More than one new group: another session ran `install` at the same time. That is a plan hole: stop with the list.
  - One new group whose status is neither `failed-pending-recovery` nor `skills-committed` (for example `committed` or `failed-restored`): it is not this failed install's, since this run's `install` holds the mutation lock while it writes its group. That is a plan hole: stop with the group file.
  - One new group: read its status with `python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("status"))' ~/.local/state/agent-harness/groups/<file>`.
    - `failed-pending-recovery`: the surface step raised (`managed retirement collision: <path>`, a path changed since it was installed), and `install` rolled back the skill transaction it had made (`scripts/harnessctl.py` `install`, `self.skills.rollback(skill_tx)`). Nothing stays applied. Take the scoped path for all four.
    - `skills-committed`: the surfaces were committed, and a later step failed. `_install_global_hooks` runs after `install_surfaces` and outside its rollback handler. The group is left incomplete, and the next `install` by anyone first rolls it back (`recover_incomplete_groups`), which would restore the four paths. Recover it with harnessctl's own recovery, under its lock, without running `install` again:
      ```bash
      python3 - <<'PY'
      import pathlib, sys
      H = pathlib.Path.home(); sys.path.insert(0, str(H / "harness/agent-harness/scripts"))
      from harnessctl import HarnessManager
      from mutation_guard import mutation_lock
      m = HarnessManager(H / "harness/agent-harness", render_runtime=False)
      with mutation_lock(m.state_root):
          print("\n".join(m.recover_incomplete_groups()))
      PY
      ```
      `render_runtime=False` skips the runtime render the constructor otherwise writes, which recovery does not read (`recover_incomplete_groups` rolls back recorded transactions only). It must print `RECOVERED <group id>`, and the group file's status then reads `failed-restored`. The four paths are back. Take the scoped path for all four. When it prints no `RECOVERED` line, or raises `recovery conflict`: a plan hole. Stop with the output, the group file and `install.txt`.
- `SURFACES-CLEAN` missing after the scoped path: `grep -n -i -E 'rika-chan|rika_chan|rikachan|rikchan|researcher' ~/.local/state/agent-harness/managed/surfaces.json`. A hit under `paths` whose key is one of the four means the rewrite did not run: re-run its `python3` block. A hit anywhere else is a plan hole: stop with the line.
- `STATUS-LINE-OK` missing because `docs/STATUS.md` has no line starting `- `: append the line at the end of the file instead, and re-run the check.
