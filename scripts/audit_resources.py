#!/usr/bin/env python3
"""Verify public article identifiers and release-level units. Save no file or individual listings."""

import argparse
import csv
from datetime import date
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from catalog import DATA, read_table, indexed, require
from recheck_searches import NCBI, EBI, request
from screening import as_csv

CONVERTER = 'https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/'
PORTAL = EBI + 'ena/portal/api/filereport'
STUDIES = EBI + 'biostudies/api/v1/studies/'
FIELDS = (
    'accession',
    'records',
    'unit',
    'project',
    'platform',
    'public_date',
    'source',
    'locator',
    'checked_on',
)
FILE = DATA / 'review/resource_totals.csv'


def article_aliases(sources, fetch=request):
    lookup = {
        urlsplit(r['url']).path.strip('/').split('/')[-1]: r['source_id']
        for r in sources
        if urlsplit(r['url']).hostname == 'pmc.ncbi.nlm.nih.gov'
    }
    records = fetch(CONVERTER, {'ids': ','.join(sorted(lookup)), 'format': 'json'})['records']
    require(
        len(records) == len(lookup) and {r['pmcid'] for r in records} == set(lookup),
        'Incomplete article identifier batch',
    )
    return {
        lookup[r['pmcid']]: (r['pmcid'], str(r.get('pmid') or ''), str(r.get('doi') or '').lower())
        for r in records
    }


def attribute_values(obj, name):
    if isinstance(obj, dict):
        if obj.get('name') == name and 'value' in obj:
            yield obj['value']
        for value in obj.values():
            yield from attribute_values(value, name)
    if isinstance(obj, list):
        for value in obj:
            yield from attribute_values(value, name)


def geos(keys, fetch=request):
    term = '(' + ' OR '.join(k + '[ACCN]' for k in sorted(keys)) + ') AND GSE[ETYP]'
    ids = fetch(NCBI + 'esearch.fcgi', dict(db='gds', term=term, retmode='json', retmax=len(keys)))[
        'esearchresult'
    ]
    require(
        len(set(ids['idlist'])) == len(keys) == int(ids['count']) == len(ids['idlist']),
        'Missing or repeated GEO result',
    )
    output = fetch(NCBI + 'esummary.fcgi', dict(db='gds', retmode='json', id=','.join(ids['idlist'])))[
        'result'
    ]
    require(
        set(output['uids']) == set(ids['idlist']) and len(output['uids']) == len(keys),
        'GEO summary drift',
    )
    records = indexed([output[k] for k in ids['idlist']], 'accession')
    require(set(records) == set(keys), 'Unexpected GEO series')
    for key, row in records.items():
        yield dict(
            accession=key,
            records=int(row['n_samples']),
            unit='GEO samples',
            project=row['bioproject'],
            platform='GPL' + row['gpl'],
            public_date=row['pdat'].replace('/', '-'),
            source=NCBI + 'esummary.fcgi?db=gds&retmode=json&id=' + row['uid'],
            locator='GDS series summary, accession, n_samples, bioproject, gpl, pdat',
        )


def archive(r, fetch=request):
    key = r['accession']
    if r['repository'] == 'ArrayExpress':
        url = STUDIES + key
        data = fetch(url, {})
        require(data['accno'] == key, 'Unexpected BioStudies record')
        counts = list(attribute_values(data, 'Sample count'))
        require(
            len(counts) == 1 and str(counts[0]).isdecimal(),
            'Missing or ambiguous BioStudies sample count',
        )
        return dict(
            accession=key,
            records=int(counts[0]),
            unit='repository samples',
            source=url,
            locator='BioStudies study metadata, Sample count',
        )
    params = dict(accession=key, result='read_experiment', fields='experiment_accession', format='json')
    data = fetch(PORTAL, params)
    keys = [x['experiment_accession'] for x in data]
    require(
        len(set(keys)) == len(keys) > 0 and all(re.fullmatch('[DES]RX[0-9]+', x) for x in keys),
        'Empty, repeated or malformed ENA experiment identifiers',
    )
    return dict(
        accession=key,
        records=len(keys),
        unit='ENA experiments',
        source=PORTAL
        + '?accession='
        + key
        + '&result=read_experiment&fields=experiment_accession&format=json',
        locator='ENA file report, distinct experiment accessions',
    )


def eligible(releases):
    return {
        r['accession']: r
        for r in releases
        if r['repository'] in ('ArrayExpress', 'GEO')
        or (r['repository'] == 'BioProject' and r['unit'] == 'ENA experiments')
    }


def live(releases):
    records = eligible(releases)
    series = [k for k, r in records.items() if r['repository'] == 'GEO']
    rows = list(geos(series))
    rows.extend(archive(r) for k, r in records.items() if k not in series)
    return sorted(rows, key=lambda x: x['accession'])


def validate_totals(d):
    resources = eligible(d['releases'])
    snapshot = indexed(d['resource_totals'], 'accession')
    series = indexed(d['geo'], 'accession')
    end = date.fromisoformat(d['snapshot']['reviewed_utc'])
    require(set(snapshot) == set(resources), 'Repository metadata audit missing or unexpected resource')
    for key, e in snapshot.items():
        row = resources[key]
        require(
            e['checked_on']
            and date.fromisoformat(e['checked_on']) <= end
            and e['locator']
            and e['source']
            and e['source'].startswith((NCBI, STUDIES, PORTAL)),
            f'{key} missing dated metadata',
        )
        require(
            (row['records'], row['unit']) == (e['records'], e['unit']),
            f'{key} archive count or unit drift',
        )
        if row['repository'] == 'GEO':
            require(
                key in series
                and (e['project'], e['platform'], e['public_date'])
                == tuple(series[key][k] for k in ('bioproject', 'platform', 'public_date')),
                f'{key} GEO project, platform or publication date drift',
            )
        else:
            require(key in e['source'], f'{key} unexpected metadata URL')


def differences(saved, fresh):
    a = indexed(saved, 'accession')
    b = indexed(fresh, 'accession')
    for key in sorted(a.keys() | b.keys()):
        for name in FIELDS[1:-1]:
            x, y = a.get(key, {}).get(name), b.get(key, {}).get(name)
            if x != y:
                yield (key, name, x, y)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='Fresh CSV with public aggregate results')
    args = parser.parse_args()
    try:
        require(not args.output.exists(), 'Choose a new output file')
        observations = live(read_table(DATA / 'releases.csv'))
        today = date.today().isoformat()
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open('x', encoding='utf-8', newline='') as f:
            f.write(as_csv(FIELDS, [dict(r, checked_on=today) for r in observations]))
        fresh = article_aliases(read_table(DATA / 'sources.csv'))
        saved = {
            r['source_id']: (r['pmcid'], r['pmid'] or '', (r['doi'] or '').lower())
            for r in read_table(DATA / 'review/report_aliases.csv')
        }
        changes = [
            (key, 'article identifiers', saved.get(key), fresh.get(key))
            for key in sorted(fresh.keys() | saved.keys())
            if saved.get(key) != fresh.get(key)
        ]
        prior = read_table(FILE) if FILE.exists() else []
        changes.extend(differences(prior, observations))
        writer = csv.writer(sys.stdout, lineterminator='\n')
        writer.writerow(['key', 'field', 'saved', 'current'])
        writer.writerows(changes)
        print(
            f'{len(observations)} repository totals, {len(fresh)} full-text links, {len(changes)} changes.',
            file=sys.stderr,
        )
        return int(bool(changes))
    except (ValueError, KeyError, TypeError, OSError) as e:
        print('Incomplete metadata audit.', str(e)[:140], file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
