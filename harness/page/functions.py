"""What the owner does to a session, as the vendor's own client does it
(docs/specs/leave-herdr.md item 3).

The page holds back nothing the owner types. Claude Code gets every line as
typed and answers it itself, a refusal included (`typed`). What only its
terminal screen draws, the page's buttons and menu ask of the CLI with the
control request its own clients use (`operate`). A Codex app-server reads no
command, so a command of Codex's own list, typed or picked, is the method the
terminal screen calls, and any other line goes as typed.

`session` is what a function acts on; server.py gives it. Each function returns
one result the page shows: `sent`, `note`, `data`, `choose`, `copy`,
`download`, `client`, `switch` or `ask`.
"""
from __future__ import annotations

import json
from pathlib import Path


class Unusable(ValueError):
    """The function cannot be run as asked."""


class NeedsArgument(Unusable):
    """The function needs words the owner has not given yet."""


def sent():
    return dict(kind='sent')


def note(text):
    return dict(kind='note', text=text)


def data(title, value, then=None):
    """`then`: what to ask the owner for next, under the value shown."""
    return dict(kind='data', title=title, data=value, **({'then': then} if then else {}))


def ask(title, command):
    """The owner's words, which are put after `command` and run."""
    return dict(kind='ask', title=title, command=command)


def choose(title, choices):
    """`choices`: (label, command to run when picked, a line under the label)."""
    return dict(kind='choose', title=title,
                choices=[dict(label=label, command=command, note=under or '') for label, command, under in choices])


def client(action, **more):
    return dict(kind='client', action=action, **more)


def confirm(title, command, under):
    return choose(title, [('実行する', command, under)])


def need(argument, usage):
    if not argument:
        raise NeedsArgument(f'使い方: {usage}')
    return argument


def replies(session):
    return [e['text'] for e in session.events() if e['kind'] == 'message' and e.get('role') == 'assistant']


def copy_reply(session, argument):
    found = replies(session)
    number = int(argument) if argument.isdigit() else 1
    if not 1 <= number <= len(found):
        raise Unusable('コピーできる返信がありません')
    return dict(kind='copy', text=found[-number])


# --- Claude Code -----------------------------------------------------------------------------

def claude_request(subtype, title):
    def run(session, argument):
        return data(title, session.control(subtype))
    return run


def claude_model(session, argument):
    if argument:
        session.operate('set_model', model=argument)
        return note(f'モデルを {argument} にしました')
    models = session.info()['vendor_info'].get('models') or []
    return choose('モデル', [(m.get('displayName') or m.get('value'), f'/model {m.get("value")}', m.get('description'))
                          for m in models])


def claude_effort(session, argument):
    if argument:
        session.message(f'/effort {argument}')
        return sent()
    vendor = session.info()['vendor_info']
    now = (vendor.get('now') or {}).get('model')
    models = vendor.get('models') or []
    found = next((m for m in models if now in (m.get('value'), m.get('resolvedModel'))), None)
    levels = (found or {}).get('supportedEffortLevels') or ['low', 'medium', 'high', 'xhigh', 'max']
    return choose('Effort', [(level, f'/effort {level}', '') for level in [*levels, 'auto', 'status']])


CLAUDE_MODES = (('default', '確認しながら'), ('acceptEdits', '編集は自動で承認'), ('plan', 'プランモード'),
                ('auto', 'auto'), ('bypassPermissions', 'すべて承認なし'))


def claude_mode(session, argument):
    if argument:
        session.operate('set_permission_mode', mode=argument)
        return note(f'権限モードを {argument} にしました')
    return choose('権限モード', [(mode, f'/mode {mode}', under) for mode, under in CLAUDE_MODES])


def claude_plan(session, argument):
    session.operate('set_permission_mode', mode='plan')
    if argument:
        session.message(argument)
        return sent()
    return note('プランモードにしました')


def claude_permissions(session, argument):
    return data('権限のルール（モードの切り替えは /mode）', session.control('list_permission_rules'))


def claude_config(session, argument):
    if argument:
        session.message(f'/config {argument}')
        return sent()
    return data('設定（変更は /config key=value）', session.control('get_settings').get('effective'))


def claude_mcp(session, argument):
    words = argument.split()
    usage = '使い方: /mcp reconnect|enable|disable|auth|clear-auth サーバー名、/mcp callback サーバー名 URL'
    if not words:
        found = session.control('mcp_status').get('mcpServers') or []
        if not found:
            return note('MCP サーバーはありません')
        return choose('MCP サーバー', [(f'{s.get("name")} にサインイン', f'/mcp auth {s.get("name")}', '')
                                  for s in found if s.get('status') == 'needs-auth'] +
                      [(f'{s.get("name")}（{s.get("status")}）を再接続', f'/mcp reconnect {s.get("name")}', '')
                       for s in found] +
                      [(f'{s.get("name")} を{"有効" if s.get("status") == "disabled" else "無効"}にする',
                        f'/mcp {"enable" if s.get("status") == "disabled" else "disable"} {s.get("name")}', '')
                       for s in found])
    verb = words[0]
    if verb == 'callback':
        # The sign-in's return address, pasted back when the browser could not reach it. A name may hold spaces.
        if len(words) < 3:
            raise Unusable(usage)
        name = ' '.join(words[1:-1])
        session.control('mcp_oauth_callback_url', serverName=name, callbackUrl=words[-1])
        return note(f'{name} のサインインを送りました')
    name = need(' '.join(words[1:]), usage)
    if verb == 'auth':
        return data(f'{name} のサインイン: authUrl をこのマシンのブラウザで開きます',
                    session.control('mcp_authenticate', serverName=name),
                    then=ask('戻り先が開けなかったときは、その URL を貼ります', f'/mcp callback {name} '))
    if verb == 'clear-auth':
        session.control('mcp_clear_auth', serverName=name)
    elif verb == 'reconnect':
        session.control('mcp_reconnect', serverName=name)
    elif verb in ('enable', 'disable'):
        session.control('mcp_toggle', serverName=name, enabled=verb == 'enable')
    else:
        raise Unusable(usage)
    return note(f'{name}: {verb} しました')


def claude_login(session, argument):
    """As the vendor's own clients sign in: the CLI gives two addresses, one that returns to the CLI by itself
    from a browser on this machine, and one that shows a code to paste back."""
    if not argument:
        return choose('サインイン（終えると、このマシンの Claude Code が使うアカウントが替わります）',
                      [('Claude のサブスクリプションで', '/login --claude', ''),
                       ('Anthropic Console（API の従量課金）で', '/login --console', '')])
    if argument in ('--claude', '--console'):
        return data('automaticUrl をこのマシンのブラウザで開きます。戻れないときは manualUrl を開きます',
                    session.control('claude_authenticate', loginWithClaudeAi=argument == '--claude'),
                    then=ask('manualUrl で出たコードを貼ります', '/login '))
    code, _, state = argument.partition('#')
    if not state:
        raise Unusable('出たコードは # から後ろも含めて貼ってください')
    answer = session.control('claude_oauth_callback', authorizationCode=code, state=state)
    return data('サインインしました', answer.get('account', answer))


def claude_remote_control(session, argument):
    if argument == 'off':
        session.control('remote_control', enabled=False)
        return note('Remote Control を切りました')
    if argument == '--on':
        answer = session.control('remote_control', enabled=True)
        return data('claude.ai から操作できます（session_url を開きます）', answer)
    return choose('Remote Control', [('この会話を claude.ai から操作できるようにする', '/remote-control --on',
                                      '会話の内容が claude.ai に送られます'),
                                     ('切る', '/remote-control off', '')])


def claude_export(session, argument):
    answer = session.control('export_conversation')
    return dict(kind='download', name=argument or answer.get('default_filename') or 'conversation.txt',
                text=answer.get('text', ''))


def claude_tasks(session, argument):
    words = argument.split()
    if not words:
        tasks = session.info()['vendor_info'].get('background') or []
        choices = []
        for task in tasks:
            label = task.get('description') or task.get('id')
            choices.append((f'出力を見る: {label}', f'/tasks output {task.get("id")}', task.get('type')))
            choices.append((f'止める: {label}', f'/tasks stop {task.get("id")}', ''))
        choices.append(('実行中のコマンドとサブエージェントを裏に回す', '/tasks background', ''))
        if tasks:
            choices.append(('すべて止める', '/tasks stop-all', ''))
        return choose(f'バックグラウンドの作業 {len(tasks)} 件', choices)
    if words[0] == 'background':
        return data('裏に回しました', session.control('background_tasks'))
    if words[0] == 'stop-all':
        tasks = session.info()['vendor_info'].get('background') or []
        for task in tasks:
            session.control('stop_task', task_id=task.get('id'))
        return note(f'{len(tasks)} 件を止めました')
    identity = need(' '.join(words[1:]), '/tasks output|stop ID')
    if words[0] == 'output':
        return data(f'{identity} の出力', session.control('get_task_output', task_id=identity))
    if words[0] == 'stop':
        session.control('stop_task', task_id=identity)
        return note(f'{identity} を止めました')
    raise Unusable('使い方: /tasks [output ID|stop ID|stop-all|background]')


def claude_btw(session, argument):
    answer = session.control('side_question', question=need(argument, '/btw 質問'))
    return data('横からの質問への答え（会話には残りません）', answer.get('response', answer))


def claude_cd(session, argument):
    path = need(argument, '/cd ディレクトリ')
    if path.startswith('--trust '):
        path = path[len('--trust '):]
        answer = session.control('set_cwd', path=path, trust_accepted=True, trusted_directory=path)
    else:
        answer = session.control('set_cwd', path=path)
    if answer.get('status') == 'needs_trust':
        directory = answer.get('directory') or path
        return confirm(f'{directory} を信頼して移動しますか', f'/cd --trust {directory}', '')
    return data('作業ディレクトリ', answer)


def claude_add_dir(session, argument):
    """Into the settings layer the session was started with. The protocol's `add_directory` mounts a folder of a
    cloud session, and `register_repo_root` takes only a folder under the working directory."""
    path = Path(need(argument, '/add-dir ディレクトリ')).expanduser()
    if not path.is_absolute():
        path = Path(session.cwd()) / path
    if not path.is_dir():
        raise Unusable(f'{path} というディレクトリはありません')
    path = str(path.resolve())
    layers = session.control('get_settings').get('sources') or []
    permissions = dict(next((each.get('settings', {}).get('permissions') or {} for each in layers
                             if each.get('source') == 'flagSettings'), {}))
    permissions['additionalDirectories'] = [*(permissions.get('additionalDirectories') or []), path]
    session.control('apply_flag_settings', settings=dict(permissions=permissions))
    rules = session.control('list_permission_rules').get('state') or {}
    return data('ディレクトリを追加しました', rules.get('workspaceDirectories'))


def claude_thinking(session, argument):
    if argument not in ('on', 'off'):
        return choose('拡張思考', [('on', '/thinking on', ''), ('off', '/thinking off', '')])
    session.control('set_max_thinking_tokens', max_thinking_tokens=0 if argument == 'off' else None)
    return note(f'拡張思考を {argument} にしました')


def claude_feedback(session, argument):
    if argument.startswith('--send '):
        return data('フィードバックを送りました', session.control('submit_feedback', description=argument[7:], surface='sdk'))
    text = need(argument, '/feedback 内容')
    return confirm('Anthropic にフィードバックを送りますか', f'/feedback --send {text}', '会話の内容も送られます')


# The functions the page offers for a Claude Code agent beside the lines the owner types.
CLAUDE_MENU = (
    ('model', 'モデルを選ぶ'), ('effort', 'Effort を選ぶ'), ('mode', '権限モードを選ぶ'), ('plan', 'プランモードにする'),
    ('permissions', '権限のルールを見る'), ('config', '設定を見る'), ('mcp', 'MCP サーバー'), ('hooks', 'フックを見る'),
    ('memory', 'メモリを見る'), ('skills', 'スキルを見る'), ('status', '状態を見る'), ('sandbox', 'サンドボックスを見る'),
    ('chrome', 'Chrome 連携を見る'), ('diff', '作業ツリーの差分を見る'), ('reload-plugins', 'プラグインを読み直す'),
    ('tasks', 'バックグラウンドの作業'), ('btw', '会話に残さず質問する'), ('thinking', '拡張思考を切り替える'),
    ('cd', '作業ディレクトリを変える'), ('add-dir', '作業ディレクトリを足す'), ('copy', '直前の返事をコピーする'),
    ('export', '会話を書き出す'), ('resume', '以前の会話を再開する'), ('branch', '会話を分岐する'),
    ('fork', '分岐して指示を出す'), ('restart', '起動し直す'), ('focus', '集中表示を切り替える'),
    ('rate-limit-options', '利用上限のあとの再開'), ('login', 'サインインする'),
    ('remote-control', 'claude.ai から操作する'), ('feedback', 'フィードバックを送る'), ('exit', 'このエージェントを終了する'),
)


def claude_help(session, argument):
    return choose('機能（入力欄に打った行は、そのまま Claude Code に渡ります）',
                  [(label, f'/{name}', f'/{name}') for name, label in CLAUDE_MENU])


def claude_resume(session, argument):
    if argument:
        return dict(kind='switch', id=session.continue_as(argument, fork=False, replace=False))
    found = session.earlier_sessions()
    if not found:
        return note('再開できる会話が見つかりません。/resume セッションID でも再開できます')
    return choose('再開する会話', [(title, f'/resume {identity}', identity) for identity, title in found])


def claude_branch(session, argument):
    return dict(kind='switch', id=session.continue_as(session.identity(), fork=True, replace=False))


def claude_fork(session, argument):
    new = session.continue_as(session.identity(), fork=True, replace=False, prompt=argument or None)
    return dict(kind='switch', id=new)


def claude_restart(session, argument):
    return dict(kind='switch', id=session.continue_as(session.identity(), fork=False, replace=True))


def close(session, argument):
    session.close()
    return note('このエージェントを終了しました')


def claude_limit(session, argument):
    if argument == 'cancel':
        session.cancel_reset()
        return note('リセット時の自動再開を取り消しました')
    return choose('利用上限', [('リセット時の自動再開を取り消す', '/rate-limit-options cancel', ''),
                           ('使用状況を見る', '/usage', '')])


CLAUDE = {
    'model': claude_model, 'effort': claude_effort, 'mode': claude_mode, 'plan': claude_plan,
    'permissions': claude_permissions, 'config': claude_config, 'mcp': claude_mcp,
    'hooks': claude_request('get_hooks_listing', 'フック'),
    'memory': claude_request('get_memory_dialog', 'メモリ'),
    'skills': claude_request('get_skills_dialog', 'スキル'),
    'status': claude_request('get_status', '状態'),
    'sandbox': claude_request('get_sandbox_dialog', 'サンドボックス'),
    'chrome': claude_request('get_chrome_dialog', 'Chrome 連携'),
    'diff': claude_request('get_workspace_diff', '作業ツリーの差分'),
    'reload-plugins': claude_request('reload_plugins', 'プラグインを読み直しました'),
    'export': claude_export, 'tasks': claude_tasks,
    'btw': claude_btw, 'cd': claude_cd, 'add-dir': claude_add_dir, 'thinking': claude_thinking,
    'feedback': claude_feedback, 'help': claude_help, 'copy': copy_reply,
    'resume': claude_resume, 'branch': claude_branch, 'fork': claude_fork, 'restart': claude_restart,
    'exit': close, 'rate-limit-options': claude_limit,
    'login': claude_login, 'remote-control': claude_remote_control,
    'focus': lambda session, argument: client('focus'),
}


# --- Codex -----------------------------------------------------------------------------------

def codex_status(session, argument):
    info = session.info()
    return data('状態', dict(session=info.get('session'), cwd=info.get('cwd'), now=info['vendor_info'].get('now'),
                           token_usage=info['vendor_info'].get('usage'),
                           account=session.call('account/read'),
                           rate_limits=session.call('account/rateLimits/read')))


def codex_usage(session, argument):
    return data('使用量', dict(rate_limits=session.call('account/rateLimits/read'),
                            usage=session.call('account/usage/read')))


def settings(session, **changes):
    session.call('thread/settings/update', threadId='$thread', **changes)


def models_of(session):
    return session.call('model/list').get('data') or []


def current_model(session):
    found = (session.info()['vendor_info'].get('now') or {}).get('model') or session.info()['start'].get('model')
    if found:
        return found
    listed = models_of(session)
    return next((m['model'] for m in listed if m.get('isDefault')), listed[0]['model'] if listed else None)


def efforts_of(model):
    return [e.get('reasoningEffort') if isinstance(e, dict) else e for e in model.get('supportedReasoningEfforts') or []]


def codex_model(session, argument):
    words = argument.split()
    if not words:
        return choose('モデル', [(m.get('displayName') or m['model'], f'/model {m["model"]}', m.get('description'))
                              for m in models_of(session) if not m.get('hidden')])
    changes = dict(model=words[0])
    if len(words) > 1:
        changes['effort'] = words[1]
    settings(session, **changes)
    if len(words) == 1:
        found = next((m for m in models_of(session) if m['model'] == words[0]), None)
        if found:
            return choose(f'{words[0]} にしました。推論の強さ',
                          [(level, f'/model {words[0]} {level}', '') for level in efforts_of(found)])
    return note(f'モデルを {" ".join(words)} にしました')


def codex_effort(session, argument):
    if argument:
        settings(session, effort=argument)
        return note(f'推論の強さを {argument} にしました')
    model = current_model(session)
    found = next((m for m in models_of(session) if m['model'] == model), {})
    return choose('推論の強さ', [(level, f'/effort {level}', '') for level in efforts_of(found)])


def codex_fast(session, argument):
    model = current_model(session)
    found = next((m for m in models_of(session) if m['model'] == model), {})
    tier = next((t for t in found.get('serviceTiers') or [] if 'fast' in (t.get('name', '') + t.get('id', '')).lower()),
                None)
    if tier is None:
        raise Unusable(f'{model} には Fast の tier がありません')
    if argument not in ('on', 'off'):
        return choose('Fast', [('on', '/fast on', tier.get('description')), ('off', '/fast off', '')])
    settings(session, serviceTier=tier['id'] if argument == 'on' else 'default')
    return note(f'Fast を {argument} にしました')


CODEX_PERMISSIONS = {
    'read-only': ('読むだけ。変更の前に確認', 'on-request', dict(type='readOnly')),
    'auto': ('作業ディレクトリ内は自動、外は確認', 'on-request', dict(type='workspaceWrite')),
    'full-access': ('すべて確認なし', 'never', dict(type='dangerFullAccess')),
}


def codex_permissions(session, argument):
    if argument not in CODEX_PERMISSIONS:
        return choose('権限', [(name, f'/permissions {name}', under) for name, (under, _, _) in CODEX_PERMISSIONS.items()])
    _, policy, sandbox = CODEX_PERMISSIONS[argument]
    settings(session, approvalPolicy=policy, sandboxPolicy=sandbox)
    return note(f'権限を {argument} にしました')


def codex_plan(session, argument):
    mode = 'default' if argument == 'off' else 'plan'
    settings(session, collaborationMode=dict(mode=mode, settings=dict(
        model=current_model(session), reasoning_effort=None, developer_instructions=None)))
    if argument and argument != 'off':
        session.message(argument)
        return sent()
    return note('プランモードを抜けました' if mode == 'default' else 'プランモードにしました（/plan off で戻る）')


def codex_config(session, argument):
    if '=' not in argument:
        return data('設定（変更は /config キー=値）', session.call('config/read', cwd=session.cwd()).get('config'))
    key, value = (part.strip() for part in argument.split('=', 1))
    try:
        value = json.loads(value)
    except ValueError:
        pass
    return data('設定を書きました', session.call('config/value/write', keyPath=key, value=value, mergeStrategy='replace'))


def codex_clear(session, argument):
    session.call('thread/start')
    return note('新しい会話を始めました')


def codex_rename(session, argument):
    session.call('thread/name/set', threadId='$thread', name=need(argument, '/rename 名前'))
    return note(f'名前を {argument} にしました')


def codex_compact(session, argument):
    session.call('thread/compact/start', threadId='$thread')
    return note('会話の要約を始めました')


def codex_archive(session, argument):
    if argument != '--yes':
        return confirm('この会話をアーカイブして終了しますか', '/archive --yes', '')
    session.call('thread/archive', threadId='$thread')
    session.close()
    return note('アーカイブして終了しました')


def codex_delete(session, argument):
    if argument != '--yes':
        return confirm('この会話を完全に削除して終了しますか', '/delete --yes', '元に戻せません')
    session.call('thread/delete', threadId='$thread')
    session.close()
    return note('削除して終了しました')


def codex_diff(session, argument):
    def git(*arguments):
        return session.call('command/exec', command=['git', *arguments], cwd=session.cwd(),
                            sandboxPolicy=dict(type='readOnly')).get('stdout', '')
    return data('差分', dict(diff=git('diff', 'HEAD'), untracked=git('ls-files', '--others', '--exclude-standard')))


def codex_experimental(session, argument):
    words = argument.split()
    if len(words) == 2 and words[1] in ('on', 'off'):
        session.call('experimentalFeature/enablement/set', enablement={words[0]: words[1] == 'on'})
        return note(f'{words[0]} を {words[1]} にしました')
    found = session.call('experimentalFeature/list', threadId='$thread').get('data') or []
    return choose('実験的な機能', [(f'{f.get("name")}: {"on" if f.get("enabled") else "off"}',
                             f'/experimental {f.get("name")} {"off" if f.get("enabled") else "on"}',
                             f.get('description') or f.get('stage')) for f in found])


def codex_approve(session, argument):
    event = session.last_denial()
    if event is None:
        raise Unusable('自動レビューが断った操作はありません')
    session.call('thread/approveGuardianDeniedAction', threadId='$thread', event=event)
    return note('断られた操作を一度だけ許可しました')


def codex_memories(session, argument):
    if argument in ('on', 'off'):
        session.call('thread/memoryMode/set', threadId='$thread', mode='enabled' if argument == 'on' else 'disabled')
        return note(f'この会話のメモリを {argument} にしました')
    if argument == 'reset --yes':
        session.call('memory/reset')
        return note('メモリを消しました')
    return choose('メモリ', [('この会話で使う', '/memories on', ''), ('この会話で使わない', '/memories off', ''),
                          ('すべて消す', '/memories reset --yes', '元に戻せません')])


def codex_listing(method, title, **params):
    def run(session, argument):
        filled = {k: ([session.cwd()] if v == '$cwds' else v) for k, v in params.items()}
        return data(title, session.call(method, **filled))
    return run


def codex_plugins(session, argument):
    words = argument.split()
    if len(words) == 2 and words[0] == 'install':
        return data('導入しました', session.call('plugin/install', pluginName=words[1]))
    if len(words) == 2 and words[0] == 'uninstall':
        return data('削除しました', session.call('plugin/uninstall', pluginId=words[1]))
    return data('プラグイン（/plugins install 名前、/plugins uninstall ID）', session.call('plugin/list', cwds=[session.cwd()]))


def codex_subagents(session, argument):
    return data('サブエージェントの会話', session.call('thread/list', parentThreadId=session.identity()))


def codex_import(session, argument):
    found = session.call('externalAgentConfig/detect', cwds=[session.cwd()], includeHome=True)
    if argument == '--yes':
        return data('取り込みました', session.call('externalAgentConfig/import', migrationItems=found.get('items') or []))
    return dict(choose('ほかのエージェントの設定を取り込む', [('すべて取り込む', '/import --yes', '')]), data=found)


def codex_feedback(session, argument):
    if argument.startswith('--send '):
        return data('フィードバックを送りました', session.call(
            'feedback/upload', classification='other', reason=argument[7:], threadId='$thread', includeLogs=False))
    return confirm('OpenAI にフィードバックを送りますか', f'/feedback --send {need(argument, "/feedback 内容")}', '')


INIT_PROMPT = ('Create an AGENTS.md file in the current directory that serves as a contributor guide for this '
               'repository: its layout, how to build, test and run it, its style and its commit conventions. '
               'Keep it short and specific to what is here. If one exists, do not overwrite it; say so.')


def codex_init(session, argument):
    session.message(INIT_PROMPT)
    return sent()


def codex_logout(session, argument):
    if argument != '--yes':
        return confirm('Codex からサインアウトしますか', '/logout --yes', 'この機械の Codex すべてに効きます')
    session.call('account/logout')
    return note('サインアウトしました')


def codex_ps(session, argument):
    found = session.call('thread/backgroundTerminals/list', threadId='$thread').get('data') or []
    if not found:
        return note('バックグラウンドの端末はありません')
    return dict(choose(f'バックグラウンドの端末 {len(found)} 件',
                       [(f'止める: {t.get("command") or t.get("processId")}', f'/stop {t.get("processId")}', '')
                        for t in found] + [('すべて止める', '/stop', '')]), data=found)


def codex_stop(session, argument):
    if argument:
        session.call('thread/backgroundTerminals/terminate', threadId='$thread', processId=argument)
        return note(f'{argument} を止めました')
    session.call('thread/backgroundTerminals/clean', threadId='$thread')
    return note('バックグラウンドの端末をすべて止めました')


def codex_goal(session, argument):
    if not argument:
        return data('目標（/goal 文 で設定、/goal pause|resume|clear）', session.call('thread/goal/get', threadId='$thread'))
    if argument == 'clear':
        session.call('thread/goal/clear', threadId='$thread')
        return note('目標を消しました')
    if argument in ('pause', 'resume'):
        return data('目標', session.call('thread/goal/set', threadId='$thread',
                                       status='paused' if argument == 'pause' else 'active'))
    return data('目標を設定しました', session.call('thread/goal/set', threadId='$thread', objective=argument, status='active'))


def codex_resume(session, argument):
    if argument:
        session.call('thread/resume', threadId=argument)
        return note('会話を再開しました')
    found = session.call('thread/list', cwd=session.cwd(), limit=30).get('data') or []
    if not found:
        return note('再開できる会話がありません')
    return choose('再開する会話', [((t.get('name') or t.get('preview') or t['id'])[:80], f'/resume {t["id"]}', t['id'])
                             for t in found])


def codex_review(session, argument):
    words = argument.split(maxsplit=1)
    if not argument:
        target = dict(type='uncommittedChanges')
    elif words[0] == 'base' and len(words) == 2:
        target = dict(type='baseBranch', branch=words[1])
    elif words[0] == 'commit' and len(words) == 2:
        target = dict(type='commit', sha=words[1])
    else:
        target = dict(type='custom', instructions=argument)
    session.call('review/start', threadId='$thread', target=target)
    return note('レビューを始めました')


def codex_sample(session, prompt):
    """A question answered from the conversation's context that is not added to it."""
    turn = session.last_turn()
    if turn is None:
        raise Unusable('終わったターンがまだありません')
    return session.call('thread/sample', threadId='$thread', expectedTurnId=turn, prompt=prompt,
                        allowInProgressTurn=True).get('text', '')


def codex_btw(session, argument):
    return data('横からの質問への答え（会話には残りません）', codex_sample(session, need(argument, '/btw 質問')))


def codex_recap(session, argument):
    return data('ここまでのまとめ（会話には残りません）', codex_sample(
        session, 'Summarize this conversation so far in a few lines: what was asked, what was done, what is left.'))


def codex_export(session, argument):
    parts = []
    for event in session.events():
        if event['kind'] == 'message' and not event.get('note'):
            parts.append(f'## {"User" if event.get("role") == "user" else "Codex"}\n\n{event["text"]}\n')
        elif event['kind'] == 'tool_use':
            parts.append(f'```\n{event.get("name")}: {json.dumps(event.get("input"), ensure_ascii=False)}\n```\n')
    return dict(kind='download', name=argument or 'conversation.md', text='\n'.join(parts))


def codex_cd(session, argument):
    settings(session, cwd=need(argument, '/cd ディレクトリ'))
    return note(f'作業ディレクトリを {argument} にしました')


def codex_pwd(session, argument):
    return note((session.info()['vendor_info'].get('now') or {}).get('cwd') or session.cwd())


def codex_warnings(session, argument):
    return data('警告', session.warnings() or 'ありません')


def codex_shell(session, argument):
    session.call('thread/shellCommand', threadId='$thread', command=need(argument, '!コマンド'))
    return sent()


def codex_help(session, argument):
    return choose('コマンド', [(f'/{name}', f'/{name}', '') for name in CODEX_COMMANDS])


CODEX = {
    'status': codex_status, 'usage': codex_usage, 'model': codex_model, 'effort': codex_effort, 'fast': codex_fast,
    'permissions': codex_permissions, 'plan': codex_plan, 'config': codex_config,
    'debug-config': codex_listing('config/read', '設定の層', includeLayers=True),
    'clear': codex_clear, 'new': codex_clear, 'rename': codex_rename, 'compact': codex_compact,
    'archive': codex_archive, 'delete': codex_delete, 'copy': copy_reply, 'diff': codex_diff,
    'exit': close, 'quit': close, 'experimental': codex_experimental, 'approve': codex_approve,
    'memories': codex_memories, 'skills': codex_listing('skills/list', 'スキル（$名前 で使う）', cwds='$cwds'),
    'hooks': codex_listing('hooks/list', 'フック', threadId='$thread'),
    'mcp': codex_listing('mcpServerStatus/list', 'MCP サーバー', threadId='$thread'),
    'apps': codex_listing('app/list', 'アプリ（$slug で使う）', threadId='$thread'),
    'plugins': codex_plugins, 'subagents': codex_subagents, 'agents': codex_subagents, 'import': codex_import,
    'feedback': codex_feedback, 'init': codex_init, 'logout': codex_logout, 'ps': codex_ps, 'stop': codex_stop,
    'goal': codex_goal, 'resume': codex_resume, 'review': codex_review, 'btw': codex_btw, 'side': codex_btw,
    'recap': codex_recap, 'export': codex_export, 'cd': codex_cd, 'pwd': codex_pwd, 'cwd': codex_pwd,
    'warnings': codex_warnings, 'help': codex_help,
    'mention': lambda session, argument: client('insert', text=f'@{argument}'),
    'raw': lambda session, argument: client('raw'),
}
# The slash commands of Codex's terminal screen, in the order its reference lists them. The app-server reports no
# such list.
CODEX_COMMANDS = (
    'permissions', 'ide', 'config', 'keymap', 'vim', 'setup-default-sandbox', 'agents', 'subagents', 'apps',
    'plugins', 'hooks', 'clear', 'rename', 'archive', 'delete', 'compact', 'copy', 'diff', 'exit', 'experimental',
    'approve', 'memories', 'skills', 'import', 'feedback', 'init', 'logout', 'mcp', 'mention', 'model', 'presets',
    'fast', 'daybreak', 'voice', 'plan', 'goal', 'ps', 'stop', 'fork', 'app', 'side', 'btw', 'raw', 'resume', 'new',
    'quit', 'review', 'status', 'usage', 'debug-config', 'statusline', 'title', 'theme', 'pets', 'pet', 'tui',
    'export', 'recap', 'cd', 'pwd', 'cwd', 'worktree', 'daemon', 'warnings',
)


# --- one line of the owner's -------------------------------------------------------------------

def vendor_commands(vendor, info):
    """The commands the vendor reports, as it reports them: what completion lists."""
    if vendor == 'codex':
        return list(CODEX_COMMANDS)
    found = info.get('vendor_info') or {}
    reported = (found.get('now') or {}).get('slash_commands')
    if reported is None:    # `system`/`init` has not come yet; `initialize` has already answered with them
        reported = [c.get('name') for c in found.get('commands') or []]
    return reported


def words(line):
    """The name of a `/` line and what follows it."""
    parts = line[1:].split(maxsplit=1)
    return (parts[0] if parts else ''), (parts[1].strip() if len(parts) > 1 else '')


def typed(session, line):
    """What the page does with a line the owner typed that begins `/` or `!`: None when it is to be sent as it is."""
    if session.vendor != 'codex':
        return None
    if line.startswith('!'):
        command = line[1:].strip()
        return codex_shell(session, command) if command else None
    name, _ = words(line)
    return operate(session, line) if name in CODEX_COMMANDS and name in CODEX else None


def operate(session, line):
    """One of the page's own functions, which its buttons and choices ask for by name."""
    name, argument = words(line.strip())
    table = CLAUDE if session.vendor == 'claude' else CODEX
    if name not in table:
        session.message(line)
        return sent()
    try:
        return table[name](session, argument)
    except NeedsArgument as error:
        return ask(str(error), f'/{name} ')
    except Unusable as error:
        return note(str(error))
