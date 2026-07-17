# tabby-ime-fix

A [Tabby](https://tabby.sh/) terminal plugin that fixes Japanese / CJK IME bugs in Tabby's xterm.js frontend on macOS.

## Problem

When committing Japanese (and other IME) input in Tabby:

1. The same committed text is sent to the shell twice — "同じ文章が二重に入力される".
2. After the glitch (often after moving the cursor mid-line), further keystrokes do nothing — "文中に打っても入力が効かない".

Both come from xterm.js's `CompositionHelper` (`@xterm/xterm` 5.4):

- On commit, both `_inputEvent` (textarea `input`) and `_finalizeComposition`
  (`setTimeout` on `compositionend`) can call `coreService.triggerDataEvent`
  with the same string. Their dedup handshake slips on the macOS Japanese IME
  event ordering → double send.
- `keydown` swallows keys while `_isComposing || _isSendingComposition` is set.
  If a glitched commit leaves those flags stuck, later input is eaten.

## Solution

A `TerminalDecorator` patches each tab's `frontend.xtermCore`:

1. Wraps `coreService.triggerDataEvent` with a **transaction-scoped, first-send-wins**
   dedup, armed **only inside an IME commit window** (during composition, and
   ~200 ms after `compositionend` or a force-finalizing keydown):
   - State (`sentTexts`, `candidateTexts`) resets on every `compositionstart`,
     so dedup is scoped to one composition (`compositionGen`). A genuinely
     re-committed word fires a fresh `compositionstart` and is never thinned.
   - The **first** outgoing payload of a commit is always sent; a later
     exact-equal payload in the same composition drops. This catches the slow
     trailing `setTimeout(0)` send even when it slips 100 ms+ behind under load
     (long kana commits) — a tight ms window used to miss those.
   - `compositionend.data` only **seeds** the duplicate candidates; it is never
     the sole truth (xterm.js itself treats it as unreliable on Chromium /
     Korean). The first real text-commit send is the authoritative candidate.
   - `looksLikeTextCommit()` excludes control / navigation payloads (arrows
     `\x1b[D`, Backspace `\x7f`, Enter) from being candidates, so OS key-repeat
     right after a commit is never eaten. Outside IME, dedup is off entirely.
2. On every `compositionend`, after 250 ms force-clears `_isSendingComposition`
   (and `_isComposing` when no newer composition is active) so wedged
   composition state can no longer swallow input. A generation guard ensures the
   watchdog never disturbs a composition that started after it was scheduled.

## Tuning

All knobs are **live and console-mutable** via the global `window.__imeFix`, so
the whole measure→tune loop runs with no rebuild and no Tabby restart. Open
Tabby's DevTools console and set:

- `__imeFix.armMs` (default 200) — how long after `compositionend` the dedup
  stays armed to catch a delayed trailing send. Raise if duplicates still slip
  through under heavy load (set `__imeFix.debug = true` to read the real delay
  first).
- `__imeFix.dedupMs` (default 200) — safety-fuse window for treating an already-
  sent payload as a duplicate; the `compositionGen` reset is the primary guard.
- `__imeFix.watchdogMs` (default 250) — how long after a commit to clear stuck flags.
- `__imeFix.debug` (default false) — logs each dropped/sent payload with hex,
  length, delta-from-`compositionend`, delta-from-previous-send, and generation.
- `__imeFix.cores` — array of every patched `xtermCore` (for live poking).

A value changed in the console takes effect on the next keystroke. Once a tuned
value is confirmed, bake it as the new default in `knobs()` in `src/decorator.ts`
and rebuild (`node ./node_modules/webpack/bin/webpack.js`) so it survives a
restart. Rebuild is only needed to change the defaults, never to tune live.

## Build

```bash
cd tabby-ime-fix
npm install --legacy-peer-deps   # or reuse a sibling plugin's node_modules
node ./node_modules/webpack/bin/webpack.js
```

## Install into Tabby (macOS)

```bash
cd ~/Library/Application\ Support/tabby/plugins
npm install /path/to/tabby-ime-fix   # or add a "file:" dep and npm install
```

Restart Tabby. The plugin appears in Settings > Plugins.

## Uninstall

```bash
cd ~/Library/Application\ Support/tabby/plugins
npm uninstall tabby-ime-fix
```
