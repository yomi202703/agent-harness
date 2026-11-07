"""Guards for failure records fixed by the owner's one-time order of 2026-10-25.

Each test is red on the failure as it happened and green once the premise holds.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def load(relative, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def git_repo(path):
    path.mkdir(parents=True)
    subprocess.run(['git', 'init', '-q', str(path)], check=True)
    (path / 'harness/farm').mkdir(parents=True)
    (path / 'harness/farm/controller.py').write_text('')
    return path


def test_a_clone_never_starts_a_controller(tmp_path, monkeypatch, capsys):
    # f-ah-20261021-162334, f-ah-20261025-181913: admit in a clone triggered a real controller.
    controller = load('harness/farm/controller.py', 'controller_home_guard')
    clone = git_repo(tmp_path / 'clone')
    started, popen = [], subprocess.Popen

    class Gated:  # detach's gated shell; it registers with the Supervisor before exec
        pid = 0
        stdin = SimpleNamespace(write=lambda data: None, flush=lambda: None, close=lambda: None)

    def fake_popen(argv, *args, **kwargs):
        if argv[0] == '/bin/sh':  # detach's shell; git and other calls run for real
            started.append(argv)
            return Gated()
        return popen(argv, *args, **kwargs)
    monkeypatch.setattr(controller.subprocess, 'Popen', fake_popen)
    # The Supervisor's registration answer is an external service's; supply it.
    monkeypatch.setattr(controller, 'rpc', lambda message: {'key': 'claude:clone-guard'})
    monkeypatch.delenv('FARM_CONTROLLER_ANY_CHECKOUT', raising=False)
    monkeypatch.setenv('FARM_CONTROLLER_HOME', str(tmp_path / 'farm-checkout'))
    controller.trigger(clone)
    controller.detach(clone, 'drive', 'x-1')
    monkeypatch.chdir(clone)
    assert controller.main(['run']) == 2
    assert started == []
    assert 'no controller starts here' in capsys.readouterr().err
    monkeypatch.setenv('FARM_CONTROLLER_HOME', str(clone))
    controller.trigger(clone)
    assert len(started) == 1


def test_quoted_owner_words_are_not_a_numeric_claim():
    # f-ah-20261024-192320: a unit quoting the owner's 「1回だけ」 verbatim could not be committed.
    gate = load('harness/metrics/gate_metrics.py', 'gate_metrics_quote_guard')
    assert gate.find_unqualified_claims('- owner_words: 「1回だけ試して」\n') == []
    assert gate.find_unqualified_claims('- owner_words: 『3件まで』\n') == []
    assert gate.find_unqualified_claims('The check ran 1回 and found 3件.\n'), 'unquoted claims are still flagged'


def test_the_repository_check_reads_the_skill_inventory():
    # f-ah-20261025-175120: investigate landed with no inventory record and the route never noticed.
    check = load('scripts/check.py', 'check_route_inventory_guard')
    assert [sys.executable, 'skills/herdr-ops/scripts/non_grill_inventory.py'] in check.route_commands()
    inventory = subprocess.run([sys.executable, str(ROOT / 'skills/herdr-ops/scripts/non_grill_inventory.py')],
                               capture_output=True, text=True)
    assert inventory.returncode == 0, inventory.stderr


def test_investigate_reads_a_transcript_holding_unicode_line_separators(tmp_path):
    # f-ah-20261025-181815: a transcript record containing U+2028 was split mid-record and refused.
    import json
    investigate = load('scripts/investigate.py', 'investigate_separator_guard')
    words = 'fix the ledger'
    command = {'type': 'user', 'origin': {'kind': 'human'}, 'message': {'role': 'user', 'content':
               f'<command-name>/investigate</command-name>\n<command-args>{words}</command-args>'}}
    other = {'type': 'assistant', 'message': {'role': 'assistant', 'content': 'a b c\x0cd\x1ce'}}
    transcript = tmp_path / 'session.jsonl'
    transcript.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in (other, command)) + '\n',
                          encoding='utf-8')
    investigate.check_owner_words(transcript, [words])


def test_a_landing_candidate_has_the_ignored_shape_entries(tmp_path):
    # f-ah-20261020-145435: check_repo_shape.py passed in the lane and failed on the fresh candidate.
    integrate = load('harness/farm/integrate.py', 'integrate_shape_guard')
    tree = tmp_path / 'candidate'
    subprocess.run(['git', 'clone', '-q', '--no-hardlinks', str(ROOT), str(tree)], check=True)
    assert not (tree / '.env').exists() and not (tree / 'data/received').exists()
    made = integrate.ignored_shape_entries(tree)
    assert {'.env', 'data/', 'data/raw/', 'data/received/'} <= set(made)
    shape = subprocess.run([sys.executable, 'scripts/check_repo_shape.py', '--root', '.'], cwd=tree,
                           capture_output=True, text=True)
    assert 'missing' not in shape.stdout + shape.stderr, shape.stdout + shape.stderr
    assert subprocess.run(['git', 'status', '--porcelain'], cwd=tree, capture_output=True, text=True).stdout == ''


def test_post_merge_landing_steps_run_the_merged_code(tmp_path, capfd):
    # f-ah-20261020-145429: finish_landing ran with todo_v3 loaded before the merge,
    # so a function the merge added was missing.
    farm = tmp_path / 'farm'
    farm.mkdir()
    integrate = load('harness/farm/integrate.py', 'integrate_after_merge_guard')
    integrate.HERE = farm
    # What the merge brings: a finish step the loaded process has never seen.
    (farm / 'integrate.py').write_text(
        'import sys\nprint("merged finish", sys.argv[1:])\nraise SystemExit(0)\n')
    args = SimpleNamespace(owner_input='item-1', outcome='DONE', note=None, target=None,
                           remainder_spec=None, owner_approved=True)
    assert integrate.after_merge(tmp_path, 'guard-1', 'lanehead', args, 'newmain') == 0
    out = capfd.readouterr().out
    assert 'merged finish' in out and "'--finish-landed', 'lanehead:newmain'" in out
    assert "'--owner-input', 'item-1'" in out and "'--owner-approved'" in out


def test_a_queue_commit_waits_for_a_held_index_lock_and_leaves_other_staged_paths(tmp_path):
    # f-ah-20261024-193840: a controller commit held index.lock and the other commit failed;
    # f-ah-20261006-125558: a commit carried another writer's staged change.
    todo = load('scripts/todo_v3.py', 'todo_index_lock_guard')
    repo = tmp_path / 'repo'
    repo.mkdir()
    for argv in (['init', '-q'], ['config', 'user.email', 'g@example.invalid'], ['config', 'user.name', 'g']):
        subprocess.run(['git', *argv], cwd=repo, check=True)
    (repo / 'queue').write_text('a\n')
    (repo / 'other').write_text('a\n')
    subprocess.run(['git', 'add', '.'], cwd=repo, check=True)
    subprocess.run(['git', 'commit', '-qm', 'base'], cwd=repo, check=True)
    (repo / 'other').write_text('staged by another writer\n')
    subprocess.run(['git', 'add', 'other'], cwd=repo, check=True)
    (repo / 'queue').write_text('b\n')
    lock = repo / '.git/index.lock'
    lock.write_text('')
    release = threading.Timer(1.5, lock.unlink)
    release.start()
    try:
        todo.commit_paths(repo, ['queue'], 'queue write')
    finally:
        release.join()
    changed = subprocess.run(['git', 'show', '--name-only', '--format=', 'HEAD'], cwd=repo,
                             capture_output=True, text=True).stdout.split()
    assert changed == ['queue']
    staged = subprocess.run(['git', 'diff', '--cached', '--name-only'], cwd=repo,
                            capture_output=True, text=True).stdout.split()
    assert staged == ['other']


def test_a_landing_rebuilds_its_candidate_when_main_moves(tmp_path, monkeypatch):
    # f-ah-20261024-193840: a controller commit moved main during acceptance and
    # integrate.sh refused "(g) candidate receipt main ... is not ..."; a rerun passed.
    integrate = load('harness/farm/integrate.py', 'integrate_main_moved_guard')
    repo = tmp_path / 'repo'
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    outcomes = [integrate.MAIN_MOVED, integrate.MAIN_MOVED, 0]
    monkeypatch.setattr(integrate, 'land_once', lambda *a: outcomes.pop(0))
    assert integrate.land(repo, 'guard-1') == 0 and outcomes == []
    outcomes[:] = [integrate.MAIN_MOVED] * integrate.MAIN_MOVES
    assert integrate.land(repo, 'guard-1') != 0


def test_another_tool_cannot_write_into_the_global_hooks_directory(tmp_path):
    # f-ah-20261005-111717, f-ah-20261005-112323: `lefthook install` in another project
    # rewrote the pre-push in the directory global core.hooksPath named.
    env = {**os.environ, 'GIT_CONFIG_GLOBAL': str(tmp_path / 'gitconfig'),
           'AGENT_HARNESS_GLOBAL_HOOKS': str(tmp_path / 'hooks')}
    run = lambda action: subprocess.run([sys.executable, ROOT / 'scripts/global_hooks.py', action],
                                        env=env, capture_output=True, text=True)
    assert run('install').returncode == 0
    configured = subprocess.run(['git', 'config', '--global', '--get', 'core.hooksPath'], env=env,
                                capture_output=True, text=True).stdout.strip()
    hooks = Path(configured)
    assert (hooks / 'pre-push').read_bytes() == (ROOT / 'scripts/git-hooks-global/pre-push').read_bytes()
    for write in (lambda: (hooks / 'pre-push').write_text('call_lefthook run "pre-push"\n'),
                  lambda: (hooks / 'pre-push').rename(hooks / 'pre-push.old'),
                  lambda: (hooks / 'post-merge').write_text('')):
        try:
            write()
        except PermissionError:
            continue
        raise AssertionError(f'{hooks} accepted a write from another tool')
    assert run('check').returncode == 0
    try:
        (hooks).chmod(0o755)
        (hooks / 'pre-push').chmod(0o755)
        (hooks / 'pre-push').write_text('stub\n')
        assert run('check').returncode == 1
    finally:
        for path in [hooks, *hooks.iterdir()]:
            path.chmod(0o755)


def skill_context(tmp_path, *, retired=False):
    import skill_identity
    home = tmp_path / 'home'
    source = tmp_path / 'repo/skills/demo'
    source.mkdir(parents=True)
    (source / 'SKILL.md').write_text('---\nname: demo\n---\n')
    roots = {'claude': home / '.claude/skills', 'codex': home / '.agents/skills'}
    identity = skill_identity.SkillIdentity(
        name='demo', current_source=None if retired else source,
        previous_sources=(source,) if retired else (), enabled=None if retired else True,
        discovery=tuple((target, root / 'demo') for target, root in roots.items()), previous_discovery=())
    return skill_identity.SkillContext([identity], roots, home), source


def test_a_foreign_hash_inside_a_single_quoted_string_keeps_the_next_codex_key(tmp_path):
    # f-ah-20261007-165139: disabled = ['foreign#x'] made the matcher drop paths = ["keep-me"].
    import skill_policy, tomllib
    context, _ = skill_context(tmp_path)
    merged = tomllib.loads(skill_policy.merge_codex("disabled = ['foreign#x']\npaths = [\"keep-me\"]\n", context))
    assert merged['paths'] == ['keep-me'] and merged['disabled'] == ['foreign#x']


def test_an_indented_codex_switch_header_is_replaced_not_duplicated(tmp_path):
    # f-ah-20261007-165140: an indented managed [[skills.config]] gave one OFF and one ON row.
    import skill_policy, tomllib
    context, source = skill_context(tmp_path)
    text = f'  [[skills.config]]\n  path = "{source}/SKILL.md"\n  enabled = false\n'
    rows = tomllib.loads(skill_policy.merge_codex(text, context))['skills']['config']
    assert rows == [{'path': f'{source}/SKILL.md', 'enabled': True}]


def test_pi_keeps_exactly_one_switch_per_skill(tmp_path):
    # f-ah-20261007-165141: both + and - entries for demo still passed as ok-policy.
    import skill_policy
    context, _ = skill_context(tmp_path)
    entry = str(context.identities['demo'].discovery_dir('codex') / 'SKILL.md')
    merged = skill_policy.merge_pi({'skills': ['+' + entry, '-' + entry, '+/foreign/SKILL.md']}, context)
    assert merged['skills'] == ['+/foreign/SKILL.md', '+' + entry]


def test_a_retired_skill_loses_its_pi_alias_entries(tmp_path):
    # f-ah-20261007-165748: source-file and source-directory Pi aliases survived retirement.
    import skill_policy
    context, source = skill_context(tmp_path, retired=True)
    merged = skill_policy.merge_pi({'skills': [f'+{source}/SKILL.md', f'-{source}', '+/foreign/SKILL.md']}, context)
    assert merged['skills'] == ['+/foreign/SKILL.md']


def test_skillctl_offers_no_install_or_audit_route_beside_harnessctl():
    # f-ah-20261007-175018: skillctl install/audit ignored the native ON/OFF policy.
    import skillctl
    for command in ('install', 'audit'):
        try:
            skillctl.parser().parse_args([command])
        except SystemExit as exit:
            assert exit.code == 2
        else:
            raise AssertionError(f'skillctl still offers {command}')


harnessctl_fixture = load('tests/test_harnessctl.py', 'failure_guard_harnessctl_fixture')


class TestGlobalHooksRollback(harnessctl_fixture.HarnessctlTest):
    def hooks_in(self, path):
        return subprocess.run(['git', 'config', '--file', str(path), '--get-all', 'core.hooksPath'],
                              capture_output=True, text=True).stdout.split()

    def test_rollback_removes_core_hookspath_from_the_file_install_changed(self):
        # f-ah-20261007-195812: rollback left core.hooksPath set;
        # f-ah-20261007-200542: rollback edited a newly selected git config, not the original.
        group, _ = self.manager.install(replace=True, retire_legacy=True, dry_run=False)
        assert [Path(v).resolve() for v in self.hooks_in(self._gitconfig_file)] == [
            (self.repo / 'scripts/git-hooks-global').resolve()]
        other = self.root / 'gitconfig-later'
        other.write_text('')
        os.environ['GIT_CONFIG_GLOBAL'] = str(other)
        self.manager.rollback(group)
        assert self.hooks_in(self._gitconfig_file) == [] and other.read_text() == ''


def start_check(tmp_path, acceptance):
    controller = load('harness/farm/controller.py', 'controller_start_check_guard')
    repo = tmp_path / 'repo'
    if not repo.exists():
        repo.mkdir()
        for argv in (['init', '-q'], ['config', 'user.email', 'g@example.invalid'], ['config', 'user.name', 'g']):
            subprocess.run(['git', *argv], cwd=repo, check=True)
        (repo / 'README.md').write_text('x\n')
        subprocess.run(['git', 'add', '.'], cwd=repo, check=True)
        subprocess.run(['git', 'commit', '-qm', 'x'], cwd=repo, check=True)
        subprocess.run(['git', 'update-ref', 'refs/remotes/origin/main', 'HEAD'], cwd=repo, check=True)
    spec = repo / 'docs/specs/x.md'
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text('# x\n\n## Scope\n\nx\n\n## Owned paths\n\n- `x`\n\n'
                    f'## Acceptance\n\n`{acceptance}`\n\n## Execution notes\n')
    return controller.Controller(repo).start_check({'id': 't-ah-20990101-000000', 'spec': 'docs/specs/x.md'})


@pytest.mark.parametrize('acceptance', [
    'grep -q c.stdout+c.stderr README.md',  # f-ah-20261020-145433
    'git merge-base --is-ancestor HEAD origin/main',  # f-ah-20261020-151023
    'python3 -c "open(\'docs/specs/zz-probe.md\', \'w\').write(\'x\')"',  # f-ah-20261021-132723
    'python3 -c "p = \'/\'.join([\'docs\', \'zz-adm.md\'])"',  # f-ah-20261021-154639
])
def test_start_check_names_only_files_the_acceptance_needs_beforehand(tmp_path, acceptance):
    # Each word is a token an Acceptance used and start_check wrongly named missing.
    assert start_check(tmp_path, acceptance) is None, acceptance
    missing = start_check(tmp_path, 'cat docs/absent.md')
    assert missing and missing['detail']['missing'] == 'docs/absent.md'


def queue_rows(*rows):
    return [dict(p=1, status='open', depends_on=[], spec=f'docs/specs/{r}.md', id=r) for r in rows]


def test_a_row_overlapping_a_waiting_lane_is_still_offered(monkeypatch):
    # f-ah-20261020-145436, f-ah-20261020-182049: ready_rows held back rows whose owned
    # paths overlapped an open lane, even the lane waiting for them to land.
    todo = load('scripts/todo_v3.py', 'todo_v3_ready_guard')
    rows = queue_rows('t-ah-20261020-120056')
    specs = {'docs/specs/t-ah-20261020-120056.md': SimpleNamespace(owned_paths=['harness/farm/**'])}
    monkeypatch.setattr(todo, 'load', lambda root: (rows, specs))
    monkeypatch.setattr(todo, 'active_contracts', lambda root: [
        dict(lane='210908-1', row_id='t-ah-20261020-210908', owned_paths=['harness/farm/controller.py'])])
    assert [r['id'] for r in todo.ready_rows(ROOT)] == ['t-ah-20261020-120056']


def test_an_overlap_with_an_open_lane_warns_rather_than_refuses():
    # f-ah-20261021-132722, f-ah-20261024-162726: open_lane refused a lane whose owned
    # path (its own Spec) was owned by a parked open lane.
    collision = load('harness/farm/collision_check.py', 'collision_guard')
    spec = 'docs/specs/t-ah-20261014-163314.md'
    findings = collision.check(collision.Lane('154916-1', [spec]),
                               [collision.Lane('163314-1', [spec])], [], [])
    assert [(f.check, f.severity) for f in findings] == [('a', 'warn')]


def test_drop_closes_the_row_so_nothing_starts_it(monkeypatch):
    # f-ah-20261020-153052: a row dropped by decision stayed open and ready; no command dropped it.
    todo = load('scripts/todo_v3.py', 'todo_v3_drop_guard')
    rows = queue_rows('t-ah-20261014-163314')
    published = []
    monkeypatch.setattr(todo, 'load', lambda root, queue=None: (rows, {}))
    monkeypatch.setattr(todo, 'active_contracts', lambda root: [])
    monkeypatch.setattr(todo, 'queue_lock', lambda root: __import__('contextlib').nullcontext())
    monkeypatch.setattr(todo, 'read_utf8', lambda path: '')
    monkeypatch.setattr(todo, 'publish', lambda root, queue, before, new: published.append(new))
    monkeypatch.setattr(todo, 'commit_paths', lambda *a: None)
    row = todo.drop(ROOT, 't-ah-20261014-163314', 'drop it')
    assert row['status'] == 'dropped' and published
    assert todo.ready_rows(ROOT) == []


def test_merging_main_into_a_lane_carries_mains_queue_receipts(tmp_path):
    # f-ah-20261024-135345: the merge commit of main into a lane was refused for lacking a receipt.
    todo = load('scripts/todo_v3.py', 'todo_v3_merge_guard')
    repo = tmp_path / 'repo'
    repo.mkdir()
    run = lambda *argv: subprocess.run(['git', *argv], cwd=repo, check=True, capture_output=True)
    run('init', '-q', '-b', 'main')
    run('config', 'user.email', 'g@example.invalid')
    run('config', 'user.name', 'g')
    (repo / 'docs').mkdir()
    (repo / todo.QUEUE).write_text('{"id": "a"}\n')
    run('add', '.')
    run('-c', 'core.hooksPath=/dev/null', 'commit', '-qm', 'base')
    run('checkout', '-qb', 'lane')
    (repo / 'lane.txt').write_text('x\n')
    run('add', '.')
    run('-c', 'core.hooksPath=/dev/null', 'commit', '-qm', 'lane')
    run('checkout', '-q', 'main')
    (repo / todo.QUEUE).write_text('{"id": "a"}\n{"id": "b"}\n')
    run('-c', 'core.hooksPath=/dev/null', 'commit', '-qam', 'main queue')
    run('checkout', '-q', 'lane')
    run('-c', 'core.hooksPath=/dev/null', 'merge', '-q', '--no-commit', '--no-ff', 'main')
    staged = subprocess.run(['git', 'show', f':{todo.QUEUE}'], cwd=repo, capture_output=True, text=True).stdout
    assert todo.merged_from_main(repo, staged)
    assert not todo.merged_from_main(repo, staged + '{"id": "c"}\n')


def test_an_outside_check_that_died_in_an_outage_is_held_not_spent(monkeypatch):
    # f-ah-20261024-012014, f-ah-20261024-122409: bare Opus exited 1 with no message during
    # a network outage and the round was spent as exhausted.
    monkeypatch.syspath_prepend(str(ROOT / 'skills/herdr-ops/scripts'))
    monkeypatch.setattr(sys, 'argv', ['round.py'])
    rnd = load('skills/herdr-ops/scripts/round.py', 'round_outage_guard')
    def envelope(**extra):
        return json.dumps({'id': 'herdr-ops:outside_check', 'error': {
            'code': 'outside_incomplete', 'message': 'bare Opus exited 1: ', 'next': 'x',
            'failure_event': 'TRANSIENT_FAILURE', 'client': 'opus', 'commit': 'c', **extra}})
    monkeypatch.setattr(rnd.F, 'held', lambda since, until=None, settle=False: True)
    events = []
    for extra in ({}, {'answered': True}):
        monkeypatch.setattr(rnd, 'run_child', lambda script, args, out=envelope(**extra): (2, out))
        with pytest.raises(rnd.Refusal) as caught:
            rnd.call('outside_check.py')
        events.append((caught.value.event, caught.value.stop_state))
    assert events == [('INFRASTRUCTURE_HELD', 'infrastructure_hold'), ('TRANSIENT_FAILURE', 'died')]


def investigate_line(content, **entry):
    return json.dumps({'type': 'user', 'message': {'role': 'user', 'content': content}, **entry})


def test_investigate_takes_owner_words_only_from_human_entries(tmp_path):
    # f-ah-20261020-145437: <command-args> also appears in tool results and the compact summary.
    inv = load('scripts/investigate.py', 'investigate_origin_guard')
    command = '<command-name>/investigate</command-name><command-args>WORDS</command-args>'
    transcript = tmp_path / 't.jsonl'
    for entry in ({'origin': {'kind': 'tool'}}, {'origin': {'kind': 'human'}, 'isCompactSummary': True}, {}):
        transcript.write_text(investigate_line(command, **entry) + '\n')
        with pytest.raises(inv.Refused):
            inv.check_owner_words(transcript, ['WORDS'])
    transcript.write_text(investigate_line(command, origin={'kind': 'human'}) + '\n')
    inv.check_owner_words(transcript, ['WORDS'])


def test_investigate_snapshots_uncommitted_specs_and_earlier_owner_words(tmp_path):
    # f-ah-20261028-033905: the reader cloned HEAD, which lacked the earlier Spec the owner's words named.
    inv = load('scripts/investigate.py', 'investigate_snapshot_guard')
    repo = tmp_path / 'repo'
    (repo / 'docs/specs').mkdir(parents=True)
    git = lambda *a: subprocess.run(['git', *a], cwd=repo, check=True, capture_output=True, text=True).stdout
    git('init', '-q', '-b', 'main')
    (repo / '.gitignore').write_text('_dev/explore/\n')
    git('add', '.gitignore')
    git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--no-verify', '-m', 'base')
    head = git('rev-parse', 'HEAD').strip()
    (repo / 'docs/specs/old.md').write_text('# earlier Spec\n')
    earlier = repo / '_dev/explore/old'
    earlier.mkdir(parents=True)
    (earlier / 'brief.md').write_text("# Owner's words (verbatim)\n\nWORDS\n\n# Checked observations\n\n[]")
    (earlier / 'owner-answers.md').write_text("# Owner's answers (verbatim)\n\nANSWER")
    command = '<command-name>/investigate</command-name><command-args>NEW</command-args>'
    transcript = tmp_path / 't.jsonl'
    transcript.write_text(investigate_line(command, origin={'kind': 'human'}) + '\n')
    (tmp_path / 'obs.json').write_text('[]')
    args = argparse.Namespace(name='new', owner_words=['NEW'], observations=tmp_path / 'obs.json',
                              transcript=transcript, dry_run=True)
    commit = inv.brief(args, repo)['commit']
    assert git('show', f'{commit}:docs/specs/old.md') == '# earlier Spec\n'
    words = git('show', f'{commit}:_dev/owner-words/old.md')
    assert 'WORDS' in words and 'ANSWER' in words
    assert git('rev-parse', 'HEAD').strip() == head and git('status', '--porcelain', '-uno') == ''


def test_rounds_judge_a_lane_from_where_it_last_joined_main(tmp_path, monkeypatch):
    # f-ah-20261024-142626: after main was merged into a lane, base..head held main's changes.
    monkeypatch.syspath_prepend(str(ROOT / 'skills/herdr-ops/scripts'))
    monkeypatch.setattr(sys, 'argv', ['round.py'])
    rnd = load('skills/herdr-ops/scripts/round.py', 'round_judged_base_guard')
    repo = tmp_path / 'repo'
    repo.mkdir()
    run = lambda *a: subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', *a], cwd=repo, check=True,
                                    capture_output=True, text=True).stdout.strip()
    run('init', '-q', '-b', 'main')
    run('config', 'user.email', 'g@example.invalid')
    run('config', 'user.name', 'g')
    run('commit', '-q', '--allow-empty', '-m', 'base')
    base = run('rev-parse', 'HEAD')
    run('checkout', '-qb', 'lane')
    run('commit', '-q', '--allow-empty', '-m', 'lane work')
    run('checkout', '-q', 'main')
    run('commit', '-q', '--allow-empty', '-m', 'main moves')
    joined = run('rev-parse', 'HEAD')
    run('checkout', '-q', 'lane')
    run('merge', '-q', '--no-edit', 'main')
    assert rnd.judged_base(str(repo), base) == joined
    assert rnd.judged_base(str(repo), joined) == joined


def test_each_prompt_names_requests_not_yet_shown(tmp_path):
    # f-ah-20261024-183301: a finished round's request reached nobody until the owner asked.
    # agent-supervisor2 item 11: the backup hook prints what the Supervisor
    # reserves for this session's prompt; a confirmed request is not named again.
    from harness.supervisor import supervisor as S
    table = {10: dict(pid=10, parent=1, start='runtime', name='claude'),
             12: dict(pid=12, parent=10, start='hook', name='python')}
    engine = S.Supervisor(tmp_path / 'state', processes=lambda: table)
    try:
        engine.register(dict(runtime='claude', session_id='one', repository='/repo'), 10)
        key = 'claude:one'
        engine.observe(key, dict(binding=engine.s['sessions'][key]['binding'], pid=10, start='runtime',
                                 ready=True, status='idle'))
        repo = tmp_path / 'repo'
        (repo / 'docs').mkdir(parents=True)
        (repo / 'docs/TODO.jsonl').write_text('')
        items = [dict(id='a', type='LANDING', status='pending', recipient='owner', runtime='claude',
                      session='one', rows=['r'], decision='land')]
        queue = lambda: (repo / 'docs/human-input.jsonl').write_text(
            ''.join(json.dumps(i) + '\n' for i in items))
        def prompt(n):
            result = engine.handle(dict(op='backup', repository=str(repo), event_id=f'prompt-{n}'), 12)
            if result.get('attempt'):
                engine.handle(dict(op='printed', attempt=result['attempt']), 12)
                engine.show(engine.s['attempts'][result['attempt']]['notice'], 12)
            return result.get('text', '')
        queue()
        assert '#a' in prompt(1)
        assert prompt(2) == ''
        items.append(dict(items[0], id='b'))
        queue()
        assert '#b' in prompt(3)
    finally:
        engine.close()


def test_a_pointer_into_this_repository_resolves_inside_the_checked_tree(tmp_path):
    # f-ah-20261005-120320: in a worktree every role document read as pointed at by 0
    # pointers, because `~/harness/agent-harness/...` resolved to the canonical checkout.
    pointers = load('scripts/check_doc_pointers.py', 'doc_pointers_guard')
    target = pointers.HOME_PREFIX + 'harness/global/reference/x.md'
    assert pointers.resolve_target(target, tmp_path) == tmp_path / 'harness/global/reference/x.md'
    assert pointers.resolve_target('~/elsewhere/y.md', tmp_path) == Path.home() / 'elsewhere/y.md'


def test_the_shape_gate_accepts_the_settled_skill_shape(tmp_path):
    # f-ah-20261005-121312: S1 refused a `hooks` frontmatter key and S5 refused the
    # reference/ops/ one-section split, both settled shapes.
    gate = load('scripts/skill_shape/shape_gate.py', 'shape_gate_guard')
    skill = tmp_path / 'demo'
    (skill / 'reference/ops').mkdir(parents=True)
    (skill / 'SKILL.md').write_text('---\nname: demo\ndescription: A demo skill.\nhooks:\n  PreToolUse: []\n---\n\n'
                                    '# demo\n\nRead [one](reference/ops/one.md).\n')
    (skill / 'reference/ops/one.md').write_text('# one\n\nOne section.\n')
    findings = [(f.rule, f.message) for f in gate.check_skill(skill)]
    assert findings == [], findings
    (skill / 'reference/ops/deep').mkdir()
    (skill / 'reference/ops/deep/two.md').write_text('# two\n')
    assert [f.rule for f in gate.check_skill(skill)] == ['S5']


def test_the_leak_scan_needs_no_temporary_directory(tmp_path):
    # f-ah-20261006-121138: under a boundary denying writes outside the scratch, the scan's
    # bare mktemp failed and the gate exited 2 on clean and dirty fixtures alike.
    repo = tmp_path / 'repo'
    repo.mkdir()
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    (repo / 'clean.txt').write_text('nothing private here\n')
    (repo / 'list.txt').write_text('clean.txt\n')
    if not Path('/usr/bin/sandbox-exec').exists():
        pytest.skip('needs macOS sandbox-exec to deny writes')
    deny_writes = '(version 1)(allow default)(deny file-write* (require-not (literal "/dev/null")))'
    scan = subprocess.run(['/usr/bin/sandbox-exec', '-p', deny_writes, 'sh',
                           str(ROOT / 'skills/leak-check/leak_scan.sh'), '--files-from', 'list.txt'],
                          cwd=repo, capture_output=True, text=True)
    assert scan.returncode == 0 and 'GATE: pass' in scan.stdout, scan.stdout + scan.stderr


def test_a_landing_whose_merge_fails_exits_nonzero(tmp_path, monkeypatch):
    # f-ah-20261006-131848: the merge failed on local changes in main's tree, integrate
    # still exited 0, and `integrate.sh && close_lane.py` closed the lane with its work off main.
    integrate = load('harness/farm/integrate.py', 'integrate_merge_failure_guard')
    class Modules(SimpleNamespace):
        # Any other farm module call is a no-op, so only the merge result decides.
        def __getattr__(self, name):
            if name.endswith('Error'):
                return type(name, (Exception,), {})
            return lambda *a, **k: None
    modules = Modules(
        find=lambda *a: SimpleNamespace(contract='contracts/x.toml'), registry_path=lambda repo: repo,
        load=lambda path: SimpleNamespace(acceptance=[]), binding=lambda *a: None,
        preflight=lambda *a: None, enabled=lambda repo: False, write_candidate=lambda *a: None,
        candidate_receipt=lambda *a: {}, check_candidate=lambda *a: [], mint=lambda *a, **k: None)
    monkeypatch.setattr(integrate, '_load', lambda name: modules)
    monkeypatch.setattr(integrate, 'gather_issues', lambda repo, lane: ([], 'h' * 40))
    monkeypatch.setattr(integrate, 'main_head', lambda repo: 'm' * 40)
    monkeypatch.setattr(integrate, 'is_landed', lambda *a: False)
    monkeypatch.setattr(integrate, 'is_stale', lambda *a: False)
    monkeypatch.setattr(integrate, 'build_candidate', lambda *a: ('t' * 40, 'c' * 40))
    monkeypatch.setattr(integrate, 'earlier_acceptance', lambda *a: [])
    monkeypatch.setattr(integrate, 'changed_paths', lambda *a: [])
    monkeypatch.setattr(integrate, 'run_acceptance', lambda *a: ([], []))
    monkeypatch.setattr(integrate, 'candidate_receipt_path', lambda *a: tmp_path / 'r.json')
    monkeypatch.setattr(integrate, 'git', lambda *a: 't' * 40)
    monkeypatch.setattr(integrate, 'after_merge', lambda *a: pytest.fail('post-merge steps ran'), raising=False)
    monkeypatch.setattr(integrate.subprocess, 'run', lambda argv, **k: subprocess.CompletedProcess(argv, 128))
    monkeypatch.setattr(integrate, 'integration_lock', lambda repo: __import__('contextlib').nullcontext())
    result = integrate.land(tmp_path, 'seats-redesign-3', None)
    assert isinstance(result, int) and result != 0


def test_a_superseded_citation_is_flagged_only_where_the_file_may_be_edited(tmp_path):
    # f-ah-20261026-020402: the route went red on citations in failure records, the
    # v2 archive, the request log and terminal rows, none of which may be edited.
    citations = load('scripts/check_superseded_citations.py', 'superseded_citations_guard')
    root = tmp_path
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    old, new = 'd-ah-20260101-000001', 'd-ah-20260102-000002'
    (root / 'docs/decisions/relations').mkdir(parents=True)
    (root / 'docs/decisions/units').mkdir(parents=True)
    (root / 'docs/decisions/relations/r-ah-20260102-000003.md').write_text(
        f'- subject: {new}\n- type: supersedes\n- object: {old}\n')
    (root / 'docs/failures').mkdir()
    (root / 'docs/failures/f-ah-20260101-000004.md').write_text(f'- premise: per {old}\n')
    (root / 'docs/specs').mkdir()
    for name in ('closed', 'open', 'pinned'):
        (root / f'docs/specs/{name}.md').write_text(f'Build {old} for {name}.\n')
    digest = __import__('hashlib').sha256((root / 'docs/specs/pinned.md').read_bytes()).hexdigest()
    (root / 'docs/decisions/units/d-ah-20260101-000005.md').write_text(f'- choice: SHA-256 {digest}\n')
    (root / 'docs/TODO.jsonl').write_text(
        json.dumps({'id': 't-1', 'status': 'done', 'spec': 'docs/specs/closed.md', 'reason': old}) + '\n'
        + json.dumps({'id': 't-2', 'status': 'open', 'spec': 'docs/specs/open.md', 'reason': old}) + '\n')
    (root / 'docs/TODO.done.jsonl').write_text(json.dumps({'id': 't-0', 'body': old}) + '\n')
    (root / 'docs/human-input.jsonl').write_text(json.dumps({'decision': old}) + '\n')
    (root / 'live.py').write_text(f'# {old}\n')
    subprocess.run(['git', '-C', str(root), 'add', '-A'], check=True)
    result = citations.check_tree(root, root / 'docs/decisions/relations')
    assert sorted(v.split(': ')[0] for v in result.violations) == [
        'docs/TODO.jsonl:2', 'docs/specs/open.md:1', 'live.py:1']


def test_a_lane_may_file_a_new_failure_record(monkeypatch):
    # f-ah-20261026-190134 and f-ah-20261020-153352: the contract owned only existing
    # failure records, so a worker obeying the global rule to file one had to stop and ask.
    todo = load('scripts/todo_v3.py', 'todo_v3_failure_owned_guard')
    rows = queue_rows('t-ah-20261026-184406')
    spec = SimpleNamespace(path='docs/specs/t-ah-20261026-184406.md', owned_paths=['scripts/x.py'])
    monkeypatch.setattr(todo, 'load', lambda root: (rows, {spec.path: spec}))
    monkeypatch.setattr(todo, 'ready_rows', lambda root: rows)
    monkeypatch.setattr(todo, 'next_steps', lambda rows, specs, identity: [])
    import tomllib
    contract = tomllib.loads(todo.contract_for(ROOT, 't-ah-20261026-184406', '184406-1', committed=False))
    matcher = todo.farm_modules()[0]
    assert matcher.matches('docs/failures/f-ah-20261026-190134.md', contract['owned_paths'])
    assert not matcher.matches('docs/failures/collected.jsonl', contract['owned_paths'])


@pytest.mark.parametrize('acceptance, placeholder', [
    ("python3 -c 'm=\"python3 scripts/todo_v3.py acceptance-missing --row \";print(m)'", False),
    ('python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261021-154515', True),
    ('bash -c "python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261021-154515"', True),
])
def test_a_python_program_quoting_the_placeholder_is_not_a_placeholder(monkeypatch, acceptance, placeholder):
    # f-ah-20261027-021848: row 154515's probe quotes the placeholder and was escalated.
    controller = load('harness/farm/controller.py', 'controller_placeholder_guard')
    row = dict(id='t-ah-20261021-154515', spec='docs/specs/admit-placeholder-id.md')
    monkeypatch.setattr(controller.V, 'acceptance_command', lambda root, r: acceptance)
    result = controller.Controller(ROOT).start_check(row)
    assert (result is not None and result['reason'] == 'acceptance-missing') == placeholder


def test_a_held_new_spec_needs_no_investigation(tmp_path, monkeypatch):
    # Owner 2026-10-29: 「investigate打っていないtodoのケースも残せるようにしたいな」.
    # This checks the admission rule, not the commit checks, so admit runs in-process
    # in a clone and its commit is not made.
    clone = tmp_path / 'clone'
    subprocess.run(['git', 'clone', '-q', str(ROOT), str(clone)], check=True)
    (clone / 'docs/specs/probe-hold.md').write_text(
        '## Scope\n\n- `scripts/todo_v3.py` is unchanged; this is a probe.\n\n'
        '## Owned paths\n\n## Acceptance\n\n`python3 scripts/todo_v3.py validate`\n')
    import todo_v3
    from harness.supervisor import supervisor
    # The admitting session is the Supervisor's answer, an external service here.
    monkeypatch.setattr(supervisor, 'caller_identity', lambda: {
        'runtime': 'claude', 'session': 'hold-probe', 'key': 'claude:hold-probe'})
    committed = []
    monkeypatch.setattr(todo_v3, 'commit_paths', lambda root, paths, message: committed.append(message))
    kwargs = dict(owner_words='w', why='probe')
    with pytest.raises(todo_v3.V3Error, match='requires --investigation'):
        todo_v3.admit(clone, 'docs/specs/probe-hold.md', **kwargs)
    assert committed == []
    todo_v3.admit(clone, 'docs/specs/probe-hold.md', hold=True, **kwargs)
    rows = [json.loads(line) for line in (clone / 'docs/TODO.jsonl').read_text().splitlines()]
    assert [r['hold'] for r in rows if r['spec'] == 'docs/specs/probe-hold.md'] == [True]
    assert len(committed) == 1 and committed[0].startswith('Admit docs/specs/probe-hold.md as ')


def test_a_left_behind_takes_the_owners_own_words(monkeypatch):
    # Owner 2026-10-29: 「GO」 on passing the owner's words where no tracked file answers a left_behind.
    monkeypatch.syspath_prepend(str(ROOT / 'skills/herdr-ops/scripts'))
    rnd = load('skills/herdr-ops/scripts/round.py', 'round_owner_words_guard')
    monkeypatch.setattr(rnd, 'handed_items', lambda previous, record: [{'id': '5:1'}])
    monkeypatch.setattr(rnd.C, 'quotation_sources', lambda worktree, base: {})
    args = SimpleNamespace(worktree='.', base='HEAD')
    entries = [{'item_id': '5:1', 'owner_words': '後回し'}]
    assert rnd.approach_entries(args, entries, [], {}) == entries
    for bad in ([{'item_id': '5:1', 'owner_words': ' '}], [{'item_id': '9:9', 'owner_words': 'x'}],
                [{'item_id': '5:1', 'text': 'free'}]):
        with pytest.raises(rnd.Refusal):
            rnd.approach_entries(args, bad, [], {})


def test_a_suppression_path_written_from_home_matches_the_absolute_path():
    guard = load('harness/design-guard/visual_guard.py', 'visual_guard_home')
    entries = [{"rule": "r", "paths": ["~/Projects/x/page.py"]}]
    absolute = os.path.join(os.path.expanduser("~"), "Projects/x/page.py")
    kept, dropped = guard.apply_suppressions([("r", "m")], absolute, entries)
    assert (kept, dropped) == ([], [("r", "m")])
