# 引き継ぎ: 段 3 の replay 欠陥

次の session はこの 1 件だけを潰す。段 4 はその後。

## 症状

`_dev/demo/stage3-violation.log` 末尾の "the attestation is one-shot" の節。

1. `integrate.py` が全門を通し、attestation を mint して merge する (exit 0)
2. `git reset --hard HEAD~1` で main を戻す
3. 同じ lane を素の merge → 通ってしまう (exit 0)

期待は拒否。attestation は `consume` で消えているので 2 度目は無いはず。

## 分かっていること (再実験しなくてよい)

probe: `<scratchpad>/attest_probe.sh` ── temp repo を建てて 1-3 を再現し、hook と
`hookcheck.py` に log を差し込む。そのまま走る。

- `attest.consume` の単体 test は 2 度目を拒否する (`tests/test_farm_attest.py`)
- integrate の merge では `hookcheck` が走り `lanework=True` で attestation を消費した (log 実測)
- 2 度目の merge でも hook は起動し、ref batch を受け取り、
  `rev-parse <new>^2` が正しい lane head を返している (REVPARSE rc=0、実測)
- その先で `check_commit` に入った形跡が無い。ここが未解明の 1 点
- hook の batch 走査を sh から python へ移しても症状は変わらなかった
  (移動自体は別の理由で正しいので戻さない)

## 疑うべき順

1. `hookcheck.main` の transaction 分岐に入っているか (`--transaction` の argv 長)
2. `check_commit` 冒頭の早期 return ── registry file が無い / entries が空。
   hook 内の cwd と `--show-toplevel` の解決先を確認する
3. `_is_lane_work` の第 1 条件 (`merge-base --is-ancestor commit HEAD`) が
   hook 実行中に真になっていないか

## 直った時にやること

- `tests/test_farm_hookcheck.py` に replay の回帰 test を足す (mint → consume → 再 consume)
- demo を再実行して log を差し替える
- `d-ah-20260805-005` は追記型なので書き換えない。新 unit + `constrained-by` の relation

## 段 3 の現状 (これは済み)

- 6 門 + fix 門、違反ごとの demo、契約 hash の外部錨、2 層の enforcement は入っている
- `python3 -m unittest discover -s tests` → 352 tests OK
- commit: 69d0f22 f498752 542fa99 2b3df7f 376b28b 457aa8a 9fc4227
