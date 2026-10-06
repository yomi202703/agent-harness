# 2026-07-23 deep-strict and catchup retirement

## What happened

During the right-research router brainstorm the owner ruled both skills out of
the routing surface and out of existence: deep-strict 「完全削除でOK」(it had
appeared in the router's draft static table), catchup 「も削除でOK.全然使って
いないので。」(uttered as a /catchup invocation whose argument was the deletion
ruling; the skill was not run).

Removed in `9ff6610` with `git rm -r`: `skills/deep-strict`, `skills/catchup`,
catchup's agent definitions (`harness/agents/claude/catchup.md`,
`harness/agents/codex/catchup.toml`), and both `registry.toml` blocks. Live
references in `skills/arxiv/SKILL.md`, `skills/cn-search/SKILL.md`, and
`docs/STATUS.md` were reworded or dropped in the same commit. Runtime symlinks
and the rendered `~/.claude/agents/catchup.md` were removed by hand because
`harnessctl install` is still blocked by the concurrent session's in-flight
personal-ops migration (same breakage documented in
`2026-07-23-stocktake-retirement.md`); the next successful install re-renders
both surfaces consistently since neither skill is declared any more.

Catchup's gitignored `_dev/decisions.md` ledger moved to
`docs/archive/skill-retirement-2026-07/catchup/` (zeitgeist precedent).
deep-strict had no local `_dev` to archive.

## Why

- deep-strict: superseded by the right-research router, whose one static route
  sends specific questions to plain WebSearch; the owner kept no niche between
  that and the exhaustive skills (arxiv, gh-seek).
- catchup: never used since its 2026-07-10 founding. The owner's information
  diet turned out to be the AI-specific feeds (gh-pulse, hn-pulse, arxiv, hf);
  a general-news JP digest earned no pull in 13 days.

Named loss: no skill now covers Japanese general-news catch-up (multi-outlet
convergence ranking, story ledgers) or a structured deep-dive WebSearch
protocol. Plain WebSearch is the fallback for both.

Revival trigger: the owner actually asks to catch up on general news again, or
right-research repeatedly finds wants too deep for one-shot WebSearch and no
existing skill fits.

## Kept as historical

`docs/decisions/2026-07-23-ade-firstmate-adoption.md`,
`2026-07-18-zeitgeist-retirement.md`, `2026-07-18-zeitgeist-restoration.md`
still mention both skills as history and were not edited. `_dev/` plan docs
likewise.
