# e2e が HOME 直下に使い捨て root を撒き続ける ── finally の後始末が process.exit で飛ぶ

## 症状
owner のツリーの根に `.ivy-igtest-vMA4rs` 型のディレクトリが6個並んでいるのを owner が発見(16:22〜16:44 の6走行分)。
中身は e2e_ivyignore の fixture そのまま(.ivyignore / hide_me.txt / hidedir / keep_me.txt / keepdir / noisy.log)。
テストは毎回 green で通っており、失敗としては一度も表に出ていなかった ── 見えたのは人の面が汚れたからだけ。

## 原因
独立した2つの欠陥が積み重なっている。片方だけなら症状は出ない。

1. 後始末が走らない(だから「残る」)。`tests/e2e_ivyignore.mjs` は後始末を書いていた:
   `try { ... process.exit(report(...) ? 0 : 1) } finally { rmSync(ROOT, ...) }`。
   だが Node の `process.exit()` はスタックを巻き戻さずプロセスを落とすので `finally` は実行されない。
   成功パスも失敗パスも try の中で exit するため、後始末は一度も走っていなかった。
   他の4本(annotate / term / tree / watch)は exit を try/finally の外に出しており、この1本だけが逸れていた。

2. 置き場所が HOME 直下(だから「見える」)。line 18 のコメントは
   「HOME 配下でないと server が弾く(under_home)ので HOME 直下に使い捨て root を作る」。
   だが `ivy-serve.py` の `under_home()` は `real == HOME_REAL or real.startswith(HOME_REAL + os.sep)` =
   「HOME 配下ならどこでも」で、「HOME 直下」は要求していない。「配下」から「直下」への飛躍が非 sequitur。
   他の4本は使い捨て root を `tmpdir()` に作っており、同じ後始末バグを踏んでも人の目には出なかった。

併発(当初の見立ては誤り・訂正 2026-07-15): 漏れた `.ivy-igtest-vMA4rs` / `-Vy215a` の中に
`ivy_uitest_dir_*`(e2e_tree のマーカー)が残っていたので、当初「漏れた dir が e2e_tree のツリー root として
掴まれた」と書いた。追跡したら違った ── e2e_tree の根は初日から常に HOME で、漏れた igtest dir は
たまたま「HOME の3行目」に居ただけ。残骸が事故を呼んだのではなく、既にあった事故(e2e_tree が HOME を
触る)の着弾先がたまたま残骸だった。別件として bugs/2026-07-15_e2e-tree-writes-into-home.md に立てた。

## ガード(修正)
- exit を try/finally の外へ: `let code = 1; try { ... code = report(...) ? 0 : 1 } finally { rmSync } ; process.exit(code)`。
  他の4本と同じ形に戻しただけ ── 新しい規約は足していない。
- 使い捨て root を `~/.cache/ivy-igtest-XXXX` へ: `mkdtempSync(join(homedir(), '.cache', 'ivy-igtest-'))`。
  under_home は満たすが人のツリーの根には出ない。line 18 の誤った理由づけも同時に直す ── 直さないと次の読者が同じ飛躍をする。
- gate に `tests/residue_lint_fake.ts` を追加(`EXIT_SKIPS_CLEANUP` / `TEMPROOT_AT_HOME_ROOT`)。
  検証: 未修正の corpus に当てて 19 行目と 94 行目の実バグ2件を捕まえ、他8ファイルに誤検出ゼロを確認済み。

## 再発チェック
- CLAUDE.md に散文の規約を足さない。作者は後始末を既に書いていた ── 知識の穴ではなく「正しく見えるコードが正しくない」穴。
  「テストは残骸を消せ」と書いても次の作者は頷いて同じ壊れた finally を書く。両方の欠陥が字面で捕まるので gate に置く。
- 新しい e2e が使い捨て root を作る時は `tmpdir()` を既定にする。server の under_home を通す必要がある時だけ
  HOME の部分ディレクトリ(`~/.cache/`)へ ── HOME 直下は選択肢にならない。
- lint は字面の直撃形しか見ない。`const H = homedir(); mkdtempSync(join(H, 'x-'))` のように変数を挟むと素通りする。
  型で塞ぐ物ではないので、レビュー時は「この使い捨て root はどこに出るか」を人が一度見る。
- テストが green でも残骸は残りうる。実行後に置き場所を実際に見る(この件は6走行とも green だった)。

## 経緯
2026-07-15。owner がツリー上の6個を見つけて「これが生成される理由は?」と問うたのが発端。
テストの失敗としては表に出ていなかった。decisions 2026-07-15 参照。scar = resource-cleanup-003。
