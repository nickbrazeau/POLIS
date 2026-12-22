#!/usr/bin/env python3
"""Compare curated rows in two Git editions, without changing checkouts or calling the network."""

import argparse
from collections import Counter
import csv
from io import StringIO
from pathlib import Path
import re
import subprocess
import sys

from catalog import ROOT, require
from screening import as_csv

BASELINE = '7331845d3cd267d16ee17632abd58110eb8cf95c'
AMENDMENT = 'b20c3dc3d687be9adf9db8e143cdf90707a3188a'
KEYS = {
    'studies': ('polis_id',),
    'counts': ('claim_id',),
    'releases': ('accession',),
    'overlaps': ('overlap_id',),
    'requests': ('request_id',),
    'collation': ('accession',),
    'sources': ('source_id',),
    'review/trials': ('trial_id',),
    'review/repository_screen': ('database', 'identifier'),
    'review/additional': ('database', 'identifier'),
}
LEGACY = {'counts': 'C', 'overlaps': 'O', 'requests': 'Q'}
FIELDS = (
    'table',
    'key',
    'original_row',
    'amended_row',
    'status',
    'changed_fields',
    'added_fields',
    'removed_fields',
)
SAVED = ROOT / 'data/review/history/2026-12-22.2/curation.csv'


def table(text, name, legacy=False):
    reader = csv.DictReader(StringIO(text, newline=''))
    keys = KEYS[name]
    columns = reader.fieldnames
    require(columns and len(columns) == len(set(columns)), 'Missing or repeated column')
    old = legacy and name in LEGACY
    if old:
        require(keys[0] not in columns, 'Unexpected key on legacy table')
    else:
        require(set(keys) <= set(columns), 'Missing primary key')
    result = {}
    for i, row in enumerate(reader, 2):
        require(None not in row and None not in row.values(), 'Malformed table')
        key = f'{LEGACY[name]}{i - 1:03}' if old else '|'.join(row[k] for k in keys)
        require(
            key and key not in result and key.strip() == key and key[0] not in '=+-@',
            'Bad or repeated key',
        )
        result[key] = (i, row)
    return set(columns), result


def compare(name, before, after, *, legacy):
    a, first = table(before, name, legacy)
    b, second = table(after, name)
    if legacy and name in LEGACY:
        require(first.keys() <= second.keys(), f'Missing original {name} mapping')
    for key in sorted(first.keys() | second.keys()):
        i, prior = first.get(key, ('', {}))
        j, current = second.get(key, ('', {}))
        changes = []
        if not prior:
            status = 'added'
        elif not current:
            status = 'removed'
        else:
            if legacy and name in LEGACY:
                require(
                    set(prior['study_ids'].split('|')) & set(current['study_ids'].split('|')),
                    f'{name} {key} requires review of the original row assignment',
                )
            changes = sorted(k for k in a & b if prior[k] != current[k])
            status = 'changed' if changes else 'unchanged'
        yield dict(
            zip(
                FIELDS,
                (
                    name,
                    key,
                    i,
                    j,
                    status,
                    '|'.join(changes),
                    '|'.join(sorted(b - a)),
                    '|'.join(sorted(a - b)),
                ),
            )
        )


def original(sha, name):
    require(re.fullmatch('[a-f0-9]{40}', sha), 'Expected a full commit ID')
    raw = subprocess.check_output(['git', 'show', sha + ':data/' + name + '.csv'], cwd=ROOT)
    return raw.decode('utf-8')


def audit(base, head):
    for name in KEYS:
        yield from compare(name, original(base, name), original(head, name), legacy=base == BASELINE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=BASELINE)
    parser.add_argument('--head', default=AMENDMENT)
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument(
        '--check', action='store_true', help='Check the published migration using full Git history'
    )
    output.add_argument('--output', type=Path, help='Write a new comparison to a fresh path')
    args = parser.parse_args()
    try:
        rows = list(audit(args.base, args.head))
        body = as_csv(FIELDS, rows)
        if args.check:
            require(body == SAVED.read_text(encoding='utf-8'), 'Reviewed migration differs')
        else:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open('x', encoding='utf-8', newline='') as f:
                f.write(body)
        print('Base', args.base, 'amended', args.head)
        for name in KEYS:
            counts = Counter(r['status'] for r in rows if r['table'] == name)
            print(name, dict(sorted(counts.items())))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(
            'Migration check unavailable. Use a clone with both commit objects.',
            str(exc)[:155],
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
