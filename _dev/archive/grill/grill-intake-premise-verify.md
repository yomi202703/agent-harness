# grill intake に「前提の反証」を足すか

状態: 一時停止（owner「今はきめられない」2026-07-25）。決着 Q1-Q3 と研究 findings は decisions/2026-07-25-grill-intake-premise-verify.md へ、開いた Q4/Q5 は TODO Deferred へ送済み。再開は Q4 から。

要望の出所: chat で「main が得た情報の反証/裏付けを探す subagent を、質問を投げる前に走らせる仕組みが superpowers にも grill にも無いのは意外。情報の非対称があると質問の筋が悪くなるはず」という違和感。その違和感を grill に工程として足すべきか。

## 読み合わせ(答え不要・違えば直して)

- これは「grill 自身の intake(問いを ship する前の段)を変えるか」の話。実行段(orchestrate/yolo)や計画段(grill-plan)ではなく、forge.md の step 2-3。
- 対象の「非対称」は fact 側(main のコード/現実の読みが正しいか)であって intent 側(何が欲しいか)ではない。intent は元々「人に訊く」で潰す設計。

## 決まったこと(コードで確かめた事実)

- grill は設計上 main-solo。SKILL.md/forge.md に「自動で別 AI に配る配線は無い」。
- superpowers/brainstorming も intake に反証 subagent は無い。唯一の subagent は spec-document-reviewer で、spec を書いた「後」に走り、spec の内部性質(TODO/矛盾/曖昧/scope/YAGNI)のみ見る。外界に当てに行かない。no-mistakes も同型で、検証は全部出力の下流に居る。
- owner のグローバル規則: (a)「一次情報に基づく判断は委譲するな。summary は情報を落とす」 (b)「numbers → agent で検証」。今回の設計はこの2つの seam に落ちる。

## 決着した問い

- Q1(足すか): 着手。owner「結構ある」= 名指しの scar が実在。park でも規律のみでもなく、intake に裏どりを組む。
- Q2(solo か subagent か): subagent。/grill はそこそこ重い案件でしか回さないので、subagent の裏どりコストは正当化される。「未来のこと・無関係」は弾く。

## 機構の再定義(owner 修正)

「裏どり」ではなく、AI 出力が確率分布である事実を使う。同一 run・同一文脈でも視点/批判をずらせば分布の別の点に落ち、独立に近い揺れが取れる。それを ensemble で偽陰性(main が見落とした壊れた前提)拾いに使う。最適化対象は recall。偽陽性はコストとして許容する。

## 読み合わせ(違えば直して)── 「多数決」でなく「反証で殺す」

recall と「偽陽性は稀に全員一致」を両立させるには、集約を多数決にしてはならない:

- 1体だけが正しく前提Pを flag した少数の真陽性は、多数決だと捨てられ、壊れた前提が問いになる ── 拾いたい偽陰性が戻る。
- だから: 挙がった flag は全部残す → 各 flag に反証ラウンドを1回かける → 他の視点が一次情報の証拠で殺せなければ生存、殺せれば消える → 生存 flag だけ main へ、main が証拠の上で判断。
- 投票するのは「提起した数」でなく「反証が成功したか」。owner の「お互いが反証しあえる/みんなが偽陽性は稀」は challenge 型で初めて成立し、多数決型は偽陰性を再生産する。

## 決まったこと(規則から導けるので自分で決めた)

- echo は temperature とレンズ替えで安く割れる。worktree・独立 mandate の重い機構は不要。
- 偽陽性を許すのは verify 機構の内側だけ。反証ラウンドで潰し切ってから main に上げ、問い木に漏らさない(grill の水増し禁止を破らない)。
- subagent が返すのは判定でなく一次情報の証拠(file:line・原文引用)+主張。反証も「殺すなら証拠を出せ」。judgment は最後まで main。owner「判断は委譲するな」を破らない。
- 弾く前提: 未来/推測(一次情報で当てられない)・load-bearing でない・そもそも問いに乗っていない。
- model は opus/sonnet を明示 pin(Fable NG)。
- Q3(置き場): 織り込み/関門はどちらも可。global に固定せず案件ごとに選ぶ(軽い前提はその場、重い前提は ship 前バッチ)。owner「どっちも」。

## agent のモード構成 ── right-research/gh-seek の結果(全文 ~/research/gh/multiagent-claim-verify/report_shiso_diff.md)

prior art を一次情報で当てた。共通 upstream は3系統(Self-Consistency=vote / Multi-Agent-Debate=Du の収束+vote と Liang の敵対judge に割れる / Self-critique=Reflexion は外部オラクル・Self-Refine は自己申告)。設計空間は「集約規則」×「証拠が外部か自己信念か」で説明できる。

裏づけ(決まったこと化):
- challenge 型集約(反証で殺す)は主流でないが実装で検証済みの少数派(crossexam, challenge-loop, WEIPING-redteam)。俺たちの読みは当たっていた。
- backbone(subagent は証拠を返す/殺すなら証拠/main が判断)は crossexam がほぼ完全に先取り ── challenge に実行証拠 --ref を必須、反対意見を票で消さず残す。実コード dogfood 済み。移植候補。nullius も別半分(読み=breadth のみ委譲・結論は単一上位 judge・引用コードのみ信じる)を独立到達。

## 未決に戻った2点(この2つで open がゼロになる)

### Q4: 多様性の源 ── 同一 run サンプルか cross-vendor か

field は cross-vendor 支持。crossexam「別ベンダは訓練の盲点を共有しない、cross-vendor は誤り相関を鋭く下げる」。温度サンプルだけに頼ったのは役割分化が最弱の枝(Du B1, self-refine)。含意: 同一モデルのサンプルは盲点を共有し、同一 run ensemble は最も拾いたい相関誤差をこそ取りこぼしうる。数手前の「確率分布を使えば同一 run で足りる」はここで一度疑うべき。
- (a) 同一 run・レンズ替えのみ(安い、あなたの原案)
- (b) cross-vendor を混ぜる(field 支持・decorrelation 強・コストと配線増)
- 見立て: 少なくとも高影響の前提には cross-vendor を1枚噛ませる折衷。あくまで見立て。

### Q5: 常設化の前に実測 gate を噛ませるか

nullius は red-team critic/ensemble 方式を自 benchmark で「素の top-tier 1発を一度も上回らず、1回 USD 12-14」で却下。crossexam も recall/FP/cost の benchmark を未解決に挙げる。含意: recall 増が「main が丁寧に1回読む」を上回る保証はない。
- owner の Standing 規則(具体的 failure を名指し)と対で、「素の main 1発に勝つ」を小さな実測で示してから grill の常設工程にする、を条件に付けるか。
- 見立て: 付ける。crossexam を土台に小さく実測してから常設。これが決まれば grill-plan へ。

## Q3: 裏どりを「地固め」に織り込むか、ship 前の関門にするか(最後の分岐)

同じ subagent 裏どりでも、intake のどこに置くかで帰結が変わる。

- (織り込む) forge.md step 2-3(点検・解釈を数える)に織り込む。main がある前提に寄りかかった時点で、その場で falsifier を投げる。崩れた前提は「問いになる前」に消える ── 幻の分岐に問い枠を1つも使わない。owner の「極力」に近い。コストは読みにくい(何回投げるか事前に決まらない)。
- (関門) 今まで通り main が問い木を一度描き、ship 直前に各 open Q の load-bearing 前提へ falsifier を1発ずつ通す。崩れた前提は問いを差し戻し/削除。討ち漏らしが監査しやすく本数の上限も読める。ただし偽の前提に問いを描く手間を先に払う&差し戻しの描き直しが出る。

見立て: 織り込む 寄り。「極力裏どり」は連続的な当てを含意していて、単発の end-gate より地固めに溶かす方が芯に合う。幻の分岐を問いにする前に潰せるのが実利。関門の利点(本数の読みやすさ・監査性)は、grill-plan 側で「裏どりログ」を1行残せば取り戻せる。これはあくまで私の見立て。決めるのは owner。
