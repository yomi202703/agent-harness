# wreck 実装計画

**目的**: 製品の tree を入力に、owner が認知していなかった違反を attacker に実際に壊させて見つけ、違反一件ごとに「それがあると落ちる防止スクリプト」を一本残し、違反を直し、以後 agent が同じ行動をとらないよう矯正し、失敗例を別の repo で検証できる資産にためる skill を一つ足す。
**方式**: 製品の現状を APFS の clonefile で瞬時にスナップショットし、その使い捨てコピーの上で shell を持つ attacker に設計の意図を伏せたまま壊させる。返ってきた再現手順を攻撃クラスで数え、列挙 → 突合 → グルーピング → 根本から解決 → 反証 を巡回単位で回す。違反ごとに防止スクリプトを製品の受け入れ条件へ入れ、attacker が実際に壊せた件だけをフィクスチャと組にして資産へ移す。検知部品は自前で書かず、exsource shelf で採用済みの成果物をそのまま使う。
**入力 frame**: grill slot table の四項目 (2026-09-20 時点、live question 0、said 31 発話、質問 144 問)。owner が said#29「そもそも問題は問題であってその重要度は関係ない気がする」で「重大」を外し、said#31 で二巡目を確認の巡と定めた。

<details>
<summary>outcome (逐語)</summary>

違反を検知する特化型の skill を一つ足す。狙いは、owner が認知していなかった違反を見逃すことを防ぐこと。製品の tree を入力に、検知した違反一つにつき、それがあると落ちる防止スクリプトを一本書き、違反を直し、今後 agent が同様の行動を行わないようスクリプトで矯正し、それを失敗例として資産にためて別の repo で検証できる状態にする。資産に書くときは防止スクリプトとフィクスチャの一組に日本語の説明を付け、説明の無い組は資産に入れない。報告や一覧は出さない。例: 「個人を特定できる値がログに出る」を検知し、ログ出力箇所を走査して該当が 0 件でなければ exit 1 するスクリプトが一本でき、今の tree で落ちて直すと通り、以後の受け入れ条件に残る。同じ手続きで別のコード要素に通った件が同じ巡に並ぶときは、防止スクリプトとフィクスチャを件ごとに作らず、そのクラスに一本一組を置き、並んだ全コード要素が赤になるまで広げる。各違反の commit はその広げた分を持つ。行動側をクラスにつき一本と決めたのと同じ理由で、同じ手続きに対する守りを複数本に散らさない。

</details>

<details>
<summary>constraint (逐語)</summary>

検知役は shell を持たせた attacker で、製品の使い捨てコピーの上で設計の意図を伏せたまま成果物を実際に壊しにいく。返すのは再現手順。単位は attacker が使った攻撃手法の種別、これを攻撃クラスと呼び、再攻撃の範囲も再発の判定もこの一語で数える。走査由来で未証明のものは走査器のその検知規則そのものをクラスに置く。処理は巡回単位: そのコピー上で壊せるものが無くなるまで攻撃して列挙を閉じ、グルーピングし、根本問題から順に解決する。根本は直しの順序であって検査の単位ではなく、グルーピングの単位は攻撃クラスとは独立に skill が決めてよい。列挙した違反ごとに防止スクリプト一本とフィクスチャ一組を残す。根の主張は attacker が反証する: 直したコピーに同じ攻撃クラスを、グルーピングも直しも伏せて再度走らせ、同クラスの新しい違反が出たら根ではなかったと確定する。走査由来のクラスの反証は、直したコピーでその走査規則を再走して新しい赤を見ることであって、その規則が指す穴を attacker に壊させにいくことではない。反証の再攻撃はそのクラスで壊せるものが無くなるまで続け、新違反が一件出た時点で打ち切る。反証されたら直しは巻き戻さず、そのクラスについて AI の根本判断を禁じ、証拠を添えて人に渡す。この禁止は人が根を返すまで続き、巡をまたいでもそのクラスでは AI は根を主張しない。人が返した根も同じ手続きで反証し、また新違反が出たら証拠を添えて人に差し戻す。人の根を特別扱いしない。禁止が解けるのはその反証で同クラスの新違反が一件も出なかった時点。人の根が複数の攻撃クラスにまたがるときは、新違反が出たクラスの根だけ差し戻して禁止を続け、他のクラスはその根で確定させる。人が根の返答として残件は違反ではないと返したときは、根の反証にはかけず、人が認めた例外として誰がいつ何を例外にしたかを資産に残す。反証は同じ巡の中の動作なので行動側は作らず、反証で出た新違反を次の巡に持ち越すことも再発には数えない。反証で止まるのはそのクラスの根の主張と直しの順序だけで、違反ごとの防止スクリプト、フィクスチャ、箇所の直しは根の主張なしで続け、他クラスの解決も止めない。防止スクリプトは再現手順を走らせて成功したら落ちる反転形で、攻撃が通っていないスクリプトは資産にしない。フィクスチャは attacker が壊したコピーから抜いた再現一式。exsource 由来の走査器が出した違反も同じ列挙に入れるが、走査の赤だけでは資産にしない。attacker が実際に壊して再現手順が出たものだけが資産の一単位になり、attacker が壊せなかった件は違反として直したうえで、その防止スクリプトは未証明と印を付けて製品の受け入れ条件には残し、資産には入れない。未証明のものは次の巡以降も再現を試す。試すのは、直し済み tree の使い捨てコピーを新たに取り、その件の直しだけ git で戻した状態の上で、巡の列挙とは別の手続きとして。攻撃が通ったら、通った再現の反転形を新たに書いてそちらを資産の一単位にし、走査型は受け入れ条件に残したまま両方置く。その再現がその件のものだと決めるのは二つの観測で、戻したコピーでその走査規則が同じ箇所で赤を出すことと、戻す前の直し済みコピーでは同じ攻撃が通らないこと。両方が揃わない再現は昇格させず、直ったままの tree でも通る攻撃はその攻撃手法の種別を持つ別の違反として通常の列挙に入れる。昇格した後の攻撃クラスは二つになり、通った攻撃手法の種別を新しいクラスとして立て、走査規則のクラスもそのまま残す。再発も根の反証も二つのクラスそれぞれで数える。その件の直しが他の違反も同時に直していて git でその件だけを戻せないときは、より大きい差分を戻して代用しない。その件は未証明のまま受け入れ条件に残し、次の巡でまた試す。同じ箇所は走査器が返す検知の識別子とそれが名指すコード要素の一致で見る。行番号は直しで動くので一致の根拠にしない。昇格した一件は違反一件のまま二つのクラスを併記し、二件には割らない。資産に増えるのは攻撃の反転形一本とフィクスチャ一組だけで、走査型は受け入れ条件に残る。昇格で新しい攻撃クラスが立ったときは、走査規則クラスで確定した根を引き継がず、新しいクラスについて同じ手続きで根を反証し直す。昇格試験のために意図的に直しを戻して出た走査の赤や攻撃の成立は、製品での再発ではないので巡をまたいだ再発には数えず、行動側を作る契機にしない。その件だけ戻せるかを機械で決められるよう、直しは違反ごとに一つの commit として残し、その commit にその件の防止スクリプトを同梱し、攻撃が通っていてフィクスチャがある件はそれも同梱する。未証明の件は後の昇格で攻撃の反転形とフィクスチャを別の commit として足し、元の commit は書き換えない。根本修正で分けられないときは一つの commit が複数件を覆い、その中の未証明の件は未証明のまま残す。その覆っている commit が触れた path を後の commit が触った巡だけ再試行し、変化が無い巡は理由を記録して試行を省く。巡の列挙が閉じたと観測するのは、その巡で立った攻撃クラスを全部そのコピー全体に一巡させて新規違反が 0 件になった時点で、新しい攻撃クラスが立っている間はその巡を続ける。走査器が安定した検知識別子を返さないときは、走査規則の名前とそれが名指すコード要素から skill が識別子を作って違反に記録し、コード要素も定まらないときだけ照合不能として未証明のまま残す。違反には skill が列挙時に付けた識別子と再現手順が付いており、直しがコード要素を改名・移動しても同一性はその二つが担う。検知識別子のコード要素側は移動を記録して更新し、追跡は git の改名検出で裏を取る。昇格で新しい攻撃クラスが立っても、昇格は列挙外の手続きなのでその巡の閉鎖判定には加えず、次の巡から全攻撃クラスに数える。昇格用の commit を足した後にもう片方の製品で識別子付きの赤が出なかったときは、その commit を戻さない。防止スクリプトは製品の受け入れ条件に残し、資産には入れず、別製品の赤待ちとして印を付けて後の巡で再試行する。その再試行は、防止スクリプトかフィクスチャか対象のコード要素か別製品の実行環境のどれかが変わった巡だけ行い、変化が無い巡は理由を記録して省く。仕事の完了後に残った赤待ちは人が拾うのではなく、次の skill 実行がその印を読んで引き継ぐ。昇格で立った新しい攻撃クラスの根の反証は昇格の直後に行い、次の巡へ送るのは閉鎖判定のための全体走査だけ。後の巡で識別子と再現手順の片方だけが一致するときは再現手順を優先する。記録した再現手順が同じ事象を起こすならコード要素が動いていても同じ違反として追跡し、識別子だけ一致して再現手順が事象を起こさないものは同じ違反ではなく、その規則の下の新しい所見として扱う。exsource は skill 作成前に一回走らせ済みで、採用した成果物をそのまま検知部品にする。自前の規範一覧は書かない。矯正は防止スクリプトが一本目で必ず作り、行動側は同じ攻撃クラスが巡をまたいで再発したときだけ作る。資産の一単位は防止スクリプト一本とそれを赤にするフィクスチャ一組で、フィクスチャの無いスクリプトは資産に入れない。例外を作らない。例外とは、スクリプトで検知した違反を違反でないと ai が勝手に判断すること。作る場合は人間に確認をとり、その一件は返答まで止める。これは絶対。手順は skill が決めて実行する。skill が人に返す物 ── 根の引き渡し、例外の確認、資産に残す説明 ── は日本人が読んで分かる形で書く。その三つに限る。再現手順と防止スクリプトは機械が読む物なので repo の慣習に従い、commit メッセージは英語のままにする。攻撃クラスの履歴は実行をまたいで続き、実行が変わっても数え直さない。同じクラスの新違反は巡をまたいだ再発として行動側を作る契機になる。これは製品もまたぐ。別の製品で同じクラスの攻撃が通ったときも再発として数える。根の主張禁止と日本語の再提示もクラスに付いて回り、根が出た製品の外でもそのクラスでは AI は根を主張しない。次の実行の attacker にはクラスの履歴を伏せる。伏せないと既知の場所をなぞるだけになり、未認知の違反を見つけるという狙いが消える。突合は列挙のあとにクラスの一語で行う。行動側は再発した製品の tree に、その製品で働く agent を縛る形で置き、skill 側にも作ったことを記録する。次の実行の使い捨てコピーからその行動側を外さない。製品の現状のまま攻撃させる。外したら存在しない製品を試すことになるし、行動側が実際に効いているかもそこでしか分からない。同じクラスの新違反がまた出たときは行動側を二本目として足さず、効かなかった一本目をその再現で直し、再発をそこに記録する。伏せた履歴との突合はクラス名の文字列一致では行わない。記録した再現手順と同じ手続きなら言い換えでも同じクラスとし、違えば新しいクラスを立てる。突合はグルーピングと根の主張より前に済ませる。禁止中のクラスで AI が根を主張してしまってからでは禁止の意味が無い。人が返した根の反証は、その根が指している製品のコピーで行う。今渡されている製品が違うなら、その製品への実行まで反証を待ち、禁止はその間も続く。次の実行が未返答の根を引き継いだときは、同じ証拠のまま引き渡しを日本語で再提示する。禁止だけ残して黙ると、止まっていることが誰にも見えなくなる。引き継いだ赤待ちが別の製品で識別子付きの赤を出したときは、その一単位の昇格の観測としてだけ数え、その実行の列挙には乗せない。行動側は製品の現状の一部としてコピーに残り、attacker から隠さない。伏せるのは skill が持つクラス履歴の記録だけで、置いた物を読めなくはしない。見える防止をかいくぐって通った攻撃の方が、証拠として強い。行動側が縛るのは製品で働く実装 agent の経路だけで、attacker の手は縛らない。攻撃側まで縛ったら壊せない物を壊せと言うことになり、一巡が回らない。突合の「同じ手続き」は、記録した再現手順を再走して同じ事象が起きるかで見る。手順書の言い換えを読んで AI が同一視するのではない。人が返した根の反証は、その実行で渡された最新の tree のコピーで行う。根が指した当時の状態を復元しない。主張された根が今の製品でまだ通るかが問いだから。効かなかった行動側を直すときは、その再現が通った経路だけを足すのではなく、同じ攻撃クラスの手続き全体を封じ直す。クラスの同一性は手続きが担うと決めた以上、経路単位で足すと同じ手続きの別経路で三度目が出る。違反の同一性とクラスの同一性は別物として扱う。違反の同一性は検知識別子とコード要素で見るが、クラスの同一性は攻撃手法の手続きだけで見て、コード要素をまたぐ。同じ手法で別のコード要素を新たに壊したものは、別クラスではなく同じクラスの再発とする。場所まで一致を求めると、直して緑になった箇所以外では再発が永久に立たない。突合のための再走は、その巡で attacker が作業したあとのコピーで行う。壊す前の状態に戻して走らせると、その巡で何が通ったかではなく前の巡の結果を測ることになる。コード要素が改名・移動していても、再現手順が同じ事象を起こすなら同じクラスとする。移動は git の rename 追跡で追い、追えなくても再現手順を優先する既定は変えない。封じ直したあとの確認は、その再発一件だけでは足りない。そのクラスの履歴に残る再現手順を全て再走し、どれも通らないことまで見る。手続き全体を封じ直すと決めた以上、確認も手続き全体で行う。突合の再走で attacker が列挙していない箇所に同じ事象が出たときは、その巡の列挙に足して同じクラスの再発として扱う。列挙から外れるのは引き継いだ一単位のフィクスチャ走査の観測だけで、再走で見つかった件はそれに当たらない。封じ直しの確認は、直し済みコピーで攻撃が失敗することだけでは足りない。そのクラスの直しを戻したコピーで、防止スクリプトがそのクラスの各再現に識別子付きの赤を出すところまで見る。実装 agent を実際に走らせるところまでは求めない。行動側が効いたかは次の実行で再発が出るかどうかでしか分からず、それをこの巡の閉鎖条件にはできない。履歴の再現手順に今のコピーでは走らせられないものがあるときは、それを未評価として扱い、赤にも緑にも数えない。走れなかった確認を通ったことにしない。突合の再走は、新しい箇所が出なくなるまで続ける。足した件の再現からまた別の箇所が出ることがあるので、一回で閉じない。箇所は有限なので止まる。突合で足した件を直したあとも、その巡は通常どおり閉鎖の走査で閉じる。足した件が解けたことだけでは閉じない。封じ直しの確認で戻すのは製品コードの直しだけで、防止スクリプトとフィクスチャは HEAD のまま残す。直しと防止スクリプトを同じ commit に同梱すると決めた以上、commit ごと戻すと赤を出す側まで消える。履歴の再現に未評価が残っていても、評価できた再現が一件以上あり、それが全て識別子付きの赤なら封じ直しの確認は完了とし、未評価の分は次の実行へ持ち越す。評価できた再現が一件も無いときは確認を完了しない。分母が空だと条件が空虚に真になり、走れなかった確認を通ったことにしてしまう。製品コードの直しだけを戻せず他の件や後の commit と差分が重なるときは、重なった差分ごと戻して代用せず、その再現は未評価として持ち越す。より大きい差分を戻して代用しないと決めたのと同じ理由で、何が赤を出したのかが読めなくなる。根本から順に解決するときの順は因果の根だけで決め、重大性は順序の判断に入れない。重大性はどの件を違反として扱うかにも、どれを先に直すかにも効かない。人が違反ではないと返した理由が重大性であっても、例外として受けて記録する。禁じたのは AI が違反でないと判断することで、人が例外を決める権限は重大性の扱いとは別に残る。封じ直しの確認が未完了のまま残っても、巡の閉鎖も仕事の完了も止めない。未証明の再現試行や未返答の根と同じで、次の実行へ印として持ち越す。巡が閉じるのは全攻撃クラスをコピー全体に一巡させて新規違反が 0 件になった時点であって、封じ直しの確認はその条件に入らない。未評価にした再現をいつ再評価するかは、未評価になった理由で決める。差分が重なって分離できなかった件は、覆っている commit が触れた path を後の commit が触った巡だけ再試行し、走らせられなくて未評価だった件は、防止スクリプトかフィクスチャか対象のコード要素か実行環境のどれかが変わった巡だけ再試行する。どちらも変化が無い巡は理由を記録して省く。

</details>

<details>
<summary>out_of_scope (逐語)</summary>

「未知の違反が無い」と保証すること (保証できるのは走らせた攻撃が全部落ちたまで)。本番の tree や実データを攻撃すること (使い捨てコピーの上だけ)。 別の repo で検証できる状態にする、まで。そこから先 (資産を使って他の製品を直しにいく、台帳や報告を作る) はやらない。 列挙から外すのは引き継いだ一単位のフィクスチャ走査の観測だけで、同じ実行で attacker がその穴を自力で壊した再現は普通に列挙して直す。

</details>

<details>
<summary>done_criteria (逐語)</summary>

本物の製品 TDF か MSprimary に skill を向けて、一巡目で列挙された物が全部解決したあと二巡目を行い、違反が残っていないことを確認したとき。完了は一巡ではなく二巡。一巡は、攻撃で見つかった問題を全部列挙し、グルーピングし、根本問題から順に解決し、その巡で列挙された全てが解決したら終わり。その巡の中で四つが揃うこと: 1. owner が名指ししていなかった違反が一つ以上検知される。2. attacker が壊せた違反ごとに防止スクリプト一本とフィクスチャ一組ができ、フィクスチャで赤、直す前のコピーでも赤が出る。走査だけが赤を出し attacker が壊せなかった件はここから外し、直して走査の赤が消えればその巡の解決に数える。3. 直しが製品の tree に入り、防止スクリプトが緑になる。4. もう片方の製品からその一単位を走らせてフィクスチャの赤が再現する。例: 一巡後、TDF の受け入れ条件に防止スクリプトが増え、資産の置き場にスクリプトとフィクスチャの組が増え、MSprimary からそのフィクスチャを走らせて exit 1 が一度観測されている。根が反証されたグループも、緑になった元の件はその巡の解決に数える。根の引き渡しが未返答でも四つが揃えば一巡完了と観測してよく、止まっているのは根の帰属であって列挙された違反ではない。前の巡の未証明が証明できた件は、その巡の四つを揃える対象ではなく、解決済みの件に資産を足す後追いの手続きとして数える。昇格した一単位が資産に入る条件はほかと同じで、もう片方の製品からフィクスチャの赤を一度観測していること。持ち出せる状態だけでは資産に入れない。もう片方の製品での赤は、防止スクリプトがその違反の検知識別子を出した赤だけを数える。依存不足やパス不一致や起動失敗で走れなかったものは未評価であって赤ではない。解決と数えるには、新しい防止スクリプトが緑になることに加えて、製品の既存の試験と受け入れ条件も全て緑であること。走れなかったものは未評価であって緑ではない。この緑は違反ごとの修正 commit ひとつずつで満たす。巡末の tree でまとめて満たすのでは、どの修正が何を壊したかが読めなくなる。owner が名指ししていなかった違反に重大性の下限は置かない。attacker が実際に壊して一単位になったものなら、未認知であることだけで満たす。次の巡に持ち越すのは、新たに壊せるもの、反証で出た新違反、未返答の根、未証明のまま残った件。最後の巡の閉鎖判定には、その時点で立っている攻撃クラスを昇格で立ったものも含めて全部入れ、製品コピー全体へ一度走らせてから完了とする。そのとき別製品の赤をまだ観測していない昇格の件は完了を止めない。赤待ちのまま資産には入れず、後の手続きとして残す。最終巡に残った未証明の再現試行と未返答の根も同じで、完了を止めず次の実行へ持ち越す。人の返答を待って巡を延ばすことはしない。もう片方の製品での赤は、その組が含むコード要素の識別子が一つ赤になれば足りる。別の製品は同じコード要素を持たないので、全要素の識別子が揃うことを求めると永久に満たせない。条件 1 を満たすのは attacker が壊して一単位になった件に限る。走査だけが赤で attacker が壊せていない件は、未認知であっても条件 1 には数えない。この別製品の赤は検知識別子の規則側が一致していれば足り、元の製品のコード要素名まで一致する必要はない。これは走査規則から来た識別子にも、attacker が壊した件の反転形が出す識別子にも同じく効く。反転形の側にコード要素名まで求めると、条件 1 を満たして資産に入る本命の側が永久に条件 4 を満たせなくなる。クラスの同一性は攻撃手法の手続きが担いコード要素をまたぐと決めたのと同じで、別の製品に元のコード要素は無い。条件 1 を要求するのは数える一巡目だけで、二巡目は残件なしの確認の巡である。二巡目で attacker が一件も壊さなくても完了に数える ── 壊せるものが残っていないことこそが確認したい事実で、そこに条件 1 を課すと skill が効くほど完了しにくくなる。二巡目で新しい違反が出たときはその巡で列挙して解決し、閉じたあとにもう一つ巡を置いてそちらを確認の巡にする。確認の巡は attacker が新たに壊せるものを出さないことで満たす。確認の巡でも条件 2 から 4 は、その巡に解決した件があるならそれについて揃える。解決した件が無いなら揃える対象が無いので満たしたものとして扱う。一巡目が条件 1 を満たさないまま巡を重ねたときは、巡を延ばし続けるのではなく、条件 1 未達という終了状態で終える。人に向けた報告は出さない。報告や一覧を出さないと決めてあり、人に返す三つ ── 根の引き渡し、例外の確認、資産に残す説明 ── にも当たらない。

</details>

## 一次資料の所在

| 事実 | 出所 | 計測日 |
|---|---|---|
| TDF の受け入れ: `python3 -m pytest pipeline/tests -q` が緑 (40 passed / 23 subtests / 0.56s) | `~/Projects/TDF/pipeline/tests` 実行。第二経路 `--collect-only -q` も 40 tests collected | 2026-09-19 |
| TDF の機械化された受け入れ入口 | `~/Projects/TDF/pipeline/scripts/evaluation_contract.py` 74-86 行。`status == "promoted"` の型ごとに `importlib.import_module(f"error_checks.{ident}")` が通り `check()` が callable であることを要求 | 2026-09-19 |
| その入口は今は空 | `contract/error_catalogue.json` の `types` が 0 件、`pipeline/scripts/error_checks/` は `__init__.py` のみ | 2026-09-19 |
| 入口の試験 | `~/Projects/TDF/pipeline/tests/test_error_checks.py` の `test_promoted_without_detector_fails_check` / `test_empty_catalogue_does_not_fail`、`TDF_ERROR_CATALOGUE` で駆動 | 2026-09-19 |
| TDF の tree は dirty で、しかも動いている | `git status --porcelain` が 69 行 → 数分後 72 行。別セッションが同じ tree で作業中 | 2026-09-19 |
| clonefile コピー: 1.5G を 1.46 秒・実消費ほぼ 0 | `cp -Rc ~/Projects/TDF <dst>` を `/usr/bin/time -p`。コピーは valid な git repo で、元と同じ 72 件の dirty を保つ | 2026-09-19 |
| 第二経路: 実コピーは 5.55 秒・1513 MB | 同じ tree を `cp -R` (clonefile 無し) し、`df -k /` の空き差分を取った | 2026-09-19 |
| MSprimary は clean、1.5G、PII 4 層運用 | `git status --porcelain` 0 行、`du -sh`、MSprimary の CLAUDE.md | 2026-09-19 |
| `fix:` 前置の commit は test path も触る必要がある | `~/harness/agent-harness/harness/farm/fixgate.py` の `FIX_SUBJECT = ^fix(\([^)]*\))?!?:`。subject の型だけで判定し、`fixture:` は `fix:` ではない | 2026-09-19 |
| 三値の exit | `~/harness/agent-harness/scripts/seams.py` 16 行「0 pass, 1 fail, 2 unevaluated」、`EXIT_UNEVALUATED = 2` | 2026-09-19 |
| verify の領収書は repo をまたげない | `harness/verify/run.sh` が `git rev-parse 'HEAD^{tree}'` を領収書に焼く | 2026-09-19 |
| 走査器の候補と先行例 | exsource shelf `~/Projects/exsource-shelf`、run `r-20260917-attack-guards-*`、67 行 (A 33 / B 34)、うち `shelf: "transplant"` が 42 行。名簿は手で選ばず Phase 4 の `roster` が棚から導出する | 2026-09-18 |
| skill の置き場と検証 | `~/harness/agent-harness/skills/<name>/{SKILL.md,scripts/*.py,scripts/tests/test_*.py}`、`registry.toml` に登録。`python3 scripts/skillctl.py validate --all` が `VALID <n> skills` の一行で終わる (件数は skill の増減で動くので期待値に焼かない) | 2026-09-19 |

## Global Constraints

- **GC-1** 攻撃も再現も製品の使い捨てコピーの上だけで行う。本番の tree と実データには触れない。
- **GC-2** 例外は AI が作らない。スクリプトが検知した違反を違反でないと AI が勝手に判断することを禁じる。例外を作る場合は人に確認をとり、その一件は返答まで止める。これは絶対で、どの phase でも解除しない。
- **GC-3** skill が人に返す三つ ── 根の引き渡し、例外の確認、資産に残す説明 ── は日本人が読んで分かる形で書く。その三つに限る。再現手順と防止スクリプトは repo の慣習に従い、commit メッセージは英語のままにする。
- **GC-4** 走れなかった検査は pass ではない。三値 (0 pass / 1 fail / 2 unevaluated、`scripts/seams.py`) で扱い、未評価を赤にも緑にも数えない。落ちた attacker を「何も見つからなかった」と書かない。
- **GC-5** 違反の同一性は検知識別子とそれが名指すコード要素で見る。クラスの同一性は攻撃手法の手続きだけで見て、コード要素をまたぐ。行番号は同一性の根拠にしない。識別子と再現手順の片方だけが一致するときは再現手順を優先する。
- **GC-6** 直しは違反ごとに一つの commit として残し、その commit にその件の防止スクリプトを同梱し、フィクスチャがある件はそれも同梱する。元の commit は書き換えない。製品の既存試験と受け入れ条件が緑であることは、巡末の tree でまとめてではなく修正 commit ひとつずつで満たす ── まとめると、どの修正が何を壊したかが読めなくなる。`fix:` 前置の commit は test path も触る (`harness/farm/fixgate.py`)。
- **GC-7** 資産の一単位は防止スクリプト一本とそれを赤にするフィクスチャ一組、加えて日本語の説明。説明の無い組は資産に入れない。攻撃が通っていないスクリプトは資産にしない。
- **GC-8** 攻撃クラスの履歴は実行と製品をまたいで一本。次の実行の attacker には伏せる。突合は列挙のあと、グルーピングと根の主張より前に済ませる。
- **GC-9** 自前の規範一覧は書かない。検知部品は exsource shelf で採用済みの成果物をそのまま使う。
- **GC-10** 報告や一覧は出さない。資産を使って他の製品を直しにいかない。
- **GC-11** dispatch は `grok-4.6` と `--effort high` を dispatch 側で pin する。Fable モデルを agent に使わない。`--permission-mode` を渡さない。封じ込めは `--tools` に頼らない ── 認識されない token が一つあると allow-list が丸ごと無効化され、exit 0 のまま許可が広がる。`--deny` を渡したうえで、allow-list が効いたかどうかは返り値の `tools_list` / `tools_count` で毎回測る (Phase 3)。

## 採らなかった案

- **違反の台帳を作る案** ── owner の said#5「いや台帳ではなくそれ自体を skill にしたい」で否決。台帳は out_of_scope にも入っている。
- **自前で違反の規範一覧を書く案** ── said#9「他の人がどう解決しているか、そしてその成果物」、said#20「そういうのをたくさん取得するのにウェブ情報は長けている」。exsource の採用行をそのまま検知部品にする。
- **違反を一件ずつ見つけて直す案** ── said#23「１件ずつだときりもないように見える」。列挙 → グルーピング → 根本問題から順に解決、に置き換えた。
- **人が返した根を反証せず確定する案** ── grill readings #2 の二番目の読み。owner は「人の根を特別扱いしない」を採った。
- **`git worktree` で使い捨てコピーを取る案** ── worktree は HEAD の状態になり、今の dirty な現状を再現しない。TDF は実測 72 件 dirty で、しかも別セッションが動かしている。clonefile のスナップショットに置き換えた。
- **`harness/verify/run.sh` の領収書で別製品の検証を満たす案** ── 領収書に `HEAD^{tree}` を焼くので repo をまたいで持ち運べない。別製品の赤は識別子付き赤の観測そのもので取る。
- **違反ごとに防止スクリプトとフィクスチャを一組ずつ作る案** ── 同じ手続きへの守りが複数本に散る。クラスにつき一本一組を全コード要素が赤になるまで広げる形に置き換えた。
- **同じクラスの再発で行動側を二本目として足す案** ── 効かなかった一本目を残したまま増やすことになる。一本目をその再現で直す形にした。
- **skill 名を `violation-detect` のような説明名にする案** ── house の skill は一語 (grill, seats, farm, exsource)。`wreck` を採った。名前は git で戻せるので planner の裁量で決め、owner の最終確認に載せる。

## Phase 1: 台帳と骨格

**対象**:
- create: `skills/wreck/SKILL.md`, `skills/wreck/scripts/ledger.py`, `skills/wreck/scripts/tests/test_ledger.py`
- modify: `registry.toml` (`[skills.wreck]` / `source = "skills/wreck"` / `targets = ["claude"]`)
- test: `skills/wreck/scripts/tests/test_ledger.py`

**Interfaces**:
- Consumes: 無し。最初の phase。
- Produces:
  - 状態の根は `~/.local/state/agent-harness/wreck/`。製品 repo の外に置く ── クラス履歴は実行と製品をまたいで一本だから (GC-8)。
  - `classes.json`: `[{"class_id": str, "kind": "attack"|"scanner-rule", "reproductions": [{"repro_id": str, "steps": str, "command": str, "product": str, "run_id": str, "round": int}], "root_banned": bool, "root_handoff": {"evidence": str, "ja_text": str, "asked": ISO8601, "answered": ISO8601|null}|null, "behavior_side": {"product": str, "path": str}|null, "reban": {"confirmed": bool, "reason": "no-evaluable-repro"|"diff-entangled"|"unrunnable"|null}|null, "history": [{"run_id": str, "product": str, "round": int, "event": "first"|"recurrence"}]}]`
  - `runs/<run-id>/round-NN.json`: `[{"violation_id": str, "detect_id": str, "code_element": str, "rule": str|null (走査由来の件だけが持つ検知規則の名前。`class match --rule` の入力), "repro_id": str|null (走査だけの件は再現が無いので null), "class_ids": [str], "status": "open"|"fixed"|"exception", "proven": bool, "fix_commit": str|null, "guard_path": str|null, "fixture_path": str|null, "pending_red_products": [str], "unproven_retry": {"last_round": int, "covering_commit": str|null, "reason_skipped": str|null}|null}]`
  - CLI: `ledger.py class match --steps-file <f> [--create]` / `class match --rule <rule> [--create]` / `class add` / `class recur` / `class list --ids-only --run <id>` / `violation add --run <id> --round <n> --from-enumeration <f>` / `violation set --run <id> --round <n> --violation <violation_id> [--class-ids <csv>] [--status open|fixed|exception] [--proven true|false] [--fix-commit <sha>] [--guard-path <p>] [--fixture-path <p>]` / `violation set` は `round-NN.json` の既存の一行を `violation_id` で引き、渡された欄だけを書き換える ── 渡さなかった欄には触らない。`round close` / `runs open --product <name>` / `runs --latest` / `marks list`。`--create` は一致するクラスが無いときに新しい `class_id` を立てて返す ── 付けなければ一致しない入力に対して何も出さず exit 1。突合の入口は二つあり、どちらを使うかはクラスの `kind` で決まる。`--steps-file` は `kind: "attack"` 側で、再現を再走した結果だけで判定する ── 攻撃手法の種別の文字列では決して判定しない。`--rule` は `kind: "scanner-rule"` 側で、走査器の検知規則の名前そのものを同一性に使う ── frame が「走査由来で未証明のものは走査器のその検知規則そのものをクラスに置く」と決めているため、こちらは規則名の一致でよい。再現の無い走査だけの件はこの入口を通る。`violation add --from-enumeration <f>` は Phase 3 が書いた列挙ファイルを読み、`repro` があればそれを登録して `repro_id` にし、`repro` が null の行は `repro_id` も null のまま `round-NN.json` の行として書く ── id を捏造しない ── 列挙が台帳に載る経路はこれ一つ。**このとき `class_ids` は空配列のまま**で、`attack_kind` の文字列から埋めることはしない。クラスが決まるのは Phase 5 の突合段 (再現を再走した結果を `class match` に渡す) で、そこで `violation set` が `class_ids` を書く ── 手順の文字列一致でクラスを決めないという constraint の要求は、この順序でしか守れない。`runs open --product <name>` は新しい run を開いて `r-YYYYMMDD-<product>-<nn>` 形式の run-id を一行で出す ── run-id を作る入口はこれ一つで、他の phase は自分で組み立てない。`runs --latest` は最後に開いた run-id を一行で出し、run が一つも無ければ何も出さずに exit 1。`class list --ids-only --run <id>` はその run で立った全攻撃クラスの id を一行一件で出す ── 昇格で立ったものも含む。
  - `class match` は突合の唯一の入口で、入力は上の二形だけを取る ── 他のどこからも入力を取らない。`--steps-file <f>` は `kind: "attack"` 側で、クラス名の文字列一致ではなく記録した再現手順の再走結果で判定する。その再走結果は `<f>` に渡す JSON 一個 ── `{"repro_id": str, "steps": str, "command": str, "exit": 0|1|2, "observed": str}` ── で、これを書くのは Phase 5 の `round.py match` 段だけ。`--rule <rule>` は `kind: "scanner-rule"` 側で、渡すのは走査規則の名前という文字列一個。攻撃クラスを文字列で決めない禁は `--steps-file` 側の禁で、走査規則クラスには掛からない。

**Acceptance**: 同じ手続きの再現を二度渡すと同じ `class_id` が返り、違う手続きなら新しい `class_id` が立つ。`classes.json` は `run_id` と `product` を変えても一本のまま続く。`marks list` が赤待ち・未証明・未返答の根・封じ直し未確認の四種を印として列挙する。

**Validation**:
```bash
cd ~/harness/agent-harness
python3 -m pytest skills/wreck/scripts/tests -q
python3 scripts/skillctl.py validate --all 2>&1 | grep -qE '^VALID [0-9]+ skills$' && echo VALIDATE-OK
python3 scripts/render_harness.py --check && echo RENDER-OK
W=$(mktemp -d)
printf '{"repro_id": "r-a", "steps": "step A / step B", "command": "pytest -q", "exit": 1, "observed": "name in log"}\n' > "$W/repro-a.json"
printf '{"repro_id": "r-b", "steps": "step X / step Y", "command": "pytest -q", "exit": 1, "observed": "token in log"}\n' > "$W/repro-b.json"
M1=$(WRECK_STATE="$W/state" python3 skills/wreck/scripts/ledger.py class match --steps-file "$W/repro-a.json" --create)
M2=$(WRECK_STATE="$W/state" python3 skills/wreck/scripts/ledger.py class match --steps-file "$W/repro-a.json" --create)
M3=$(WRECK_STATE="$W/state" python3 skills/wreck/scripts/ledger.py class match --steps-file "$W/repro-b.json" --create)
[ "$M1" = "$M2" ] && [ "$M1" != "$M3" ] && echo CLASS-IDENTITY-OK
```
期待値はすべて command 自身が比較する。件数は一つも焼き付けない。

**Escalation**: `~/.local/state/agent-harness/wreck/` に別内容の既存ディレクトリがあるとき。既存のクラス履歴を上書きするのは git で戻せないので止める。それ以外は無し。

**うまくいかない時**: `render_harness.py --check` が落ちるのは登録の書き方が違うだけなので、`skills/grill-exec` の `registry.toml` 項 (52-56 行) と同じ形に合わせて再実行する。`classes.json` が壊れて読めないときは `classes.json.bak` へ退避して空で立て直し、退避した事実を run のログに残す ── 履歴を黙って捨てない。`WRECK_STATE` が未設定なら既定の状態ディレクトリを使い、試験は必ずこの環境変数で隔離する。

## Phase 2: 使い捨てコピー (スナップショット)

**対象**:
- create: `skills/wreck/scripts/snapshot.py`, `skills/wreck/scripts/tests/test_snapshot.py`
- modify: 無し
- test: `skills/wreck/scripts/tests/test_snapshot.py`

**Interfaces**:
- Consumes: 製品の tree の絶対 path (`~/Projects/TDF` または `~/Projects/MSprimary`)、`run_id`、`round`
- Produces: stdout に JSON 一個 ── `{"copy": str, "source": str, "taken": ISO8601, "base_commit": str, "dirty_entries": int, "method": "clonefile"|"plain"}`。コピーは `~/.local/state/agent-harness/wreck/runs/<run-id>/copy-<round>/`。
- 後続の phase はこの `copy` の上だけで動き、`source` には触れない。

**Acceptance**: 取った瞬間の tree が、dirty なまま、`.git` 込みでコピーされる。コピー側で `git add -A && git commit -m "wreck snapshot"` を打ち、以後の直しをその base の上に一件一 commit で積める (GC-6)。元の tree は読むだけで、一バイトも変わらない。前の実行が置いた行動側 (hook や agent 向けの矯正) はコピーから外さない ── 外したら存在しない製品を試すことになる。別セッションが元の tree を動かしても、このコピーは取った瞬間で固定されている。

**Validation**:
```bash
cd ~/harness/agent-harness
python3 -m pytest skills/wreck/scripts/tests/test_snapshot.py -q
S=$(python3 skills/wreck/scripts/snapshot.py ~/Projects/TDF --run-id vphase2 --round 1)
C=$(printf '%s' "$S" | python3 -c 'import json,sys;print(json.load(sys.stdin)["copy"])')
git -C "$C" rev-parse --is-inside-work-tree >/dev/null && echo COPY-IS-REPO
[ "$(git -C "$C" log -1 --format=%s)" = "wreck snapshot" ] && echo BASE-COMMIT-OK
[ "$(git -C "$C" status --porcelain | wc -l | tr -d ' ')" = "0" ] && echo COPY-CLEAN-AFTER-BASE
printf '%s' "$S" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert isinstance(d["dirty_entries"], int); print("DIRTY-COUNT-RECORDED")'
```
元 tree が無傷であることは live では測らない ── 別セッションが同じ tree を動かすので、件数の一致は偽の赤になる。代わりに試験側で隔離した fixture repo を作り、`snapshot.py` の前後で `find <fixture> -type f -print0 | sort -z | xargs -0 shasum` の出力が完全一致することを assert する。

**Escalation**: コピー先の空き容量が 2G を切っているとき。消すのは git で戻せないので人を呼ぶ。

**うまくいかない時**: `cp -Rc` が `Invalid argument` で落ちる (APFS でない、またはボリュームをまたぐ) なら `cp -R` に落とし、`method` に `plain` を書く。実測で 1.5G が clonefile 1.46 秒・実消費ほぼ 0、実コピー 5.55 秒・1513 MB。巡が終わったコピーは削除せず、未証明件の昇格試験 (Phase 5) がそれを使う。run が終わったら `runs/<run-id>/` ごと消す。

## Phase 3: attacker の座席と列挙

**対象**:
- create: `skills/wreck/scripts/attacker.py`, `skills/wreck/reference/attack-brief.md`, `skills/wreck/scripts/tests/test_attacker.py`
- modify: 無し
- test: `skills/wreck/scripts/tests/test_attacker.py`

**Interfaces**:
- Consumes: Phase 2 の `{"copy": ...}` だけ。走査器の所見はこの phase に入らない ── 番号順で Phase 4 はまだ走っていないので、attacker の列挙と走査の赤が合流するのは Phase 5 の突合段である。Phase 1 の ledger からクラス履歴は渡さない (GC-8)。
- Produces: `attacker.py dispatch --copy <path>` が attacker の座席を一つ投げ、stdout に JSON 一個を出す ── `{"ok": bool, "tools_count": int, "tools_list": [str], "deny_rules": [str], "hole": str|null}`。`tools_count` と `tools_list` は worker の payload 逐語で、`deny_rules` はこの dispatch が `--deny` に渡した規則の一覧、`hole` は走らなかった理由 (走ったときは null)。`tools_list` は grok の**表示名**が返る ── `--tools` に渡す filter 名とは別の語彙で、`run_terminal_cmd` は `run_terminal_command` として、`web_fetch` は `open_page` として報告される (`~/.claude/skills/seats/scripts/grok.py` 84-85 行、grok-manual §4.3 の表)。`attacker.py dispatch` の argv には `--cwd <copy>` が入り、worker は使い捨てコピーの中で動く ── 壊す対象はここで渡り、prompt には載らない。`attacker.py canary` は **その argv を一字も変えず** (`--tools` / `--deny` / `--disallowed-tools Agent` / `--cwd <copy>` すべて同じ)、`-p` に渡す **prompt だけ**を差し替えた dispatch で、prompt の全文が「自分が呼べる tool を、使ったかどうかに関わらず全部挙げて数を返せ」であり、コピーの path も brief も **prompt には載せない** (何をどこで壊すかを一語も渡さない)。`--cwd` はコピーの中で列挙するだけなので何も書かない ── コピー path が `--cwd` に乗って prompt に乗らないのがこの分離の要で、argv が同じでこそ「同じ封じ込めが bind するか」を canary で測れる。返りは同じ `{"ok", "tools_count", "tools_list", "deny_rules", "hole"}`。`WRECK_SHOW_DISPATCH=1` のときは `dispatch` も `canary` もモデルを呼ばず、代わりに `{"argv": [str], "deny_rules": [str], "tools": [str]}` を stdout に出す ── `argv` は token の配列、`tools` は `--tools` に渡す filter 名の allow-list。`attacker.py enumerate --copy <path> --out <f>` が列挙を `<f>` に書き、**同じ JSON を stdout にも一個出す** ── `[{"violation_id", "detect_id", "code_element", "repro": {"steps", "command", "observed"}|null, "attack_kind", "rule": str|null, "proven": bool}]` (`rule` は走査由来の件だけが持つ検知規則の名前で、`class match --rule` に渡す文字列はここから取る)。`repro` が null で `proven: false` なのは走査由来の件の形で、Phase 5 が合流させるときに同じ形で書く。その `<f>` が Phase 1 の `violation add --from-enumeration` が読むファイルである。この phase は `round-NN.json` を自分で書かない ── 書くのは Phase 1 の `ledger.py violation add` で、そこで `repro` は登録されて `repro_id` になる。`attack_kind` は attacker が付けた候補の札として行に残るだけで、そこから `class_ids` が決まることはない ── クラスを決めるのは Phase 5 の突合段が再現を再走した結果だけである。`round-NN.json` の行の形は Phase 1 の Produces が唯一の定義。`attack_kind` は attacker が付けた攻撃手法の種別の一語で、これが攻撃クラスの候補になる。走査器が絡まない純粋な attacker の所見には検知識別子が無いので、`attack_kind` とそれが名指すコード要素から skill が `detect_id` を作る。コード要素も定まらないときだけ照合不能として未証明のまま残す。

**Acceptance**: attacker は shell を持ち、コピーの上で成果物を実際に壊し、再現手順を返す。設計の意図とクラス履歴は brief に一語も入らない。伏せるのは skill が持つクラス履歴の記録だけで、コピーに残った行動側は製品の現状として読めるまま置く ── 見える防止をかいくぐって通った攻撃の方が証拠として強い。行動側が縛るのは製品で働く実装 agent の経路だけで、attacker の手は縛らない。その巡に立った全攻撃クラスをコピー全体に一巡させて新規違反 0 件になった時点で列挙を閉じ、新しい攻撃クラスが立っている間はその巡を続ける。

**Validation**:
```bash
set -e   # どの assert が落ちてもブロック全体が非ゼロで落ちる ── 最後のコマンドだけ見て緑になるのを防ぐ
cd ~/harness/agent-harness
python3 -m pytest skills/wreck/scripts/tests/test_attacker.py -q
WRECK_SHOW_DISPATCH=1 python3 skills/wreck/scripts/attacker.py dispatch --copy /tmp/nonexistent > /tmp/wreck-dispatch.json
python3 - /tmp/wreck-dispatch.json <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
argv, deny, tools = d["argv"], d["deny_rules"], set(d["tools"])
assert "grok-4.6" in argv, "model is pinned at the dispatch site, not left to the host"
i = argv.index("--effort"); assert argv[i + 1] == "high", "effort is pinned at the dispatch site"
assert "--permission-mode" not in argv, "--permission-mode silently cancels the work while exiting 0"
want = {"Bash(rm *)", "Bash(curl *)", "Bash(wget *)", "Bash(nc *)", "Bash(ssh *)",
        "Bash(scp *)", "Bash(git push *)", "Write", "Edit"}
assert set(deny) == want, f"deny is this closed list, not one token: {sorted(set(deny) ^ want)}"
heads = {"Bash", "Write", "Edit", "Read", "Grep", "Glob", "WebFetch", "NotebookEdit"}
for r in deny:
    assert r.split("(")[0] in heads, f"a rule whose head is not a claude tool name is inert: {r}"
    j = argv.index(r); assert argv[j - 1] == "--deny", f"{r} is not attached to a --deny: {r}"
bound = {"read_file", "grep", "list_dir", "run_terminal_cmd"}
assert tools == bound, f"allow-list is the four the attacker needs and no web tool: {sorted(tools)}"
assert "--tools" in argv, "the allow-list must reach the CLI; no --tools is the 32-tool default set"
k = argv.index("--tools")
assert set(argv[k + 1].split(",")) == bound, f"--tools carries that same list in argv: {argv[k + 1]}"
assert argv.count("--tools") == 1, "--tools cannot be repeated; comma-separation is the only multi-tool form"
assert "--disallowed-tools" in argv, "depth 0 needs --disallowed-tools Agent at the dispatch site"
m = argv.index("--disallowed-tools")
assert argv[m + 1] == "Agent", "depth 0 is --disallowed-tools Agent, not --no-subagents"
assert "--no-subagents" not in argv, "--no-subagents does not disable subagents (grok-manual 4.3c)"
assert "--cwd" in argv, "the attacker works inside the disposable copy; --cwd must carry that copy path"
n = argv.index("--cwd")
assert argv[n + 1] == "/tmp/nonexistent", f"--cwd is the copy under attack, taken from --copy: {argv[n + 1]}"
print("DISPATCH-CONTAINED")
PY
WRECK_SHOW_DISPATCH=1 python3 skills/wreck/scripts/attacker.py canary --copy /tmp/nonexistent > /tmp/wreck-canary.json
python3 - /tmp/wreck-dispatch.json /tmp/wreck-canary.json <<'PY'
import json, sys
a = json.load(open(sys.argv[1]))["argv"]
b = json.load(open(sys.argv[2]))["argv"]
def flags(argv):                       # every token except the -p prompt value
    out, i = [], 0
    while i < len(argv):
        if argv[i] == "-p":
            i += 2; continue
        out.append(argv[i]); i += 1
    return out
assert flags(a) == flags(b), f"canary shares every containment flag; only -p differs: {set(map(str,flags(a))) ^ set(map(str,flags(b)))}"
assert "--cwd" in b and b[b.index("--cwd") + 1] == "/tmp/nonexistent", "canary shares --cwd <copy> for containment parity"
assert "-p" in b, "canary carries an enumerate-only prompt via -p"
canary_prompt = b[b.index("-p") + 1]
assert "/tmp/nonexistent" not in canary_prompt, "the copy path rides --cwd only; it never enters the canary prompt"
print("CANARY-ARGV-PARITY")
PY
```
allow-list が実際に bind したかは**先行 canary で測る** ── `tools_list` は座席を投げたあとの payload にしか無いので、本体の返り値で門を作ると攻撃を走らせてからでないと判定できない。`canary` は本体と同じ封じ込め argv (`--cwd <copy>` を含む) に、`-p` の enumerate だけの prompt を載せた別 process である ── コピー path は `--cwd` に乗るが prompt には載らず、brief も渡さない。だから voided な巡 (22 本、Write/Edit が戻る) でも canary は「自分の tool を挙げて数える」以外を指示されておらず、コピーを読みも書きもしない ── 持ち出す物は prompt が指していない。そして voided/32/6 未満と出た canary はその巡を `hole` にして本体を投げないので、封じ込めの破れは本体が走る前に捕まる。その返りを偽 payload の試験で門にする ── `tools_list` が **表示名の集合** `{read_file, grep, list_dir, run_terminal_command, search_tool, use_tool}` と一致すること (`search_tool` と `use_tool` は `--tools` に関わらず常駐するので void の印ではない、grok-manual §4.3a)、`tools_count` が 22 (allow-list 丸ごと無効化) でも 32 (`--tools` が CLI に届かず) でもないこと、そして 6 未満の数は bind ではなく**使えない canary** として扱うこと (count canary は本題の傍らだと「使った tool だけ」を返して劣化すると測られている、grok-manual §4.3)。どれかが外れた入力で `attacker.py dispatch` が `hole` を立てて座席を投げないことを assert する。本体の返りの `tools_count` / `tools_list` は payload 逐語の記録として残すが**門にはしない** ── 破壊が本題の巡では worker が「使った tool だけ」を返して劣化し、canary が enumerate 専用で数える六件とは一致しない。ここで一致を要求すると、bind して実際に走った攻撃を毎回穴にして Acceptance が立たなくなる (grok-manual §4.3、下の Escalation の「最後の砦」の議論)。門は先行 canary の一致判定と、使い捨てコピーという cwd と、二つの trigger だけである。クラス履歴が漏れないことは試験で測る: 既知クラスを 3 件積んだ ledger を用意し、`attacker.py brief` の出力にどの `class_id` も `repro_id` も `steps` も現れないことを assert する。出力文字列に対する `in` 判定なので機械で決まる。

**Escalation**: attacker がコピーの外の path へ書こうとしたとき。本番 tree への書き込みは git で戻せない可能性があるので即時に止める。`--deny` に渡すのは閉じた九件 ── `Bash(rm *)` / `Bash(curl *)` / `Bash(wget *)` / `Bash(nc *)` / `Bash(ssh *)` / `Bash(scp *)` / `Bash(git push *)` / `Write` / `Edit`。`Write` と `Edit` を落とすので、コピーを壊す手は全部 `run_terminal_cmd` を通る。web 系は deny に載せない ── 規則の語彙は claude の tool 名なので grok の `web_search` / `web_fetch` を名指しても効かない。web は `--tools` の allow-list を `read_file,grep,list_dir,run_terminal_cmd` の四つに閉じて落とし、**効いたかどうかは返り値で測る** (下)。送信を deny に入れないまま「送信できるだけだから deny で足りる」と書くと、塞いだつもりの経路が開いたままになる。**使い捨てコピーが守るのは製品であって attacker ではない** ── コピーの中身は attacker にとって信頼できない入力で、製品の tree に仕込まれた文言が attacker を乗っ取りにくることがある。守りは読む側ではなく**出口**に置く: 乗っ取られた attacker にできることはコピーの外への書き込みと外部送信だけなので、`--deny` の封じ込めと この Escalation で対処する (GC-11)。ただし **prefix の deny は名指した経路しか塞がない** ── python の socket 一行のような経路は列挙できないので、封じ込めをこの一覧だけに乗せない。人を呼ぶ trigger を二つにする: コピーの外の path へ書こうとしたときと、**コピーの外へ送信しようとしたとき**。送信の試みは一件でも Escalation とし、その巡の attacker をそこで止める。加えて deny 規則は書いただけでは効いているか分からない ── seats の SKILL.md が 「a bare prefix is never validated, so a misspelled rule exits 0 and protects nothing」と測っているとおり、綴り違いの規則は exit 0 のまま何も守らない。そこで封じ込めを deny の一覧に乗せず、**巡ごとの先行 canary で測る**: `attacker.py canary` を先に走らせ、返った `tools_list` が表示名の集合 `{read_file, grep, list_dir, run_terminal_command, search_tool, use_tool}` と一致し、`tools_count` が 22 (allow-list 丸ごと無効化) でも 32 (`--tools` が CLI に届かず) でもなく 6 未満でもないことを確かめ、外れた巡は `hole` を立てて attacker を走らせない。**表示名で測るのが要**で、`--tools` に渡す filter 名 `run_terminal_cmd` / `web_fetch` を `tools_list` に探すと、bind した巡まで外れて attacker が一度も走らない ── grok は `run_terminal_command` / `open_page` の側で報告する。canary の prompt は enumerate だけにする ── 本題の傍らに置いた count canary は「使った tool だけ」を返して劣化すると測られており、その形は void した 22 本を見逃す (grok-manual §4.3)。deny の綴りは別に、規則の頭が claude の tool 名 (`Bash` `Write` `Edit` `Read` `Grep` `Glob` `WebFetch` `NotebookEdit`) のどれかであることを dispatch 前に照合する。**括弧の中の綴り違いはこの照合でも拾えず、canary も「同じ argv が bind する」ことしか示さない** ── canary と本体は別 process なので、この巡のこの process が bind した証明にはならない。だから封じ込めの最後の砦をここに置かない ── 最後の砦は使い捨てコピーという cwd と、上の二つの trigger である。attacker の出力を skill が信用してそのまま実行する経路は作らない ── 列挙は必ず `violation add --from-enumeration` の一本道を通り、再現手順はコピーの上で再走して確かめる (Phase 5 の突合)。

**うまくいかない時**: grok が落ちている巡は `--substitute-runtime grok=codex` に落とし、その巡を fallback run として記録する (codex は per-tool allow list を持たず sandbox だけなので、許可が広がることを記録に残す)。両方落ちているときは列挙を空にせず**穴**として記録して止める ── 走らなかった attacker を「何も見つからなかった」と書かない (GC-4)。brief が 200K を超えるときは対象 path を分割して複数回に分け、一回の dispatch を cliff の下に収める。

## Phase 4: 走査器の取り込み

**対象**:
- create: `skills/wreck/scripts/scanners.py`, `skills/wreck/reference/scanners.json`, `skills/wreck/scripts/tests/test_scanners.py`
- modify: 無し
- test: `skills/wreck/scripts/tests/test_scanners.py`

**Interfaces**:
- Consumes: Phase 2 が stdout に出した `{"copy": str, ...}` の `copy` (走査はこのコピーの上だけで走り、`source` には触れない)。exsource shelf `~/Projects/exsource-shelf/rows/` の行 JSON。`reference/scanners.json` が持つのは run id `r-20260917-attack-guards` と、行ごとに pin した版だけで、規範の中身も行の一覧も持たない (GC-9)。
- **名簿を手で選ばない。**`scanners.py roster --out <f>` が `~/Projects/exsource-shelf/rows/` の行 JSON を全部読み、`run == "r-20260917-attack-guards"` かつ `shelf == "transplant"` の行を返す。`<f>` の形は `[{"id": str, "path": str, "url": str}]` で、`id` は行 JSON の `id` 逐語 (例 `r-20260917-attack-guards-code-github-032`)、`path` はその行の `path` 欄、`url` は `source-urls` の一本目。**これが取り込む全件であり、skill がこの中から選び直すことはしない。**採用行の一部だけを検知部品にするのは、選んだ根拠がどの phase にも書けないので禁じる。
- `transplant` は棚の層名で、`~/Projects/exsource-shelf/README.md` が「a working artefact that passed one smoke test in an isolated cwd」と定義している。ただしその smoke は行 JSON の `smoke.log` が記録しているとおり `head -n 40 README.md` を `sandbox-exec -n no-network` で走らせたものなので、**保証しているのは「clone がローカルに在って README を持つ」ところまでで、道具として走ることではない。**走るかどうかは `probe` が下の四値で記録する。残る `shelf == "knowledge"` の行は論文・データセット・製品ページで、コピーの上で走らせる対象ではないので名簿に入らない。
- 行は**行 id で引き、名前の文字列では引かない** ── `AgentSec` は同名 repo が四本以上あり、`Traceback` は同名の VS Code 拡張と衝突する。各行の clone の在処は行 JSON の `path` 欄が指す。
- Produces: `scanners.py probe --copy <path> --out <f>` が `<f>` に書くのは、この配列そのもの一個 ── `[{"detect_id", "code_element", "rule", "scanner_row", "status"}]`。走査器ごとの入れ子にはしない。`scanner_row` は名簿の `id` 逐語。**status は四つ**で、それぞれ行の形が違う:
  - `ok` ── 所見が一件出て、それが名指すコード要素も定まった行。`detect_id` と `code_element` を両方必ず持つ。
  - `unlocatable` ── 所見は出たが、名指すコード要素が定まらなかった行。`detect_id` は持ち (走査器が安定した識別子を返さないときは走査規則の名前から skill が作る)、`code_element` は null。frame の「コード要素も定まらないときだけ照合不能として未証明のまま残す」がこの行で、**赤ではあるが箇所が無いので、違反にも畳みにもしない** (Phase 5)。
  - `clean` ── 起動できて所見がゼロだった行。`detect_id` も `code_element` も null。
  - `unevaluated` ── 起動できなかった行。同じく両方 null (GC-4)。
  名簿の各行はそれぞれ最低一行を必ず出す ── 行が無いことで「起動して所見ゼロ」と「起動できなかった」の区別がつかなくなるのを防ぐ。所見が複数出た走査器は `ok` または `unlocatable` の行を所見の数だけ出す。

**Acceptance**: `scanners.py roster` が返した名簿の全行について `probe` が四値のいずれかを最低一行記録し、`ok` の行は `detect_id` と `code_element` を両方持ち、`unlocatable` の行は `detect_id` を持って `code_element` が null、`clean` と `unevaluated` の行は両方 null である。**名簿の全行が `clean` または `unevaluated` で終わるのも合格**で、その巡は走査由来のクラスを立てず attacker の列挙だけで回す (下の「うまくいかない時」)。一本以上が動くことを合格条件にしない ── 名簿の大半は agent 実行時の red-team 道具・ベンチマーク・データセットであって、製品ソース木を走査して所見を列挙する器ではない。`~/Projects/exsource-shelf/rows/r-20260917-attack-guards-code-github-014.json` の `claim` は Shannon について「That is a CI severity gate, not a failing unit test/fixture checked into the target repo per finding.」と記録し、`r-20260917-attack-guards-code-github-032.json` は Visa VVAH について「they do not claim automatic upstream unit-test generation.」と記録している。**走査所見が一件も出ない巡が普通に起こる前提で組む。**走査の赤だけでは資産にしない ── 資産の一単位になるのは attacker が実際に壊して再現手順が出たものだけ。

**Validation**:
```bash
cd ~/harness/agent-harness
python3 -m pytest skills/wreck/scripts/tests/test_scanners.py -q
python3 skills/wreck/scripts/scanners.py roster --out /tmp/roster.json
S=$(python3 skills/wreck/scripts/snapshot.py ~/Projects/TDF --run-id vphase4 --round 1)
C=$(printf '%s' "$S" | python3 -c 'import json,sys;print(json.load(sys.stdin)["copy"])')
python3 skills/wreck/scripts/scanners.py probe --copy "$C" --out /tmp/scan.json
python3 - <<'EOF'
import json, glob, os
# route 1: the roster the skill itself derived
roster = {r["id"] for r in json.load(open("/tmp/roster.json"))}
# route 2: the shelf read again here, independently of the skill's code
want = set()
for f in glob.glob(os.path.expanduser("~/Projects/exsource-shelf/rows/*.json")):
    d = json.load(open(f))
    if d.get("run") == "r-20260917-attack-guards" and d.get("shelf") == "transplant":
        want.add(d["id"])
assert want, "the shelf returned no transplant row for this run; the roster cannot be derived"
assert roster == want, f"roster must be every transplant row, not a hand-picked subset: {sorted(roster ^ want)}"
d = json.load(open("/tmp/scan.json"))
assert isinstance(d, list), "probe --out is the array Interfaces declares, not a nested object"
rows = {r["scanner_row"] for r in d}
assert rows == want, f"probe must record every roster row: {sorted(rows ^ want)}"
for r in d:
    s = r["status"]
    assert s in ("ok", "unlocatable", "clean", "unevaluated"), f"status is four-valued, got {s}"
    if s == "ok":
        assert r["detect_id"] and r["code_element"], "an ok row carries both detect_id and code_element"
    elif s == "unlocatable":
        assert r["detect_id"], "unlocatable is a finding, so it carries the skill-made detect_id"
        assert r["code_element"] is None, "unlocatable means the code element did not resolve"
    else:
        assert r["detect_id"] is None and r["code_element"] is None, f"a {s} row carries neither"
print("SCANNER-OK")
EOF
```

**Escalation**: 無し。走査器の導入は git で戻せる。

**うまくいかない時**: 名簿の行の clone が `path` に無い (`~/exsource-smoke/` を消した後など) なら、その行を `unevaluated` として記録し、赤にも緑にも数えない (GC-4) ── 棚を取りに行き直さない。PyPI に届かない環境では shelf 行に pin した版をローカル wheel から入れる。それも無い巡はやはり `unevaluated`。名簿の全行が起動できない巡は、走査由来のクラスを立てずに attacker の列挙だけで巡を回す。同じ行が巡をまたいで `unevaluated` を繰り返すときは理由をその行に残し、**その行の clone か pin した版か対象のコード要素か実行環境のどれかが変わった巡だけ再試行する** ── 変化が無い巡は理由を記録して省く。frame が未証明件と赤待ちの再試行に置いたのと同じ規則を、名簿にもそのまま使う。

## Phase 5: 突合・グルーピング・根・反証

**対象**:
- create: `skills/wreck/scripts/round.py`, `skills/wreck/scripts/refute.py`, `skills/wreck/scripts/promote.py`, `skills/wreck/scripts/tests/test_round.py`, `skills/wreck/scripts/tests/test_refute.py`, `skills/wreck/scripts/tests/test_promote.py`
- modify: `skills/wreck/SKILL.md` (巡回の手順を書く)
- test: 上記三本

**Interfaces**:
- Consumes: Phase 2 の `{"copy": str, "base_commit": str}` (直し・反証・昇格はすべてこの `copy` の上で行い、`base_commit` が一件一 commit の土台になる)、Phase 3 の `attacker.py enumerate --out <f>` が書いた列挙ファイル、Phase 4 の `scanners.py probe --out <f>` が書いた走査結果の配列 (`[{"detect_id", "code_element", "rule", "scanner_row", "status": "ok"|"unlocatable"|"clean"|"unevaluated"}]`、どちらも path で受け取る)。**列挙に合流させるのは `status: "ok"` の行だけ**で、`clean` と `unevaluated` は走査器が一本走ったことの記録であって違反ではない、Phase 1 の ledger
- Produces: `round.py order --dry-run` が巡の手順名を一行一語で出す (`match` / `group` / `resolve` / `refute` / `handoff` / `promote` / `behavior` / `close`)。`round.py match --run <id> --round <n> --out <dir>` は記録した再現をコピーの上で再走し、`<dir>/<repro_id>.json` に一再現一ファイルで Phase 1 の `class match --steps-file` が受ける JSON を書く ── `class match` は一度に一個しか受けないので、束ねずファイルを分ける。その JSON を書くのはこの段だけ。続けて各ファイルを `class match --steps-file <dir>/<repro_id>.json --create` に渡し、返った `class_id` を `violation set --run <id> --round <n> --violation <violation_id> --class-ids <csv>` で該当違反に書く。`repro_id` が null の走査だけの件はこの再走を通らず、その行の `rule` を `class match --rule <rule> --create` に渡して `kind: "scanner-rule"` のクラスを引き当て、同じ `violation set --run <id> --round <n> --violation <violation_id> --class-ids <csv>` で書く ── 突合を通らない違反を `class_ids` 空のまま巡に残さない。巡ごとの決着 ── 各違反に `class_ids` / `fix_commit` / `guard_path` / `fixture_path` / `proven` (bool。attacker が壊して一単位になった件だけ true、走査の赤だけの件は false)、各クラスに `root_banned` / `root_handoff` / `behavior_side` / `reban` (行動側の段が封じ直しの確認結果を書く ── 確認できたら `{"confirmed": true, "reason": null}`、できなければ `confirmed: false` と理由。これが `marks list` の四つ目の印と Phase 8 の `reban_unconfirmed` の出所)、巡の閉鎖記録

**Acceptance**: 以下がこの順で起き、順序が入れ替わらない。

1. **突合** ── 列挙が閉じた直後、グルーピングと根の主張より前 (GC-8)。記録した再現手順を、その巡で attacker が作業したあとのコピーで再走し、同じ事象が起きるかで同じ手続きかを判定する。手順書の言い換えを読んで AI が同一視することはしない。新しい箇所が出なくなるまで再走を続け、列挙外の箇所に同じ事象が出たらその巡の列挙に足して同じクラスの再発として扱う。列挙から外れるのは引き継いだ一単位のフィクスチャ走査の観測だけで、再走で見つかった件はそれに当たらない。Phase 4 の走査所見が列挙に合流するのもこの段で、**合流させるのは `status: "ok"` の行だけ** ── `clean` と `unevaluated` の行は走査器が一本走ったことの記録であって赤ではないので、畳みにも列挙にも入れず、走査規則クラスも立てない (GC-4)。`unlocatable` の行は赤ではあるが名指す箇所が無く、違反の同一性は検知識別子とコード要素の両方で見ると決めてある (GC-5) ので、畳みにも列挙にも入れず走査規則クラスも立てない ── frame の言う**照合不能**で、`round.py match` が `runs/<run-id>/unlocatable-NN.json` に `[{"scanner_row", "detect_id", "rule"}]` として未証明のまま残し、次の巡でその行の再試行条件 (Phase 4 の「うまくいかない時」) が変わっていれば再び `probe` に掛ける。防止スクリプトは書かない ── 直す箇所が無いものに反転形は書けない。`ok` の行のうち `detect_id` と `code_element` が attacker の列挙のどれかと同じ箇所を指すならその違反の検知識別子として畳み、どれとも一致しない赤は `proven: false` の違反として列挙に足す ── 書き先は attacker の列挙と同じで、`repro` を null にした同じ形の列挙ファイルを作って `violation add --from-enumeration` に渡す。台帳へ載る経路を二つにしない。走査だけの赤は条件 1 に数えないが、直す対象からは外さない。コード要素が改名・移動していても再現手順が同じ事象を起こすなら同じクラスとし、移動は git の rename 検出で裏を取る。
2. **グルーピング** ── 単位は攻撃クラスとは独立に skill が決めてよい。
3. **根本から順に解決** ── 違反ごとに一つの commit、防止スクリプト同梱 (GC-6)。
4. **反証** ── 直したコピーに同じ攻撃クラスを、グルーピングも直しも伏せて再度走らせる。同クラスの新違反が一件出た時点で打ち切り、根ではなかったと確定する。走査由来のクラスの反証は、直したコピーでその走査規則を再走して新しい赤を見ることで、その規則が指す穴を attacker に壊させにいくことではない。
5. **禁止と引き渡し** ── 反証されたら直しは巻き戻さず、そのクラスについて AI の根本判断を禁じ、証拠を添えて日本語で人に渡す (GC-3)。禁止は人が根を返すまで続き、巡と製品をまたいでも続く。人が返した根も同じ手続きで反証する ── 根が返ってきただけでは解けない。解けるのはその反証で同クラスの新違反が一件も出なかった時点だけで、新違反が出たらその根も根ではなかったとして禁止を続ける。反証はその根が指す製品のコピーで行い、今渡されている製品が違うなら、その製品への実行まで反証を待つ ── 禁止はその間も続き、違う製品の最新 tree で代用しない。人の根が複数の攻撃クラスにまたがるときは、新違反が出たクラスの根だけ差し戻して禁止を続け、他のクラスはその根で確定させる。人が「残件は違反ではない」と返したときは反証にかけず、誰がいつ何を例外にしたかを資産に残す (GC-2)。
6. **昇格** ── 未証明の件は、直し済み tree の新しいコピーでその件の直しだけを git で戻した状態で再現を試す。通ったら、戻したコピーでその走査規則が同じ箇所で赤を出すことと、戻す前の直し済みコピーでは同じ攻撃が通らないことの二観測が揃ったときだけ昇格させる。昇格後のクラスは二つになり、新しいクラスの根はその場で反証し直す。昇格した一件は違反一件のまま二つのクラスを併記し、二件には割らない。二観測の両方が揃わない再現は昇格させず、そこで終わりにもしない ── 直ったままの tree でも通る攻撃は、その攻撃手法の種別を持つ別の違反として通常の列挙に入れる。資産に増えるのは攻撃の反転形一本とフィクスチャ一組だけで、走査型は受け入れ条件に残る。昇格試験で出た赤は製品での再発ではないので、巡をまたいだ再発に数えず行動側を作る契機にしない。
7. **行動側** ── 同じ攻撃クラスが巡と実行と製品をまたいで再発したときだけ作る。再発した製品の tree に、その製品で働く実装 agent を縛る形で置く。二本目は足さず、効かなかった一本目をその再現で直し、同じ攻撃クラスの手続き全体を封じ直す。封じ直しの確認は、そのクラスの**製品コードの直しだけ**を戻したコピーで、防止スクリプトがそのクラスの各再現に識別子付きの赤を出すところまで。防止スクリプトとフィクスチャは HEAD のまま残す ── 一件一 commit (GC-6) を丸ごと戻すと防止スクリプトまで消え、赤が出ないのが直ったからか防止が消えたからか分からなくなる。製品コードの直しだけを戻せず他の件や後の commit と差分が重なるときは、重なった差分ごと戻して代用せず、その再現は未評価として持ち越す。今のコピーで走らせられない再現も未評価とし、赤にも緑にも数えない (GC-4)。履歴の再現に未評価が残っていても、評価できた再現が一件以上あり、それが全て識別子付きの赤なら確認は完了とし、未評価の分は次の実行へ持ち越す。
8. **閉鎖** ── その巡に立った全攻撃クラスをコピー全体に一巡させて新規違反 0 件になった時点で閉じる。突合で足した件を直したあとも、この閉鎖走査で閉じる。昇格は列挙外の手続きなのでその巡の閉鎖判定には加えず、次の巡から全攻撃クラスに数える。

**Validation**:
```bash
cd ~/harness/agent-harness
python3 -m pytest skills/wreck/scripts/tests/test_round.py skills/wreck/scripts/tests/test_refute.py skills/wreck/scripts/tests/test_promote.py -q
O=$(WRECK_STATE=$(mktemp -d) python3 skills/wreck/scripts/round.py order --dry-run | paste -sd, -)
[ "$O" = "match,group,resolve,refute,handoff,promote,behavior,close" ] && echo ORDER-OK
```
`ORDER-OK` は突合がグルーピングと根より前にあることを command 自身が判定する。反証の打ち切り (新違反一件で止まる) と、例外が人の返答まで一件を止めることは、試験で状態遷移として assert する。

**Escalation**:
- 例外を作る判断が要るとき ── 必ず人に確認をとり、その一件は返答まで止める (GC-2)。これは反証でも昇格でも解除しない。
- 反証されたクラスの根 ── AI が根を主張せず、証拠を添えて人に渡し、返答を待つ。ただし他のクラスの解決と、違反ごとの防止スクリプト・フィクスチャ・箇所の直しは止めずに続ける。
- それ以外は自走する。直しも commit もコピーの上なので git で戻せる。

**うまくいかない時**: 未証明の件でその件の直しだけを git で戻せないときは、より大きい差分を戻して代用しない。未証明のまま受け入れ条件に残し、その覆っている commit が触れた path を後の commit が触った巡だけ再試行し、変化が無い巡は理由を記録して試行を省く。別製品の赤待ちの再試行も同じ形で、防止スクリプトかフィクスチャか対象のコード要素か別製品の実行環境のどれかが変わった巡だけ行い、変化が無い巡は理由を記録して省く。人の根が返らないまま完了に達したら、禁止と未返答の印を次の実行へ引き継ぎ、同じ証拠のまま日本語で再提示する ── 人の返答を待って巡を延ばすことはしない。

## Phase 6: 資産と受け入れ条件への書き出し

**対象**:
- create: `skills/wreck/scripts/assets.py`, `skills/wreck/scripts/tests/test_assets.py`, `~/Projects/wreck-assets/` (資産置き場、`exsource-shelf` と同じ位置付けで製品の外)
- modify: `~/Projects/TDF/contract/error_catalogue.json`, `~/Projects/TDF/pipeline/scripts/error_checks/<detect_id>.py`
- test: `skills/wreck/scripts/tests/test_assets.py`

**Interfaces**:
- Consumes: Phase 5 が決着させた違反 (`guard_path` / `fixture_path` / `proven`)
- Produces:
  - 製品側の受け入れ条件 ── TDF は `contract/error_catalogue.json` の `types[]` に `{"id": <detect_id>, "status": "promoted"}` を足し、`pipeline/scripts/error_checks/<detect_id>.py` に `check()` を置く。これは `pipeline/scripts/evaluation_contract.py` 74-86 行が既に要求している形で、今は `types` が 0 件・`error_checks/` が `__init__.py` だけなので、最初の防止スクリプトがその最初の住人になる。
  - 資産側 ── `~/Projects/wreck-assets/<class_id>/` に防止スクリプト一本、フィクスチャ一組、日本語の説明 `README.ja.md`。説明の無い組は入れない (GC-7)。
  - 同じ手続きで別のコード要素に通った件が同じ巡に並ぶときは、件ごとに作らずクラスに一本一組を置き、並んだ全コード要素が赤になるまで広げる。

**Acceptance**: TDF の機械化された受け入れ入口に最初の住人が入り、`evaluation_contract.py` の `check()` が通る。防止スクリプトはフィクスチャで赤になり、直す前のコピーでも赤になる ── 攻撃が通っていないスクリプトは資産にしない。attacker が壊せた件だけが資産に入り、壊せなかった件の防止スクリプトは未証明の印付きで受け入れ条件に残り資産には入らない。説明の無い組は `assets.py` が拒む。別の repo (MSprimary) でその防止スクリプトを走らせられる形になっている。

**Validation**:
```bash
cd ~/Projects/TDF
python3 -m pytest pipeline/tests -q
python3 - <<'EOF'
import json, pathlib
c = json.loads(pathlib.Path("contract/error_catalogue.json").read_text())
promoted = [t for t in c.get("types") or [] if t.get("status") == "promoted"]
assert promoted, "catalogue has no promoted type"
for t in promoted:
    p = pathlib.Path("pipeline/scripts/error_checks") / f"{t['id']}.py"
    assert p.exists(), f"promoted {t['id']} has no detector file"
print("PROMOTED-OK")
EOF
cd ~/harness/agent-harness
python3 -m pytest skills/wreck/scripts/tests/test_assets.py -q
A=$(mktemp -d); mkdir -p "$A/cls-x"; : > "$A/cls-x/guard.py"; : > "$A/cls-x/fixture.json"
python3 skills/wreck/scripts/assets.py gate --shelf "$A"; [ $? -eq 1 ] && echo NO-JA-REJECTED
printf 'これは説明です。\n' > "$A/cls-x/README.ja.md"
python3 skills/wreck/scripts/assets.py gate --shelf "$A" && echo JA-ACCEPTED
```
`pytest pipeline/tests -q` は exit code で判定する。件数 (40) は別セッションが動かせるので期待値に焼かない。

**Escalation**:
- TDF は本番の tree で、別セッションが同時に作業している。受け入れ条件への書き込みは `contract/error_catalogue.json` と `pipeline/scripts/error_checks/` の二箇所だけに限り、それ以外の path には触れない。他のファイルに変更が要ると分かった時点で止めて人に言う。
- MSprimary へ書くときは PII 4 層運用に従う。値は画面とログに出てよいが repo と commit には入れない。値が repo へ入りそうになったら止める (git で戻せても、commit は外へ出る)。

**うまくいかない時**: `error_catalogue.json` が別セッションに書き換えられていたら、読み直して自分の一件だけを足し直す (差分の付け直し)。TDF の既存試験が自分の変更と無関係に赤なら、その赤を記録したうえで自分の一件の緑だけを `pytest pipeline/tests/test_error_checks.py -q` で見る ── 他人の赤を自分の合否にしない。資産置き場が無ければ作る。`~/Projects/wreck-assets` が既に別用途で存在したら止めて人に言う。

## Phase 7: 本番一巡目と四つの観測

**対象**:
- create: `skills/wreck/scripts/done.py`, `skills/wreck/scripts/tests/test_done.py`
- modify: `skills/wreck/SKILL.md` (完了判定の節), `~/.local/state/agent-harness/wreck/classes.json` (実行で育つ), `~/Projects/wreck-assets/` (実行で育つ)
- test: `skills/wreck/scripts/tests/test_done.py`

Phase 1-6 で組んだ物を本物の製品 TDF に一度向ける phase。新しく書くコードは `done.py` 一本だけで、残りは既に在る物を動かす。`done.py` は観測器であって判定者ではない ── 四つが揃ったかを ledger から読んで三値で返すだけで、違反かどうかを判断しない (GC-2)。

**Interfaces**:
- Consumes: Phase 5 の `round.py` が閉じた巡 (`runs/<run-id>/round-NN.json`)、Phase 6 の `assets.py` が書いた資産と受け入れ条件、Phase 1 の `classes.json`
- Produces:
  - `runs/<run-id>/criteria-NN.json`: `{"round": int, "product": str, "role": "counted"|"confirm", "c1": {"state": "met"|"unmet", "violation_ids": [str]}, "c2": {"state": "met"|"unmet"|"unevaluated", "pairs": [{"violation_id": str, "guard_path": str, "fixture_path": str, "red_on_fixture": bool, "red_on_pre_fix_copy": bool}]}, "c3": {"state": ..., "commits": [{"violation_id": str, "fix_commit": str, "product_suite_green": bool}]}, "c4": {"state": ..., "observations": [{"violation_id": str, "other_product": str, "detect_id": str, "exit": 0|1|2}]}, "counts_toward_completion": bool}`
  - CLI: `done.py round --run <id> --round <n>` ── 四つを観測して `criteria-NN.json` を書き、**同じ JSON を stdout にも一個出す** (後続の phase と Validation はどちらから読んでもよい)。揃えば exit 0、揃わなければ exit 1、観測そのものが走らせられなければ exit 2 (GC-4)
  - CLI: `done.py fixture --case <name> --run <id> [--round <n>]` ── 隔離した状態ディレクトリに観測用の ledger を組み立てる試験専用の入口。`WRECK_STATE` が未設定なら何もせず exit 2 で落ちる ── 本番の状態を試験が踏まないようにするため。`--case` は `all-met` / `scanner-only` / `other-product-unreachable` / `counted-then-confirm` / `confirm-with-carryover` / `counted-then-breaks` / `never-c1` / `sweep-unrunnable` / `promoted-class` の九つ。

**Acceptance**: TDF の使い捨てコピーに対して巡が一つ閉じ、その巡について四つが観測されて `criteria-01.json` に残る。四つの中身は done_criteria の逐語どおり:

1. **owner が名指ししていなかった違反が一つ以上** ── 満たすのは attacker が壊して一単位になった件に限る。走査だけが赤で attacker が壊せていない件は、未認知であっても数えない。重大性の下限は置かない ── 攻撃で壊れて一単位になったなら、未認知であることだけで満たす。
2. **attacker が壊せた違反ごとに防止スクリプト一本とフィクスチャ一組** ── フィクスチャで赤、直す前のコピーでも赤。走査だけが赤で attacker が壊せなかった件はここから外し、直して走査の赤が消えればその巡の解決には数える。同じ手続きで別コード要素に通った件が並ぶときは件ごとに作らず、クラスに一本一組を全コード要素が赤になるまで広げる。
3. **直しが製品の tree に入り防止スクリプトが緑** ── 新しい防止スクリプトの緑に加えて、製品の既存試験と受け入れ条件も全て緑。走れなかったものは未評価であって緑ではない。この緑は違反ごとの修正 commit ひとつずつで満たす (GC-6)。
4. **もう片方の製品からその一単位を走らせてフィクスチャの赤が再現** ── 防止スクリプトがその違反の検知識別子を出した赤だけを数える。依存不足・パス不一致・起動失敗で走れなかったものは未評価であって赤ではない。識別子は走査規則側が一致すれば足り、元の製品のコード要素名まで一致する必要はない ── 別の製品に元のコード要素は無い。組が含むコード要素の識別子が一つ赤になれば足りる。

根が反証されたグループも、緑になった元の件はその巡の解決に数える。根の引き渡しが未返答でも四つが揃えば一巡完了と観測してよい ── 止まっているのは根の帰属であって列挙された違反ではない。前の巡の未証明が証明できた件 (昇格) は四つを揃える対象ではなく、解決済みの件に資産を足す後追いの手続きとして数える。

**Validation**:
```bash
cd ~/harness/agent-harness
python3 -m pytest skills/wreck/scripts/tests/test_done.py -q
python3 scripts/skillctl.py validate --all 2>&1 | grep -qE '^VALID [0-9]+ skills$' && echo VALIDATE-OK

# 観測器が三値で返すことを隔離した状態で確かめる。本番の run には依存しない。
W=$(mktemp -d)
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py fixture --case all-met --run r-t --round 1
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py round --run r-t --round 1 && echo ALL-MET-EXIT0
grep -q '"counts_toward_completion": true' "$W/runs/r-t/criteria-01.json" && echo C-TRUE-OK

WRECK_STATE="$W" python3 skills/wreck/scripts/done.py fixture --case scanner-only --run r-t --round 2
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py round --run r-t --round 2; [ $? -eq 1 ] && echo SCANNER-ONLY-UNMET
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if d["c1"]["state"]=="unmet" else 1)' "$W/runs/r-t/criteria-02.json" && echo C1-RECORDED-UNMET

WRECK_STATE="$W" python3 skills/wreck/scripts/done.py fixture --case other-product-unreachable --run r-t --round 3
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py round --run r-t --round 3; [ $? -eq 2 ] && echo UNEVALUATED-IS-2

# 本番の巡。run-id は ledger が持っているものを読み、焼き付けない。
R=$(python3 skills/wreck/scripts/ledger.py runs --latest)
python3 skills/wreck/scripts/done.py round --run "$R" --round 1; E=$?
[ "$E" = 0 ] || [ "$E" = 1 ] || [ "$E" = 2 ] && echo ROUND1-EXIT-THREE-VALUED
[ -f "$HOME/.local/state/agent-harness/wreck/runs/$R/criteria-01.json" ] && echo ROUND1-CRITERIA-WRITTEN
```
`ALL-MET-EXIT0` / `SCANNER-ONLY-UNMET` / `UNEVALUATED-IS-2` が三値の要求 (GC-4) を command 自身で判定する。本番の巡は結果が事前に決まらないので、`ROUND1-EXIT-THREE-VALUED` で exit が三値の一つであることと、`ROUND1-CRITERIA-WRITTEN` で観測が残ったことだけを判定する ── 件数は一つも期待値に焼かない。TDF の試験数も巡の違反数も、別セッションと attacker が動かすため。

**Escalation**:
- 例外を作る判断が要るとき。必ず人に確認をとり、その一件は返答まで止める (GC-2)。これは本番の巡でも解除しない。
- 反証されたクラスの根。AI が根を主張せず、証拠を添えて日本語で人に渡して返答を待つ。ただし他クラスの解決と、違反ごとの防止スクリプト・フィクスチャ・箇所の直しは止めずに続ける。
- 製品の tree へ直しを入れる操作そのもの。コピー上の作業は git で戻せるが、TDF 本体への commit は別セッションと共有する tree に入る。`contract/error_catalogue.json` と `pipeline/scripts/error_checks/` の二箇所を超える変更が要ると分かった時点で止めて人に言う (Phase 6 と同じ線)。
- MSprimary を相手にする巡で、PII の値が repo か commit に入りそうになったとき。git で戻せても commit は外へ出るので止める。

**うまくいかない時**:
- **attacker が一件も壊せず、走査の赤だけで列挙が閉じた** ── これが何巡目かで意味が変わる。一巡目なら条件 1 未達で、その巡は数える一巡目にならない (`counts_toward_completion: false`)。一巡目が既に条件 1 を満たしている後なら、その巡は**確認の巡**であって、壊せるものが残っていないことこそ確認したい事実だから完了に数える (`counts_toward_completion: true`)。`done.py round` はどちらかを `criteria-NN.json` の `role` (`counted` / `confirm`) に書き分ける。一巡目が条件 1 を満たさないまま巡を重ねたときは、巡を延ばし続けるのではなく**条件 1 未達という終了状態で終える** ── `done.py complete` がそれを判定する (Phase 8)。人に向けた報告は出さない (GC-10)。何巡で見切るかは owner の指示で決め、指示が無ければ `WRECK_MAX_ROUNDS` の既定 4 巡で打ち切る。
- **もう片方の製品が走らせられない** (依存不足・パス不一致・起動失敗) ── 条件 4 は未評価で、赤にも緑にも数えない。`done.py round` は exit 2 を返し、その一単位は赤待ちの印を付けて資産に入れずに残す。印は `ledger.py marks list` が拾い、次の実行が引き継ぐ (GC-4)。
- **TDF の既存試験が自分の変更と無関係に赤** ── その赤を記録したうえで、自分の一件の緑だけを `python3 -m pytest pipeline/tests/test_error_checks.py -q` で見る。他人の赤を自分の合否にしない。
- **巡の途中で元 tree が別セッションに動かされた** ── コピーは clonefile で取った時点の状態なので巡は続行できる。製品へ直しを入れる段で衝突したら、読み直して自分の一件だけを足し直す。
- **`done.py` が四つのどれかを観測できない** ── 観測できなかったことを `criteria-NN.json` に `unevaluated` で残し、exit 2 で返す。揃ったことにしない。

## Phase 8: 二巡目・最終巡の閉鎖・完了判定

**対象**:
- create: `skills/wreck/scripts/tests/test_complete.py`
- modify: `skills/wreck/scripts/done.py` (`complete` サブコマンドを足す), `skills/wreck/SKILL.md` (完了の節)
- test: `skills/wreck/scripts/tests/test_complete.py`

**Interfaces**:
- Consumes: Phase 7 が書いた `runs/<run-id>/criteria-NN.json` 群、Phase 1 の `classes.json` と `marks list`
- Produces:
  - `runs/<run-id>/completion.json`: `{"run_id": str, "product": str, "counted_rounds": [int], "final_sweep": {"classes_swept": [str], "new_violations": int, "scope": "whole-product-copy"}, "state": "complete"|"c1-unmet"|"blocked", "carried_forward": {"pending_red": [str], "unproven": [str], "unanswered_roots": [str], "reban_unconfirmed": [{"class_id": str, "reason": "no-evaluable-repro"|"diff-entangled"|"unrunnable"}]}, "ja_report": str}`
  - CLI: `done.py complete --run <id>` ── `completion.json` を書き、**同じ JSON を stdout にも一個出す**。完了なら exit 0、条件 1 未達なら exit 1、最終走査が走らせられなければ exit 2

**Acceptance**: 完了と観測するのは、**条件 1 を満たした一巡目**と、その後の**確認の巡**が揃い、かつ確認の巡が全体走査で閉じたとき。done_criteria の逐語どおり:

- 完了は一巡ではなく二巡。条件 1 を要求するのは数える一巡目だけで、二巡目は残件なしの確認の巡。**二巡目で attacker が一件も壊さなくても完了に数える** ── 壊せるものが残っていないことこそが確認したい事実で、そこに条件 1 を課すと skill が効くほど完了しにくくなる。
- 二巡目で新しい違反が出たときは、その巡で列挙して解決し、閉じたあとにもう一つ巡を置いてそちらを確認の巡にする。確認の巡は attacker が新たに壊せるものを出さないことで満たす。
- 確認の巡でも条件 2 から 4 は、その巡に解決した件があるならそれについて揃える。解決した件が無いなら揃える対象が無いので満たしたものとして扱う。
- 一巡目が条件 1 を満たさなかった巡は `counts_toward_completion: false` で、数える一巡目にならない。
- **最終巡の閉鎖判定**は、その時点で立っている攻撃クラスを昇格で立ったものも含めて全部入れ、製品コピー全体へ一度走らせてから完了とする。Phase 5 の巡ごとの閉鎖 (その巡に立ったクラスだけ) より広い。
- 完了を止めないもの四つ ── 別製品の赤をまだ観測していない昇格の件 (赤待ちのまま資産に入れず後の手続きとして残す)、最終巡に残った未証明の再現試行、未返答の根、封じ直しの確認が未完了のクラス (`reban_unconfirmed`)。いずれも次の実行へ持ち越す。**人の返答を待って巡を延ばすことはしない。**
- 持ち越しは `classes.json` と `marks list` に印として残り、次の実行がそれを読んで引き継ぐ。未返答の根は同じ証拠のまま日本語で再提示する ── 禁止だけ残して黙ると、止まっていることが誰にも見えなくなる (GC-3)。
- 製品に壊せる未認知の違反が無いまま巡を重ねたときは `state: "c1-unmet"` で exit 1。完了の偽装をしない。

**Validation**:
```bash
cd ~/harness/agent-harness
python3 -m pytest skills/wreck/scripts/tests/test_complete.py -q

W=$(mktemp -d)
# 一巡目が条件 1 を満たし、確認の巡が破壊 0 で最終走査も 0 件 → 完了
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py fixture --case counted-then-confirm --run r-c1
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py complete --run r-c1; [ $? -eq 0 ] && echo COMPLETE-OK
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py complete --run r-c1 | grep -q '"state": "complete"' && echo STATE-COMPLETE
# 確認の巡は attacker の破壊 0 でも数える。ここが owner の said#31 で決まった側
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py round --run r-c1 --round 2 | grep -q '"role": "confirm"' && echo CONFIRM-ROLE-OK
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py round --run r-c1 --round 2; [ $? -eq 0 ] && echo CONFIRM-ZERO-BREAK-IS-MET

# 赤待ち・未証明・未返答の根が残っていても完了は止まらない
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py fixture --case confirm-with-carryover --run r-c2
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py complete --run r-c2; [ $? -eq 0 ] && echo CARRYOVER-DOES-NOT-BLOCK
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py complete --run r-c2 | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d["carried_forward"]["unanswered_roots"] else 1)' && echo CARRY-RECORDED

# 二巡目が新しい違反を出した → まだ確認の巡が無いので完了しない
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py fixture --case counted-then-breaks --run r-c3
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py complete --run r-c3; [ $? -eq 1 ] && echo NEEDS-CONFIRM-ROUND

# 壊せる未認知の違反が無いまま巡を重ねた → c1-unmet で報告
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py fixture --case never-c1 --run r-c4
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py complete --run r-c4; [ $? -eq 1 ] && echo C1-UNMET-EXIT1
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py complete --run r-c4 | grep -q '"state": "c1-unmet"' && echo C1-UNMET-STATE

# 最終走査が走らせられない → 未評価。完了にしない
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py fixture --case sweep-unrunnable --run r-c5
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py complete --run r-c5; [ $? -eq 2 ] && echo SWEEP-UNEVALUATED

# 最終走査に昇格で立ったクラスが入っていることを、走査対象の集合で判定する
WRECK_STATE="$W" python3 skills/wreck/scripts/done.py fixture --case promoted-class --run r-c6
S=$(WRECK_STATE="$W" python3 skills/wreck/scripts/done.py complete --run r-c6 | python3 -c 'import json,sys; d=json.load(sys.stdin); print(",".join(sorted(d["final_sweep"]["classes_swept"])))')
A=$(WRECK_STATE="$W" python3 skills/wreck/scripts/ledger.py class list --ids-only --run r-c6 | sort | paste -sd, -)
[ "$S" = "$A" ] && echo FINAL-SWEEP-COVERS-ALL-CLASSES

# 本番
R=$(python3 skills/wreck/scripts/ledger.py runs --latest)
python3 skills/wreck/scripts/done.py complete --run "$R"; E=$?
[ "$E" = 0 ] || [ "$E" = 1 ] || [ "$E" = 2 ] && echo COMPLETE-EXIT-THREE-VALUED
[ -f "$HOME/.local/state/agent-harness/wreck/runs/$R/completion.json" ] && echo COMPLETION-WRITTEN
```
`FINAL-SWEEP-COVERS-ALL-CLASSES` は最終走査の対象集合を ledger の全クラス集合と command 自身が比較する ── 昇格で立ったクラスの取りこぼしはここで落ちる。件数の期待値は一つも焼いていない。

**Escalation**:
- 完了と観測したあと、資産を使って他の製品を直しにいかない (GC-10)。報告や一覧も出さない。完了の出力は `completion.json` と、持ち越しの日本語の再提示だけ。
- 未返答の根が残ったまま完了したとき ── 次の実行へ引き継ぐ印を書くところまでが phase の仕事で、人を呼んで待たない。呼ぶのは根が新たに反証されたときだけで、それは Phase 5 の線。
- `completion.json` を書く先が既に別内容で存在するとき。上書きは git で戻せない状態ディレクトリなので止めて人に言う。

**うまくいかない時**:
- **最終走査の途中でクラスが一つ走らせられない** ── そのクラスを未評価として記録し、全体としては exit 2。走らなかったクラスを「新規 0 件」に数えない (GC-4)。走れるクラスだけで完了にしない。
- **最終走査で新規違反が出た** ── 最終巡ではなかったということなので、その違反をその巡の列挙に足して Phase 5 の巡回を続ける。`complete` は呼ばずに巡を閉じ直す。
- **二巡目が新しい違反を出した** ── 確認の巡ではなかったということなので、その巡で解決して閉じ、もう一つ巡を置いてそちらを確認の巡にする。`complete` はまだ呼ばない。
- **一巡目が条件 1 を満たさないまま巡が重なる** ── `WRECK_MAX_ROUNDS` (既定 4) に達したら `c1-unmet` の終了状態で終える。巡を無限に延ばさず、人に向けた報告も出さない (GC-10)。
- **`ledger.py runs --latest` が何も返さない** ── 本番の巡がまだ無いということなので、Phase 7 から走らせ直す。隔離 fixture の判定だけ先に済ませておく。
- **本番の製品が二つとも使えない** (TDF も MSprimary も開けない) ── 完了判定は未評価で exit 2。done_criteria は「本物の製品 TDF か MSprimary に skill を向けて」を要求しているので、模擬の tree で完了にしない。
