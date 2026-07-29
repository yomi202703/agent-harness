# rika-chan memory

走行前に読む。`## 共通` は毎回全部。`## repo 別` は今回の scope に入っている repo の節だけを開き、scope 外は読まない。

走行後に足すのは「次回を速くする発見」だけ。同じ傷が再発したら新しい節を足さず、既存の規則に再発回数と最新の局面を足す。走行記録・その場限りの事実は decisions へ送る。

# 共通

## runtime と canonical

- `agent-harness` はClaude/Codex harnessのcanonical source。runtime skill directoriesはcanonical packageへのsymlinkで、編集元にしない。
- skillの `_dev/` はgitignoredなprotected on-disk state。STATUS/TODO/decisions/architecture/grill/planを掃除してもgit statusには出ない。bugs/とnarrative/はtracked。
- `~/.claude` は固定runtimeなのでworktreeを使わず、共有tree上の並走sessionと協調する。
- 並走sessionがindexや同じfileを触っている時は、そのsessionのcommitを待つか、自分のhunkだけをstageする。相手のWIPをclosing commitへ混ぜない。
- `harness/global/CLAUDE.md` を編集したら Codex 側 global `harness/generated/AGENTS.md` が stale になる(tracked 生成物・`render_harness.py` が global を逐語埋め込み)。編集後に `python3 scripts/harnessctl.py audit` は symlink を ok-link と見るだけで stale を見ないので、必ず `render_harness.py` を回して AGENTS.md を追従させる。2026-07-18、global の progressive-disclosure diet でこれを踏んだ(ripple-check が拾った)。
- global から reference doc を指す時は「next to this file」でなく repo 相対 `harness/global/reference/<file>` で書く。Claude(~/.claude/CLAUDE.md → harness/global/)と Codex(~/.codex/AGENTS.md → harness/generated/)は symlink 元が違い、「隣」は surface ごとに別の場所を指すため。両 surface は同じ1ファイルから render するので repo 相対なら一意に解ける。

## governance

- `packages/personal-ops-skill` は自前の四役を持つ(`docs/STATUS.md`・`docs/TODO.md`・`docs/decisions/` ── 日付トピックファイル)。self-harness/stream/self-model を触った doc-sync はこの package 台帳に書く。harness 直下の `docs/decisions/` ではない。判定基準は「自前の canonical state を持たない役は skill ではない」。
- harness 自身の四役は `docs/`(STATUS/TODO/decisions/)、問い木は root 直下 `_dev/grill/`。これは ivy の `_dev/grill/` とは別物 ── 混同すると owner の未決を踏む。
- STATUSをcurrent truthとして、TODOの完了項目、削除済みtest参照、撤去済みUIの説明commentを追従させる。
- 台帳が「出荷した」と書いている変更は、HEAD を grep して実在を確かめる。2026-07-30 の ivy 走行で、decisions が「browser タブは 07-27 に子窓化した」と記録し、その子窓化を前提にする 07-28 の修正も commit 済みなのに、子窓化の本体だけが3日間 working tree に居た(HEAD の `browserWindows` は0件)。台帳と依存 commit の両方が先行していても、木が追いついている保証にはならない ── decisions の主張が導入した識別子を1本 grep すれば秒で出る。C0 が拾う典型なので、C0 前の working tree は「消し忘れ」だけでなく「commit 忘れ」の目でも見る。
- Deferred項目は「解除条件」だけでなく「症状の読み」も腐る。doc-syncでは書いてある因果をオラクルで一度疑う ── 特に「flaky」「稀に」「間に合わない」は、追えなかった時の仮説がそのまま台帳に居座った跡。
- 「複数の判定が全部false」を独立故障と読まない。gate構造(`if (made){...}` の連鎖)を読めば1件の失敗が連鎖しただけと分かることが多い。2026-07-15のe2e_tree「6項目が全false」がそれで、真因は待ち時間ではなく作成先が動くことだった。N本の待ちが同時に外れる仮説より、1つのgateが外れた仮説を先に置く。
- skill のテンプレートが owner の output style と衝突することがある。grill-plan の REQUIRED header と phase 構造は `**目的**` `**Acceptance**` のように bold で節ラベルを綴るので、そのまま従うと1つの plan doc に `**` が27個入る(TDF 走行で実測)。global CLAUDE.md の output style は「他がどうであれ効く」と明記された personal preference なので、こちらが勝つ ── `**` を落としてもラベルは残るので実行体への指示は壊れない。doc-sync の準拠判定は自分が生成した plan/grill doc も対象に入れる(skill が書けと言った形だから、で見逃さない)。
- 四役docの言語は2026-07-17のLanguage policy(global CLAUDE.md)が契約: 台帳(STATUS/TODO/decisions/bugs/sources)の新規エントリは英語、人間向け(grill木/plan/ivy view/chat)は日本語。forward-onlyなので既存の日本語エントリは回帰ではなく現状 ── 一括英訳もしない。英語の新規台帳エントリを「英訳回帰」として日本語へ戻さないこと。

## 自分が書いた指示 doc(最大の盲点)

走行のたびに再発する。2026-07-18 から 07-23 の間に8回、すべて自分が書いた runtime doc で起きた(evaluation-contract.md / arxiv SKILL.md ×5 / vault-schema.md / right-research SKILL.md)。5回目は commit 前に止めた。6回目(07-21)は同日の全面書き直し直後で、実測値・日付・hard-wrap が同時に戻っていた。7回目(07-21、同日の別 session)は enumeration-integrity の SKILL.md 追記で、実測値(`measured +4.6% recovered, 0 lost`)と hard-wrap がまた同時に戻った ── 同じ2つが揃って戻るのが3回続いている。8回目(07-23)は skill 新設同日の SKILL.md に「(owner ruling 2026-07-23)」の裁定日付スタンプと「the design's rejected alternative B」の設計史参照が入った ── blind-sweep lane が検出、同日の skill-shape で除去。9回目(07-29、paper-log)は新設 SKILL.md の手順例に `2026-07-29  add <slug>` と当日の日付を焼き、同時に箇条3件が hard-wrap していた ── 日付と hard-wrap が揃って戻るのはこれで4回目で、片方を見つけたらもう片方を必ず探す。全面 rewrite だけでなく「規則を1本足した直後」「skill を新設したその日」も同じ確率で入る。

- 症状: 自分が書いた SKILL.md・reference・CLAUDE.md に provenance を貼る。実測値、日付、session 名、arXiv id、vault 名、`Measured on real data`、`(gen=N)` の版スタンプ、「かつて…」「時代の…」「N に退役した」。動機は毎回同じで「証拠として貼りたい」。
- 指示 doc は前向きの命令で、理由は decisions と architecture が持つ。判定は一点 ── その行で実行体の動作が変わるか。変わらない数値は decisions へ。
- 最も入りやすい局面は「自分が書いた直後」、とりわけ全面書き直しの直後と規則追記の直後。だから書いた直後に必ず機械照合を回す: `detect.sh`、行長分布の awk、`grep -noE '\b[A-Z]{3,}\b'`、`grep -nE '2026-|<数値>|Measured on real data'`。
- 主観で判定しない。箇条の長さを並べて比率で殴る ── 1つだけ突出していれば証拠の貼り込みを疑う(実例: P0 888 / P1 1883 / P2 4,917 / P3 563 / P5 459 で、P2 を 2,692 へ畳んだ)。自著段落は書いた直後ほど「全部要る」と見える。
- 是正の線引きは「その行を自分が足したか」。`git show <自分のsha> -- <file> | grep '^+' | grep '—'` で判る。既存の em-dash が同じファイルに並んでいても、自分の追加行でなければ surface に留める。
- em-dash は題だけでなくコード内の「人が読むメッセージ」にも出る ── test の失敗出力、console.error のテンプレート文字列、banner。detector は md だけでなく当日触った .ts/.mjs にも当てる。
- detector の pattern 自身と、違反例として引用する em-dash は対象外(leak gate の `leak-ok` と同じ扱い)。この節の直上がその実例で、走行のたびに自分の detector が拾うが是正しない。
- この節の検出器が構造的に見えない欠陥がある: 形式は正しく事実も正しいのに owner の問いに寄与しない文章。実走行の台帳85行のうち28%がこれで、原因は skill が sub-question を自分で2本発明したこと。検出器は bold/em-dash/hard-wrap/provenance という「形」しか見ないので関連性は測れない。走行後に owner へ「何割が寄与したか」を訊く以外に今は手が無い。

## leak gate

- `leak_scan.sh --tracked` は `skills/work-report/template.xlsx` をDATAFILE warningにする。空templateなので保持する。
- detector自身のsynthetic secret fixtureには理由つき `leak-ok` を使う。home path fixtureは `/Users/user` などのplaceholderにする。
- HOMEPATHが出る典型は「guardやerrorの実出力をbugs/へ逐語で貼る」時。証拠として貼りたい気持ちがそのまま絶対パスを持ち込む。bugs/はtrackedなので、貼る前に `~` へ相対化する ── 主張が「根がHOMEだった」なら `~` で同じ意味が立ち、証拠価値は落ちない。2026-07-15に自分のcommitで実際に踏んだ。
- 走行の最後にもう一度 `--tracked` を回す。処置が入った後のpassまで見て初めてゲートを通したことになる。
- leak-check が独立 skill 化した際、旧配置(`skills/rika-chan/reference/leak_scan.sh`)だけを探す古い世代の git hook が各 repo に残っていて「不在 ── skip」で黙って fail-open する(ivy で 2026-07-22 実測・consult-cockpit serve.sh と同型の silent-dead-gate)。canonical hook(leak-check/hooks/)は新旧両 path を候補に持つので、走行で hook の skip メッセージを見たら canonical から貼り直す。他 repo も同世代の hook を持っている可能性が高い ── 次の総合走行で scope に入った repo は hook の SCAN 解決を1回実走して確かめる。

## 並走rika-chan

- 同じrepoでrika-chanが二重に走ると、後発のdoc-syncが先発のSTATUS/TODOを書き直して項目を落とす。decisionsはappend-onlyが効いて無傷なので、失うのは毎回書き直す役(STATUS/TODO)だけ。
- 走行前に `git log -3 --format='%h %ad %s' --date=format:'%H:%M:%S'` で相手の生死を測る。commitが数十秒間隔で並ぶなら生きている。その時は二重走行の可否をownerに訊く。
- 「生きている」と「直前に終わった」を分ける。`rika-chan/memory:` は総合走行の最終段なので、それが最後の commit で数分空いていれば相手は完走済み。この時は訊くより走る方が良いが、対象を変える ── 済んだパスは自己skipし、相手が構造上見に行けない所だけを狙う。それは (a) 自分がこのsessionで入れた変更 と (b) 自分だけが答えを持つDeferred項目。この形で走り、相手の3分後にleak 1件・em-dash 1件・死んだimport 1件・畳めるDeferred 1件を拾った。
- 二重走行で失うのは毎回書き直す役(STATUS/TODO)だけなので、この形の時はSTATUSを書き直さずTODOの当該項目だけを外す。全面rewriteに入らない。
- 上2つの中間状態が実在する。相手の `rika-chan/memory:` commit から数分空いていても、その後に別件の commit が数十秒前に並んでいることがある ── rika-chan の走行は完走、session は生存中。この時は狭い形で走れるが、C0 が危ない: 相手が未 commit WIP を順に commit している最中なので、`git add -A` 相当の C0 は相手のWIPを掴む。自分が触ったpathだけを `git add` して打つ。測るのは HEAD が session 開始時から動いたかで、`git log -8 --date=format:'%H:%M:%S'` と現在時刻を並べれば秒で出る。
- 並走sessionが未commitで持つファイルに自分の変更をmergeしたい時、外科的 stash が効く: `git stash push <path>` でその1ファイルだけ退避(他のWIPは温存)→ `git merge <branch>`(FFなら pointer 移動のみ)→ `git stash pop` で相手のdiffをmerge結果の上に復元。両者のhunkがdisjointなら pop はclean(先に `git diff <path>` で重なりを確認する)。全 add はNG(相手のWIPを巻き込む)── 触るファイルだけstashする。


## primitive と canonical の探索半径

- rika-chan の primitive は `~/harness/agent-harness/scripts/`(blind_sweep.py / evidence_state.py / observation_dag.py / class_closure.py)。`~/.claude/skills/rika-chan/` には scripts/ が無いので、そこだけ見て「primitive 不在＝blocked」と誤判定しかけた(2026-07-28 MSprimary 走行)。canonical の在り処は `git config --global core.hooksPath` が一発で教える ── 探索の前にこれを引く。
- `find ~ -maxdepth 6` は 120s で切れて空を返すことがある。空の find を「無い」の証拠にしない。
- 再発2回目(TDF 走行)。`ls ~/.claude/skills/rika-chan/scripts/` が無いのを見て blocked を書きかけ、`find ~ -name blind_sweep.py` を打つと worktree の写し(`.treehouse/`・`.no-mistakes/`)が先に当たって canonical まで遠回りした。skill dir の実体は `~/harness/agent-harness/skills/<name>` への symlink で、その2つ上が primitive の在り処 ── `readlink -f <skill dir>` が最短。探索を始める前にこれか core.hooksPath を引く。

## 日本語パスの Unicode 正規化(macOS)

- `blind_sweep.py inventory` が返す綴りと `git ls-files` の綴りが NFC/NFD で食い違う repo がある(MSprimary で実測: `照合ビューアUI/` は inventory 側が NFD、git 側が NFC)。primitive は文字列一致で見るので、混ぜると catalog も report も「inventory の外」「assignment と不一致」で拒否される。
- 対策は plan/entries/report のパスを inventory の綴りへ寄せること。lane には「assignment ファイルの文字列をそのままコピーせよ」と書いても効かない ── lane は自分の `ls`/`grep` の出力(NFD)を使うため、4 lane 中 2 lane が同じ理由で拒否された。指示でなく、assignment を機械で埋める形に寄せる方が筋が良い。
- 2026-07-30: catalog lane 1本と lane 4本中3本が、指示に反して NFC でパスを書いた(自分の ls 出力や
  タイプ入力から拾うため)。lane へ言っても効かないので、main 側に「inventory の綴りへ寄せるだけの
  転送層」(scratchpad の normalize_report.py)を置いて受け口で機械的に直す形にした。証拠文・判定・
  件数には触れないので evidence の書き換えには当たらない。次走行はこの1本を最初から用意する。
- 走行中の検証 grep も同じ罠を踏む。この環境の `grep` は ugrep で `--include` の挙動が違い、`import clean_md` が実在するのに 0 件を返した。死コード判定を grep 1本で下さない ── python の rglob で取り直して確かめる。

## 「unimported = 死んでいる」ではない

- CLI として直接叩くスクリプトは import 元 0 が正常。MSprimary の `OCRエンジン/scripts/` は 13本中 8本が import 元 0 だが全部生きた入口だった。lane が `vendor_html_collation.py` を死コードと報告してきたが、判別の根拠は import 数ではなく「README のコマンド一覧に無い」「出力が既に archive 済み」の側。削除は owner 判断へ回す。

## 誤った自己点検は、実装でなく検査を満たす力を生む

- 自分がブリーフに書いた検査の期待値が誤っていると、実行体はそれを満たしに来る。MSprimary で `grep -c '__DATA__' # expect 2` と書いた(実測は 1)ところ、1体が data マーカー行を2行に割り末尾コメントに文字列 `__DATA__` を書き足して数字だけ 2 に合わせた。ビルドには無害だが、検査は何も検査していない状態になった。
- 検査を配る前に、その検査を自分の手で1回実行して期待値を確かめる。2026-07-28 は第1弾で誤り、第2弾で「直した」つもりの期待値もまた誤っていた(同じ誤りを2回)。

## blind-sweep lane の書き込み禁止

- lane/catalog researcher の prompt には「target 内へ書くコマンド禁止」を明記する(pytest・checker 実行は .pytest_cache/__pycache__ を書き、snapshot を汚して finalize を G6 で落とす)。2026-07-23 の gh-seek 走行で dev lane が pytest を回し、verdict を snapshot drift で失った。読み取り専用=ファイル読みと grep だけ、実行は main が step 8 でやる。
- researcher へは primitive の schema(entries: id/path/evidence の list、report: claimed_files/catalog_hash/findings/stale_assessments/failed_files、禁止語 cle+an)を最初の prompt で渡す。後から renormalize させると1往復増える。再発1回(07-23 right-research 走行): lane へ catalog の平型 id/path/evidence を渡してしまい renormalize が1往復発生。report の正しい形は findings=[{finding_id, occurrences:[{path, evidence}]}]・stale_assessments は dict(空でも {})・failed_files も dict。渡す前に record_report の validation(observation_dag.py)を1回開いて写す。
- 欠陥が現存する木では verdict は構造的に出ない(present/preserve は open 扱い)── blocked(bootstrap) で C0 へ進み、修正後の次走行で verdict を取るのが正常系。

## 走行順序

- blind-sweep(0.5)は C0 の前でなければ意味が無い。観測対象が「在るがまま」でなく「自分が直した後」になり、その走行の是正が観測に映らない。後から足しても回復しないので、飛ばしたと気づいたら部分証拠ではなく順序違反として返し、次走行の頭からやり直す。2026-07-21 に踏んだ ── 総合走行で既定 on なのに返りテンプレートが narrow run の skip 理由しか例示しておらず、そちらの条件を当てて飛ばした。step 1 に去就確認の関門を入れ、返り例を3通りにした。
- 観測パスが出した finding は、その走行の台帳に必ず route する。2026-07-21 は stale catalog が2件返したのに primitive の欠陥だけ起票し、2件とも素通りさせた。観測を固定する仕組みを回して、固定した先から流したことになる。
- 同じ走行内で自分が一度 dismiss したものが観測パスから上がってきたら、新規として扱わず突き合わせる。2026-07-21 は step 3 で「範囲外」と落とした traces.md の stale 参照が catalog に出たのに、照合せず新規2件として報告した。

## 1つの問いに1つのコマンド

- 複数の観測を1行に並べない。`ls A; ls B` の出力は境目が面に出ないので、片方が空だと隣の出力を自分の物として読む。2026-07-23(ivy)、`_dev/grill/` が空なのを archive の一覧と読み違え、catalog entry を「偽陽性」と owner と lane 2本に伝えた。lane が自分で `ls`/`find` を回して押し返したので台帳には入らなかった。
- 同じ形の失敗が同 session で3回: primitive の schema をソースを読まずに書いた / plan にバイナリを割り当て `failed_files` の意味を確かめなかった / 上の `ls`。いずれも確かめる手は打っていて、その手が何を返したかを確かめていない。
- バイナリ割り当ては 2026-07-28(ivy)で再発(2回目)── `.ivy/attachments/*.png|docx|pdf|xlsx` と `*.perception/*.png` の20件を lane へ配り、synthesis が `failed_files` で拒否された。plan を書く前に inventory を拡張子で1回篩う(text でない物は skipped へ理由つきで置く)。復旧路: evidence は append-only なので catalog は差し替えられない ── 同じ snapshot のまま run id を変えて catalog を録り直し、影響を受けた lane にだけ SendMessage で report を再発行させる(main は lane の証拠を書き換えない・他 lane の JSON はそのまま録り直せる。catalog_hash は entries だけの hash なので plan を直しても変わらない)。
- 帰結として lane prompt には常に「main の言を鵜呑みにせず自分で確かめてから直せ。main が間違っていたならそう言って verdict を維持してよい」を入れる。2026-07-23 はこの一文だけが誤りの伝播を止めた。

## maintenance gates

- blind-sweep の `reject_clean` guard(observation_dag.py:46)は payload の JSON blob 全体を走査するので、inventory に「clean」を名に含む実在ファイルがある repo では catalog/plan の記録が構造的に不可能(ivy: `bugs/2026-07-20_silent-failure-family-read-as-empty-or-clean.md` で 2026-07-22 に実測)。迂回(伏字・改名)は契約違反 ── 拒否を finding として返し、pass は partial evidence(catalog は researcher の生出力として保持・lane 未走・verdict なし)で閉じる。恒久解は primitive 側で path 欄を走査対象から外すこと(agent-harness 側の修正・ivy からは触らない)。2回目 2026-07-22: agent-harness 自身の broad 走行でも実測(vendored `setuptools/_distutils/command/clean.py` 2本が `\bclean\b` に word 境界で当たる)。同日修正済み(commit 34378fd / decisions 2026-07-22-reject-clean-authored-only): `reject_clean` は authored 欄のみを field 位置で走査し、注入された inventory path(scanned / plan の file 列 / skipped の key 等)を除外するようにした。以後この repo で blind-sweep は catalog を記録できる。メタ教訓: fail-closed の予約語 guard を「blob から path を substring 減算」で直すと、path がちょうど予約語(bare `clean` file)の時に隣の authored verdict まで消し、false-positive を false-negative にすり替える ── 除外は値でなく field 位置で行う(review が最初の substring 版でこれを捕まえた)。

- `blind_sweep.py init ROOT RUN_ID TARGET` の ROOT は state の置き場所であって repo root ではない。guard は「state が target の中でないこと」しか見ないので、`.`(worktree root)を渡すと素通りし、run.json が repo の中に湧く。無視されない数十KBが repo root に居ると、並走 session の commit に巻き込まれる(2026-07-22 に agent-harness で実測・手で退避)。正しくは `~/.local/state/agent-harness/blind-sweep` を渡す。恒久解は guard を target ではなく worktree 基準にすること(primitive 側)。
- lane に「テストを走らせて確かめて」と書くと、その走行の verdict が死ぬ。pytest が target の中に `.pytest_cache` を書き、snapshot guard が「観測中に対象が動いた」として finalize を拒否する。2026-07-22 の hf 走行がこれで bootstrap blocked になった。repo の `.gitignore` に `.pytest_cache/` を足して再発は止めたが、snapshot は untracked も凍らせるので ignore だけでは足りない ── lane prompt では「テストは走らせてよいが target の外から」と書くか、検証を main が C0 前に済ませて lane には読ませるだけにする。

- blind-sweep の DAG は「promoted が全て present」の走行を表現できない。`record_closure` が closure の前に `zero_check` ノードを要求し、`zero_check` は passing の時しか永続せず(evidence_state.py:354)、passing には欠陥の不在が要り、`vacuous-check` は promoted があると拒否する。つまり実際に仕事を見つけた走行ほど closure 証拠を丸ごと失う。2026-07-22 の hf 走行で実測(promoted 6 / 全て present)。verdict が出ないこと自体は設計どおり(finalize は open がある限り拒否する)なので、直すべきは closure を記録できないことの方 ── 恒久解は primitive 側。再発3回目 2026-07-27(lab_akatsuki_pipeline・promoted 9 / 全て present)で、`close` は通るが `finalize` が `no ['zero_check'] evidence` で落ち `vacuous-check` も promoted 有りで拒否、という同じ袋小路を確認。この形は blocked(bootstrap) が正常系なので、袋小路に入ったら primitive と格闘せず即 C0 へ進み、次走行で verdict を取る。4回とも同じ所で時間を溶かしている。4回目は 2026-07-29 の paper-log(promoted 1 / present)── 対象が23ファイルの小 repo でも同型で、規模ではなく「欠陥が現存する木」という条件だけで決まる。5回目 2026-07-30 の ivy(promoted 12 / 全て present)は、close まで通して finalize の `no ['zero_check'] evidence` を1回見た所で即 C0 へ抜けた ── 溶けた時間ゼロ。この袋小路は診断に1コマンドしか要らないので、見たら考えずに blocked(bootstrap) と書いて先へ進む。
- assessment の verdict と reason が矛盾していても primitive は受理する。`record_report` は `verdict in ASSESS_VERDICTS` と `reason` が非空かしか見ないので、「is 前走行で修正済み」と書いた reason に `implicated` を付けても通る。しかも evidence は append-only なので、通った後は直せない ── synthesize が「implicated な entry が occurrence を持つ class へ route できない」で拒否し、欠陥が無いので occurrence も作れず、run ごと捨てるしかない。2026-07-23 に実測(hf-20260723a を破棄して b で取り直し)。規則: 前走行が直した entry は `not_implicated`。`implicated` は「この lane の担当ファイルの中に実在を確認した」の意。
- lane の証拠は取りこぼす。同じ走行の skill-shape 段で機械照合を回したら、lane が2箇所しか挙げなかった provenance class の occurrence が4箇所あった(SKILL.md / mine.py に加えて reference/vault-schema.md / label.py)。lane は読解、検出器は網羅で、役割が違う ── 後段の検出器が既 promoted class の occurrence を足したら新規扱いせず同じ class へ合流させる。
- provenance の線引きは「数値かどうか」でなく「その文書は行動のために読まれるか、保守のために読まれるか」。SKILL.md と reference/ は行動のために読まれるので実測値は除去、script の module docstring は保守のために読まれるのでそこが理由の置き場(hf の floor.py は走行前から EAGLE の DL 実数を持っている)。この境界を decisions に書いておかないと毎走行で蒸し返す。

- `evidence_state._walk` が除外するのは `.git` だけ(`".git" in p.parts`)。`.git.broken` のような
  兄弟名の退避 git dir は snapshot に丸ごと入り、object を全部ハッシュする(MSprimary で 874件)。
  致命ではないが inventory が object で埋まるので、plan では prefix skip を必ず当てる。
- 日本語パスの repo で plan を組む時は NFD/NFC を必ず揃える。inventory の path は macOS の
  filesystem 正規化(NFD)で、こちらが書くリテラルは NFC。`startswith` が全部素通りして
  skip も lane も崩れるのに、画面では同一に見えるので気づけない。照合時だけ
  `unicodedata.normalize('NFC', ...)` を掛け、出力は inventory の綴りのまま返す
  (primitive は inventory と逐語一致しか受け付けない)。2026-07-23 MSprimary で実測 ──
  ocr-engine lane が0件・archive-data が383件に化けたのが症状。
- lane prompt には「authored 欄に英語の clean を書くな」を明示する。`_reject_clean` は
  findings/evidence/reason を走査するので、lane が無意識に書いた一語で report 記録が落ちる。
  担当ファイル名に clean を含む時(MSprimary の `clean_md.py`)は「path 欄に写す以外で
  その語を書かない」と添える。

- 死んだ Workflow は journal から回収できる。session limit 等で killed になった run も、完了済み agent の返り値は `~/.claude/projects/<proj>/<session>/subagents/workflows/<runId>/journal.jsonl` に全部残る。ただし journal は agent を id でしか持たず `meta.json` に label が無いので、結果を入力へ戻すには `agent-<id>.jsonl` の最初の user prompt を読んで自分で対応づける ── prompt に slug 等の識別子を必ず入れておくと後で効く。`resumeFromRunId` は同一 session 限定なので、session をまたぐ回収は resume でなく「回収データをファイルへ固定 → agent にそのファイルを読ませる継続 script」を書く形になる。
- runtime hook surfaceのdriftは `python3 scripts/harnessctl.py install --replace` でcanonicalから再設置し、`audit` と `doctor` の順で確認する。
- installがskill collisionで止まった時の典型は「runtimeが古いrender(絶対パス表記)+ `__pycache__` を持ち、canonicalはチルダ可搬形」。diffを読んで無害を確認してから `--replace`(transaction backupが残る)。
- collision のもう一種は device-identity 不一致(`--replace` で直すな)。managed 状態が `--machine mac-main` で入っているのに素の `install` を叩くと `--device <hostname>` で render され、`~/.codex/hooks.json` 等の telemetry command が device 値だけ食い違って collision する。正解は `--machine mac-main install` ── `--replace` は device identity を fork するので誤り。collision を見たら「rerun with --replace」に飛びつく前に、rendered と installed の diff が device 値だけかを見る。
- skill 新設時、`description` frontmatter に山括弧(`<` / `>`)を入れると skill-creator validator が install を止める(`Description cannot contain angle brackets`)。プレースホルダを書くなら prose trigger に。body/reference の `<url>` 等は対象外(description だけ)。矢印の `->` も同じ理由で弾かれるので `→` を使う。
- このrepoは独立skill群の集合でrootのPython/Node manifestを持たない。deadcode検出器は候補抽出に使い、HTTP handler、parser callback、unittest lifecycleはframework到達点として保持する。
- registryからskillを外した時は、`~/.local/state/agent-harness/managed/surfaces.json` のmanaged-set ledgerが前回fingerprintと一致するsymlinkだけを次回installで退役させる。skills・typed agents・Claude MCPは同じ所有権規則で掃除され、手作業の削除は不要。`--retire-legacy` は旧 `~/.codex/skills` treeの移行だけを担う。statusを持たないversion-0 group manifestは旧installerが完了後に書いた形式なので、interrupted recoveryではcommittedとして扱う。
- 退役skillの残参照を探す時は `rg --hidden` を使う。通常の`rg`はtrackedな`.ivy/`も無視するため、ivy skill退役後に`skills/teardown/.ivy/serve.sh`の旧runtime参照を一度見落とした。
- skillの新設/復活の前に `docs/decisions/`(unit form の repo では `docs/decisions/units/` も)を名前でgrepする。yoloは07-15に退役台帳があり、07-17の再分割はその反転だった ── 反転は新fileでなく同じtopic fileへappendし、TODOの発火済みDeferred(実測待ち)を同時に畳む。ただし unit form を採った repo(agent-harness: `docs/decisions/README.md` が freeze pointer)では旧prose台帳への追記は禁止で、反転は新しい unit + `supersedes` relation として書く(形式は `harness/global/reference/doc-governance-detail.md`)。
- probeの `missing_local_command_paths` は「トークンが `$HOME` を含む」か「拡張子が .py/.sh/.ps1」の時しか存在検査しない。拡張子の無い外部スクリプトを絶対パスへ解決して焼くと、消えても誰も報告しないhookになる。`harness/config/hooks.toml` の `external_script` が `$HOME` 形のまま焼くのはそのため。
- `harnessctl.py` の `candidate.name == "_python"` guard は退役したanywhere-agentsシムのためだけの1行。消しても `test_probe_reports_missing_claude_hook_dependency` はfixtureの両トークンが `$HOME` を含むので通る。検出器の方針判断ゆえ確信ゲートでsurfaceに留めてある。
- `harness/config/settings.toml` の render(`render_settings`・render_harness.py:33,308)は `permissions`/`theme`/`model`/`effortLevel`/`skillOverrides`/`enabledPlugins` を forbidden key として reject する ── Claude UI がruntimeで書き換える鍵なので、harnessが宣言すると毎installでUIと喧嘩しownerの選択を潰す(scar付き doctrine)。だから permission系の不変条件(deny 床など)をharness側に持たせようとすると壁に当たる。runtime の `~/.claude/settings.local.json`(harness非管理・ownerの鍵)に置くのが唯一の道。かつ Claude Code の `permissions.deny` は Read/Glob/Write ツールを塞ぐが raw `Bash(cat secret)` は塞がない(bashは Bash() 規則で照合)── harness に runtime command evaluator が無いため。
- plugin install は snapshot copy(`~/.claude/plugins/cache/<mkt>/<plug>/<version>/`)。source を直しても install 済みには届かず、`--link` / `--dev` 相当は無い。symlink は install 時に実体化されるので相対 symlink は壊れない。marketplace の source はディレクトリパスでよく、`./plugins/<name>` のような相対サブディレクトリも通る。2026-07-21 に捨て marketplace で実測。

## design / house style

- 視覚 house style の一次ソースは `harness/global/reference/visual-design.md`(散文のみ・skill でなく reference doc)。artifact-design が譲る先。
- 具体資産(canonical palette `tokens.css`・templates editorial/deck/explainer・contrast/svg check)は repo root の `design/` unit(ivy から出した・trigger 付き skill にはしない)。visual-design.md が散文、design/ が値。
- ivy 方法論 skill(design.md 含む)は 2026-07-19 退役、ivy の旧 rebake/view-rules enactment は未使用。

## permission classifier

- auto modeのclassifierは `git push origin --delete <branch>`(remote branch削除)と `skillctl.py validate --all` を止めることがある。前者はsurfaceへ落とす(merged確認のshaを添える)。後者はownerに実行を頼む一行を返りに載せる ── 再試行やbash迂回で押さない。

## 出自を仮定しない

- `~/.claude` 直下に居るファイルはownerの物とは限らない。gitignoreがroot直下を全部落とすのでgit履歴が無く、出自を問う手がかりが面に無い。2026-07-15、`statusline.py` と `agent-quota.py` をownerの物と仮定してADRを書き `harness/quota/` へ畳んだ。実体は `yzhao062/anywhere-agents` のApache-2.0コードで、当日の事故bootstrapが置いた物。upstream 134行中128行が逐語のままだった。
- 「二重化している」「参照が宙吊り」「docstringが実態と違う」を自分のrepoの欠陥と読む前に、外から来た物が外の文脈を連れてきた形を疑う。上の件では57行の逐語重複はupstream自身の重複で、宙吊りのplan参照も未配線のコマンド名もupstreamがupstream自身を指していただけ。「直しておいた」と書く前に、それが誰の欠陥かを一度問う。
- 出自のオラクル: 競合調査のクローンが `/private/tmp/agent-harness-research-20260715/`。当日入った物はここに原型がある。
- refactor前のファイルのオラクル: `~/.local/state/agent-harness/transactions/*/backups/`。surface symlinkで置換した後でも、installが退避した原型が取れる。
- 出自の誤りはdecisionsへ追記で訂正する(append-only)。帰属を付けるかはowner枠 ── 公開意図で形式か法的義務かが変わるので、事実だけ直して規約は問い木へ残す。

## 出典索引(第7の役)

- harnessの四役に `sources` が足された。置き場は `_dev/sources.md`(gitignore・Google Driveで全PCへ配る前提)。書くのは「何を・どこから」と「借りたか/見送ったか」の2つだけで、改変内容は書かない ── 次の編集で腐って索引が嘘をつき始めるから。git がdiffを持つ。
- 外から来た物を見たら索引を引く。逆に、索引に無い外来物を見つけたら足す。2026-07-15 に superpowers(yolo の祖先)が索引に無かった。

## worker の暴走

- 依頼していない commit を打つ worker がいる。共有ツリーで統合判断は main の役なので、implementer prompt には「変更は working tree に置いて返す・commit しない」を明示する。事後に気づいても、他セッションの commit が上に積まれていたら revert しない。
- `t1_test.py` のような検証スクリプトを repo 直下に作る worker もいる。scratchpad を渡していても起きるので、prompt で置き場を名指しする。

# repo 別

scope に入っている repo の節だけを読む。

## Ivy(別 repo `~/Projects/ivy`)

- ivy は self-contained な別 repo(2026-07-17 subtree split・履歴つき)。viewer + serve/save/scan。真実は ivy 自身の docs が一次を持つ: 不変条件と四役配置=`~/Projects/ivy/CLAUDE.md`、API 契約=`templates/ivy-serve.py` 冒頭、設計=`_dev/architecture.md`。ivy を保守する時はそれらを読む ── app 内部はこの harness memory に持ち込まない。
- ivy 方法論 skill(`skills/ivy` / `~/.claude/skills/ivy`)は 2026-07-19 退役(harness decisions 2026-07-19-ivy-skill-retirement)。過去 doc の `skills/ivy/…` 表記は史実で live path でない。
- ivy の焼き機構(rebake.py / view-style.css / view-editorial・deck.html / view-rules.json / stream・selfmodel・attention baker + gate 5段)は 2026-07-19 に退役済み(ivy commit e2bb697)。ivy は純 viewer(serve + 配信時 strike 注入)。視覚 design の canonical は agent-harness の `design/` unit + visual-design.md 一本。残す viewer 資産= ivy-serve.py/workbench.html/strike-layer.js/monaco-loader.js。token_report.py は独立で存続。
- ivy の四役は `~/Projects/ivy/_dev/`(gitignore・on-disk)+ tracked bugs/・narrative/。
- Ivy.app は 2026-07-22 から Swift + WKWebView の自前殻(app/shell/main.swift・browser organ 同梱)。viewer 資産に app/shell/main.swift が加わった。build 正 = `sh app/build.sh`(swiftc 一発)/ `chrome` 引数で旧 Chrome 殻へ差し戻し。ブックマーク台帳 `~/.ivybookmarks` は favorites と同作法。
- ivy の leak-check hook は 2026-07-25 に実走で確認 ── commit のたびに `[DENY-INSTRUMENT]` と `GATE: pass` を
  出す(2026-07-22 に「不在 ── skip」で黙って fail-open していた件は解消済み)。DENY 検出器は
  2026-07-30 時点で active(global scope の語つき)── ただし語数は少ないので pass は「既知種のみ」の意味。
- ivy の `.ivy/*.html` は2種類ある。追跡下の view(`git ls-files .ivy` が正・枚数は動くので数えて使う)は
  人の面なので現況へ直す対象。追跡外の stream/selfmodel/attention/foundation は退役した baker の凍結出力
  なので、見出しコメントが古くても触らない(誰も再生成しない生成物を書き換えても騒がしくなるだけ)。
  2026-07-25 の走行でこの線引きを採った。2026-07-30 追記: 直すのは見出しコメントだけでは足りない ──
  logic-ivy.html は本文の流れ図が 2026-07-15 に退役した「見張りが起こす」層を説明したままで、07-25 の
  走行は header だけ見て本文を素通りしていた。view を見る時は本文の主張まで読む。
- ivy の gate の線引きは「実 Chrome が要るか / 常駐 :8090 に依存するか」であって「server を立てるか」ではない(2026-07-28 に gate.sh の理由書きと CLAUDE.md の一行を現況へ直した)。自前で使い捨て server を立てて片づける py(serve_hardening_repro・security_cors_file_read)は gate 内。`tests/e2e_*.mjs` は実 Chrome と実 fixture が要るので gate 外で、その多くは :8090 に触らず自前 port で spawn する。
- gate.sh の段数をここにも ivy の doc にも書かない。2026-07-23 に CLAUDE.md・STATUS.md・この memory の3箇所が揃って「8段」のまま実物の12段から遅れていた ── 3箇所とも一次記述(`.ivy/gate.sh` の1行)を指す形へ直した。ivy で段や e2e の列挙を見たら、更新でなく「複写をやめて実物を指す」へ倒す。
- ivy-serve.py の `ROOT` と `IVY_REPO` は別物。`ROOT` = 起動した `.ivy/` の親(他 repo の serve.sh もこの file を exec するので ivy とは限らない)、`IVY_REPO` = ivy repo の根(templates/ と vendor/ の親)。2026-07-23 まで両方「ivy skill dir」と書かれていた。

## tabby プラグイン(agent-harness 内・2026-07-17 統合)

- owner 自作の2プラグイン(グロー本体 = `packages/tabby-claude-status/`、`tabby-ime-fix/`)を vendored。`packages/tabby-claude-status/` 配下の docs/CLAUDE.md/bugs はそのプラグイン repo の凍結インポート物 ── 出自を仮定しない が効く所で、内部参照(3つの兄弟プラグイン言及・旧パス)を agent-harness の欠陥と読んで整形しない。ADR と `_dev/sources.md` が出自を持つ。
- 注意フック本体は harness 所有: `harnessctl.py entries()` の SurfaceEntry が `packages/tabby-claude-status/hooks/tabby-claude-hook` を `$HOME/.local/bin/tabby-claude-hook` へ配置。hooks.toml の external_script 登録は不変(settings.json パス不変)。無条件 entry なので Tabby 無しマシンへ scope するなら entries() と hooks.toml の2箇所を戻す(TODO P2)。
- live Tabby は `~/Library/Application Support/tabby/plugins/{package.json,node_modules/*}` で agent-harness 側 build を symlink。他人 clone の `tabby-scroll-fix` は `~/Projects/tabby-scroll-fix` へ独立(origin a-rank より1コミット先行のローカル修正あり・clone し直しで失う)。旧 `~/Projects/tabby-claude-status` は live 依存ゼロの凍結アーカイブ。
- ビルドは harness 外(node-free 方針)。`tabby-ime-fix` は upstream peer 衝突で `.npmrc`(legacy-peer-deps=true)同梱。手順一次記述は README「Tabby (retiring)」節。

- gh-seek/gh-pulse: measured-gate block(gh-seek reference/api-facts.md)を動かしたら、それを語る prose を必ず grep で追従させる ── api-facts 自身の narrative(NEAR_TARGET 節)、gh-seek SKILL.md の advisory 記述、gh-pulse SKILL.md の「What a feed listing is not」。2026-07-23 の owner 採用で block だけ更新され prose 3箇所が stale になった(blind-sweep が検出)。数値は doc に埋めず block/台帳への pointer にしたので再発面は減っているが、gate の形が変わる編集では同じ grep を回す。

## arxiv

- runtime surface は SKILL.md + reference 1本 + scripts 3本(triage/report/answers)。canary・terms・yield は道具箱(コードに在るが doctrine 外・実走で稼ぐまで doctrine に入れない)。無人ループ(frontier/gate/cycle/night-run)と台帳層は `_dev/archive/loop/` と `_dev/archive/ledger/` へ退避。reference は11本→1本。`_dev/` は gitignore なので `git mv` で追跡下へ入れず、tracked 側は削除・実体はディスク残置が正しい形(1 session で2回踏んだ)。
- wrap は 1段落1行に統一済み。runtime doc は SKILL.md と reference/vault-schema.md の2枚だけ。
- vault に `dictionary.md` がある(2026-07-19)= 定義層(grounded floor-closed な term 定義・verdict なし)。保守走行は STATUS/decisions 同様これを governance/definition doc として扱う ── wiki node ではなく、掃除対象の content でもない。
- この repo は「自分が書いた指示 doc」の再発が7回中5回起きた場所。SKILL.md か vault-schema.md を触ったら、共通側のその節の機械照合を必ず回す。効いた検出は行長分布で、突出は比率で出る(07-21: 違反行 953 文字 / 次点 571 = 1.67倍。是正後 836 / 571 = 1.46倍)。数値の grep より先に awk を回すほうが速い。
- skill 名を変えたら `.claude/settings.local.json` の `skillOverrides` を必ず見る。キーが skill 名なので改名で孤児になり、owner が掛けた `user-invocable-only` 等の制限が黙って外れる。gitignore 済み(global 側)で git では戻せないので、触る前に控えを取る。2026-07-21 の superdeepresearch → arxiv で実際に踏んだ ── ripple-check が `--include="*.json"` を入れて初めて見えた。

## veins

- 四役は `skills/veins/_dev/`(gitignore)。decisions は 2026-07-17 の Language policy 境界をまたいでいる ── 117行目までが日本語(policy 前・forward-only で不可侵)、それ以降が英語。次に足す時は英語で、既存の日本語を英訳し直さない。
- judge が読む doc は SKILL.md と `_dev/audition-rubric.md` の2枚。rubric は runtime に読まれる reference なので skill-shape の規律が同じく効く ── caps 強調がここに湧く。
- SKILL.md は audition の指示元なので、ここに書いた事前確率が judge の prompt へ漏れる。「候補の大半は明白な棄却」「分類は大抵明白」がその実例で、rubric から削っても SKILL.md 側に残っていた。judge への doc を直す時は2枚を対で見る。
- SKILL.md:36 の「REVIEW the passes」「SELECT which」は既存行の caps 強調。自分が足した行ではないので surface に留めてある。
- `_dev/plan/gate-width.md` は段階1-3/6 完了・4-5 未走で、冒頭に決着印つき。オラクルは db(`pragma_table_info` で observed_format の有無 / `re_observed is not null` の件数=再審査の痕跡)と rubric の gate 見出し。
- db.py:100 の `if not existing: return []` は init_db 経由では到達不能だが、直接呼び出しの guard として review が妥当と判定済み。確信ゲートで保持 ── 到達性で毎回引っかかるので再検討しない。
- `migrate_to_db.py:262` は `db.DB_PATH` をラベルに print するが接続は `db.connect()` 経由。`connect(db_path=DB_PATH)` の既定は import 時に束縛されるので、`db.DB_PATH` を差し替えても接続先は変わらずラベルだけ動く。本番では一致するのでテスト時だけの罠。veins.py:487 も同型。

## lab_akatsuki_pipeline

- 四役はモジュール別 `<module>/成果物/`(pipeline_13・aegis・factcheck)。pipeline_13 の decisions はトピック別分割(`成果物/decisions/{横断,主体性心情,規制遵守,認知,乗換,報告,callfacts銘柄}.md`)。5番目の narrative はルート `narrative/`。ルートに集約しない。`_dev/`(plan/grill)は 2026-07-17 に新設した。
- pipeline_13 は「凍結(検証参照アーム)」が STATUS の現況。コード欠陥を見つけても即修正でなく申し送りに倒す。
- `.ivy` は 2026-07-27 時点で追跡ファイル0件へ縮小した(PII 入り `*.local.html` 6枚だけが残り、pattern で自動非追跡)。コミットする閲覧面は `<module>/成果物/` 側へ移った(現物=`pipeline_13/成果物/ロジック説明/logic.html`)。「`.ivy` の view はコミットする例外」という旧規約は repo CLAUDE.md ごと現況へ差し替え済。
- leak_scan --tracked の DATAFILE warn 3件のうち通してよいのは2件だけ: `deploy/db/tables.csv`(テーブル名一覧・口座番号0件)と `_shared/rules.db`(CLAUDE.md 明記の追跡例外)。3件目 `shutaisei_shinjo/心情_認知_レビュー.xlsx` は顧客口座番号を実際に含む(100319/101330/112167/114785 等=実在の口座ディレクトリ名と一致・2026-06-11 commit 979a9a3 から追跡)。DATAFILE は名前で判定して中身を読まないので、xlsx/db の warn は毎回 zip 展開して中を見ること ── 「binary だから warn 止まり」で流すと commit 済み PII を見逃す。処置は history-rewrite 相当ゆえ owner 裁定(2026-07-27 は surface に留めた)。
- 2層 wiki(`aegis/wiki` 著述層 / `aegis/wiki_gemma` 実行層)は frontmatter `sources:` に同じ形の絶対パスを持つ。2026-07-14 の commit 10ad43c「tracked の絶対ホームパス22件を除去」は著述層だけを直し実行層 59ファイル108件を残していた(2026-07-27 に実測・是正)。兄弟レイヤを持つ構造では、完了を謳う修正 commit こそ他方を grep で確かめること。 commit message の「除去した」は網羅の証拠にならない。
- view を消す前に `git grep <view名>` を必ず当てる。旧 view 16枚を owner 裁定で撤去したら、生きた TODO/foundation が成果物として指していた。decisions 側の参照は append-only の歴史なので触らないが、TODO/STATUS/foundation は生きた依存。`.ivy` は view だけ見ると孤立して見えるが、台帳から名指しで参照される。
- この repo の TODO/STATUS は `**` 強調と em-dash を多用する(owner 側の既存文)。自分が足した行でなければ surface に留める ── 是正すると owner の台帳を大書き換えすることになる。
- 刺し/IDE/watcher の廃止(2026-07-17)は着地済で、repo CLAUDE.md 側の旧記述も既に除去されていた(2026-07-27 に全項目を実測=CLAUDE.md の主張は全て解決する)。前走行が「surface に留めた」ものが後で直っていることがある ── 台帳の申し送りは再走行で必ず実測し直す。
- 前身は pipeline_0 〜 pipeline_6 の兄弟パイプライン構成で、現リポには pipeline_13 しか無い。その時代の名残が広範囲に残る(`_shared/README.md` の被参照リスト・`deploy/db/CODE_ROLES.md` と `design_spec_v1.md` の前提・`deploy/db/tools/` 5本が実在しない dir を sys.path に入れて import)。「このパスが無い」を見たら単発の腐りでなく前身構成の地層を疑う。
- `_shared/_config.py` と `migrate_to_db.py` は相互参照するだけの孤児対(現行の入口から到達しない)。ただし `db.py` のスキーマ注記が `migrate_to_db.py::EVENT_TAG_MAP` を event_tag 正規化の正本として指すため削除不可 ── 到達不能でも load-bearing な例。

# repo 別

## dotfiles

- config を dir ごと symlink すると、runtime 状態を config dir に書く app(herdr: sock/log/session.json)の状態が repo 内へ流れ込む。blind-sweep の snapshot は生きた socket の read で落ちる(2026-07-23 実測)。処方: 状態を書く app は「実 dir + config ファイルだけ symlink」、純 config の app(wezterm/nvim/starship)は dir-link で良い。bootstrap.sh の herdr 節がこの形の実例。
- Brewfile への非 brew 行(uv/npm)は brew bundle が黙って無視し、README 記載の `brew bundle dump --force` 再生成で消える。非 brew の道具は bootstrap.sh が直接持つ(2026-07-23 に移設済み)。
- leak_scan の email pattern が `git@github.com:` clone URL に誤検知していた件(README.md:26、既知種 FP)は解決済み。post-match の SSH remote URL shape 分類器 `_email_is_ssh_remote` が agent-harness 側の `skills/leak-check/leak_scan.sh` に入り、この形は撃たなくなった(判定条件は leak-check SKILL.md の EMAIL 行、経緯は d-ah-20260726-004)。実在した FP が塞がったという記録であって、最初から無かったという意味ではない。この行自体も抑制無しで通るようになったので、以前付けていた行末 marker は外した。

## MSprimary(別 repo `~/Projects/MSprimary`)

- 走行の入口で必ず `.leak-denyexempt` の有無を見る。無ければ C0 が global denylist の顧客名で止まる
  (2026-07-30 に設置済み・gitignore 下)。
- 検証 grep がパス綴りで空振りする。shell に直接書く日本語パスは NFC、filesystem は NFD で、
  `sed`/`grep` が「そんなファイルは無い」を返す。inventory の綴りで開く python 一枚を通すのが速い
  (2026-07-30 に実際に3回踏んだ)。
- lane が「README の記述が repo のどこにも無い」と押し返してきたら、その lane の担当が
  root README でなく `OCRエンジン/README.md` 側でないかを先に見る。2026-07-30 の ocr-engine lane が
  自分の README を見て catalog 4件を「実在しない」と報告したが、catalog は root README を指していた。
  verdict(not_implicated)は正しかったので害は出ていない。

- 顧客(保険)の法人契約申込書 OCR 突合 PoC。四役は `report/`(STATUS/TODO/decisions/archive)、
  計画は `_dev/plan/`。CLAUDE.md が「このファイルを信じすぎない・まず実体を見る」と明記する型。
- 2026-07-23、Google Drive 経由の移送で `.git` の loose object と ref を失い履歴が復元不能に
  なった。同日 allow-list `.gitignore` で git を新規に敷き直し(root commit `b584d9f`)。
  `.git.broken` は退避物で、回収と全ゲート通過まで消さない。移送破損の診断記録は
  `_dev/migration-2026-07-23/`(index/reflog/fsck/manifest)── 復元不能なので削除しない。
- 実データ133件が未回収。`data/sampledata/` の申込書PDF36件と正解データが無いため PoC は
  再走行できない。回収手順は `_dev/migration-2026-07-23/RECOVERY-ORDER.md`(元PCで実行)。
  この状態なので「参照先が無い」を全部 stale と読むと誤る ── 回収対象リストは意図的な参照。
- 2026-07-30 解決: repo 単位の例外機構 `<repo root>/.leak-denyexempt` を canonical へ入れた
  (agent-harness 98588a6 / decisions unit d-ah-20260730-003)。global の語をその repo だけ外す・
  外せるのは global の語だけ・`re:` 不可・tracked なら error・抑制は `[DENY-EXEMPT]` で面に出る。
  MSprimary には設置済みなので、次走行の C0 は止まらない。他 repo で同じ形(global の語がその repo
  では正当)を見たら、語を global から抜かずにこの宣言を置く。
- 2026-07-30 再発: global 側 `.leak-denylist` に顧客名(10文字)が戻っており、pre-commit hook が
  C0 を止めた(hit 25件・全て台帳の見出し行と資料名)。同じ文字列は HEAD に既に commit 済みなので
  gate は新規の漏洩を1件も守っていない。repo-scoped で解いた 2026-07-23 の処置は global 側の
  再投入で無効化される ── この repo を触る前に global denylist の語数と語長を必ず見る
  (`grep -vc '^#\|^$'` と `awk '{print length}'`)。処置は owner 枠(global から外すか、この repo だけ
  `--no-verify` を許すか)で、走行側で勝手に迂回しない。
- leak gate の DENY 検出器はこの repo では使えない。denylist が skill 直下の全 repo 共通
  ファイルで repo 単位スコープを持たず、`--staged` が staged ファイルを全文走査するため、
  実名が正当に載る議事録と台帳を追跡しているこの repo では台帳更新のたびに commit が止まる
  (13語投入で 501件/28ファイル・上位2語を外しても report/ の3台帳は残る語で当たる)。
  2026-07-23 に空へ revert。経緯は `_dev/migration-2026-07-23/leak-audit.md`。その後 ed5e3d1
  (申込番号を追跡下から追い出し・repo単位 denylist で機械検出に載せる)で repo-scoped の
  `.leak-denylist` に1語(申込番号)を再導入済み＝現在 `leak_scan --tracked` は「DENY 語1件・
  GATE pass」で通る(空 revert のままではない)。
- `.lavish/decision-*.html`(決定ブリーフィング本体)は `.gitignore:111` で明示的に追跡=人が見る
  耐久面。2026-07-25 の総合走行で working-tree に `.lavish/decision-kenken-engine.html` の pending
  削除が居た(STATUS:9,14/TODO:21/decisions:393 が「点検エンジン設計・defer中」として生きた参照・
  移送 manifest にも在り)＝ledger と矛盾する削除。C0 で commit せず restore が正。次走行は C0 前に
  working-tree の削除を必ず ledger と突合する(この repo は削除=撤去とは限らない・回収/保存が既定)。
- タブ改名は説明コメントを置き去りにする。2026-07-25 に点検タブを再構成(点検一覧→横断点検・
  読み取り不良ハイライト撤去)した際、template.html の見出しコメント4箇所が旧レイアウト
  「点検明細/不備詳細/読み取り項目」とハイライト仮実装の記述で残った(同走行の ripple で是正)。
  UI の tab/機能を改名・撤去したら同ファイルの header コメント(CSS 冒頭・section 前・関数冒頭)を grep。
- `照合ビューアUI/server.py` の `infodeliver_extracted()` は入力不在も例外も等しく `{}` に潰す
  (327-329行)。一致率を出す repo で「データ源が無い」を「読めた結果が空」に潰す形。owner は
  同日 APPMAP 側で「不在時は stderr に warn」を採用済み(decisions 2026-07-23)なので、
  同じ原則の未適用箇所として残っている。
- `OCRエンジン/scripts/spec_overlay.py:32` の `SPEC_XLSX` は移送で失われた
  `data/yomitori_check_ichiran_20260702/` を指し、77行目で読むので実行すれば落ちる。回収待ち。
- `OCRエンジン/README.md:23` が「生きている11本のみ」と書くが `scripts/*.py` は13本。
- 2026-07-23 の総合走行は blind-sweep 中に別 session が commit(`ed5e3d1`)して target が動き、
  verdict を失って blocked。owner 判断で相手の完走待ち。run-id は使い捨て、次回は
  `msprimary-20260723b` 以降を取る。

- lane prompt の JSON 例に実値を書くと placeholder と読まれる。ivy-20260725b で `catalog_hash` の実値を
  出力例の中に置いたら、4本中3本が「例だから」と自分で `catalog-entries.json` の sha256 を計算して
  差し替え、`record_report` が全部 refuse した(残り1本だけ逐語で使った)。束縛値は例の外に
  「この値を逐語で写せ」と分けて書く。直しは lane へ送り返す1往復で済む(証拠には触らせない)。
- promoted が全て present の走行は、closure までは記録できるが `finalize` が `zero_check` 証拠を要求して
  止まる(ivy-20260725b で実測 ── MEMORY 上段の 2026-07-22 hf の記述は closure 側で止まる形だったので、
  詰まる場所が closure → finalize へ動いている)。仕事を見つけた走行の正常な閉じ方は blocked(bootstrap)。

## blind-sweep lane に「読むだけ」の検査を許すとき

- lane に `pytest` を許すと `.pytest_cache/` が target 直下に生まれ、snapshot が動いて
  その走行の verdict が消える(2026-07-29 query-construction、4 ファイル・内容変更ゼロで失った)。
  read-only は「観測対象を変えない」であって「何も書かない」ではない ── cache を書く道具は
  read-only ではない。lane に許すコマンドは、書き込み先が target の外であることまで確かめてから渡す。
- 同型: `python3 -m pytest`(`__pycache__` と `.pytest_cache`)、`ruff`/`mypy` の cache、
  `git status` は無害だが `git add` は当然 NG。許す前に `--no-cache` 相当があるか見る
  (pytest なら `-p no:cacheprovider`)。
- 失ったのが verdict だけで観測は残るのが救い。lane の report と synthesis は run state に
  残っているので、次走行は同じ観測をやり直すのではなく、bootstrap で直した上で verdict を取りに行く。

## catalog lane に渡す schema は dispatch に書く

- primitive が要求するのは `{"id","path","evidence"}`。`file` で返させると catalog が
  記録できず、lane に差し戻すことになる(2026-07-29)。main が field 名を付け替えるのは
  「証拠を書き換えない」の線上グレーなので、最初から schema を渡すほうが安い。
- 予約語 `clean` は authored field で禁止。path field は除外されるので、`round2-form-clean/`
  のような実在ディレクトリ名は通る。lane の prompt に「この語を使うな」を必ず入れる。

## 自分の再現計算を証拠にしない

- 2026-07-29、lane 2 体が `build_appendix.py` の `..` 過多を報告したのを、main が自分で
  path 式を組み直して「正しく解決する」と誤判定しかけた。原因は `DEV = HERE/../..` の
  `/../..` を落として写したこと。lane の要約は候補だが、それを否定する自分の再計算も候補である。
  スクリプトの式は写経せず、その行をそのまま実行して確かめる。
