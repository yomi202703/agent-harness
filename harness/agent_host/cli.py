"""`supervisor.py agent ...`: the command that starts an agent through the host, sends it input, shows its
events and closes it (docs/specs/agent-host.md item 10).

Every subcommand is a request to the running `serve` over `control.sock`, because only `serve` writes a host's
FIFO. The command imports no vendor SDK.
"""
from __future__ import annotations

import json
from pathlib import Path
import time

# A start waits for the host and the vendor's answer to its first request.
TIMEOUT = 120


def add_parser(commands):
    agent = commands.add_parser('agent', help='start an agent through a host, send it input, show its events, close it')
    sub = agent.add_subparsers(dest='agent_op', required=True)
    start = sub.add_parser('start')
    start.add_argument('--vendor', help='needed without --harness-role; a workflow role runs on the one models.toml names')
    start.add_argument('--cwd', type=Path, default=Path.cwd())
    start.add_argument('--role', choices=('owner', 'worker'), default='worker')
    start.add_argument('--model')
    start.add_argument('--effort')
    start.add_argument('--permission-mode', default='default')
    start.add_argument('--prompt')
    # A role of the harness's, started as its start in herdr starts it (docs/specs/leave-herdr.md items 4 and 9).
    start.add_argument('--harness-role', choices=('main', 'investigate', 'writer', 'reviewer'))
    start.add_argument('--repository', type=Path, help='the repository of the role; the one --cwd is in by default')
    start.add_argument('--investigation', help='the investigate agent\'s investigation')
    start.add_argument('--lane', help='the writer\'s or reviewer\'s lane')
    start.add_argument('--round', type=int)
    send = sub.add_parser('send')
    send.add_argument('id')
    send.add_argument('text')
    send.add_argument('--steer', action='store_true', help='steer the turn that runs instead of starting one')
    send.add_argument('--composed', action='store_true', help='the text was composed by a program, not typed by the owner')
    events = sub.add_parser('events')
    events.add_argument('id')
    events.add_argument('--after', type=int, default=-1, help='only events after this offset of the record')
    events.add_argument('--follow', action='store_true')
    answer = sub.add_parser('answer')
    answer.add_argument('id')
    answer.add_argument('request_id')
    allowed = answer.add_mutually_exclusive_group(required=True)
    allowed.add_argument('--allow', action='store_true')
    allowed.add_argument('--deny', action='store_true')
    answer.add_argument('--message')
    operation = sub.add_parser('op', help='any operation the agent\'s adapter declares')
    operation.add_argument('id')
    operation.add_argument('name')
    operation.add_argument('--arguments', default='{}', help='a JSON object')
    for name in ('interrupt', 'close', 'cancel-reset'):
        sub.add_parser(name).add_argument('id')
    sub.add_parser('list')
    return agent


def show(events):
    for event in events:
        print(json.dumps(event, ensure_ascii=False), flush=True)


def run(args, directory, rpc):
    ask = lambda message: rpc(message, directory, timeout=TIMEOUT)
    op = args.agent_op
    if op == 'start':
        if args.harness_role:
            message = dict(op='agent_start', harness_role=args.harness_role, vendor=args.vendor,
                           repository=str((args.repository or args.cwd).resolve()), cwd=str(args.cwd.resolve()),
                           model=args.model, effort=args.effort, investigation=args.investigation, lane=args.lane,
                           round=args.round, prompt=args.prompt)
        else:
            if not args.vendor:
                raise SystemExit('agent start: --vendor is needed without --harness-role')
            message = dict(op='agent_start', vendor=args.vendor, cwd=str(args.cwd.resolve()), role=args.role,
                           model=args.model, effort=args.effort, permission_mode=args.permission_mode,
                           prompt=args.prompt)
        print(ask(message)['id'])
    elif op == 'send':
        ask(dict(op='agent_op', id=args.id, name='steer' if args.steer else 'send_input',
                 arguments=dict(text=args.text, composed=args.composed)))
    elif op == 'events':
        after = args.after
        while True:
            result = ask(dict(op='agent_events', id=args.id, after=after))
            show(result['events'])
            if result['events']:
                after = result['events'][-1]['at']
            if not args.follow:
                for item in result['raised']:
                    print(json.dumps(dict(kind='raised', **item)), flush=True)
                break
            time.sleep(0.5)
    elif op == 'answer':
        ask(dict(op='agent_op', id=args.id, name='answer',
                 arguments=dict(request_id=_number(args.request_id), allow=args.allow, message=args.message)))
    elif op == 'op':
        print(json.dumps(ask(dict(op='agent_op', id=args.id, name=args.name, arguments=json.loads(args.arguments)))))
    elif op == 'interrupt':
        ask(dict(op='agent_op', id=args.id, name='interrupt', arguments={}))
    elif op == 'close':
        ask(dict(op='agent_close', id=args.id))
    elif op == 'cancel-reset':
        ask(dict(op='agent_cancel_reset', id=args.id))
    elif op == 'list':
        for item in ask(dict(op='agent_list'))['agents']:
            print(json.dumps(item))
    return 0


def _number(text):
    """A Codex request id is a number and a Claude Code one a string; the record says which."""
    try:
        return int(text)
    except ValueError:
        return text
