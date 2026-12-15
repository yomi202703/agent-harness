# chatgpt-drift

## Aim

On the installed ChatGPT app build, a send that carries files waits until the
app has finished uploading them and then goes out. Today, on a page that has
just loaded, it judges the files uploaded before the app shows their upload
and refuses at the click. A process that ends while it holds one of the shared
HTTP gate's admissions, as a refused send does today, no longer stops every
other send's app requests for 60 s, and no longer leaves "the ChatGPT HTTP gate
lost its controller before admission" in the page it controlled: it waits,
within a bound, until that page's requests have been admitted and answered. A
503 answer with Retry-After holds the gate as a 429 does. The UI contract
states what the build does with an attached file, as measured on that build.

Row: t-ah-aa92d070fdbfc93fd9c4f8d7a6074d3c.

## Repository

~/harness/agent-harness

## Scope

The owner's words (2026-12-15):
- 「あとおそらくだがchatgptappに更新が入っている気がする.そのせいで結構不整合が生じているように見える。原因分析したい」.
- 「計測していい、60秒の件もこのSpecに含めて」 (to measuring on a managed
  instance with no send, and to including the 60 s cooldown).
- 「ok」 (to Work item 4: a process that ends lets its page's waiting requests
  drain within a bound, instead of letting them run uncontrolled, so the
  failure b664fd980 chose stays for a request still waiting at the bound).
- On the bare check's three findings (`gate.quiesce` holds waiting requests
  back rather than draining them; removing the lost-permit cooldown loses a
  429 that reaches a page after its controller ended, against adopted
  `chatgpt-app-request-volume`'s promise; a 503 with Retry-After sets no
  cooldown), after the proposal to merge items 3 and 4 into a drain that
  keeps the fallback, and to leave 503 out: 「503も対応できそうだけどね」.
- On the second bare check's two findings (item 1's settle timer can lapse
  before the progressbar on a loaded machine; SIGTERM skips the drain), to
  the proposals to judge the upload by the send button's state and to run
  the drain on SIGTERM: 「おk」.

Findings (2026-12-15, from the records under `~/.local/state/chatgpt-app/` and the probe M1):

F1. The upload refusal begins with build 26.1212.21740 (bundle build 41015,
installed 2026-12-15 04:44). From 2026-12-04 until then, no send ended with
"a file in the composer is still uploading", and the attach stage of a file
send took 1.2 to 18.4 s. On 2026-12-15, eight file sends ended with that
refusal: 11:51, 11:53, 11:59, 12:01, 12:55 and 12:57 from investigation
agent-forum (the last two a reply carrying the 20 KB Spec alone), 13:00 with
four Markdown/Python files from another agent and 16:20 with seven files
from a third agent. Each one's attach stage ended in 0.3 to 1.5 s, and its
click stage refused 1.1 to 2.4 s later.

F2. Each of the eight ran on a window that the send had just navigated
(prepare stage 8 to 24 s). Each of the three file sends that went out on this
build (12:04, 13:02 and 16:21) ran on the window that the refused send just
before had used, with no navigation (prepare stage 0.0 to 0.2 s).

F3. M1, measured on port 9337 with generated filler files (one of 20 000
bytes; four more of 9 800 bytes), sampled every 20 ms and on every DOM
mutation of the composer's form; nothing was sent and the files were removed:
- On the first upload after the page loaded (two runs, one after the skill's
  `reset_chat` with the effort set as a send sets it), the file's row and
  remove button appeared 7 to 33 ms after the `change` event with no
  `[role="progressbar"]`; the progressbar appeared at 325 and 334 ms. Fifteen
  `composer_look` calls made back to back after the move, as the attach loop
  makes its first, all read `listed 1, uploading false` (7 to 18 ms).
- On later uploads in the same page (one file, five files, and one file while
  the gate held the app's requests for 15 s), the row and the progressbar
  appeared in the same mutation, 21 to 27 ms after `change`, and
  `composer_look` read `uploading true` from its first call at 5 ms.
- After the progressbar went (0.6 s for one file with requests flowing, 3.8 s
  for five, 4.8 s for the first upload after a load, 15.4 s under the 15 s
  hold), each file showed `[role="status"]` "<name> を処理中" with no
  progressbar for 3.5 to 6.0 s, and the send button stayed disabled until the
  last such status went.
- In every run that listed its files (five), the send button, enabled with
  the text in the composer before the move, became disabled in the same
  mutation that listed the files, including the two first uploads whose
  progressbar came about 300 ms later. In four it became enabled again only
  after the last progressbar and the last "を処理中" status had gone (at 4.2,
  8.5, 11.0 and 19.8 s); in the fifth, a first upload whose app requests the
  gate held in a fallback cooldown, it stayed disabled, with the progressbar
  up, for the whole 40 s sampled.
- Under the hold, the progressbar stayed up for the whole hold: the app's
  first file request waits behind the gate, the bar does not.

F4. So the attach loop in `attach_files` (`scripts/ask.py`), which takes
`listed == count and not uploading` on one look as uploaded, ends within the
first ~300 ms of the first upload after a page load, before the progressbar
appears; and the click step (`send_guard_send`) then finds the progressbar and
refuses at once (`if (uploading()) return stop('uploading')`), where for a
disabled send button it keeps waiting. On a page that has uploaded before,
the loop sees the progressbar and waits, which is why the sends of F2 that
reused a window went out. The UI contract's sentence "lists each attached file
at once … and shows `[role="progressbar"]` there while it uploads", measured
on 26.1123 and 26.1201, no longer holds for the first upload after a load.
Whether 26.1209 already behaved so is not measurable now (the build is not
installed); its records hold no such refusal.

F5. The 60 s cooldown. `RequestGate.exchange` (`scripts/cdp.py`) treats an
admission permit as lost when its process is dead or the permit is older than
`ACTIVE_LEASE_S` (60 s), and then sets `blocked_until` to now plus
`RATE_LIMIT_FALLBACK_S` (60 s) with no status, which holds every process's
gated app requests, including another send's uploads, for 60 s. The app
answered no request with HTTP 429 after 2026-12-04, yet 18 sends from
2026-12-05 to 2026-12-15 began with a 60 s shared cooldown, eight of them on
2026-12-15. The sends of 13:02 and 16:21 each began about a minute after a
refused send, and in the 13:02 send the gate log shows no app request from
the attach stage's start until 60 s later. M1's first probe process ended
while one of its admitted `GET`s had no answer logged, and the next gate
exchange set a 60 s fallback cooldown.

F6. Observed in M1, outside the Work: files at a path under the session's
temporary directory (`/private/tmp/claude-501/…`) were taken by
`DOM.setFileInputFiles` and moved, and the app never listed them; the same
files under `~/Library/Caches/chatgpt-app/` were listed. Sends copy their
files under `~/.local/state/chatgpt-app/` first, so they are not affected.
Files moved 2 s after a navigation, before the effort was set, were never
listed within 40 s; the attach loop already refuses that case after
`ATTACH_SHORT_S`.

F7. "the ChatGPT HTTP gate lost its controller before admission" (the owner,
2026-12-15 16:54, with a screenshot: 「のようなエラーがたまに出ることがある」).
At 16:58 the viewer window on port 9340 showed it under the last reply of
conversation 6b20eacd-c924-83e8-87e0-377742bd47be (the 16:21 send's), in its
`[role="alert"]`; no managed window on 9337 showed it. The in-page gate
(`GATE_CORE_JS`, `gate.control` in `scripts/ask.py`) throws this for an app
request that has already asked a controller, when no live controller is left
at its admission: commit b664fd980 (2026-10-28) chose to fail such a request
so that a send's stream cannot run past the limit, a cooldown or the owner's
off file once its process ends. `show` (`ask.py`) connects to the viewer,
which installs the gate with its process as controller, opens the
conversation and returns, and the process ends. Opening a conversation makes
the app send a burst of requests, which the gate paces at
`REQUEST_INTERVAL_S` (0.25 s): in M1 one page load made 70 requests in 17 s.
In the gate log, one process made 23 requests from 16:29:17 to 16:29:25 and
then ended; the conversation's files were saved at 16:29. Whether that
process was a `show` is inferred, not recorded: `show` leaves no invocation
record. Any process that ends while the app's requests in its page wait for
admission (a send just after its reply settles, a refused send, a probe)
leaves the same failure; a 60 s cooldown (F5) makes the wait long enough for
it to be likely.

F8. The other events of 2026-12-14/15 are not shown to come from the update:
- The effort failure ("the effort slider could not be read", 2026-12-14
  17:23 on 26.1209) occurred once; one is also on record on 2026-12-10, and
  every later default-`high` send on 26.1209 and 26.1212 set its effort.
- "ChatGPT Work" refusals: none in send records from 2026-12-08 to
  2026-12-14, two on 2026-12-15 (12:03 on port 9337 right after launch, 13:02
  on port 9336, hidden), each with the account access unreadable. The idea row
  from 2026-12-10 on keeping managed instances out of ChatGPT Work holds this
  matter.
- A no-file send on 2026-12-14 17:24 waited 632 s for an enabled send button,
  then clicked with the outcome unknown at its deadline.

Work:

1. The attach loop takes the files as uploaded only on a page signal, never
   on a timer: the composer lists as many files as were given, shows no
   progressbar and no "を処理中" status under the attachments, and its form's
   send button is enabled. F3 measured that button disabled from the mutation
   that listed the files until the upload and processing ended, also while
   the first upload after a load had no progressbar yet. A file count above
   the given one, or below it after `ATTACH_SHORT_S`, stays a refusal.
2. The click step treats an upload in progress as it treats a disabled send
   button: it keeps the guard alive and looks again until the send's deadline,
   and refuses only when the deadline passes, naming the upload. A change of
   the prompt, of the file count or of the mode stays a refusal.
3. A process that installed the gate in a page as its controller (`show`, a
   send, a reply, a read) does not end while that page holds a request that
   asked it and is still waiting for admission, or an admitted request whose
   headers have not come: before it ends, it keeps answering the page's gate
   until both are gone, within a bound stated beside its constant. This
   drain admits the waiting requests under the usual limits; it does not
   pause admission as `gate.quiesce` does, since a request held by
   `pausedUntil` fails as "lost its controller" once the process ends.
   A request still waiting when the bound passes fails as today, and a
   permit still open then is lost as today. The lost-permit fallback
   cooldown (`RATE_LIMIT_FALLBACK_S` in `RequestGate.exchange`) stays: it is
   what keeps a 429 that reaches a page after its controller ended from
   going unheeded (adopted `chatgpt-app-request-volume`, its promise 2), and
   after this item it is set only by a process ended by SIGKILL or a crash,
   or by a lease past `ACTIVE_LEASE_S`. A process that installed the gate
   handles SIGTERM by running this drain, within the same bound, and then
   ending: `ask.py` has no SIGTERM handler today, Python runs no exit handler
   for a signal it does not handle, and adopted `stray-proc`'s sweep sends
   SIGTERM before SIGKILL.
4. A `headers` event with status 503 and a Retry-After sets `blocked_until`
   as a 429 does, for the time Retry-After gives (RFC 9110 section 10.2.3); a
   503 without Retry-After sets no cooldown. The diagnostics that name a 429
   cooldown name the status that set it. The gate log holds no 503 from
   2026-10-27 to 2026-12-15 (its 5xx answers are 500s), so this is checked by
   test only.
5. `reference/ui-contract.md` states F3 for 26.1212.21740 in place of the
   sentence F4 names, and `reference/parallel.md` (or wherever the gate's
   cooldown is described) states the rules of items 3 and 4.

## Verification

- Test: Work items 1 and 2, live. On the installed build, with a managed window just navigated by the send as
  in F2, file sends of the three shapes M1 used (one 20 000-byte file, the five
  files, and seven files of which five are PNG images) go out with no
  `uploading` refusal, each with its files attached, as the attempt record's
  file count and the conversation's stored user message show.
- Test: Work item 5, live. A probe like M1, run after the change, reads the same timeline as F3 on the
  first upload after a load, recorded with its date and build in
  `reference/ui-contract.md`.
- Test: Work item 4. `RequestGate.exchange`: a `headers` event with status 503 and a
  numeric or HTTP-date Retry-After sets `blocked_until` to that time and
  names 503; a 503 without Retry-After leaves it unchanged; 429 and the
  lost-permit fallback behave as before.
- Test: Work item 3, the in-page gate: a controller that ends while one request waits
  for admission and another awaits headers first sees both through, and
  neither fails with "lost its controller"; one still waiting at the bound
  fails as today. The same holds for a controller ended by SIGTERM while a
  request waits, and that ending sets no lost-permit cooldown.
- Test: Work item 3, live. After a send that is refused before its click, the next send's stderr holds
  no "shared HTTP cooldown, 60.0s".
- Test: Work item 3, live. After `agent.py show` of a settled conversation, and after a settled send,
  the window's `[role="alert"]` and text hold no "lost its controller", read
  10 s and 60 s after the process ended.

## Preconditions

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- Keeping managed instances out of ChatGPT Work (its own idea row).
- The single effort-slider failure and the 632 s send-button wait of F8.

## Execution notes

Lane aa92d070-1, 2026-12-15, ChatGPT.app 26.1212.21740 (bundle build 41015). Every
live run used the lane worktree's scripts, on managed port 9337 and the viewer
on 9340, not the installed skill link.

### What was built

- Item 1: `composer_look` (`scripts/ask.py`) also reads the form's send button
  and a `を処理中` status under the attachments (`PROCESSING_TEXT`);
  `attach_files` ends only when the listed count equals the given one, with no
  progressbar, no such status and an enabled send button. No timer. Its
  deadline refusal now names what it saw.
- Item 2: `send_guard_send` treats `uploading()` as a disabled button (the guard
  stays alive and `click_send` looks again); the deadline refusal names the
  upload (`refusals['uploading']`) when the last look saw one.
- Item 3: `gate.drain(ms, names)` in `GATE_CORE_JS` (resets `pausedUntil`,
  waits while `waiting` (requests inside an admission), `held` or `open` is
  non-zero and one of this process's bindings is the page's last controller);
  `drain_gates`, `arm_drain` and `DRAIN_S` in `ask.py`, run by `atexit` and by a
  SIGTERM handler (which drains, restores the default action and kills the
  process with SIGTERM again, so the exit status is unchanged). It is armed at
  the first `install_http_gate`. The lost-permit cooldown in `cdp.py` is
  unchanged.
- Item 4: `RequestGate.exchange` (`scripts/cdp.py`) and `COOLDOWN_STATUSES`; the
  bridge's diagnostics (`shared HTTP cooldown (set by HTTP 503)`), `cooldown_status`,
  `shared_http_wait`, the exit-12 text (`outcomes.py`, `agent.py` help) name the
  status.
- Item 5: `reference/ui-contract.md` (F3 for 26.1212.21740, the probe after the
  change, the cooldown and drain rules) and `reference/parallel.md`.

### Verification

- Item 4, by a disposable test of `RequestGate.exchange`: 503 with a numeric
  Retry-After sets `blocked_until` and `cooldown_status` 503; 503 with none,
  an invalid, a negative or an infinite one leaves both; a 503 whose time is
  shorter than an existing cooldown leaves its status; 429 with and without
  Retry-After, the lost-permit fallback (status none) and 200/500 behave as
  before. The page's `gate.retryAfter` already turns an HTTP-date into seconds.
- Item 3, in-page gate, by a disposable node run of `GATE_CORE_JS` with a stand-in
  controller: with the controller ended and no drain, the waiting request fails
  with "lost its controller" and the admitted one stays open; with the drain
  both are through; with a drain bound shorter than the wait, the waiting one
  fails as before. Live, on 9337: a process navigating the window and ending at
  once with 35 waiting and 1 open request drained in 16.6 s, left no open permit
  and no cooldown, and the page held no alert; the same by SIGTERM (13 s, exit
  status 143, no cooldown); the same after a send's deadline (`SendDeadline`,
  13 s).
- Items 1 and 2, live: with the installed build's old code (`main`'s scripts)
  a 20,000-byte file send on a window the send had just navigated refused
  with exit 8 (attach 0.3 s, click refusal 0.15 s later) and left an open permit
  of the ended process. With this lane's code, one 20,000-byte file, five files
  and seven files (five PNG) went out, twice (the second time after the final
  code), each attempt's conversation storing 1, 5 and 7 user files and the
  reply counting them. The attach stages took 6.7, 10.8 and 21.5 s.
- After a send refused before its click (exit 8, a 15 s timeout, seven files),
  no permit stayed open and no cooldown was set; the next send's stderr holds no
  "shared HTTP" line.
- `agent.py show` of a settled conversation: the viewer's page asked for 40 or more
  requests that the gate admitted over 11 to 30 s. With `DRAIN_S` 20 the drain
  ended with 4 and 9 requests still waiting; with 60 it ended with none and the
  viewer's alerts and text held no "lost its controller" 10 s and 60 s after the
  process ended; after a settled send the window's likewise.
- The probe of item 5 (the same timeline as F3 on the first upload after a load)
  is in `reference/ui-contract.md`. It showed no `を処理中` status under the
  attachments in its runs, only the disabled send button for 5.5 s after the
  progressbar; the button is the signal the loop relies on.

### Premises that turned out otherwise

- F3's `を処理中` status was not seen in the probe made after the change (two first
  uploads, one later upload); the send button stayed disabled for 5.5 s after the
  progressbar went. The attach loop's button condition covers it.
- A bound of 20 s was too short for `show`; `DRAIN_S` is 60.
- After a send whose outcome is unknown the managed instance is restarted by
  the reaper; a page destroyed that way leaves its open permits, so the
  lost-permit cooldown still follows, as the Spec's item 3 keeps.
- Adopted `stray-proc`'s sweep waits 5 s after SIGTERM before SIGKILL, so a
  SIGTERM drain longer than that ends as a SIGKILL does; the handler runs the
  drain within `DRAIN_S` as the Spec asks and does not shorten it.
- No permanent test was added: nothing found was a defect outside the Spec's items.

### Fixing review, round 1

- A SIGTERM handled while a send's deadline alarm was armed blocked SIGALRM
  only inside `drain_gates`; when the deadline passed during the drain, the
  alarm raised `SendDeadline` out of the handler, and the process went on as
  a timed-out send (exit 5) instead of ending on SIGTERM. Shown by a
  disposable run (a stand-in page whose drain takes 1.5 s, a 1 s send clock):
  exit 5 before the fix, 143 after. `_term_drain` now holds SIGALRM across the
  drain and always ends on SIGTERM.
- The lane's acceptance failed on two existing gates: `check_error_text.py`
  (the drain's stderr line went on after `;`) and `comment_gate.py` (decision
  d-ah-20261214-130335: no new comment or docstring). The line is one
  sentence and the lane's new comments and docstrings are removed. So the
  `DRAIN_S` bound is stated beside its name in `reference/ui-contract.md`,
  with its measurement, and not in a comment beside the constant, which the
  gate refuses.
- Live after the fixes, 2026-12-15 on the viewer (9340): `agent.py show` of an
  issued conversation, sent SIGTERM 3 s in while the page loaded, drained for
  52 s and exited 143, with no open permit and no cooldown, and the viewer's
  alerts and text held no "lost its controller" about 10 s and 60 s later. In
  an earlier run the page went on requesting (75 requests over 67 s, all
  answered) and the process ended at the 65 s join bound, exit 143, with no
  open permit, no cooldown and no such alert.
