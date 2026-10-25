"""Guards for failure records fixed by the owner's one-time order of 2026-10-25.

Each test is red on the failure as it happened and green once the premise holds.
"""
import importlib.util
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

    def fake_popen(argv, *args, **kwargs):
        if argv[0] == '/bin/sh':  # detach's shell; git and other calls run for real
            return started.append(argv)
        return popen(argv, *args, **kwargs)
    monkeypatch.setattr(controller.subprocess, 'Popen', fake_popen)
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
