#!/usr/bin/env python3
"""Review Claude session logs using only local, deterministic detection."""
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import date
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import sqlite3
import time
from urllib.parse import quote

from detectors import CATEGORIES, Policy, detect_session
from parser import ClaudeParser
from database import Database
from wait_poll import WaitClassifier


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
        text = f"{d['path']} {d.get('range_basis', 'lines')} ranges {d['previous_range']} → {d['range']}; overlap {d.get('overlap_pages') if d.get('range_basis') == 'pages' else d['overlap_lines']}"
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


REPORT_MAX_BYTES = 512 * 1024


def render(db, metrics, root, limit):
    """Five fixed top-three lists, ranked independently by their natural metrics."""
    def selected(sql, params=()):
        return db.execute(sql, params).fetchall()

    counts = dict(selected('SELECT category,count(*) FROM findings GROUP BY category'))
    lines = ['# Agent log review', '', 'Detection candidates, not measured wasted tokens or improvement proposals.', '',
             f"Parsed {metrics['main_files']} main files and {metrics['subagent_files']} nested files; "
             f"{metrics['parse_errors']} parse errors; {metrics['wall_seconds']:.2f} seconds."]
    classifier = metrics['wait_poll_classifier']
    lines += [f"wait_poll classifier: {escaped(classifier['path'])}; sha256={classifier['sha256'] or 'unavailable'}; "
              f"{classifier['status']}; classifier_errors={metrics['classifier_errors']}" + (f" ({escaped(classifier['reason'])})" if 'reason' in classifier else ''), '',
              '| Category | Findings | Sessions |', '| --- | ---: | ---: |']
    for c in CATEGORIES:
        sessions = selected('SELECT count(*) FROM (SELECT DISTINCT project,session FROM findings WHERE category=?)', (c,))[0][0]
        lines.append(f'| {c} | {counts.get(c, 0)} | {sessions} |')
    lines += ['', 'Policy defaults/overrides: `' + json.dumps(metrics['policy'], sort_keys=True) + '`.', '',
              'Top 3 per category by its own metric. Complete evidence: [findings.jsonl](findings.jsonl), '
              '[agentlog.db](agentlog.db); diagnostics in metrics.json.', '']
    for category in ('wait_poll', 'retry_loop', 'repeat_call', 'reread', 'oversized_output'):
        lines += [f'## Top {category} candidates', '']
        if category in ('repeat_call', 'retry_loop'):
            order = 'finding_count' if category == 'retry_loop' else 'occurrence_count'
            rows = selected(f"""SELECT project,session,context,tool_name,input_json,occurrence_count,finding_count,first_locator_json,last_locator_json
                                FROM grouped_calls WHERE category=? ORDER BY {order} DESC,project,session,context,tool_name,input_json LIMIT 3""", (category,))
            for proj, sid, context, tool, args, count, n, first, last in rows:
                metric = f'{n} retries after errors' if category == 'retry_loop' else f'{count} occurrences ({n} candidate findings)'
                signature = hashlib.sha256((tool + chr(0) + args).encode()).hexdigest()[:12]
                lines.append(f'- **{category}** {escaped(tool)} signature {signature}: {metric}; '
                             f'session {escaped(proj)} / {escaped(sid)}; context {escaped(context)}; '
                             f'first {pointer(json.loads(first), root)}; last {pointer(json.loads(last), root)}')
        elif category == 'reread':
            rows = selected("""SELECT project,session,context,json_extract(details_json,'$.path') path,count(*) n,
                               min(id),max(id) FROM findings WHERE category='reread'
                               GROUP BY project,session,context,path ORDER BY n DESC,project,session,context,path LIMIT 3""")
            for proj, sid, context, path, n, first, last in rows:
                locs = [json.loads(selected('SELECT locator_json FROM findings WHERE id=?', (i,))[0][0]) for i in (first, last)]
                lines.append(f'- **reread** {escaped(path)}: {n} rereads; session {escaped(proj)} / {escaped(sid)}; '
                             f'context {escaped(context)}; first {pointer(locs[0], root)}; last {pointer(locs[1], root)}')
        elif category == 'wait_poll':
            rows = selected("""SELECT row_json FROM findings WHERE category='wait_poll'
                               ORDER BY json_extract(details_json,'$.foreground_idle_seconds') DESC,
                               json_extract(details_json,'$.cycles') DESC,id LIMIT 3""")
            for (raw,) in rows:
                row = json.loads(raw)
                d = row['details']
                span = 'unknown' if d['wall_span_seconds'] is None else f"{d['wall_span_seconds']:g} seconds"
                lines.append(f"- **wait_poll** {d['foreground_idle_seconds']:g} foreground idle seconds; "
                             f"{d['background_timer_seconds']:g} background timer seconds; {d['cycles']} cycles; "
                             f"wall span {span}; rules {escaped(', '.join(d['rules']))}; "
                             f"first {pointer(d['first_locator'], root)}; last {pointer(d['last_locator'], root)}")
        else:
            lines.extend(describe(json.loads(raw), root) for (raw,) in selected("""SELECT row_json FROM findings WHERE category='oversized_output'
                         ORDER BY json_extract(details_json,'$.bytes') DESC,id LIMIT 3"""))
        lines.append('')
    lines += ['## Fleet offered versus used skills / MCP servers', '',
              '| Kind | Name | Offered sessions | Used sessions | Offered but unused sessions | Never used |', '| --- | --- | ---: | ---: | ---: | --- |']
    lines.extend(f'| {k} | {escaped(n)} | {o} | {u} | {unused} | {"yes" if never else "no"} |'
                 for k, n, o, u, unused, never in selected('SELECT * FROM fleet_configuration ORDER BY offered_unused_sessions DESC,offered_sessions DESC,kind,name LIMIT ?', (limit,)))
    lines += ['', f'Fleet table capped at {limit} rows by offered-but-unused sessions; query fleet_configuration in agentlog.db for all rows.', '',
              'Only explicit offers and invocations count. Missing inventories are cannot-see; observed inventories are partial. '
              'Used sessions include uses without a recorded offer. Never used means offered somewhere and invoked nowhere in this selected fleet. '
              'With no pooled sessions to compare with, coverage is unmeasurable; evaluate.py reports this explicitly.', '',
              '## Known blind spots', '',
              'Cannot establish semantic equivalence across tools, output consumption/usefulness, shortest verified paths, or marginal waste. '
              'Read coverage uses returned line numbers when available; fallback requested bounds may exceed returned content. PDF reads without pages do not match later page requests. '
              'Child and sidechain mutations do not invalidate parent reads, so legitimate reloads can be reread false positives. '
              'Wait durations are literal sums, not elapsed idle time or loop iterations. No Codex adapter.']
    # Safety ceiling for pathological names and locators; normal summaries are small.
    notice = '\nSummary byte ceiling reached; query agentlog.db / findings.jsonl for remaining rows.\n'
    budget = REPORT_MAX_BYTES - len(notice.encode('utf-8'))
    kept, size = [], 0
    for line in lines:
        encoded = (line + '\n').encode('utf-8')
        if size + len(encoded) > budget:
            report = ''.join(kept) + notice
            break
        kept.append(line + '\n')
        size += len(encoded)
    else:
        report = ''.join(kept)
    assert len(report.encode('utf-8')) <= REPORT_MAX_BYTES
    return report


def run(root, out, policy, since=None, project=None, report_limit=10, parser=None, wait_classifier_path=None):
    start = time.monotonic()
    root, out = Path(root).expanduser().resolve(), Path(out).expanduser().resolve()
    if not root.is_dir():
        raise ValueError('input root is not a directory')
    safe_output(root, out)
    out.mkdir(parents=True, exist_ok=True)
    store = None
    try:
        store = Database(out / 'agentlog.db.tmp')
        grouped = defaultdict(list)
        adapter = parser or ClaudeParser()
        for path in sorted(root.rglob('*.jsonl')):
            parts = path.relative_to(root).parts
            sid = parts[parts.index('subagents') - 1] if 'subagents' in parts else path.stem
            proj = parts[0] if len(parts) > 1 else ''
            grouped[(proj, sid)].append(path)
        classifier = WaitClassifier(wait_classifier_path)
        rows = []
        metrics = {'schema_version': 1, 'root': str(root), 'policy': asdict(policy), 'sessions': {},
                   'main_files': 0, 'subagent_files': 0, 'parse_errors': 0, 'diagnostics': [],
                   'unsupported_metadata': {}, 'usage': {}, 'sidechain_records': 0,
                   'filters': {'since': since, 'project': project}, 'report_limit': report_limit, 'wait_poll_classifier': classifier.metadata}
        metadata, usage = Counter(), Counter()
        for (proj, sid), paths in sorted(grouped.items()):
            transcripts = [adapter.parse(path, root) for path in paths]
            if project and project != proj and not any(project in t.cwd_names for t in transcripts):
                continue
            if since and not any(any(x[:10] >= since for x in t.timestamps) for t in transcripts):
                continue
            found, stats = detect_session(transcripts, policy, classifier)
            store.add_session(transcripts, found, stats)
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
        metrics['classifier_errors'] = classifier.classifier_errors
        metrics['wait_poll_calls'] = sum(r['details']['cycles'] for r in rows if r['category'] == 'wait_poll')
        metrics['session_count'] = len(metrics['sessions'])
        metrics['wall_seconds'] = time.monotonic() - start
        out.mkdir(parents=True, exist_ok=True)
        atomically(out / 'findings.jsonl', ''.join(json.dumps(r, ensure_ascii=False, sort_keys=True) + '\n' for r in rows))
        report = render(store.db, metrics, root, report_limit)
        store.close()
        os.replace(out / 'agentlog.db.tmp', out / 'agentlog.db')
        atomically(out / 'report.md', report)
        metrics['wall_seconds'] = time.monotonic() - start
        metrics['database_bytes'] = (out / 'agentlog.db').stat().st_size
        metrics['report_bytes'] = len(report.encode('utf-8'))
        metrics['report_lines'] = len(report.splitlines())
        atomically(out / 'metrics.json', json.dumps(metrics, ensure_ascii=False, sort_keys=True, indent=2) + '\n')
        return metrics
    finally:
        if store is not None:
            store.close()
        (out / 'agentlog.db.tmp').unlink(missing_ok=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', default='~/.claude/projects')
    p.add_argument('--out', default='~/.local/state/agentlog-review')
    p.add_argument('--since', type=lambda s: date.fromisoformat(s).isoformat())
    p.add_argument('--project', help='exact project directory or logged cwd basename')
    for name, default in asdict(Policy()).items():
        p.add_argument('--' + name.replace('_', '-'), type=float if isinstance(default, float) else int, default=default)
    p.add_argument('--report-limit', type=int, default=10, help='fleet configuration table row limit; category lists always show at most 3')
    p.add_argument('--wait-classifier-path', help='override idle_wait_guard.py classifier path')
    args = p.parse_args(argv)
    policy = Policy(**{k: getattr(args, k) for k in asdict(Policy())})
    if (min(policy.reread_min_overlap, policy.repeat_min_count, policy.retry_window, policy.output_bytes, args.report_limit) < 1
            or policy.repeat_min_count < 2 or not 0 <= policy.retry_similarity <= 1):
        print('ERROR: invalid policy threshold\nNEXT: use positive thresholds, repeat count >=2 and similarity in [0,1]', file=sys.stderr)
        return 2
    try:
        metrics = run(args.root, args.out, policy, args.since, args.project, args.report_limit, wait_classifier_path=args.wait_classifier_path)
    except (OSError, ValueError, sqlite3.Error) as exc:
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
