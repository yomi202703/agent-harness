# x-pulse 設計

日付: 2026-07-28。会話 brainstorming で承認済み。実装はこの文書に従う。

## 目的

X 上で「まだ聞いていない問い」向けの themed digest。gh-pulse / hn-pulse の思想を X に載せる。特定主張の起源追跡は x-seek、単発事実は WebSearch。

## 固定前提

- X 限定。GitHub / HN / Web を横断しない
- X API は使わない（今後も使わない）。取得面は grok の X 検索のみ
- consult / targets は載せない
- state に preference / click / read を持たない

## 分業

```structure
▶ acquire（grok worker + 固定プロトコル）
  │ posts.json（契約フィールドのみ）
  ↓
▶ classify（純 Python）
  │ floor / watermark / new / riser → feed.json + state
  ↓
▶ judgment（対話エージェント）
  │ notes.json（clusters のみ）
  ↓
▶ merge（純 Python）
  │ ~/research/x-pulse/YYYY-MM-DD.md
```

coverage はプロトコル + Python。judgment は LLM。

## データ契約

### state.json

許可キー厳密に `{watermark, posts}`。他は load 時 ValueError。

posts[post_id]: last_seen, first_seen, last_shown_likes, last_shown_at, likes, reposts, handle, created_at

### feed.json

generated_at, window, domain, arms, floor, acquisition, new[], risers[]

item: post_id, url, handle, text, created_at, likes, reposts, replies, why_now, factor?, first_seen, kind

- URL 無しは feed に入れない
- vet_dropped 無し
- riser は factor 必須

### notes.json

`{"clusters": [{"theme", "why_now", "items": [{"post_id", "note"}]}]}`

### 定数（暫定は decisions に記録）

- DEFAULT_WINDOW_DAYS = 1
- DISCOVERY_FLOOR_LIKES = 50（暫定）
- JUMP_FACTOR = 3（暫定）
- MIN_RISER_HOURS = 1
- KEEP_DAYS = 60
- AI_DOMAIN_ARMS = 固定 keyword 数本
- domain=ai 固定（初版）

## ランタイム

- `fetch.py run --posts PATH` が classify 本線（テスト・再実行・acquire 済み）
- acquire は `scripts/acquire_prompt.md` を grok に prose で渡す（slash 起動禁止）
- Claude 面は fetch の X 検索を自分でやらない
- registry: targets = []（right-research 統合）
- 出力: ~/research/x-pulse/（X_PULSE_HOME で上書き）

## 受け入れ

1. load_state 未知キー拒否
2. classify new/riser/quiet
3. merge count conservation + supersede
4. SKILL.md + decisions + acquire_prompt
5. fixture posts で run → merge e2e
6. 壊れた JSON / URL 無しの扱い
7. registry 登録
