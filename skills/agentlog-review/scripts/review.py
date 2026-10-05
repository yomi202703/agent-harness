#!/usr/bin/env python3
"""Review Claude session logs using only local, deterministic detection."""
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import date
import argparse
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import quote

from detectors import CATEGORIES, Policy, detect_session
from parser import ClaudeParser


def atomically(path, text):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(text, encoding='utf-8')
    os.replace(temp, path)


def safe_output(root, out):
    if out == root or root in out.parents:
        raise ValueError('output directory is inside the input root')
    if any((p / '.git').exists() for p in (out, *out.parents)):
        raise ValueError('output directory is inside a Git repository')


def escaped(value):
    return str(value).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('|', '&#124;').replace('\n', ' ').replace('`', '&#96;').replace('[', '&#91;').replace(']', '&#93;')


def pointer(loc, root):
    uri = (root / loc['file']).as_uri()
    return f"[{escaped(loc['file'])}:{loc['line']}]({quote(uri, safe='/:')}#L{loc['line']})"


def describe(r, root):
    d = r['details']
    if r['category'] == 'reread':
        text = f"{d['path']} ranges {d['previous_range']} → {d['range']}; overlap {d['overlap_lines'] or 'unbounded'} lines"
    elif r['category'] == 'oversized_output':
        text = f"{d['tool']}: {d['bytes']:,} bytes; {d['session_output_share']:.1%} of session tool output"
    elif r['category'] == 'unused_config':
        text = f"{d['kind']} {d['name']}: offered; no explicit invocation"
    elif r['category'] == 'retry_loop':
        text = f"{d['tool']}: similarity {d['similarity']:.2f}, {d['call_distance']} subsequent calls"
    else:
        text = f"{d['tool']}: identical call occurrence {d['count']}"
    related = ', '.join(pointer(x, root) for x in r['related'])
    return f"- **{r['category']}** {escaped(text)} — {pointer(r['locator'], root)}" + (f"; earlier: {related}" if related else '')


def render(rows, metrics, root, limit):
    counts = Counter(r['category'] for r in rows)
    lines = ['# Agent log review', '', 'Detection candidates, not measured wasted tokens or improvement proposals.', '',
             f"Parsed {metrics['main_files']} main files and {metrics['subagent_files']} nested files; "
             f"{metrics['parse_errors']} parse errors; {metrics['wall_seconds']:.2f} seconds.", '',
             '| Category | Findings |', '| --- | ---: |']
    lines.extend(f'| {c} | {counts[c]} |' for c in CATEGORIES)
    lines += ['', 'Policy defaults/overrides: `' + json.dumps(metrics['policy'], sort_keys=True) + '`.', '',
              '## Top sessions', '', '| Session | Findings |', '| --- | ---: |']
    sessions = Counter(r['session_id'] for r in rows)
    lines.extend(f'| {escaped(sid)} | {n} |' for sid, n in sessions.most_common(limit))
    files = Counter(r['details']['path'] for r in rows if r['category'] == 'reread')
    lines += ['', '## Top files reread', '', '| File | Rereads |', '| --- | ---: |']
    lines.extend(f'| {escaped(p)} | {n} |' for p, n in files.most_common(limit))
    lines += ['', '## Biggest outputs', '']
    biggest = sorted((r for r in rows if r['category'] == 'oversized_output'), key=lambda r: -r['details']['bytes'])
    lines.extend(describe(r, root) for r in biggest[:limit])
    config = Counter((r['details']['kind'], r['details']['name']) for r in rows if r['category'] == 'unused_config')
    lines += ['', '## Unused offered skills / MCP servers', '', '| Kind | Name | Sessions |', '| --- | --- | ---: |']
    lines.extend(f'| {k} | {escaped(n)} | {v} |' for (k, n), v in config.most_common(limit))
    lines += ['', 'Only explicit offers and invocations count. Missing inventories are cannot-see; observed inventories are partial. Unused-config findings are detection counts, not benchmark coverage. With no pooled sessions to compare with, coverage is unmeasurable; evaluate.py reports this explicitly in evaluation.json and evaluation.md.', '',
              '## Known blind spots', '',
              'Cannot establish semantic equivalence across tools, output consumption/usefulness, shortest verified paths, '
              'or marginal waste. Requested Read ranges may exceed returned content. Shell/external edits and unlogged '
              'branch residency are unknown. Sidechains and child files are separate contexts; their mutations do not invalidate parent reads, so legitimate parent reloads can be reread false positives. No Codex adapter.', '',
              f'Rankings and session examples show at most {limit} rows each. All findings are in findings.jsonl; '
              'diagnostics, thresholds and visibility are in metrics.json. Counts include all detected candidates.', '',
              '## Per-session findings']
    by_session = defaultdict(list)
    for r in rows:
        by_session[r['session_id']].append(r)
    for sid, details in sorted(metrics['sessions'].items()):
        found = by_session[sid]
        lines += ['', f'### {escaped(sid)}', '',
                  'Counts: ' + ', '.join(f'{c}={Counter(r["category"] for r in found)[c]}' for c in CATEGORIES) + '.',
                  'Visibility: ' + '; '.join(f'{k}: {v}' for k, v in details['visibility'].items()) + '.', '']
        lines.extend(describe(r, root) for r in found[:limit])
        if len(found) > limit:
            lines.append(f'- {len(found) - limit} additional findings in findings.jsonl.')
        if not found:
            lines.append('No candidates found by the observable detectors.')
    return '\n'.join(lines) + '\n'


def run(root, out, policy, since=None, project=None, report_limit=20, parser=None):
    start = time.monotonic()
    root, out = Path(root).expanduser().resolve(), Path(out).expanduser().resolve()
    if not root.is_dir():
        raise ValueError('input root is not a directory')
    safe_output(root, out)
    grouped = defaultdict(list)
    adapter = parser or ClaudeParser()
    for path in sorted(root.rglob('*.jsonl')):
        parts = path.relative_to(root).parts
        sid = parts[parts.index('subagents') - 1] if 'subagents' in parts else path.stem
        proj = parts[0] if len(parts) > 1 else ''
        grouped[(proj, sid)].append(path)
    rows = []
    metrics = {'schema_version': 1, 'root': str(root), 'policy': asdict(policy), 'sessions': {},
               'main_files': 0, 'subagent_files': 0, 'parse_errors': 0, 'diagnostics': [],
               'unsupported_metadata': {}, 'usage': {}, 'sidechain_records': 0,
               'filters': {'since': since, 'project': project}, 'report_limit': report_limit}
    metadata, usage = Counter(), Counter()
    for (proj, sid), paths in sorted(grouped.items()):
        transcripts = [adapter.parse(path, root) for path in paths]
        if project and project != proj and not any(project in t.cwd_names for t in transcripts):
            continue
        if since and not any(any(x[:10] >= since for x in t.timestamps) for t in transcripts):
            continue
        found, stats = detect_session(transcripts, policy)
        rows.extend(found)
        metrics['sessions'][sid] = {**stats, 'project': proj, 'files': [t.path for t in transcripts]}
        for t in transcripts:
            metrics['subagent_files' if t.child else 'main_files'] += 1
            metrics['parse_errors'] += len(t.errors)
            metrics['diagnostics'].extend(t.errors)
            metrics['sidechain_records'] += t.sidechain_records
            metadata.update(t.metadata)
            usage.update(t.usage)
    metrics['unsupported_metadata'] = dict(metadata)
    metrics['usage'] = dict(usage)
    metrics['findings'] = {c: Counter(r['category'] for r in rows)[c] for c in CATEGORIES}
    metrics['session_count'] = len(metrics['sessions'])
    metrics['wall_seconds'] = time.monotonic() - start
    out.mkdir(parents=True, exist_ok=True)
    atomically(out / 'findings.jsonl', ''.join(json.dumps(r, ensure_ascii=False, sort_keys=True) + '\n' for r in rows))
    atomically(out / 'metrics.json', json.dumps(metrics, ensure_ascii=False, sort_keys=True, indent=2) + '\n')
    atomically(out / 'report.md', render(rows, metrics, root, report_limit))
    return metrics


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', default='~/.claude/projects')
    p.add_argument('--out', default='~/.local/state/agentlog-review')
    p.add_argument('--since', type=lambda s: date.fromisoformat(s).isoformat())
    p.add_argument('--project', help='exact project directory or logged cwd basename')
    for name, default in asdict(Policy()).items():
        p.add_argument('--' + name.replace('_', '-'), type=float if isinstance(default, float) else int, default=default)
    p.add_argument('--report-limit', type=int, default=20)
    args = p.parse_args(argv)
    policy = Policy(**{k: getattr(args, k) for k in asdict(Policy())})
    if (min(policy.reread_min_overlap, policy.repeat_min_count, policy.retry_window, policy.output_bytes, args.report_limit) < 1
            or policy.repeat_min_count < 2 or not 0 <= policy.retry_similarity <= 1):
        print('ERROR: invalid policy threshold\nNEXT: use positive thresholds, repeat count >=2 and similarity in [0,1]', file=sys.stderr)
        return 2
    try:
        metrics = run(args.root, args.out, policy, args.since, args.project, args.report_limit)
    except (OSError, ValueError) as exc:
        print(f'ERROR: {exc}\nNEXT: check --root and choose a writable --out outside the input root and Git repositories', file=sys.stderr)
        return 2
    print(json.dumps({k: metrics[k] for k in ('main_files', 'subagent_files', 'parse_errors', 'findings', 'wall_seconds')}))
    print('WROTE: ' + str(Path(args.out).expanduser() / 'report.md'))
    if metrics['parse_errors']:
        print('ERROR: some input records could not be parsed\nNEXT: inspect metrics.json diagnostics; report coverage is incomplete', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
