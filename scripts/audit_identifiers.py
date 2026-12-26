#!/usr/bin/env python3
"""Collect public report aliases for queued PMIDs and flag collisions without merging reports."""

import argparse
from collections import defaultdict
import csv
from pathlib import Path
import re
import sys

from catalog import catalog, indexed, require
from recheck_searches import NCBI, request
from screening import as_csv, candidates

HEADER = ('pmid', 'doi', 'pmcid')


def articles(ids, fetch=request):
    for offset in range(0, len(ids), 75):
        batch = ids[offset : offset + 75]
        rows = fetch(NCBI + 'esummary.fcgi', dict(db='pubmed', retmode='json', id=','.join(batch)))[
            'result'
        ]
        require(
            set(rows['uids']) == set(batch) and len(rows['uids']) == len(batch), 'Incomplete PMID batch'
        )
        for k in batch:
            r = rows[k]
            require(r['uid'] == k, 'PMID mismatch')
            pairs = defaultdict(set)
            for item in r['articleids']:
                if item['idtype'] in ('doi', 'pmc'):
                    pairs[item['idtype']].add(item['value'].strip())
            yield dict(
                pmid=k,
                doi='|'.join(sorted({v.lower() for v in pairs['doi']})),
                pmcid='|'.join(sorted(pairs['pmc'])),
            )


def pmids(d):
    return sorted(key for db, key in candidates(d) if db == 'PubMed')


def validate_aliases(d, rows):
    keys = indexed(rows, 'pmid')
    require(set(keys) == set(pmids(d)), 'Incomplete queue identity map')
    aliases = defaultdict(set)
    for pmid, row in keys.items():
        require(
            set(row) == set(HEADER) and all(isinstance(x, str) for x in row.values()),
            'Bad identifier record',
        )
        for field, pattern in [('doi', r'10\.\d{4,9}/\S+'), ('pmcid', r'PMC\d+')]:
            values = row[field].split('|') if row[field] else []
            require(
                sorted(set(values)) == values and all(re.fullmatch(pattern, v) for v in values),
                f'Unexpected {field} for {pmid}',
            )
            for value in values:
                aliases[field, value].add(pmid)
    for row in d['bibliography']:
        for field in ('doi', 'pmcid'):
            value = row[field]
            if value:
                token = value.lower() if field == 'doi' else value
                require(
                    row['pmid'] in aliases[field, token],
                    f'Cited {field} does not match PMID {row["pmid"]}',
                )
    return aliases


def read(path):
    with path.open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        require(tuple(reader.fieldnames or ()) == HEADER, 'Incorrect alias ledger header')
        return list(reader)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--compare', type=Path, help='Prior map for the same edition')
    mode.add_argument('--verify', action='store_true', help='Check an existing map offline')
    args = parser.parse_args()
    try:
        d = catalog()
        if args.verify:
            rows = read(args.output)
        else:
            require(not args.output.exists(), 'Choose a new output')
            rows = list(articles(pmids(d)))
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open('x', encoding='utf-8', newline='') as f:
                f.write(as_csv(HEADER, rows))
        aliases = validate_aliases(d, rows)
        collisions = {key: sorted(v) for key, v in aliases.items() if len(v) > 1}
        print(
            f'Checked {len(rows)} PMIDs. {len(aliases)} DOI or PMCID aliases. '
            f'{len(collisions)} identifiers link to multiple PMIDs.'
        )
        for (field, token), keys in collisions.items():
            print(field, token, '|'.join(keys))
        if args.compare:
            prior = read(args.compare)
            validate_aliases(d, prior)
            old = indexed(prior, 'pmid')
            different = {k for k, r in indexed(rows, 'pmid').items() if r != old[k]}
            print(f'{len(different)} records changed.', *sorted(different))
            return int(bool(different or collisions))
        return int(bool(collisions))
    except (OSError, KeyError, ValueError, TypeError) as e:
        print('Identifier check incomplete.', str(e)[:200], file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
