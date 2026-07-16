# 一度の fetch 失敗が external fallback を恒久化し、RESTORE で粘着する

## 症状
md/code/html を開いた時に一瞬でも `/api/file` が失敗すると、そのファイルは以後ずっと「外部アプリで
開く」(external)扱いになる。server を立て直した数秒の断でタブが開かれただけで発症し、server が
復旧した後もそのファイルだけは二度と rendered/edit で開けなくなる(タブを閉じて開き直しても再発)。

## 機構
`renderTabBody`(templates/workbench.html)の md/code/html 枝は、`/api/file` の fetch が失敗すると
catch で `tab.type` を直接 `'external'` に書き換える:

```js
}).catch(function(){
  tab.type = 'external';
  openExternalBody(el, tab);
});
```

`tab` は `tabs[key]` そのものへの参照なので、これは一時的な表示切替ではなく **tab オブジェクトの恒久
書換**になる。さらに `restoreTabs` の `RESTORE` 集合(`{code:1, csv:1, external:1, html:1, ...}`)に
`external` が含まれているため、この書き換わった type が `localStorage` の tab 定義とともに保存され、
次回 workbench を開いた時(ページ再読込・server 再起動後の復元)にもそのまま `external` として復元
される。一度でも fetch が失敗したファイルは、原因(server の一時断)が解消した後も型が元に戻らない。

## 毒の入り方
典型的な入り方は server 再起動。:8090 を立て直す作業中の数秒間、開いていた/開こうとしたタブの
`/api/file` fetch が connection refused で失敗する。その一瞬を踏んだファイルだけが `external` に
書き換わり、以後ずっとその状態で `localStorage` に居座る。owner から見ると「特定のファイルだけ何度
開いても外部アプリで開けと言われる」という再現性の高い不具合に見えるが、原因は過去のどこかで一度きり
起きた fetch 失敗であり、今 `/api/file` を叩けば普通に 200 が返る(server は健全)。

## 修正(heal-on-open・fallback 自体は残す)
「拡張子として本当に external」(`classifyFile(tab.title) === 'external'`)と「fetch 失敗による
fallback external」を区別し、後者だけを次に描画/フォーカスされたタイミングで自動的に正しい type へ
戻す(= 再 fetch させる)。判定式は1行、2箇所に同じ形で置く(共通化はしない):

1. `renderTabBody` の入口: `tab.type === 'external' && classifyFile(tab.title) !== 'external'` なら
   `tab.type` を `classifyFile(tab.title)` の値へ戻してから通常分岐に流す。`restoreTabs` 経由で
   `external` のまま復元されたタブもここで治る。
2. `openFile`(ツリー等から既存タブを開き直す経路 ── 既存タブは `openTab` が focus するだけで
   `renderTabBody` を呼び直さないため、1 だけでは効かない): 既存タブが上と同じ条件を満たす時は
   `closeTab(key)` してから通常の新規オープン経路に合流させる(= `renderTabBody` を呼び直す既存の
   仕組みに乗せる。新しい DOM 組み替えコードは書かない)。

実行時の catch → external fallback 自体は撤去しない。server が本当に落ちている時の唯一の面として
有用。413(2MB 超)のようなファイルは heal で再 fetch しても同じ理由で再び external に落ちる ──
それは正しい劣化(拡張子は md でも、実質は「開けない」が本物の制約だから)。

## 再発防止
- catch 節で type を恒久書き換えする実装を書く時は、「その書換が RESTORE 対象集合に含まれるか」を
  必ず確認する。含まれるなら一時的失敗が `localStorage` 経由で無期限に残ることを疑う。
- fallback 型を持つ機能を足す時は、「元の型に戻る経路(heal)」を同じ commit で設計する。fallback は
  最後の手段として書きやすいが、戻る経路が無いと fallback が既定値化する。

## 追記(2026-07-16・理由の可視化)
heal-on-open を入れた後も、fetch が実際に失敗し続ける(死んだ path・移動/削除済みファイル等)タブは
external のまま残る ── これは正しい挙動だが、external 面が名前とボタンだけで「なぜ開けないか」を
一切言わないため、owner から見ると「heal が効いていない・バグが残っている」ようにしか見えなかった。
理由の不可視がバグ体感を生んでいた。対策: fetch 失敗の種別(413/HTTP status/ネットワーク未達)を
`tab._extReason` に控え、external 面に「開けなかった理由: …」+ 実パス + 「再試行」ボタンを出す
(拡張子的に本物の external は `_extReason` を持たないので理由行は出ない・従来どおりの見た目)。
再試行は heal と同じ `closeTab→再オープン` 経路に乗せる(独自の DOM 組み替えは書かない)。

## review が掘り当てた隣接の潜在バグ
`closeTab` は `previewKey`(single-click のプレビュータブを指す変数)を掃除しない、という既存の穴が
別途あった。単独では踏みにくかったが、heal の `closeTab(key)` → 同じ key で再オープンという並びが
初めて実際に踏める形を作った(preview として external 固着 → 回復 → heal で `closeTab` → `previewKey`
がその「治ったタブ」を指したまま残留 → 別ファイルの preview open が `closeTab(previewKey)` で巻き添え
に閉じる)。heal 側に特別扱いは足さず、`closeTab` 自身に「閉じる key が `previewKey` と一致したら
`previewKey = null`」を足す一般解にした ── `closeTab` を呼ぶどの経路でも同じ穴を踏まなくなる。
