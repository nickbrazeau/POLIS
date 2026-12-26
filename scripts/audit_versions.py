#!/usr/bin/env python3
"""Check public revision metadata without retrieving the upstream workbook or assay files."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

from catalog import catalog, indexed, require
from recheck_searches import request

DATASET = 'xuejun72/HR-VILAGE-3K3M'
REPOS = {
    'HCT-DATA': ('1DaySooner/HCTSystematicReview', 'dataset.xlsm'),
    'HROVER': ('XuejunSun98/HR-VILAGE-3K3M', 'README.md'),
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def revisions(d):
    sources = {key: r['url'] for key, r in indexed(d['sources'], 'source_id').items()}
    hr = d['snapshot']['hr_vilage_revision']
    root = 'https://huggingface.co/datasets/' + DATASET
    require(
        sources['HR'] == f'{root}/blob/{hr}/study_meta.csv'
        and sources['HRCIT'].rstrip('/') == f'{root}/tree/{hr}'
        and sources['HRPUB'] == f'{root}/blob/{hr}/study_citations.csv',
        'Inconsistent HR-VILAGE revision links',
    )
    result = {'HR': (hr, 'https://huggingface.co/api/datasets/' + DATASET)}
    for key, (repo, filename) in REPOS.items():
        prefix = f'https://github.com/{repo}/blob/'
        match = re.fullmatch(re.escape(prefix) + r'([a-f0-9]{40})/' + re.escape(filename), sources[key])
        require(match, f'Unexpected upstream link {key}')
        pin = match[1]
        if key == 'HCT-DATA':
            require(pin == d['snapshot']['hct_revision'], 'Historical source revision mismatch')
        result[key] = (pin, 'https://api.github.com/repos/' + repo + '/commits/HEAD')
    return result


def check(d, fetch=request):
    report = {'edition': d['snapshot']['version'], 'started_utc': now(), 'sources': {}}
    for key, (pin, url) in revisions(d).items():
        row = dict(pinned=pin, endpoint=url)
        try:
            obj = fetch(url, {})
            head = obj['sha']
            require(re.fullmatch('[a-f0-9]{40}', head), 'Expected commit identifier')
            row.update(latest=head, status='unchanged' if pin == head else 'review revision')
        except (OSError, ValueError, KeyError, TypeError) as exc:
            row.update(status='incomplete', error=type(exc).__name__)
        report['sources'][key] = row
    report['finished_utc'] = now()
    return report


def check_saved(d, report):
    pins = revisions(d)
    require(
        report['edition'] == d['snapshot']['version'] and report['sources'].keys() == pins.keys(),
        'Incorrect upstream audit frame',
    )
    start, end = (
        datetime.fromisoformat(report[t].replace('Z', '+00:00'))
        for t in ('started_utc', 'finished_utc')
    )
    require(
        start <= end and end.date().isoformat() <= d['snapshot']['reviewed_utc'],
        'Unexpected revision audit dates',
    )
    for key, (pin, url) in pins.items():
        row = report['sources'][key]
        require((row['pinned'], row['endpoint']) == (pin, url), 'Unexpected pinned source')
        if row['status'] == 'incomplete':
            require(row.get('error') and not row.get('latest'), 'Missing failed revision detail')
        else:
            require(
                re.fullmatch('[a-f0-9]{40}', row.get('latest', ''))
                and row['status'] == ('unchanged' if row['latest'] == pin else 'review revision'),
                'Incorrect revision status',
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a fresh output path')
    data = check(catalog())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as f:
        f.write(json.dumps(data, sort_keys=True, indent=2) + '\n')
    states = {r['status'] for r in data['sources'].values()}
    for key, r in data['sources'].items():
        print(key, r['status'], r.get('latest', r.get('error')))
    return 2 if 'incomplete' in states else int('review revision' in states)


if __name__ == '__main__':
    sys.exit(main())
