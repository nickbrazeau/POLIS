#!/usr/bin/env python3
"""Compare the cited bibliography with public PubMed records. No abstracts or author details."""
import csv
from html import unescape
import re
import sys

from catalog import DATA, indexed, read_table, require
from recheck_searches import NCBI, request

FIELDS = ('short_title', 'journal', 'published', 'doi', 'pmcid')


def citation(paper):
    ids = {x['idtype']: x['value'] for x in paper['articleids']}
    title = unescape(re.sub(r'<[^>]*>', '', paper['title']))
    words = title.split()
    short = ' '.join(words[:21]) + ('…' if len(words) > 21 else '')
    return dict(
        pmid=paper['uid'],
        short_title=short,
        journal=paper['source'],
        published=paper['pubdate'],
        doi=ids.get('doi'),
        pmcid=ids.get('pmc'),
    )


def live(ids):
    for i in range(0, len(ids), 75):
        batch = ids[i : i + 75]
        result = request(
            NCBI + 'esummary.fcgi', {'db': 'pubmed', 'retmode': 'json', 'id': ','.join(batch)}
        )['result']
        require(set(result['uids']) == set(batch), 'Missing PubMed records')
        for key in batch:
            yield citation(result[key])


def differences(rows, fetch=live):
    old = indexed(rows, 'pmid')
    new = indexed(list(fetch(sorted(old))), 'pmid')
    require(set(old) == set(new), 'Cited PMID set changed')
    return [
        (key, field, old[key][field], new[key][field])
        for key in sorted(old)
        for field in FIELDS
        if old[key][field] != new[key][field]
    ]


def main():
    rows = read_table(DATA / 'review/bibliography.csv')
    try:
        changed = differences(rows)
    except (OSError, ValueError, KeyError, TypeError) as err:
        print(f'Citation check incomplete ({err}).', file=sys.stderr)
        return 2
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['pmid', 'field', 'saved', 'live'])
    writer.writerows(changed)
    print(f'Checked {len(rows)} papers. {len(changed)} fields changed.', file=sys.stderr)
    return int(bool(changed))


if __name__ == '__main__':
    raise SystemExit(main())
