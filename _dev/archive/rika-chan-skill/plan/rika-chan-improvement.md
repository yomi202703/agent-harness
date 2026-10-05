# rika-chan blind-sweep 硬化 実装計画

**目的**: blind-sweep を「verdict(finalize)まで完走しないと走行が完了しない」必須パスにし、partial で逃げて blocker が再発する経路を doctrine で塞ぐ。

**方式**: rika-chan は main 実行体の doc 駆動 skill で、primitive(`scripts/blind_sweep.py` ほか)は実測で完走を確認済み。よって硬化はコードでなく2つの doctrine doc(`reference/blind-sweep.md` を正、`SKILL.md` を整合)の編集。必須ゲート化・順序厳格化・bootstrap 例外の明文化の3点を、実行者が読んで途中で止まらない粒度で書き下す。

## Global Constraints

- 触る path は `skills/rika-chan/` 配下のみ。`SKILL.md` と `reference/blind-sweep.md` の2ファイル。`scripts/blind_sweep.py` / `observation_dag.py` / `evidence_state.py` / `class_closure.py`(primitive)は触らない。
- commit モデル(問い木 A)不変: `SKILL.md` step 1 の C0 の commit 挙動(未 commit を現 branch に commit、clean なら種=直近 commit、commit 前 leak-check)は変えない。硬化が足すのは「C0 の前に blind-sweep が verdict に到達しているか」の関門だけ。
- primitive 契約不変: `finalize` の「target が snapshot から不変」要求、`reject_clean` の authored-only 走査、被覆(unassigned/failed が synthesis を塞ぐ)・保存(occurrence/entry を1クラスへ)の guard は緩めない。doctrine はこれらの上に立つ。
- 他 pass(doc-sync・掃除3・repo-shape・claude-md・skill-shape・windows-share)の安い自己 skip は不変。硬化対象は blind-sweep のみ。
- 編集は周囲の doc の言語に合わせる(既存の `SKILL.md` / `reference/blind-sweep.md` は日本語なので日本語。前方のみ適用: 既存日本語 doc を英訳しない ── rika-chan は Claude が main で回す)。
- 「clean」の語は finalize の verdict としてだけ使う(primitive の予約語規則。doctrine 文中で blind-sweep の結果を指す時も、verdict 以外の場所で "clean" を結論語として書かない)。

---

### Phase 1: reference/blind-sweep.md を verdict 必須・順序厳格・bootstrap 例外へ硬化

**対象**:
- modify: `skills/rika-chan/reference/blind-sweep.md`

**Interfaces**:
- Consumes: 既存の `reference/blind-sweep.md`(Contract / Procedure 1-7 / Serial fallback)。primitive の CLI(init/catalog/report/synthesize/zero-check/vacuous-check/close/finalize)は現状のまま。
- Produces: 後続 phase(SKILL.md)が逐語で引く4つの規則語:
  - `verdict 必須`: 走行の仕事は finalize の verdict であって partial evidence ではない。
  - `full cycle 先行`: init→catalog→lanes→synthesize→close→finalize を C0 と全 mutation pass の前に完走し、その間 target を一切編集しない。
  - `非 verdict = blocked`: finalize に到達しない閉じ方はその走行を blocked にする(owner 明示 skip を除く)。
  - `bootstrap 例外`: target 編集が要る blocker を掴んだ走行は finalize 不能を正常系とし、修正 → 次走行で verdict。

**手順**:
1. Procedure step 6(finalize)を、次を明記する形へ書き換える: 走行の完了条件は finalize の verdict。finalize は target が snapshot から不変の時のみ verdict を出す(変わっていれば `recheck` を要求)。よって catalog から finalize までの全段を、C0 と全 mutation pass の前に、target を触らずに通し切る。
2. Procedure step 7(return surface)に「非 verdict の閉じ方」の分類と扱いを足す。次の4つは全て非 verdict で、owner が明示 skip した場合を除き走行を blocked にする(must-fix として上げる): (i) catalog 拒否(primitive の refusal)、(ii) synthesis 拒否、(iii) unassigned / failed が残って synthesis が塞がる、(iv) finalize 前に target が変わって finalize が recheck を要求。
3. bootstrap 例外を1段落で足す: (i)〜(iv) のうち「その blocker を直すには target を編集するしかない」場合(例: `reject_clean` のような primitive 修正)は、finalize 不能をその走行では正常系とする。返りは `blocked(bootstrap): <blocker> ── 修正済み/要修正、次走行で verdict` の形。これは finalize の target 不変要求と衝突しない(直した瞬間 target が動くので同一走行での verdict は原理的に不可能)。この経路だけは「partial で逃げた」ではなく「必須ゲートが正しく走行を止めて修正を強制した」と読む。
4. Contract 節に1文足す: 「finalize は唯一の verdict 生成者で、clean の語はここだけに許される」を再掲し、doctrine 側で blind-sweep 結果を指す時も verdict 以外で結論語 "clean" を使わないと明記。

**Acceptance**: `reference/blind-sweep.md` を読むと、(a) 走行完了 = finalize verdict、(b) full cycle が C0/mutation の前・その間 target 不編集、(c) 上記(i)〜(iv)の非 verdict は blocked(owner skip 除く)、(d) bootstrap 例外の4点が、実行者が判断に迷わない具体で書かれている。

**Validation**:
```
cd ~/harness/agent-harness
F=skills/rika-chan/reference/blind-sweep.md
grep -q "finalize" "$F" && grep -q "verdict" "$F" && grep -q "blocked" "$F" && grep -q "bootstrap" "$F" && echo CLAUSES_OK
python3 -c "t=open('$F').read(); import re; import sys; sys.exit(0 if all(k in t for k in ['finalize','verdict','blocked','bootstrap','recheck']) else 1)" && echo KEYS_OK
```
期待: `CLAUSES_OK` と `KEYS_OK` の両方が出る。加えて目視で、(i)〜(iv) の4分類と bootstrap 段落が本文にあること。

**うまくいかない時**:
- 既存の step 6/7 の文と新規則が二重定義になる場合は、新規則を正とし旧文を畳む(古い「partial evidence で閉じる」を無条件の正常系として残さない ── 必須走行では blocked、owner skip 時のみ partial 相当)。
- doc が長くなりすぎる場合は、(i)〜(iv) の分類を箇条書き1つに圧縮し、bootstrap 段落は3〜4文に留める。判断に要る具体(4分類・target 不編集・修正→次走行)は削らない。
- primitive の実挙動と doctrine が食い違って見えたら(例: finalize が別条件でも通る)、Phase 1 を止めて grill へ「doctrine を実挙動に合わせるか / primitive を doctrine に合わせるか」を options + 選ぶ条件で戻す。primitive 契約は Global Constraints で不変なので既定は doctrine 側を実挙動に合わせる。

---

### Phase 2: SKILL.md を reference に整合(step 0.5 / step 1 / 返り)

**対象**:
- modify: `skills/rika-chan/SKILL.md`

**Interfaces**:
- Consumes: Phase 1 が確定した4規則語(`verdict 必須` / `full cycle 先行` / `非 verdict = blocked` / `bootstrap 例外`)。`SKILL.md` の現行 anchor: step 0.5(18行目)、step 1 C0(19行目)、返りの blind-sweep 行(41行目)。
- Produces: 総合走行の実行者が、blind-sweep を verdict まで回し、非 verdict なら走行を blocked にする、という固定順の指示。

**手順**:
1. step 0.5(18行目)を書き換え: 「総合走行では既定で走る」に加え「verdict(finalize)まで完走する。init→catalog→lanes→synthesize→close→finalize を C0 と全 mutation pass の前に通し切り、その間 target を一切編集しない。finalize に到達しない閉じ方は走行を blocked にする(owner 明示 skip を除く)。詳細と非 verdict の4分類・bootstrap 例外は reference/blind-sweep.md」。既存の「拒否された evidence は迂回せず finding として返す」は残す(reject 迂回禁止は不変)。
2. step 1(19行目)の C0 前確認を強める: 現行「blind-sweep が既に init 済みか、owner が省略を明示したか」を「blind-sweep が finalize の verdict に到達済みか、owner が省略を明示したか、bootstrap 例外(target 編集要の blocker)で blocked か」に置き換える。3つのいずれでもないまま C0 を打つのは順序違反。commit 挙動そのもの(未 commit を commit・leak-check・safety commit 兼務)は一字も変えない(Global Constraints: commit モデル不変)。
3. 返りの blind-sweep 行(41行目)を置き換え: `<verdict / blocked:<reason>(非 verdict の閉じ方・must-fix) / blocked(bootstrap):<blocker>・次走行で verdict / 省略(owner 指示) / 対象外(名指しなし)>`。加えて返りの冒頭付近に1文: 総合走行の DONE は、blind-sweep が verdict か owner skip か bootstrap-blocked のいずれかでない限り名乗れない(非 verdict・非 skip は走行が blocked)。
4. step 0.5 と reference の用語が一致していることを確認(同じ4規則語を使う)。

**Acceptance**: `SKILL.md` の step 0.5・step 1・返りが、verdict 必須・full cycle 先行・非 verdict=blocked・bootstrap 例外を述べ、reference/blind-sweep.md と同じ語で整合。commit 挙動の記述は変更前と byte 単位で同一(commit 文だけ差分ゼロ)。

**Validation**:
```
cd ~/harness/agent-harness
S=skills/rika-chan/SKILL.md
grep -q "finalize" "$S" && grep -q "verdict" "$S" && grep -q "blocked" "$S" && grep -q "bootstrap" "$S" && echo SKILL_CLAUSES_OK
# commit 挙動の文が不変であること(step 1 の commit 関連語がそのまま残る)
grep -q "leak-check" "$S" && grep -q "safety commit" "$S" && echo COMMIT_UNCHANGED_MARKERS
# reference と語彙が一致
python3 -c "s=open('$S').read(); r=open('skills/rika-chan/reference/blind-sweep.md').read(); import sys; sys.exit(0 if all(k in s and k in r for k in ['verdict','blocked','bootstrap','finalize']) else 1)" && echo CONSISTENT
```
期待: `SKILL_CLAUSES_OK` / `COMMIT_UNCHANGED_MARKERS` / `CONSISTENT` の3つ。加えて `git diff skills/rika-chan/SKILL.md` を目視し、step 1 の commit 手順(commit する/leak-check/safety commit)の文言に差分が無いこと。

**うまくいかない時**:
- step 1 の書き換えで commit 挙動の文にうっかり差分が出たら、その差分だけ revert して「C0 前関門」の追記に絞る(commit モデル不変の線を割らない)。
- 41行目の返り形が長すぎて読めない場合は、blind-sweep 行は `verdict | blocked:<reason> | 省略(owner)` の3値に圧縮し、bootstrap を blocked の注記に畳む。ただし「非 verdict では DONE を名乗れない」の1文は必ず残す(これが必須ゲートの本体)。
- skill-shape パス(rika-chan 自身の step 6)がこの2 doc を「書いた直後こそ照合」の対象にするので、Phase 2 の後に skill-shape の照合を1回かけ、SKILL と reference の不整合が無いことを確かめてから settle する。

---

## 自己監査(問い木に対して)

1. 被覆: 「blind-sweep 必須・gate しない」→ Phase 1/2 の verdict 必須。「必須=verdict 完走(Q4 ii)」→ Phase 1 手順2 + Phase 2 手順3 の非 verdict=blocked。「full pipeline 実測で完走(隠れ blocker なし)」→ 計画は硬化のみで primitive 修正 phase を持たない(正しい)。「bootstrap 例外」→ Phase 1 手順3 + Phase 2 手順3。「A 不変」→ Global Constraints + Phase 2 手順2 の commit 不変。gap 無し。
2. placeholder 走査: TBD/後で/適切に/エッジケース対応、無し。各手順に対象文言と検査コマンドあり。
3. interface 整合: Phase 1 が産む4規則語(verdict 必須 / full cycle 先行 / 非 verdict = blocked / bootstrap 例外)を Phase 2 がそのまま consume。語彙一致を Phase 2 Validation の `CONSISTENT` で機械照合。
4. Constraint 束縛: commit モデル不変 → Phase 2 手順2 + Validation の `COMMIT_UNCHANGED_MARKERS`。primitive 不変 → 触る path を2 doc に限定(Global Constraints)。
5. Acceptance: 各 phase の Validation は grep/照合の expected を明記。目視項目(4分類の存在・commit 差分ゼロ)も具体。

## 渡し先

REQUIRED NEXT: `/yolo`。2 doc の整合した doctrine 編集で逐次単線(Phase 1 → Phase 2、後者は前者の語を引く)。worker pipeline は不要。main が直接編集し、Phase 2 の後に rika-chan 自身の skill-shape 照合を1回かけて settle する。
