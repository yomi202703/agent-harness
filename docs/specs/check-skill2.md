# check-skill2

## Scope

### The owner's words (verbatim)

2026-11-11: 「本来、laneの途中で流れるbareもスクリプトがそのlaneでbarecheckというskillをプロンプトとして入力して起動する、みたいな方が依存が少なくていいと思うんだよね」

2026-11-13: 「あとやっぱbareはxhighの方が良いかもね.」

2026-11-13, the owner's choices: on scope, 「Opus だけ」; on the timeout,
「呼び出しごとに 30 分」 (the first check and the resumed reconsider call each
get 30 minutes); on the lane's repeat check by the other family,
「今のまま繰り返す」; on reconsidering in lanes, 「lane にも入れる」; on the
one set of tool permissions, 「investigation にそろえる」.

### Now

Two bare checks each carry their own checking text, answer form and `claude`
invocation:

- the investigation's bare check: `scripts/investigate.py`, `BARE_BRIEF`,
  `BARE_RECONSIDER`, `BARE_SCHEMA` and `claude_result`, started by the owner's
  `/barecheck NAME` (`investigate.py idle`, `skills/barecheck/SKILL.md`);
- the lane's outside check on Opus: `harness/workers/scripts/outside_check.py`,
  `prompt()`, `SCHEMA` and `opus_argv`, started by
  `harness/workers/scripts/round.py`.

Both run `claude -p --safe-mode --setting-sources "" --disable-slash-commands
--model opus --effort xhigh` with only Read, Glob, WebSearch and WebFetch, so no
skill loads in the checking process. Their permissions differ: the
investigation passes `--allowedTools Read Glob WebSearch WebFetch` and no
`--disallowedTools`; the outside check passes `--allowedTools WebSearch
WebFetch`, so `dontAsk` confines Read and Glob to its snapshot, and
`--disallowedTools` with `OPUS_DISALLOWED`, which refuses GitHub's WebFetch
domains.

### Finished

1. **One text, in the skill.** What a bare check counts as a defect, and how it
   looks, is written once, in `skills/barecheck/reference/check.md`, with no
   per-caller sections. The target is a change, stated in a Spec or made in a
   commit; the tree to check is the repository it changes. The text judges the
   target against its authority, and against the tree for what the target says
   of the repository; an existing contract of the tree (a Spec, decision unit,
   SKILL.md or reference file) may also lead to what the target does, and
   otherwise the tree is not an authority. It carries everything today's `BARE_BRIEF` and `prompt()` say
   about what to look for and how to look:
   - only read, and change nothing;
   - report concrete defects only, each in one of four kinds: contradiction
     (the target disagrees with itself or its authority), unworkable (done or
     run as written it would not work, including statements false of the
     tree or of an outside tool, bugs, and existing behaviour the change
     breaks although neither its authority nor an existing contract asks for
     that change), design-gap (a case the ordinary path always reaches is left
     open, or behaviour the authority requires is missing) and over-built
     (handling, special cases or detail that neither the authority nor an
     existing contract leads to, or a split by case where one general rule
     would do);
   - a rare case, input or failure the authority does not name is not a defect
     when left unhandled, and internal implementation code is not a defect
     merely because the authority does not name it;
   - check every fact about an outside tool (CLI, flags, output, service or
     library) in its latest official documentation, and cite the passage and
     source each finding rests on.

   `skills/barecheck/SKILL.md` keeps only the owner's `/barecheck NAME`
   trigger, as today.

2. **One script runs it.** `skills/barecheck/scripts/bare.py` runs a bare
   check and knows nothing of who calls it. It takes the tree to check (a
   read-only copy the caller prepares, as each does today), a statement of the
   target, the authority (text and files to read), a timeout and, when there are
   any, the findings of earlier checks (item 5). It sends the defect text of item
   1, followed by the target and authority, as the first prompt to a fresh
   `claude -p` in that tree, with today's flags (Now), `--effort xhigh` among
   them. `scripts/investigate.py` and `outside_check.py`'s Opus check call it
   and keep no checking text, answer form or `claude` invocation of their own.
   Each `claude` call `bare.py` makes gets the whole timeout it was handed:
   `CLAUDE_TIMEOUT` (1800 s) from the investigation, and none from the outside
   check, which passes `None` and so runs each call until it ends
   (docs/specs/escalation.md item 10, which removed the 30 minutes of
   「呼び出しごとに 30 分」). A failed call is its caller's to handle, as today: the
   investigation retries within `BARE_ATTEMPTS`, and a failed outside check
   stops the round as `outside_incomplete` or `outside_unreadable`.

   `bare.py` passes the investigation's permissions of today for every caller:
   `--tools Read,Glob,WebSearch,WebFetch`, `--allowedTools Read Glob WebSearch
   WebFetch` and no `--disallowedTools`; the outside check's `OPUS_ALLOWED` and
   `OPUS_DISALLOWED` go (owner, 2026-11-13, 「investigation にそろえる」).

3. **One answer form.** `bare.py` owns the answer form for every caller: each
   finding has its kind, the finding sentence, the passage it is about (path, line, text) in the tree to check
   (where the defect is, or, for something missing, the place it belongs), and its
   sources (repository path, line and text, or an official page's URL and the
   quote relied on). A finding carries no severity (docs/specs/escalation.md
   item 4). The Opus outside check asks for no further material: it
   reads the tree itself, as today.

4. **Each caller hands what it already holds, and alone decides what follows.**
   - The investigation hands the Spec as the target, and the idea row's
     `summary`, as what this work was asked to do (`owner_words` on a row
     recorded before docs/specs/discard-words.md), and the failure records it
     gathered as the authority, as `bare_check` builds them, and the investigation branch's tree as the tree to check; it
     delivers the findings to the investigate agent's tab, as today.
   - The outside check hands the judged commit's change as the target, and as
     the authority the row, its Spec and the lane review judgments that
     `material_sections` builds today (`docs/specs/lane-review.md`). It writes
     each finding as the line `round.py` reads,
     `finding: path:line sentence`, from its
     passage's path and line, and as the sentence its finding sentence
     followed by each of its sources, `path:line "text"` or `url "quote"`, all
     on one line. So the line carries the Spec or contract passage the finding
     cites, as today's `prompt()` makes the sentence carry it, and the fixing
     reviewer, handed that line as an open item, can tell a spec mismatch from
     a bug claim (`harness/workers/scripts/_common.py`). That line form is the
     lane's record, not a checking answer form.

   The text of item 1 does not tell the checking agent where its findings go
   or what follows them.

5. **Reconsidering, for both callers.** `bare.py` starts every first call
   with `--session-id` set to a fresh UUID, as both callers do today. When it
   is handed earlier findings, it then resumes that session once with `--resume` to reconsider its first
   answer against them, with the same flags and the whole timeout again; the
   second answer is the check's answer. With no earlier findings there is no
   second call. When the check ends, the session's transcript under
   `~/.claude/projects` is removed, as both callers remove theirs today.
   - The reconsider message is one text for every caller, written in
     `skills/barecheck/reference/check.md` as its own part after the defect
     text and sent only in the resumed turn, followed by the earlier findings,
     verbatim and grouped by the check that gave them. It says that each
     earlier finding was handed on to be handled, and may since have been
     fixed, closed, decided by the owner or left open, so the current target
     the session has read is the result of handling them; that each finding's
     citations point into the tree as it was at that check; and to decide for
     each finding of its first answer whether to withdraw, keep or adjust it,
     answering in the same form. It sets no further rule for that decision.
   - The investigation hands every entry of `bare-history.json`, as
     `docs/specs/review-recheck.md` describes; entries hold `bare.py`'s
     findings (item 3).
   - For a lane, `round.py` hands `outside_check.py`, and `outside_check.py`
     hands `bare.py`, the findings of every completed outside check of every
     earlier round in its round directory, one group per check, as each
     `round-N.json` records them in `outside_checks`. A round's first outside check and its repeat by the
     other family (item 6) are handed the same earlier rounds.
   - `docs/specs/review-recheck.md` is brought to this one message and to its
     use by both callers.

6. **The repeat stays.** `round.py` still repeats an outside check with no
   finding on the same commit by the other family (docs/specs/escalation.md
   item 4); while
   `_dev/farm/codex-paused` exists both checks run on Opus through `bare.py`
   (owner, 2026-11-13).

7. The owner's `/barecheck NAME` still starts the investigation bare check, as
   `skills/barecheck/SKILL.md` describes today.

## Non-goals

- Codex. When `client_for` in `outside_check.py` chooses Codex for a check,
  that Codex conversation keeps its present prompt, answer form and material
  rally (owner, 2026-11-13: Opus only), except that the answer form has no
  `severity` (docs/specs/escalation.md item 4) and the conversation has no
  time limit (item 10).
