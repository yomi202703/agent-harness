# Phase 1 alternative: running jev locally

This file is Phase 1's third alternative in full, lifted out of
`_dev/plan/exsource-jev.md` unchanged. The plan keeps the three triggers that reach it,
the visible condition that picks an arm, the command, and what happens when the launch
fails; the procedure lives here, because a 260-line alternative inside a phase puts that
phase past grill-plan's 200-line cap (SKILL.md, "Task right-sizing").

Nothing here is reached on a healthy run. It is read only when one of the three triggers
in the plan's Phase 1 has fired.

## The alternative, verbatim

- The owner does not want a hosted key at all, or the account's rate ceiling (1200 rpm,
  G11) is reached, or `jev` returns HTTP 429 → run jev **locally**, which is not an api
  under G1 — and, in the keyless case, with step 3's placeholder, which is the line that
  lets a run with no hosted key past `preflight()` at all. The shelf holds the artefact: `hf:openjev/openjev` (shelf row
  `r-20260922-exsource-jev-hf-001`, grade A, lastModified 2026-09-21) ships bf16 weights
  plus `helper/shim.py` and `serve/SERVE.md` implementing a TypeSafe-shaped
  `POST /v1/systemone` (choice / noul / score), consuming `state.elements`, compacting and
  deduplicating identical DOM rows, and running questions with `SHIM_POOL=16`. Its card
  measures **84.0% on 10k text questions against hosted jev's 85.4%**, web next-action
  **87.4%** on unseen sites, and MiniWoB 39 tying hosted jev; FP8 and MLX builds are
  published beside it. The switch is the endpoint, not the provider enum: `JEV_PROVIDER`
  stays `typesafe` and `TYPESAFE_BASE_URL` is pointed at the local shim, the endpoint
  variable `jev config` reports as the active base URL in Phase 1's preflight output. No
  documentation file is cited for the endpoint **name**: the executor reads it off
  `jev config`, which is the one source that cannot be stale. The **procedure** is named
  here rather than left to that repo, because an alternative an executor has to go and
  design is not an alternative:
    1. `git lfs install` once, then
       `git clone https://huggingface.co/openjev/openjev ~/.local/src/openjev`. That url
       and no other: it is the row's own `source-urls[0]`, and the row records the
       exsource run cloning exactly this artefact
       (`path: ~/exsource-smoke/r-20260922-exsource-jev/…/raw/clones/openjev__openjev`).
       An earlier draft of this step wrote `git clone
       https://github.com/SargeDev/jev-shim` — a url **no shelf row names**; `SargeDev` is
       the org of rows `-hf-004`'s `hf:SargeDev/jev-gate-student-b`, and the two were
       conflated. G1 permits a repo clone, and an LFS fetch is part of cloning this repo:
       without `git lfs install` the bf16 weights arrive as pointer files and the shim
       starts on nothing.
    2. Serve it, with the two commands `serve/SERVE.md` gives. That file was **read
       2026-09-24 in the clone the shelf row already records** — the row's `path` points
       at a clone of this artefact that exists on this machine, so no fetch was needed and
       an earlier draft was wrong to say a direct GET was the only route to it. Its own
       words: "Three steps: download the weights, serve them with vLLM, run the helper in
       front of it. Every number in the model card was measured with exactly the flags and
       settings below. Change one and the numbers no longer apply." Its download step is
       `hf download openjev/openjev --local-dir openjev`, which this plan does **not**
       run — that is the Hugging Face CLI and G1 bars it; step 1's `git clone`, with
       `git lfs install` run first, is the permitted route to the same bytes. The shelf's
       own clone does **not** hold them: its twelve `model-0000N-of-00012.safetensors`
       are 135-byte LFS pointer files (`version https://git-lfs.github.com/spec/v1`,
       measured in that clone 2026-09-24) and the row's `smoke.log` reads
       `ran: head -n 40 README.md`, so that smoke read the card and never a weight byte.
       An earlier draft of this line claimed the smoke got the bytes; it did not, which is
       exactly why step 1's `git lfs install` is not optional. The other two commands,
       with the five deviations named under them:
       ```bash
       mkdir -p ~/.local/state/exsource
       M=~/.local/src/openjev
       port_free() {   # port: refuses to launch onto a port something already holds
         if python3 -c "import socket,sys; s=socket.socket(); sys.exit(0 if s.connect_ex(('127.0.0.1',$1)) else 1)"; then return 0; fi
         echo "LOCAL-JEV-PORTBUSY port=$1"; return 1
       }
       wait_port() {   # port pid deadline-seconds. Liveness is tested BEFORE the connect,
         n=0           # and every condition sits inside an `if`, which `set -e` exempts
         while :; do
           if ! kill -0 "$2" 2>/dev/null; then echo "LOCAL-JEV-DEAD port=$1"; return 1; fi
           if python3 -c "import socket,sys; s=socket.socket(); sys.exit(s.connect_ex(('127.0.0.1',$1)))"; then return 0; fi
           if [ "$n" -ge "$3" ]; then echo "LOCAL-JEV-TIMEOUT port=$1"; return 1; fi
           n=$((n+5)); sleep 5
         done
       }
       unset SHIM_TOKEN
       port_free 8000 || exit 1
       port_free 3000 || exit 1
       vllm serve $M --host 127.0.0.1 --served-model-name qwen --port 8000 \
         --enable-prefix-caching --max-model-len 16384 --gpu-memory-utilization 0.90 \
         --limit-mm-per-prompt '{"image":1}' --trust-remote-code --max-num-seqs 256 \
         --max-logprobs 64 --gdn-prefill-backend triton --quantization fp8 \
         > ~/.local/state/exsource/vllm.log 2>&1 &
       wait_port 8000 $! 900 || exit 1
       VLLM=http://localhost:8000/v1 TOKENIZER=$M READOUT_T=0.85 \
         READOUT_NOUL_T=1.829074 READOUT_NOUL_BIAS=0 READOUT_TARGETED=1 \
         READOUT_INSTR_STYLE=pyrepr SHIM_STAGGER=1 \
         python3 $M/helper/shim.py --host 127.0.0.1 --port 3000 \
         > ~/.local/state/exsource/shim.log 2>&1 &
       wait_port 3000 $! 300 || exit 1
       ```
       Five deviations from SERVE.md's two commands, and no others. (1) `<model dir>`,
       which appears twice — `vllm serve <model dir>` and `TOKENIZER=<model dir>` — and
       the relative `helper/shim.py` are resolved to step 1's clone through `M=`.
       (2) `python` becomes `python3`: SERVE.md's line 51 is `python helper/shim.py`, and
       on macOS and current Linux installs `python` is frequently absent while `python3`
       is the name that exists. (3) `mkdir -p` is added so the two redirections have a
       directory. (4) Each server is put in the background with `&` and its output
       redirected to a log there. (5) Each is waited for by `wait_port`, and both
       ports are proven free before either server starts. Every flag, every environment
       assignment and their order are SERVE.md's, unchanged, with one subtraction named
       two paragraphs below: `unset SHIM_TOKEN`.
       `port_free` is not decoration. Without it `wait_port` accepts a port something else
       already holds — the connect succeeds on the first pass, and a launch that died a
       second later is reported ready against a stale server, which is exactly what a shim
       left running by an earlier attempt produces. With both ports proven free first, and
       liveness tested **before** each connect rather than after it, an open port can only
       be this launch's.
       Both servers are **foreground**: `vllm serve` blocks, and so does the helper
       (`shim.py:354`, `ThreadingHTTPServer((a.host, a.port), H).serve_forever()`). Run as
       SERVE.md prints them, the shell never reaches the second command — vLLM's own
       endpoint on 8000 does come up, and what never comes into existence is the helper on
       3000, which is the endpoint step 3 exports and the only one this plan calls. The
       wait is a socket connect and not an HTTP GET, because G1 bars `curl` and a direct
       GET outright and this plan does not reopen that door for its own loopback. It is
       bounded because an unbounded `until` turns a failed launch into a hang instead of a
       verdict: on a dead process or a passed deadline `wait_port` prints
       `LOCAL-JEV-DEAD` or `LOCAL-JEV-TIMEOUT` and returns non-zero, which is the visible
       condition the abandonment sentence at the end of this alternative reads. 900 s for
       vLLM covers loading twelve bf16 shards and quantizing them online; 300 s for the
       helper, which loads a tokenizer and nothing else.
       `SHIM_POOL` is deliberately absent from that line, and adding it would change
       nothing either way: `shim.py:283` reads `int(os.environ.get("SHIM_POOL", "16"))`,
       and SERVE.md's knob table lists it among "Leave the rest at their defaults; none
       was set for the measured numbers: `READOUT_PERMS` (1), `SHIM_POOL` (16 questions in
       flight)…". So the shelf row's 「SHIM_POOL=16」 describes the measured configuration
       rather than naming a variable to set — 16 is the file's own default, and the line
       above reproduces the measured setup by leaving the variable alone. The helper answers on `http://localhost:3000/v1/systemone`
       (SERVE.md's own example call).
       SERVE.md pins its versions (vllm 0.29.0, torch
       2.13.0, transformers 5.17.0, peft 0.21.0, openai 3.16.2, httpx 0.28.1) and states
       the measurement was "on one H100 with online FP8 quantization" — so the block above
       is reachable on a host with such a GPU and not on the owner's Mac. **On Apple
       silicon the route is a different file in the same clone**, and it is written out
       here because "clone the MLX build instead" is the kind of half-alternative this
       plan's own rule rejects. `helper/shim_mlx.py` (in the clone, read 2026-09-24) is
       "the frozen helper (shim.py, sha 81a22f1b…) served over an MLX model on this Mac
       instead of vLLM", and its own Run line, with `<mlx dir>` resolved to step 1's
       sibling clone and `--helper` pointed at the clone's own `helper/shim.py` rather
       than the release path the file prints:
       ```bash
       git lfs install
       git clone https://huggingface.co/openjev/openjev-MLX ~/.local/src/openjev-MLX
       M=~/.local/src/openjev-MLX
       TOKENIZER=$M SHIM_MODEL=$M READOUT_T=0.85 READOUT_NOUL_T=1.829074 \
         READOUT_NOUL_BIAS=0 READOUT_TARGETED=1 READOUT_INSTR_STYLE=pyrepr \
         SHIM_STAGGER=1 python3 ~/.local/src/openjev/helper/shim_mlx.py \
         --helper ~/.local/src/openjev/helper/shim.py --model $M --selfcheck
       ```
       `SHIM_TOKEN` is absent on purpose: SERVE.md's knob table says of it "It is unset in
       the loopback setup above", and its own section heading calls exposing the helper to
       other machines a "separate, optional step". `--selfcheck` "renders + scores one
       fixed question; prints letter logprobs" and exits — that is this arm's own evidence
       that the stack answers, run once before step 3. It does **not** stand in for step
       4's `preflight()` check, which is about `PATH` and the key and is unchanged on a
       Mac. What it does replace is step 4's `jev config` reading, for the reason two
       paragraphs below: this arm never points `TYPESAFE_BASE_URL` at the shim, so `jev
       config` has nothing to say about it. An earlier draft said the selfcheck replaced
       step 4's `[]`, which left a Mac executor holding two contradictory validations of
       one step. Serving is a **second** command and not that one
       with a flag swapped: without `--selfcheck` the file falls through to
       `shim.ThreadingHTTPServer((a.host, a.port), shim.H).serve_forever()`
       (`shim_mlx.py:51`), a foreground server, so it needs the same backgrounding and the
       same bounded wait as the vLLM route. `--host` and `--port` already default to
       `127.0.0.1` and `3000` in that file (`shim_mlx.py:11-12`) and are written out
       anyway, because step 3 exports that exact host and port. `wait_port` is repeated
       here rather than referred to: an executor on this arm never runs the vLLM block,
       and this route has one server and no port 8000.
       ```bash
       port_free() {   # port: refuses to launch onto a port something already holds
         if python3 -c "import socket,sys; s=socket.socket(); sys.exit(0 if s.connect_ex(('127.0.0.1',$1)) else 1)"; then return 0; fi
         echo "LOCAL-JEV-PORTBUSY port=$1"; return 1
       }
       wait_port() {   # port pid deadline-seconds. Liveness is tested BEFORE the connect,
         n=0           # and every condition sits inside an `if`, which `set -e` exempts
         while :; do
           if ! kill -0 "$2" 2>/dev/null; then echo "LOCAL-JEV-DEAD port=$1"; return 1; fi
           if python3 -c "import socket,sys; s=socket.socket(); sys.exit(s.connect_ex(('127.0.0.1',$1)))"; then return 0; fi
           if [ "$n" -ge "$3" ]; then echo "LOCAL-JEV-TIMEOUT port=$1"; return 1; fi
           n=$((n+5)); sleep 5
         done
       }
       mkdir -p ~/.local/state/exsource
       unset SHIM_TOKEN
       port_free 3000 || exit 1
       TOKENIZER=$M SHIM_MODEL=$M READOUT_T=0.85 READOUT_NOUL_T=1.829074 \
         READOUT_NOUL_BIAS=0 READOUT_TARGETED=1 READOUT_INSTR_STYLE=pyrepr \
         SHIM_STAGGER=1 python3 ~/.local/src/openjev/helper/shim_mlx.py \
         --helper ~/.local/src/openjev/helper/shim.py --model $M \
         --host 127.0.0.1 --port 3000 \
         > ~/.local/state/exsource/shim-mlx.log 2>&1 &
       wait_port 3000 $! 600 || exit 1
       ```
       600 s because `mlx_lm.load` reads the whole build before the port opens, and the
       build is the 27 GB one.
       **This arm does not do step 3 as written.** Step 3 exports `TYPESAFE_BASE_URL`,
       which `worker_env` hands to every worker, browsing and merge alike — and this shim
       cannot take a screenshot, so that export would break Phase 4 to serve Phase 6.
       Instead export `EXSOURCE_JEV_MERGE_BASE_URL=http://127.0.0.1:3000` and leave
       `TYPESAFE_BASE_URL` alone: Phase 6's stage 3 is the one call site that reads it
       (through `jevenv.merge_base_url()`, Phase 1), so the merge calls go to the shim and
       the browsing workers stay on the hosted endpoint. Step 4 changes with it: `jev
       config` still reports the hosted base url on this arm and is **not** evidence of
       anything here, so this arm's two checks are `preflight()` printing `[]`, unchanged,
       and the `--selfcheck` above.
       **Which of the three triggers this arm serves: the two rate ones, and not the
       keyless one.** Browsing stays hosted here, and hosted browsing needs the hosted
       key, so a Mac whose owner has no key at all cannot finish a run by this route
       however cleanly the shim starts — the placeholder would pass `preflight()` and then
       take `401` on every browsing call. On that machine the gate at the end of this
       alternative is what applies, and it applies **before** any launch attempt rather
       than after one: report that `uname -m` is `arm64` and that no key exists, and wait.
       Which build: README.md's Formats table
       gives `openjev/openjev-MLX` at "about 27 GB" and `openjev-MLX-4bit` at "about 15
       GB, for Macs where 27 GB does not fit".
       **What this local route on a Mac cannot do, and it decides where it may be used**:
       both MLX builds are "text only … No screenshot input in this build" (README.md's
       same table), and `shim_mlx.py` asserts it — "MLX stand-in: text-only prompts with
       logprob_token_ids". Phase 6's `jev match` calls are text and are served by it.
       Phase 4's browsing is not: the vLLM recipe above carries
       `--limit-mm-per-prompt '{"image":1}'` because jev-browser sends the page
       screenshot. So on Apple silicon this alternative covers the merge side only; what
       answers a browsing-side ceiling is the entry after this alternative ends, and it is
       not a local model. Visible condition: `uname -m` prints `arm64`.
    3. `export TYPESAFE_BASE_URL=http://127.0.0.1:3000` in the calling shell, leaving
       `JEV_PROVIDER=typesafe`. That host and port are step 2's `--host 127.0.0.1 --port
       3000`, not a placeholder to resolve: SERVE.md adds that "without `--host` / `--port`
       it binds `127.0.0.1:8765`", so an executor who drops the flags exports
       `http://127.0.0.1:8765` instead and nothing else changes.
       `jevenv.worker_env()` already passes both variables through.
       **When the owner has no hosted key at all** — the first of the three triggers above
       — this step has a second line, and without it the whole alternative is unreachable:
       `preflight()` blocks every environment where no `KEY_NAMES` name is set (Phase 1),
       and jev-browser throws before it opens a socket (`provider.js:18`) whichever
       endpoint it was pointed at, so a keyless machine would be stopped on its way to a
       shim that wants no key. Export a non-secret placeholder beside the base url:
       `export TYPESAFE_API_KEY=local-shim-placeholder`. The shim ignores it — `shim.py:20`
       reads `SHIM_TOKEN = os.environ.get("SHIM_TOKEN", "")`, its own comment naming it
       "what the TypeSafe SDK sends as TYPESAFE_API_KEY", and both route guards are
       `if SHIM_TOKEN and …` (`shim.py:288`, `shim.py:330`), which SERVE.md states as
       "**When it is empty or unset there is no check at all.**" Step 2 does not merely
       omit `SHIM_TOKEN` from its command: omission leaves a value exported in the owner's
       shell inherited and in force, the helper would then check every request, and the
       placeholder would come back `401` from the loopback shim itself. Step 2 runs
       `unset SHIM_TOKEN` before either server starts — the one subtraction from SERVE.md's
       commands — so the placeholder is never compared against anything. It is a
       literal written into this plan and is **not** a key: nothing here invents, stores or
       prints a real one, and G3's fence is unweakened because the fence tests that every
       `KEY_NAMES` name carries the same non-empty value, which this satisfies honestly.
       The door it does not open: the placeholder is valid only while `TYPESAFE_BASE_URL`
       points at the loopback shim — sent to the hosted endpoint it comes back `401`, and
       that 401 says the base url was lost, not that a key was wrong. When the owner
       **does** have a key and reached this alternative on a rate ceiling instead, leave
       the key as it is: the same two lines make the shim ignore that value too.
    4. Two checks, both already defined: `python3 -c "import jevenv;
       print(jevenv.preflight())"` must print `[]`, and `jev config` must report that base
       url as the active endpoint. The base url is read off `jev config` and
       **not** off preflight's first-run line, which by Phase 1's contract prints which
       key name and which key source were used and says nothing about an endpoint. No new
       check is added: the first is the command Phase 1's Validation already runs, the
       second is the `jev config` reading named three sentences above.
  If step 2's launch fails — `LOCAL-JEV-PORTBUSY`, `LOCAL-JEV-DEAD` or
  `LOCAL-JEV-TIMEOUT` — or step 4 does not print `[]`, what happens next depends on which
  of the three triggers brought the executor here, and the two answers are not the same.
  **Entered on a rate ceiling or a 429**: the alternative is abandoned and the hosted
  endpoint stands, because a shim that will not start has not removed a rate ceiling.
  Nothing else in this plan changes, because every call here is a typed jev call.
  **Entered because the owner has no hosted key at all**: there is nothing to fall back to,
  and "the hosted endpoint stands" would be an instruction the executor cannot follow.
  That is a gate and it is written as one: report the failing token and the last 40 lines
  of whichever of the three logs this arm wrote — `~/.local/state/exsource/vllm.log` and
  `~/.local/state/exsource/shim.log` on the vLLM route, `~/.local/state/exsource/shim-mlx.log`
  on the MLX one, which writes no vLLM log at all — and wait. It is the single
  place in this plan where a failed alternative has no second alternative, because the
  thing that is missing is the owner's to supply.
