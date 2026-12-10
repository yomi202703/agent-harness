# leave-herdr

## Aim

The owner talks to every kind of agent the harness starts, each running
headless on the Supervisor's side, in a chat page that the Supervisor's side
serves on this machine and the owner opens in a browser, so that the harness
can then leave herdr. This work makes the page and everything the owner does
there, and makes every role startable through the host; moving the agents
off herdr is a last work of its own, after `tool-approval` (Follow-up
t-ah-a9c21aa1c32af73c7eb0ae9cf0f8156d) (owner, 2026-12-08:
「herdrも使わないが形はそっくりみたいな感じ」,
「でもheadlessにするんだったらclaude desktopみたいな感じでコマンド操作ではなく普通のチャットである方が良いよね」).
The linked investigation `agent-host` holds the host, its adapters, resuming
and the running state in `outputs/`; `tool-approval` holds the settings
template and the guards. This Spec settles none of what they hold.

## Scope

1. The page is a projection of the Supervisor and holds nothing of an
   agent: the Supervisor's side holds every agent's process, state and
   record, so closing or crashing the browser or the page changes nothing
   for any agent (owner, 2026-12-08:
   「個人的にはivy（仮)ってsupervisorの投影みたいなもんだと思っているけどね」).
   It opens in any browser on this machine; a window of another program
   that opens it is that program's work (Non-goals).
2. The page is served by a process of its own: it reads each agent's
   conversation from the record `agent-host` writes and sends input and
   answers through the Supervisor's socket; while the Supervisor is down it
   goes on showing conversations and says that sending waits (owner,
   2026-12-08: 「1」). The Supervisor of `serve` without `--config` starts
   that process when it is not running, as a process that outlives the
   Supervisor's restarts, and again when it has ended (owner, 2026-12-09,
   in investigation native-window of `~/Projects/kotodane`: 「OK」). Each
   start makes a new key (Scope item 6), so a page left open across it is
   refused and says so; the Supervisor's command line prints, when asked, a
   URL with a one-use code that opens the page. A Supervisor started with
   `--config` starts no page unless its config names one of its own, with
   its own port, key file and agents' directory, and never touches the
   owner's page or key (docs/specs/model-choice.md item 6,
   docs/specs/supervisor-owns.md).
3. The page lets the owner do to an agent everything the vendor's own
   terminal screen lets the owner do to a session, but rewinding
   (Non-goals), through the vendor's programmatic protocol and as the
   vendor's own client does it; where the vendor's reference says how a
   client is to do a thing, the page does as it says (owner, 2026-12-08:
   「基本的にtuiで使っているものは全部欲しいと思っていいだろう」). The lists to check
   against are Claude Code's interactive-mode and commands references and
   the slash commands of Codex's terminal screen; the keys of a terminal
   screen are not reproduced, what each does is; a function for which the
   protocol offers no operation is raised with the owner. The Codex adapter
   asks for `capabilities.experimentalApi` at `initialize`, without which
   the app-server refuses its background terminals and a question a Codex
   agent puts to the owner. What the vendor decides within a session is
   left to it, and the harness puts no limit of its own on it; a `/model`
   or `/effort` the owner sends to an agent of a workflow role is the
   owner's own act, as a line typed into its herdr pane is today; every
   agent is offered the same functions. The harness sets only what a
   landed Spec and `tool-approval`'s templates
   `harness/config/claude-settings.json` and
   `harness/config/codex-hooks.json` require (owner, 2026-12-10:
   「大半のものはvenderに委ねるべきだ。supervisortomlが担当するのは,最低限設けるべき設定ぐんだ。それ以上のものには触れない。」,
   「もうここら辺は全部vender依存で制限とか入れなくていい気がするんだけどな」).
4. The owner starts from the page the main session of any repository
   holding `.agent-harness.json`, and it is listed there. It runs in the
   permission mode `auto` it runs in herdr today. Until `tool-approval`
   has landed it runs with no guard of the harness and without the skills
   of `~/.claude/skills/`, since `agent-host` reads the `project` setting
   source alone and takes the guards only from `tool-approval`'s template,
   and the page says so where the owner starts one (owner, 2026-12-10:
   「1」); the user's hooks of the herdr integration
   (`supervisor_signal.py`, `supervisor_waiter.py`, `human_input_stale.py`)
   do not run in it.
5. The page lists by repository: within one, each investigation with its
   investigate agent, each lane with the writer and reviewer of each round
   and its round, stage and reason for stopping as the Supervisor holds
   them, and the main sessions; the Supervisor's notices for the owner show
   with a mark until read. An investigate agent's row is named by its
   investigation's name; each row shows its agent's state as a colour, has
   no bar on its left for its kind, and the conversation has under the
   agent's name no line of its repository, kind, title, working directory
   or pane; the owner's messages, the agent's messages, tool uses, tool
   output, questions to the owner and notices are each drawn in a colour of
   their own (owner, 2026-12-08, on the prototype in
   `~/Projects/kotodane/_dev/explore/native-window/proto/`). The page's keys
   are herdr 0.9.0's default keymap with a workspace taken as a repository
   and a tab as an agent: after `ctrl+b`, `?` help, `g` the picker of every
   agent grouped by repository, `w` the picker of repositories, `o` the
   agent a notice points to, `n` and `p` the next and previous agent of the
   repository, `1` to `9` an agent of the repository by its place, `b` the
   sidebar, and `z` zoom and `[` copy mode on the conversation shown; the
   page handles them itself (owner, 2026-12-08:
   「ショートカットコマンドをherdrまるパクリするのって可能なのかな？」). herdr's other
   keys (making, closing and renaming tabs and workspaces, settings,
   editing the scrollback, detaching, and every key of panes) are left out.
6. The page is reached from this machine only, and by the owner alone;
   what it must hold is set here and how is the lane's, following the
   browsers' and OWASP's guidance as it stands then (owner, 2026-12-10:
   「1」):
   - it listens on the loopback address alone; reaching it from another
     device is a later work;
   - no web page open in the owner's browser, one served on another port
     or another name of the loopback address included, can send input,
     answer an approval, start or stop an agent, read what the page shows
     or frame the page;
   - what an agent hands the page is shown as text, and nothing in it runs
     as script on the page;
   - the key is made anew at each start of the page's process, kept in
     `outputs/` readable by the owner alone, and never stays in a URL, the
     browser's history or any store a script of the page can read; a URL
     that opens the page carries a code good for one use;
   - a process of the owner's that presents the key in a request header
     the page's README names gets a one-use code that opens the page and
     the agents with their state, and nothing else, which kotodane's native
     window takes for its notifications and counts (its
     `_dev/explore/native-window/page-notes.md`, 2026-12-09).
   The page's listener is the harness's one network listener:
   docs/specs/agent-supervisor2.md item 14 ("Local only: no network
   listener") holds for the Supervisor and gives way for the page's
   process alone.
7. Landing order: `agent-host`, this work, `tool-approval`, then the switch
   of Follow-up t-ah-a9c21aa1c32af73c7eb0ae9cf0f8156d (owner, 2026-12-08).
   Until the switch the agents the harness starts for its work run in herdr
   as now, with the hooks of the user's settings, and this work changes
   nothing in how they run; the page lists the lanes and investigations as
   the Supervisor holds them and shows the conversation of each agent the
   host keeps. This work takes no hook and no herdr command out of the tree.
8. An agent the host runs is registered by the Supervisor itself when the
   vendor reports its session or thread id (Claude Code's `system/init`,
   Codex's `thread/start` or `thread/resume` answer), bound with the vendor
   process's id, its working directory and its role, so that
   `supervisor.py show` and `whoami` find its commands as its own,
   `todo_v3.py admit` records its origin and `/inv` serves it
   (docs/specs/agent-supervisor2.md items 3, 8 and 9,
   docs/specs/agent-whoami.md item 1, docs/specs/inv-toolkit.md items 1 and
   2, which then check its session against its `start.json`). After a
   `/clear` the Supervisor takes the old id out of `start.json` at once and
   writes the new one when it comes, as the pinned SDK's
   `ConversationResetMessage` says to read it. `spec_guard.py` knows an
   investigate agent the host runs by the session id and investigation of
   its `start.json` (docs/specs/keep-investigate.md item 14,
   docs/specs/stay-in-main.md item 2).
   - A notice is handed as a user message through the host, in place of
     the waiter's wake: to Claude Code at once with `priority` `later`,
     which holds it until the running turn ends; to Codex once
     `turn/completed` is seen. For the rules of
     docs/specs/agent-supervisor2.md items 9 and 10, the hand-off is when
     the host's record shows the notice taken and the agent's next turn
     started, the time to `show` counted from then, and the turn ends at
     Claude Code's `result` or Codex's `turn/completed`.
   - The owner's messages go to Claude Code with `origin` of kind `human`;
     every text the harness hands an agent goes as `agent-host` sends a
     message the Supervisor composes and begins with the bracketed prefix
     it carries today (docs/specs/inv-toolkit.md item 1).
   - `tell` is sent at once, into the running turn (Claude Code's queue;
     Codex's `turn/steer` with `expectedTurnId`, then `turn/start` when it
     fails for want of a running turn), and is refused at once when the
     agent is gone (docs/specs/notice-route.md item 2). Kept messages and
     `/inv send` are kept by the Supervisor until the agent is free, sent
     one at a time, and ended unsent when the
     investigation ends first (its row T6); once sent, a message is not
     withdrawn.
   - The agent is free when its own report says its turn has ended
     (Claude Code's `result`, Codex's `turn/completed`) and gone when its
     record ends with its exit. Reading the host's record is no opening of
     a vendor's transcript (docs/specs/agent-supervisor2.md item 9; owner,
     2026-12-08: 「transcriptが嫌なのはそのvenderのものに依存する体.」).
   - A main session the host runs gets from the Supervisor what
     `human_input_stale.py` gives one in herdr, at the same two moments and
     by the same rules (docs/specs/human-input-stale.md,
     docs/specs/human-input-notify.md): on its start without starting a
     turn, and ahead of each message of the owner's; and a
     notice whose route did not confirm it goes with the owner's next
     message, as docs/specs/agent-supervisor2.md items 8 and 11 hand it.
9. An agent of a workflow role (investigate agent, lane writer, lane
   reviewer) started through the host is started with what its start in
   herdr gives it today, as `harness/workers/scripts/flags.py`,
   `providers.py` and `codex_client.py` build it (docs/specs/model-choice.md
   items 1 and 3, docs/specs/stay-in-main.md items 1 and 2), its
   permission mode among it, recorded in `start.json`; what reaches it in
   herdr from the user's settings, an investigate agent's `spec_guard.py`
   among it, reaches it as `agent-host` and `tool-approval` pass settings
   and hooks (owner, 2026-12-10: 「1」). A workflow role runs in herdr
   until the switch, made once `agent-host`'s Follow-up
   t-ah-dc5dd70ac7dc037f30480371e7a6126a has landed, since until then
   model-choice's reads and tries (its items 1 and 6) read the installed
   `claude`, not the CLI the pinned SDK bundles.
10. Any process of the owner's that can read the key's file or the
    Supervisor's socket reaches the page and the Supervisor, an agent's
    own commands among them, as any can type into a herdr pane today with
    `herdr agent send-keys`, which no hook refuses, so the page weakens no
    permission that holds today (docs/specs/agent-supervisor2.md item 14).
    `tool-approval`'s `harness/hooks/page_guard.py` is to refuse an
    agent's tool use that names the key's file, the socket or the page's
    port (owner, 2026-12-08: 「1」).

## Verification

- Test: An agent of each role (main session, investigate agent, lane
  writer, lane reviewer) is started through the host from the page or the
  Supervisor's command, on Claude Code and, for each role that runs on
  Codex, on Codex, answers a message sent from the page and is listed
  where Scope item 5 puts it, a main session in agent-harness and in one
  other repository; a lane shows its round, stage and reason for stopping,
  and a notice for the owner shows with its mark until read.
- Test: Each function of Scope item 3 is used from the page on a Claude
  Code agent and a Codex agent and its effect is seen as the function's
  own outcome; the lane keeps, with its report, the list of the functions
  it checked on the versions it ran, each with how the page does it and
  what showed its effect, and a function with no operation is listed with
  the owner's answer on it.
- Test: Closing the browser and ending the page's process while a turn
  runs leave the agent's process running and its turn ending as it would
  have; with the Supervisor stopped and started again, the open page goes
  on showing the conversation, marked as waiting, and sending works again
  once it is back. With the page's process not running, starting the
  Supervisor starts it; ending it while the Supervisor runs has it started
  again; restarting the Supervisor leaves the same page process running; a
  page left open across a new start of the page's process says it is
  refused and the printed URL opens it again; a Supervisor started with
  `--config` and no page in its config starts none, one whose config names
  a page serves it on its own port with its own key, and the owner's page
  keeps working.
- Test: Each look and each key of Scope item 5 shows and acts on the page
  as that item says, a key after `ctrl+b` doing what herdr's default keymap
  does to a workspace or a tab.
- Test: Pages served on another loopback port, on another name of the
  loopback address and on an outside origin, open beside the page, fail at
  every way the lane finds to send input, answer an approval, start or
  stop an agent, read what the page shows or frame it; a connection on an
  address other than the loopback address, a request whose Host is not the
  page's own loopback address and port, as a page of a name made to point
  at the loopback address sends, a request without the key and a one-use
  code used twice are refused; once the page is open no URL in the
  browser's history holds the key or a code still good and no script of the
  page can read the key; an agent's text holding a script, an inline event
  handler or a link to a script is shown as text and runs nothing; a
  process with the key in the README's header gets a one-use code and the
  agents with their state, and nothing else.
- Test: An agent the page starts runs none of the three hooks of Scope
  item 4, and the page says, where the owner starts one, that it runs with
  no guard of the harness and without the user's skills until
  `tool-approval` lands; an agent started in herdr still runs every hook of
  the user's settings it runs today.
- Test: An investigate agent, a lane writer and a lane reviewer started
  through the host, on Claude Code and on Codex, carry the model, effort,
  permission mode, arguments, settings and environment variables their
  start in herdr gives them, as `start.json` and all the host passes the
  vendor at the start show beside those of the same role started in herdr; a Claude Code writer,
  reviewer and main session report `auto` in `system/init`.
- Test: For a main session and an investigate agent started through the
  host, `supervisor.py whoami` names it, `todo_v3.py admit` records it as
  the origin, `/inv`'s session check accepts the investigate agent, and
  after a `/clear` sent from the page `whoami` still names it and
  `start.json` holds the new id; a notice is handed after the turn ends,
  also when the turn ended with a background subagent still running, and
  one sent while a turn runs on for more than two minutes is confirmed by
  `show` after it with no wake fault and no second copy; a `tell` and a
  kept message arrive as Scope item 8 says, a `tell` to a Codex agent whose
  turn has just ended arriving as a new turn, and a kept message of an
  investigation ended before it was sent is never handed; the owner's
  message shows in the record with `origin` of kind `human` and the
  harness's texts without it. An investigate agent on Claude Code keeps its
  Bash working directory in its checkout after a `cd` elsewhere. A main
  session started from the page starts no turn on its start, is
  told with its first turn and with the owner's next message of a pending
  Human Input Queue record not named before and of a stale one, and is
  handed with the owner's next message a notice whose route a stand-in
  made fail.

## Preconditions

- `agent-host` has landed: the host, the Claude Code and Codex adapters and
  the Supervisor's command that starts an agent through the host, sends it
  input, shows its events and closes it.
- The owner is logged in to Claude Code and to Codex with the subscriptions
  the agents run on.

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

- Opening the page in a window of another program: that program's own
  work, which reads the key from the file of Scope item 6; the owner's
  native window app is investigation native-window of
  `~/Projects/kotodane` (its idea row t-ah-571aa99373e0db6ee8bd1fe45b99d833).
- Rewinding an agent, its files or its conversation (Claude Code's
  `/rewind`; Codex's `thread/fork` and `thread/revert`) (owner, 2026-12-09:
  「巻き戻しをやることってないんじゃなかったっけ？完全にないものとして良いでしょう」).

## Follow-ups

- t-ah-332b4886237f32e07494a2cb255498c2: Add an ACP adapter on the provider interface, with agy (Antigravity CLI) as its first provider.
- t-ah-a9c21aa1c32af73c7eb0ae9cf0f8156d: Switch every agent from herdr to the headless form once agent-host, leave-herdr and tool-approval have landed, and take herdr and the user-settings hooks out of the tree.

## Execution notes

Premises that turned out wrong, and where the work differs from the Spec's words:

- Claude Code 2.1.337, headless, has no operation for `!`: it refuses `start_shell_task` outside a cloud worker. A `!` line goes to it as typed, and the model reads it as a request to run the command.
- A command only its terminal screen draws, typed to the headless CLI, is answered that it is not available here. The page's buttons and menu ask for those functions through control requests.
- Its `add_directory` is a cloud mount and `register_repo_root` takes subdirectories only. `/add-dir` adds to `permissions.additionalDirectories` through `apply_flag_settings`.
- It suggests the next message only when started with `--prompt-suggestions`. The adapter now passes it (the SDK's `extra_args`), and the argv guard of agent-host names it.
- A finished compaction arrives from Claude Code as `system`/`status` with `compact_result`, and from Codex 0.175.0 as a `contextCompaction` item, not `thread/compacted`.
- Codex's `hooks/list` asked by directory shows a hook a thread has turned off as enabled; asked by thread id it shows it off.
- Item 4's permission mode `auto` is Claude Code's. A Codex main session runs approval policy `never` (docs/specs/agent-host.md item 6), in the sandbox Codex's own config gives the directory; `/permissions` changes both.
- What a main session is given at its start without starting a turn (`shouldQuery` false) shows in the conversation as a turn that ends with no model call.
- `/resume`, `/branch` and `/fork` open another agent, and the one they were sent from goes on.
- Until the switch, a farm round does not wait on a writer or reviewer started through the host, and a row ended without a lane does not close an investigate agent the host runs (`harness/farm/row_material.py` binds herdr ledgers only).

Live, on this machine with the owner's login: Claude Code 2.1.337 (claude-sonnet-5-5, effort low) and Codex 0.175.0 (gpt-6-luna, effort low), each from an isolated Supervisor and its page. The functions checked, and what showed each effect, are in the lane's report. Not run against a vendor, since they send something out, change the account or delete: `/feedback` and `/bug`, `/logout`, `/delete`, `/archive`, `/import`, plugin install and removal, `/memories reset`, a write by `/config`. Also not run: `/approve` (it needs a refusal by Codex's auto review), an MCP elicitation, `/mcp reconnect`, cancelling a wait in `/rate-limit-options`. The kept message of an ended investigation was checked by marking the investigation ended in its `status.json`.

The owner let the work finish without building the functions that have no operation (2026-12-10: 「OK.」), on the condition that the page filters nothing: every typed line goes to the vendor as typed, the page shows what the vendor answers, and completion lists exactly the commands the vendor reports. As built, Claude Code gets every typed line. A Codex app-server reads no command, so a typed command of Codex's list that has a method is carried out by that method, and every other line goes as typed. The app-server reports no command list, so Codex's completion is the list of its terminal screen's reference.

`/login`, `/remote-control` and an MCP server's sign-in were tried only against the bundled CLI with an empty config directory, which answered each request; no sign-in was completed.
