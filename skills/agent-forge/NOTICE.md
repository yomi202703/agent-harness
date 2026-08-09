# Third-party code

`vendor/skill-creator/` is Anthropic's `skill-creator`, redistributed unmodified.

- Source: https://github.com/anthropics/skills
- Path: `skills/skill-creator/`
- Commit: `f17010c9bb483898c1d9c9f42dde2b3a98889434`
- Fetched: 2026-08-09
- License: Apache-2.0, `vendor/skill-creator/LICENSE.txt`
- Modifications: **none**

Nothing in this repository patches the vendored copy. Any caller belongs in
`scripts/`, beside `vendor/` and never inside it. If a change to the vendored
tree ever becomes unavoidable, record it here file by file, as Apache-2.0
section 4 requires.

A different and older copy of skill-creator sits outside this repository at
`~/.codex/skills/.system/skill-creator/` and is referenced by
`scripts/skillctl.py`. The two are unrelated. Do not merge them.
