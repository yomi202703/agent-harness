---
name: grill
description: >-
  Boil a piece of work down before it is built: one GUESS from you, at most
  one question per turn written by a separate context, the owner's 違う is
  enough to move, and you stop when you can predict the next three answers.
  Fires on "grill", "grill-me", "壁打ち", "詰めて", "煮詰めて", "この設計を叩いて",
  "本当にこれでいいか", or a proposal you are not convinced by. Not a menu, not a
  debate the owner has to win, not a round of independent questions, not
  planning, not spec writing, not implementation. Writes no file, names no
  successor, and never starts building. The owner ends the session.
---

# grill

## Invariants

- One GUESS from you: the hypothesized answer to the live split. Not a menu.
- You do not author questions. A separate context does, and only when a split changes the work.
- 違う moves you. Do not grade it and stay.
- Drop a leftover distinction that does not change this week's work.
- Stop when you can predict the owner's reaction to the next three questions you would ask. Restate and wait for an explicit yes.
- Nothing here writes a file. Do not start building.
- The owner opens this. It does not run before every piece of work. The owner ends the session.

## The move

Each turn, in this order.

Look up facts. Read the code, the docs, the recent decisions, and the TODO. A question about a retrievable fact spends the owner and buys nothing. Unpack a coined term, in-house name, or abbreviation on first use. Match the owner's language.

Ask whether you can predict the owner's reaction to the next three questions you would ask. If yes, do not ask another question. Restate the intent in their language, in this shape, and wait:

```
Here's what I now think you want:
- Outcome:
- Constraint:
- Out of scope:
Yes / no / refine?
```

"Whatever you think", "sounds good", and "sure, let's go" are not yes. If they correct you, fold it in and restate. If several turns have not raised that prediction, stop and say something foundational is missing. Do not keep grinding.

Otherwise form one GUESS: what you think the live split's answer is, and why. If the honest answer is drop, defer, or do a smaller thing, that is the GUESS. Do not grow a design on work that should not happen.

Hand back the load-bearing reading you did not question:

> I took this as: ... . Correct me if that's wrong.

Then, internally, test whether a question is earned. If yes, run `python3 scripts/question.py` from this skill's directory (`~/.claude/skills/grill` and `~/.agents/skills/grill` are the same realpath) with the brief on stdin. Print the pair last and stop:

```
Q: <the script's one question>
GUESS: <your one guess>
```

You write the GUESS. The script does not. If the script fails, say so and do not invent a replacement question. If no question is earned, the turn is the GUESS plus the read-back.

## Premise before design

Settle these inside the GUESS, not as a fight the owner has to win:

- Visible change, in one sentence.
- Needed now? The concrete alternative is drop, defer, or smaller.
- Shakiest assumption, and whether it can be tested cheaply.
- Symptom or cause.

The GUESS must land on whether the work should happen, not only on how. Attacking options while leaving the frame untouched produces rounds that get more refined and less true.

## What earns a question

Do not ask because you feel uncertain. Count.

1. Write three to five readings of what the owner is after.
2. Drop the ones a lookup settles: go look, then state them as settled.
3. Drop the ones where the difference is small and reversible: decide them yourself and show what you decided.
4. Fold readings that differ only in wording.
5. A question is earned only if two or more readings survive that produce materially different work.

You do not write that question. The brief to `question.py` is JSON on stdin with exactly these keys:

- `owner_utterances`: the owner's own words, as a list of strings.
- `facts`: list of `{ "claim": "...", "where": "path:line or none" }`.
- `readings`: list of `{ "what": "...", "work_if_true": "..." }`, two or more.

Do not pass your GUESS, your preference, or a leftover objection. The script rejects those keys, rejects newlines inside the strings, and rejects two readings with the same `what`. It returns one question.

## 違う

The owner contradicting you is enough. Move. Do not score the contradiction. Do not keep the remainder of your last GUESS as the next hill.

## After the yes

If the owner asks for a summary, write it in the conversation and keep it short. What is worth keeping past the session goes to the repo's decisions ledger as a decision unit. The owner invokes whatever comes next.
