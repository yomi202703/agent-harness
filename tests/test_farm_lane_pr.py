"""The farm's lane PR on Bitbucket: which PRs count as open, and what Left out says.

Ground: failures f-ah-20261116-161404 and f-ah-20261116-164812
(`Bitbucket.open_prs` returned merged PRs as open, so open_pr.py updated a
merged PR and row_material declined merged ones), and f-ah-20261116-192444
(a lane PR's Left out said no finding was left while the round's open items
held two minor outside-check findings).
"""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'harness/farm'))
spec = importlib.util.spec_from_file_location('farm_integrate', ROOT / 'harness/farm/integrate.py')
I = importlib.util.module_from_spec(spec)
spec.loader.exec_module(I)

CONFIG = dict(service='bitbucket', repository='workspace/demo', remote='bitbucket',
              main_branch='main', landing_mode='pr')


def bitbucket_pr(number, state, branch='lane/demo'):
    def side(name):
        return dict(branch=dict(name=name), commit=dict(hash='0' * 12),
                    repository=dict(full_name='workspace/demo'))
    return dict(id=number, title=branch, description='', state=state,
                links=dict(html=dict(href=f'https://bitbucket.org/workspace/demo/pull-requests/{number}')),
                source=side(branch), destination=side('main'))


def test_open_prs_leaves_out_a_merged_pr_the_api_returns(monkeypatch):
    host = I.Bitbucket(Path('.'), CONFIG)
    page = dict(values=[bitbucket_pr(14, 'MERGED'), bitbucket_pr(18, 'OPEN')])
    monkeypatch.setattr(host, 'read', lambda path, query=None: page)
    assert [pr['number'] for pr in host.open_prs('lane/demo')] == [18]


def test_left_out_lists_the_outside_findings_of_the_open_items():
    outside = ("- [minor] structured/pg/publish_dev.py:1 The change edits files outside "
               "the Spec's Owned paths.")
    record = dict(verdict='ok', review_verdict='ok', checks='kept-tests=pass', findings=[],
                  acceptance=dict(passed=True, failed=[]),
                  open_items=[dict(source='outside', finding=outside, id='1:1')])
    contract = SimpleNamespace(row_id='t-ah-20261110-184533', spec='docs/specs/t-ah-20261110-184533.md')
    body = I.pr_body(Path('.'), 'demo-1', {}, contract, record, '0' * 40, CONFIG)
    left_out = body.split('## Left out\n\n', 1)[1]
    assert 'publish_dev.py:1' in left_out
    assert "holds no finding left unfixed" not in left_out
