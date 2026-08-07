# House rules the visual guard reports under

`visual_guard.py` reports each finding under a rule id, and reads those ids from
the markers below rather than from a slug derived at runtime, so rewording a
line here does not rename the rule and orphan an older record that cites it.
`rule-suppress.toml` is validated against the same set: a suppression naming an
id that is not here is refused.

The guard carries its own message text for every check it runs. These lines say
what the rule is and what it costs, not how to satisfy it; the guard says that
at the moment of the write.

This file replaces `harness/global/reference/visual-design.md`, retired
2026-08-07 with the rest of the CLI-side design layer. Its full ledger, 79 rule
markers and the prose behind them, stays readable in git history.

- Verify contrast by computing it, not by eye. Body text has a 4.5:1 floor
  against its background, computed on every write; check any other pair with
  `harness/design-guard/check_contrast.py`. A colour that reads fine as a swatch
  can fail as a button-label fill.
  <!-- rule:house-verify-contrast-by-computing-it -->

- Do not ship a Japanese reading surface on default line breaking. Browsers
  break between any two kana or kanji, so long prose splits words at the line
  end at a high rate: 20 of 73 breaks on one measured view. Set
  `word-break: auto-phrase`, which breaks at phrase boundaries and costs nothing
  where it is unsupported, then re-check horizontal overflow, since phrase
  breaking makes some runs unbreakable.
  <!-- rule:house-do-not-ship-a-japanese-reading -->

- Do not put a raised surface on a ground so close in lightness that the edge
  cannot be told. Clear 3:1 against the surface beneath through a fill or a
  hairline (either channel is enough when both are present). For operable
  controls (input, select, textarea, button) the edge is what identifies the
  control, so a low-salience fill that only groups is not enough. The guard
  still says "gate 59" in its message so an older record citing that number
  stays followable.
  <!-- rule:house-do-not-put-a-raised-surface -->
