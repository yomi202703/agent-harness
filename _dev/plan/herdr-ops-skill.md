# herdr-ops skill 実装計画

> **Executed and superseded ── do not implement this plan.** It was carried out on
> 2026-09-09 and the package it built is live at `skills/herdr-ops/`, but parts of it
> have since been removed and this document still describes them. `budget.py`, its
> tests, its `--max-panes 6` / `--max-wall-s 900` defaults and the `budget` stage of the
> recipe are gone (d-ah-20260915-001): the skill is five CLI scripts, not six, and the
> recipe is `pin_check → spawn → deliver → wait_report → cleanup`. `wait_report.py`'s
> default deadline is gone too (d-ah-20260915-003), and the settled-check exemption that
> removal exposed was rewritten into a longer hold (d-ah-20260915-004), then that hold and
> `--allow-subagents` went too: fan-out is now a worker briefed as the orchestra, spawning its
> children into tabs of their own (d-ah-20260915-011), which is what line 19 below asked for. Read
> `skills/herdr-ops/SKILL.md` and `reference/recipes.md` for what the skill does now;
> this file is kept for what was planned and measured, not as a description of the tree.


**目的**: herdr 上で CLI agent を起動・投入・完了待ち・後片付けする house の運用知識を、global md ではなく skill package `skills/herdr-ops/`(SKILL.md + reference + scripts + tests)として持ち、機械で強制できる部分は scripts が強制し、global md からは herdr の言及を無くす。
**方式**: round 3 の計測報告 `_dev/plan/herdr-api-skill/REPORT-0.9.0.md`(herdr 0.9.0 / protocol 22)を唯一の一次資料として、REPORT.md §E / REPORT-0.8.2.md §10 / REPORT-0.9.0.md §12 で契約が固まった 7 script を fake-herdr の unit test 付きで書き、SKILL.md と reference を書き、registry 登録と install を通し、実 herdr で n=3 の smoke を通してから、global CLAUDE.md から herdr の記述を消す。
**入力 frame**(grill slot table `~/.local/state/agent-harness/grill/agent-harness-3f162f04de-w8T-p1/state.json`、2026-09-09、18 問すべて disposition 済、逐語):
- outcome ── herdr api の運用知識が global md ではなく skill として存在し、herdr api で起動した grok cli agent がそれを読んで動ける。例: `skills/herdr-ops/SKILL.md` が install され、`~/.claude/skills/herdr-ops` から読める
- constraint ── herdr api で起動する agent(オーケストラも worker も)は新規タブ、タブ分割ではない。skill は herdr の pane の中でだけ動く。委譲は grok cli agent が既定。herdr 0.9.0 で計測した値だけを書き、推測の数値は書かない
- out_of_scope ── herdr 本体の改修。herdr の integration install(owner 未指名)。herdr manual 全文の 0.9.0 再導出。commit と push(owner の言葉があるまで)。global md に herdr の記述を残すこと
- done_criteria ── 実 herdr で herdr-ops の script だけを使い、grok worker の起動→投入→report 受領→後片付けが 3 回連続で通る。例: 3 回とも report file が着地し、作ったタブが全部閉じられて残らない。加えて global md に herdr の言及が 0 件、skillctl validate herdr-ops が空、skill の tests が緑

owner の逐語(`slots.py said`): 「herdr apiについてだがこれskillにするべきだと考えている。global mdではなく。」「基本新規タブの方が良いかな？」→「OK.」「OK.globalにはherdrへの言及なしでOK」。plan 中の固有名で owner が口にしていないものは、この table で OK を得た `herdr-ops` とその repo 慣例上の path だけ。

## Global Constraints

- 一次資料は `_dev/plan/herdr-api-skill/REPORT-0.9.0.md`(以下 R3)。数値・error code・状態名はそこから逐語で写す。R3 に無い数値を plan に書かない。REPORT.md(0.7.5)/REPORT-0.8.2.md は契約の出自としてのみ参照する。
- script の引数既定値(timeout、poll 間隔、retry 回数と間隔、hold)は設計値であり計測値ではない。出自は `_dev/plan/herdr-api-skill/research/workers/skill-shape.md` §2(0.7.5 時点の原案)で、R3 §12 が「unchanged」と判定した契約に属する。SKILL.md と reference にはこれらを数値として書かず、script 内定数に留める。計測値として書いてよい数値は R3 の表にある値だけ。
- pin は `herdr 0.9.0` / `protocol 22` / `endpoint_protocol_generation 1`。`herdr status --json` の `client.version`, `client.protocol`, `client.endpoint_protocol_generation`, `server.version`, `server.protocol`, `server.compatible`, `server.endpoint_compatible`, `server.restart_needed` と、socket `ping` の `result.version`, `result.protocol`, `result.capabilities.endpoint_protocol_generation` を照合する(R3 evidence `research/probes-0.9.0/cli/herdr-status.json`, `socket/ping.json`)。
- global md(`harness/global/CLAUDE.md`、`~/.claude/CLAUDE.md` はその symlink)には herdr の言及を一切残さない(`grep -ci herdr` が 0)。herdr manual への pointer は skill の SKILL.md が持つ。
- 新規タブで起動する(`tab create --no-focus` → `agent start`)。`pane split` は script に口を持たせない。
- skill の directory 名・registry key・frontmatter name はすべて `herdr-ops`。`herdr` という名は使わない(R3 冒頭 5 行目「Do **not** occupy the directory name `herdr` (`npx skills add herdrdev/herdr` overwrites a same-named directory)」、R3 §12「House skill named `herdr` cannot hold the name against `npx skills add herdrdev/herdr`」)。
- 実行禁止(script にも SKILL.md にも書き、grok worker には `--deny` で渡す): `herdr server stop`, `herdr update`, `herdr server reload-config`, `herdr server update-agent-manifests`, socket `command.invoke`, 引数なしの herdr leaf(`server stop`, `workspace create`, `tab create`, `pane zoom`, `update` など、R3 §1「Zero-arg executing leaves」)、`herdr machine add/remove`、`herdr integration install/uninstall`、`herdr workspace create/close`。contract の確認は `--help` と `herdr api schema --output <path>` のみ。
- 自分が作っていない pane / tab / workspace を閉じない。`$HERDR_PANE_ID` と `$HERDR_TAB_ID` は絶対に閉じない。`cleanup.py` は run ledger に無い id を拒否する。
- 完了信号は brief で名指しした絶対 path の report file(同 directory の tmp から `os.replace`)。`agent wait` の戻り、`agent prompt --wait` の戻り、`agent read` の内容は完了ではない(R3 §3, §4, §6)。
- settle を待つなら必ず `--until idle --until done --until blocked` を同時に渡す。`--until idle` 単独は unfocused な完了 pane で hang する(R3 §3.3)。
- grok worker の dispatch は `-m grok-4.6 --effort high`、深さ 0 は `--disallowed-tools Agent`(`--no-subagents` は無効: R3 §11b)。`--permission-mode` は渡さない(R3 §12: deny set ごとに再計測するまで)。`--tools` allow-list は使わない(global CLAUDE.md「Containment is `--deny`, not `--tools`」)。worker の argv は R3 §2 の 3/3 spawn が実際に走らせた形(`_dev/plan/herdr-api-skill/research/probes-0.9.0/live/spawn-retry.json` の `argv`、`--always-approve` と 12 個の `--deny` を含む)を基準にし、house の deny 4 個を足す(Phase 1 `flags.py`)。
- `~/.grok` を glob しない。tool の config/state は名指しの file だけ読む。
- model-facing 文書(SKILL.md, reference/, NOTICE 類, decisions unit, commit message)は英語。plan と owner 向け報告は日本語。
- package は flat: root に `SKILL.md` 1 つ、`vendor/` は置かない(下記「採らなかった案」)。registry `targets = ["claude", "codex"]`(grok は `~/.agents/skills` を読む: `research/updates-2026-09-09/SUMMARY.md`。`~/.agents/skills` はこの machine に 2026-09-09 `ls -ld` で存在を確認済)。
- install は必ず `python3 scripts/harnessctl.py --machine mac-main install` で行い、直後に `audit` を通す(repo CLAUDE.md)。
- `tests/`(root)は `python3 -m unittest discover -s tests`、skill 内 test は `python3 -m unittest discover -s skills/herdr-ops/scripts/tests -t skills/herdr-ops/scripts`。両方とも各 phase の終わりに緑であること(Phase 1〜4 の Validation がそれぞれ両 suite を実行する。Phase 1 は root suite を触らないので skill suite のみ)。
- commit / push はしない。working tree には他 session の未 commit 変更(registry.toml, docs/STATUS.md, 削除済 skill dir など)があるので、`git add -A` や `git stash` も行わない。触った path だけを最終報告で列挙する。
- macOS に `timeout` は無い。script 内の外部 command は `subprocess.run(..., timeout=...)` で切る。shell 例では `perl -e 'alarm shift; exec @ARGV' <sec> <cmd>` を使う。
- herdr CLI の stdout を `head` に流さない(exit code が失われる: skill-shape.md §2)。JSON は stdout を丸ごと読み、`agent start` / `agent prompt` は stderr も読む(`agent_pane_busy` が stderr のみに出た計測あり)。

## 採らなかった案

- **global CLAUDE.md に Herdr 節を書き足して済ませる** ── owner が「global mdではなく」と言った。さらに現行 3 行目「Never wait on `done`」は 0.8.2 以降の計測(`done` は persist する)と矛盾しており、CLAUDE.md は毎 session 読まれる場所なので誤りの放置コストが最大になる。
- **global CLAUDE.md の Herdr 節を skill への誘導 4 行に縮めて残す**(本 plan の前版)── owner「globalにはherdrへの言及なしでOK」。誘導は skill の frontmatter description が担い、manual への pointer は SKILL.md が持つので、global md に残す行は無い。
- **`spawn.py` に `--from-pane` の分割 spawn を残す** ── owner が新規タブ既定に OK。分割は同居 tab の `tab close` で orchestrator を道連れにし、socket `pane.split` は field 名誤りで focus 中の別 workspace に落ちる(manual §4.12)。人間が並べて見たい時は手で `herdr pane split` を打つ。
- **skill 名 `herdr`** ── `npx skills add herdrdev/herdr` が `-y` / 非対話で同名 dir を `rm -rf` する(SUMMARY.md, vercel-labs/skills #1802 open)。house の skill が上書きで消える名前は名前ではない。
- **上流の bundled skill を `vendor/herdr-skill-0.9.0/SKILL.md` として同梱する** ── R3 §9 が「Do not vendor `SKILL.md`」と結論している。上流 skill は house の契約と R3 §9 の表の 7 行で矛盾し(`done` の seen-bit は skill 側が正しく、`--wait` で完了、file は fallback、alt-screen 非復旧、prompt 前の idle 待ち、group を引数なしで実行して discovery、「意図があれば」`server stop` の 6 行は house 側が正しい)、同梱すると Claude runtime が読める位置に矛盾文が置かれる。加えて `vendor/` を持つ package は `targets = ["claude"]` に縛られ(repo CLAUDE.md)、delegation default の grok が読む `~/.agents/skills` に届かなくなる。差分検出は `herdr --skill | shasum -a 256` を reference に pin して済む(sha256 `25a68bc36d9309048db89e7d168f2e04d1689d734c5d72cc3688bf4ff9db1e9f` は `_dev/plan/herdr-api-skill/research/workers-0.9.0/skill-vs-report.md` 3 行目。R3 §9 は 12600 bytes と `skill-v0.9.0.md` との byte-identical を記す)。
- **`wait_settled.py` を出荷する** ── R3 §12「Do not ship `wait_settled.py`」。settle 待ちは完了ではなく、script にすると完了と誤読される。
- **`agent read --lines 400` で 400 行読んでから report を要求する二段構え** ── R3 §12「Do not ship "read 400 lines then maybe ask for a file"」。alt-screen paging は検分用で、file が先に着く(R3 §3.1: file は `working` 中 t=33.58 s に着地)。
- **`agent prompt --wait` を完了信号にする** ── R3 §6: 5 秒 task で `--wait` は 25.41 s 後に `done` で戻ったが、file はその 2.6 s 前に `working` 中に存在した。gate が付いても完了ではない。
- **socket `agent.start` で spawn する** ── 0.7.5 の計測(`_dev/plan/herdr-api-skill/REPORT.md` 42 行目)では `launch_pending: true` で即戻りし、直後の prompt は `agent_not_ready` だった。0.9.0 では再計測していない(R3 Gaps「Socket `agent.start` `launch_pending` vs CLI wait: not re-probed; stay on CLI」)。CLI start は R3 §2 で 3/3 が ~4 s の内部待ちの後 `interactive_ready: true` で戻った。
- **spawn retry を外す** ── 0.9.0 で 3/3 即時成功だが n=3 は race を否定しない(R3 §2)。0.7.5 は 0/3、0.8.2 は 2/3。
- **`--permission-mode dontAsk` を default に入れる** ── R3 §11c は echo で cancel しないことを示しただけで、deny set 付き task の cancel は deny 由来だった。default に入れる根拠が無い。
- **grok の integration を install して resume を測る** ── owner 未指名の `~/.grok/hooks/` への書込。TODO に切る。
- **`wait_report.py` に subagent worker 用の `hold_too_short`(60 s 下限)を置く**(本 plan の前版)── 60000 は計測値ではない。manual §4.1 の 2026-09-01 計測(n=1、0.7.5)は `done` +94 s、`idle` +115 s、復帰 ~6 min なので、60 s の hold でも file の前に `protocol_violation` になる。`subagents: true` の worker では `idle`/`done` を無視し、file と `blocked`/`died`/`timeout` だけを見る。
- **binary が 0.9.0 でなければ pin と smoke の n を書き換えて進む**(前版 Phase 0)── constraint「herdr 0.9.0 で計測した値だけを書き」を executor が書き換えることになる。frame の穴として owner に返す。
- **grok-manual §4.6 と 33 行目の 1.0.5 撤回をこの plan で書き直す**(前版 Phase 4)── frame の 4 slot のどれも grok manual を挙げていない。R3 §11 の計測は残るので TODO に切る。

## 一次資料の所在(executor が開く file)

- `_dev/plan/herdr-api-skill/REPORT-0.9.0.md` ── 全 phase の根拠。§12 の表「Scripts whose contract changes」が script 契約の最終形。
- `_dev/plan/herdr-api-skill/research/workers/skill-shape.md` §2 ── script の引数・exit・error code の原案(0.7.5 時点)。0.9.0 差分は R3 §12 で上書き。
- `_dev/plan/herdr-api-skill/research/probes-0.9.0/` ── `cli/herdr-status.json`, `socket/ping.json`; `orch3-wait-working.json`(`cli:agent:wait` の戻り: `result.agent.{agent, agent_status, interactive_ready, pane_id, tab_id, workspace_id, name, focused}`、`result.type == "agent_info"`); `live/spawn-retry.json`(`agent start` の戻り `result.agent` / `result.argv`、および `pane process-info --pane` の JSON); `live/flags2-tab.json`(`tab create` の戻り `result.root_pane.pane_id`, `result.tab.tab_id`); `live/wait-on-close.json`(`tab close` の戻り `{"result":{"type":"ok"}}`、close 後の wait は exit 1 `agent_not_running`); `live/agent-get-p1-20260909.json` / `live/agent-get-missing-20260909.json`(`agent get` の戻り `result.agent.agent_status`、無い name は exit 1 `agent_not_found`); `live/tab-list-w8T-20260909.json`(`tab list --workspace` の戻り `result.tabs[].tab_id`); `live/process-info-p1-20260909.json`(`result.process_info.foreground_processes[].{argv,argv0,cmdline,cwd,name,pid}`)。`*-20260909.json` の 4 file はこの session の pane `w8T:p1` で 2026-09-09 に取得。
- `_dev/plan/herdr-api-skill/research/herdr-schema-0.9.0.json` ── protocol 22 の schema(request method は `schemas.request.oneOf[].properties.method.const`)。
- `_dev/plan/herdr-api-skill/research/updates-2026-09-09/SUMMARY.md` ── 名前衝突、discovery path、grok 1.0.24 / Claude 2.1.266 / codex 0.153.4 の差分。
- `skills/grill/scripts/tests/`, `skills/seats/scripts/tests/` ── skill 内 test の置き方の先例。
- `docs/decisions/units/d-ah-20260902-001.md` ── decisions unit の書式(id / question / choice / rejected / unknown-then / retrigger / confirmation / provenance)。

---

### Phase 0: 基線の確認(完了済み。executor は検証だけ行う)

**対象**: 読むのみ。`_dev/plan/herdr-api-skill/REPORT-0.9.0.md`
**Interfaces**:
  - Consumes: なし
  - Produces: pin 定数 `0.9.0` / `22` / generation `1`、error code 語彙、timing 定数(spawn ~4 s, deliver `wait --until working` ~0.22 s, `agent_blocked` 7.7 ms, `tab close` 0.46 s)。Phase 1 の script と Phase 2 の reference が写す。hold / timeout / poll / retry 間隔は設計値なので Phase 0 の Produces には含めず、script の引数既定値にだけ置く(Global Constraints)。
**Acceptance**: R3 が存在し、pin 行と §12 を含む。
**Validation**:
```bash
R=_dev/plan/herdr-api-skill/REPORT-0.9.0.md
grep -q '^Pinned: \*\*herdr 0.9.0\*\* / \*\*protocol 22\*\*' "$R" && grep -q '^## 12. What changes in the skill design' "$R" && grep -q 'endpoint_protocol_generation: 1' "$R" && echo P0-OK
```
期待: `P0-OK` が 1 行出る。
**Escalation**: `herdr status --json` の `client.version` が `0.9.0` でない時(frame の constraint「herdr 0.9.0 で計測した値だけ」が binary と食い違う = plan の穴)。実測 version と R3 の pin を並べて owner に返し、先へ進まない。pin の書き換えや smoke の n の変更は frame の変更なので executor は行わない。
**うまくいかない時**: R3 が無い、または pin 行が別 version なら、まず `herdr status --json` の `client.version` を読む。0.9.0 なら R3 は `_dev/plan/herdr-api-skill/` 直下に必ずある(`find ~/harness/agent-harness/_dev -name REPORT-0.9.0.md`)ので、その path で Validation をやり直す。0.9.0 でなければ上の Escalation。

---

### Phase 1: scripts と tests

**対象**:
- create: `skills/herdr-ops/scripts/_common.py`, `pin_check.py`, `spawn.py`, `deliver.py`, `wait_report.py`, `cleanup.py`, `flags.py`, `budget.py`
- create: `skills/herdr-ops/scripts/tests/__init__.py`(空), `fake_herdr.py`, `test_pin_check.py`, `test_spawn.py`, `test_flags.py`, `test_deliver.py`, `test_wait_report.py`, `test_cleanup.py`, `test_budget.py`
- modify: なし
- test: 上記 tests/

**Interfaces**:
  - Consumes: Phase 0 の定数。環境変数 `HERDR_ENV`, `HERDR_PANE_ID`, `HERDR_TAB_ID`, `HERDR_WORKSPACE_ID`, `HERDR_SOCKET_PATH`, `HERDR_BIN_PATH`(0.9.0 で追加、R3 §10)。
  - Produces: 6 本の CLI script(`pin_check`, `spawn`, `deliver`, `wait_report`, `cleanup`, `budget`)と library 1 本(`flags.py`、CLI ではなく `spawn.py` が import する)。CLI script はすべて stdout に JSON 1 個(`{"id":"herdr-ops:<verb>","result":{...}}` または `{"id":"herdr-ops:<verb>","error":{"code":"<code>","message":"<text>"}}`)、exit 0 = result、1 = error、2 = usage。`result` の形は下表「result」列。`--help` は argparse が `require_herdr_env()` より先に処理するので `HERDR_ENV` 無しで exit 0。run ledger file(JSON、下記の形)。Phase 2 の SKILL.md / reference と Phase 3 の smoke が前提にする。

共通(`_common.py`):
- `run_herdr(argv, timeout_s)`: `HERDR_BIN_PATH` があればそれ、無ければ `herdr` を `subprocess.run(capture_output=True, text=True, timeout=timeout_s)`。stdout を JSON として parse、失敗したら stderr を parse、どちらも駄目なら `{"error":{"code":"unparseable","message":<stdout+stderr 先頭 500 字>}}` 扱い。`head` への pipe はしない。
- `socket_call(method, params, timeout_s)`: `HERDR_SOCKET_PATH` に AF_UNIX で接続し、`{"id":"herdr-ops:<n>","method":method,"params":params}` + `\n` を送り、1 行読む。`params` は `{}` でも必ず付ける。
- `emit_result(verb, obj)` / `emit_error(verb, code, message)`: JSON 1 行を stdout に書いて exit 0 / 1。
- `require_herdr_env()`: `HERDR_ENV != "1"` なら error `not_in_herdr` exit 1(6 本の CLI script すべてで argparse の parse 直後に呼ぶ。`--help` は parse 中に exit 0 するので guard の前に終わる)。
- ledger: `{"run_id": str, "started_at": ISO8601, "orchestrator_pane": $HERDR_PANE_ID, "orchestrator_tab": $HERDR_TAB_ID, "workspace": $HERDR_WORKSPACE_ID, "created": [{"tab_id": "w8T:tJ", "pane_id": "w8T:pM", "name": str, "kind": str, "subagents": bool, "started": bool, "created_at": ISO8601}]}`。追記は tmp-then-`os.replace`。`spawn.py` は `--created-file` が無ければ `started_at` = 現在時刻、`workspace` = `--workspace` の値、`created: []` で新規作成してから追記する。`created[]` への追記は `tab create` が exit 0 を返した直後に `started: false` で行い、`agent start` が exit 0 を返したら同じ要素を `started: true` に書き換える。`agent start` が `timeout` / `occupied` / error で終わっても tab は存在するので要素は残り、`cleanup.py` がそれを閉じる(ledger に無い tab は誰も閉じられない)。

script 契約(引数の既定値はすべて script 内定数。SKILL.md には書かない):

| script | 引数 | exit 0 の意味 | result の形 | error code |
|---|---|---|---|---|
| `pin_check.py` | `--expect-version 0.9.0 --expect-protocol 22 --expect-generation 1` | `herdr status --json` の client と server が両方 pin に一致し `server.compatible` と `server.endpoint_compatible` が true、`server.restart_needed` が false、かつ socket `ping` の `result.version` / `result.protocol` / `result.capabilities.endpoint_protocol_generation` も一致 | `{"client": {"version", "protocol", "endpoint_protocol_generation"}, "server": {"version", "protocol"}, "ping": {"version", "protocol", "endpoint_protocol_generation"}}` | `pin_mismatch`(値を message に列挙)、`server_down`(`server.running` false)、`socket_error` |
| `spawn.py` | `--kind` 必須、`--name` 必須(`[a-z][a-z0-9_-]{0,31}`)、`--created-file` 必須、`--cwd`(既定 `$PWD`)、`--workspace`(既定 `$HERDR_WORKSPACE_ID`)、`--label`(既定 `--name`)、`--timeout-ms 120000`、`--allow-subagents`、`--` 以降は agent 引数(省略時は `flags.py` の既定)。`--focus`, `--from-pane`, `--split` は定義しない(argparse が unknown として exit 2) | `herdr tab create --workspace <w> --cwd <cwd> --label <label> --no-focus` の `result.root_pane.pane_id`(`live/flags2-tab.json`)に `herdr agent start <name> --kind <kind> --pane <pid> --timeout <ms> -- <args>` が exit 0 を返し(戻りは `result.agent` と `result.argv`: `live/spawn-retry.json`)、ledger に追記済 | `{"tab_id", "pane_id", "name", "kind", "attempts": int(start を試みた回数、1 以上), "start_s": float}` | `agent_pane_busy` を最大 8 回、250 ms 間隔で内部 retry。各 retry 前に `herdr pane process-info --pane <pid>` を読み(positional は `unknown option: <arg>` で exit 2: 2026-09-09 に 2 回計測)、`result.process_info.foreground_processes[]` のどれかの `name` が要求 kind で始まる(`grok-1.0.24-mac`)か `argv0` が `grok` / `claude` / `codex` / 要求 kind に一致したら `occupied`。`cmdline` の部分文字列一致は使わない(PATH に `~/.grok/bin` が乗るだけで偽陽性: R3 §2)。8 回尽きたら `timeout`(ledger の要素は `started: false` のまま残す。tab create 済なら exit 0 以外でも要素は消さない)。`budget.py` の判定を先に呼び `budget_exceeded`(この時は tab create より前なので ledger に要素を足さない) |
| `flags.py` | library(`spawn.py` が import)。`grok_args(allow_subagents: bool) -> list[str]`、`claude_args() -> list[str]` | `grok_args`: `['-m','grok-4.6','--effort','high','--always-approve']` + (`allow_subagents` でなければ `['--disallowed-tools','Agent']`) + `--deny` 16 個 = R3 §2 の 3/3 spawn が走らせた 12 個(`live/spawn-retry.json` の `argv` 逐語: `Bash(herdr server *)`, `Bash(herdr update*)`, `Bash(herdr session stop*)`, `Bash(herdr workspace close*)`, `Bash(herdr workspace create*)`, `Bash(herdr pane zoom*)`, `Bash(herdr pane close*)`, `Bash(herdr tab close*)`, `Bash(herdr integration *)`, `Bash(herdr machine add*)`, `Bash(herdr machine remove*)`, `Bash(herdr machine connect*)`)+ house の 4 個(`Bash(herdr tab create*)`, `Bash(git push *)`, `Bash(git commit *)`, `Bash(rm -rf *)`)。`--permission-mode` と `--tools` は絶対に含めない。`claude_args()` は `[]`(R3 Gaps: Claude の deny 相当は未計測。既定 auto mode を reference に記す) | ── | ── |
| `deliver.py` | `--target` 必須(name か pane_id)、`--text` か `--text-file` のどちらか必須、`--timeout-ms 15000`(skill-shape.md §2.3 の設計既定。R3 §6 の実測 ~0.22 s から導いた値ではない) | `herdr agent prompt <target> <text>`(`--wait` は付けない)が exit 0、続けて `herdr agent wait <target> --until working --timeout <ms>` が exit 0 | `{"prompt_exit": 0, "wait_s": float, "prompts": 1 か 2}` | prompt が exit 1 で `error.code == "agent_blocked"` → `blocked`(何も送られていない、R3 §5)。`agent_not_ready` → `agent_not_ready`。wait が timeout → prompt をもう 1 回だけ再送し、再び timeout なら `agent_prompt_stalled` |
| `wait_report.py` | `--target` 必須、`--report <abs path>` 必須(`os.path.isabs` でなければ exit 2 `report_not_absolute`。正規化はしない)、`--timeout-ms 900000`、`--hold-ms 3000`、`--poll-ms 500`、`--created-file`(任意。R3 §12 は wait_report を「unchanged」としており、この引数は本 plan の追加で、ledger の `subagents` を読むためだけに使う) | `--report` の path が regular file として存在する(`<report>.tmp` や同 dir の他 file は無視) | `{"report": <--report の値を逐語>, "bytes": n, "waited_ms": n}` | poll 毎に file → `herdr agent get <target>` の `result.agent.agent_status`(`live/agent-get-p1-20260909.json`)。`blocked` → `blocked`(`agent explain` の出力を message に含める)。get が exit 1 で stderr の `error.code` が `agent_not_found` → `died`(tab を閉じた後の agent への `agent get` は `agent_not_found` を返す: `live/agent-get-closed-20260909.json`、2026-09-09 に同じ名前で 2 回 + 別名で 1 回計測。未登録名も同じ code: `live/agent-get-missing-20260909.json`。`agent_not_running` は `agent wait` が返した code で、`get` では観測していない: `live/wait-on-close.json`)。get が exit 非 0 でそれ以外の code → `error`(code と stderr を message に載せる。`timeout` とは区別する)。`idle` または `done` が `--hold-ms` 連続して file 無し → `protocol_violation`。ただし `--created-file` の ledger で target が `subagents: true` なら `idle`/`done` を無視して `protocol_violation` を出さない(fan-out worker は subagent 実行中に `done`/`idle` に落ち数分後に `working` へ戻る: manual §4.1 の 2026-09-01 計測、n=1、0.7.5)。`--timeout-ms` 超過 → `timeout`。`~/.grok` と `~/.claude/projects` は読まない(transcript は完了信号ではない) |
| `cleanup.py` | `--created-file` 必須、`--dry-run` | 最初に `herdr tab list --workspace <ledger の workspace>` を読み `result.tabs[].tab_id` 集合を取る(`live/tab-list-w8T-20260909.json`)。ledger `created[]` の各 `tab_id` について: 集合に無い → `already_gone`; `$HERDR_TAB_ID` に一致 → `refused_self`(閉じない); それ以外 → `herdr tab close <tab_id>`(戻り `{"result":{"type":"ok"}}`: `live/wait-on-close.json`)で `closed`。close の後にもう一度 tab list を読み、close を試みた tab_id(`refused_self` と `already_gone` は対象外)のうち残っているものを `leftover` に入れる。exit 0 = close の error 無しかつ `leftover` が空(`refused_self` だけの ledger は exit 0) | `{"closed": [...], "already_gone": [...], "refused_self": [...], "leftover": [...]}` | 引数に id を取らない(ledger に無い id を閉じる口を持たない)。close が error か `leftover` が非空 → `close_failed`(id と code を列挙)。`--dry-run` は tab list だけ読み close を呼ばず、result に同じ 4 list を「予定」として返す |
| `budget.py` | `--created-file` 必須、`--max-panes 6`、`--max-wall-s 900` | `len(created) < max_panes` かつ `now - started_at < max_wall_s`。ledger file が無ければ created=0, elapsed=0 として exit 0 | `{"created": n, "elapsed_s": float, "ledger": "present" か "absent"}` | `budget_exceeded`。worker を kill する機能は持たない(`agent.stop` は無い: R3 §9) |

test の作り(`tests/fake_herdr.py`): 実行可能な python script を tmp dir に `herdr` という名で置き `PATH` の先頭に足す(`HERDR_BIN_PATH` はその path に設定)。挙動は環境変数 `FAKE_HERDR_SCRIPT` が指す JSON(`[{"match": ["agent","start"], "stdout": "...", "stderr": "...", "exit": 0}, ...]`)を先頭から消費し、呼ばれた argv を `FAKE_HERDR_LOG` に追記する。socket は test 内で `socket.AF_UNIX` の一時 server を thread で立て `ping` に R3 の `ping.json` と同形を返す。live の herdr には一切触らない(`HERDR_ENV=1` を test 側で set)。

必須 test(各 1 assert 以上、名前は `test_<script>_<condition>`、合計 35 件):
- common(2): `HERDR_ENV` を消して 6 CLI script を必須引数付きで呼ぶ → 全部 exit 1 `not_in_herdr` / 同じ環境で `--help` → 全部 exit 0。
- pin_check(4): 一致 → exit 0 / version 違い → exit 1 `pin_mismatch` / generation 2 → `pin_mismatch` / `server.running` false → `server_down`。
- spawn(7): `agent_pane_busy` が stderr のみに 2 回出て 3 回目 exit 0 → exit 0 かつ ledger 1 件かつ `result.attempts == 3` / 8 回 busy → `timeout` かつ ledger に `started: false` の要素が 1 件(`tab_id` は fake の tab create が返した値)/ `occupied` でも同じく要素 1 件が `started: false` で残る / process-info の `foreground_processes` に `{"name": "grok-1.0.24-mac", "argv0": "grok"}` → `occupied` / 同じく `{"name": "zsh", "argv0": "zsh"}` なら retry 継続 / `--focus` を渡す → exit 2 / `--from-pane x` を渡す → exit 2 / `--created-file` が無い path → `started_at` 付きで新規作成され、追記後の JSON が上記の形。
- flags(3): `grok_args(False)` に `-m grok-4.6`, `--effort high`, `--always-approve`, `--disallowed-tools Agent`, 16 個の `--deny` がすべて含まれ、`--permission-mode` と `--tools` が含まれない / `grok_args(True)` は `--disallowed-tools Agent` だけが消える / `claude_args() == []`。
- deliver(4): prompt が exit 1 `agent_blocked` → `blocked` かつ log に `wait` が無い / prompt 0 + wait 0 → exit 0 で `prompts == 1` / wait timeout 2 回 → `agent_prompt_stalled` かつ prompt 2 回 / log のどの argv にも `--wait` が無い。
- wait_report(8): 相対 `--report` → exit 2 `report_not_absolute`(herdr を呼ばない) / `.tmp` だけ存在 → 待ち続けて timeout / 本 file 出現 → exit 0 で bytes 一致 / `agent_status: blocked` → `blocked` / get が exit 1 `agent_not_found` → `died` / `done` が hold 超え → `protocol_violation` / ledger `subagents: true` + `done` が hold 超え + その後 file 出現 → exit 0 / get が exit 1 で code が `agent_not_found` 以外(fake が返す任意の別 code)→ `error`(`timeout` ではない)。
- cleanup(4): ledger 2 件のうち 1 件が tab list に無い → exit 0 で `already_gone` 1 件 `closed` 1 件 / tab_id が `$HERDR_TAB_ID` → `refused_self` に載り log に close 無し、再 list に残っていても `leftover` に入らず exit 0 / `--dry-run` は log に `tab close` が無い / close が exit 1 → `close_failed`。
- budget(3): created 6 件 `--max-panes 6` → `budget_exceeded` / `started_at` が 901 s 前 → `budget_exceeded` / ledger file 無し → exit 0 `ledger == "absent"`。

**Acceptance**: 6 CLI script が `HERDR_ENV` 無しでも `--help` で exit 0、tests 35 件以上が全件 OK、`flags.grok_args` が上表どおり、script 本文(comment と docstring を含む)に文字列 `pane split`, `pane.split`, `from-pane`, `.grok` が無い(`--from-pane` を拒む挙動は test で示し、本文にその文字列を残さない。grok の home に触れない旨も文字列 `.grok` 抜きで書く)、`scripts/*.py` が 8 file(`_common.py`, `flags.py`, 6 CLI)、live herdr には触れていない(`FAKE_HERDR_LOG` 以外の herdr 呼出が無い)。
**Validation**:
```bash
cd ~/harness/agent-harness
for s in pin_check spawn deliver wait_report cleanup budget; do env -u HERDR_ENV python3 skills/herdr-ops/scripts/$s.py --help >/dev/null 2>&1 || echo "HELP-FAIL $s"; done
out=$(python3 -m unittest discover -s skills/herdr-ops/scripts/tests -t skills/herdr-ops/scripts 2>&1); echo "$out" | tail -1 | grep -q '^OK' && echo P1-TESTS-OK
n=$(echo "$out" | grep -E '^Ran [0-9]+ tests' | sed -E 's/^Ran ([0-9]+) .*/\1/'); [ "${n:-0}" -ge 35 ] && echo P1-COUNT-OK
g=0; for s in pin_check spawn deliver wait_report cleanup budget; do f=skills/herdr-ops/scripts/$s.py; { [ -f "$f" ] && grep -q 'require_herdr_env()' "$f"; } || { echo "ENV-GUARD-MISSING $s"; g=1; }; done; [ "$g" = 0 ] && echo P1-GUARD-OK
python3 -c "import sys; sys.path.insert(0,'skills/herdr-ops/scripts'); import flags; a=flags.grok_args(False); assert '--permission-mode' not in a and '--tools' not in a and '--always-approve' in a and a.count('--deny')==16 and '--disallowed-tools' in a, a; assert '--disallowed-tools' not in flags.grok_args(True); assert flags.claude_args()==[]; print('P1-FLAGS-OK')"
[ "$(ls skills/herdr-ops/scripts/*.py 2>/dev/null | wc -l | tr -d ' ')" = "8" ] && echo P1-FILES-OK || echo SCRIPTS-MISSING
[ "$(ls skills/herdr-ops/scripts/*.py 2>/dev/null | wc -l | tr -d ' ')" = "8" ] && { grep -l -E 'pane split|pane\.split|from-pane' skills/herdr-ops/scripts/*.py | grep -q . && echo SPLIT-PRESENT || echo P1-NOSPLIT-OK; }
[ "$(ls skills/herdr-ops/scripts/*.py 2>/dev/null | wc -l | tr -d ' ')" = "8" ] && { grep -l -- '\.grok' skills/herdr-ops/scripts/*.py | grep -q . && echo GROK-DIR-PRESENT || echo P1-NOGROK-OK; }
```
期待: `HELP-FAIL` / `ENV-GUARD-MISSING` / `SCRIPTS-MISSING` / `SPLIT-PRESENT` / `GROK-DIR-PRESENT` が出ず、`P1-TESTS-OK`, `P1-COUNT-OK`, `P1-GUARD-OK`, `P1-FLAGS-OK`, `P1-FILES-OK`, `P1-NOSPLIT-OK`, `P1-NOGROK-OK` の 7 行。
**Escalation**: なし(すべて repo 内の新規 file で、削除で戻せる)。
**うまくいかない時**:
- `socket.AF_UNIX` の一時 path が macOS の 104 byte 上限を超えて bind に失敗するなら、`tempfile.mkdtemp(dir="/tmp")` ではなく `os.path.join("/tmp", "ho-" + os.urandom(4).hex())` の短い path に落とす。
- fake の argv 照合が `--pane w8T:pM` のような可変引数で崩れるなら、`match` は前方一致の list とし可変部は照合しない。
- `herdr pane process-info --pane <id>` の実測 JSON(`live/process-info-p1-20260909.json`、および `live/spawn-retry.json` の `process_info.stdout`): `result.process_info` の key は `foreground_process_group_id`, `foreground_processes`, `pane_id`, `shell_pid`。`foreground_processes[]` の各要素は `argv`(list), `argv0`, `cmdline`, `cwd`, `name`, `pid`。fixture はこの形で写す。0.9.0 以外の binary で key が変わっていたら `pin_check.py` が先に止まるので、ここで推測しない。

---

### Phase 2: SKILL.md・reference・registry・install

**対象**:
- create: `skills/herdr-ops/SKILL.md`, `skills/herdr-ops/reference/contract-0.9.0.md`, `skills/herdr-ops/reference/recipes.md`
- modify: `registry.toml`(末尾に `[skills.herdr-ops]` block)
- test: `scripts/skillctl.py validate`, `scripts/harnessctl.py --machine mac-main install` / `audit`, `tests/test_skill_links.py`, `tests/test_skillctl.py`

**Interfaces**:
  - Consumes: Phase 1 の script 名・引数・error code。Phase 0 の定数。
  - Produces: install 後の path `~/.claude/skills/herdr-ops/`(symlink)と `~/.agents/skills/herdr-ops/`。Phase 3 の smoke はこの installed path の script を呼ぶ。Phase 4 は CLAUDE.md から herdr の言及を消すだけで、この path を指す行は書かない(owner「globalにはherdrへの言及なしでOK」)。herdr を触る session は SKILL.md の frontmatter `description` から辿る。

`SKILL.md`(英語、frontmatter `name: herdr-ops`、`description` は次の 1 段落を逐語: `House operating procedure and enforcing scripts for spawning, prompting, waiting on and cleaning up CLI agents on herdr 0.9.0 / protocol 22. Not an explanation of herdr. Use only inside a herdr pane (HERDR_ENV=1).`)。本文は次の節を、この順で持つ:
1. `Hot path`(R3 §12 末尾の段落を逐語の骨にする): `HERDR_ENV=1` でなければ止まる / 最初に `pin_check.py` / 契約確認は `--help` と `api schema` だけ / `server stop`, `update`, `command.invoke`, 引数なし leaf を呼ばない / 作っていないものを閉じない / `blocked` は人間の番(Claude は既定 auto mode なので `blocked` を期待するなら先に `shift+tab` で manual へ) / 完了は名指しの file / settle を待つ時は `--until idle --until done --until blocked` を同時に(R3 §12「`--until idle` hangs on unfocused `done`」)/ recipe は R3 の `pin_check → spawn → deliver → wait_report → cleanup` に本 plan が `budget` を spawn の前に足した `pin_check → budget → spawn → deliver → wait_report → cleanup`(`budget` は skill-shape.md §2.8 の契約で、R3 §12 が「unchanged」と判定)。
2. `Recipe`: 6 CLI script を順に呼ぶ shell 例(1 worker、`spawn.py --kind grok` を明示 ── 委譲既定は grok、`--created-file` は `$TMPDIR` 配下の run 固有 path、`wait_report.py` にも同じ `--created-file`)。
3. `What the scripts refuse`: Phase 1 の error code 表を写す。
4. `What is judgment, not script`(REPORT.md §E の Judgment 段落): herdr か seats か `-p` かの選択、brief の中身、`blocked` の扱い、`protocol_violation` worker の再投入、upgrade 後の再計測。
5. `Read next`: `reference/contract-0.9.0.md`(状態・code・timing)、`reference/recipes.md`(brief 雛形、upgrade 手順)、`~/harness/agent-harness/harness/global/reference/herdr-manual.md`(0.7.5 基準の全体像、§2 と §4)。

`reference/contract-0.9.0.md`(英語): R3 の次の項目を表で写す。§1 表(20→22 の差分、追加 11 method)と §1 本文の 2 文(socket-only は 20→31、`machine` は CLI-only)/ §3 の `done` = server unseen idle と focus flip / §4 alt-screen 読取の可否(idle/done で 40/40、working で `agent_not_idle`)/ §5 `agent_blocked` と Claude auto mode、bg shell が `working` を維持しない / §6 delivery 表(n=3、~0.22 s)と `--wait` の 25.41 s vs file 22.83 s / §7 events(dotted subscribe / underscored wait、replay 無し、`workspace.reordered` subscribe-only、`tab close` 0.46 s + waiter は自分の timeout まで待つ)/ §8 integration status 表(claude v7<v9, codex v6<v8, opencode v9<v11, grok 未 install)/ §10 の `HERDR_*` 6 変数と server-scoped ID / §11 grok 1.0.24 の 3 表 / §12「Traps that disappeared」「Traps that remain / are new」を逐語。末尾に `Upstream skill pin`: `herdr --skill | shasum -a 256` = `25a68bc36d9309048db89e7d168f2e04d1689d734c5d72cc3688bf4ff9db1e9f`(0.9.0、出典 `research/workers-0.9.0/skill-vs-report.md` 3 行目)と、R3 §9「Skill rules that contradict the house reports」の 7 行の表を逐語。

`reference/recipes.md`(英語): (a) worker brief の雛形 ── 冒頭に「Write your report to `<abs path>` by writing `<abs path>.tmp` in the same directory then renaming it; that file is your only completion signal; do not run `herdr server stop`, `herdr update`, any herdr leaf with no arguments, or `herdr machine`; close nothing you did not create」、(b) orchestrator の実行順と各段の失敗時の分岐(Phase 1 表の code ごとに 1 行)、(c) upgrade 手順 ── `herdr status --json` で version を読む → `herdr api schema --output research/herdr-schema-<ver>.json` → method 差分を `schemas.request.oneOf[].properties.method.const` で取る → `herdr --skill | shasum` を pin と比べる → `_dev/plan/herdr-api-skill/brief-0.9.0.md` を写して新 brief を書き、grok orchestrator を `spawn.py` で起動し REPORT-<ver>.md を待つ → `pin_check.py` の既定値と `contract-<ver>.md` を書き換える。

`registry.toml` 追記:
```toml
[skills.herdr-ops]
source = "skills/herdr-ops"
# grok reads ~/.agents/skills (codex surface); a herdr-hosted grok orchestrator needs this skill too.
targets = ["claude", "codex"]
```

**Acceptance**: validate が `VALID 1 skills` だけを出す、install 後 audit が herdr-ops の 2 target とも `ok-link`、`~/.claude/skills/herdr` は存在しない(2026-09-09 時点で無いことを確認済)、SKILL.md が禁止語を 1 つも肯定形で含まない、両 test suite が緑。
**Validation**:
```bash
cd ~/harness/agent-harness
[ "$(python3 scripts/skillctl.py validate herdr-ops 2>&1)" = "VALID 1 skills" ] && echo P2-VALIDATE-OK
python3 scripts/harnessctl.py --machine mac-main install > "${TMPDIR:-/tmp}/ho-install.log" 2>&1; ie=$?; [ "$ie" = 0 ] && echo INSTALL-OK || echo "INSTALL-EXIT-$ie"; grep -i -q collision "${TMPDIR:-/tmp}/ho-install.log" && echo INSTALL-COLLISION
[ "$ie" = 0 ] && [ "$(python3 scripts/harnessctl.py --machine mac-main audit 2>&1 | grep -c 'name=herdr-ops status=ok-link')" = "2" ] && echo P2-AUDIT-OK
[ "$(readlink ~/.claude/skills/herdr-ops)" = "$HOME/harness/agent-harness/skills/herdr-ops" ] && [ "$(readlink ~/.agents/skills/herdr-ops)" = "$HOME/harness/agent-harness/skills/herdr-ops" ] && echo P2-LINK-OK
[ ! -e ~/.claude/skills/herdr ] && [ ! -e ~/.agents/skills/herdr ] && echo P2-NAME-OK
S=skills/herdr-ops/SKILL.md; grep -q '^name: herdr-ops$' $S && grep -q 'HERDR_ENV' $S && grep -q 'pin_check.py' $S && grep -q -- '--until idle --until done --until blocked' $S && grep -q 'command.invoke' $S && grep -q -- '--kind grok' $S && echo P2-SKILL-OK
grep -q '25a68bc36d9309048db89e7d168f2e04d1689d734c5d72cc3688bf4ff9db1e9f' skills/herdr-ops/reference/contract-0.9.0.md && echo P2-PIN-OK
python3 -m unittest discover -s skills/herdr-ops/scripts/tests -t skills/herdr-ops/scripts 2>&1 | tail -1 | grep -q '^OK' && echo P2-SKILL-TESTS-OK
python3 -m unittest discover -s tests 2>&1 | tail -1 | grep -q '^OK' && echo P2-ROOT-TESTS-OK
```
期待: `INSTALL-EXIT-*` / `INSTALL-COLLISION` が出ず、`INSTALL-OK`, `P2-VALIDATE-OK`, `P2-AUDIT-OK`, `P2-LINK-OK`, `P2-NAME-OK`, `P2-SKILL-OK`, `P2-PIN-OK`, `P2-SKILL-TESTS-OK`, `P2-ROOT-TESTS-OK` の 9 行。
**Escalation**: `INSTALL-COLLISION` が出た時(`~/.claude/skills/herdr-ops` や `~/.agents/skills/herdr-ops` に harness 管理外の実体がある場合)。`${TMPDIR:-/tmp}/ho-install.log` の該当行と `ls -ld` を owner に示す。`--replace` 相当は自分で選ばない。もう 1 つ: `~/.agents/skills` そのものが無い時(2026-09-09 に存在を確認済なので、無ければ他 session が消した)。`targets` を落とすと grok が読めず outcome を満たさないので、落とさずに報告する。
**うまくいかない時**:
- `quick_validate.py`(codex skill-creator)が frontmatter を蹴るなら、その stdout の文言どおりに `description` を 1 行に縮める。長さ制限は validator の出力が名指しする値に合わせる。
- audit が surface drift を報告するなら、`--machine mac-main` の付け忘れを最初に疑う(repo CLAUDE.md)。付いていて drift するなら `harnessctl.py --machine mac-main render --dry-run` の差分を読み、herdr-ops 由来でなければそのまま報告に書いて進む(他 session の drift は直さない)。
- `~/.claude/skills/herdr` か `~/.agents/skills/herdr` が存在する(2026-09-09 時点では無い)なら、第三者(`npx skills add herdrdev/herdr`)の install なので消さない。`ls -ld` の出力を最終報告に載せ、`P2-NAME-OK` が出ない理由として書いて進む(名前が違うので herdr-ops の install 自体は衝突しない)。

---

### Phase 3: live smoke(実 herdr、n=3)

**対象**:
- create: `skills/herdr-ops/scripts/smoke_live.py`(CLI: `--out <dir>` 必須、`--runs <n>` 既定 3。環境変数 `HERDR_OPS_LIVE=1` が無ければ何もせず exit 2。先頭で `require_herdr_env()`)、`_dev/plan/herdr-api-skill/smoke-0.9.0/summary.json`、`_dev/plan/herdr-api-skill/smoke-0.9.0/run-<n>/`(`brief.txt`、`ledger.json`、各 script の stdout `<script>.json`、worker の `report.md`)
- modify: なし
- test: summary.json の照合

**Interfaces**:
  - Consumes: installed path `~/.claude/skills/herdr-ops/scripts/*.py`(Phase 2)。環境変数 `HERDR_ENV=1`, `HERDR_PANE_ID`, `HERDR_TAB_ID`, `HERDR_WORKSPACE_ID`, `HERDR_SOCKET_PATH`, `HERDR_BIN_PATH`(この session の pane が全部持つ: `live/herdr-env.json`)。
  - Produces: `summary.json` = `{"herdr": "0.9.0", "protocol": 22, "orchestrator_tab": "<$HERDR_TAB_ID>", "runs": 3, "spawn_ok": 3, "deliver_ok": 3, "report_ok": 3, "cleanup_ok": 3, "leftover_tabs": [], "attempts": [1,1,1], "prompts": [1,1,1], "deliver_wait_s": [...], "report_wait_s": [...]}`。`leftover_tabs` = 3 つの ledger の `created[].tab_id` のうち、全 run 終了後の `tab list` にまだ在るもの(他 session が作った tab は数えない)。Phase 4 の STATUS / decisions がこの数値を引く。

手順(`smoke_live.py` が行う。手で打たない。`<out>` は `--out` を `os.path.abspath` で絶対 path にした値、`<run dir>` は `<out>/run-<n>`。以後の `--report`、`--created-file`、brief 内の path は全てここから作るので絶対 path になり、`wait_report.py` の `report` は Validation の `os.path.abspath(f'{O}/run-{n}/report.md')` と一致する):
0. `require_herdr_env()`、`HERDR_OPS_LIVE == "1"` を確認、`<out>` を作る。`<out>/summary.json` があれば消す。n=1..3 の `<run dir>/ledger.json` が前回の smoke から残っていれば、先に `cleanup.py --created-file <run dir>/ledger.json` を呼んで残った tab を閉じ(`already_gone` だけなら何も閉じない。`close_failed` なら smoke を始めずその result を出して exit 1)、その後 3 つの `<run dir>` を全部消して作り直す。run の途中で止まっても他の run の古い `report.md` / `ledger.json` は残らない。
1. n=1..3 について: brief を `<run dir>/brief.txt` に書く(内容: 「Write exactly one line `HOSMOKE_<n>_OK <the value of your HERDR_PANE_ID>` to `<run dir>/report.md`: write `<run dir>/report.md.tmp` in that directory first, then rename it to `report.md`. Then stop. Run no other command.」、path は絶対)。次に `pin_check.py` → `budget.py --created-file <run dir>/ledger.json` → `spawn.py --kind grok --name hosmoke<n> --created-file <run dir>/ledger.json --label herdr-ops-smoke-<n>` → `deliver.py --target hosmoke<n> --text-file <run dir>/brief.txt` → `wait_report.py --target hosmoke<n> --report <run dir>/report.md --created-file <run dir>/ledger.json --timeout-ms 180000` → `cleanup.py --created-file <run dir>/ledger.json`。各 script の exit と stdout JSON を `<run dir>/<script>.json` に保存(形は `{"exit": int, "stdout": <stdout を JSON として parse した値、parse できなければ null>, "elapsed_s": float}`)。
2. 全 run の後に `herdr tab list --workspace $HERDR_WORKSPACE_ID` を読み、3 つの ledger の `created[].tab_id` で `result.tabs[].tab_id` に残っているものを `leftover_tabs` に入れる。
3. summary.json を tmp-then-rename で書く。

**Acceptance**: 3 run とも 4 段が exit 0、report.md の 1 行目が `HOSMOKE_<n>_OK <その run の ledger の pane_id>`、`leftover_tabs` が空で、Validation が独立に読む `tab list` にも ledger の tab が無い、`$HERDR_TAB_ID` が `tab list` に残っている。
**Validation**:
```bash
cd ~/harness/agent-harness
O=_dev/plan/herdr-api-skill/smoke-0.9.0
HERDR_OPS_LIVE=1 python3 ~/.claude/skills/herdr-ops/scripts/smoke_live.py --out "$O" --runs 3; se=$?; [ "$se" = 0 ] && echo SMOKE-EXIT-OK || echo "SMOKE-EXIT-$se"
python3 - <<'PY'
import json, os
O='_dev/plan/herdr-api-skill/smoke-0.9.0'; bad=[]
for n in (1,2,3):
    led=json.load(open(f'{O}/run-{n}/ledger.json'))
    tid=led['created'][0]['tab_id']; pid=led['created'][0]['pane_id']
    st={}
    for sc in ('pin_check','budget','spawn','deliver','wait_report','cleanup'):
        p=f'{O}/run-{n}/{sc}.json'
        if not os.path.isfile(p): bad.append(f'run-{n} {sc} missing'); continue
        d=json.load(open(p)); st[sc]=d
        if d.get('exit')!=0 or not isinstance(d.get('stdout'),dict) or 'result' not in d['stdout']: bad.append(f'run-{n} {sc} exit={d.get("exit")}')
    r=lambda sc: (st.get(sc) or {}).get('stdout',{}).get('result',{})
    if r('pin_check').get('client',{}).get('version')!='0.9.0': bad.append(f'run-{n} pin_check version')
    if r('spawn').get('tab_id')!=tid or r('spawn').get('pane_id')!=pid: bad.append(f'run-{n} spawn ids != ledger')
    if r('deliver').get('prompt_exit')!=0: bad.append(f'run-{n} deliver prompt_exit')
    if r('wait_report').get('report')!=os.path.abspath(f'{O}/run-{n}/report.md') or r('wait_report').get('bytes',0)<=0: bad.append(f'run-{n} wait_report report/bytes')
    if tid not in r('cleanup').get('closed',[]) or r('cleanup').get('leftover')!=[]: bad.append(f'run-{n} cleanup closed/leftover')
print('P3-STEPS-OK' if not bad else 'STEP-BAD '+json.dumps(bad))
PY
[ "$se" = 0 ] && python3 - <<'PY'
import json, os
s=json.load(open('_dev/plan/herdr-api-skill/smoke-0.9.0/summary.json'))
ok = s["runs"]==3 and all(s[k]==3 for k in ("spawn_ok","deliver_ok","report_ok","cleanup_ok")) and s["leftover_tabs"]==[] and s["herdr"]=="0.9.0" and s["protocol"]==22 and s["orchestrator_tab"]==os.environ["HERDR_TAB_ID"]
print("P3-OK" if ok else "P3-FAIL "+json.dumps(s))
PY
for n in 1 2 3; do p=$(python3 -c "import json;print(json.load(open('$O/run-$n/ledger.json'))['created'][0]['pane_id'])"); grep -q "^HOSMOKE_${n}_OK ${p}\$" "$O/run-$n/report.md" && echo "P3-REPORT-$n-OK"; done
python3 - <<'PY'
import json, os, glob, subprocess
out = subprocess.run(["herdr","tab","list","--workspace",os.environ["HERDR_WORKSPACE_ID"]], capture_output=True, text=True, timeout=30).stdout
ids = {t["tab_id"] for t in json.loads(out)["result"]["tabs"]}
made = set()
for f in glob.glob("_dev/plan/herdr-api-skill/smoke-0.9.0/run-*/ledger.json"):
    made |= {c["tab_id"] for c in json.load(open(f))["created"]}
print("P3-TABS-OK" if len(made) >= 3 and not (made & ids) else "P3-TABS-LEFT " + json.dumps({"made": sorted(made), "left": sorted(made & ids)}))
print("P3-SELF-ALIVE" if os.environ["HERDR_TAB_ID"] in ids else "P3-SELF-GONE")
PY
python3 -m unittest discover -s skills/herdr-ops/scripts/tests -t skills/herdr-ops/scripts 2>&1 | tail -1 | grep -q '^OK' && echo P3-SKILL-TESTS-OK
python3 -m unittest discover -s tests 2>&1 | tail -1 | grep -q '^OK' && echo P3-ROOT-TESTS-OK
```
期待: 数字付きの `SMOKE-EXIT-*` / `STEP-BAD` / `P3-FAIL` / `P3-TABS-LEFT` / `P3-SELF-GONE` が出ず、`SMOKE-EXIT-OK`, `P3-STEPS-OK`, `P3-OK`, `P3-REPORT-1-OK`, `P3-REPORT-2-OK`, `P3-REPORT-3-OK`, `P3-TABS-OK`, `P3-SELF-ALIVE`, `P3-SKILL-TESTS-OK`, `P3-ROOT-TESTS-OK` の 10 行。
**Escalation**:
- `wait_report.py` が `blocked` を返した時(worker が人間の入力を要求している)。`agent explain` と `agent read --source visible` の出力を owner に示し、`send-keys` で答えない。
- `cleanup.py` が `close_failed` を返し、`leftover` にその tab が残った時。自分が作った tab なので `cleanup.py` をもう 1 回だけ呼んでよいが、2 回目も `leftover` に残ったら owner に tab id を示す(手で閉じる判断は owner)。
- 原因を直して smoke 全体(n=3)をやり直しても、2 回のやり直しの後にまだ summary が 3/3 でない時。done_criteria「3 回連続で通る」が満たせないのは plan の穴なので、summary.json と各 `<run dir>/<script>.json` を owner に示して止まる。Phase 4 には進まない。
**うまくいかない時**:
- `spawn.py` が `timeout`(8 回 busy)でも retry 間隔は変えない(設計値)。その run の ledger に `cleanup.py` を掛けて作った tab を閉じ、`<run dir>` を作り直してから、同じ既定値で同じ run を 1 回だけやり直し、summary の `attempts` に実数を残す。2 回目も `timeout` なら `<run dir>/spawn.json` を残して smoke 全体を失敗(exit 1)にする(上の Escalation)。
- `deliver.py` が `agent_prompt_stalled` なら、その worker は `cleanup.py` で閉じ、run を失敗として summary に `deliver_ok` を減らして記録する。`--timeout-ms` の既定 15000 は設計値なので変えない。`agent explain` と `agent read --source recent --lines 400` の出力を `<run dir>/stalled.txt` に残し、原因(brief の path、worker の状態)を直してから smoke 全体をやり直す。summary が 3/3 になるまで Phase 4 に進まない(やり直しは 2 回まで。上の Escalation)。
- `wait_report.py` が `protocol_violation`(worker が file を書かずに idle)なら、brief の path が絶対 path で `$TMPDIR` 展開に依存していないかを最初に見る。相対 path なら brief を直して同 run をやり直す。
- `HERDR_ENV` が無い shell で実行してしまったら `smoke_live.py` は `not_in_herdr` で止まる。この session の pane(`$HERDR_PANE_ID`)から実行する。

---

### Phase 4: 周辺文書の整合(CLAUDE.md / manual / decisions / STATUS / TODO)

**対象**:
- modify: `harness/global/CLAUDE.md`(`## Herdr manual` 節の削除と 11 行目の句)、`harness/global/reference/herdr-manual.md`(冒頭段落の直後に 1 段落追加のみ)、`docs/STATUS.md`(先頭に 1 entry)、`docs/TODO.md`(`# Active` に 6 行)
- create: `docs/decisions/units/d-ah-20260909-NNN.md`(NNN は `ls docs/decisions/units | grep 20260909 | tail -1` の次番号)
- test: `python3 scripts/check_decision_records.py`, `python3 -m unittest discover -s tests`, skill 内 tests(Global Constraints の command)

**Interfaces**:
  - Consumes: Phase 2 の path、Phase 3 の summary.json の数値、Phase 1〜3 の Validation の出力行。
  - Produces: `harness/global/CLAUDE.md` から herdr の言及が消えた状態(`grep -ci herdr` = 0)、decisions unit の id(STATUS が引く)、TODO の 6 行。

`harness/global/CLAUDE.md`(`~/.claude/CLAUDE.md` はこの file への symlink、`readlink` 済)から herdr の言及を無くす。2 箇所:
- `## Herdr manual` 見出しから、その節の最後の bullet(「Enumerate the contract, never assume it: …re-derive after an upgrade.」)までを丸ごと削除する。節の前後の空行は 1 行にする。
- 「Must-read-minimum state layer」の bullet 内の句「the same two-tier pattern this file uses for the grok and herdr manuals.」を「the same two-tier pattern this file uses for the grok manual.」に書き換える。
削除した 4 行の内容の行き先: manual pointer は `skills/herdr-ops/SKILL.md` の `Read next`、「herdr とは何か」は herdr-manual.md §0、「Never wait on `done`」は誤りなので捨てて skill の hot path が訂正形(`--until idle --until done --until blocked` を同時に)を持つ、「契約の列挙」は skill の hot path。skill の frontmatter `description` に `herdr` の語が入っているので、herdr を触る session は description から skill に辿り着く。

`herdr-manual.md`: 冒頭「Written against a conceptual brief …」段落の直後に、次の 1 段落(英語)を追加する。「2026-09-09: re-measured on `herdr 0.9.0` / protocol 22 by `_dev/plan/herdr-api-skill/REPORT-0.9.0.md`; the current constants live in `skills/herdr-ops/reference/contract-0.9.0.md` and win over this document where they differ. What moved: `done` persists until focus (§4.1 here matches it at turn end and the 0.7.5 `REPORT.md` read it as a turn-end flash); `agent read --source recent --lines 400` recovers a finished grok turn when idle (§4.11 says it cannot); `tab close` under an in-flight wait returns in ~0.5 s; `--no-session` is gone; `agent prompt --wait` now requires an observed working/blocked and is still not completion.」。それ以外の行は触らない。


decisions unit(英語、d-ah-20260902-001 と同じ 8 field): question = 逐語 `Where does herdr operating knowledge live in the house, and under what name?`、choice = `skills/herdr-ops` で始め(名前、no-vendor、targets、pin、script 契約、global CLAUDE.md からの削除)、rejected = 本 plan「採らなかった案」の各行を 1 行ずつ、unknown-then = R3「Gaps」の 11 bullet を 1 行ずつ(grok resume、socket `agent.start`、dual-client badges、`truncated: true`、Claude MCP-question UI、Claude deny 相当、`workspace close --group`、codex kind、`--wait` vs file on a longer task、`GROK_SUBAGENTS=0` n=1、master SKILL.md drift)、retrigger = `pin_check.py` が `pin_mismatch` を返した時 / `herdr --skill` の sha が pin と違った時、confirmation = Phase 1〜3 の Validation の出力行を逐語、provenance = date / actor / model / basis(R3 と probes-0.9.0)/ kind=new-skill。

STATUS: 先頭 bullet の前に `- 2026-09-09. herdr-ops ` で始まる entry を 1 段落。herdr-ops が出来たこと、smoke の数値、global CLAUDE.md から herdr 節を消したこと、未 commit であること。
TODO(`# Active` に追加、各 1 行、`- P<n>: herdr-ops: ` で始め、末尾の `[trigger]` は逐語): (a) `- P2: herdr-ops: ` `herdr integration install grok` を owner が指名したら resume を計測 `[owner names it]`、(b) `- P2: herdr-ops: ` herdr-manual 全文の 0.9.0 再導出 `[next herdr upgrade or a §4 claim found wrong in use]`、(c) `- P3: herdr-ops: ` dual-client Done badge の計測 `[second herdr client is ever attached]`、(d) `- P2: herdr-ops: ` codex を spawn kind として smoke `[first codex worker on herdr]`、(e) `- P2: herdr-ops: ` `workspace close --group` の clap 受理 `[owner names a group close]`、(f) `- P2: herdr-ops: ` grok-manual 33 行目の comment と §4.6 の 1.0.5 撤回(`--json-schema` が tool を抑止する)を R3 §11 の 1.0.24 計測(n=3、`num_turns` 2、抑止なし)で書き直す `[next grok-manual edit]`。

**Acceptance**: `harness/global/CLAUDE.md` に `herdr` の文字列が 0 件(大文字小文字を問わず)、`~/.claude/CLAUDE.md` の実体が同じ file で 0 件、herdr-ops の decisions unit がちょうど 1 つ、TODO の 6 行が trigger ごとに在る、decisions checker と両 test suite が緑、触った path が全部 `git status --porcelain` に出る。
**Validation**:
```bash
cd ~/harness/agent-harness
[ "$(grep -ci herdr harness/global/CLAUDE.md)" = "0" ] && grep -q 'two-tier pattern this file uses for the grok manual\.' harness/global/CLAUDE.md && echo P4-CLAUDEMD-OK
[ "$(python3 -c 'import os;print(os.path.realpath(os.path.expanduser("~/.claude/CLAUDE.md")))')" = "$HOME/harness/agent-harness/harness/global/CLAUDE.md" ] && [ "$(grep -ci herdr ~/.claude/CLAUDE.md)" = "0" ] && echo P4-RENDERED-OK
grep -q '2026-09-09: re-measured on `herdr 0.9.0`' harness/global/reference/herdr-manual.md && echo P4-MANUAL-OK
u=$(grep -l 'question: Where does herdr operating knowledge live in the house' docs/decisions/units/d-ah-20260909-*.md | xargs -n1 basename); [ "$(echo "$u" | grep -c .)" = "1" ] && python3 scripts/check_decision_records.py >/dev/null 2>&1 && echo "P4-DECISION-OK $u"
grep -q '^- 2026-09-09\. herdr-ops ' docs/STATUS.md && echo P4-STATUS-OK
t=0; for k in '\[owner names it\]' '\[next herdr upgrade or a §4 claim found wrong in use\]' '\[second herdr client is ever attached\]' '\[first codex worker on herdr\]' '\[owner names a group close\]' '\[next grok-manual edit\]'; do grep -q -E "^- P[123]: herdr-ops: .*$k\$" docs/TODO.md || { echo "TODO-MISSING $k"; t=1; }; done; [ "$t" = 0 ] && echo P4-TODO-OK
python3 -m unittest discover -s tests 2>&1 | tail -1 | grep -q '^OK' && echo P4-ROOT-TESTS-OK
python3 -m unittest discover -s skills/herdr-ops/scripts/tests -t skills/herdr-ops/scripts 2>&1 | tail -1 | grep -q '^OK' && echo P4-SKILL-TESTS-OK
m=0; for p in skills/herdr-ops harness/global/CLAUDE.md harness/global/reference/herdr-manual.md docs/TODO.md "docs/decisions/units/$u"; do [ -n "$(git status --porcelain -- "$p")" ] || { echo "NOT-DIRTY $p"; m=1; }; done; git diff HEAD -- registry.toml | grep -q '^+\[skills\.herdr-ops\]' || { echo "NOT-DIRTY registry.toml"; m=1; }; git diff HEAD -- docs/STATUS.md | grep -q '^+- 2026-09-09\. herdr-ops ' || { echo "NOT-DIRTY docs/STATUS.md"; m=1; }; [ "$m" = 0 ] && echo P4-UNCOMMITTED-LISTED
```
期待: `TODO-MISSING` / `NOT-DIRTY` が出ず、`P4-CLAUDEMD-OK`, `P4-RENDERED-OK`, `P4-MANUAL-OK`, `P4-DECISION-OK d-ah-20260909-NNN`, `P4-STATUS-OK`, `P4-TODO-OK`, `P4-ROOT-TESTS-OK`, `P4-SKILL-TESTS-OK`, `P4-UNCOMMITTED-LISTED` の 9 行。
**Escalation**: なし。commit は owner の言葉があるまでしない(irreversible ではないが standing rule)。
**うまくいかない時**:
- `~/.claude/CLAUDE.md` の realpath が `harness/global/CLAUDE.md` でない(他 session が symlink を置き換えた)なら、その実体に `grep -ci herdr` を行い、0 でなければその file の所在を報告して source 側の完了だけを主張する(他 session の file は触らない)。realpath の実値を最終報告に書く。
- decisions id は `ls docs/decisions/units | grep '^d-ah-20260909' | sort | tail -1` の次番号(2026-09-09 時点の最後は `d-ah-20260909-001`)。書く直前にもう一度数え、同番号の file が既にあれば次番号に繰り上げる。Validation は番号ではなく question 行で unit を探すので繰り上げは検証に影響しない。TODO の P1「id allocation」項目がその記録先で、本 plan では触らない。
- root tests に herdr-manual の lint があり、追加段落の書式で落ちるなら、lint の error 文言が名指しする規則(行長、見出し形式)に段落を合わせる。段落を消して緑にしない。

---

## 完了条件との対応

| done_criteria(逐語) | 満たす phase | 判定 command |
|---|---|---|
| 実 herdr で herdr-ops の script だけを使い、起動→投入→report 受領→後片付けが 3 回連続で通る。3 回とも report file が着地し、作ったタブが全部閉じられて残らない | Phase 3(`smoke_live.py` も herdr-ops の script で、4 段は 6 CLI script だけを呼ぶ) | `SMOKE-EXIT-OK`, `P3-STEPS-OK`, `P3-OK`, `P3-REPORT-1..3-OK`, `P3-TABS-OK` |
| global md に herdr の言及が 0 件 | Phase 4 | `P4-CLAUDEMD-OK`, `P4-RENDERED-OK` |
| skillctl validate herdr-ops が空 | Phase 2 | `P2-VALIDATE-OK` |
| skill の tests が緑 | Phase 1、以後の各 phase で再実行 | `P1-TESTS-OK`, `P2-SKILL-TESTS-OK`, `P3-SKILL-TESTS-OK`, `P4-SKILL-TESTS-OK` |
| outcome の例: `skills/herdr-ops/SKILL.md` が install され `~/.claude/skills/herdr-ops` から読める | Phase 2 | `P2-LINK-OK`, `P2-NAME-OK` |
