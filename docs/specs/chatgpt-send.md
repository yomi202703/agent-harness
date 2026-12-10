# chatgpt-send

## Aim

A send or reply runs only in a window whose app offers ChatGPT chat. When
the window shows "ChatGPT Work", the send stops before it types anything and
says why. A send in a ChatGPT window waits in the background until the
composer can send, rather than refusing with "the page showed no enabled
send button". The caller hears the outcome when the send ends, and can ask
where a running send stands.

## Scope

1. A claim takes a window only when its visible mode button reads exactly
   `ChatGPT`. A page showing `ChatGPT Work`, with or without a model picker,
   is refused before any effort, insertion or attachment, and the refusal
   names it. A send already past its claim checks the label again at each
   stage boundary (the owner, 2026-12-10:
   「ボタンが押せない時って、なんか画面がchatgpt、という表示ではなくworkって出てるんだよね。」,
   「送信ボタンが押せないのは私が目視で見た時はworkだったからだと思ったんだけど」, and
   「ok」 to items 1 and 2, with prevention left to a follow-up).
2. Each send and reply attempt records, at each stage boundary and at a
   refusal, the mode button's label, the app's account access as the page
   holds it (status, plus reason when it is `denied`) and the page's
   `document.visibilityState`. A "Work" refusal names the access reason.
   When the page reads `hidden`, the invocation's diagnostics say that the
   managed window is hidden and ask the owner to bring it back, rather than
   leaving the state to the caller's guess (the owner, 2026-12-10: 「1」 to
   the owner keeping managed windows unhidden, with the record showing a
   breach).
3. The detached send keeps looking for an enabled send button, at a fixed
   interval, until it clicks or the send's own deadline passes. It no longer
   refuses after `SEND_TRIES` looks. Every other check of the click step
   still holds. The wait ends at once, as a "Work" refusal, when the mode
   button stops reading `ChatGPT`. This replaces rows T11 and T12 of
   docs/specs/chatgpt-images.md (the owner, 2026-12-10:
   「待ち時間...agentが待つ必要ってあるのだろうか? バックグラウンドでよくない?でそのバックが定期的に確認し、その結果を報告する形」).
4. The caller learns the outcome through Claude Code's background-command
   notification, not through a loop of its own. A launch form of `send` and
   `reply` lasts until the invocation has finished and then prints its final
   record and `next`. SKILL.md has callers start that form with
   `run_in_background` and wait for the notification. The detached
   supervisor still owns the send, so losing the caller's shell does not
   stop it (the owner, 2026-12-10:
   「バックグラウンドプロセスをデフォルトにできないのかな？」, and 「ok」 to
   that notification alone, without the harness Supervisor's notices).
5. `agent.py look INVOCATION_ID` reports, as text only, where that
   invocation stands: its stage, the page's `visibilityState`, the mode
   label, the composer's character count, the listed files with any status
   text beside them, whether the send button is enabled, and the text of any
   alert or dialog. It reads the page and never writes to it. SKILL.md has
   callers answer questions about a running send from `look` or the
   invocation record (the owner, 2026-12-10:
   「状況をあんま把握できないのも１つの課題だと思うんだよね。」, and 「1」 to
   text for `look`).

Facts this Spec relies on, as found on 2026-12-10:

**The four "no enabled send button" refusals**

- The click step looks for an enabled send button `SEND_TRIES` (10) times,
  `SEND_EVERY_S` (0.5 s) apart (skills/chatgpt-app/scripts/ask.py:3995-3996,
  ask.py:5599-5647). Commit 40695818e set these on 2026-10-11, before sends
  took files (2026-12-04 and 2026-12-05).
- The attach step ends when the composer lists as many files as given and shows
  no `[role="progressbar"]` (ask.py:4448-4452). It does not look at the
  `[role="status"]` "…を処理中" that ui-contract.md says a document may show
  after its upload.
- Of the 19 sends with `--file` in the invocation records, the 14 that
  issued spent 0.1 to 5.0 s in the click stage. Each of the four that ended
  "no enabled send button" (f58799c2, d3c91aeb, db5ee1b3, 85a1f1f2) spent
  5.6 to 6.9 s, which is the whole ten-look budget. The sends of Markdown
  files between 15 and 42 KB that issued took 4.2 to 5.0 s.
- `requests.jsonl` holds no HTTP 429 inside either failed send. In 85a1f1f2,
  the app's requests kept answering 202 at 28.7, 30.1 and 30.3 s, during the
  click stage (24.7 to 31.5 s), so the app was still at work. The log holds
  no URLs, so it cannot say which requests those were.
- The middle run (2923a27e) is a different refusal. Its window's slider
  offered `none, medium, high, max` (ui-contract.md recorded three stops). The window
  was at `medium`, and `ensure_effort` did not reach `high` in its eight
  0.4 s looks while a 60 s shared HTTP cooldown was in effect. Why it did not
  reach `high` has not been measured.

**"Work" on the screen**

- The owner, 2026-12-10: 「ボタンが押せない時って、なんか画面がchatgpt、という表示ではなくworkって出てるんだよね。なんか変なんだよ。統合されたはずなのんい」
- The installed app is 26.1201.41126 (bundle 33981, installed 2026-12-07).
  ui-contract.md last measured 26.1123.101703.
- Read from the loaded bundle on port 9336 (2026-12-10): the mode button's
  label starts as `ChatGPT Work`
  (`sidebarElectron.productMode.chatGptWork.unavailable`). It reads `Codex`
  in Codex mode, and `ChatGPT` only when the work-mode access value is
  `chatgpt`. That value is `chatgpt` by default. It becomes `chatgpt_work`
  when one flag holds. It becomes `work` when the `chatgpt` capability check
  has finished, without error, as not capable (and a second flag is off).
  The app's chat side is itself product mode `work` ("Create, learn, and
  explore"). An account-access reader in the same bundle answers `loading`,
  `allowed`, or `denied` with `missing-account`, `account-mismatch` (the
  `local-document-identity` atom against the signed-in account),
  `unsupported-plan`, `workspace-disabled`, `free-plan` or
  `unsupported-surface`. Which of these the "Work" screens had is not known.
- The skill already treats a page whose mode button reads exactly
  `ChatGPT Work` while no model picker is present as Chat unavailable
  (`MODE_WORK_ONLY`, ask.py:166-174 and 477-482), and only while claiming a
  window (ask.py:2525-2537). A page that turns "Work" after the claim, or
  shows "Work" with a picker, is not named. The send then ends as "no enabled
  send button". The attempt records hold no mode label, so the four refusals
  cannot be matched to "Work" from the records.
- The owner, 2026-12-10: 「送信ボタンが押せないのは私が目視で見た時はworkだったからだと思ったんだけど」.
  ask.py:166-173 records the same on 26.1021.31345: the Work composer's send
  button stays disabled. That fits the four refusals better than slow file
  processing does: processing would enable the button in time, and Work never
  does. The click-stage times above
  stay as findings, and no measurement without sending is planned.
- The owner, 2026-12-10, on when "Work" showed: 「起動した直後からだね。というか私が確認した時には。」
- A claim takes a window when `window_live` holds: a composer and a picker
  label (ask.py:1129-1142). It refuses only `app_mode` `codex` or
  `work_only` (ask.py:2506-2540). A page whose mode button reads
  `ChatGPT Work` while a picker is present gets `app_mode` null and is taken.
  db5ee1b3 and 85a1f1f2 each recorded effort `high`, so a picker was present
  in their windows.
- The owner suspected the two Dock icons (2026-12-10:
  「appのアイコンがcodexの時とchatgptの時と２種類あるんだその差かもしれない」).
  The icon follows `[desktop] dock-icon-preference` and was tied to neither
  the mode label nor chat access. The "Work" window had, as the owner
  recalls, the ChatGPT icon.
- The owner, 2026-12-10: 「work表示にならないようにはできないのかな」
- Traced in the bundle loaded on port 9336 (2026-12-10). The label is
  `ChatGPT` while the capability named `chatgpt` is capable, loading or in
  error. That capability needs the access policy `chatgpt` and the local
  app-server's config feature `in_app_chat` not reported `enabled: false`.
  No managed home and not ~/.codex sets `in_app_chat`. The access policy is
  capable once the account access reads `allowed`, unless rollout gate
  770071981 is on, in which case the workspace permission
  `chatgpt.workspace.feature.desktop-app-chat.access` decides. The account
  access is `denied` for these reasons: `not-chatgpt-auth` (not signed in
  through ChatGPT), `missing-account` (no signed-in account id or no
  selected account id), `account-mismatch` (the selected account is not the
  signed-in one), `unsupported-plan` and `unsupported-surface`. Which one a
  "Work" launch met is not known. Reading it needs a page that shows "Work".
- The owner, 2026-12-10, on the effort refusal: 「それもworkのせいだと思うが、でも私がいじったら普通にいじれたんだよな」.
  Every effort refusal on record before 2923a27e that names the slider
  (de5f554f, 2026-12-05, port 9336) read `none, medium, high`. 2923a27e,
  on target 3A038C5D, read `none, medium, high, max`, with the window at
  `medium`. db5ee1b3 ran on the same target and ended 12.4 s before it
  started, refused with "no enabled send button". So that window's picker differed from a
  ChatGPT window's. Why the script could not move it to `high` while the
  owner could by hand was not traced. The Scope's claim refuses a "Work"
  page before any effort is set, and ui-contract.md's three stops still
  hold for a ChatGPT window.
- 9336 served both the refused sends and the issued 1b72ec15, so its missing
  `primary-aeon-selection-v1` row does not alone decide "Work".
- Today on port 9336 the mode button reads `ChatGPT`
  (`モード切り替え、現在のモード: ChatGPT`). That home's
  `.codex-global-state.sqlite` holds `local-document-identity` but no
  `primary-aeon-selection-v1`. home-9338 holds both. Its
  `.codex-global-state.json`, where `ACCOUNT_ATOMS` are kept across the
  draft wipe, does not exist.

**Callers that hurry (the owner, 2026-12-10: 「焦るやつが結構多い」)**

- The owner showed a tool-approval tab. There the agent had resent after
  refusal ebbedb37 (exit 8, attach: "the composer's form has no file input
  for every type", instance quit) and told the owner it was waiting for the
  reply. Its resend 1b72ec15 was then still in the attach stage, held 60 s by
  the shared HTTP cooldown (stderr counted the cooldown down from 60.0 s). It
  issued 6b1a6fb4-10f0-83ec-87ae-644a94dc4b17 after 68.6 s in attach.
- Of the 130 invocation records, 24 failures were followed by a send of the
  same prompt. Seven came within 32 s. Every refusal before the click names
  "report the pre-click refusal" as `next`, yet db5ee1b3 → 2923a27e came
  after 12.4 s and ebbedb37 → 1b72ec15 after 21.6 s. Eight resends
  started under a shared HTTP cooldown. One of them was 2923a27e, which then
  refused over the effort.
- A refused send that ends with an admitted request still unanswered leaves
  that 60 s cooldown (ui-contract.md, request service). db5ee1b3 left two
  GETs unanswered, the one admitted at 37.4 s among them.
- `agent.py send` already runs detached. It returns the invocation JSON at
  once, and a supervisor runs the send (skills/chatgpt-app/scripts/agent.py,
  "Start a detached new conversation"). There is no command that waits for an
  invocation to finish, and SKILL.md does not say how to wait. Session
  transcripts under ~/.claude/projects hold 138 Bash calls to
  `agent.py invocation`, each loop written by its agent. Some stop at the
  first `issued_id`, some at `"state": "finished"`. 53 ran in the background
  and 85 in the foreground.
- The owner asked on 2026-12-10: 「バックグラウンドプロセスをデフォルトにできないのかな？」
- The owner, 2026-12-10, on the click step's wait: 「待ち時間...agentが待つ必要ってあるのだろうか? バックグラウンドでよくない?でそのバックが定期的に確認し、その結果を報告する形」
- Claude Code's Bash `run_in_background` re-invokes the agent when the
  command exits, which needs a command that lasts until the send ends; today
  `agent.py send` returns at once. The harness Supervisor's notices
  (docs/specs/agent-supervisor2.md) also reach Codex but only where that
  Supervisor runs.

**Seeing the managed window**

- 「状況をあんま把握できないのも１つの課題だと思うんだよね。　てか,その起動した画面をスクリーンショットとかで伝える。とかはできないのかな?」
- Managed windows land on whatever AeroSpace workspace the owner's switcher
  gives the next app (the owner, 2026-12-10:
  「私がaerspaceがあって6こめなんだよね。でその場所は雑なappend」).
- The owner, 2026-12-10, on routing managed windows in the AeroSpace
  switcher: 「でもそれって別pcにうつった場合厳しくない？aerospaceないとなおさら」.
  Nothing in this Spec may depend on AeroSpace or the owner's dotfiles.
  AeroSpace keeps windows of other workspaces on screen, and a managed page
  on workspace 6 read `visible`.
- The owner, 2026-12-10, on a hidden window: 「私がwindowをしまわないように気を付ける、とかかなぁ。もしくはsupervisorみたいに別のバックグラウンドプロセスがそれを管理するとかでもいいけどね」
- On managed port 9336, CDP `Browser.getWindowForTarget` answered "Browser
  window not found", so the app exposes no window state over CDP. The page's
  `document.visibilityState` is readable (`visible`). The attempt records do
  not record it, so whether the four "no enabled send button" sends ran in
  a visible page is not known.

## Verification

- Test: On a managed instance of the installed app build, with the owner's
  account, a send with `--file` naming a Markdown file of this tree of at
  least 15 KB is started through the waiting launch form with Claude Code's
  `run_in_background`. The caller gets the final record through the
  background notification and runs no loop of its own. The send issues an
  id, and `fetch` of that id returns the prompt exactly. Each stage
  boundary of its attempt record holds the mode label `ChatGPT`, account
  access `allowed` and a `visibilityState`.
- Test: While a send runs on a managed instance, `agent.py look` on its
  invocation prints the stage, `visibilityState`, the mode label, the
  composer's character count, the listed files with their status text,
  whether the send button is enabled, and any alert or dialog text. The
  frontmost app, and the focused AeroSpace workspace where AeroSpace runs,
  read the same before and after `look`.
- Test: A page state whose mode button reads `ChatGPT Work` while a picker
  is present, fed to the claim's decision, is refused at the claim with a
  refusal naming "Work" and the access reason, and no effort, insertion or
  attachment step runs. The test is kept only if the owner authorizes it
  (`agent.py verify` refuses tests without a guard line).
- Owner: The next time the owner sees "Work" on a managed window and tells
  the session, a send claimed on that window refuses at the claim, types and
  attaches nothing, and names "Work" and the access reason.
- Owner: The owner minimizes a managed window while a send runs on it. The
  attempt record then reads `hidden`, and the invocation's diagnostics ask
  the owner to bring the window back.
- Test: SKILL.md tells callers to start the waiting launch form with
  `run_in_background` and to answer questions about a running send from
  `look` or the invocation record, and `agent.py --help` lists `look` and
  the waiting form.

## Preconditions

- The owner does not minimize or hide a managed ChatGPT window. The Scope's
  `visibilityState` record is what shows a breach (the owner, 2026-12-10).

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

- Placing managed windows through AeroSpace or the owner's dotfiles.
- A background process that brings a minimized or hidden managed window
  back. It is unmeasured whether that raises the window or takes focus.
- Delivering the outcome through the harness Supervisor's notices, and so
  to Codex callers.
- Screen captures of a managed window. The text record of the mode label,
  account access and `visibilityState`, and `look`, stand in for them (the
  owner, 2026-12-10: 「画面撮影なぁ。やっぱやりすぎにも見えるんだよなぁ。」 and
  「ok」 to dropping them). Reports that CDP captures of hidden pages hang
  were one reason.

## Follow-ups

- t-ah-f71f5f38b0b60b715ae8c4a130697d5d: Prevent managed ChatGPT instances from coming up in "ChatGPT Work": once chatgpt-send's attempt records name the account-access reason a "Work" launch met, choose the prevention by that reason (for missing-account or account-mismatch, seed the managed home's account selection before start or restart once; for a plan or workspace-permission reason, tell the owner). Decided by the owner on 2026-12-10.

## Execution notes

2026-12-10 and 11, lane 942dd252-1, app 26.1201.41126.

Implemented all five Scope items in `skills/chatgpt-app/scripts/` (`ask.py`,
`agent.py`, `outcomes.py`) and in `SKILL.md`. The waiting form is `--await`.
A Work refusal exits 8 with reason `work`. The click wait stops a few seconds
short of the deadline so that it can take its text back, and renews the
one-minute document guard on each look. Rows T11 and T12 of
`chatgpt-images.md` are replaced by Scope item 3; that file is not edited.

Premises that turned out otherwise:

- Slow file processing does keep the send button disabled past the old
  ten-look budget. With account access `allowed` and the label `ChatGPT`, the
  button stayed disabled 12.9 s and 25.6 s after attaching a 31 KB Markdown
  file, and both sends were issued by waiting. The four "no enabled send
  button" refusals therefore need no Work window to explain them.
- A collapsed sidebar hides the mode button, and sends used to work with it
  collapsed. So that requiring the label does not refuse such a window, the
  claim opens a managed window's sidebar when no mode button is visible.

Checked:

- Live send with a 31518-byte Markdown file through `--await`: exit 0, id
  issued, `fetch` returned the prompt exactly, and every recorded stage
  boundary held `ChatGPT`, `allowed`, `visible`.
- `look` during a second live send answered at each stage with the listed
  items; the frontmost app and focused AeroSpace workspace were the same before
  and after each call. Killing the waiting command's process group during
  attach did not stop that send.
- Live, nothing sent: with the send button forced disabled the click step
  waited 86 s and refused at the deadline with a clean composer; relabelling
  the mode button `ChatGPT Work` ended the wait at once, and refused at claim
  when set beforehand; a page reporting `hidden` was recorded as such and the
  diagnostics asked for it back; a claim reopened a collapsed sidebar.
- Disposable, nothing kept: a Work page state with a picker and access denied
  (`unsupported-plan`), fed to the claim, was refused naming both, and no
  effort, insertion or attachment step ran.
- `SKILL.md` and `agent.py --help` carry the waiting form and `look`.

Not checked: the delivery of Claude Code's background-command notification.
The worker's shell offered no `run_in_background`, and its permission check
denied starting a nested Claude Code run to exercise it. The live sends ran
`--await` in the foreground. The two owner tests (a naturally occurring Work
window, and a minimized window) remain.

No permanent test was added: the claim test needs the owner's authorization.
