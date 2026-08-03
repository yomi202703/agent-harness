---
name: parallel-ideation
description: >-
  Run several ideation or brainstorming skills in parallel on one subject and turn their outputs into a single synthesis that preserves where they disagreed.
  Use when the user asks to run multiple ideation, brainstorming, or design-thinking skills in parallel on the same subject and synthesize the results.
---

<!-- maintainers: this is the public, installer-facing skill. It lives in agent-harness and is installed from that repo's registry like every other skill in this fleet; it was moved here from firstmate/skills/ on 2026-08-03 because a hand-made symlink out of a project repo bypassed the one-installer invariant. The firstmate-internal counterpart lives at firstmate/.agents/skills/parallel-ideation/SKILL.md - deliberately a separate file with no shared code or environment branching. Keep this one standalone, with no private project paths, tool assumptions, or environment branching: it must run in a home where nothing else in this fleet is installed. -->

# parallel-ideation

Coordinate several different ideation or brainstorming skills against one subject so their disagreement, not only their overlap, becomes the deliverable.
This skill is generic over the roster: the user supplies which skills run at intake, and nothing here hard-codes a particular ideation skill, plugin, or tool.
The procedure has five stages.
Follow them in order; do not improvise a parallel loop while the user is waiting.

You are the coordinator for the whole run.
Everything below that says "you" is the coordinator's own work, and every other agent in the run is a worker.

## Why this exists

One ideation skill yields one question set.
Several different skills on the same raw subject yield several different question sets, and the resolution comes from the friction between them.
The cost is coordination, and this skill is that coordination written down.

## 1. Intake

1. Capture the subject in one paragraph, in the source's own words.
   Do not summarize, rephrase, or normalize it before the workers see it, because each rostered skill is supposed to interrogate the raw statement.
2. Confirm the roster with the user: which ideation or brainstorming skills run, with one worker per skill.
   One worker runs exactly one rostered skill, so that its output can be attributed to that skill later.
   The roster is user-supplied and may change between runs; never invent a default roster.
3. Confirm that each rostered skill is actually available to the worker that will run it.
   A skill delivered as a plugin for one particular tool can only run where that tool provides it, so the roster can force a worker onto a specific tool.
   Check that against the skill's real delivery surface before dispatch.
   If a rostered skill cannot be provided to any worker in this environment, say so at intake and let the user adjust the roster, rather than discovering it mid-run.
4. Agree a run label, and ask the user directly where this run's artifacts should go in the current project.
   When the user has no preference, use this skill's own default of `.parallel-ideation/<run-label>/`.
   The shared premise note and the synthesis live there, and both paths are named before any worker starts.
   Record whether the location came from the user or from that default, because the version-control handling in stage 2 differs between the two.

## 2. Shared premise note

1. Settle whether this run's artifacts are shared or kept out of version control before writing anything at the run path, rather than leaving it implicit.
   Check first whether the run path is already tracked in version control, and if it is, do not treat it as private and tell the user before writing anything there.
   If it is untracked and the path is this skill's own default, add an ignore entry for the run path in an ignore file in the current directory, and leave staging or committing that entry to the user.
   If it is untracked and the user named the location themselves, do not ignore it on your own initiative: ask whether those artifacts should be kept out of version control, and follow the answer.
   If the working directory is not under version control at all, say so and carry on rather than failing the run.
   Both the premise note and the synthesis land under this path, so this decision covers the whole run and is made once.
2. Create the shared premise note yourself at the run path agreed at intake - `.parallel-ideation/<run-label>/facts.md` by default, or the file the user's own path implies - and remain its only writer.
   Workers never edit this file.
3. Seed it with the raw subject paragraph from intake, plus any fact the user has already confirmed at that moment.
4. Every worker's instructions must tell it to read this note before starting and again after each relayed answer.
5. When a worker runs in a different working directory from yours, give it the absolute path to the note.
   A relative path resolves to nothing, or to an unrelated file, from somewhere else on disk.
6. The note's purpose is to stop the workers drifting into incompatible premises, which would make their reports impossible to compare at synthesis.
7. Append only user-confirmed facts.
   Do not write your own guesses, unconfirmed worker assumptions, or product choices you invented on your own authority.

## 3. Dispatch

1. Start one worker per rostered skill, using whatever mechanism this environment already provides for running several workers at once.
   This skill owns the coordination on top of that mechanism, not the mechanism itself.
   If the environment can only run workers one at a time, run the roster sequentially and say so at close; the rest of the procedure is unchanged.
2. Each worker's deliverable is a written report, never a change to the project's code.
3. Each worker's instructions must:
   - name exactly one skill from the roster for that worker to run;
   - carry the path to the shared premise note, absolute whenever the worker runs in a different working directory, and repeat the re-read rule above;
   - carry the raw subject paragraph without you rewriting it;
   - state that the worker does not talk to the user directly, and that everything reaching the user goes through you;
   - tell the worker to mark every question it raises as blocking or refining, and to stop at the first blocking one rather than guessing an answer;
     a question is blocking when its answer changes what the worker would produce next, and refining when the work can honestly continue without it;
     a worker that carries on past a blocking question is no longer being steered, and everything it produces after that point rests on an assumption it chose instead of on the user's decision, however long the report is;
   - require the worker's report to come back to you directly or be written under the agreed run path, so a worker in a different working directory never leaves its report somewhere you cannot read it.
4. Track which workers are running, which are waiting on a question, and which have finished their report.

## 4. Question loop

1. Collect questions rather than relaying them one at a time as they arrive.
   The batch boundary is that every worker has either stopped on a blocking question or finished, or that a bounded wait has elapsed with open questions.
   Do not widen that boundary by telling the workers to run to completion so the batch comes back bigger.
   Carry AT MOST ONE blocking question per worker into a batch, so a batch is never larger than the roster.
   A worker holding several blocking questions sends its first and holds the rest; they either survive the answer, or they were downstream of it and dissolve.
   The run is meant to be many small rounds, not a few large ones, on the order of the number of rounds the rostered skills would each take on their own.
   Several of the skills a user is likely to roster ask one question per message by their own instructions, and this stage overrides that.
   The override exists to stop three parallel question streams reaching the user at once, and it must not become a reason for a worker to dump a question set and continue unsteered.
   A batch running to dozens of items, or a run that closes in fewer rounds than one of its own skills would have taken alone, is evidence of a degraded run rather than of thoroughness, and is worth saying so at close.
2. Deduplicate across workers before the user sees them.
   Near-identical questions merge into one item that records which workers asked it.
   The same question arriving three times is signal about importance, not three separate questions.
3. Send the user one batch at a time.
   Phrase each item as a decision or clarification in the user's own terms, with the asking workers attributed when that attribution helps.
4. When the user answers, relay each answer only to the workers that asked that question.
   Append every confirmed fact to the shared premise note.
   Tell every worker in the run, including those that did not ask, to re-read the premise note so premises stay aligned.
5. Do not answer a worker's question on your own authority when the question is a product choice that belongs to the user.
   Only user-confirmed facts enter the premise note and the relay.
6. Repeat the loop until every worker has written its report, or a genuine blocker requires the user to act outside this skill.

## 5. Synthesis, verification, and close

1. Every worker must leave a self-contained report before anything of its working state is cleaned up.
   Do not discard a worker's scratch state while its report is still missing.
   When the environment prevents a worker from writing to the run path at all, take its report back directly and persist it yourself at that path, verbatim and marked as the worker's own text, rather than letting the run close with a report that exists only in a transcript.
2. Read every report completely.
3. Produce one synthesis document for the run at a local working path in the current project - for example `.parallel-ideation/<run-label>/synthesis.md`, or another path the user asked for at intake.
   The synthesis must include, at minimum:
   - the raw subject statement used for the run;
   - a short map of which rostered skill each worker ran;
   - the shared findings where the workers agreed, attributed only when attribution still matters;
   - an explicit contradictions section for every material point where the workers disagreed, with each position attributed to the worker that held it;
   - a record of the verification pass below: what inspected the synthesis, and anything that came back as a hole.
4. Do not average, blend, or silently drop a minority position.
   Preserving the contradiction is the deliverable's main value, because agreement between the workers was already cheap to obtain.
5. After the synthesis is written and before the run is closed, run a verification pass over the synthesis document together with the worker reports it was built from.
   The verifiers must be independent of the workers that produced the synthesis, and they are readonly: they return findings only, and you remain the only writer of the synthesis.
   How that pass is implemented is the host's choice - a multi-seat review skill such as `seats` is one example, and a fresh independent reviewer with no part in the run is another.
   Nothing here requires any particular verification tool to be installed.
   The choice is free only among readers the host actually has: when a dedicated multi-seat review skill is installed in this home, use it rather than assembling readers by hand, because a purpose-built one enforces things a hand-assembled pass will not - a dead reader recorded as a hole rather than as an empty result, a reader that is never shown the coordinator's own suspicion, and a scope each reader is denied rather than merely not given.
   Do not hand a verifier a list of items you wrote and treat what comes back as an independent check.
   A reader checking your list can only confirm or correct the entries on it, so it measures the list rather than the document, and the defects that matter are the ones the list does not mention.
   At least one reader must be given the document and no list at all.
6. Choose the verifiers for the question actually in front of this run, not from a fixed list in this skill.
   Do not freeze a verifier roster here; a synthesis about a design and a synthesis about a market need different readers.
7. Fold surviving findings into the synthesis yourself, and write the record of the verification pass into it in the same step.
8. The workers' attributed contradictions section must survive the verification pass.
   A verifier finding may add to it, sharpen it, or add a new contradiction, but must never be used to collapse a minority worker position into a single agreed answer.
   Preserving that disagreement is the run's main deliverable and outranks a verifier's tidier conclusion.
9. A verifier that dies is a hole in the coverage of the check: never retry it and never soften it into an empty finding set.
   When any verifier is a hole, say plainly in the close that the inspection was partial.
10. If no independent verification is possible in this environment at all, say that plainly to the user at close.
    An unverified synthesis is an acceptable outcome the user is told about, never a silently skipped step.
11. State in the close every decision the run surfaced but did not resolve, whether it came from the workers or from the verification pass.
    A decision is never dropped just because the synthesis is written.
12. Say in the close where the premise note and the synthesis were written, and what actually happened about keeping them out of version control.
    Report the outcome that occurred rather than the one you intended: an ignore entry added at the default path, an entry already present, the user's own answer about a location they named themselves, the path already tracked and therefore shared, an ignore write that failed and left the artifacts for the user to ignore by hand, or a working directory under no version control at all.
13. Clean up only after every report exists, the synthesis is written, and the verification pass has finished.
    Running the pass before worker scratch state is discarded means a finding that requires re-reading a worker's working notes can still be answered.

## Out of scope

- Choosing the roster for the user.
- Answering product questions in place of the user.
- Turning the synthesis into implementation without separate authorization.
- Hard-coding which ideation skills, plugins, or tools participate.
- Freezing a verifier roster into this skill.
- Collapsing attributed worker contradictions because a verifier preferred a single answer.
- Providing the parallel-worker mechanism itself, which belongs to the environment this skill runs in.
