# self-wait

## Aim

A Bash wait loop that cannot end is refused before it starts, and a wait loop
that has gone quiet is reported to its session instead of holding it silent
for hours.

On 2026-12-15 the agent-forum investigation stopped from 08:24 to 12:27 UTC
because two background loops of one subagent, each waiting with
`pgrep -f "board_moved"`, kept each other alive, while
`harness/hooks/idle_wait_guard.py` let both through and the Supervisor's
command watch (`harness/supervisor/command_watch.py`) never judged them idle.
No one learnt of it until the owner asked.

The owner's words (2026-12-15): 「両方お願い」 (to sending this matter to the
main session); 「なるほど。session idが変わるのとも関係している？」; 「はい」 to
the guard reading commands that hold redirections and pipes for its present
rules as well; 「これもまとめてやっていいんじゃないの？」 to the four hours no
one noticed being taken into this work; 「はい」 to a quiet poll loop being
told and never stopped, and to a Codex poll loop being judged by its running
time alone (now item 5; Codex later left out); after the bare check of 2026-12-15, 「はい」 to its six
findings as proposed and to a lane worker's quiet poll loop being treated as
the watch treats a lane worker's idle command today (item 5); after the
second bare check, 「はい」 to a subagent's deny reason naming the foreground
first (item 4); after the third, 「はい」 to its five findings as proposed,
which replace that ordering with one conditional line, judge `-x` by a whole
match of the pattern's text widened by one character at each end, and add a
`timeout` to the background shape (items 1 and 4); after the fourth, 「はい」
to its three findings as proposed: item 1 judges the pattern against the
argument list a shell running the command holds, a `Monitor` payload passes
unjudged, and the deny reason names the background ceiling (items 1, 2 and 4);
after the fifth, 「ok」 to its findings as proposed: the guard registered on
`Bash|Monitor` (item 2), both timeout variables and Monitor's deadline in the
deny reason, the Codex shell form `/bin/zsh -lc`, a Codex deny reason through
`--codex` (items 1 and 4), and Codex left out of the command-watch item
(`## Non-goals`); after the sixth, 「はい」 to its three findings as proposed:
the session's tools read from the parent process, `codex-hooks.json` left
unchanged so Codex keeps trusting the guard, and Monitor shells shown to be
outside the command watch (items 4 and 5); after the seventh, 「はい」 to
stating the background time limit as a stop at the command's `timeout` in an
unattended session and no limit in a local terminal (item 4).

What was observed, in the agent-forum subagent transcript
`~/.claude/projects/-Users-ivymee-harness-agent-harness/d33cd844-6879-4a06-b8b8-344a0c17f08f/subagents/agent-a64f0886de2794e1c.jsonl`:

- Background task `bmp5x9u3i` (entry 1422) ended in
  `until ! pgrep -f "board_moved" >/dev/null; do sleep 3; done; ...`, and
  background task `b34z4bim9` (entry 1425), started four seconds later, waited
  on `! pgrep -f "board_moved"` as well. The runs they waited on had ended, yet
  both output files hold only `[killed]`, written at 21:40 JST when the
  subagent ended; no completion notice came for either.
- Task `b8wca4i6q` (entry 1402), the one loop holding
  `pgrep -f "runwork.sh board_moved"` at its time, ended at 08:23:57 UTC, and
  task `bjy57ftks` (entry 1405) ended at 08:24 UTC once `b8wca4i6q` was gone.
- The macOS `pgrep` excludes itself and all its ancestors unless `-a` is given
  (`man pgrep`), so one loop never matches its own shell; two loops holding the
  same text match each other. Reproduced in this investigation: one bounded
  loop alone saw no match three times out of three; two such loops started
  together each saw the other three times out of three. The procps `pgrep` on
  Linux excludes only itself, so there one loop matches its own `bash -c`
  shell.
- The guard judged none of these commands: `_parts` returns `None` for any
  command holding `>`, `<`, `|`, `&`, `(`, `)` or `$(`, and `find_violation`
  then allows it. The foreground loop of entry 1384
  (`until ! pgrep -f "runwork.sh board_moved" >/dev/null; do sleep 3; done; cat ... | cut -c1-1500`)
  is a rule-3 shape the guard refuses without the redirect and the pipe, and it
  passed.
- The guard's decision d-ah-20261006-114657 allows "a background condition
  loop", and its deny reason taught "one background until-loop on the
  condition"; its retrigger is "When a live run shows a wait shape the hook
  allows."
- The command watch judges a command idle when, for 600 seconds, its set of
  processes does not change, its output does not grow and its processes use
  under 1 s of processor time. A poll loop starts a new `sleep` or `pgrep` at
  every pass, so the set changes at every read and the loop is never idle:
  `Watch.judge`, fed readings with a new child at each 30-second read and no
  output growth, never returned idle over 1300 seconds; the same readings
  without the new child returned idle at 600 seconds.
- The main session of agent-forum ended its turn at 08:24:37 UTC with one
  background agent pending and received nothing until the owner wrote 「どう」
  at 12:26:58 UTC.
- No session id changed: the agent-forum transcript holds 5208 entries with a
  session id, every one d33cd844-6879-4a06-b8b8-344a0c17f08f.

Measured in this investigation with a prototype of items 1 and 3 (outside the
tree), replaying every distinct Bash command of the transcripts under
`~/.claude/projects` (47127) and every Codex `exec_command` read from
`~/.codex/sessions` (552):

- Today the guard refuses 42 of the Claude commands (rule 1: 28, rule 2: 5,
  rule 3: 9) and 7 of the Codex commands (rule 1).
- The prototype newly refuses 45 Claude commands: 21 under item 1, among them
  entries 1384, 1402, 1405, 1422 and 1425 above; 20 under rule 3 and 4 under
  rule 2 through item 3. It changes no Codex verdict. A first prototype that
  dropped every redirection refused `sleep 40; echo done > ...agent-marker`
  from a Codex session under rule 1; writing to a file is work, so item 3
  keeps such a part out of the idle trailers.
- Of the 21 under item 1, none wrote its pattern so it does not match its own
  text; the one loop found with a pattern that does not match its own text,
  `while pgrep -qf "^zsh session_up.sh ntl-gpu"; do sleep 20; done`, ended by
  itself after 119 minutes.
- Of 67 background poll loops (a `while` or `until` loop whose body sleeps)
  found in the Claude transcripts, 44 have a completion notice: 36 ended within
  10 minutes, 2 within 30, 2 within 60 and 4 later (the longest 147 minutes,
  ended with exit code 144). 23 have no notice in their transcript.

## Repository

~/harness/agent-harness

## Scope

1. **A self-matching wait is refused.** `find_violation` refuses a command in
   which a `while` or `until` loop's condition runs `pgrep -f` or `pkill -f`
   (flags in any order or combination) with a pattern that matches the
   argument list of a shell running this very command, whether the call runs
   in the foreground or the background: a second copy of the loop, or any
   other shell holding the same text, is such a shell. The guard builds that
   argument list, joined by spaces as `pgrep -f` reads it, in each form a
   runtime on this machine gives a command shell: Claude Code's
   `/bin/zsh -c source <snapshot> ... eval '<command>' < /dev/null && pwd -P >| <cwd file>`
   and Codex's `/bin/zsh -lc <command>` (docs/specs/codex-parity.md,
   measured on Codex 0.177.4), the varying parts (snapshot path, cwd
   file) in the form the runtime writes them, as
   `harness/supervisor/command_watch.py` recognizes those shells; it refuses
   when the pattern matches either form. The match is judged as `pgrep` judges
   it: as a POSIX extended regular expression through the C library's
   `regcomp` and `regexec` with `REG_EXTENDED`, adding `REG_ICASE` when `-i`
   is given, and with `-x` only a match running from the start to the end of
   the argument list counts. The pattern's own text lies inside that list, so
   a pattern that matches its own text is refused as before, and a pattern
   that matches the wrapper around it, such as one anchored to the shell's
   path, is refused too. The condition is read on its own, so the refusal
   holds when the rest of the command is one the guard cannot read, as in
   entries 1402 and 1422. A pattern that matches neither form, such as one
   with a bracketed first letter, passes.
2. **A Monitor command is not judged.** From Claude Code 2.1.314 on, a hook
   registered on `Bash` also runs on a command the Monitor tool starts and
   receives it as a Bash call with nothing marking it as Monitor's, and its
   deny takes effect; a hook registered on `Bash|Monitor` receives the Monitor
   call's own input instead (Claude Code hooks reference, "Match Monitor
   commands"). On 2026-12-15 this investigation started a Monitor watch with
   `until true; do sleep 1; done; echo probe-monitor-guard` and the guard
   refused it under rule 3. The guard's Claude entry in
   `harness/config/claude-settings.json` is registered on `Bash|Monitor`, and
   the guard judges only payloads whose `tool_name` is `Bash`, so a Monitor
   watch, which ends at its deadline, passes unjudged.
3. **Rules 1 to 3 read through redirections and pipes.** Before judging, the
   guard drops a redirection to `/dev/null`, to `-` or to another descriptor,
   and a redirection from a file, and reads `|` as a boundary between the
   commands it judges. A redirection to a file makes its command work, never an
   idle trailer or a peek. A command the guard still cannot read stays allowed
   (fail open), as do `&`, `||`, `(`, `)`, `$(` and backticks today.
4. **The refusal names the shapes that end, as the session can use them.** The
   deny reason names its rule and, for item 1, why the loop cannot end. The
   guard learns what the session has from its parent process, as
   `harness/hooks/supervisor_waiter.py` reads its parent's argv through
   `harness/supervisor/darwin_process.py`: whether the parent is `codex` or
   `claude`, and, for `claude`, whether its `--disallowedTools` lists Monitor;
   and from its environment whether `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`
   is set. Lane workers have that variable set and Monitor listed
   (`CLAUDE_WORKER_ENV` and `CLAUDE_DENIED_TOOLS` of
   `harness/workers/scripts/flags.py`); investigate agents list only
   `SendMessage`. The shapes, in this order, each named only where the session
   has what it needs:
   - run the job itself with `run_in_background`, and act on its completion
     notice: in a Claude session without the variable. The reason adds that a
     session in a local terminal puts no time limit on a background command,
     while an unattended one stops it at its `timeout`: 30 minutes when none
     is given (10 minutes in a `-p` run whose prompt is given as text), and a
     given `timeout` is capped at 2 hours, a cap `BASH_DEFAULT_TIMEOUT_MS` or
     `BASH_MAX_TIMEOUT_MS` raises;
   - watch the condition with the Monitor tool, whose watch ends at its
     deadline (5 minutes by default, 30 at most, 10 in a single-prompt `-p`
     run), so a longer wait starts the watch again at each deadline notice: in
     a Claude session whose `--disallowedTools` does not list Monitor;
   - poll the job's own process id with `kill -0`: in a Claude session without
     the variable;
   - run the job itself in the foreground, as the command: in a Claude session
     with the variable and in a Codex session;
   - write the pattern so it matches no shell running the command, such as
     with a bracketed first letter: in every session.
   It never names the shell's `wait` on a job of an earlier call, which
   returns at once in a new shell. When the payload holds `agent_id` (a
   subagent or an agent-team teammate), the deny reason adds one conditional
   line: in a foreground subagent, a background command stops when the
   subagent's run ends, so such a subagent does not end its turn to wait. A
   background subagent, the default for one spawned from the main
   conversation and the kind the agent-forum subagent was (its meta records
   `"requestShape":"background"`), keeps its background commands past its
   turn. `harness/config/codex-hooks.json` is left unchanged: Codex runs a
   hook only while its hash is trusted, the install writes no `hooks.state`
   (docs/specs/codex-parity.md), and a changed Codex hook command would leave
   the whole guard unrun in Codex until the owner trusts it again. When the
   parent cannot be read, the deny reason names the shapes of a Claude session
   without the variable and with Monitor, and the last two.
5. **A quiet poll loop is reported.** The command watch judges a Claude command
   idle also when its command text holds a `while` or `until` loop whose body
   sleeps, read by the guard's own parser, and its output file has not grown
   for 600 seconds, whatever short-lived processes start and end under it and
   whatever processor time they use. A Monitor watch's shell is never judged:
   on 2026-12-15 a live Monitor shell of this investigation had the same
   wrapper and parent as a Bash shell, but its standard output was a pipe, and
   the watch judges only a shell whose standard output is a file under
   `tasks/` (`output_file` and `Watch.judge` of
   `harness/supervisor/command_watch.py`). Such a command is then handled as the watch handles an idle command today
   (docs/specs/stuck-cmd.md item 4): a lane worker's is told to the main
   session and stopped 5 min later unless it has ended; the main session's or
   an investigate agent's is told, once, to that agent, and the harness does
   not stop it.

## Verification

- Test: The commands of entries 1384, 1402, 1405, 1422 and 1425 of the agent-forum
  subagent transcript, read from that file, are refused by `find_violation`
  with the item-1 rule, in its foreground and background modes alike.
- Test: A property-based test over generated loop commands (flag order and
  grouping, quoting, `pgrep` or `pkill`, negation, conjunctions in the
  condition, redirections, a pipe after `done`, an unreadable part elsewhere
  in the command): the guard's verdict under item 1 equals the reference. The
  generated patterns include POSIX bracket expressions, `-i` with a pattern
  whose case differs from its text's, `-x`, patterns anchored to the start or
  the end of a shell's argument list, and patterns with a bracketed first
  letter. The reference is the system `pgrep` itself: two shells of each
  runtime's form run the generated loop for a bounded number of passes, a
  Claude Code Bash call for the Claude form and a `zsh -lc` shell for the
  Codex form, and each records whether it saw the other; the command is
  self-matching when they did in either form.
- Test: A payload whose `tool_name` is `Monitor` and whose command is a poll loop
  holding a self-matching `pgrep -f` passes unjudged.
- Test: The deny reason, for a Claude parent with and without Monitor in its
  `--disallowedTools`, with and without `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`,
  with and without `agent_id`, for a `codex` parent and for a parent that
  cannot be read, names exactly the shapes item 4 gives for that session, in
  item 4's order,
  and holds the conditional line on a foreground subagent exactly when
  `agent_id` is present.
- Test: A metamorphic replay over every distinct Bash command in the transcripts
  under `~/.claude/projects` and every Codex `exec_command` under
  `~/.codex/sessions` at the time of the lane: each command the old guard
  refuses is refused under the same rule; each command whose verdict changes
  is listed with its old and new verdict, and the lane's report gives the
  counts beside those measured above.
- Test: `Watch` fed readings shaped like task `bmp5x9u3i` (the command text of entry
  1422, a new `sleep` or `pgrep` child at each read, output not growing)
  judges it idle at 600 seconds; for the main session's or an investigate
  agent's command it sends one notice to that agent and no stop, and for a lane
  worker's it tells the main session and stops the command 5 min later; the
  same readings with output growing at each read are never idle; readings of a
  command without a sleeping loop keep today's verdicts; readings of a shell
  whose standard output is no file under `tasks/`, as a Monitor shell's, are
  not judged.
- Test: A live check on this machine: the hook, run as configured in
  `harness/config/claude-settings.json` and `harness/config/codex-hooks.json`,
  refuses the command of entry 1422 given as its PreToolUse payload;
  `harness/config/codex-hooks.json` is byte for byte what it was at the lane's
  merge base; in a
  live Claude session the Monitor watch this investigation was refused with
  starts, and the same loop given to the Bash tool in the foreground is
  refused; and a background poll loop started in a Claude session with
  `AGENT_HARNESS_IDLE_SECONDS` set low brings that session the notice.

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

- A bound on how long background work may run.
- Session ids: none changed during the stop (`## Aim`).
- A Codex poll loop in the command watch: the Codex watch stays off on Codex
  0.177.4, as docs/specs/codex-parity.md leaves telling a Codex command apart
  from `codex`'s helpers to later work; the Supervisor's record holds the
  Codex forms check `passed: false` for version 0.177.4. Item 5 is for Claude
  commands.

## Execution notes

Built: `harness/hooks/idle_wait_guard.py` (items 1 to 4), `harness/config/claude-settings.json` (item 2, the guard
in a group of its own on `Bash|Monitor`; `harness/config/codex-hooks.json` untouched, byte for byte as at the merge
base), `harness/supervisor/command_watch.py` (item 5). The command watch imports the guard's parser
(`idle_wait_guard.sleeping_loop`), so `command_watch.py` now needs `harness/hooks/` beside it.

Choices the Spec leaves open:

- The guard has its own lexer (quotes, `$(`, backticks, redirections with their descriptor, here-documents)
  in place of `shlex`. Rules 1 to 3 judge what it reads as before; `&`, `||`, `(`, `)`, `$(`, backticks, here-documents
  and a quoted `<` or `>` still leave the command unread and allowed. `$((...))` stays readable, as the old
  guard happened to read it (a command it refused under rule 1 depends on that).
- Item 1 runs first and is named `rule-4 self-matching-wait`. It reads the loop conditions from the lexer's tokens, so
  an unreadable part elsewhere does not matter; conditions inside `$(...)` and backticks are read too. `pgrep` or
  `pkill` with `-v`, or with a restricting option (`-F -G -P -U -g -t -u`), a dynamic pattern (`$VAR`), or more than one
  pattern is not judged (fail open). The regular expression goes through `regcomp`/`regexec` by `ctypes`.
- The Claude shell form is the one measured on Claude Code 2.1.347 on this machine, with the snapshot file, the
  `rm-guard` directory (Claude Code writes it into the shell's `-c` text) and the cwd file in the form it writes them;
  it equalled the real shell's argument list in every part but those. The Codex form is `/bin/zsh -lc <command>`.
- Item 4: the shapes follow the Spec's order, the bracketed-pattern shape in every deny reason, as the Spec names
  it "in every session". The parent is read as `supervisor_waiter.py` reads it; `--disallowedTools` is read in
  the forms `--disallowedTools=A,B` and `--disallowedTools A B`.
- Item 5: `read_command` adds `loop` to each Claude reading, from the whole command text, not the 400-character
  line. A quiet loop is judged on output growth
  alone (processes and processor time ignored, and an unreadable short-lived child no longer voids the reading); its
  notice and its stop line name the loop instead of "no processor time".

Measured (2026-12-16, Claude Code 2.1.347, macOS):

- The reference of the property test is the system `pgrep`: two bounded loops started together, each recording the
  pids its own final `pgrep` found, in the Claude form (`/bin/zsh -c` with the argument list the guard builds) and in
  the Codex form (`/bin/zsh -lc`); 154 generated commands (flags `-f -q -l -i -x -a -n -o` in orders and groupings,
  `until`/`while`/`$(...)`/`&&` conditions, patterns with brackets, anchors, alternation, `.*`, the wrapper's own text,
  `-i` with changed case, `-x`, a pipe after `done`, `( true & )` and `$(date)` elsewhere in the command), 73 of them
  self-matching: 0 differences from the guard. Earlier runs of the same script, before two bugs of the script itself
  were mended (a Codex form run with a wrong flag; other processes on the machine matching broad patterns), are not
  counted. The Claude form here is a replica started with that argument list, not a Bash tool call.
- The five commands of entries 1384, 1402, 1405, 1422 and 1425 are refused with the item-1 rule, foreground and
  background.
- Replay of 48,788 distinct (command, background) pairs of the Claude transcripts and 551 Codex `exec_command`s
  (the corpus has grown since the Spec's 47,127 and 552): old refusals 45 (rule 1: 31, rule 2: 5, rule 3: 9) and
  Codex 7; every one is refused again under the same rule, none relabelled. Newly refused in Claude: 53, of
  them 26 under item 1 (the Spec measured 21), 20 under rule 3 and 7 under rule 2 (4); none in Codex.
  `sleep 40; echo done > file` is allowed.
- `Watch` on readings shaped like task `bmp5x9u3i` (entry 1422's text, a new child at each 30 s read, output not
  growing): idle at 600 s; for a main session or an investigate agent a notice and no stop (`deadline` None), for a lane
  worker the notice and `deadline` 300 s later; output growing at each read: never idle; a plain `sleep` command with a
  new child at each read: never idle; a reading with no `tasks/` output file: not judged.
- A live Monitor shell has standard output no file (pid of the shell, its reading `output: None`) beside a Bash
  shell's `tasks/` file, read from the process table of a real `claude -p` running both.
- Live, real `claude -p` sessions with the guard from this tree as the only hook (`Bash|Monitor`): a Monitor
  watch of `until true; do sleep 1; done; echo probe-monitor-guard` started; the same loop given to Bash in the
  foreground was refused with the shapes of that session (run in background, Monitor, `kill -0`).
- Live, with a test Supervisor and a stand-in herdr (`AGENT_HARNESS_IDLE_SECONDS=60`, `AGENT_HARNESS_STOP_SECONDS=30`),
  a lane worker (`CLAUDE_WORKER_ENV`) running `until [ -e FILE ]; do sleep 5; done` in the foreground: main was told
  80 s after the first reading, every process was gone after 112 s with `claude` alive, and the agent's result held
  the harness's line; an investigate agent running the same in the background was told once and the command kept
  running. The test was a disposable copy of the pruned `tests/test_command_watch_live.py`.
- The hook, as configured in `claude-settings.json` and `codex-hooks.json` (placeholders filled), exits 2 on the
  PreToolUse payload of entry 1422 and exits 0 on the same given as `Monitor`; the deny reason under stand-in parents
  (`claude` with and without `--disallowedTools=Monitor`, with and without the variable, with and without `agent_id`,
  `codex`, an unreadable parent) names exactly the shapes of item 4, in order, and holds the subagent line exactly
  when `agent_id` is present.

Not measured: the Codex form of a command shell from a live Codex (`/bin/zsh -lc` is taken from
docs/specs/codex-parity.md); the Claude form on a machine without Claude Code's `rm-guard` text in the shell.
A worker's session cannot start Monitor itself (`Monitor` is in its `--disallowedTools`), so the Monitor
measurements ran in a nested `claude -p`.

Premises found wrong: none. One to note: item 4 says the parent-unreadable reason names the shapes of a Claude
session "without the variable and with Monitor, and the last two"; that is all five shapes, as built.
