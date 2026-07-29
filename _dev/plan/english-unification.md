# 英語統一 ── モデル向け自然言語を前向きに eng へ寄せる

## 目的

AI user としての英語ネイティブ化。モデルの学習量は英語(と中国語)に偏っており、モデルが読む文章を英語にそろえるほど、どのモデルに対しても「母語」で指示できる状態になる。agent 同士の受け渡しも同じ理由で英語が有利。費用削減は副次(オーナー確認済み: 値段はそこまで気にしていない。open-source モデルへの catch-up 興味が本線)。

grill での決着(2026-07-17、決めたのはオーナー):
- 動機は戦略(英語ネイティブ化 + open-source catch-up)。費用は副次。
- 「中国系モデルは日本語に弱い」はオーナーが確定扱い(蒸留モデルの宿命)。日本語 vs 英語の A/B pilot は不要。
- 線引き: モデル向け層(SKILL.md / reference / agent 定義 / 実験・実行用 prompt / 台帳 / commit message)= 英語。人間向け層(ivy view / grill 木 / plan / narrative / オーナーの chat と手打ち prompt)= 日本語のまま。
- 既存 9.9 万字の一括翻訳はしない。前向き英語 + 「安いモデルに実際に渡す doc だけ」遡って翻訳。

## 触ってはいけない線

- 人間向け層は日本語のまま: ivy view、grill 木、plan(このファイル含む)、narrative、オーナーとの chat。
- 既存 121 file の一括翻訳はしない。翻訳は「そのモデルが実際に読む file」に限る。
- 調整し込んだ SKILL.md の挙動を翻訳で壊さない: 翻訳した file は挙動検証を通すまで採用しない。検証が済むまで日本語原本を archive に凍結して残す。
- 判断と chat の席は Claude のまま。安いモデルが入るのは機械的実行の席だけ(グローバルの opus/sonnet 2 層方針の sonnet 側の席)。
- GLM/Kimi の API key は repo にも bundle にも入れない(secret 管理は既存規約どおり)。

## 受け入れ基準(目に見える形)

1. グローバル指針(この repo の源 → ~/.claude へ render)と AGENTS.md に言語方針の1節が入り、以後に新規作成されるモデル向け doc が英語で書かれている(新規 file を見れば分かる)。
2. GLM 5.2 を機械的実行の席で試した結果が、日付つき decision として残っている(採用 / 見送り / Kimi 3 待ち のどれかが明記)。
3. 採用した場合: そのモデルに渡す skill/agent の doc が英語化され、各 skill 自身の self-verify gate(xlsx-router の取りこぼしゼロ gate 等)を通っている。

## 段階

### 段階 0: 言語方針の成文化(前向きのみ・翻訳ゼロ)

すること:
- agent-harness の源(グローバル CLAUDE.md 源 + AGENTS.md)に言語方針を1節で追加: 「モデル向け自然言語(SKILL.md / reference / agent 定義 / LLM 実行用 prompt / STATUS / TODO / decisions / commit message)は英語で書く。人間向け(ivy view / grill 木 / plan / narrative / chat)は日本語」。
- `harnessctl` で render/install し、Claude と Codex 両 surface に届いたことを確認。

確かめ方: render 後の ~/.claude/CLAUDE.md に方針が載っている。次の新規 doc・commit が英語になっている。

うまくいかない時の代替: 特定の doc だけ英語だとオーナーの編集がつらい(頻繁に手で直す file)なら、その file 名を方針の例外行に足す ── 方針ごと戻さない。commit message の英語化が git log の読みづらさとして効いてきたら、commit message だけ方針から外す(1 行削るだけで戻る)。

### 段階 1: GLM 5.2 を機械的実行の席で試す(2 週間)

すること:
- GLM Coding Plan Lite(18USD/月)を owner が契約(owner 作業はこの契約だけ)。
- 試験片を英語化: implementer agent 定義 + xlsx-router SKILL.md の 2 本(機械的で、合否 gate を自前で持つものを選んだ)。日本語原本は `_dev/archive/` へ凍結。
- 実タスク(実装 1 step、xlsx 変換、掃除系)を GLM に配って回す。判定条件は各 skill の self-verify gate と、main が diff を読んだ受入(グローバル方針どおり summary を信じない)。

確かめ方: 2 週間分の実タスクの合否が並び、日付つき decision で採用可否が書ける。

うまくいかない時の代替(選択肢 + 選ぶ条件):
- 英語でも gate を通らない → 言語でなく能力が不足。機械席も Claude(sonnet)のまま。段階 0 の方針は戦略動機で立っているので続行、段階 2-3 は中止。
- 惜しい(gate は通るが手戻りが多い)→ Kimi 3 の API 価格公表を待って同じ試験片で再試験。それまで採用保留。
- 通る → 段階 2 へ。

### 段階 2: 渡す doc だけ遡って英語化(採用時のみ)

すること:
- 採用したモデルに実際に dispatch する skill/agent の doc を 1 file ずつ英語化。1 file ごとに挙動検証(その skill の実タスク 1 本 + gate)を通してから次へ。
- 翻訳済み file の日本語原本は archive へ。訳して意味が変わりやすい調整句は、英語側を正として書き直す(逐語訳に固執しない)。

確かめ方: 英語化した各 file について検証タスクの合否記録がある。

うまくいかない時の代替: ある file の英語化で挙動が退行したら、その file は英語で再調整(re-tune)する ── 日本語に戻すのは最後の手段(方針と矛盾する状態を常置しない)。再調整で直らない間はその skill を安いモデルに渡さない(Claude に残す)だけで、他の file の英語化は止めない。

### 段階 3: 第 3 runtime surface の生成(採用時のみ)

すること:
- harness の registry/adapter に GLM(または Kimi)系 CLI の surface を追加し、Claude/Codex と同じ源から render する。

確かめ方: 新 surface でのフレッシュな process が英語のグローバル指針と該当 skill を発見する(既存の 2 runtime と同じ probe)。

うまくいかない時の代替: CLI adapter が重い(先方の設定面が harness の hook/skill 概念と噛み合わない)なら、surface 生成は見送り、orchestrate からの API dispatch(main が英語 prompt を組んで渡す)だけで運用する ── これでも英語化の便益は全部出る。

## TODO への切り出し

- 段階 0 は今すぐ実行可能(owner 不要・翻訳ゼロ・戻せる)。
- 段階 1 は owner の GLM Lite 契約待ち。
