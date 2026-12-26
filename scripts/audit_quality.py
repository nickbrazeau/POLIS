#!/usr/bin/env python3
"""Recount the December disposable-copy tests. This script does not run any fault injections."""

from collections import Counter
import csv
import json

from audit_frame import frozen
from catalog import ROOT, indexed, require
from fault_audit import HEADER, cases
from audit_terms import REPORT

SAVED = ROOT / 'docs/quality'
SEED = 'c95a2d2b54ba041968497aa98fdc841e10b163b0'
DETECTIONS = {'validation', 'test', 'browser'}


def read(name):
    with (SAVED / (name + '.csv')).open(encoding='utf-8', newline='') as f:
        rows = csv.DictReader(f)
        require(tuple(rows.fieldnames or ()) == HEADER, 'Changed experiment header')
        return indexed(list(rows), 'code')


def reconcile(d, name):
    before, after = read('initial-' + name), read(name)
    require(before.keys() == after.keys(), 'Experiments lost in rerun')
    seeds = SEED if name == 'primary' else SEED + '-sensitivity'
    expected = {
        c.code: c for c in cases(d, seeds) if name == 'primary' or c.group == 'fresh' or c.code == 'Z0'
    }
    require(expected.keys() == after.keys(), 'Incomplete case list')
    repaired = 0
    for key, c in expected.items():
        a, b = before[key], after[key]
        require(all(a[k] == b[k] for k in HEADER[:-2]), 'Changed target or treatment')
        require(
            (b['group'], b['category'], b['target']) == (c.group, c.category, c.file), 'Changed design'
        )
        if c.group == 'code':
            require(b['key'] == key and b['change'] == 'single code change', 'Unexpected code case')
        else:
            require(
                b['key'] == c.selector
                and b['change'] == json.dumps(c.change, sort_keys=True, ensure_ascii=False),
                'Target differs from the recorded draw',
            )
        if a != b:
            require(
                a['result'] == 'test error'
                and a['evidence'] == 'test_fixture_guard_and_reproducible_seed'
                and b['result'] == 'test'
                and c.category == 'overlap',
                'Unexplained repeat difference',
            )
            repaired += 1
        require(
            (c.group == 'control' and b['result'] == 'accepted')
            or (key == 'K3' and b['result'] == 'retired')
            or (c.group != 'control' and key != 'K3' and b['result'] in DETECTIONS | {'survived'}),
            'Unexpected or unresolved outcome',
        )
    require(repaired == 8, 'Review the sampling self-test failures')
    return list(after.values())


def alerts(d, rows, signals):
    """Separate retrospective prompts from actual detections in the frozen run."""
    tags = {(r['polis_id'], r['field'], r['label']) for r in signals if r['status'] == 'term and tag'}
    studies = indexed(d['studies'], 'polis_id')
    for kind, field in [('modality', 'modalities'), ('subtype', 'subtype')]:
        relevant = [
            r
            for r in rows
            if r['group'] == 'fresh' and r['result'] == 'survived' and r['category'] == kind
        ]
        matched = []
        for r in relevant:
            pid = r['key']
            removed = set(studies[pid][field]) - set(json.loads(r['change'])[field].split('|'))
            if any((pid, field, value) in tags for value in removed):
                matched.append(r['code'])
        print('Post hoc word matches for removed', kind, len(matched), 'of', len(relevant), matched)


def main():
    d = frozen()
    require(
        d['snapshot']['version'] == '2026-12-22.2',
        'Use the December 2026 amendment to verify these cases',
    )
    with REPORT.open(encoding='utf-8', newline='') as f:
        signals = list(csv.DictReader(f))
    samples = []
    for name in ('primary', 'sensitivity'):
        rows = reconcile(d, name)
        samples.append({(x['category'], x['target'], x['key']) for x in rows if x['group'] == 'fresh'})
        for group in sorted({r['group'] for r in rows}):
            subset = [r for r in rows if r['group'] == group]
            counts = Counter(r['result'] for r in subset)
            print(name, group, len(subset), dict(sorted(counts.items())))
            if group in ('fixed', 'fresh'):
                for label in sorted({r['category'] for r in subset}):
                    by_class = [r for r in subset if r['category'] == label]
                    print(
                        ' ',
                        label,
                        sum(r['result'] in DETECTIONS for r in by_class),
                        'of',
                        len(by_class),
                    )
        alerts(d, rows, signals)
    print('Target and class pairs shared by the two draws', len(set.intersection(*samples)))


if __name__ == '__main__':
    main()
