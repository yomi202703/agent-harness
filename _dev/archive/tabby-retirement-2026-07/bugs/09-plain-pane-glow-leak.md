# B09 — 素タブ/素ペインが glow/既読に混入

- 症状: claude を起動しない素のシェル(＋で作る素タブ、旧 ⌘D 素ペイン)が glow 対象になる、または素を見ただけで claude 出力が既読化される。
- 原因(要約): 「claude か否か」を判定せず全端末を同列に扱い、cwd を共有する素が claude の信号に混ざる。
- ガード(2026-07-01 役割変更): 旧ガードは `isClaudePane`(起動 args に claude パスが焼かれてるか)で glow/既読を gate する方式だった。full-tab 化でこれを撤去し、より強い不変条件へ置換:
  - glow は「claude を焼いたか(args)」でなく「claude が完了したか(フラグ存在)」で駆動する。点灯は `litPids`(= hook が書いた numeric=pid フラグ)一致のタブだけ。
  - 全タブが `TABBY_PANE_PID=$$` を焼く(buildPlainProfile も)。claude を一度も立てない素タブはフックが発火せずフラグゼロ=自動的に暗い。手起動 claude は完了で光る(これは仕様、望んだ挙動)。
  - numeric フラグは `litCwds` に一切寄与しない(cwd fallback は非 numeric の legacy フラグ専用)。よって同 cwd の別タブが claude 完了しても、素タブは pid 不一致で点かない=同 cwd 漏れが構造的に起きない。
- 所在: tick(litPids 一致でのタブ glow / livePids を全端末タブから構築 / 既読は activePids=pid 一致)。buildPlainProfile(env 焼き)。
- 再発チェック: (1)numeric(pid)フラグを litCwds に混ぜると同 cwd の素タブが漏れる — numeric は litPids 専用に留める。(2)cwd fallback(litCwds)で glow を点ける経路を numeric にも広げない。(3)legacy cwd フラグは env 無い旧端末専用の degrade で、同 cwd の素タブを広く光らせうる=新規タブは必ず env を焼いて numeric 経路に乗せること。
- decisions: 2026-06-27「追加ペイン(⌘D)を素のシェル化」/ 2026-07-01「大改修: full-tab + タブヘッダ glow」(役割変更)。
- 関連: B04(pid 経路), B13(fallback は cwd 限定)。
