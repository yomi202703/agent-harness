# Front-ends: recovering the artifact from a closed donor

harvest-gh has it easy ── `git clone` hands over the source. This skill's donors do not. The front-end's job is to recover a readable artifact, then converge on the core (`re-core.md`): skeleton classify → deep-read → brief. Once recovered, treat the artifact exactly as source.

Scope line, restated at the top because the technique is the same as an attack: only systems the owner runs or is authorized against. A locked seam on a third party's service is a stop, not a puzzle.

## Find the seam, descend when it is closed

"No public API" is the start of the work. Look for the seam; if the obvious one is shut, drop a layer. This descent is itself the discipline (the harness was built this way ── antigravity/chatgpt-web reach in over CDP; claude-desktop dropped to the Accessibility API precisely because the app blocks CDP).

Descent order for a local app, each a fallback for the one above:

1. CDP debug port ── Electron / Chromium apps expose (or can be launched with) a DevTools port. Drive the renderer, read the DOM/JS state, evaluate in-page. First choice for Electron.
2. Accessibility API (macOS AX / platform a11y) ── when CDP is blocked or absent. The a11y tree exposes the live UI structure without the app's cooperation. This is claude-desktop's route.
3. On-disk store ── SQLite / plist / JSON / leveldb the app persists. Schema + contents reveal the data model and state machine without touching the running process. Often the richest, quietest seam.
4. Wire format ── observe the traffic (the app ↔ its backend). Recovers the event/protocol schema when the logic is server-side.
5. Bundled JS / asset chunk ── the app's own code, minified. Unminify and read the bundle for client-side logic, feature flags, embedded schemas.

Log the seams you tried and that turned out dead ends ── a closed seam is evidence too. If none open, stop and return the list of seams tried; do not force the door.

## Web systems and binaries

- Web system: fetch the primary artifact (`scripts/fulltext.py <url>` for pages/PDFs), observe the wire format for dynamic behavior, read the served JS bundle. Converge on the core.
- Binary: strings / symbols / structure as the skeleton; a disassembler only when a specific mechanism needs it. Converge on the core. (Same scope line ── owner's / authorized only.)

## Converge

Whatever the seam, the recovered artifact (a dumped schema, an unminified bundle, an observed message sequence) enters `re-core.md`'s cheap skeleton classify like any source tree. The medium ends here; the RE core takes over.
