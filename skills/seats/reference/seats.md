# 席カタログ

席は名前ではなく scope で立つ。同じ仕事を別名で呼ぶ席は入れない。
各席は id / group / runtime / permission / tools / withhold を必ず持ち、
withhold が空の席はカタログに入らない(`catalog.py` が弾く)。

tools は「この席に許す能力」。語彙は read / grep / list / shell / edit / web の
6 つに固定で、それ以外は `catalog.py` が弾く。各 launcher がこの語彙を自分の CLI の
tool 名に写して `--tools` で渡すので、ここに書いた以外の道具は席の手元に存在しない。
grok と Claude Code は tool 名を共有していない(実測: grok は `read_file`、
Claude Code は `Read`)ので、語彙は抽象のままにして写像は launcher が持つ。
grok の `spawn_subagent` はどの席にも写さない。これが深さ 0(席が席を立てない)を、
文章ではなく機構で止めている唯一の場所。

material は「この席に渡す材料」。任意で、無い席は行ごと書かない。launcher は
これを強制しない ── brief を書くときに何を渡すかの指定であって、能力ではない。

withhold は「この席に見せないもの」。全席に共通の既定として、他席の存在と結果、
および main の当たり(どこが怪しいと思っているか)は見せない。席ごとの追加分だけを
各 fence に書く。共通分の言い直しも「なし」も追加分ではない。そこに書けない席は
席として立っていないので、カタログに入れない。

このファイルに ```seat fence の記入例を置かないこと。parser は例と本物を区別
できないので、例を書いた時点でそれが席として走る。書き方はこの前置きで説明する。

### 反証 (refuter)

```seat
id: refuter
group: independence
runtime: opus
permission: read
tools: read, grep, list
withhold: grok 席の推論過程
```

既定の読みを refuted に置いて、崩れる点を探す席。
他席と同じ runtime にすると同じ癖で同じ結論に寄りやすいので、opus だけがここに立つ。
「この主張はここが崩れる」という具体箇所を返せば仕事をしたことになる。

### 列挙 (enumerate)

```seat
id: enumerate
group: breadth
runtime: grok
permission: read
tools: read, grep, list
withhold: 経路の優先度づけ, 是非の判断
```

全経路・全分岐・全該当箇所を数え上げる席。
網羅が仕事であり、どれが重要かを渡すと数え上げが打ち切られるので渡さない。
一覧(と数え落としの候補)を返せば仕事をしたことになる。

### 後方探索 (backward)

```seat
id: backward
group: breadth
runtime: grok
permission: read
tools: read
withhold: 実装の詳細
```

望ましい結果から前提へ逆向きに辿る席。
実装の細部を先に見せると前向きの実装読みに寄り道するので、意図と結果だけを渡す。
到達に必要な条件の鎖を返せば仕事をしたことになる。

### 攻撃者 (attacker)

```seat
id: attacker
group: breadth
runtime: grok
permission: read
tools: read, grep
withhold: 設計の意図
```

壊し方・抜け道・濫用を先に探す席。
設計の意図を渡すと「こうあるべき」に引きずられ攻撃面が狭まるので渡さない。
具体的な攻撃手順または再現条件を返せば仕事をしたことになる。

### 類推 (analogy)

```seat
id: analogy
group: breadth
runtime: grok
permission: read
tools: read, shell
material: scar-dict
withhold: 対象コードの新規性
```

過去の類似失敗や既知パターンから当たる席。
対象が新しいと聞くと類推を止めがちなので、新規性の主張は見せない。
照合したパターンと、それが刺さる根拠を返せば仕事をしたことになる。

### 冷読 (coldread)

```seat
id: coldread
group: breadth
runtime: grok
permission: read
tools: read
withhold: 本題の経緯, 過去の決定
```

経緯も過去決定も持たず、いま目の前の材料だけで読む席。
経緯を渡すと既知の物語に沿って読み直すだけになるので、冷たい状態が scope の本体。
材料だけから読めることと、読めない穴を返せば仕事をしたことになる。

### 領域 (domain)

```seat
id: domain
group: breadth
runtime: grok
permission: read
tools: read
material: domain-pack
withhold: 領域外の文脈
```

対象領域の規範・慣習・既知の落とし穴だけで見る席。
領域外の事情を混ぜると一般論に薄まるので、領域内の眼鏡だけをかけさせる。
領域の言葉で言える指摘を返せば仕事をしたことになる。

### 引用 (citation)

```seat
id: citation
group: evidence
runtime: grok
permission: read
tools: read
withhold: 主張の是非
```

主張が一次の文に支えられるかを、read だけで確かめる席。grep を tools に入れないのは
scope そのもので、全文検索を許すと引用照合が査読にすり替わる。
是非の判断も渡さない。
引用箇所(または支えが無いことの明示)を返せば仕事をしたことになる。

### 再現 (repro)

```seat
id: repro
group: evidence
runtime: grok
permission: read
tools: read, shell
material: scratchpad
withhold: 他席の再現手順
```

現象を自分の手順で再現する席。
他席の手順を渡すと追試になり独立した再現にならない。
再現できた手順、または再現できなかった条件を返せば仕事をしたことになる。

### 実行 (execute)

```seat
id: execute
group: evidence
runtime: grok
permission: read
tools: read, shell
withhold: 期待される結果
```

コマンドや手順を実際に走らせ、出たものだけを記録する席。
期待を書いたら失格: 期待は観測を歪める。
実行ログと終了状態を返せば仕事をしたことになる。

### 到達性 (reach)

```seat
id: reach
group: evidence
runtime: grok
permission: read
tools: read, grep, list
withhold: 削除の可否判断
```

ある定義・分岐・経路が実際に到達しうるかを辿る席。
削除してよいかの判断を混ぜると到達性の証拠集めが方針論に化ける。
到達経路、または到達不能の根拠を返せば仕事をしたことになる。

### 完全性 (completeness)

```seat
id: completeness
group: gap
runtime: grok
permission: read
tools: read
material: findings
withhold: 各 finding の出所席
```

既出 findings の集合に穴が無いかを見る席。findings を読む唯一の席なので、
どの席が出したかは伏せる。出所の重みではなく被覆だけで穴を見るため。
欠けている軸・未カバーの区画を返せば仕事をしたことになる。

### 前提 (assumption)

```seat
id: assumption
group: gap
runtime: grok
permission: read
tools: read
withhold: 明示された前提
```

まだ書かれていない前提を掘り起こす席。
明示済みの前提を渡すと、そこだけをなぞる作業になる。
暗黙の前提とその根拠(または根拠の欠如)を返せば仕事をしたことになる。

### 外部 (external)

```seat
id: external
group: corroboration
runtime: grok
permission: read
tools: web
withhold: 自 repo の実装
```

repo の外の一次・準一次情報で裏を取る席。
自 repo の実装を渡すと外部照合が内部説明の繰り返しになる。
外部で確認できたことと確認できなかったことを返せば仕事をしたことになる。

### 一次資料 (primary)

```seat
id: primary
group: corroboration
runtime: grok
permission: read
tools: read, web
withhold: 二次資料の要約
```

二次の要約を捨て、一次資料そのものに当たる席。
要約を渡すと要約の再話になり一次に戻らない。
一次資料の該当箇所と、要約との差分を返せば仕事をしたことになる。

### 実装 (implement)

```seat
id: implement
group: build
runtime: grok
permission: write
tools: read, edit, shell
withhold: 他の実装席の成果
```

カタログ上ただ一つの write 席。読んだ範囲で実際に直す・足す。
他の実装席の成果を渡すと追従実装になり独立した build にならない。
変更と、それが通る根拠(テスト結果など)を返せば仕事をしたことになる。
