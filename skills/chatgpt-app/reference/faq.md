<!-- chatgpt-app ── symptom to cause to move, for the failures this app produces. Open when repairing this skill: a run's NEXT line did not resolve it, a run hangs, or the reply is not an answer. -->

# faq

Each entry is a symptom, what it is, and the move. `ask.py status` and `ask.py windows` answer most of the first question; both are read-only and never queue behind a running prompt.

## Contents

By exit code: 1 (ends at once; a fetch not returned; Codex mode), 2 (a prompt too large or given twice), 3 (not signed in), 5 (timed out, by stage; a large prompt that never returned; nothing generated), 6 (busy), 7 (effort), 8 (not an empty new chat; composer holds text), 9 (check failed), 10 (id not issued), 11 (deadline passed, reply unsettled). Then the app's own states: a leftover page, `status` saying `alive: false`, an off-home port, a prompt in the owner's draft, `render-check` differences, attestation and workspace-policy pages, drifted selectors, queueing, the screen moving, `show`/`read`, idle instances.

## A large prompt: E2BIG, or exit 2 naming the prompt's size (2026-10-13)

A prompt passed as an argument is bounded by the OS before ask.py starts: one argv of at most 1048576 bytes on macOS (`getconf ARG_MAX`), 131072 bytes for one argument on Linux. The R2 outside check's material was 1778257 bytes, so its send failed with `OSError: [Errno 7] Argument list too long` (E2BIG) and ask.py never ran. `--prompt-file PATH` reads the prompt from PATH, `-` for stdin, with no such bound, and `client.send_command` always uses it: it writes the prompt beside `--meta` as `<meta>.prompt`, mode 0600. The argument form is unchanged. The file must be UTF-8. Both file and argv input are trimmed before insertion exactly as JavaScript `String.prototype.trim` does, including U+FEFF and U+3000; stderr reports removed character counts only. An input empty after trimming exits 2 before claiming an instance. The stored-text check compares against the trimmed text actually typed, without normalising the stored prompt. A prompt given both ways, or `--prompt-file` twice or with a subcommand, is exit 2 with a NEXT line.

The prompt is never cut. It is inserted whole by the same checked steps as any prompt, and each step carries all of it in one CDP message, as a JSON string escaped twice (about 7 bytes for each non-ASCII character). Chromium's DevTools server reads at most 100 MiB in one message (`kReceiveBufferSizeForDevTools`, read from Chromium's source and not measured on the app), so a prompt whose step would exceed that is refused with exit 2 before any instance is claimed, the ERROR line giving its size. A composer that keeps less than the whole prompt is refused before the click with "the composer did not take the prompt exactly" (exit 8), and a stored prompt that differs from the typed one is refused after the reply (exit 9). Whether the app's composer and its server take a prompt of 1-2 MB is unmeasured; the owner's confirming send measures it (`ui-contract.md`, the composer).

## A large prompt never returned, or a send exits 5 naming a stage (2026-10-13)

The owner's two sends of a 1,200,129-byte indented file printed only that an instance started, kept a renderer at 100% CPU for 81 minutes, and were killed from outside after 30 minutes. The investigation proved the missing deadline and identified native insertion as a suspected cause; it could not establish whether either failed send reached insertion. `--timeout` clocked only the reply poll, and no CDP call had a deadline, so one evaluation could block for ever. The old insertion route used one `document.execCommand('insertText')`, which Chromium runs as one insertion and one paragraph separator per line on a growing document: measured on ProseMirror 1.38.1 in a headless Chromium shell (not the app), 1.0 s at 30 kB, 16 s at 100 kB, 140 s at 300 kB.

Now `--timeout` bounds the whole send, measured from argument parsing, before prompt loading and window discovery, through the final check and any requested `--show`; every CDP connect, send and read inside it shares that deadline. A send that meets it exits 5 with `TIMEOUT after Ns, in the send's <stage> stage; ...`, saying what was sent by then, and a NEXT line for that: nothing (claim, prepare), nothing but the composer may hold the prompt (insert: quit that instance, as the NEXT line says, since its page may still be inserting), the click may have sent it (click, register: report before resending), sent with no id (check, before the record write: do not resend; report it), or issued (reply, settle: exit 11, the id is on stdout; fetch it later, see the exit 11 entry). A connection whose call met the deadline is dropped, nothing more is asked of that page, and a click whose answer was cut off is never repeated. `chatgpt-app: stage <name> <s> s` lines on stderr give each stage's time (claim, prepare, insert, click, register, check, reply, settle; `check` is the issuance), never prompt text; the one before the TIMEOUT line names where the time went. The prompt now goes in as text/plain pastes of at most 4000 UTF-16 units, never splitting a surrogate pair, on a managed instance started with its plain-text composer setting. Each paste stays below the app's 5000-unit attachment threshold; the page and selection are proved again between pieces. Internal spaces, blank lines and literal U+00A0 are kept; input ends are trimmed before insertion as described above. A large prompt needs a `--timeout` that covers the insertion as well as the reply. Polling sleeps use only the remaining budget. Allocation and issued-record lock waits share that deadline; HTTP reads re-arm the remaining budget for every socket read, so dripping headers or body bytes cannot extend it. Successful sends leave shutdown to the detached idle reaper (30 idle minutes), so teardown cannot delay their return.

The Round 4 audit (2026-10-13) found that `open`, `lsof`, `ps` and `osascript` could still wait beyond the send's budget, and `--window` discovery had run before its clock. Every command now uses `process_run`: process communication and waiting get only the remaining time; expiry kills that helper, closes its pipes and polls without waiting, so a descendant holding stdout cannot prolong cleanup. The CLI's main thread also arms an OS timer from the same monotonic deadline for synchronous prompt-file/stdin reads, filesystem work, process startup, metadata, bookkeeping and requested showing. The timer raises outside ordinary best-effort error handlers, and an interrupted CDP call drops its connection. No marking or reaper startup is begun after expiry. There is no separate setup budget. Input and requested showing have their own `stage input` and `stage show` lines; the other stage lines remain as above.

Since 2026-10-16 the id reaches stdout right after its record write at issuance, before the reply is awaited (d-ah-20261016-114849). If expiry falls between that write and the print, exit 5 says "the prompt was sent and its id recorded, but no id was printed" and names the conversation; do not resend, and fetch that id later. CLI output uses nonblocking writes with the same deadline, including TIMEOUT and NEXT. If a pipe's reader has stopped and its buffer is full, those diagnostics are best effort: the send still returns rather than waiting indefinitely for someone to read them.

The Round 6 correction (2026-10-13) distinguishes expiry during the record write from a check that never reached it. From immediately before the append file is opened, through writing, closing and releasing the record lock, exit 5 says "its id may already be recorded, but no id was printed". The write may have reached disk before its close stopped answering; "no id was issued" would be false then. After the write returns, expiry says the id was recorded. Both NEXT lines say not to resend. The earlier reply and check diagnostics apply only before the record write may have begun. No record recovery or second send is attempted automatically.

Open point: neither the paste nor its time was measured on the app, whose own paste handlers may treat a large paste differently. The owner's send of the same file settles it (`ui-contract.md`, the prompt's insertion and the send's deadline, says what each exit means): exit 8 with "did not take the prompt exactly" means the app's paste did not leave the prompt in the composer verbatim, and nothing was sent.

## The run ended in about a second with exit 1

The only page targets are the mascot overlay and the detached side panel, or no headless instance could start. `ask.py status` says which. An owner's app open without a debug port is not this failure: `ask.py up` and every prompt leave it alone and start a headless instance on 9336-9339, so never ask the owner to quit it.

## A prompt sits for the whole `--wait` and exits 6, although `windows` shows nothing generating

Every reachable window holds a conversation and none could be made clean. A managed window holds one after a single prompt, File > New Window opens nothing on a headless instance (app 26.928), and the managed cap is met, so the claim has `reset_chat` as its route: it navigates a managed window with a finished conversation back to the index page, which is a clean chat. Run `ask.py windows --port 9336` (and 9337): a window marked `generating: true` is somebody's live run and is left alone, and a window that keeps its turns after the claim means the navigation did not take ── probe it as `ui-contract.md` says.

## Exit 8, the page was not an empty new chat

Nothing was sent. The window the run claimed had a conversation id, turns or a temporary chat on it when the prompt was about to be typed: something opened a conversation there after the claim, or the owner typed into it. The check fails closed: "could not be read", "has no ... field" or "field ... is" means a query of the page failed or came back without a field, so the page was not seen to be empty and nothing was typed. The steps that type and click refuse too when the composer holds text other than the prompt (an owner's draft, say, which is left as it is), when the page moved or its composer changed during the focus or the selection that comes before a write or a delete, when the selection is then not on the composer (a handler moved it to another editor or to a caret; nothing is written or deleted), or when the answer to the step that types was lost (the step after it takes the prompt back out only where it finds exactly the prompt). The claim only takes windows with no turns, so a repeat means the page reports turns or an id the claim did not see; `ask.py windows` shows what each window holds.

## Exit 9, the sent conversation failed its check

The prompt was sent, or may have been, and no id was issued, so nothing can fetch it. A first click that did not register left a page that was no longer an empty new chat, so the retry was not typed; the answer to the step that clicks was lost or timed out, so a click may have happened ("may have sent"); or, once the click registered, the conversation had an id this script issued before, the window changed conversation, or the first prompt stored on its selected branch, the send's own, was not the one typed. The issuance reads the conversation's graph through the request service, one read with no brackets, so a reply still being written does not delay it; until the server has saved the first turn, or while the read fails, it asks again every few seconds inside the deadline, and if it never reads the stored prompt the outcome is unknown (exit 5), never 9. Prompts after the send's are the owner's, typed in their own app, which shows the conversation live (measured 2026-10-13); they are not counted. The rendered page is not the evidence: it shows only a few turns. Each says the send landed somewhere other than a new conversation of its own (d-ah-20261010-155932). The ERROR line names which; report it to the owner rather than resending, since the prompt already reached the account. The prompt is compared exactly, whitespace included, with the text the graph stores (finding 4:3); the input ends have already been trimmed as the app does, before typing. If every send fails on the prompt comparison, measure and report how the app changes the typed text; never loosen `issue()` to accept the difference.

## A send exits 5 and prints no id

The deadline passed, or the outcome stayed unknown, before the id was issued: the TIMEOUT or ERROR line names the stage. Since 2026-10-16 the id is issued at registration, so this is a send that never got its stored prompt read (claim and insertion included, the large-prompt entry above). Its NEXT line is the move; a prompt that may have been sent is not resent before the owner checks.

## Exit 11: the deadline passed and the reply is unsettled (2026-10-16)

On 2026-10-16 a 19,680-character prompt registered after about 13 s and was still being answered when its 540 s deadline passed; the send exited 5, left conversation 6ad18afb-99cc-83ec-aab0-743da5de00f5 unissued, and no fetch could read it. Now the id is issued and printed at registration, the send waits for the reply within `--timeout` (default 1200 s), and a reply not settled by then is exit 11: `chatgpt-app: reply unsettled ...` on stderr, the id already on stdout, and a NEXT line to run `ask.py fetch <id>` later. A fetch polls the conversation every 30 s (`FETCH_EVERY_S`, each a bracketed snapshot of five reads, with `app_get`'s backoff and Retry-After) until two reads agree and every message on the branch is finished, or its `--timeout` (default 1200 s) passes; then it exits 11 with nothing on stdout and the same NEXT. Run sends and fetches in the background: the foreground shell stops a command at 10 minutes. Unsettled is never a stored mismatch and never printed as a reply; nothing is resent. How long long specifications take to answer is measured once (more than 524 s for 19,680 characters, n=1); d-ah-20261016-114850 says what a prompt should hold.

## A fetch exits 1 and says the conversation was not returned

A fetch (and `read --all`) returns one finished snapshot or nothing (d-ah-20261010-212954, d-ah-20261011-022923). It reads the conversation's full graph through the app's own request service, between two brackets of (update_time, current_node, stream status), and returns the selected branch only when both brackets are equal and match the graph, the stream status is COMPLETE at both, and every message on the branch is finished_successfully. The ERROR line says which failed:

- A reply still being written ("stream status is 'IS_STREAMING'", "a message ... is in_progress") or a conversation that changed while it was read is no longer exit 1: the fetch asks again until its `--timeout` and then exits 11 (above).
- "roots, not exactly one", "does not name it as parent", "parent the mapping does not hold", "loop", "not a leaf", "message whose id is not", "no turn_exchange_id": the graph is not one whole tree with current_node a leaf of it, or a turn lacks its exchange id. The branch would not be proven to be the whole conversation, so nothing is returned.
- "missing a field or reshaped", "no numeric update_time", "the app request module was found 0 times", "no Request.safeGet", "HTTP 404": the app changed its request service or the graph's shape. Every fetch fails until it is repaired in `ask.py` as `ui-contract.md` (Request service) says. There is no DOM fallback by design.

A turn's `assistant` is the final answer as the model wrote it (markdown source), not the rendered text; `user_id`, `assistant_id` and `update_time` are the graph's message ids and the answer's server time; `turn_exchange_id` is the `metadata.turn_exchange_id` the prompt and its answer share.

## Exit 10, the id was not issued by this script

`fetch`, `read` and `show` take only an id from the issued record (`ISSUED_PATH`, `~/.local/state/chatgpt-app/issued.jsonl`), which a send writes once the stored first prompt is proven to be the one typed, at registration (d-ah-20261016-114849). Use the id a send printed on stdout. A conversation this script did not open is not read by it.

## The fetch returns a turn the run did not send

The owner typed into the shown conversation. A fetch returns the conversation under its id as a snapshot taken during the fetch, their turns and replies included, and the latest reply is the last one (d-ah-20261010-160723). A prompt the owner edited away is not on the selected branch and is not returned.

## Conversation reads return HTTP 429 after the prompt was sent

The app rate-limits conversation reads as well as sends. `app_get` retries transient HTTP and explicit native network failures with backoff and honors Retry-After; it never sends the prompt again. Send checks retry inside the original `--timeout` deadline. Expiry is exit 5 naming the check stage and saying the prompt was sent; a successful read showing a different stored prompt stays exit 9. Fetch reads for `--timeout` seconds (default 1200), polling every 30 s, and exits 11 with nothing returned if that budget is spent. Fetch the issued id again later. The opt-in real suite waits 60 seconds between cases to pace its reads.

## `status` says `alive: false`, but the app is plainly open and working

Read the `alive_elsewhere` field before you believe the `reason`. `status` answers about **one** port — the default, or the one `--port` named — while a prompt claims a window on any live instance, including the headless ones this script starts on 9336-9339. A default port that is dead while 9336 is up is the normal state after any parallel run, and prompts keep working through it. `ask.py instances` lists every one. The failure this entry exists for is a caller who passed a `--port` copied out of a usage example, read one `alive: false`, and reported the app as down — or worse, asked the owner to quit it.

## Exit 3, not signed in

The window is showing a login prompt. A managed instance (9336-9339) runs on its own CODEX_HOME (`~/.local/state/chatgpt-app/homes/home-<port>`), not the owner's `~/.codex`, so it has its own sign-in. The owner signs in once per managed port in use, and again when that session expires, with `ask.py signin --port N`. That opens a visible instance on that home and quits it once a composer shows; the NEXT line names the port. A run never signs in by itself. The owner's app is signed in by hand in the app.

## Exit 1 saying a window "is in the app's Codex mode" (2026-10-13)

Nothing was sent. The app has two modes, ChatGPT and Codex, chosen with the mode button at the top of its sidebar; a page in Codex mode has a composer but no ChatGPT model picker, so a send cannot run there. A fresh managed home starts in Codex mode, so every start now writes ChatGPT mode into that home's `config.toml` (`[desktop] conversationDetailMode = "STEPS_PROSE"`), and a claim that still finds a managed page in Codex mode switches it with the mode button before it takes the window. This refusal means one of two things. Either the switch did not take (the reason after the colon says which step failed), and the NEXT line says `ask.py down --port N` so the next start writes the mode again. Or the page belongs to an app this script did not start (the owner's, pinned with `--port` or `--window`), which is never switched, and the NEXT line says to send with neither. `ask.py windows --port N` shows each page's `app_mode`. If a managed port repeats this after a fresh start, the app moved its mode button or its setting: `ui-contract.md` (the app's mode) gives each marker and what was measured. That measurement (2026-10-13) showed that the setting and the button each bring a signed-in managed instance on this build into ChatGPT mode; it did not show a send succeeding afterwards, since no prompt was sent.

## A send waited out its whole `--wait` and ended with "a closed window's leftover page"

Up to 2026-10-13 this was what a page in Codex mode looked like to a claim: it skipped the page, opened a window, grew a second instance and waited out its 900 s (the owner's send of 12:24-12:39). Such a page is now named and switched or refused (above). If this still happens, the page names no mode (`app_mode: null`, `live: false` in `ask.py windows`): a window closed with Cmd+W, one still booting, or a mode button the app moved, which `ui-contract.md` says how to re-probe.

## Exit 8 with "the composer already holds text"

A new chat restores the saved new-chat draft of its CODEX_HOME. A managed instance's home has its draft state removed before every start (ui-contract.md, each managed port's own CODEX_HOME), so on one of those the text was left since that start: a refused or killed send on that instance. It reaches no other instance and not the owner's app, and it stays in that port's home only until the next instance there starts. On the owner's app, where a send runs only when pinned there, it is the owner's own draft, which is left as it is.

## A send's prompt shows up in the owner's new chat, or the owner's draft blocks every send

Before 2026-10-13 every managed instance ran on the owner's `~/.codex` and shared its one new-chat draft. If this happens now, check `ps` for a managed instance (`--user-data-dir=~/Library/Caches/chatgpt-app/instance-<port>`) started without `--env CODEX_HOME=` (`launch_command`), or the viewer (9340), which still runs on the owner's home. Since review round 2 (2026-10-13) an unpinned send never runs in the owner's app, and no claim uses a managed port whose instance `start_managed` did not start, so neither route should be able to do this; a send pinned to the owner's port (`--port 9334`) still runs there.

## A send waits or exits saying a port "was not started on its own home"

The instance on that managed port was started some other way than `start_managed` (by hand with `up --port N --profile ...` before that was refused, or by an ask.py from before homes), so it runs on the owner's `~/.codex` and no claim takes it. Quit it with `ask.py down --port N` once nothing uses it; the next send grows a fresh one on its own home.

## `render-check` exits 1 with `differences`

The reply's markdown source and the app's rendering of it differ in the feature named: text, code, lists or links, with the first differing place from each side. Decide whether it is the app (a rendering that drops or changes content) or the reader in `render_check.py` (markdown it does not cover), and record it in ui-contract.md (the reply's markdown and its rendering).

## `render-check` exits 1 saying the rendered turn "does not carry the fetched answer's message id"

Nothing was compared: the viewer's last rendered turn could not be shown to be the fetched answer's rendering. Either it is another turn (the viewer showed an older or newer answer), or the app no longer puts the graph's message ids on its rendered answer (`data-chatgpt-selection-message-id`, `data-chatgpt-search-message-ids`, read from the 26.1007.30912 bundle, not yet seen live). If every run says this, record which in ui-contract.md before changing `render_check.js_rendered_tree`.

## A send exits 5 and nothing ever generated, although it registered

The window was closed with Cmd+W. Its page target outlives the native window and still answers CDP - the composer is in the DOM, the prompt lands, the send registers - but nothing ever generates. `ask.py windows` marks such a page `live: false` because its header renders no model, a claim skips it, and `close-window` removes it.

## Exit 7, the effort could not be set

The picker's effort slider did not reach the level the run asked for, twice, and nothing was sent. The slider is a DOM hook (`EFFORT_SLIDER` in `ui-contract.md`), so a repeat across windows means the app moved it. `--effort keep` runs at whatever the picker holds, and `--meta` records which.

## A long conversation's reply never arrives, though the app shows it

The app keeps only the last four turns in the DOM, so a count of turns stays at four however many are sent. The reply is detected by the last turn's key changing (`new_reply`), fixed 2026-10-03; if this returns, check that `[data-turn-key]` still carries a key.

## The reply is a wall of HTML ending in 再試行

The app's device attestation hit a Cloudflare challenge and the request never reached a model; `attestation_challenge` is in the text. ask.py detects it and exits 1, naming the conversation when it has an id; when the instance is a managed one the caller did not name, it quits that instance and deletes its profile so the next send starts fresh. The prompt is never sent again by itself (d-ah-20261016-114849; until then it was resent once on a fresh instance). Report it before sending again.

## `new-window` says the window stayed blank

The workspace-policy acknowledgment a new window runs at boot failed, and the app shows a "Couldn't complete the workspace policy acknowledgment" modal over an empty page. `ask.py` presses its retry button, and closes the window when that does not take, so nothing dead is left behind. It is server-side and comes and goes: reach for a second instance rather than retrying in a loop.

## The composer is blocked and the page shows a workspace-policy modal

Same acknowledgment, on a window that was already open. Any run claiming that window presses retry before sending, so this resolves itself; when it does not, the instance is stuck and wants replacing.

## A plain `read` at exit 0 holds an empty or truncated reply

The selectors drifted, which happens when the app updates. Repair them in the constants at the top of `ask.py` and nowhere else; `reference/ui-contract.md` says what each one is for. Probe the app, not chatgpt.com: the site's hooks are not the app's. A fetch does not read the DOM; it fails closed instead (see above).

## Every run queues instead of running in parallel

Growth is off for that run: either `--no-grow` was passed, `--max-instances` is 0, or the run pinned a `--port` or `--window` and is waiting for that one place. Exit 6 means the `--wait` window closed with nothing free.

## The screen moved during a run

If the run carried `--show`, or `ask.py show` was called, that was asked for: they move the owner to the conversation and do not move them back. Otherwise it is this skill failing an invariant, not a preference. Every launch is `open -g`, and the one menu-bar route restores the previous frontmost process and AeroSpace room. Report which command did it rather than working around it.

## `show` or `read` says the conversation did not open

The viewer navigates to the conversation's route and waits 20s for its turns. 「この ChatGPT の会話を読み込めませんでした」 on the page means the account does not hold that id. A blank page means the reload stalled, which a visible instance did once (2026-10-03): run it again.

## Instances are still running after the work is done

A managed instance quits as soon as an unnamed send on it issues its id, or a fetch on it returns, unless another run holds one of its windows. One whose run failed, timed out or was named quits after 30 minutes with no run: the first growth leaves one `ask.py reap` process running, which locks every window of an idle instance before quitting it, so a run that claims one in between keeps it. `ask.py down` quits them now; `ask.py instances` lists what is up. The owner's app and the viewer are never reaped.
