#!/usr/bin/env python3
"""Prepare independent worksheets and reconcile evidence-record decisions offline."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date
import io
from pathlib import Path
import re
from urllib.parse import quote

from catalog import catalog, indexed, public_url, require

LINKS = {
    'PubMed': 'https://pubmed.ncbi.nlm.nih.gov/{}/',
    'ClinicalTrials.gov': 'https://clinicaltrials.gov/study/{}',
    'GEO DataSets': 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={}',
    'BioProject': 'https://www.ncbi.nlm.nih.gov/bioproject/{}',
    'DataCite': 'https://doi.org/{}',
    'PRIDE': 'https://www.ebi.ac.uk/pride/archive/projects/{}',
    'ArrayExpress': 'https://www.ebi.ac.uk/biostudies/arrayexpress/studies/{}',
}
FIELDS = (
    'database',
    'identifier',
    'stage',
    'role',
    'reviewer',
    'decision',
    'reason',
    'duplicate_database',
    'duplicate_identifier',
    'source_url',
    'locator',
    'decided_on',
)
QUEUE = (
    'database',
    'identifier',
    'url',
    'route',
    'query_ids',
    'stage',
    'status',
    'reason',
    'duplicate_database',
    'duplicate_identifier',
)
REASONS = (
    'duplicate',
    'nonhuman',
    'wrong_exposure',
    'wrong_influenza',
    'no_longitudinal_host_data',
    'inseparable_arm',
    'no_primary_evidence',
)
OPTIONS = {'screen': ('advance', 'exclude'), 'full': ('include', 'exclude', 'unavailable', 'unclear')}
ROLES = ('reviewer', 'adjudicator')


def candidates(d):
    """Preserve search membership and trace each supplementary route once per identifier."""
    records = {}

    def add(db, key, url, route, queries=()):
        require(db and key and route and url, 'Incomplete discovery record')
        row = records.setdefault(
            (db, key), dict(database=db, identifier=key, url=url, route=[], query_ids=list(queries))
        )
        require(route not in row['route'], f'Duplicate {route} entry for {db} {key}')
        row['route'].append(route)

    for h in d['hits']:
        db, key = h['database'], h['identifier']
        add(db, key, LINKS[db].format(quote(key, safe='/.-_')), 'Search', h['query_ids'])
    for p in d['bibliography']:
        add('PubMed', p['pmid'], LINKS['PubMed'].format(p['pmid']), 'Cited literature')
    for notice in d.get('notices', []):
        ref = notice['related_pmid']
        if ref.isdecimal():
            add(
                'PubMed',
                ref,
                LINKS['PubMed'].format(ref),
                f'PubMed {notice["notice_type"]} · {notice["pmid"]}',
            )
    for r in d['releases']:
        db, key = r['repository'], r['accession']
        if key.startswith('10.'):
            key = key.lower()
            db = 'DataCite' if ('DataCite', key) in records else 'DOI'
        elif db == 'GEO':
            db = 'GEO DataSets'
        add(db, key, r['url'], 'Release ledger')
    sources = indexed(d['sources'], 'source_id')
    for r in d['additional']:
        db, key = r['database'], r['identifier']
        origin = sources[r['source_id']]['url']
        url = LINKS[db].format(quote(key, safe='/.-_')) if db in LINKS else origin
        add(db, key, url, r['route'])
    return dict(sorted(records.items()))


def read_decisions(path, *, worksheet=False):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        require(
            tuple(reader.fieldnames or ()) == FIELDS, f'{path.name} needs the standard decision header'
        )
        rows = []
        for number, row in enumerate(reader, 2):
            require(
                None not in row and None not in row.values(),
                f'{path.name} row {number} has wrong field count',
            )
            if worksheet and not any(
                row[k]
                for k in (
                    'decision',
                    'reason',
                    'duplicate_database',
                    'duplicate_identifier',
                    'locator',
                    'decided_on',
                )
            ):
                continue
            require(
                all(v == v.strip() and '\n' not in v and '\r' not in v for v in row.values()),
                f'{path.name} row {number} contains extra space or newline',
            )
            rows.append(row)
    return rows


def record_key(row):
    return row['database'], row['identifier']


def outcome(row):
    return row['decision'], row['reason'], row['duplicate_database'], row['duplicate_identifier']


def validate_vote(row, records, as_of):
    key = record_key(row)
    stage = row['stage']
    require(key in records, f'Unknown identifier {key}. Preserve previous records before updating.')
    require(stage in OPTIONS and row['role'] in ROLES, f'Invalid stage or role for {key}')
    require(re.fullmatch('[A-Z][A-Z0-9_-]{1,19}', row['reviewer']), f'Invalid reviewer code for {key}')
    decision, reason, db, target = outcome(row)
    require(decision in OPTIONS[stage], f'Invalid {stage} decision for {key}')
    require(
        (reason in REASONS if decision == 'exclude' else reason == ''),
        f'Use exactly one reason for exclusion only for {key}',
    )
    require(
        stage == 'full' or reason != 'inseparable_arm',
        f'Evaluate arm separability at full review for {key}',
    )
    if reason == 'duplicate':
        require((db, target) in records and (db, target) != key, f'Invalid duplicate target for {key}')
    else:
        require(not db and not target, f'Only duplicates can have a target for {key}')
    require(public_url(row['source_url']), f'Missing public evidence URL for {key}')
    require(
        row['locator'] and row['locator'][0] not in '=+-@', f'Give a public evidence locator for {key}'
    )
    stamp = date.fromisoformat(row['decided_on'])
    require(stamp.isoformat() == row['decided_on'] and stamp <= as_of, f'Invalid review date for {key}')


def consensus(votes, key):
    reviewers = [v for v in votes if v['role'] == 'reviewer']
    judges = [v for v in votes if v['role'] == 'adjudicator']
    require(
        len(votes) == len({v['reviewer'] for v in votes}) and len(reviewers) <= 2 and len(judges) <= 1,
        f'Require independent reviewer codes and at most two reviews for {key}',
    )
    conflict = len(reviewers) == 2 and outcome(reviewers[0]) != outcome(reviewers[1])
    if judges:
        require(conflict, f'Adjudication requires a disagreement for {key}')
        require(
            judges[0]['decided_on'] >= max(v['decided_on'] for v in reviewers),
            f'Adjudication predates the independent decisions for {key}',
        )
        return outcome(judges[0])
    if len(reviewers) == 2 and not conflict:
        return outcome(reviewers[0])
    return ('conflict' if conflict else 'one_review' if reviewers else 'unreviewed', '', '', '')


def reconcile(d, decisions=None, *, as_of=None):
    """An inclusion always requires resolved screening and full-evidence stages."""
    records = candidates(d)
    grouped = defaultdict(list)
    if as_of is None:
        as_of = date.fromisoformat(d['snapshot']['reviewed_utc'])
    for row in d['decisions'] if decisions is None else decisions:
        validate_vote(row, records, as_of)
        grouped[record_key(row), row['stage']].append(row)
    totals, exclusions, duplicates = Counter(), Counter(), {}
    for key, row in records.items():
        screen = grouped[key, 'screen']
        full = grouped[key, 'full']
        status = consensus(screen, key)
        stage = 'screen'
        if status[0] == 'advance':
            stage = 'full'
            if full:
                require(
                    min(r['decided_on'] for r in full) >= max(r['decided_on'] for r in screen),
                    f'Full review predates screening for {key}',
                )
            status = consensus(full, key)
        else:
            require(not full, f'Full review without resolved advancement for {key}')
        decision, reason, target_db, target_id = status
        row.update(
            stage=stage,
            status=decision,
            reason=reason,
            duplicate_database=target_db,
            duplicate_identifier=target_id,
        )
        totals[stage + '_' + decision] += 1
        if reason:
            exclusions[stage + '_' + reason] += 1
        if reason == 'duplicate':
            duplicates[key] = (target_db, target_id)
    require(not set(duplicates).intersection(duplicates.values()), 'Remove duplicate chains or cycles')
    excluded = sum(exclusions.values())
    included = totals['full_include']
    n = len(records)
    flow = dict(
        records=n,
        supplemental=n - len(d['hits']),
        included=included,
        excluded=excluded,
        pending=n - included - excluded,
        by_status=dict(sorted(totals.items())),
        exclusion_reasons=dict(sorted(exclusions.items())),
    )
    return list(records.values()), flow


def worksheet(d, reviewer, stage='screen', role='reviewer'):
    require(re.fullmatch('[A-Z][A-Z0-9_-]{1,19}', reviewer), 'Use an uppercase reviewer code')
    require(stage in OPTIONS and role in ROLES, 'Invalid stage or role')
    seen = {record_key(r) for r in d['decisions'] if r['stage'] == stage and r['reviewer'] == reviewer}
    records, _ = reconcile(d)
    allowed = ['conflict'] if role == 'adjudicator' else ['unreviewed', 'one_review']
    for r in records:
        if r['stage'] == stage and r['status'] in allowed and record_key(r) not in seen:
            # Exclude prior votes, catalog links, dispositions and other reviewers' names.
            yield dict(
                database=r['database'],
                identifier=r['identifier'],
                stage=stage,
                role=role,
                reviewer=reviewer,
                source_url=r['url'],
            )


def as_csv(fields, rows):
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({k: '|'.join(v) if isinstance(v, list) else v for k, v in row.items()})
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    export = commands.add_parser('export', help='Write an independent worksheet')
    export.add_argument('output', type=Path)
    export.add_argument('--reviewer', required=True)
    export.add_argument('--stage', choices=OPTIONS, default='screen')
    export.add_argument('--role', choices=ROLES, default='reviewer')
    merge = commands.add_parser('merge', help='Validate new worksheets against the current decisions')
    merge.add_argument('output', type=Path)
    merge.add_argument('inputs', nargs='+', type=Path)
    args = parser.parse_args()
    try:
        d = catalog()
        if args.command == 'export':
            rows = list(worksheet(d, args.reviewer, args.stage, args.role))
        else:
            votes = [v for path in args.inputs for v in read_decisions(path, worksheet=True)]
            require(votes, 'No completed decisions were supplied')
            rows = d['decisions'] + votes
            _, flow = reconcile(d, rows, as_of=date.today())
            print(flow)
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open('x', encoding='utf-8', newline='') as f:
            f.write(as_csv(FIELDS, rows))
        print(f'Wrote {len(rows)} rows to {args.output}. Reviewed tables unchanged.')
    except (ValueError, OSError) as err:
        parser.error(str(err))


if __name__ == '__main__':
    main()
