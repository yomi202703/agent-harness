# コスト比の再計測 - subagent transcript を含めた全 store

## 凍結点

- 凍結タイムスタンプ: `2026-08-05T12:04:04Z` (UTC で一度だけ取得し、以降すべてこの値で `--before` フィルタ)
- store: `~/.claude/projects`
- 計測器: `harness/metrics/store-stats.py` (commit `df30816` で `glob("*/*.jsonl")` を `rglob("*.jsonl")` に修正済み)
- 走査結果: jsonl ファイル 3,707 件走査 / 寄与 3,593 件、rows_scanned 266,686、fold 後 responses 125,472
- 集計スクリプトは scratchpad 内の使い捨て query スクリプト。`store-stats.py` は変更していない (dedupe / fold のロジックは同一で、rows_scanned と responses が計測器の出力と完全一致することを確認済み)

修正前の計測は top-level の `<project>/<session>.jsonl` だけに届いていた。凍結時点で top-level jsonl は 959 件あり、旧計測の「956 files」とほぼ一致する。つまり旧数値は store 全体ではなく `isSidechain=false` 層のみの数値だった。

## 質問 1: 比率の再計算

### 全体 (blended) と旧数値

```structure
│ 指標                          旧 (修正前)      新 (全 store)     新 (sidechain=false)
│ ───────────────────────────────────────────────────────────────────────────────────
│ n (fold 後 responses)         83,530          125,472           84,396
│ cache_read の token 体積比     97.91 %         97.06 %           97.91 %
│ output 1 token あたり          222             178.2             222.5
│  の cache_read token
```

旧数値は `sidechain=false` 層でほぼ完全に再現した (97.914 %, 222.49)。n が 83,530 から 84,396 に増えているのは、旧計測以降に store が伸びた分。したがって旧数値は「誤り」ではなく「main loop 層の数値を store 全体の数値として提示していた」のが誤りだった。

### 層別 (isSidechain)

```structure
│ 層                    n         cache_read 比   cache_read/output   token 体積
│ ────────────────────────────────────────────────────────────────────────────────
│ sidechain=false   84,396 (67.3 %)   97.91 %          222.5        21.87 G のうち 18.74 G
│ sidechain=true    41,076 (32.7 %)   91.99 %           78.7         3.14 G
│ 全体             125,472            97.06 %          178.2        21.87 G
```

- 件数では subagent turn が全体の 32.7 % を占めるが、token 体積では 14.3 % にとどまる。blended 値が旧値からあまり動かないのはこの重み差のため。
- subagent turn は output 1 token あたりの cache_read が main loop の約 1/3 (78.7 対 222.5)。同じ量の出力を作るのに引きずる文脈が約 1/3 という意味。

### turn あたり文脈サイズ (input + cache_creation + cache_read)

```structure
│ 層                  median      p90        max        300k 以上の turn 比率
│ ──────────────────────────────────────────────────────────────────────────
│ sidechain=false    187,199    430,644    782,448           26.42 %
│ sidechain=true      55,891    144,447    763,186            1.44 %
│ 全体               127,829    388,819    782,448           18.24 %
```

## 質問 2: subagent への委譲は実際に安いのか

### 結論

store は反実仮想を持っていないので、「委譲は安い / 高い」には答えられない。store は実行されたことだけを記録しており、同じ作業を inline でやった場合に何 turn かかり、その turn がどの文脈サイズで走ったかは記録されていない。この欠落は集計方法では埋められない。

以下は store が実際に支持する部分的な答えであり、反実仮想を仮定していない範囲に限定してある。

### store が支持する事実

```structure
│ session 単位 (凍結時点)
│ ├ main loop session (top-level jsonl)      848 件
│ │  ├ 課金 token 合計   median 1,964,435    p90 64,479,740
│ │  └ turn 数           median 27.5         p90 238
│ └ subagent session (subagents/**/*.jsonl)  2,745 件
│    ├ 課金 token 合計   median 329,061      p90 2,451,446
│    └ turn 数           median 8            p90 32
│
│ subagent を実際に spawn した親 session      134 件
│ ├ 親 1 件あたり subagent session 数   median 9      p90 35
│ ├ 親側 main loop の課金 token         median 48,856,325
│ ├ 配下 subagent の課金 token 合計     median 10,713,039
│ └ このペア群全体で subagent 側が占める token 体積   22.5 %
│
│ subagent session の文脈の立ち上がり
│ ├ 初 turn の文脈    median 18,564    p90 25,768    (親から渡された prompt + system)
│ ├ ピーク文脈        median 50,346    p90 136,276
│ └ 吸収量 (ピーク - 初 turn)   median 29,655    p90 117,228
```

### ここから言えること

- 単価の比較 (仮定なし): main loop の 1 turn は median で 187,199 token の文脈を再度引きずる。subagent session 1 件は丸ごとで median 329,061 token。つまり median 的な subagent session の総コストは、main loop の turn 約 1.8 回分の文脈再読み込みに相当する。これは実際に課金された量どうしの比較であり、反実仮想を含まない。
- 文脈の隔離量 (仮定を 1 つ含む): subagent session は median で 29,655 token、p90 で 117,228 token ぶんの材料を自分の窓の中で吸収して終わる。inline で同じ材料を読んだ場合それが親の窓に残った、と仮定すればこれが「親の窓から遠ざけた量」になる。この仮定は store では検証できない。
- 委譲が効くのは cache_read 比が示す「1 出力あたりの文脈引きずり」で、subagent は main loop の約 1/3 (78.7 対 222.5)。ただしこれは turn 単価の話であって、必要 turn 数の話ではない。

### ここから言えないこと

- inline で同じ作業をやった場合の turn 数。これが分からない限り、単価が 1/3 でも総コストが安いとは言えない (turn 数が 3 倍を超えれば逆転する)。
- 委譲によって親の窓に入らずに済んだ材料の実量。上記の「吸収量」は inline でも同じ材料を読むという仮定の下でのみ意味を持つ。
- 親の窓が小さく保たれたことによる下流 turn の節約。inline なら親の文脈は以降すべての turn で膨らんだままになるが、その累積は store に痕跡がない。
- summary 返却によるロス (subagent が読んだが親に返さなかった情報の価値)。これは token では測れない。

これらを測るには store ではなく、同一タスクを inline と委譲の両方で走らせる対照実験が要る。

## 300,000 token の上限は依然として妥当か

- `harness/hooks/obs_budget.py` の `CEILING = 300_000` は cache_read 比から導かれたものではなく、`harness/config/settings.toml` の `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE = "30"` と 1M 窓の積として定義されている。今回の再計測はこの導出には触れない。
- gate は live transcript の文脈を読むので、判定は層ごとに独立に効く。main loop transcript では turn の 26.4 % が 300k 以上に座っており、median 187,199 は上限の 62 %、p90 430,644 は上限の 144 %。gate が狙った母集団の数値は旧計測から動いていない。
- subagent transcript では 300k 以上の turn は 1.44 % しかなく、そこでは gate はほぼ無作動。害はないが、subagent 側の観測を絞る効果は期待できない。

つまり 300,000 は今回の数値では否定されない。ただし「97.91 % / 222」を store 全体の性質として引用していた文書があれば、それは main loop 層の数値であると訂正する必要がある。

## 未計測のまま残るもの

- 委譲の反実仮想 (inline 実行の turn 数とコスト)。対照実験が必要。
- 親の窓が小さく保たれたことの下流累積効果。
- subagent が捨てた情報の価値。
- resume / copy による重複行は uuid で全体 dedupe しているため、同じ turn が複数ファイルに現れる場合は sorted 順で最初のファイルに帰属する。session 単位の合計にはこの帰属の揺れが乗る (層別の比率には乗らない)。
