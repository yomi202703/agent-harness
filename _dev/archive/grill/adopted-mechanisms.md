# grill: 採用済み 2 機構の実装(metacognitive-gate / 縮小 stigmergy)

superdeepresearch cycle 2-3 で gate を通過した 2 機構を、実際に生態系へ移植する。

## 決まったこと(事実・main の小さな判断)

- 対象 repo = agent-harness(全 runtime surface の source。skills/ は ~/.claude へ symlink)。
- 2 本は 1 計画・別 phase で進める(stigmergy 側はほぼ文章と規約化で安く、gate 側は小さな CLI。分けて計画を2つ立てるほどの独立性はない)。
- 最大の失敗モードは shelf-ware(doctrine だけ書いて消費者ゼロ)。よって実装は consumer-first: 最初の消費者を決めてから書く。
- gate の中核制約(反証で確定済み): 自己見積はモデルの自己申告 confidence に建てない。機械信号(gaps.py 系・反証記録・TTL・lint/test)のみ。判定規則は「単体で点検・調整できる」形に置く(idea の核)。
- stigmergy 縮小版の中身: deposit(減衰する痕跡を書く)/ sense-and-act(次の走行が読んで動く)/ decay(TTL+gc)。増幅主張なし。decisions 台帳は対象外(append-only 恒久で、減衰させない ── 減衰するのは strikes・snapshot・状態ファイル類)。

## 関門(根): これは何を生むか

- gate: ループが「続ける/上げる/切り替える/止めて報告」を機械信号から型付きで判定し、その判断根拠が人に点検できる ── 今は各ループの散文規則(例: orchestrate の「3 round で blocked」)に埋まっている物が1箇所で見える。
- stigmergy: 家中に既にあるファイル痕跡(strikes・via・TTL)が1つの規約になり、新しい skill が「どこに何を置き、何を読んで動くか」を発明せずに済む。

見立て: やる。ただし両方とも「最初の消費者」が決まらなければ後回しが正直な答え。

## 決着(2026-07-17・全問回答済み → 計画へ)

- Q1 gate の pilot → superdeepresearch(信号最豊富・配線最薄)。第2消費者 = orchestrate(後続)。
- Q2 gate の形 → 小さな共有 CLI(信号 JSON 契約 + 規則を読める設定に外出し)。配置は pilot 期 sdr/scripts、昇格は第2消費者到来時(main 判断)。
- Q3 stigmergy → reference 1 本 + global 1 行ポインタ + 追認 2 種(ivy strikes・vault TTL)+ 新規 1 種(gate verdict trace)。

計画: `_dev/plan/adopted-mechanisms.md`。
