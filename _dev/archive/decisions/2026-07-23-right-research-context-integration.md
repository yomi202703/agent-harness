# 2026-07-23 right-research v2: information skills context-integrated

## What happened

Hours after right-research v1 shipped (front-door router, auto-fire on vague
wants, dispatch via Skill tool), the owner redirected during live acceptance:
「searchは毎回 /right-research で呼びます。なのでskillを全部完全統合してほしい。
コンテキストに全部のskillのdescが乗るのでそれが冗長すぎる。どれがどれだか
覚えきれないのでnameonlyも微妙」.

The real pain was context weight, not name recall alone: every installed
skill's description is injected into every session, and the information skills
carry the longest descriptions in the tree. name-only was rejected too (a bare
name the owner cannot map to a capability).

## The change

Five information skills -- arxiv, gh-seek, gh-pulse, hn-pulse, hf -- are no
longer installed on any runtime surface. `registry.toml` keeps their entries
with `targets = []` (source exists, no surface; the next successful
`harnessctl install` prunes any stale managed symlinks). Repo sources,
scripts, tests, `_dev` ledgers, and the gh-pulse launchd fetch job (absolute
repo paths) are untouched.

right-research becomes the only research entry a session sees, invoked by
name every time. Its SKILL.md changed accordingly: inventory now reads sibling
`SKILL.md` frontmatter from the repo tree (resolved from its own realpath)
instead of `~/.claude/skills`; dispatch Reads the routed skill's SKILL.md and
follows it in place, since the Skill tool cannot load uninstalled skills and
does not need to. Naming an integrated skill inside a /right-research call
counts as the confirmation (proposal skipped); vague wants keep the mandatory
propose-then-OK gate.

cn-search was the sixth candidate but was retired outright by a concurrent
session (`22e56d3`) while this change was in flight, so it left the set by
deletion rather than integration.

## Why targets = [] instead of deleting the entries

The skills are not retired: they run, they are tested, one has a daemon. The
registry entry with empty targets records ownership and keeps the next
install's managed-state diff able to prune old symlinks. Deleting the entries
would read as retirement, which this is not.

## Named cost, revival trigger

Cost: the five skills no longer auto-fire on their trigger phrases; every
research entry now costs the owner one /right-research invocation, and
routing quality rests on the router reading descriptions correctly at run
time. Revival trigger for re-installing any of them as a runtime skill: the
owner repeatedly bypasses the router for one specific skill (the express-lane
naming shows up in transcripts), which would prove that skill earns its own
context slot back.
