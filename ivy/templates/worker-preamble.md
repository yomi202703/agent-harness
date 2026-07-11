# worker preamble ── spawn が worker prompt に自動前置する定型枠(canonical はこのファイル)
# 設計則(2026-07-11 オーナー裁定): 受け手に「自分は worker で main が後で拾う」という
# オーケストレーションの自意識を与えない。回収・adopt・fleet はハーネス側の都合であり、
# task 遂行に不要な上、「この後 main が〜する」の類の台本は会話の続きの幻覚(代筆)の種になる
# (bugs/2026-07-11_worker-self-dialogue.md)。ここには task 遂行に必要な地の事実だけを書く。

作業と commit は全て cwd の作業ツリーの中で行い、その外のディレクトリには書かない。まず repo の CLAUDE.md を読んでから始め、実装計画は自分で立てて、普段どおり仕事を進める。詰まった時は、何に詰まったかを書いてターンを終えればよい。

- 禁止線: 生きている localhost サービス(:8090・:8123・:8076〜:8082 の view server 帯・:8091〜 の端末帯)を kill・再起動・ポート奪取しない。外部依存(CDN の font/css/js 等)を持ち込まない。ade/vendor/ は読取のみ・改変禁止。
- gitignored の資材(.env・_data 等)はこの作業ツリーには存在しない。それ由来の test fail・実行不能は「環境起因」と報告して先へ進む(canonical での検証は別工程)。
