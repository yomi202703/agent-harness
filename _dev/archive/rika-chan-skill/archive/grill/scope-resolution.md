# rika-chan の走行対象をどう決めるか(ホーム起点で走らせたい)

owner の要望: 今後は `~`(ivymee)で作業したい。repo にわざわざ降りるのがだるいので、rika-chan が「降りた先の repo を対象にする」前提をやめたい。

開いた問いは無い。grill-plan へ渡す段階。

## 読み合わせ(答え不要・違ったら直して)

- 直したいのは「rika-chan の掃除内容」ではなく「どこを対象にするかの決め方」だと受け取った。掃除3パス・doc-sync・blind-sweep の中身は触らない。
- 「だるい」の中身は、session を始める前に `cd` する手間(ターミナルの往復)だと受け取った。rika-chan の起動の書式そのものが長い、という話ではない。

## 関門: そもそも直す必要があるか

必要。今の rika-chan を `~` から呼ぶと壊れるのではなく、危険な方に転ぶため。

- SKILL.md step 1 に「`.git` 無しなら先に git-init」がある。`~` には `.git` が無いので、素直に読むと rika-chan はホーム全体を git 管理に載せようとする(Library・Downloads・`.claude.json` ごと)。
- leak-check の全数監査(`--tracked`)、C0 の safety commit、step 8 のテストも全部「今いる git repo」を前提に組んである。対象の決め方だけは、どの案を選んでも一度きちんと書く必要がある。

## 決まったこと

### 対象の渡し方

`~` は session の起点のままで、成果物は今までどおり既存 repo に落ちる。rika-chan には対象を `@` で path として渡す(owner の例: `@~/.claude/skills/rika-chan/`)。ホームを git repo 化する案と、session が触った repo から自動推定する案は不採用(自動推定は後から足せる)。

- 受け取るのは短い名前ではなく path。解決器は絶対 path・`~` 始まり・相対 path のどれでも受ける。
- 渡された path は必ず symlink 解決してから扱う。runtime の `~/.claude/skills/rika-chan/` は canonical(`~/harness/agent-harness/skills/rika-chan`)への symlink で、素直に「この path を持つ repo」を探すと `~/.claude` に着いて間違う(`~/.claude` 側にはこの20ファイルが「削除済み」として追跡に残っている)。解決後の実体 path から所有 repo を割り出す。
- 所有 repo が見つからない path(ホーム直下など)を渡された時は、git-init に落ちず owner に返して止まる。git-init を呼ぶのは owner が明示した時だけ。
- 引数が無い時は今までどおり: CWD が repo の中ならその repo、そうでなければ owner に訊いて止まる。
- path を複数渡された時は repo ごとに順に走る(並列化しない。既存の「全部だ」の作法と同じ)。

### 走行の範囲(subtree を渡された時)

中心と波及を分ける。

- 観測と処置の中心は渡された subtree。掃除3パスと doc-sync が読む対象はその下。
- 参照追従(3a)の grep と四役台帳の照合は repo 全体を見る。subtree の外に出た波及を落とさないため。
- C0・leak-check・step 8 のテストは所有 repo 単位のまま(安全網は repo 単位)。
- 渡された path が repo root なら従来の総合走行。
- blind-sweep の target は中心に合わせて subtree(この選択の enactment。snapshot が小さくなり、並走 session の書き込みで verdict を失う確率も下がる)。

### 置き場

問い木・計画は canonical 側(`~/harness/agent-harness/skills/rika-chan/_dev/`)。runtime の `~/.claude/skills/rika-chan` は symlink なので編集元にしない。
