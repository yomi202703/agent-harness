#!/usr/bin/env python3
"""Audit review locators and compare real-session coverage to a benchmark union."""
from collections import Counter, defaultdict
import argparse
import json
from pathlib import Path

from detectors import CATEGORIES
from review import atomically, safe_output


def attributed(row, sessions):
    ids = {row['session_id']} if row.get('session_id') else set()
    for field in ('sessions', 'session_ids', 'example_session_ids'):
        ids.update(x for x in row.get('locator', {}).get(field, []) if isinstance(x, str))
    return ids & sessions


def audit(root, rows, sessions):
    wanted = defaultdict(list)
    errors = []
    for i, row in enumerate(rows):
        if row['session_id'] not in sessions:
            errors.append({'finding': i, 'reason': 'session absent'})
        for loc in [row['locator'], *row.get('related', [])]:
            path = (root / loc['file']).resolve()
            if root not in path.parents or not path.is_file():
                errors.append({'finding': i, 'locator': loc, 'reason': 'file absent/outside root'})
            else:
                wanted[loc['file']].append((i, loc))
    checked = 0
    for file, pointers in wanted.items():
        lines = defaultdict(list)
        for i, loc in pointers:
            lines[loc['line']].append((i, loc))
        with (root / file).open() as stream:
            for number, raw in enumerate(stream, 1):
                if number not in lines:
                    continue
                try:
                    record = json.loads(raw)
                except ValueError:
                    record = {}
                blocks = record.get('message', {}).get('content', [])
                ids = {b.get('id') or b.get('tool_use_id') for b in blocks if isinstance(b, dict)} if isinstance(blocks, list) else set()
                for i, loc in lines.pop(number):
                    checked += 1
                    if loc.get('uuid') and loc['uuid'] != record.get('uuid'):
                        errors.append({'finding': i, 'locator': loc, 'reason': 'uuid mismatch'})
                    if loc.get('tool_use_id') and loc['tool_use_id'] not in ids:
                        errors.append({'finding': i, 'locator': loc, 'reason': 'tool ID mismatch'})
                    # Parent session is derived from the file location, not record sessionId.
                    parts = Path(file).parts
                    parent = parts[parts.index('subagents') - 1] if 'subagents' in parts else Path(file).stem
                    if parent != rows[i]['session_id']:
                        errors.append({'finding': i, 'locator': loc, 'reason': 'parent session mismatch'})
        for missing in lines.values():
            for i, loc in missing:
                errors.append({'finding': i, 'locator': loc, 'reason': 'line absent'})
    return checked, errors


def evaluate(root, review, pooled):
    root, review = Path(root).expanduser().resolve(), Path(review).expanduser().resolve()
    safe_output(root, review)
    metrics = json.loads((review / 'metrics.json').read_text())
    with (review / 'findings.jsonl').open() as stream:
        rows = [json.loads(l) for l in stream]
    sessions = set(metrics['sessions'])
    checked, errors = audit(root, rows, sessions)
    actual, union, nulls = defaultdict(set), defaultdict(set), Counter()
    with Path(pooled).expanduser().open() as stream:
        pool = [json.loads(l) for l in stream]
    for row in rows:
        actual[row['category']].add(row['session_id'])
    for row in pool:
        if row['category'] in CATEGORIES:
            ids = attributed(row, sessions)
            union[row['category']].update(ids)
            if not ids:
                nulls[row['category']] += 1
    coverage = {}
    for c in CATEGORIES:
        missed = union[c] - actual[c]
        native = Counter()
        for row in pool:
            if row['category'] == c:
                n = len(attributed(row, sessions) & missed)
                if n:
                    native[row['tool'] + ':' + row['native_type']] += n
        coverage[c] = {'matched_sessions': len(actual[c] & union[c]), 'pooled_sessions': len(union[c]),
                       'session_share': len(actual[c] & union[c]) / len(union[c]) if union[c] else None,
                       'coverage_status': 'measurable' if union[c] else 'unmeasurable',
                       'coverage_reason': None if union[c] else 'no pooled sessions to compare with',
                       'detected_sessions': len(actual[c]), 'missed_sessions': sorted(missed),
                       'missed_native_attributions': dict(native), 'unattributed_pool_rows': nulls[c]}
    result = {'method': 'distinct real parent sessions; explicit aggregate session references included; union is not gold truth',
              'locator_pointers_checked': checked, 'breakage': len(errors), 'broken_locators': errors,
              'coverage': coverage}
    atomically(review / 'evaluation.json', json.dumps(result, sort_keys=True, indent=2) + '\n')
    lines = ['# Benchmark session coverage', '', result['method'] + '.', '',
             '| Category | Session coverage | Detected sessions |', '| --- | --- | ---: |']
    for c, d in coverage.items():
        share = (f"{d['matched_sessions']}/{d['pooled_sessions']}" if d['pooled_sessions']
                 else 'unmeasurable: no pooled sessions to compare with')
        lines.append(f"| {c} | {share} | {d['detected_sessions']} |")
    lines += ['', f'Locator breakage: {len(errors)}; pointers checked: {checked}.', '']
    atomically(review / 'evaluation.md', '\n'.join(lines))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', required=True)
    p.add_argument('--review', required=True)
    p.add_argument('--pooled', required=True)
    args = p.parse_args()
    try:
        r = evaluate(args.root, args.review, args.pooled)
    except (OSError, ValueError, KeyError) as exc:
        print(f'ERROR: {exc}\nNEXT: provide a complete review output and its matching frozen root/pooled findings')
        return 2
    print(json.dumps({'breakage': r['breakage'], 'locator_pointers_checked': r['locator_pointers_checked'],
                      'coverage': {c: {k: v for k, v in d.items() if k not in ('missed_sessions', 'missed_native_attributions')}
                                   for c, d in r['coverage'].items()}}))
    return 1 if r['breakage'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
