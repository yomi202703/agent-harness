# Away mode: a mark the owner sets when leaving the machine, which keeps it awake and starts the full run

## Scope

### The owner's words (verbatim)

- Round 1: 「away-mode マシンから離れるときに私が入れる「離席中」の印を出し入れする仕組みを作りたい。いまは Amphetamine という Mac のアプリでスリープを止めているが、これを内製して、acceptance-rules の全件実行を始める起点にしたい。将来ほかの環境にも展開したいので Mac には依存させない。中身は環境に依存しない Python のコマンドにし、印を出す・消す・いまの状態を見る、ができるようにする。印を出している間はマシンがスリープしないようにし、Mac では caffeinate、ほかの環境ではその環境の手段を使う。Mac ではメニューバーから押せるボタンを付けたいが、それは中身のコマンドを呼ぶだけの薄い殻にして、ほかの環境では殻だけを作り直せばよい形にする。Amphetamine にある自動トリガー(指定したアプリが動いている間、など)は最初は入れない。いまの Amphetamine の使い方で代わりになるのか、印を出したとき acceptance-rules の全件実行にどうつなぐか、メニューバーの殻を何で作るのが軽いかを調べて示してほしい。」
- Round 2, answers to the investigators' questions: 「1 蓋を開けたままでも閉じたままでも使えるようにしたい。閉じたまま使うのに何が要るか(外部ディスプレイの有無、管理者権限が要るか、など)も調べて示してほしい。2 電源につないだときもバッテリーのときも使えるようにする。3 メニューバーの殻は SwiftBar のプラグインでよい。4 直前の Landing の後にすでに全件実行が終わった同じ main の commit なら、印を出してももう一度は走らせない。5 印を消しても、走っている全件実行はそのまま走らせ続ける。6 away-mode は acceptance-rules が取り込まれるのを待ってから始める。7 Windows には対応しない。macOS と Linux だけでよい。」
- Round 3, answers to the investigators' questions: 「1 まず Amphetamine がどう実装されているかを調べてほしい。何もつないでいない状態で蓋を閉じたときや、バッテリーで動かしているときに、どうやってスリープを止めているのか(管理者権限を使うのか、補助ツールが要るのか、落ちたときに設定が残らないようにどうしているのか)を確かめる。基本的に Amphetamine と同じ実装でよい。調べても分からなかったことだけを私に質問すること。2 蓋を閉じて使うとき、外部ディスプレイも電源も外付けのキーボードやマウスも、何もつないでいない。3 Linux も考えなくてよい。対応するのは macOS だけにする。」
- Round 4, answers to the investigators' round 3 questions (1: at what
  battery level to release the hold; 2: whether to install the Power
  Protect-like sudoers file): 「解除は10%とかでいいだろう.2入れる.」
- Round 5, answers to the investigators' round 4 questions (1: after low
  battery released the hold, whether it starts again by itself when power is
  connected or only at the next `on`; 2: whether `on` refuses when the Mac
  is already on battery at 10% or less): 「1自動的に再開される. 2拒否する」
- Round 6, answer to the investigators' round 5 question (whether a Mac
  that slept after the low-battery release, lid closed with nothing
  attached, must also be woken by connecting power): 「1 それでよい。電源をつないで充電を始めるのは、電池が切れているのに私が気づいたときで、そのときは私自身が Mac を開く。開けば Mac は起きてスリープ止めも再開するので、電源をつないだだけで Mac を起こす仕組みは要らない。」
- Where a later answer differs, the later one holds: round 3 item 3 replaces
  round 2 item 7's 「macOS と Linux だけでよい」 and round 1's 「ほかの環境ではその環境の手段を使う」
  for now; the command still keeps the means in one place so another
  environment replaces only that part and the shell (round 1).
- Earlier, in `docs/specs/acceptance-rules.md`: (Round 4) 「launchd などの OS の仕組みには頼らない。将来ほかの環境にも展開したいので、Mac に依存させたくない。」; (Round 7) 「私がいないことは推測せず、私が明示的に出す「離席中」の印で判断する。Claude Code は作業中に自分で caffeinate を起動しているので、caffeinate が動いているかどうかは印にならない。」; (Round 8) 「印はマシン全体で 1 つでよい。」 and 「スリープを止めること自体は away-mode の Spec で扱う。」

### Now

- Nothing in the repository sets or reads an "away" mark, and nothing in it
  keeps the machine awake. The owner keeps the Mac awake with Amphetamine,
  outside the repository.
- `harness/infrastructure/monitor.py` only observes network, sleep and
  reboot; its launchd template runs it every 60 seconds "without preventing
  sleep", and the Spec that made it listed "no `caffeinate`" among its
  non-goals (`docs/specs/agent-sleep-network.md`). Its default state
  directory is `~/.local/state/agent-harness/infrastructure`, outside every
  worktree, overridable by `AGENT_HARNESS_INFRA_STATE_DIR`.
- Sleep has cost work: on 2026-10-19 the Mac went into idle sleep on battery
  and three concurrent ChatGPT outside-check sends ended in the same second
  (`docs/specs/agent-sleep-network.md`).
- The full run on main does not exist yet: `scripts/main_suite.py` is not in
  the snapshot. `docs/specs/acceptance-rules.md` (not yet landed) item 5
  specifies it, and it already fixes what this Spec must fit:
  - The mark is a file named `away` in `~/.local/state/agent-harness/`; an
    environment variable can point to another directory; its presence alone
    is the mark and `main_suite.py` does not read its content. One mark for
    the whole machine.
  - A landing only leaves a request. `main_suite.py start` returns at once
    and starts a detached run, under the same farm-checkout condition as
    `controller.py` `detach`, only when a request and the mark are both
    present; a run clears the requests and checks the main commit current
    when it starts. "That Spec states that its set command calls
    `main_suite.py start`" refers to this Spec.
  - The mark is checked only before a run begins; removing it does not stop
    a run in progress. A run paused by sleep continues on waking, counting
    only awake time.
- `harness/farm/controller.py` `detach` starts nothing outside the farm's own
  checkout unless `FARM_CONTROLLER_ANY_CHECKOUT=1` (`may_start`).

### What the research found

- **Lid open, on power and on battery (owner, round 2 items 1 and 2).**
  `caffeinate -i` keeps a Mac from idle sleep on battery and on AC power;
  `-s` holds only on AC, so `-i` is the one that covers both. It needs no
  administrator rights and its assertion ends when the process ends. With
  the lid open it replaces an Amphetamine session. It does not stop the
  sleep that closing the lid causes.
- **How Amphetamine keeps a closed Mac with nothing attached awake (owner,
  round 3 items 1 and 2).** Amphetamine is a sandboxed App Store app. Its
  pieces, from its App Store release notes, its own GitHub repositories
  (`x74353/Amphetamine-Power-Protect`, `x74353/Amphetamine-Enhancer`) and
  their issues:
  - Idle sleep: a power assertion of the kind `caffeinate -i` takes
    (`PreventUserIdleSystemSleep` appears held in the logs quoted in
    Amphetamine-Enhancer issue 46).
  - The closed lid ("Closed-Display Mode", since 5.0): a reverse-engineering
    note on Amphetamine 5.3.2 (barnowl pull request 16) reports that
    `-[AmphSession enableCDM:]` opens the `IOPMrootDomain` user client and
    calls its method 12 (`kPMSetClamshellSleepState`) with 1 to start and 0
    to end: no `pmset`, no administrator rights, no helper. Apple's open
    kernel source (`xnu` `iokit/Kernel/RootDomainUserClient.cpp`) agrees:
    that method has no entitlement or privilege check (unlike its neighbours
    that call `clientHasPrivilege(..., kIOClientPrivilegeAdministrator)`)
    and sets the root domain's clamshell-sleep-disable flag with
    `kClamshellSleepDisablePowerd`. Nothing there clears the flag when the
    calling process closes or dies: it outlives its holder like a setting.
    The kernel flag does not depend on the power source, which is how it
    holds on battery.
  - The built-in display: since 5.3 Amphetamine forces the built-in display
    to sleep when the lid is folded closed, "to prevent display burn-in",
    and the Mac stays awake with the display folded and asleep. `pmset
    displaysleepnow` does that without administrator rights; the lid state
    is `AppleClamshellState` in `ioreg`, also readable without them.
  - Power Protect (5.3.1 on, Apple Silicon laptops only, a separate
    download): "Closed-Display Mode may not work as expected after
    connecting or disconnecting your Mac from an external power source." It
    is a script in `~/Library/Application Scripts/com.if.Amphetamine/` and a
    file `/private/etc/sudoers.d/amphetamine_powerProtect`, installed once
    with Touch ID or an administrator password; the sudoers file lets
    exactly `pmset -a disablesleep 1` and `pmset -a disablesleep 0` run
    without a password. Amphetamine runs the script at the start and end of
    each closed-display session. Without it closed-display mode "will still
    work", but a session fails when power is connected or disconnected; the
    owner's closed-lid case has nothing connected (round 3 item 2). The
    owner will install the equivalent file (round 4: 「2入れる」), so the
    `disablesleep` step is expected to be available on the owner's Mac.
  - Leftover settings after a crash: Amphetamine itself does not clean up;
    its companion app Amphetamine Enhancer (not sandboxed) adds a
    "Closed-Display Mode Fail-Safe". In its maintained fork that is a
    watchdog polling every 10 seconds that turns sleep back on if Amphetamine
    quits or crashes with closed-display mode on, started by a LaunchAgent in
    `~/Library/LaunchAgents/`. A LaunchAgent is the OS job the owner does not
    want (acceptance-rules owner round 4), so this Spec makes the checks the
    owner already runs (the plugin every minute, `on`, `off`) restore what a
    dead holder left.
  - Known failures: Amphetamine-Enhancer issue 46 shows `SleepDisabled`
    back at 0 and "Clamshell Sleep" on AC and on battery after a session was
    replaced, fixed by restarting Amphetamine; a lid-closed Mac on battery
    with sleep disabled runs warm and drains the battery. Amphetamine
    offers to end a session when the battery is low; the owner chose to
    release the hold at about 10% (round 4: 「解除は10%とかでいいだろう」),
    to have it start again by itself when power is connected, and to have
    `on` refuse on battery at that level (round 5: 「1自動的に再開される.
    2拒否する」). A holder process does not run while the Mac sleeps, so a
    holder that released the hold sees the power connection only at its
    first check after the Mac wakes; the owner accepts this, since they
    connect power only after noticing the battery ran out and then open
    the Mac themselves (round 6).
    `pmset -g batt` reports, without administrator rights, whether the Mac
    draws from battery or AC power and the battery percentage.
  - Not confirmed: whether the clamshell call still works on this Mac's
    macOS (Darwin 25), and whether a reboot clears `disablesleep`. Neither
    can be checked offline in a lane; the real-machine check is a separate
    held row (acceptance-rules item 1).
- **Other environments.** Linux is out for now (owner, round 3 item 3) and
  Windows is out (owner, round 2 item 7).
- **Joining the full run.** `on` is the second start point of
  `scripts/main_suite.py start`; nothing in `away.py` decides whether to run.
  The owner's "the same main commit already fully run after the last
  Landing is not run again" (round 2 item 4) already follows from
  `acceptance-rules.md` item 5: only a landing leaves a request, a run
  clears the requests, and `start` runs nothing without one. `off` removing
  the mark does not stop a run (owner, round 2 item 5), and after `off` the
  machine may sleep again; a run then pauses and continues on waking
  (`acceptance-rules.md` item 3). Keeping the machine awake is what lets the
  up-to-1800-second run finish while the owner is away.
- **Menu-bar shell: a SwiftBar plugin (owner, round 2 item 3).** A plugin is
  one executable script in SwiftBar's plugin folder, named
  `{name}.{interval}.{ext}` (the interval is optional, for example `1m`).
  Each run prints the menu-bar title, a `---` line and the menu items; an
  item with `bash=ABSOLUTE_PATH param1=... terminal=false refresh=true` runs
  that program in the background on click and reruns the plugin. SwiftBar
  runs on macOS 12 or later and is chosen on first launch by pointing it at
  a plugin folder (nested folders and symlinks are followed). No build step.
  Another environment replaces only this script.

### Finished

This work starts only after `docs/specs/acceptance-rules.md` has landed and
`scripts/main_suite.py` exists (owner, round 2 item 6).

1. Create `harness/away/away.py`, a Python command using only the standard
   library, whose macOS means (item 3) is loaded only on macOS, with three
   subcommands:
   - `on`: starts a detached holder that keeps the machine from sleeping,
     then writes the mark, then calls `scripts/main_suite.py start` of the
     same checkout without waiting for it, then prints the status. If the
     holder cannot start, it writes no mark and does not call `start`.
     When `pmset -g batt` shows the Mac drawing from battery at 10% or less,
     `on` refuses (owner, round 5: 「2拒否する」): it exits non-zero, says the
     battery is too low, starts no holder, writes or changes no mark and
     does not call `start`; with a mark already present it leaves the mark
     and its holder as they are. On AC power the level does not refuse. With
     the mark already present and its holder alive, it starts no second
     holder and leaves the mark as it is; it still calls `start`. With the
     mark present and its holder dead, it first restores what that holder
     left (item 3), then starts a new holder, records it in the mark and
     clears `released`.
   - `off`: ends the holder, which restores the settings it changed (item 3),
     removes the mark and prints the status. With the holder already dead it
     restores what the holder left itself. With no mark it changes nothing.
     It does not stop or signal a running full run (owner, round 2 item 5).
   - `status`: prints one JSON object with at least `away` (whether the mark
     is present), `since` (ISO 8601 or null), `method` (the means in use, or
     null), `holding` (whether the recorded holder is alive and holding,
     not released),
     `lid_closed_hold` (whether the clamshell flag of item 3 is set by a live
     holder), `power_protect` (whether the `disablesleep` step of item 3
     is available) and `released` (`"battery"` while the holder has released
     the hold at low battery and waits for power, item 3, otherwise null).
     A mark whose holder has died, or whose live holder has released the
     hold, reports `away` true and `holding` false; `holding` is never true
     from the mark alone. When the
     holder is dead and the mark records settings it changed and did not
     restore, `status` restores them first and reports that it did, so the
     plugin's minute refresh (item 6) is the fail-safe Amphetamine Enhancer's
     watchdog is, without an OS job; this is the only write `status` makes.
2. The mark is the file `away` that `scripts/main_suite.py` looks for: in
   `~/.local/state/agent-harness/` by default, or in the directory named by
   the same environment variable `main_suite.py` reads, so `main_suite.py`
   and `away.py` always agree and every checkout and session sees one mark
   (acceptance-rules owner round 8). `away.py` may keep `since`, `method`
   and the holder in the file's content, which `main_suite.py` does not read.
   The holder is recorded by pid and process start time, so a reused pid is
   not taken for it. The mark is written atomically, so `main_suite.py`
   never sees a half-written file, and `on` and `off` are serialised by a
   lock file in the same directory.
3. The means of keeping awake is chosen by platform in one place in
   `away.py`. On macOS it is Amphetamine's (owner, round 3 item 1:
   「基本的に Amphetamine と同じ実装でよい。」), so it holds with the lid open or
   closed, with nothing attached, on AC power and on battery (owner, round 2
   items 1 and 2; round 3 item 2). The holder, a detached process:
   - runs `caffeinate -i` as its child for idle sleep (owner, round 1);
   - sets the clamshell-sleep-disable flag by calling method 12
     (`kPMSetClamshellSleepState`) of the `IOPMrootDomain` user client with
     1, through Python's `ctypes` and the IOKit framework, with no
     administrator rights and no helper, and records in the mark that it set
     it;
   - when `sudo -n /usr/bin/pmset -a disablesleep 1` is allowed without a
     password (Power Protect's sudoers rule, which the owner installs: round
     4 「2入れる」), and `pmset -g` showed `SleepDisabled` 0 before, runs it
     and records that it did, so a power source change does not end the
     hold; when it is not allowed it never prompts, holds without it and
     `status` reports `power_protect` false;
   - while it runs, reads `AppleClamshellState` from `ioreg` every few
     seconds and runs `pmset displaysleepnow` when the lid turns closed, so
     the built-in display sleeps under the lid;
   - in the same loop, reads `pmset -g batt`; when the Mac draws from
     battery and the level is at or below 10% (owner, round 4:
     「解除は10%とかでいいだろう」), it releases the hold: it restores what it
     recorded and ends its `caffeinate` child as below, records `released`
     `"battery"` in the mark, and keeps running and checking `pmset -g batt`.
     On AC power the level is not a reason to release. The mark stays,
     because only the owner sets and removes it (acceptance-rules owner
     round 7: 「私がいないことは推測せず、私が明示的に出す「離席中」の印で判断する。」);
     the machine may then sleep, and a full run in progress pauses with it
     (`acceptance-rules.md` item 5);
   - while released, at the first check that shows the Mac drawing from AC
     power, it starts the hold again by itself (owner, round 5:
     「1自動的に再開される」): a new `caffeinate -i` child, the clamshell flag
     1 and, under the same conditions as above, `disablesleep 1`, each
     recorded in the mark, and it clears `released`. If the Mac slept after
     the release, that check is the first one after it wakes, and
     nothing in this Spec wakes it (owner, round 6). If the
     clamshell call or the child fails then, it restores what it set and
     exits, leaving the mark, which `status` shows as `away` true and
     `holding` false;
   - on `off`, on SIGTERM, SIGINT or SIGHUP, and when its `caffeinate` child
     ends while holding, restores what it recorded (clamshell flag 0, and
     `disablesleep 0` only if it set 1), ends the child, clears those
     records in the mark and exits; `off` also ends a released holder. A
     holder killed without that leaves records that `on`, `off` and
     `status` restore (item 1).
   - Any other platform, Linux and Windows included (owner, round 2 item 7;
     round 3 item 3), a missing program or a refused clamshell call: `on`
     exits non-zero, says why, restores anything it already set and writes
     no mark.
   Nothing needs administrator rights except the optional `disablesleep`
   step, which uses only a rule the owner installs outside the repository.
   `AGENT_HARNESS_AWAY_FAKE`, naming a directory, replaces every system
   call of the means (the `caffeinate` child with a harmless long-running
   child, the clamshell call, `sudo -n pmset`, `pmset -g`, `pmset -g batt`,
   `ioreg`, `displaysleepnow`) with stand-ins that append each call to a
   log in that directory and read the lid state, `SleepDisabled`, the power
   source and battery level, whether `sudo -n` is allowed and whether the
   clamshell call fails from files in it, so tests
   change no real power setting and run on any platform.
4. Uses no launchd job, systemd unit or other OS service, and no automatic
   trigger such as "while an app runs" (owner, round 1; acceptance-rules
   owner round 4).
5. `away.py` does not decide whether a full run happens. `on` only calls
   `scripts/main_suite.py start`, whose request rule runs nothing when no
   landing has left a request since the last run, so the same main commit
   already fully run after the last Landing is not run again (owner, round 2
   item 4), and starts a run on the latest main when one has. The farm-
   checkout condition is `main_suite.py start`'s own.
6. Create `harness/away/swiftbar/away.1m.sh`, a SwiftBar plugin (owner,
   round 2 item 3) that only calls `away.py`: each run calls `away.py
   status` with the absolute path of the checkout holding the plugin, shows
   whether the owner is away and, when `away` is true and `holding` false,
   that the machine is not held awake (and, when `released` is
   `"battery"`, that low battery released it until power is connected); its menu has one item that calls
   `away.py off` when away and `away.py on` otherwise, with
   `terminal=false refresh=true`. The one-minute interval shows a holder
   that died without a click and, through `status`, restores what it left
   (item 1). Comments at the top of the plugin give the owner's one-time
   steps outside the repository: pointing SwiftBar's plugin folder at
   `harness/away/swiftbar/` (or a symlink to it), and the Power
   Protect-like sudoers file the owner installs (round 4: 「2入れる」), with
   its exact content, under `/private/etc/sudoers.d/`, that lets
   only `/usr/bin/pmset -a disablesleep 1` and `/usr/bin/pmset -a
   disablesleep 0` run without a password for the owner's user, checked
   with `visudo -c`. The repository installs neither.
7. Create `tests/test_away_mode.py`, with one line per test in
   `tests/EVIDENCE.jsonl` whose `specs` lists `docs/specs/away-mode.md`.
   With a temporary state directory and `AGENT_HARNESS_AWAY_FAKE` set, it
   checks that `on` writes the mark and a live holder that started the idle
   child and set the clamshell flag to 1; that with `sudo -n` allowed and
   `SleepDisabled` 0 it also set `disablesleep 1`, with `SleepDisabled`
   already 1 it did not, and with `sudo -n` refused it did not and `status`
   shows `power_protect` false; that the lid turning closed runs
   `displaysleepnow`; that on battery the level falling to 10% makes the
   holder restore the clamshell flag and `disablesleep` it set and end its
   idle child while it stays alive and the mark stays, with `status`
   reporting `away` true, `holding` false and `released` `"battery"`, that
   11% on battery and 5% on AC power do not, and that the power source then
   turning to AC makes the same holder start a new idle child, set the
   clamshell flag (and `disablesleep` under the same conditions) again and
   clear `released`, with `status` reporting `holding` true; that `on` on
   battery at 10% refuses with no holder, no mark and no `start` call, at
   11% on battery and at 5% on AC power does not refuse, and with a mark
   present at 10% on battery leaves that mark and its holder unchanged;
   that `off` ends a released holder and removes the mark; that a second
   `on` starts no second holder; that
   `off` restores the clamshell flag to 0 and `disablesleep` to 0 only when
   the holder set it, ends the holder and removes the mark; that a holder
   sent SIGTERM restores the same; that after a holder is killed with
   SIGKILL, `status` reports `away` true and `holding` false and restores
   the clamshell flag and `disablesleep` it left, and `on` restores them
   before starting a new holder; that an unsupported platform, a missing
   program or a failing clamshell call makes `on` fail with no mark, no
   `start` call and nothing left set; that `on` calls
   a stand-in `scripts/main_suite.py start` and returns without waiting for
   it; that `off` leaves a running stand-in run alive; that the mark lies
   where `main_suite.py` looks for it under the same variable; and that the
   plugin, run with a stand-in `away.py`, prints an item calling `off` when
   away and `on` when not.

## Non-goals

- Automatic triggers of Amphetamine (an app running, a download, a timer)
  (owner, round 1).
- Linux (owner, round 3 item 3), Windows (owner, round 2 item 7), and
  menu-bar shells other than SwiftBar.
- A LaunchAgent or other OS job as a fail-safe watchdog, as Amphetamine
  Enhancer uses (acceptance-rules owner round 4); the plugin's refresh,
  `on` and `off` restore instead.
- Installing the sudoers rule from the repository (the owner installs it
  once, round 4), or prompting for an administrator password or Touch ID
  at `on`.
- Checking on the real Mac that the closed lid, with nothing attached and
  on battery, stays awake through a full run and that the settings are
  restored after `off` and after a killed holder. It needs the real machine
  and the owner closing the lid, so it is a separate row admitted with
  `--hold` (acceptance-rules item 1).
- Waking a sleeping Mac when power is connected after a battery release,
  for example with a scheduled `pmset` wake; the released holder resumes at
  its first check once the Mac is awake, which the owner opening the lid
  brings about (owner, round 6: 「電源をつないだだけで Mac を起こす仕組みは要らない。」).

## Owned paths

- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-135301.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-012150.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-173251.md`
- `docs/failures/f-ah-20261023-174107.md`
- `docs/failures/f-ah-20261024-012014.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-114541.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261028-025721.md`
- `docs/failures/f-ah-20261028-031940.md`
- `docs/failures/f-ah-20261028-194516.md`
- `docs/failures/f-ah-20261028-205112.md`
- `docs/failures/f-ah-20261028-205649.md`
- `docs/failures/f-ah-20261029-013339.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261104-003132.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/chatgpt-issue-wait.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/away/away.py`
- `harness/away/swiftbar/away.1m.sh`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/controller.py`
- `harness/infrastructure/monitor.py`
- `scripts/check_repo_shape.py`
- `scripts/setup_repo.py`
- `scripts/todo_v3.py`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_away_mode.py`
- `tests/test_evidence_guards.py`
- `tests/test_failure_guards.py`

Written by `scripts/todo_v3.py admit`.

## Acceptance

`python3 scripts/check_test_evidence.py --spec docs/specs/away-mode.md`
