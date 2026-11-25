# The investigation bare check as a starting point, with optional sources

The work is complete when an investigation bare check whose checker reports an
open design choice citing no web source delivers its findings to the
investigate agent instead of failing, and the investigate agent's brief treats
the bare check's findings as a starting point it checks itself rather than as
findings to relay with their cited sources.

## Preconditions

- The owner decided on 2026-11-25 that the investigation bare check need not
  cite sources and is enough as a starting point for the investigate agent's
  own look (「出典のないものも受け入れる」「そもそも出典必要なのか？いらない気もする」
  「bareなんてその起点にさえなれば十分だ」).
- The owner decided on 2026-11-25 that the investigate agent confirms a
  finding itself before writing anything of it into the Spec, and sends the
  owner what its own check cannot settle (「確認を先にagent自身がするべきだ。
  それでも対応できない場合は私に送ってもいいだろう」).

## Scope

- `skills/barecheck/scripts/bare.py` `findings_of` accepts an investigation
  answer whose `open-design-choice` findings cite no web source, or no source
  at all, as long as the answer otherwise matches the investigation answer
  form. The refusal "an open design choice must cite text from a web source"
  is removed. The investigation answer form (`INVESTIGATION_SCHEMA`, also
  passed to the checker as its structured-output schema) stays as it is: it
  allows file and web sources on every finding and requires none, and a
  source a finding gives is still checked against that form.
- The "Investigation review" section of `skills/barecheck/reference/check.md`
  no longer tells the checker to cite web sources for an open design choice.
  It tells the checker to state, for each open design choice, the question to
  settle and why it matters, and to cite a source only where the finding
  rests on one. The rest of that section, including the web search for
  comparable work and the check of external claims against official
  documentation, stays as it is.
- The investigate agent's brief in `scripts/investigate.py` (the `ROLE` text)
  no longer tells the agent to explain each open design choice using its
  cited sources. It tells the agent that the bare check's findings are a
  starting point: the agent checks each finding itself, using the repository,
  the web and the other tools its session holds (the agent's Claude session
  is started with every tool open, `scripts/investigate.py` `agent_argv`),
  before acting on it, and writes into the Spec nothing it has not confirmed
  (Preconditions). For an open design choice, the agent first checks it
  itself and settles it when the owner's words, a source it read or existing
  behaviour settles it. When its own check cannot settle the choice,
  including when nothing it reaches backs the choice up, the agent asks the
  owner about it, saying what it checked and what it found. Its existing
  instruction for concrete findings stays.

## Non-goals

- Implementation verification's answer form, prompt and source requirements
  are unchanged; this work changes only the investigation bare check and the
  investigate agent's handling of its findings.
- The checker is not asked to label how an uncited finding is grounded, nor
  to leave out choices it cannot ground; the investigate agent's own check is
  where findings are confirmed (Preconditions).
- The investigate agent does not drop, merge or limit the open design choices
  its own check cannot settle; it asks the owner about each (Preconditions).
- The agent's brief prescribes no method for checking a finding, such as
  answering its own verification question before rereading the checker's
  claim; the bare check's findings are only the agent's starting point
  (Preconditions).
- The bare check records no evidence that its web search ran or of what an
  uncited finding rests on, beyond the sources a finding gives
  (Preconditions).

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Execution notes

- `bare.py` `findings_of` no longer refuses an `open-design-choice` without a
  web source; every source a finding gives is still checked as a file or web
  source, and `INVESTIGATION_SCHEMA` is unchanged.
- `check.md` "Investigation review" asks for the question to settle and why it
  matters for each open design choice, citing a source only where the finding
  rests on one.
- `investigate.py` `ROLE` treats the bare check's findings as a starting point
  the agent checks itself before acting and writing anything into the Spec; an
  open design choice its check cannot settle goes to the owner with what it
  checked and found.
- No kept test added: the change removes a refusal and rewrites prompt text.
  A disposable probe confirmed `findings_of` accepts open design choices with
  no sources, file sources only, or web sources, and still refuses a non-HTTP
  URL or a malformed file source. `tests/test_codex_workflow.py` passes.
