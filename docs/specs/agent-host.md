# agent-host

## Aim

The Supervisor runs every agent it starts through one vendor-agnostic host
per agent and one interface with an adapter per vendor, so that restarting or
changing the Supervisor, which happens often, leaves every agent and its
running turn alive, and an agent whose process ended with the machine or a
crash comes back with everything it was first started with. Today a herdr
server restart loses every running process and resumes an agent without its
launch arguments; the Supervisor was started 15 times in the 7 days to
2026-12-08 (owner, 2026-12-08: 「OK」 to the host and the Supervisor as two
parts). This is the ground the rest of leave-herdr stands on (owner,
2026-12-08: `/inv split agent-host`).
It is reached when an agent of each vendor, started through the host, ends
the turn it was in, a call waiting on an approval included, after the
Supervisor is killed and started again during that turn, and when an agent
whose host was killed comes back by the rules of Scope item 8.

## Scope

1. **Terms.** *Agent*: one conversation the Supervisor started with one
   vendor process. *Host*: the process of item 2, one per agent. *Record*:
   the agent's file of every line in and out (item 3). *Adapter*: the part of
   the Supervisor that speaks one vendor's protocol (item 4). *Owner's
   session*: an agent the owner talks to (the main session, an investigate
   agent). *Worker*: any other agent.
2. **The host** (`harness/agent_host/host.py`). The Supervisor starts it as
   the leader of a session and process group of its own, so that ending or
   restarting the Supervisor leaves it running. The host:
   - starts the vendor's process with the argv, working directory and
     environment the Supervisor hands it;
   - reads the vendor's standard output and error at all times, whether or
     not a Supervisor is there, and appends each line to the record;
   - takes lines from the Supervisor through a named pipe (FIFO) in the
     agent's directory, appends each to the record and writes it to the
     vendor's standard input unchanged; it holds a write end of its own, so
     it never reads an end of input while no Supervisor writes;
   - when the vendor exits, appends its exit status to the record and exits;
   - on SIGTERM, the Supervisor's word to close, closes the vendor's
     standard input, waits a bounded time, and then ends it.
   The host judges nothing and knows no vendor. Only the Supervisor's
   `serve` writes to a FIFO; every other caller hands its input to `serve`
   over `control.sock`. `serve` writes without blocking its event loop, so a
   vendor that stops reading holds back only its own agent's lines, and an
   open with no host fails with `ENXIO` instead of blocking. A FIFO is a
   path, so macOS's 104-byte limit on a socket's address
   (f-ah-20261120-151345) does not come into it.
   A line longer than `PIPE_BUF` may reach the FIFO in parts, so a `serve`
   killed mid-line leaves a part there. `serve` holds an exclusive `flock`
   on `writer.lock` in the agent's directory from before it first opens the
   FIFO until it exits; having taken it, it sends the host SIGUSR1 and
   writes nothing until the record shows the host's answer. On SIGUSR1 the
   host relays each whole line the FIFO holds, drops the bytes after its
   last newline, and records how many it dropped, which is that answer.
   The Supervisor reads the agent's output from the record, from the offset
   it has handled. The record is the harness's own, so reading it is no
   opening of a vendor's transcript in the sense of
   docs/specs/agent-supervisor2.md item 9 (owner, 2026-12-08:
   「transcriptが嫌なのはそのvenderのものに依存する体.」). The Supervisor
   judges from the record's structured fields and nothing from the text of a
   prompt or reply, which it only passes on to be shown (owner, 2026-12-08:
   「じゃあagentごとで良さそうですね」, after a prototype host was measured
   at 23.9 MB resident and no measurable CPU while idle).
3. **The agent's directory**, one per agent under the main checkout's
   `outputs/agents/` (or the directory the Supervisor's config names), holds:
   - `start.json`: its vendor, role, model, effort, permission mode, working
     directory, the environment the Supervisor added, the settings of its
     role as tool-approval gives them, the values read from files to start it
     (the `[env]` entries of item 5), and, once given, the vendor's session or
     thread id. A resume (item 8) starts the agent from `start.json`, never
     from those files as they stand then (investigation tool-approval,
     2026-12-09); what the vendor reads itself from the repository is read as
     it stands;
   - the record, one JSON line per line in or out with the time and the
     stream (in, out, err), and one line for the vendor's exit;
   - the host's FIFO and process id.
   The Supervisor makes `outputs/agents/` and each agent's directory with
   mode 0700 and the FIFO with mode 0600, whatever the umask
   (docs/specs/agent-supervisor2.md item 14). When the agent is closed, the
   Supervisor compresses its record with gzip; nothing in `outputs/agents/`
   is removed but by the owner (owner, 2026-12-08:
   「終了時にgzip、削除はowner」). The vendors' own conversation records stay
   where the vendors keep them (owner, 2026-12-08: 「1」).
4. **One interface for every provider**, on t3code's pattern
   (`ProviderAdapterV2`): the Supervisor reads what each adapter declares it
   can do and never a provider's name (owner, 2026-12-08: 「OK.」). An
   adapter gives the argv and environment for a new agent and for a resume;
   turns the record into one set of events (a turn started, a message, a tool
   use and its result, an approval or question asked, the agent's state, a
   turn ended as completed, interrupted, failed or stopped at a usage limit
   with its reset time, the process ended); turns the Supervisor's
   operations into lines (send input, steer, interrupt, answer an approval
   or question, set the model and the permission mode); and declares which
   of these it gives and whether it can resume. This work builds two
   adapters; agy and ACP are later (owner, 2026-12-08: 「1」).
5. **Claude Code** runs through `claude-agent-sdk`, pinned to 0.2.190, with
   a `Transport` of the adapter's own that writes through the host's FIFO and
   reads the record, so the SDK neither starts nor ends the process; its
   `close()` and `end_input()` only detach it from the host.
   - The adapter builds the argv and environment from `start.json`, and the
     host starts the Claude Code the pinned SDK bundles, not the installed
     `claude` (owner, 2026-12-08: 「SDK同梱のclaude」).
   - The argv holds the stream-json input and output, `--permission-prompt-tool
     stdio`, so a call put to the owner comes to the Supervisor as
     `can_use_tool`, and `--permission-mode` with the mode `start.json` names,
     never `dontAsk`. It holds `--setting-sources project`, so neither the
     user's nor the local settings reach the agent: Claude Code applies an
     edit of the files it reads to a running session, the user's `env` can
     override the effort, and the user's herdr hooks would register the agent
     with the Supervisor and could take a notice meant for the owner's main
     session. The settings a role is given, its guards among them, are
     tool-approval's least template, which `start.json` holds and the
     adapter writes inline into `--settings`. What the `project` source loads
     is left to Claude Code; `~/.claude/CLAUDE.md` still loads under it, as
     the home directory's project memory (measured on 2.1.337,
     `measure/mem_order.py`). The Supervisor relays no tool call and runs no
     guard itself (owner, 2026-12-10:
     「完全にやめるか。でclaudesettingjsonとcodexhooksjsonの最低限テンプレートを作ろうか」,
     「b」, after
     「大半のものはvenderに委ねるべきだ。supervisortomlが担当するのは,最低限設けるべき設定ぐんだ。それ以上のものには触れない。」;
     「なるほど。そういうことか。 １でいいと思います.」). The owner takes what
     `project` leaves open: a repository's skill with `allowed-tools`, a
     settings key naming a command run unjudged, and a mid-session edit of
     these files (`measure/mid_session.py`). Until the template arrives, the
     tests' agents run with no guard of the harness.
   - The same `--settings` sets `crossSessionInbound` to `refuse`, so no
     other session puts input into the agent past `serve` (tool-approval,
     2026-12-09; owner, 2026-12-08: 「1」), and holds in its `env` every entry
     of the `[env]` table of `harness/config/settings.toml`, read at the
     agent's start and kept in `start.json`, so the git guard judges the
     agent's git commands (docs/specs/main-guard.md item 3; owner,
     2026-12-10: 「OK」).
   - The environment holds what the pinned SDK's own transport sets for the
     CLI and `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS=1`, so the process
     reports its state (`session_state_changed`). A usage limit and its reset
     come from the agent's own `rate_limit_event`.
   - The SDK is installed in a virtual environment of Homebrew's Python 3.14
     without system site-packages, from a requirements file that pins with
     `==` every outside package the Supervisor, the checks and the kept tests
     import. It lives at `~/.cache/agent-harness/venv/<key>/`, the key a hash
     of that file and the full Python version, so trees with the same file
     share one (owner, 2026-12-08: 「同じものが大半なのにクローンするのは冗長」).
     It is made, under a lock of the key, when missing, and made again when
     its Python does not start; no other is removed but by the owner (owner,
     2026-12-10: 「おすすめで」, 「OK」). `supervisor.py start` runs `serve`
     on it; `scripts/check.py` runs pytest on the one its tree's file gives;
     `lane_tests.py` puts its `bin` first on the `PATH` of each test of an
     agent-harness lane whose Spec has a `## Verification`
     (docs/specs/real-env-tests.md items 5 and 9). Only the adapters import
     `claude_agent_sdk`, so `show`, `audit`, `whoami` and the command of item
     10 run without it.
   - A user message the Supervisor composes carries `client_composed: true`;
     input the owner typed goes without it, so the owner's slash commands
     and `@` mentions work.
   - A model or effort in `start.json` that the CLI's `initialize` answer
     does not list closes the agent and is raised with the owner. Reading
     what Claude Code offers from the bundled CLI comes with moving the
     agents (Follow-up t-ah-dc5dd70ac7dc037f30480371e7a6126a).
   - The SDK calls `Transport` internal, so the pin moves only in a change
     that runs the kept tests and the live test again on the new SDK.
   - Claude Code runs on the owner's subscription login. The harness is no
     product offered to anyone; its one user is the owner, for no commercial
     purpose, who takes the risk that this use is read otherwise
     (`facts.md`; owner, 2026-12-08: 「サブスクのまま」; 2026-12-09:
     「1.というか商用目的が一切ないのだが」).
6. **Codex** runs as one `codex app-server` per agent holding one thread,
   spoken to over stdio JSON-RPC: `initialize` (not again after a
   Supervisor restart), `thread/start`, `thread/resume`,
   `turn/start`, `turn/steer`, `turn/interrupt` and the answers to its server
   requests. A usage limit is the turn error `usageLimitExceeded`, its reset
   from `account/rateLimits/updated`. Request ids go on past the highest in
   the record; an error answer is not retried and is raised with the owner.
   The approval policy is `never`, as today. What Codex reads is left to it;
   the `config` of `thread/start` and `thread/resume` holds what
   `start.json` holds for it as tool-approval fills it, and which hooks run,
   are trusted or are off, and the `hooks/list` check by `threadId` before
   the first prompt, are tool-approval's; no `-c`, which 0.175.0 deprecates
   and limits to legacy keys; t3code passes its per-thread settings the
   same way (measured on 0.175.0, facts.md; owner, 2026-12-10: 「OK」).
   The adapter follows the Codex the
   hourly update installs: before it starts a Codex agent, it compares the
   schema `codex app-server generate-json-schema` gives for what it uses,
   `config` and `hooks/list`'s `threadId` among it, with a kept copy; on a difference it starts none and raises it with the owner,
   leaving running agents (owner, 2026-12-08: 「更新に追従し、変化を検知」).
7. **The Supervisor takes its agents back after its own restart.** For each
   agent in `outputs/agents/` whose host is alive, it reads the record on
   from the offset it had handled and takes up the vendor's open requests,
   each once by its id. The Claude adapter sends `initialize` again and takes
   them from `pending_permission_requests` and
   `pending_user_dialog_requests` in its answer, or, from a CLI that gives
   neither, from the record. The Codex adapter takes from the record each
   request neither answered nor resolved. A turn that ran meanwhile is
   followed from the record.
8. **After an agent's process ended with its host** (the host is gone and
   the record has no exit line, or the vendor exited without the word to
   close), the Supervisor starts a new host with the vendor's resume form and
   `start.json` (owner, 2026-12-08: 「OK」):
   - An owner's session waits for the owner's next input, and the turn
     without an end is marked as cut off.
   - A worker is sent one message to go on, without the last message again;
     after three in a row, the Supervisor raises it with the owner.
   - At a usage limit's reset the same is done for every agent stopped at
     it; the owner can cancel it for an owner's session.
   - A turn waiting on an approval is not answered; the agent asks again.
9. **What this work makes of the harness's own running lives in the main
   checkout's `outputs/`** (owner, 2026-11-29:
   「本来.localもtmpもprivateも捨てられるための場所だからね」).
   `~/.local/state/agent-harness` stays while the harness's hooks still run
   (owner, 2026-12-08: 「hookが終わった後に回す」; Follow-up
   t-ah-f30fab01a3a3ffdf50fcd948d98dc2ac). The virtual environments, which
   can be made again, live in `~/.cache/agent-harness/venv/`.
10. **This work moves no caller.** Every agent is still started through
    herdr when it lands; moving them, the terminal client, and each agent's
    settings and guards are leave-herdr's and tool-approval's. The
    Supervisor gains a command that starts an agent through the host, sends
    it input, shows its events and closes it. This lands before leave-herdr
    (owner, 2026-12-08: 「その分担でagent-host先」).

## Verification

- Test: With a stand-in vendor for each adapter, an agent started through
  the host has every line in and out in its record, in order, with its
  stream, also while no Supervisor is attached; on the stand-in's exit the
  record ends with its status and the host exits.
- Test: The Supervisor is killed with SIGKILL while a stand-in's turn runs,
  and while it waits on an approval; started again, it follows the turn,
  handles the approval once, and sees the turn end. A request withdrawn
  meanwhile (`control_cancel_request`, `serverRequest/resolved`) is not
  handled; a stand-in Claude Code's `pending_permission_requests` request,
  also delivered before the kill, is handled once.
- Test: The host is killed with SIGKILL during a stand-in's turn; the
  Supervisor resumes it with every field of `start.json`; an owner's session
  gets nothing and its turn is marked cut off; a worker gets one go-on
  message, and is raised after three; an approval waiting is not answered.
  At a usage limit's reset one go-on message is sent; cancelled for an
  owner's session, none.
- Test: A third stand-in adapter declaring other operations and no resume
  runs with no change to the Supervisor; an undeclared operation is refused,
  and its ended process is raised instead of resumed.
- Test: With the real SDK on a stand-in, a client that disconnects, and a
  prompt stream that ends, leave the stand-in's standard input open.
- Test: Under a path longer than 104 bytes, a 2 MB line and short lines
  through the FIFO, with more lines over `control.sock` at once, reach the
  stand-in whole and in order; a stand-in that reads nothing holds back no
  other agent and no `control.sock` answer; with no host, the open fails with
  `ENXIO`.
- Test: `serve` killed after the first 64 KB of a 2 MB line: the next
  `serve` writes only after the host's answer; the stand-in never gets the
  cut part; the record holds the dropped count; a second `serve` while one
  holds `writer.lock` writes nothing.
- Test: A stand-in `codex` whose schema differs from the kept copy starts no
  Codex agent, is raised with the owner, and leaves one running.
- Test: The Claude Code argv and environment hold every flag and variable
  the pinned SDK's own transport builds for the same options, the bundled
  CLI, `--setting-sources project`, and an inline `--settings` with the
  template, `crossSessionInbound` `refuse` and every `[env]` entry; a
  `start.json` naming `dontAsk` is refused; no hook is registered. The Codex
  `thread/start` and `thread/resume` hold in `config` what `start.json`
  holds, no `-c` and no hook of the adapter's.
- Test: `supervisor.py start` makes the environment of a missing key in the
  test's cache directory, in which the pinned packages import from its own
  site-packages only; a tree with the same requirements file makes none; one
  with another pin, or another Python version, gets another key; two makings
  of one key leave one; one whose Python does not start is made again; no
  other is removed; `show`, `audit`, `whoami` and the item 10 command run
  without `claude_agent_sdk`.
- Test: `lane_tests.py` gives an agent-harness lane with a `## Verification`
  the environment's `python3`, and other lanes and repositories the `PATH`
  they had, making or removing no environment.
- Test: A model or effort the stand-in's `initialize` does not list closes
  the agent; the go-on message carries `client_composed: true` and owner
  input does not; directories are 0700 and FIFOs 0600 under umask 000; a
  closed agent's record is gzipped and nothing removed.
- Test: Live on this machine with the owner's login, for Claude Code and
  Codex each, an agent started by the item 10 command runs a shell command
  of over 60 seconds; the Supervisor is killed during it and started after
  60 seconds, and follows the turn to its end. The Claude Code agent's call
  put to the owner survives the same kill and runs once approved, and it
  quotes a line of `harness/global/CLAUDE.md`. The host is killed and each agent comes back on the
  same session or thread with its model, effort and permission mode, by the
  vendor's own report.

## Preconditions

None.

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

- Running a released version of the Supervisor instead of the main checkout
  (owner, 2026-12-08: 「これはまあ考えなくていいや」).

## Follow-ups

- t-ah-f30fab01a3a3ffdf50fcd948d98dc2ac: Move `~/.local/state/agent-harness` to `outputs/state/` of the main checkout, every reader and writer taking the place from one function, once no hook of the harness runs.
- t-ah-dc5dd70ac7dc037f30480371e7a6126a: Read the Claude models and efforts the Supervisor offers and tries (docs/specs/model-choice.md items 1 and 6) from the CLI the pinned SDK bundles once the agents run on it.

## Execution notes

Premises that turned out wrong, and where the work differs from the Spec's words:

- Claude Code 2.1.337's `initialize` answer holds no `pending_permission_requests` (nor `pending_user_dialog_requests`). A request open across a Supervisor restart is therefore found in the record: the fold keeps each open request, and the adapter feeds it to the SDK once by its id after attach. The stand-in answers with the key, and the adapter feeds those too. The live run's approval survived a kill this way.
- Claude Code reports no effort. Its model and permission mode come in the `system`/`init` line, written with the first turn of a process, so the live check sends one short turn after the resume; the effort it holds is read from the process's own `--effort`. Codex's `thread/start` reports the default effort, a turn's `effort` overrides it, and `thread/resume` reports the last turn's.
- In this tree, project allow rules let Claude Code run `sleep 65; echo ...` unasked, and so does its own read-only command rule. The live test therefore runs the agent in a directory with no settings and gives the command a `tee` of a file, which is put to the owner.
- `harness/requirements.txt` first lacked `openpyxl`, which the `xlsx-router` skill's scripts import, so `tests/test_error_text.py` failed on the environment; it and `et_xmlfile` are pinned now. `fontTools`, imported only by a converter script, is not.
- `lane_tests.py` reaches `session_environment` only for a lane whose Spec has `## Verification`; there it puts the environment's `bin` first when the worktree holds `harness/requirements.txt`, which is what makes it an agent-harness tree.
- The fold restarts from offset 0 of the record at a recovery, to rebuild the adapter's state; `cursor.json` holds how far the Supervisor had handled it, and a completed turn before that offset does not reset the worker's go-on count again (it did, so a worker cut off with Supervisor restarts between was never raised). Open requests are fed to the SDK once by id; each is handled once.
- The go-on message is sent only when a turn was cut off by the host's end (a `start` note while a turn is open); a host killed between turns is resumed and sent nothing.
- A resumed host is waited for by its own `start` note, written after it opens its FIFO: its lock alone, with the earlier host's record already there, let the FIFO be opened too early on a loaded machine (ENXIO, the agent left ended).
- An error answer to any operation, a go-on the Supervisor composed among them, is raised with the owner as well as returned.
- `.agent-harness-check`, the command the farm judges and merges this tree's lanes by, ran pytest on the `python3` of the PATH, which has no `claude_agent_sdk`, so the lane's own acceptance failed while `scripts/check.py` passed. It now runs pytest on the environment `harness/agent_host/environment.py` gives.
- The Codex adapter gives a command's tool use at `item/started` and its result at `item/completed`, so the kept schema copy holds `v2/ItemStartedNotification.json` too.
- "Raised with the owner" is a line in `owner-notices.jsonl` of the agents directory, returned by `agent_list` as `notices`, and the agent's `raised` field. Nothing reads it yet.
- A closed agent's `record.jsonl` is replaced by `record.jsonl.gz`.
- `control.sock` accepted lines of 64 KB only (asyncio's stream limit); the Supervisor's server now takes 256 MB, which a 2 MB line needs.
- The tool-approval template is still empty: `start.json`'s `settings` is what the caller passes, and the item 10 command passes none, so the inline `--settings` holds `crossSessionInbound` and the `[env]` entries.
- The environment of this tree's requirements file was made at `~/.cache/agent-harness/venv/<key>/` on this machine, from the network. The environment tests make theirs from wheels they build and use a test cache; the `supervisor.py start` test links the real one by its key and skips when it is not made.

Live, on this machine with the owner's login (`AGENT_HARNESS_LIVE=1 tests/test_agent_host_live.py`), each of Claude Code (sonnet, effort low) and Codex (its default model, effort low) ran a shell command of 65 seconds with the Supervisor killed during it and started 60 seconds later, and followed the turn to its end. The Claude Code agent's call to the owner survived a first kill and ran once when approved, then survived a second kill during the command; it quoted a line of `harness/global/CLAUDE.md`. After a SIGKILL of the host each came back on the same session or thread, Claude Code on `claude-sonnet-5-5` in `default` mode and Codex on its model with approval policy `never`. The first Codex run killed the Supervisor only after the command had ended (138 s in all), since its tool use came at `item/completed`; with it at `item/started` the rerun killed it while the command ran (79 s). Both live tests passed again on the reviewed tree (`tests/EVIDENCE.jsonl`). Two earlier runs of the Claude Code test did not finish (one passed 400 seconds, one sat in the test's own sleep for 15 minutes with the Supervisor never restarted); both were stopped by hand, the cause is not known, and the rerun passed in 137 seconds.

