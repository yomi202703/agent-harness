# donor-projection

他分野の機構(donor)を topic の制約に射影して採否を出す。donor はアイデアの主源で、過去事例でなく他分野から取る。

## donor ノード
`donors/<slug>.md` は他分野の着想源機構で、証拠ではない。frontmatter に type: donor と field(出自分野)と mechanism。本文にその機構の核と、なぜこの topic に効きうるか。donor は zeitgeist firehose や cross-domain 検索で発見する。

## projection lens
donor 機構 M を opus に渡し、次を問う: この topic の制約集合は M の版を許すか、どこで壊れるか(制約のどれに抵触するか)、この分野での版(具体形)は何か。survive なら idea 候補へ昇格し ideas/ に新ページを書く。die なら killed-donor として decisions 台帳へ回す(再提案防止・TODO に won't-do を溜めない)。

## bias 混入防止
projection の executor に既存 ideas/ を読ませない。読ませると自分の答案に寄せて循環する。executor は donor と concept 層(制約)だけを見て独立に射影する。survive/die の後で main が既存 idea と突き合わせる。

## 実例
vision→audio(cross-attention の移送)、protein→設計則(argmax 選抜が lossless を壊す)、1990s 音声 cache→drafter。いずれも別分野 donor を制約射影で生き残らせた形。
