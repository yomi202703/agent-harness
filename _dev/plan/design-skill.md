# plan: visual house-style を reference doc として ivy から外へ出す

grill: `_dev/archive/grill/design-skill.md`（決着済み）。

## 目的（生む、目に見える変化）
- owner の視覚 house style（accent 1色・背景リテラル禁止・箱スープ禁止・極小文字/淡色に情報を載せない…）を、ivy view 以外（claude.ai の Artifact・他 repo の HTML ページ/dashboard）を作る時にも効かせる。
- 機構 = `harness/global/reference/visual-design.md` を新設し、global CLAUDE.md の conditional-detail から指す。artifact-design が「既存システムに譲る」先として、これが house 制約になる。
- ついでに、ivy が app 化した時の path 不整合（skill design.md が app にしか無い `templates/…` `scripts/rebake.py` を bare で指す）を直す。

## 触ってはいけない線
- ivy の焼き工程（rebake マーカー・4層機構・view-rules.json 検証層）の挙動を変えない。抜くのは散文の道理だけで、機械可読 registry と lint は ivy 固有のまま残す。
- DESIGN-OPINIONS.md を書き換え／吸収しない（高さが違う信条層）。
- trigger を増やさない（skill にしない・reference doc に留める）── owner の反肥大 gate。
- global CLAUDE.md を触ったら AGENTS.md（Codex 面）を必ず再生成する。reference 参照は repo 相対書式に揃える。

## 受け入れ基準（目に見える形で）
- `harness/global/reference/visual-design.md` が存在し、surface 非依存の原則＋禁則台帳＋優先順位注記（house が衝突時に勝つ・artifact-design=工程・dataviz=chart・ivy=view enactment・DESIGN-OPINIONS=信条）を英語で持つ。
- global CLAUDE.md の conditional-detail 一覧に visual-design.md の1行があり、`render_harness.py --check` が pass（AGENTS.md が生成物と一致）。
- ivy design.md / view-style.md の bare path が app 相対に直り、冒頭に「原則の一次ソース = harness/global/reference/visual-design.md」の結線がある。ivy 固有 enactment は残っている。
- `harnessctl install`（transaction）が成功し、~/.claude/CLAUDE.md・AGENTS.md・ivy skill が更新される。
- decisions に1本、STATUS 更新。

## 段階

### Phase 1: visual-design.md を書く（英語・散文の道理だけ）
- すること: `harness/global/reference/visual-design.md` を新設。ivy design.md の禁則から**普遍則だけ**を抽出（抽象ノード図禁止 / 比喩・メタ説明・畳みバナー・太字乱用禁止 / 極小文字・淡色に情報を載せない / 箱スープ禁止 / 全張り格子表禁止 / accent 1色 / 純粋グレー回避=accent 寄りの中立 / 官公庁バナー様式回避）。ivy 固有（肌色→灰色のトークン変遷・rebake・view-rules.json）は持ち込まない。優先順位注記とフィードバック則（どの面で owner が視覚を刺したら、ここへ般化・ivy 検出可能なら view-rules.json にも detector）を書く。
- 確かめ方: doc を読み、ivy 固有語がゼロ・具体 hex トークンが無い（scope=散文）ことを確認。
- うまくいかない時の代替: 抽出元 design.md に「普遍か ivy 固有か」判別しづらい行があれば、迷ったら ivy 固有側に残す（外へ出すのは自信のある普遍則だけ・後から足せる）。

### Phase 2: global CLAUDE.md から結線 + render
- すること: conditional-detail 一覧に1行追加（`- Visual/UI design across surfaces (Artifacts, pages, dashboards, ivy views): \`visual-design.md\`.`）。`python3 scripts/render_harness.py` で AGENTS.md 再生成。
- 確かめ方: `render_harness.py --check` が exit 0。生成 AGENTS.md に該当行が乗る。
- うまくいかない時の代替: --check が stale を出したら（既存の未 render 差分）、まず素の render を通してから差分を確認し、私の変更由来の行だけが増えていることを diff で確認する。

### Phase 3: ivy を軽くする（不整合修正）
- すること: `skills/ivy/reference/design.md` = 普遍則を削除（visual-design.md へ移動済み）、冒頭に原則ソースへの結線、bare `templates/…` `scripts/rebake.py` を `~/Projects/ivy/…` 相対へ、ivy 固有 enactment（4層機構の ivy 実装・editorial/deck genre・view-style.css/view-rules.json 連携）は残す。`skills/ivy/reference/view-style.md` = 冒頭 bare path を app 相対へ。
- 確かめ方: 両 md に app に無いファイルを bare で指す行が残っていない（grep で `templates/view-` `scripts/rebake` の bare 参照ゼロ）。ivy 固有規則は消えていない。
- うまくいかない時の代替: design.md から削る量が多く「ivy が何を焼くか」の文脈まで落ちそうなら、削らず「原則は visual-design.md 参照」の1行結線＋重複部の圧縮だけに留める（ivy の可読性を優先・重複ゼロより整合優先）。

### Phase 4: install（live 面へ反映）
- すること: `python3 scripts/harnessctl.py install`（render --check 内包・transaction）。~/.claude/CLAUDE.md・AGENTS.md・~/.claude/skills/ivy・Codex 面を更新。
- 確かめ方: install が成功メッセージ、~/.claude/CLAUDE.md に新 conditional 行、~/.claude/skills/ivy/reference/design.md が新版。
- うまくいかない時の代替: install が既存の無関係 stale で転けたら、まず `render_harness.py` を通して生成物を最新化してから install。transaction 失敗時は自動 rollback ── 手で戻さない。

### Phase 5: 台帳
- すること: `_dev/archive/decisions/2026-07-18-visual-design-reference.md`（なぜ skill でなく reference doc か・trigger 被り回避・ivy から抜いた・適用結線）。STATUS 更新。TODO に残タスクがあれば1行。
- 確かめ方: decisions が append、STATUS が今の姿を反映。
- うまくいかない時の代替: なし（一本道）。

## 元に戻せるか
- Phase 1-3・5 は agent-harness 内の git 追跡ファイル ── revert 可。commit してから install。
- Phase 4 の install は ~/.claude を触るが harnessctl の transaction で rollback 可。外向き送信・不可逆操作は無い ── 止まらず走る。
