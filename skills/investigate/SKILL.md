---
name: investigate
description: Investigate, write and refine a Spec in disposable rounds, only when the owner starts /investigate with their words.
---

# investigate

Only the owner starts this workflow by typing `/investigate WORDS`. Never start
an investigation on the session's own judgement, paraphrase the owner's words,
or manufacture transcript evidence. The tool checks the command arguments in
the current session's transcript; only human-origin user commands count.

Follow these steps in order:

1. Prepare a disposable observations JSON list. Each item is exactly
   `{"path":"repository-relative file","line":1,"text":"literal text on that line"}`
   or `{"argv":["git","log","-1","--format=%s"],"expect_contains":"literal output"}`.
   Commands must be read-only: `git log/show/grep/blame/ls-files/rev-parse`,
   `grep`, `ls`, or `wc`. Supply observations only, with no suspected cause,
   search range, extra question or instruction. An empty list is allowed.
2. From the repository to investigate, run the harness tool:
   `python3 /path/to/agent-harness/scripts/investigate.py brief --name NAME --owner-words WORDS --observations FILE --transcript PATH`.
   Use a fresh single-component NAME and the current session transcript PATH.
   Pass WORDS verbatim; repeat `--owner-words` only for additional human
   `/investigate` commands in that transcript. A refusal must be corrected
   from actual evidence. `--dry-run` composes round 1 but starts no instance
   and cannot satisfy admission or be continued; a real run uses a fresh NAME.
3. Wait for `_dev/explore/NAME/status.json` to become `completed` or `failed`.
   Each round starts one fresh background Opus instance in a disposable clone
   of a snapshot of current HEAD, visible Specs and earlier owner words.
   That same role investigates, edits `docs/specs/NAME.md` and asks the owner
   questions. The investigation ref names the latest round's snapshot.
   The main session writes no part of any brief and does not edit the Spec.
   On failure, read the error named in status.json and report it. A failed
   round preserves the last published Spec and cannot satisfy admission.
4. After a round completes, read `_dev/explore/NAME/round-N/report.md` and
   `docs/specs/NAME.md` in full. The report shows each of the five fixed
   questions, with each claim marked `source-match`, `source-mismatch`, or
   `no-source`. A source match checks quoted text only; assess the claim
   yourself. `looked_at` is self-reported.
5. When the round has questions, show its `Questions for the owner` section
   unchanged, with no question, summary, suggested answer or opinion added.
   The owner's next `/investigate` about NAME's Spec is passed verbatim to
   `python3 /path/to/agent-harness/scripts/investigate.py answer --name NAME --owner-words WORDS --transcript PATH`.
   This starts the next round of the same investigation; repeat steps 3–5.
   It is accepted after either a completed or failed round, even when there
   were no questions. Each round sees all earlier owner words and questions
   and the last published draft. Do not start two rounds at the same time.
6. Admission needs the owner's separate adoption words. Use
   `python3 scripts/todo_v3.py admit --spec docs/specs/NAME.md --investigation NAME --owner-words ADOPTION --why REASON`.
   The latest round must be completed; unanswered questions do not block
   adoption. Readmitting an existing Spec needs no new investigation.

To re-check an answer without running any commands it contains, use
`python3 /path/to/agent-harness/scripts/investigate.py verify --answer FILE`
from the repository snapshot it cites.
