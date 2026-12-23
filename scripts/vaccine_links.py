#!/usr/bin/env python3
"""Trace publication identifiers for the vaccine search. No article texts or sample files."""

import argparse
from datetime import date, datetime, timezone
from pathlib import Path
import re

from catalog import DATA, indexed, read_table, require
from recheck_searches import NCBI, TRIALS, request
from screening import as_csv

HEADER = (
    'database',
    'identifier',
    'study_type',
    'allocation',
    'geo_pmids',
    'result_pmids',
    'derived_pmids',
    'checked_on',
)
GEO = 'GEO DataSets'
TRIAL = 'ClinicalTrials.gov'
PARAMS = 'NCTId,StudyType,DesignAllocation,ReferenceType,ReferencePMID'
QUERIES = {GEO: 'vg1', TRIAL: 'vc1'}
CITATIONS = {
    'geo_pmids': 'GEO citation',
    'result_pmids': 'Registry result',
    'derived_pmids': 'Registry derived reference',
}


def frame(hits, rechecks):
    targets = {
        (r['database'], r['identifier'])
        for r in hits
        if QUERIES.get(r['database']) in r['query_ids']
    }
    # Earlier vaccine triage can expose leads missed by the new strategies.
    targets.update((r['database'], r['identifier']) for r in rechecks if r['database'] in QUERIES)
    return targets


def series(keys, fetch=request):
    for start in range(0, len(keys), 40):
        batch = keys[start : start + 40]
        term = '(' + ' OR '.join(key + '[ACCN]' for key in batch) + ') AND GSE[ETYP]'
        search = fetch(
            NCBI + 'esearch.fcgi', dict(db='gds', term=term, retmode='json', retmax=len(batch))
        )['esearchresult']
        ids = search['idlist']
        require(
            len(ids) == len(set(ids)) == int(search['count']) == len(batch),
            'Incomplete vaccine GEO lookup',
        )
        result = fetch(NCBI + 'esummary.fcgi', dict(db='gds', retmode='json', id=','.join(ids)))[
            'result'
        ]
        require(sorted(result['uids']) == sorted(ids), 'Unexpected GEO response')
        records = indexed([result[k] for k in ids], 'accession')
        require(set(records) == set(batch), 'Missing or changed vaccine GEO identifier')
        for key in batch:
            yield dict(
                database=GEO, identifier=key, geo_pmids=sorted(set(records[key]['pubmedids']))
            )


def trials(keys, fetch=request):
    for start in range(0, len(keys), 40):
        batch = keys[start : start + 40]
        result = fetch(
            TRIALS,
            {'filter.ids': ','.join(batch), 'fields': PARAMS, 'pageSize': 50, 'countTotal': 'true'},
        )
        require(
            result['totalCount'] == len(result['studies']) == len(batch)
            and not result.get('nextPageToken'),
            'Incomplete registry reference lookup',
        )
        found = set()
        for record in result['studies']:
            pr = record['protocolSection']
            key = pr['identificationModule']['nctId']
            found.add(key)
            dm = pr['designModule']
            refs = pr.get('referencesModule', {}).get('references', [])
            row = dict(
                database=TRIAL,
                identifier=key,
                study_type=dm['studyType'],
                allocation=dm.get('designInfo', {}).get('allocation'),
            )
            for kind in ('RESULT', 'DERIVED'):
                row[kind.lower() + '_pmids'] = sorted(
                    {r['pmid'] for r in refs if r.get('pmid') and r['type'] == kind}
                )
            yield row
        require(found == set(batch), 'Unexpected registry reference identifier')


def validate(targets, rows, end):
    found = set()
    for r in rows:
        db, key = r['database'], r['identifier']
        require((db, key) in targets and (db, key) not in found, 'Unexpected vaccine reference row')
        found.add((db, key))
        require(
            r['checked_on'] and date.fromisoformat(r['checked_on']) <= end,
            'Undated or future vaccine references',
        )
        if db == TRIAL:
            require(
                re.fullmatch(r'NCT[0-9]{8}', key)
                and not r.get('geo_pmids')
                and r.get('study_type') in {'INTERVENTIONAL', 'OBSERVATIONAL'}
                and r.get('allocation') in {None, 'RANDOMIZED', 'NON_RANDOMIZED', 'NA'},
                'Invalid trial design or citation kind',
            )
        else:
            require(
                db == GEO
                and re.fullmatch(r'GSE[0-9]+', key)
                and not any(
                    r.get(k) for k in ('result_pmids', 'derived_pmids', 'study_type', 'allocation')
                ),
                'Invalid GEO citation kind',
            )
        for field in CITATIONS:
            items = r.get(field, [])
            require(
                items == sorted(set(items)) and all(re.fullmatch('[1-9][0-9]*', k) for k in items),
                f'{key} invalid linked publication',
            )
    require(found == targets, 'Missing vaccine reference row')


def capture(hits, rechecks, fetch=request):
    targets = frame(hits, rechecks)
    stamp = datetime.now(timezone.utc).date()
    rows = []
    for db, collect in ((GEO, series), (TRIAL, trials)):
        keys = sorted(key for source, key in targets if source == db)
        for row in collect(keys, fetch):
            rows.append(dict(row, checked_on=stamp.isoformat()))
    validate(targets, rows, stamp)
    return sorted(rows, key=lambda r: (r['database'], r['identifier']))


def validate_review(d):
    """Require a real report and both locators before describing a vaccine-only study."""
    end = date.fromisoformat(d['snapshot']['reviewed_utc'])
    archives = {(r['database'], r['identifier']): r for r in d['repository_screen']}
    trials_by_id = indexed(d['trials'], 'trial_id')
    triage = {**archives, **{(TRIAL, k): r for k, r in trials_by_id.items()}}
    seen = set()
    for r in d['reassessment']:
        key = (r['database'], r['identifier'])
        require(
            key in triage
            and key not in seen
            and r['prior_decision'] == 'Screened out'
            and r['prior_edition'] == '2026-12-22.2'
            and r['trigger']
            in {'Prior vaccine note', 'New vaccine search', 'Title or immunogenicity follow-up'},
            'Untraceable vaccine reassessment',
        )
        seen.add(key)
        row = triage[key]
        if row['decision'] == 'Screened out':
            previous = row.get('note') or row.get('basis')
            require(
                not re.search(
                    'no (?:subsequent |wild-type |eligible )+.*(?:challenge|arm)|'
                    'vaccine exposure alone',
                    previous,
                    re.I,
                ),
                'Superseded vaccine exclusion requires reassessment',
            )
    validate(frame(d['hits'], d['reassessment']), d['vaccine_links'], end)
    links = {(r['database'], r['identifier']): r for r in d['vaccine_links']}
    studies = indexed(d['studies'], 'polis_id')
    evidence = indexed(d['vaccine_evidence'], 'polis_id')
    expected = {
        k
        for k, r in studies.items()
        if (r['pathway'], r['disposition']) == ('Assigned vaccine', 'Documented')
    }
    require(set(evidence) == expected, 'Check evidence for every documented vaccine trial')
    for pid, r in evidence.items():
        study = studies[pid]
        refs = set(r['source_ids'])
        papers = {k[4:] for k in refs if k.startswith('PMID')}
        require(
            study['scope_check'] == 'Verify vaccination'
            and papers
            and refs <= set(study['source_ids'])
            and r['assignment_locator']
            and r['repeated_measure'] in study['modalities']
            and r['repeated_host_locator']
            and r['assignment_locator'] != r['repeated_host_locator']
            and r['open_question']
            and r['checked_on']
            and date.fromisoformat(r['checked_on']) <= end,
            f'{pid} missing evidence for assigned vaccination or repeated host outcomes',
        )
        for registry in d['registrations']:
            if (
                registry['polis_id'] == pid
                and registry['database'] == TRIAL
                and registry['relationship'] == 'Linked'
            ):
                key = registry['identifier']
                trial = trials_by_id[key]
                item = links.get((TRIAL, key))
                require(
                    item
                    and item['study_type'] == 'INTERVENTIONAL'
                    and trial['status'] != 'WITHDRAWN'
                    and trial['enrollment'] != 0,
                    f'{pid} requires a trial-assigned vaccination group',
                )
        for release in d['releases']:
            if (
                pid in release['study_ids']
                and release['repository'] == 'GEO'
                and release['role'] == 'Dataset'
            ):
                item = links.get((GEO, release['accession']))
                if item and item['geo_pmids']:
                    require(
                        papers.intersection(item['geo_pmids']),
                        f'{pid} compare the vaccine report with its GEO citation',
                    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='Use a fresh, unpublished path')
    parser.add_argument('--hits', type=Path, default=DATA / 'review/hits.csv')
    args = parser.parse_args()
    rows = capture(read_table(args.hits), read_table(DATA / 'review/reassessment.csv'))
    with args.output.open('x', encoding='utf-8', newline='') as f:
        f.write(as_csv(HEADER, rows))
    print(
        'Checked',
        len(rows),
        'source records and located',
        len({p for r in rows for k in CITATIONS for p in r.get(k, [])}),
        'distinct PubMed IDs.',
    )


if __name__ == '__main__':
    main()
