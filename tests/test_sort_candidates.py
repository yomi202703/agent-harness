import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main_script():
    loader = importlib.machinery.SourceFileLoader('main_script_under_test', str(ROOT / 'scripts/main'))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_sort_lists_no_idea_row_among_the_candidates_when_none_stands(tmp_path):
    rows = tmp_path / 'docs/rows'
    rows.mkdir(parents=True)
    (rows / '20261215-000000.json').write_text(json.dumps(dict(
        id='t-sort-idea', spec=None, status='idea', depends_on=[], reason='', summary='an idea row',
        summary_date='2026-12-15')) + '\n', encoding='utf-8')
    for command in (['init', '-q', '-b', 'main'], ['add', '-A'],
                    ['-c', 'user.name=test', '-c', 'user.email=test@invalid', 'commit', '-qm', 'rows']):
        subprocess.run(['git', '-C', str(tmp_path), *command], check=True)

    listing = main_script().sort_listing(tmp_path)

    assert [row['id'] for row in listing['idea_rows']] == ['t-sort-idea']
    assert listing['candidate_rows'] == []
