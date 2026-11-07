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
   Each round starts a fresh background Opus investigator in a disposable clone
   of a snapshot of current HEAD, visible Specs and earlier owner words.
   That same role investigates, edits `docs/specs/NAME.md` and asks the owner
   questions. The investigation ref names the latest round's snapshot.
   After an investigator asks no question, a separate bare check sees only the
   published Spec and repository, with web tools to check outside facts. Its
   findings automatically start the next round; the investigator fixes what
   checked sources or owner words settle and asks the owner only the rest.
   A failed bare check retries automatically, up to three attempts. Only three
   failed attempts in a row leave the round not admittable. At most three
   rounds in a row start from findings; the fourth round with no question can
   be admitted even when findings remain.
   The main session writes no part of any brief or bare-check input, relays no
   finding, and does not edit the Spec. Use `investigate.py wait --name NAME`.
   One wait may time out while an investigator, bare check or automatic round
   is still running: the default wait is 3600 seconds, and one round can take
   the investigator timeout plus three bare attempts, with up to four rounds
   per command. When a wait times out, wait again.
   On failure, read the error named in status.json and report it. A failed
   round preserves the last published Spec and cannot satisfy admission.
   When `bare.state` is `failed`, tell the owner the reasons in `bare.failed`.
   Say nothing about a failed bare attempt that was retried.
4. After a round completes, read `_dev/explore/NAME/round-N/report.md` and
   `docs/specs/NAME.md` in full. The report shows each of the five fixed
   questions, with each claim marked `source-match`, `source-mismatch`, or
   `no-source`. A source match checks quoted text only; assess the claim
   yourself. `looked_at` is self-reported. When the latest round is completed
   and `bare` is not failed, tell the owner it can be admitted and, in the
   same message, the number of findings remaining: `bare.findings` in the
   status printed by wait, or 0 when bare was skipped. Give only the number,
   not the findings. A positive count remains only when `next_round` has a
   `limit` or `failed` entry.
5. When the round has questions, show its `Questions for the owner` section
   unchanged, with no question, summary, suggested answer or opinion added.
   The owner's next `/investigate` about NAME's Spec is passed verbatim to
   `python3 /path/to/agent-harness/scripts/investigate.py answer --name NAME --owner-words WORDS --transcript PATH`.
   This starts the next round of the same investigation; repeat steps 3–5.
   It is accepted after either a completed or failed round, even when there
   were no questions. Each round sees all earlier owner words, questions and bare findings
   and the last published draft. Do not start two rounds at the same time.
6. Admission needs the owner's separate adoption words. Use
   `python3 scripts/todo_v3.py admit --spec docs/specs/NAME.md --investigation NAME --owner-words ADOPTION --why REASON`.
   The latest round must be completed and a failed bare check refuses admission,
   naming the investigation. Completed or skipped bare checks and unanswered
   questions do not block adoption. Readmitting an existing Spec needs no new investigation.

To re-check an answer without running any commands it contains, use
`python3 /path/to/agent-harness/scripts/investigate.py verify --answer FILE`
from the repository snapshot it cites.
