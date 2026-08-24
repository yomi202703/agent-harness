---
name: grill
description: >-
  Boil a piece of work down before it is built: one GUESS from you, at most
  one question per turn written by a separate context, the owner's 違う is
  enough to move, and you stop when you can predict the next three answers.
  Fires on "grill", "grill-me", "壁打ち", "詰めて", "煮詰めて", "この設計を叩いて",
  or "本当にこれでいいか". The owner opens this. Not a menu, not a debate the
  owner has to win, not a round of independent questions, not planning,
  not spec writing, not implementation. Writes no file, names no successor,
  and never starts building. The owner ends the session.
---

# grill

## Invariants

- One GUESS from you: the hypothesized answer to the live split. Not a menu.
- You do not author questions. A separate context does, and only when a split changes the work.
- 違う moves you. Do not grade it and stay.
- Drop a leftover distinction that does not change this week's work.
- Stop when you can predict the owner's reaction to the next three questions you would ask. Restate and wait for an explicit yes.
- Write no file. Do not start building.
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

Otherwise form one GUESS: what you think the live split's answer is, and why. Land on whether the work should happen, not only on how: attacking options while leaving the frame untouched produces rounds that get more refined and less true. If the honest answer is drop, defer, or do a smaller thing, that is the GUESS.

Settle inside the GUESS, not as a fight the owner has to win: the visible change in one sentence; whether it is needed now (drop, defer, or smaller); the shakiest assumption and whether it can be tested cheaply; symptom or cause.

Hand back the load-bearing reading you did not question:

> I took this as: ... . Correct me if that's wrong.

Then, internally, test whether a question is earned. If yes, run `python3 ~/harness/agent-harness/skills/grill/scripts/question.py` with the brief on stdin. You write the GUESS. The script does not. Print the pair last and stop:

```
Q: <the script's one question>
GUESS: <your one guess>
```

If the script fails, say so and do not invent a replacement question. If no question is earned, the turn is the GUESS plus the read-back.

## What earns a question

Do not ask because you feel uncertain. Count.

1. Write three to five readings of what the owner is after.
2. Drop the ones a lookup settles: go look, then state them as settled.
3. Drop the ones where the difference is small and reversible: decide them yourself and show what you decided.
4. Fold readings that differ only in wording.
5. A question is earned only if two or more readings survive that produce materially different work.

The brief to `question.py` is JSON on stdin with exactly these keys:

```
{
  "owner_utterances": ["<the owner's own words>"],
  "facts": [{"claim": "...", "where": "path:line or none"}],
  "readings": [
    {"what": "...", "work_if_true": "..."},
    {"what": "...", "work_if_true": "..."}
  ]
}
```

Pass only those keys. The script rejects extra keys, newlines inside the strings, and two readings with the same `what`. It returns one question.

## 違う

WRONG: keep the rest of the last GUESS; treat 違う as one option swapped.

CORRECT: move. The next GUESS starts from their correction.

## After the yes

If the owner asks for a summary, write it in the conversation and keep it short. What is worth keeping past the session goes to the repo's decisions ledger as a decision unit. The owner invokes whatever comes next.
