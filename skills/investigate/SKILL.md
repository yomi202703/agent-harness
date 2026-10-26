---
name: investigate
description: Gather checked material before writing a Spec, only when the owner starts /investigate with their words.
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
   from actual evidence. `--dry-run` checks composition but runs no readers
   and cannot satisfy admission.
3. Wait for `_dev/explore/NAME/status.json` to become `completed` or `failed`.
   The tool starts fresh background Claude and Codex readers on separate
   clones of the same commit. Codex dispatch follows the codex-ops skill.
   Do not write the Spec while the run is pending. On failure, read the named
   side's error and report it; a failed run does not satisfy the order.
4. Read `_dev/explore/NAME/report.md` in full. It shows both answers for each
   of the five fixed questions, with each claim marked `source-match`,
   `source-mismatch`, or `no-source`. A source match checks quoted text only;
   assess the claim yourself. `looked_at` is self-reported. Retain differences
   between investigators when using their material.
5. When the report's `Questions for the owner` section holds any question,
   show that section to the owner as it stands, with no question, summary,
   suggested answer or opinion added, and wait. The owner answers by typing
   `/investigate ANSWERS`. That command answers NAME's questions and does not
   start a new investigation. Then run
   `python3 /path/to/agent-harness/scripts/investigate.py answer --name NAME --owner-words ANSWERS --transcript PATH`
   with ANSWERS verbatim. When the section holds no question, skip this step.
6. Only after reading the completed report, run
   `python3 /path/to/agent-harness/scripts/investigate.py write-spec --name NAME [--spec SPEC]`
   from the investigated repository. Wait for
   `_dev/explore/NAME/spec-status.json` to become `completed` or `failed`;
   on failure, read its reason and report it. The main session writes no part
   of the writer's brief or of the Spec and does not edit the Spec. New
   admission uses `python3 scripts/todo_v3.py admit --spec SPEC --investigation NAME --owner-words ADOPTION --why REASON`.
   The adoption words are separate from the investigation command. Readmitting
   an existing Spec does not require another investigation.

To re-check an answer without running any commands it contains, use
`python3 /path/to/agent-harness/scripts/investigate.py verify --answer FILE`
from the repository snapshot it cites.
