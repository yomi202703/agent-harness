# 2026-07-23: Retire stream, freeze the personal-ops data root

## Context

The owner asked whether the skill was needed at all, given that every repository already runs
the four-role convention (TODO, STATUS, decisions, archive). The same question was asked on
2026-07-20 and answered with "keep the daemon, drop the conversational routes"; that decision
wrote its own revisit trigger, and this is the trigger firing.

What forced it was a verification pass. Five agents checked the open loops that the 2026-07-22
daily review had reported, each against the owning repository's primary sources:

| source | claimed open | actually open |
|---|---|---|
| ivy | 7 | 2 |
| rika-chan grill | 2 | 0 |
| arxiv A/B | 3 | 1 |
| hf | 2 | 0 |
| Actuarial report | 2 | 0 |
| personal-ops mechanism | 1 | 0 |

The misses shared one cause. A `HANDOFF.md` is a frozen photograph of what one day's
transcripts implied, and it is never re-checked, so a loop closed by the next morning's commit
stays open in the record forever. Each owning repository's own decisions ledger and TODO were
correct and current in every case. Notably the misses were entirely in work that had an owning
repository; work with no repository never produced a false loop.

## Decision

Retire `stream` and its `personal-ops` alias. Freeze `~/personal-ops`. Delete nothing.

Four capabilities went, each for a different reason. No single argument covers them:

- Daily review duplicated each repository's four-role docs, as measured above.
- The attention feed duplicated the owner's terminal UI, which already shows live per-space
  agent state. The earlier claim that no repository can hold cross-session state was true and
  irrelevant: the holder was never a repository.
- Capture had 35 seeds and zero references from any repository. Captures stopped entirely
  after 2026-07-21. `self-harness` had independently measured the same thing on 2026-07-19:
  over 1102 human turns the explicit capture vocabulary appeared twice.
- Investigate had one use, expired unevaluated on 2026-07-20, and was blocked by the skill's
  own invariant that an unevaluated active experiment prevents proposing the next one.

Removing all four leaves the collector with no reader, which is the exact standard used to
kill capture. So collection stops too.

## Rejected: moving the collector to openclaw

The owner wanted this to become one element of openclaw. Research against `openclaw/openclaw`
killed it. OpenClaw has a rich lifecycle hook surface, but it fires for agent runs OpenClaw
itself launched. For a Claude Code session running outside it, OpenClaw is a transcript reader
on a 30-second poll over `~/.claude/projects/`, and it only watches sessions that were adopted
into it. The transcript does not record a permission prompt being shown and pending, and
cannot separate "Stop fired and the run finished" from "the file stopped growing". The exact
discrimination the attention feed was built on is not derivable from what OpenClaw can see.

The events exist only inside Claude Code's own hook runtime. Nothing can take that over; a
consumer could at most be pushed to. If the view is ever wanted again, the hook scripts stay
the collector and would POST to a Gateway webhook. OpenClaw was not installed, and was not
installed for this.

## Consequence

- `self-model` loses its declared handoff target. Its step 9 said to hand supported features
  to a stream investigation and to create no intervention here. Step 9 now ends at reporting
  the feature, its uncertainty, and the next discriminating observation. Nothing inherited the
  experiment-proposal role, and `self-harness/references/ownership.md` says so explicitly
  rather than leaving a dangling name.
- `~/personal-ops` keeps two live writers: `30-reviews/self-model/` and `90-system/harness/`.
  The freeze is scoped around them; it is a convention recorded in `FROZEN.md`, not a
  permission change.
- Restoring is possible and cheap: `~/.claude/settings.json.bak-pre-stream-retire`,
  `~/.claude/com.ivymee.personal-ops-stream.daily.plist.bak`, and this repository's history.
  The in-flight delta-only review work was committed first, deliberately, so that the removal
  stays revertable.

## Process note worth keeping

The 2026-07-20 entry already said the scope question had been asked twice before it landed.
It landed a third time here, and what finally settled it was not an argument but five parallel
checks against primary sources. Every one of the review's own claims that could be checked was
checkable in under three minutes by reading the owning repository. A record that cannot be
re-checked cheaply, and is never re-checked, decays into confident noise no matter how well it
was written on the day.
