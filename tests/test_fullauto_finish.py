import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FULLAUTO = ROOT / 'scripts/fullauto.py'
SPEC = """# loop

## Aim

a

## Scope

s

## Verification

- Test: t

## Preconditions

p

## Fullauto

- folder: loop
- target: 0.9
- direction: higher
- reward: python3 eval/score.py
- reward_reads:
  {reads}
- holdout: none
- holdout_reads: none
- irreversible: none
- owner_words:
  target: the owner's words

## Constraints

c

## Non-goals

n
"""


def git(where, *args):
    return subprocess.run(['git', '-C', str(where), '-c', 'user.name=test', '-c', 'user.email=test@invalid', *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def fullauto(where, *args):
    return subprocess.run([sys.executable, str(FULLAUTO), '--root', str(where), *args], check=True,
                          capture_output=True, text=True).stdout


def open_lane(main, lane):
    reads = fullauto(main, 'hash', 'eval/score.py').strip()
    (main / f'docs/specs/{lane}.md').write_text(SPEC.format(reads=reads), encoding='utf-8')
    (main / f'contracts/{lane}.toml').write_text(
        f'lane = "{lane}"\nrow_id = "{lane}"\nspec = "docs/specs/{lane}.md"\nforbidden_paths = []\n', encoding='utf-8')
    (main / f'docs/rows/{lane}.json').write_text(json.dumps({'id': lane}) + '\n', encoding='utf-8')
    git(main, 'add', '-A')
    git(main, 'commit', '-qm', f'open {lane}')
    git(main, 'branch', f'lane/{lane}')
    tree = main.parent / lane
    git(main, 'worktree', 'add', '-q', str(tree), f'lane/{lane}')
    (tree / '.agent-harness.json').write_text('{"service": "local", "main_branch": "main"}\n', encoding='utf-8')
    return tree


def experiment(tree, candidate, value):
    (tree / 'model.txt').write_text(f'{value}\n', encoding='utf-8')
    git(tree, 'commit', '-qam', f'experiment {candidate}')
    fullauto(tree, 'measure', '--candidate', candidate)
    git(tree, 'add', '-A')
    git(tree, 'commit', '-qm', f'record {candidate}')


def test_finish_in_a_later_round_keeps_what_main_holds_beside_the_best_commit_of_an_earlier_round(tmp_path):
    main = tmp_path / 'main'
    for directory in ('eval', 'docs/specs', 'docs/rows', 'contracts'):
        (main / directory).mkdir(parents=True)
    (main / 'eval/score.py').write_text('import pathlib\nprint(pathlib.Path("model.txt").read_text())\n',
                                        encoding='utf-8')
    (main / 'model.txt').write_text('0.3\n', encoding='utf-8')
    git(main, 'init', '-q', '-b', 'main')
    git(main, 'add', '-A')
    git(main, 'commit', '-qm', 'base')
    (main / '.git/info').mkdir(exist_ok=True)
    (main / '.git/info/exclude').write_text('.agent-harness.json\n', encoding='utf-8')
    first = open_lane(main, 'first')
    experiment(first, 'a', 0.5)
    git(main, 'merge', '-q', '--no-ff', 'lane/first', '-m', 'land the first round')
    second = open_lane(main, 'second')
    experiment(second, 'b', 0.4)

    fullauto(second, 'finish')

    assert git(second, 'diff', '--name-only', 'main', 'HEAD').splitlines() == ['docs/fullauto/loop/records/0002-b.txt']
