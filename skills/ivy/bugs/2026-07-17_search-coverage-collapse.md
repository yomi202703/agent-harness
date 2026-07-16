# ファイル名検索が junk に予算を食われ「在るのに出ない」── DFS + per-entry コスト + truncated キャッシュ

## 症状
owner 報告: workbench(:8090)の左サイドバーのファイル名検索(⌘P 相当)を HOME scope で使うと、
実在するファイルが構造的にヒットしない。実測:

- q="ivy-lean" → walked 34,253 / truncated:True / ヒット0。実在(`~/Projects/agent-harness/skills/ivy/_dev/grill/ivy-lean.md`)が索引に無い。
- q="cursor-ext" の唯一のヒットが `.codex/.tmp/plugins/...` の残骸。
- q="TODO" の上位に `.codex/.tmp/plugins/...` の junk が owner の repo(Projects 等)より上に並ぶ。
- スループット ~5.7k files/s(APFS の scandir なら1桁上が出るはず)。

## 機構
3つの穴が重なっていた(templates/ivy-serve.py の `_search_index`)。

1. 走査が DFS(`stack.pop()` の成り行き順)で、走査予算(`_SEARCH_BUDGET`=6s)が `.codex/.tmp` 級の
   agent 残骸 subtree に流れ、人が探しに行く普通の場所(`Projects/` 等)に到達する前に打ち切られていた。
   打ち切られた partial 索引が TTL(20s)でキャッシュされ、その間の全打鍵がその truncated 索引を見ていた。
2. per-entry コストが高い ── 全 entry で `os.path.relpath(e.path, ig_root)`(pure-Python の split+normpath)
   と `_ivyignore_hidden`(祖先鎖を rel から毎回再導出し、~35 規則を全部照合)を回していた。
   これがスループットを ~5.7k files/s に落とし、6s の予算で 34k entry しか歩けていなかった。
3. `_SEARCH_PRUNE`(機械的足切り)が toolchain/agent の cache・tmp を十分カバーしておらず、
   `.codex/.tmp`・`.cargo`・`.rustup`・`.npm` 等の巨大 junk subtree に予算が流れていた。

client 側は truncated を「3秒で打ち切り」と表示していたが実 budget は 6s ── 文言も乖離していた。

## 修正(3層)
1. 予算をゴミに使わない: `_SEARCH_PRUNE` を toolchain/agent cache(`.cargo` `.rustup` `.npm` `.gradle`
   `.docker` `.ollama` `Caches` `.tmp` 等)まで拡充。agent 家そのもの(`.claude` `.config` `.codex`
   `.cursor` `.gemini`)は検索対象に残し、その中の cache/scratch subtree だけ名前一致で落とす。
2. per-entry コスト削減: 走査を BFS 化して rel を `relpath` でなく文字列連結で持ち回り、`.ivyignore`
   照合は dir を降りる時に `_ivyignore_direct` で直接判定して隠れ dir へは降りない(祖先鎖の再導出を
   全 entry で回さない)。deadline チェックは 64 dir-pop ごとに間引く。
3. 歩行順を人間に寄せる: 浅い階層から幅優先(BFS)+「普通名 dir を歩き切ってからドット dir へ」の
   二段。予算切れで打ち切られても、junk(ドット subtree)ではなく普通の場所(Projects 等)を歩き終える。
4. 索引の持続(stale-while-revalidate): 一度完走した索引を server プロセス内に持ち、TTL 超過は前回の
   索引を即返しつつ裏で1回だけ歩き直してキャッシュを更新する(常駐 watcher/poll は増やさない ──
   revalidate は検索要求が来た時だけ)。truncated は索引に張り付いて回るので partial を「完全」の顔で返さない。
5. client の truncated 文言から秒数のハードコードを外す(`深い階層で打ち切り(浅い所は網羅・部分結果)`)。

## 実測(before/after ── HOME scope)
| | walked | truncated | throughput | q="ivy-lean" |
|-|-|-|-|-|
| before (DFS, 旧 prune) | 32,816 | True(6s 使い切り) | 5,469 files/s | ヒット0(rank None) |
| after (BFS, 拡充 prune) | 91,347 | False(2.46s 完走) | 37,208 files/s | rank #1 |

q="TODO" の上位は after では全て owner repo(Projects/ 等)── `.codex/.tmp` junk は消えた。

## 再発防止
`tests/search_repro.py`(gate 内・実サーバ非依存)── 使い捨て fixture で: junk 大量+深い実ファイル →
実ファイルが索引に入る / prune が効く / 歩行順(普通→ドット)/ budget 打ち切りでも浅い所は索引に入る /
stale-while-revalidate の挙動、を固定する。

## 由来
T10。owner 報告「検索の被覆崩壊」。
