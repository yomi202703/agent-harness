# rika-chan memory

main が走行前に読み、走行後にrepo固有の発見を書き足す。

## runtime と canonical

- `agent-harness` はClaude/Codex harnessのcanonical source。runtime skill directoriesはcanonical packageへのsymlinkで、編集元にしない。
- skillの `_dev/` はgitignoredなprotected on-disk state。STATUS/TODO/decisions/architecture/grill/planを掃除してもgit statusには出ない。bugs/とnarrative/はtracked。
- `~/.claude` は固定runtimeなのでworktreeを使わず、共有tree上の並走sessionと協調する。
- 並走sessionがindexや同じfileを触っている時は、そのsessionのcommitを待つか、自分のhunkだけをstageする。相手のWIPをclosing commitへ混ぜない。

## governance

- Ivyの四役は `skills/ivy/_dev/` 配下。問い木は `_dev/grill/`、settled planは `_dev/plan/`。
- root直下のgrill pathを現行pathと誤認しない。
- STATUSをcurrent truthとして、TODOの完了項目、削除済みtest参照、撤去済みUIの説明commentを追従させる。

## leak gate

- `leak_scan.sh --tracked` は `skills/work-report/template.xlsx` をDATAFILE warningにする。空templateなので保持する。
- detector自身のsynthetic secret fixtureには理由つき `leak-ok` を使う。home path fixtureは `/Users/user` などのplaceholderにする。

## Ivy touchpoints

- API契約は `skills/ivy/templates/ivy-serve.py` 冒頭、clientは `skills/ivy/templates/workbench.html`、不変条件と四役配置は `skills/ivy/CLAUDE.md` を一次にする。
- file watcherは `/api/treeevents` と `watchTreeDir` のSSE 1本で最深directoryを追う。
- 実server依存のE2Eはgate外でChrome CDPを使う。server/templateを変えたら `:8090` と開いているbrowser tabをreloadする。
- 刺し送信は自originのbase、刺しcard生成は `__ivyOpenStrikeCard` を辿る。

## maintenance gates

- runtime hook surfaceのdriftは `python3 scripts/harnessctl.py install --replace` でcanonicalから再設置し、`audit` と `doctor` の順で確認する。
- このrepoは独立skill群の集合でrootのPython/Node manifestを持たない。deadcode検出器は候補抽出に使い、HTTP handler、parser callback、unittest lifecycleはframework到達点として保持する。
- Yolo helperは一時git repoから `sdd-workspace`、`task-brief`、`review-package` を順に実行すると副作用をrepo外へ隔離して検証できる。
