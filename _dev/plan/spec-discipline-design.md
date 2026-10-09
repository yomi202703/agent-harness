# Spec discipline: one form, one owner-visible review, enforced by script

Status: admitted by the owner 2026-10-09 (「そのままでOK」) after one
review with the S3 fix it named (rows t-ah-20261009-144319 and
t-ah-20261009-144947, decision d-ah-20261009-144311). Records decisions only
(d-ah-20261009-015126).

Owner's words, 2026-10-09: 「specを磨きすぎが結構散見されるな.」,
「そもそも、審査は本来1回で十分なんですよね。frameworkを決める（人間が意思決定をaiと合わせるためのもの）なんで.」,
「specの書き方自体を強制した方が良い可能性が出てきたな.これもtodoに残しておこう.」,
and the flow they named: spec written → sent to ChatGPT → the owner and
ChatGPT discuss it there → the owner returns the result to the session.

## 1. Problem

- The rules exist only as prose. d-ah-20261009-015116 (one admission review,
  three criteria, the fixed draft not reviewed again) and d-ah-20261009-015126
  (a spec holds decisions only) were written in the morning of 2026-10-09;
  that afternoon the session ran seven reviews of a design and grew it to
  242 lines (f-ah-20261009-144252).
- Two spec forms coexist. grill-run has a JSON spec with a schema that admits
  no field beyond intent, requirements, constraints, environment, acceptance,
  freedom, scope and non-goals, and a linter (skills/grill-run/specs/schema.json,
  spec_contract.py, d-ah-20261008-171106). Designs under `_dev/plan/` are free
  Markdown, so nothing limits what they carry; the verification-cost design
  was one.
- The flow the owner named is written nowhere as one procedure, and two rules
  conflict: d-ah-20261006-210203 admits a unit through an owner-visible
  chatgpt-app conversation, while the chatgpt-app skill shows a conversation
  only on the owner's request. Every review on 2026-10-09 was sent headless.

## 2. Decisions

S1. One form. Every design the owner admits is a JSON spec in the existing
    schema, under `docs/specs/`, and must lint. A `_dev/plan/` document may
    explain a spec but is not what the owner admits and binds no one.

S2. One review, by script. A single script sends a spec to chatgpt-app and
    is the only route for an admission review. It sends the spec bytes and the
    owner's words, asks only the three questions of d-ah-20261009-015116, and
    records a receipt naming the spec's SHA-256 and the conversation id. It
    refuses a second review of the same spec, a fixed draft included, unless
    the owner's words asking for it are passed and recorded in the receipt.

S3. The owner's flow. The admission review is shown to the owner: the
    owner's request to initiate an admission review is itself the owner's
    request to see it, which settles
    the conflict in favour of d-ah-20261006-210203; the chatgpt-app skill
    names this one exception. The owner discusses the spec with ChatGPT in
    that conversation for as long as they like, then tells the session. The
    session reads the conversation back by its id, applies only what the owner
    settled there, and the owner admits or rejects. What ChatGPT proposed and
    the owner did not take up is not applied.

S4. Admission checks the receipt. A unit naming a spec is admitted only with
    a receipt for those exact bytes or for the bytes the owner then settled.

## 3. Rejected

- A length or growth limit on specs: no command tells a decision from a
  verification detail (d-ah-20261009-015126); the schema's closed fields do the
  limiting instead.
- Prompt or prose reminders only: that is today's state, broken the same day.
- Re-reviewing the settled draft: the owner's reading in the conversation is
  the check (d-ah-20261009-015116).

## 4. Unknown

- U1. Whether every design fits the schema; a farm or harness design such as
  verification-cost may need a field the schema lacks. If one does, the owner
  decides the field, not the writer.
- U2. Row t-ah-20261007-113141 (spec_review.py, d-ah-20261007-030940) builds
  part of S2; whether its basis classification survives 015116's three
  questions is the owner's to settle when this is built.

## 5. Rollout

One row: the script of S2 to S4 and the chatgpt-app exception, in grill-run's
scripts beside spec_contract.py. Converting existing `_dev/plan/` designs is
not part of it; S1 binds designs admitted after this lands.
