# Harness skeleton: design draft v2

Status: background. Its first step is admitted as docs/decisions/units/d-ah-20261008-171106.md, which governs wherever this text differs: an admitted spec is never revised (a wrong spec stops the run and the owner answers with a new unit), the owner sets acceptance criteria while the writer designs verification, and section 5 is answered. Nothing deferred here is authorized. v2 was written after the chatgpt-app review 6ac68fcf of v1 and a check against 42 agent-harness repositories (GitHub, >5k stars, pushed after 2026-09-08; 18 load-bearing claims re-verified against pinned files: 11 confirmed, 7 confirmed with qualifications, 0 refuted).

Owner's words, 2026-10-08:
- 「read-onlyのscannerなのに、対象一覧を渡すためだけに余計なwritable state＝temp fileを持っているのは本当に必要か？」
- 「そもそもreviewerのreview方法自体が定義されているのかが怪しい。... ただし現在のreveiewerの役割はどちらかというとunitに忠実であるか、だと思うんだよな。そこはむしろ集中してほしいポイントだ。」
- 「となるとbareはただの意見役に同時にするべきとも見えるんだよな。だって彼らは全てを知るわけではないから.そもそもどうrepoぜんようを知らせるか自体もまだ厳密定義化できていないようにも見える.」
- 「そもそも俺の今の構想だとseats自体がいらない可能性が出てきた。。。だってseatsより前に全て済んでいる前提だから.」
- 「3 seatsはseats自体が修正をしない、という設計自体が間違っている可能性が高い」
- 「加えてunitの書き方自体が間違っているか？今がどのような書き方なのかがわからないがここも厳密なフォーマットを指定するよう再設計した方が良さそうだ外部から情報を引っ張ってきてほしい。」
- 「閉じましょう。もっと広い修正.ハーネスの骨格自体の話になりそうです.」
- 「ちょっとGHから強いharness repoを探すべきだな.」

## 1. The root, narrowed

The first real grill-run (unit d-ah-20261008-003241, lane abandoned at c6e97f5b) established one thing firmly:

> grill-run verifies after the baseline but does not validate before it, and the baselined object does not
> separate what the owner asked from how it is built, how it is checked, and what may change without the owner.

Everything else in v1 (six seats replaced, a repository ontology, a four-way claim taxonomy, mutation on every
unit) is a hypothesis from n=1 and is deferred until measured.

Corrections to v1's diagnosis:
- "Finders cannot repair" was the wrong root. Independent assessors should not build. What failed was routing:
  the controller could not tell a test-fixture change from a change to the frozen decision.
- "26 passing cases were a positive control" was wrong. A control must differ only in the variable the claim is
  about.
- "Agents need a repository model" is weak evidence. The read-only-scanner question needed only local purpose and
  code. Declaring `forbidden_effects` would turn today's question into tomorrow's unexamined axiom.
- Missing from v1: the evidence machinery (oracles, fixtures, shims, sandbox rules) is a first-class object; a
  fresh session is not independence; the execution environment is an unstated contract.

## 2. What other harnesses do (verified)

| problem | mechanism | where |
|---|---|---|
| intent vs build guidance | Only the owner-authorized intent is passed to review as authority; supervisor-added build instructions are kept separately and cannot expand the ask; reviewer language cannot amend the contract. | kunchenguid/firstmate@2ce57d0 AGENTS.md:383-385, bin/fm-dod-lib.sh:358-365 |
| shape vs obligations | The approved solution shape stays in the plan; checks are a separate frozen set of obligations, each with a named executable proof; a fresh verifier confirms each named test exists and ran, and injects faults to expose non-discriminating tests. | tech-leads-club/agent-skills@120b676 tlc-spec-lean/references/checks.md:3-27, verify.md:15-24,104-106,189-193 |
| independence by information path | The reviewer gets artifact and contract in a fresh context with the author's claim and reasoning stripped; the orchestrator re-reads the artifact per finding and classifies it as contract misread, actionable defect, accepted trade-off or noise; three cycles, then the user. | addyosmani/agent-skills@1401c8b doubt-driven-development/SKILL.md:77-106,170-191 |
| bounded repair | Re-review is scoped to the findings list and the fix diff; each finding gets ADDRESSED/NOT ADDRESSED with file:line; only new breakage from the fix extends the loop; out-of-scope observations go to a ledger; cap five rounds, fresh stronger implementer at rounds 4-5, residuals ruled on explicitly. | obra/superpowers@8ca22db subagent-driven-development/SKILL.md:372-425, re-review-prompt.md:57-95 |
| oracle protection | Audit the test before fixing; run it on the unfixed base; the same assertions must pass on the candidate; a changed test redoes the baseline and keeps both records. | omnigent-ai/omnigent@3625173 dev/resolve-agent/skills/resolve-repro-audit/SKILL.md |
| verification quality as state | A task's verification is one of live-ui-verified, unit-test-verified, type-check-only, verifier-blocked, verifier-failed; environment-blocked is distinct from failed; a later verifier overrides a self-report. | cursor/plugins@d0ef80d orchestrate/skills/orchestrate/reference |
| finding identity and recurrence | The engine owns finding ids; a resolved finding reported again restores the earlier human disposition or reopens as unresolved; escalations are linked, not duplicated. | awslabs/aidlc-workflows@ef781be core/tools/aidlc-review-brief.ts:188-385 |
| mechanical check before approval | At least one mechanical check must execute and pass; model review can only withhold approval. | Q00/ouroboros (src/ouroboros/evaluation) |

Not found in any of the 42: a stage that questions the problem itself before the plan is fixed. The nearest is
independent plan review (Yeachan-Heo/oh-my-claudecode: Architect and Critic read the same frozen plan, neither
sees the other). Pre-baseline validation is therefore ours to design, with NASA IV&V's verification/validation split
as the reference, not an existing harness.

## 3. First unit: baseline semantics and pre-baseline validation

One unit, built and then exercised on the scanner case before anything downstream changes.

### 3.1 The spec beside the decision unit

The decision unit stays the governance record of why, unchanged and validated as today. grill-run reads a second
file, the spec, named by the unit with its hash. Normative text lives in the spec only; the unit points to it.

Minimal fields (no EARS mandate, no Given/When/Then mandate, no design-word lint):

| field | holds | who may change it after baseline |
|---|---|---|
| `intent` | the owner's words and the problem, with evidence ids | owner |
| `requirements` | `REQ-n`, one observable property each | owner |
| `constraints` | `CON-n`, design the owner fixed | owner |
| `environment` | assumptions the build and checks run under (sandbox writable roots, TMPDIR, platforms) | owner |
| `verification` | `VER-n`: `verifies: [REQ...]`, method (test / analysis / inspection / demonstration), oracle | oracle: owner; harness around it: autonomous, with the omnigent rule |
| `freedom` | what the writer and repairs choose | n/a |
| `scope` / `non_goals` | paths and what this spec does not do | owner |

Lint (a script): ids unique; references resolve; every REQ has at least one VER; every VER has an oracle or a
named method; every path in `scope` exists.

"Freeze" becomes "baseline": only the owner revises it, and a revision is a normal recorded transition (a new spec
hash, the old one kept), not a violation.

### 3.2 Pre-baseline validation

One validator, run once on the draft spec before the admission review. Input: the owner's words, the draft spec, the
affected files, read-only search, and permission to ask for more. Questions, fixed:

- Is this the right problem, at the right level?
- Is there a removal that makes the repair unnecessary?
- What assumption, if false, makes this decision wrong?

Output: claims with what was observed, what is unknown, and what it asks to see. It has no authority; the session
answers its requests and the owner decides. Record what it asks for: those requests are the evidence for whether a
repository model is needed and what it must contain.

### 3.3 Done means

The unit is done when the scanner's temporary-file question goes through it: draft spec, validator, owner decision,
admission review, baseline. The result (write-free or `${TMPDIR}` templates) is the owner's decision, not this
unit's.

## 4. Deferred, with what would trigger each

| item | do when |
|---|---|
| Route findings by the spec's change authority (autonomous repair with recertification by an agent that did not see the repair's rationale; owner for REQ/CON/oracle/environment) | after 3.1 lands, since routing reads its table |
| A common finding schema, with existing seats plugged in, measuring unique / duplicate / out of scope / repaired per seat | with the routing change |
| Removing or replacing seats | after several runs of that measurement |
| Claim-kind evidence rules beyond observation vs inference | when a run is misrouted by the two-way rule |
| Verification quality as row state (cursor's five values) | with the finding schema |
| Repository model | when the validator's recorded requests repeat |

Not yet queued: the BOM-less UTF-16 bypass in leak_scan.sh, and `integrate.sh` leaving main mid-merge on a
conflict. A queue row must name its decision unit, and neither has one; each is queued with its own unit.

## 5. Questions for the owner

1. The first unit is 3.1 + 3.2 only, tested on the scanner case. Agree?
2. The validator: one bare agent (web search, GH/arXiv APIs, read-only tree), or ChatGPT, or both side by side for
   the first few units to compare?
