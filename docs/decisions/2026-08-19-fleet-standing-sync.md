# 2026-08-19 ── the Mac→fleet sync is one-way, and it deliberately does not carry everything

## What this records

The owner asked to have "all of my local" on the fleet guest, and wondered whether
the answer was sync. It is, with two constraints that were not visible when the
question was asked and that changed the shape of the answer.

The transfer that already existed (`migration/mac-side/mac-02`, `-04`, `-05`) was
built for one-off catch-ups and last ran on 2026-08-05. This adds
`mac-06-sync.sh` as a standing entry point and a launchd job that calls it, and
records why its scope stops where it does.

## Constraint one: "everything" does not fit, and the shortfall is not marginal

Measured 2026-08-19:

| | |
| --- | --- |
| guest free space | **25 GB** (76 GB volume, 48 GB used) |
| `~/research` alone | **20 GB** — gh 7.3G, cleanup 6.0G, search-methods-campaign 5.0G |
| distill_g1..g4, verify_d1/d2, preprocessed, mineru-test, juminzei-exam* | ~7 GB |
| agent config dot-directories worth carrying | ~5 GB |

So the literal reading of the request overruns the disk before the work itself is
counted. Two ways out were put to the owner: expand the VirtualBox disk and carry
the research data too, or define the scope as the work body and leave the
research data on the Mac. The owner chose the second on 2026-08-19.

That choice has a consequence worth stating plainly rather than discovering later:
**the Mac is now the only copy of `~/research`.** Nothing in this design backs it
up. If that matters, it is a separate job from this one.

Not carried for a different reason — the guest cannot use them, or rebuilds them
cheaper than the tailnet can carry them: `Library/` (40 GB, macOS-only),
`.cache` (33 GB), `.npm`, `.bun`, `.venvs`, `.cargo`, `.rustup`, `Applications/`,
`chrome-for-testing/`, `go/`.

`~/Documents` could not be measured or carried at all: macOS TCC returns
"Operation not permitted" to an agent shell. It is outside this design until
someone grants Full Disk Access or moves it by hand.

## Constraint two: agents run on the guest, so direction is not a preference

The guest is where work executes now. It writes files. A bidirectional sync over
git worktrees and live agent scratch space produces conflicts in exactly the
places that are most expensive to untangle, so the sync is **one-way, Mac → guest,
and never deletes** (no `--delete`).

The two properties that buys:

- guest-side work is never destroyed by a sync arriving
- a tree the Mac has dropped is not silently removed from the guest

The cost, stated so it is not mistaken for a bug: **work created on the guest does
not come back to the Mac.** Moving something guest → Mac is a git operation, not
a sync.

## What `~/.claude` taught us: it cannot be rsynced wholesale

This was the part that would have caused damage, and it is the reason the script
has an exclusion list rather than a source path.

- `.credentials.json` — the guest holds its own working Claude auth. Copying the
  Mac's over it logs the guest out and puts a live credential on the wire for
  nothing.
- `settings.json` — the guest's differs **on purpose**. Section 06 of the
  always-on-host plan removed the SessionStart hooks that call
  `chrome-devtools-axi` and the Tabby status hooks, because neither tool exists
  on the guest. Copying the Mac's file re-adds hooks that fail on every start.
- `skills/` — a symlink farm whose targets are absolute paths under the Mac's
  `$HOME`, which on Linux does not exist under that name at all. rsync
  copies a link verbatim, so what lands is a farm pointing into a directory Linux
  does not have. The links are **recreated on the guest** against `/home/agent`
  instead, and only where a real directory is not already sitting at that name.
- `agent-quota.py`, `governor.py`, `statusline.py` — the same trap, and the one
  that nearly got through. All three are absolute symlinks. Verified on the guest
  before the first live run: all three currently resolve, pointing at
  `/home/agent/harness/agent-harness/harness/quota/`. Sending them replaces three
  working links with dangling ones, the statusline and the quota governor go
  dead, and nothing in any log says why. Excluded.
- `projects/`, `sessions/`, `history.jsonl`, `file-history/`, `session-env/` —
  3.6 GB of this Mac's own transcript history. It is a machine-local log, not
  shared state, and it is 14% of the guest's free space.

`CLAUDE.md` and `agents/*.md` are **not** excluded: those links are relative and
resolve identically on both machines.

The generalisation, since it will come up again: a symlink's portability is
decided by whether it is relative or absolute, and an rsync between two machines
with different home paths carries absolute links as damage that looks like
success.

## What the first run measured

Dry run, 2026-08-19:

| group | volume |
| --- | --- |
| `harness` + `Projects` drift since 2026-08-05 | 1.11 GB across 32 trees |
| small work directories | ~5 MB |
| `~/.claude` authored layer + 11 local skill bodies | 5.2 MB |

So two weeks of drift is about 1.1 GB. The 25 GB of free space is not the binding
constraint on the sync; it was only ever the binding constraint on the research
data.

## Schedule

`com.ivymee.fleet-sync` runs `mac-06-sync.sh --go` on a `StartInterval` of 6
hours. Interval rather than calendar because this is a laptop that sleeps —
launchd fires a missed interval once on wake, so a closed lid delays the sync
instead of skipping it. `RunAtLoad` is false so that loading the job during a
transfer does not start a second rsync over the same trees.

The SSH key has a passphrase in the login keychain. A launchd user agent reaches
the same ssh-agent, so this runs unattended, but a
`Permission denied (publickey)` in `fleet-sync.err.log` means the agent holds no
key — not that the plist is wrong.

## The relink loop was rebuilt after it silently dropped a skill

The first version regenerated the guest's skill farm from a rule: link everything
under `agent-harness/skills`, then special-case `paper-log` and `task-list`, whose
bodies are top-level directories. It ran clean — 36 links, zero dangling — and it
was wrong.

`deckgate` was missing. Its body is at `harness/deckgate/.claude/skills/deck`,
which fits neither branch of the rule. Nothing reported it, because on the guest a
skill that was never linked is indistinguishable from a skill that was never
installed. There is no dangling link to find and no error to read.

The loop now reads the Mac's actual farm, resolves each link with `cd -P && pwd`
(BSD readlink has no `-f`), rewrites the `$HOME` prefix to `/home/agent`, and
sends name/target pairs to the guest. A target the guest does not have is
**reported and skipped**, never linked, so an absent body cannot masquerade as an
installed skill. A target outside `$HOME` has no honest translation and is
reported too.

Second-order note on the same block: the remote half is passed to ssh as the
command string, not as a heredoc. Both a heredoc and a pipe write the ssh
process's stdin, the heredoc wins, and the `while read` loop would then consume
nothing while the run still exited 0.

The general shape, since the sync will grow more exceptions: a rule that
regenerates state from an assumption fails silently when the assumption gains an
exception; reading the state that already exists and translating it cannot.

## Verified 2026-08-19

First live run: 1.12 GB across 26 rsync logs, every one exit 0. Guest went from
25 GB free to 23 GB. 63 skills resolve, 0 dangling. The three absolute quota
symlinks still point at `/home/agent/...` and still resolve, which was the
specific damage the exclusion list was written to prevent.

The launchd job was test-fired with `launchctl kickstart` and completed with
status 0 and an empty stderr, which is what proves the passphrased key is
reachable from a launchd context without a human present.

Throughput measured 240 kB/s at 407 ms RTT: the Mac and the desktop were not on
the same LAN at the time, and the tailnet path was direct to a public address
rather than local. The 1.12 GB took roughly an hour. On the same LAN this is a
few minutes; the 6-hour interval was chosen to be indifferent to which of the two
is true on any given day.

## Correction: "no --delete" did not make the sync safe for guest-side work

The first version of this design was written and shipped with `--delete` absent
and that treated as sufficient protection. The owner asked why guest work does
not come back when both machines hold the same files, and the question exposed
that the protection was aimed at the wrong hazard.

Removal and overwrite are separate hazards. `--delete` governs removal only.
rsync's send decision is `size or mtime DIFFERS`, with no comparison of which
side is newer, so a file an agent edited on the guest an hour ago is overwritten
by the Mac's older copy on the very next run. The guest's work is not "left
behind" — it is destroyed, on a six-hour timer, with every rsync exiting 0.

Verified rather than reasoned: a file was written on the Mac, synced, then edited
on the guest. The next dry run reported `<f.st......` for it — send the Mac's
version. After adding `--update` the same state reported nothing to send, and a
subsequent Mac-side edit was still sent. Both directions checked, not just the
one that was broken.

`--update` skips any file newer on the receiver. The Mac still wins whenever the
Mac's copy is genuinely the later edit, which is the "Mac is authoritative" rule
this design wanted in the first place. It compares mtimes across two machines, so
it depends on their clocks agreeing: measured 1 second apart on 2026-08-19.

What remains true and is not fixed by this: a file edited on BOTH sides, with the
Mac's edit later, still loses the guest's version. One-way sync cannot merge. The
rule is unchanged — work that must survive on the guest travels back through git,
not through this script.

## The guest had accumulated 15 GB the Mac had never seen

Asked why guest work does not come back, the survey that followed found 11
repositories present on the guest and absent from the Mac, totalling 15 GB. They
were not created by any transfer: the fleet has been running agents since
2026-07-29 and they are what those agents built. A one-way sync that never
deletes has no mechanism to surface this, and nothing did — it came out of an
unrelated question.

Their recoverability was checked before anything was proposed, because "delete"
and "delete the only copy" are different acts:

| | |
| --- | --- |
| on GitHub, nothing unpushed | requirements-agent, maul-team-mirror, harness-graph |
| on GitHub, **1 commit unpushed** | query-construction |
| no remote, not on the Mac — the guest was the only copy | last-train, x-replica, 01-acebreaker, x-enveloped, x-anime-forge, x-day-seat |
| on both, diverged, no remote | harness-polish (Mac 0852d0c8, guest 6e813e61, 9.2 GB) |

That was put to the owner, who reaffirmed: the Mac is authoritative and none of it
was wanted. All 11 were removed from the guest on 2026-08-19, reclaiming 15 GB
(23 GB free → 38 GB). No process had a cwd inside any of them at the time, which
was checked first. This is recorded because six of those trees existed nowhere
else and the deletion cannot be undone.

## Why the answer was not `--delete`

Making the guest an exact mirror would have prevented the accumulation and would
prevent the next one. It is still rejected. `--delete` removes whatever the Mac
does not have, and the transfer deliberately excludes `.venv`, `node_modules`,
`__pycache__` and build output — all of which the guest builds for itself and
needs. Mirroring would strip them on a six-hour timer.

`--audit` was added instead: it lists guest-only trees with their size and
whether a remote could restore them, deletes nothing, and leaves the decision
with the owner. Run it when the guest's disk gets tight, or monthly.

`--update` is kept even though the Mac is authoritative. Under that rule the
Mac's edits are the later ones and travel normally, so the flag costs nothing;
what it still buys is that guest-side work is never destroyed silently, only
deliberately, as it was here.

First audit run, immediately after the deletion, found five more guest-only
trees totalling ~1.6 GB: `requirements-agent-materials` (1.3G), `copywork`
(282M), `x-carapace` (18M), `site-works`, `site-erosion`. None have a remote.
Reported to the owner, not touched.

## The guest's login shell is zsh, and it silently voided a delete pass

The five trees the first audit found were removed on the owner's instruction. The
first attempt reported this:

```
なし Projects/requirements-agent-materials harness/copywork harness/x-carapace ...
=== 空き: 38G -> 38G ===
```

Five entries printed as one, nothing deleted, exit 0. The list had been held in a
variable and iterated with `for r in $TARGETS`. That command string was handed to
ssh, which runs it in the guest user's LOGIN shell — and the guest user's shell is
zsh, which does not word-split unquoted parameters. The whole list became a single
filename, no such directory existed, and the loop honestly reported "なし" for it.

The tell was the unchanged free space, not the wording. Had the sizes not been
printed alongside, "なし" for every entry reads exactly like "already clean".

Two rules follow, and the second is the general one:

- Anything bash-shaped sent to this guest goes through `bash -s` (script on
  stdin) or `bash -c "$(printf '%q' …)"`. Never a bare command string. The
  earlier deletions were correct only because their lists were written literally
  in the `for` line, which needs no splitting.
- A destructive pass must report a quantity that changes — bytes reclaimed, count
  removed — not a per-item status. Status text is emitted just as confidently by
  a loop that iterated zero times.

The relink block was hardened the same way even though it was never affected: it
reads its input with `read` instead of splitting a variable, so zsh handled it
correctly, but it is bash-shaped code and now says so. Re-verified after the
change: 18 links, 0 absent, 0 dangling.

## Final state, 2026-08-19

Guest free space 23 GB → 40 GB across the two deletions (16 trees, ~16.6 GB).
Forward sync runs every 6 hours under `com.ivymee.fleet-sync`, verified working
unattended. `--audit` lists guest-only trees and deletes nothing.

## Cleanup sweep: 4.5 GB of CUDA on a machine with no GPU

Asked what else looked like junk, the sweep found one item worth naming
separately. `Projects/recall/.venv` was 5.0 GB, of which:

| | |
| --- | --- |
| `nvidia-*` (15 packages, CUDA 13 runtime) | 2.7 GB |
| `torch 2.12.1+cu130` | 1.1 GB |
| `triton` | 689 MB |

The guest's display adapter is a VMware SVGA II, there is no `nvidia-smi`, and
`torch.cuda.is_available()` returned False. None of it could ever run. torch is
not a declared dependency at all — it arrives transitively through
`sentence-transformers`, and nothing in the project imports it directly, so the
default PyPI wheel (CUDA on Linux) was pulled in without anyone choosing it.

Replaced with `torch==2.12.1+cpu` from the PyTorch CPU index (183 MB download)
and the 16 CUDA packages uninstalled: **5,128 MB → 1,305 MB**. Verified after,
not assumed: `sentence_transformers 5.6.0` imports and a tensor op evaluates.

**This is not durable.** `uv.lock` still resolves torch from the PyPI registry,
so the next `uv sync` on the guest restores the CUDA build. Making it stick needs
a platform-marked source in `pyproject.toml`:

```toml
[[tool.uv.index]]
name = "pytorch-cpu"
url = "https://download.pytorch.org/whl/cpu"
explicit = true

[tool.uv.sources]
torch = [{ index = "pytorch-cpu", marker = "sys_platform == 'linux'" }]
```

The marker is required. The Mac is arm64 macOS, where torch has no CUDA build and
no `+cpu` variant, so pinning the CPU index unconditionally would break
resolution on the authoritative machine. Not applied — it is a change to the
project's dependency configuration, not cleanup, and it is the owner's call.

## What the first survey missed, and why

The survey behind the sweep used `du -sh ~/*/`, which does not match
dot-directories. It therefore reported the guest's largest consumers while
silently omitting `~/.cache` — 5.8 GB, the single biggest reclaimable item on the
machine. The gap surfaced only because the disk numbers stopped adding up after
the CUDA removal.

`uv cache prune` reported "No unused entries found" and freed nothing; `uv cache
clean` removed 38,481 files it called 5.7 GiB, and `df` showed **4,544 MB**
actually returned. The difference is hardlinks: uv links cache entries into
venvs, so an entry still referenced by a live environment frees nothing when the
cache copy is dropped. Trust `df`, not the tool's own total.

## Guest: 23 GB free → 44 GB

Repos deleted on instruction (16 trees) plus this sweep: CUDA stack 3,823 MB,
uv cache 4,544 MB, 107 superseded builds of `MSprimary/業務アプリモック/dist`
(`build.py` regenerates them; the newest was kept) plus its 583 MB `archive`,
539 `__pycache__` and 21 `.pytest_cache` directories, and stale home-level
backups and zero-byte transcript files.

## Deliberately not deleted, with the reason

- `~/.grok/sessions` on the Mac, 14 GB. Not junk. It is the evidence base this
  repository's own grok manual cites turn counts from; deleting it is
  irreversible and would strip the provenance behind published claims.
- `~/.cache/huggingface` on the Mac, 17 GB. A cache, but a live one: the models
  were last touched 2026-08-03..07 (musicgen, silentcipher, Irodori-TTS,
  faster-whisper, controlnet-openpose-sdxl). Refetching is 17 GB over a link
  measured at 240 kB/s.
- `node_modules` on the guest, 2.4 GB across 116 trees. Regenerable, but removing
  it breaks every one of them until reinstalled, and at 44 GB free there is
  nothing to buy.
- `Projects/openclaw/.git`, 2.19 GiB packed. Repository history, not junk, and
  already packed — `gc` will not shrink it.
- The Mac's `~/.cache/uv`, 12 GB. `prune` could not take the lock: two
  `uv run … recall_spike.mcp_server` processes and a uvicorn backend were live.
  Not forced.

## Both held items deleted on instruction, 2026-08-20

The two Mac-side items withheld above were put to the owner with their reasons.
Both were reaffirmed and removed: `~/.cache/huggingface` (17 GB) and
`~/.grok/sessions` (14 GB). Mac free space 127 GB → 159 GB. No process held a
file in either directory at the time, which was checked with `lsof` first — the
`pgrep grok` hits were processes carrying `.grok/bin` in `PATH`, not the CLI.

The consequence recorded so it is not rediscovered as a mystery: this
repository's grok manual quotes turn counts taken from that session store
("728 of the 810 cancelled turns in this machine's history"). Those figures can
no longer be re-derived on this machine. They stand as of their measurement date
and any future claim of the same kind starts from an empty store.

## 2026-08-20: an exclusion outlives its reason silently

Re-checking the four entries in `EXCLUDE_TREES` against both machines found two
that no longer match anything and one whose justification had become false:

- `mv-models` and `x-anime-forge/models` are no-ops. Neither path exists on this
  Mac, and a scan found zero `*.incomplete` files under `~/harness` or
  `~/Projects`. Both are kept as insurance and now say so.
- `harness-polish` was excluded because it was a live working tree **on the
  guest** that rsync would snapshot mid-write. That guest copy was deleted on
  2026-08-19, so the argument is void. It stays excluded on a new basis — the
  Mac's copy is 15 GB and the owner chose not to keep it on the guest — and the
  comment now says which reason is doing the work.

This is the failure mode worth naming: an exclusion that has outlived its reason
keeps behaving exactly like one that has not. It never errors, so nothing
prompts the re-check. Only re-reading it against the machines does.

`mac-02-transfer.sh`, `mac-04-catchup.sh` and `mac-05-projects.sh` now refuse to
run, exit 2, and name `mac-06-sync.sh`. A comment would not have been enough:
none of them has `--update`, so running one today overwrites guest-side edits
with older Mac copies — the defect mac-06 exists to close. `I_MEAN_IT=1`
overrides for the historical case.

The audit run immediately after found a guest-only tree that did not exist
yesterday, `harness/x-delta-v` (23 MB, no remote). The accumulation is not a
backlog that was cleared once; it is the steady state of a one-way sync, and the
audit is the thing that makes it visible.

Still open: `~/.cache/uv` on the Mac, 12 GB. `prune` could not take the lock on
either attempt — `uv run … recall_spike.mcp_server` holds it, and that is a
registered MCP server, not something to kill for a cache sweep.
