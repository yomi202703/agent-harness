# A round whose investigator asks nothing ends with a bare check of its Spec, and no Spec carries a formal model

## Scope

### The owner's words (verbatim, investigation `spec-bare-check`, round 1)

「spec-bare-check 1 比べる実験（fv-cmp、fvseq、追加の Quint と
  Hypothesis）からは、形式検証を入れると欠陥が多く見つかるという根拠は得られなかった。Spec
  にモデルを付けて検査すること（TLA+、Quint、Alloy）は要件から外す。2 代わりに、/investigate の各 round
  で、調査役とは別の素の agent が、調査役の書いた Spec を検証する。3 その agent は調査役の report を見ず、Spec と repository
  だけを読む。見つけたことは、次の round の調査役に渡す。」

### The owner's words (verbatim, round 2)

「spec-bare-check 1 investigate-formal-spec の行は捨てる。2 formal-verify-loop は全部捨てる。3 WebSearch と
  WebFetch を持たせる。4 bare がやることは、Spec の中の食い違い、書かれたとおりでは動かないところ（外部ツールの事実は最新の
  公式ドキュメントで確かめて出典を付ける）、設計の穴を探すこと。5 bare チェックは毎 round ではなく、調査役の質問がなくなった
  round でだけ走らせる。6 指摘は自動で次の round に渡し、直せるものは直し、私が決めるべきものだけ質問にする。7 bare
  チェックが落ちたら、その round は取り込めないことにして、bare チェックをやり直す。」

### The owner's words (verbatim, round 3)

「spec-bare-check 1 自動で続けて始める round は 3 回までにする。質問がなくなった 4 回目の round
  は取り込める状態にする。2 bare チェックが落ちたら、成功するまで自動でやり直す。それでも続けて落ちるときだけ私に知らせる。3
  formal-verify-loop の下書きと記録は main が削除した。4 オーナーの言葉は bare チェックに見せたままでよい。」

### The owner's words (verbatim, round 4)

「spec-bare-check 1 bare チェックのやり直しは 3 回まででよい。2
  取り込めると伝えるときに、残っている指摘の件数も伝える。」

Round 2 answer 5 narrows round 1 answer 2 ("in every round"): the bare check
runs only in a round whose investigator asked no question. Answer 3 replaces
round 1's Read-and-Glob-only tool set, and answer 4 replaces round 1's three
kinds of finding. Answer 6 makes the hand-over of round 1 answer 3 start the
next round by itself, and round 3 answer 1 limits that to three rounds in a
row. Round 2 answer 7 replaces round 1's "a failed bare check leaves the
round completed", and round 3 answer 2 replaces round 2's single rerun with
reruns until an attempt succeeds, up to the limit of item 4. Round 3 answer 4
keeps this investigation's own owner words visible in the bare check's clone.
Round 4 answer 1 answers round 3's question whether stopping after 3 failed
attempts in a row is the number wanted, so the limit stays 3 attempts.
Round 4 answer 2 answers round 3's question whether the main session should
tell the owner how many findings remain when it says the round can be
admitted: it does (item 7).

### What this withdraws

Round 1 answer 1 removes, as a requirement, checking a Spec through a model
of it (TLA+, Quint or Alloy). It therefore supersedes
d-ah-20261105-190431, under which a Spec that describes steps or state gets a
TLA+ model checked with TLC, progress properties included, and whose
mechanism was left to row `t-ah-20261105-141932`.

- **Row `t-ah-20261105-141932`** (`docs/specs/investigate-formal-spec.md`,
  open and held in `docs/TODO.jsonl`) is dropped (round 2 answer 1), through
  `python3 scripts/todo_v3.py drop --row t-ah-20261105-141932 --owner-words
  "1 investigate-formal-spec の行は捨てる。"`, which sets it `dropped` with the
  reason `Owner approved dropping this row: 1 investigate-formal-spec の行は捨てる。`.
  `drop` writes and commits only the queue, so it runs on main when this Spec
  is admitted, before a lane opens; it is not lane work.
- **`docs/specs/formal-verify-loop.md`**, which no row names, is discarded
  whole (round 2 answer 2): its TLA+/TLC Spec level, its model worker, its
  `## Proof` rule, its pinned `tla2tools.jar`, and also its lane changes (one
  lane model in the herdr-ops lane round script, the new loop order and the
  five questions for the lane's bare check). It is never admitted and
  nothing in it is built. The main session has already deleted its draft and
  its records under `_dev/explore/formal-verify-loop/` (round 3 answer 3), so
  this work deletes nothing of it.

None of the formal parts exists in the repository: it holds no `.tla` file and
no script that runs a model checker, and `docs/specs/spec-writing.md`
requires only Scope, Owned paths and Acceptance. This work therefore builds
none of them, adds no `## Proof` rule, and changes nothing in the herdr-ops
lane loop or its outside check.

### Now

`scripts/investigate.py` runs each round with one fresh Claude instance, the
investigator (`claude_answer`: `--model opus`, tools Read, Glob, WebSearch,
WebFetch and `Edit(docs/specs/NAME.md)`, `--permission-mode dontAsk`, a
timeout of 1800 seconds), in a clone of the round's snapshot commit. `run`
publishes the clone's `docs/specs/NAME.md` when the answer verifies and the
clone has no other change, and then sets `status.json` to `completed`, else to
`failed`. The next round's brief (`brief_text`) holds every round's owner
words, every earlier round's `owner_questions` (`earlier_questions`), round 1's
checked observations, the fixed questions, the fixed prohibitions and the
answer format. Nothing but the investigator that wrote it reads the Spec
inside a round. A new round starts only from `brief` or `answer`, each with a
human `/investigate` command's verbatim words (`check_owner_words`).
`wait`, and `brief`/`answer` with `--wait`, block until `status.json` is no
longer `running`, for at most 3600 seconds by default.
`scripts/todo_v3.py admit --investigation NAME` (`completed_investigation`)
admits only when `status.json` has `state` `completed`; owner questions do
not block it.

### Finished

1. **When the bare check runs.** After a round's investigator part succeeds
   (its answer verifies, its clone passes `check_clone` and its Spec is
   published), `run` starts one bare check, a second, separate Claude
   instance that verifies the Spec just published, only when that answer's
   `owner_questions` is empty (round 2 answer 5). A round whose investigator
   asked a question, or whose investigator part failed, starts no bare check.
   `status.json` stays `running` until the bare check, and any rerun of it
   (item 4), has ended, so `answer` is refused and `wait` keeps waiting
   until then.
2. **What the bare check reads.** It runs in a fresh clone of the round's
   snapshot commit, made as the investigator's clone is, in which
   `docs/specs/NAME.md` holds the published Spec byte for byte. Its standard
   input is a constant `BARE_BRIEF` in `scripts/investigate.py`, with `{spec}`
   replaced by `docs/specs/NAME.md`, and nothing else: no owner words, no
   observations, no investigator answer, report, claims or `owner_questions`,
   and no earlier round's findings (round 1 answer 3). `BARE_BRIEF` tells it
   to read the Spec at `{spec}` and the repository, and to look for exactly
   these four things (round 2 answer 4; `over-built` and the narrowed
   `design-gap` by the owner, 2026-11-09):
   - `contradiction`: statements of the Spec that disagree with each other;
   - `unworkable`: places where the Spec, done as written, would not work,
     including a statement that is false of the repository or of an outside
     tool. Every fact about an outside tool (a CLI, its flags and output, a
     service, a library) is checked in that tool's latest official
     documentation, fetched with WebSearch and WebFetch, and the finding
     cites that page's URL;
   - `design-gap`: a case the ordinary path always reaches that the Spec
     leaves open; a rare case, input or failure left open is not a gap;
   - `over-built`: the Spec settles exceptional cases, special handling or
     implementation detail that the owner's words do not ask for, or splits
     by case where one general rule would do.
   It also tells it to modify no file and to return only the JSON answer of
   item 3. It runs `claude -p` with the same model, isolation options
   (`--safe-mode`, `--output-format json`, `--setting-sources ""`,
   `--strict-mcp-config`, `--disable-slash-commands`,
   `--no-session-persistence`, `--permission-mode dontAsk`) and timeout as the
   investigator, read from the same place in `scripts/investigate.py` that
   `claude_answer` reads, with `--tools Read,Glob,WebSearch,WebFetch`,
   `--allowedTools Read Glob WebSearch WebFetch` (round 2 answer 3) and
   `--json-schema` with `BARE_SCHEMA`. It has no Edit, Write, Grep or shell
   tool. The clone is removed when the bare check ends. Its clone is the
   round's snapshot; it holds no `_dev/owner-words/NAME.md`, since
   `visible_files` no longer copies `owner-words.md` into a snapshot
   (docs/specs/discard-words.md item 11).
3. **Its answer.** `BARE_SCHEMA` is `{"findings": [FINDING, ...]}` with no
   other key; an empty `findings` list means it found nothing. Each FINDING
   is `{"kind", "finding", "spec", "sources"}` and nothing else: `kind` is
   `contradiction`, `unworkable`, `design-gap` or `over-built`; `finding` is text; `spec`
   is a file citation `{"path","line","text"}` of the Spec passage it
   concerns; `sources` is a list whose items are either a file citation
   `{"path","line","text"}` or a web citation `{"url","quote"}` (an `http` or
   `https` URL and the text relied on from that page). `investigate.py`
   marks each file citation `source-match`, `source-mismatch` or `no-source`
   against the bare check's clone, as `verify` marks claims, and each web
   citation `web-unchecked`: it fetches nothing. Commands are never run.
4. **Its outcome, and a rerun after a failure.** One bare check attempt is
   `completed` when Claude exits 0 with a non-error result, the answer
   matches `BARE_SCHEMA`, and `git status --porcelain --untracked-files=all`
   in its clone shows no change. Otherwise the attempt is `failed` with the
   reason. A failed attempt leaves the published Spec and `spec_sha256`
   unchanged, and `run` starts the bare check again by itself, on the same
   published Spec in a fresh clone, until an attempt completes (round 2
   answer 7, round 3 answer 2). The attempts stop at a constant
   `BARE_ATTEMPTS` of 3 in `scripts/investigate.py` (round 4 answer 1): when that many
   attempts in a row have failed, the round ends `completed` with `bare`
   `failed` and cannot be admitted (item 6), and this is the one bare-check
   outcome the main session tells the owner about (item 7); the owner's
   next `/investigate` continues it with `answer` as now. After the bare check, `status.json` holds `bare`:
   `{"state": "completed", "findings": N, "attempts": A}`,
   `{"state": "failed", "failed": [REASON, ...], "attempts": A}`, or, for a
   completed round whose investigator asked a question,
   `{"state": "skipped"}`; a round whose investigator part failed has no
   `bare` field. `round-N/` also holds `bare-brief.md` (the exact standard
   input) and, for each attempt A that returned an answer, `bare-A.json`.
5. **Findings start the next round by themselves.** When the bare check
   completes with one or more findings, `run` itself starts the next round
   (round 2 answer 6) before it writes round N's end into `status.json`, so
   `status.json` goes from round N `running` to round N+1 `running` and
   `wait` sees no gap. That round is made as `answer` makes one (snapshot of
   current HEAD with the visible files and the published Spec, a
   compare-and-swap of the investigation ref), except that it adds no owner
   words: `owner-words.md` is unchanged, the brief's `# Owner's words
   (verbatim)` section holds the earlier rounds' words only, and
   `round_summary` reports no words of its own for it
   (`owner_words_unquoted` empty). Round N's own end (state, `bare`,
   timings) is kept in `round-N/status.json`. When starting the next round
   is refused, round N ends `completed` in `status.json` with
   `next_round: {"failed": REASON}`, and the owner's next `/investigate`
   continues as now. A completed bare check with no findings starts nothing.
   At most three rounds in a row start this way (round 3 answer 1). Every
   `status.json` holds `auto_round`: 0 for a round that `brief` or `answer`
   started, and the previous round's `auto_round` plus 1 for a round that
   findings started. When a bare check completes with findings in a round
   whose `auto_round` is already 3 (the fourth round since the owner's
   `/investigate`), `run` starts nothing: the round ends `completed` with
   `next_round: {"limit": 3}`, it can be admitted (item 6), its findings
   reach only a round the owner's next `/investigate` starts, and the main
   session tells the owner how many remain (item 7, round 4 answer 2).
   Every later round's brief has a section `# Findings of the bare checks`,
   placed after `# Questions the investigators asked`, with each earlier
   round under `## Round N`: its findings numbered, each with its kind, text,
   Spec passage and sources verbatim and each source's status; `(none)` for
   a completed bare check with no findings; `(no findings: the bare check of
   round N failed)` for a failed one; `(no bare check: round N asked the
   owner)` for a skipped one; and `(no bare check: round N failed)` for a
   round whose investigator part failed. Round 1's brief has the section
   with no rounds under it. `PROHIBITIONS` gains one sentence telling the
   investigator to fix in the Spec each finding the owner's words, a checked
   source or existing behaviour settles, and to put in `owner_questions`
   only the findings that only the owner can decide (round 2 answer 6). The
   investigator's tools are unchanged.
6. **Admission.** `completed_investigation` in `scripts/todo_v3.py` also
   refuses, naming the investigation, when the latest `status.json` has
   `bare` with `state` `failed` (round 2 answer 7). A `bare` that is
   `completed` or `skipped`, or none, does not change admission, and owner
   questions still do not block it.
7. `skills/investigate/SKILL.md` says: after a round whose investigator asked
   no question, a separate bare check that sees only the Spec and the
   repository, with web tools for outside facts, verifies the published
   Spec in the same round; its findings start the next round by themselves,
   whose investigator fixes what it can and asks the owner the rest; a bare
   check is retried by itself and only three failed attempts in a row leave
   the round not admittable; at most three rounds in a row start from
   findings, and the fourth round with no question can be admitted. The main
   session writes no part of the bare check's input and relays no finding;
   it tells the owner when `bare` is `failed`, naming its reasons, and says
   nothing about a bare attempt that failed and was retried. When the
   latest round has ended `completed` and its `bare` is not `failed`, the
   main session tells the owner that the round can be admitted and, in the
   same message, how many bare-check findings remain: the `findings` of
   `bare` in the status `wait` printed (which is `status.json`), and 0 when
   `bare` is `skipped` (round 4 answer 2). That number is above 0 only when
   the round started no next round (`next_round` `limit` or `failed`). It
   gives the number only, not the findings. Step 3 says
   that one `wait` may end on its timeout while a round, its bare check or a
   round it started is still running (one round can now take the
   investigator's timeout plus three bare attempts, beyond the 3600-second
   default, and one `/investigate` up to four rounds), and that the main
   session then waits again. Step 6 names the failed-bare refusal. `skills/investigate/scripts/script_ownership.json`
   is reviewed again against the edited `SKILL.md` and
   `scripts/investigate.py` (`reviewed_sha256`, line ranges, excerpts and
   `code_sites` anchors), so that
   `skills/herdr-ops/scripts/non_grill_inventory.py` exits 0.
8. `tests/test_investigate_rounds.py` tells the fake `claude`'s calls apart
   by `--tools`: the investigator's call edits the Spec as now, the bare
   check's call prints the findings the test configures (per attempt) and
   edits nothing unless told to. Tests whose call counts or argv assume one
   call per round are updated. New tests show:
   - after a round that publishes with no owner question, a second call runs
     with `--tools Read,Glob,WebSearch,WebFetch`, `--allowedTools Read Glob
     WebSearch WebFetch`, no `Edit`, `Write` or `Bash` rule, the
     investigator's model and options, in a clone other than the
     investigator's that holds the published Spec, and the clone is removed
     afterwards; after a round with a question, no second call runs and
     `bare` is `{"state": "skipped"}`;
   - its standard input equals `bare-brief.md` and `BARE_BRIEF` with `{spec}`
     replaced, names the four kinds and the official-documentation rule,
     and holds none of the round's owner words, observations, claims,
     `owner_questions` or report text;
   - a failed investigator part starts no bare check and leaves no `bare`
     field;
   - while the bare check runs, `status.json` is `running` and `answer` is
     refused;
   - an answer with a missing or unknown `kind`, a missing `spec`, or a web
     citation that is not `http`/`https` fails the attempt; file citations
     get their source status and web citations `web-unchecked`;
   - an attempt that exits non-zero, returns an invalid answer or changes a
     file is followed by a rerun in a fresh clone; a rerun that passes after
     one or two failures completes the round normally with `attempts` 2 or
     3; three failures in a row end the round `completed` with `bare`
     `failed`, `attempts` 3, all three reasons, no fourth call, the
     published Spec and `spec_sha256` unchanged, and
     `todo_v3.completed_investigation` refuses it while it accepts a round
     whose `bare` is `completed` or `skipped`;
   - a bare check with findings starts round N+1 with no `answer` and no new
     owner words: `owner-words.md` is unchanged, `status.json` shows round
     N+1 `running` with no `completed` written for round N in between,
     `round-N/status.json` holds round N's end, and round N+1's brief holds
     round N's findings verbatim with source statuses under
     `# Findings of the bare checks`; a bare check with no findings starts
     nothing; a refused start leaves round N `completed` with
     `next_round.failed`;
   - with a bare check that always finds something and investigators that
     never ask, one `brief` runs rounds 1 to 4 with `auto_round` 0 to 3, and
     round 4 ends `completed` with `next_round: {"limit": 3}`, `bare`
     `findings` equal to the number of findings its bare check returned,
     and no round 5;
     `todo_v3.completed_investigation` accepts it; a later `answer` starts a
     round with `auto_round` 0;
   - a later brief shows the `(none)`, `(no findings: ...)`,
     `(no bare check: round N asked the owner)` and
     `(no bare check: round N failed)` forms for the matching cases;
   - `scripts/investigate.py` and `skills/investigate/SKILL.md` contain none of
     `.tla`, `TLC`, `Quint` or `Alloy`; no `scripts/spec_model_check.py`
     exists; and in the repository's `docs/TODO.jsonl` row
     `t-ah-20261105-141932` is `dropped` with the reason holding
     「1 investigate-formal-spec の行は捨てる。」.

This Spec keeps d-ah-20261021-161654 (the investigation, not the main
session, writes the Spec), d-ah-20261020-133142 (owner words are only a human
`/investigate` command's verbatim arguments: a round that findings start
records none) and `docs/specs/investigate-one-role.md` (one investigator role
in rounds), which it extends with the bare check and with rounds that
findings start.

## Non-goals

- Writing, checking or storing any model of a Spec (TLA+, Quint, Alloy), a
  model checker or its pin, or a `## Proof` section.
- Anything of `docs/specs/formal-verify-loop.md`, including its lane changes
  to the herdr-ops lane round script and outside check.
- Fetching the bare check's web citations from `investigate.py`.
- Making bare-check findings block `answer` or admission.

## Owned paths

- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261025-175120.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261025-185440.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-150752.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-033905.md`
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/failures/f-ah-20261028-222449.md`
- `docs/failures/f-ah-20261029-010650.md`
- `docs/failures/f-ah-20261029-021727.md`
- `docs/failures/f-ah-20261029-150830.md`
- `docs/failures/f-ah-20261030-040950.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/f-ah-20261104-000002.md`
- `docs/failures/f-ah-20261104-154927.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/failures/f-ah-20261104-175634.md`
- `docs/failures/f-ah-20261104-200327.md`
- `docs/failures/f-ah-20261104-203317.md`
- `docs/failures/f-ah-20261105-135632.md`
- `docs/failures/f-ah-20261105-142423.md`
- `docs/failures/f-ah-20261106-011251.md`
- `docs/failures/f-ah-20261106-182753.md`
- `docs/failures/f-ah-20261107-023547.md`
- `docs/failures/f-ah-20261107-033653.md`
- `docs/failures/f-ah-20261107-162041.md`
- `docs/human-input.jsonl`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/non_grill_inventory.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`
- `tests/test_todo_idea.py`

Generated by `scripts/todo_v3.py admit`.

## Acceptance

`python3 -m pytest -q -p no:cacheprovider tests/test_investigate_rounds.py tests/test_failure_guards.py`

## Execution notes

- The background runner retains ownership of automatic rounds, keeping the
  investigation status running between them. Each round saves its own final
  status, and each successful bare check saves verified citations in
  `bare-findings.json` alongside the raw per-attempt answers.
- Investigator and bare-check calls share model, isolation options and timeout.
  A bare clone commits its published Spec as a clean baseline before checking
  for changes; that commit and clone are disposable.
- The lane opened with `t-ah-20261105-141932` still open and held, recorded in
  `f-ah-20261107-164440`. Its drop belongs to the controller on main, as
  specified above; the worker did not change the queue, and the lane later
  merged main, where the row is `dropped`.
- Acceptance initially ran 96 cases: 93 passed, two continuation guards hit
  obsolete test polling windows, and the required queue-drop guard failed.
  Both continuation guards passed after extending those windows. The queue
  assertion, now in the existing inventory guard, passed once the lane merged
  main's drop of the row; skill validation and the ownership inventory pass. Nine new guards have RED/GREEN evidence.
- A round written before bare checking has no `round-N/status.json`; the brief
  reads it with the four forms of Finished item 5: a failed report as
  `(no bare check: round N failed)`, one that asked as `(no bare check: round N
  asked the owner)`, and one that did not ask as `(none)`, since it hands no
  finding to the next round.
- Main's `docs/specs/skill-commands.md` made `skills/investigate/SKILL.md` a
  command list generated from `--help`, with no steps. On rejoining main, item
  7's caller guidance moved into `investigate.py`: `wait --help` states the bare
  check, its retries, the automatic-round limit and waiting again after a
  timeout, which the generated SKILL.md shows; the NEXT line after a round names
  a failed bare check's reasons, or the admittable round and its remaining
  finding count; `todo_v3.py admit` names the failed-bare refusal.
- On rejoining main 9ac04135e, main had deleted every Spec-derived test
  (d-ah-20261108-054540) and judges each row by `scripts/check.py`. The
  lane's nine bare-check guards are Spec-derived, so they left the suite and
  are recorded in `tests/DELETED.jsonl` at lane revision 5c3a4cf8d;
  `scripts/deleted_tests.py run` passes all nine on the merged code.

Reconciliation 2e7d8fea8b6ae16806b3e27bac75ebd216cee0d7 t-ah-20261107-163346 DONE: Landed PR #23 for 163346-1 at e67c79953cf13fe1bafd51b87a9977439a96e074

