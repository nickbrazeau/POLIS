#!/usr/bin/env python3
"""Prepare independent worksheets and reconcile evidence-record decisions offline."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timezone
import io
import json
from hashlib import sha256
from pathlib import Path
import re
from urllib.parse import quote

from catalog import ROOT, catalog, indexed, public_url, require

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
CONTEXT = ('edition', 'retrieved_utc', 'title', 'summary', 'text_status')
QUEUE = (
    'database',
    'identifier',
    'url',
    'route',
    'query_ids',
    'group',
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


def utc_day():
    """Use the same UTC calendar for ballots, editions and merges, including near midnight."""
    return datetime.now(timezone.utc).date()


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
    from vaccine_links import CITATIONS

    for entry in d.get('vaccine_links', []):
        for field, label in CITATIONS.items():
            for pmid in entry[field]:
                add('PubMed', pmid, LINKS['PubMed'].format(pmid), label + ' · ' + entry['identifier'])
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


def read_decisions(path, *, worksheet=False, edition=None):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        header = tuple(reader.fieldnames or ())
        augmented = worksheet and header in (FIELDS + ('edition',), FIELDS + CONTEXT)
        require(header == FIELDS or augmented, f'{path.name} needs the standard decision header')
        if worksheet and edition:
            require(augmented, 'A returned worksheet must identify its edition')
        rows = []
        for number, row in enumerate(reader, 2):
            require(
                None not in row and None not in row.values(),
                f'{path.name} row {number} has wrong field count',
            )
            if augmented:
                require(
                    edition and row['edition'] == edition, 'Worksheet edition does not match the ledger'
                )
                # Drop copyrighted or reviewer-local context before validation and staging.
                row = {k: row[k] for k in FIELDS}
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
    if worksheet and edition:
        require(
            len({(r['reviewer'], r['role'], r['stage']) for r in rows}) <= 1,
            'Use a separate worksheet for each reviewer, role and stage',
        )
    return rows


def record_key(row):
    return row['database'], row['identifier']


def outcome(row):
    return row['decision'], row['reason'], row['duplicate_database'], row['duplicate_identifier']


def human_code(code):
    return re.fullmatch('[A-Z][A-Z0-9_-]{1,19}', code) and not code.startswith('AI')


def validate_reviewers(d):
    """Name every AI agent by provider, model and instructions. People stay codes unless they consent."""
    for r in indexed(d.get('reviewers') or [], 'code').values():
        require(
            re.fullmatch('AI-[A-Z][0-9]', r['code'])
            and r['role'] in ROLES
            and r['stage'] in OPTIONS
            and all(r[k] for k in ('provider', 'model', 'settings', 'task'))
            and (ROOT / (r['instructions'] or 'missing')).is_file(),
            f'Incomplete entry for reviewer {r["code"]}',
        )


def validate_vote(row, records, as_of, agents=()):
    require(
        set(row) == set(FIELDS)
        and all(
            isinstance(v, str) and v == v.strip() and not any(ch in v for ch in '\r\n\x00')
            for v in row.values()
        ),
        'Malformed decision',
    )
    key = record_key(row)
    stage = row['stage']
    require(key in records, f'Unknown identifier {key}. Preserve previous records before updating.')
    require(stage in OPTIONS and row['role'] in ROLES, f'Invalid stage or role for {key}')
    require(
        human_code(row['reviewer']) or row['reviewer'] in agents, f'Invalid reviewer code for {key}'
    )
    decision, reason, db, target = outcome(row)
    require(decision in OPTIONS[stage], f'Invalid {stage} decision for {key}')
    require(
        (reason in REASONS if decision == 'exclude' else reason == ''),
        f'An exclusion needs one of the listed reasons and any other decision needs none. Check {key}',
    )
    require(
        stage == 'full' or reason != 'inseparable_arm',
        f'Evaluate arm separability at full review for {key}',
    )
    if reason == 'duplicate':
        require(
            (db, target) in records and (db, target) != key,
            f'Invalid duplicate target for {key}. {db} {target} is not another record in catalog/screening.csv',
        )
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


def listed_reports(d):
    """Reports that two AI readers advanced and this round assigns. Editions without a reading list have none."""
    if not d.get('focus_reading'):
        return set()
    from shortlist import active_keys

    return set(active_keys(d))


def reconcile(d, decisions=None, *, as_of=None):
    """An inclusion always requires resolved full evidence. Two people can overrule the title screen."""
    from title_screen import LATER, outcomes

    records = candidates(d)
    title = outcomes(d)
    groups = {record_key(r): r['group'] for r in d.get('title_screen') or ()}
    # Without a title screen only the listed reports, which both AI readers advanced, start at full evidence.
    listed = set() if title else listed_reports(d)
    require(listed <= records.keys(), 'A listed report is missing from the queue')
    agents = {r['code']: r for r in d.get('reviewers') or ()}
    grouped = defaultdict(list)
    if as_of is None:
        as_of = date.fromisoformat(d['snapshot']['reviewed_utc'])
    for row in d['decisions'] if decisions is None else decisions:
        validate_vote(row, records, as_of, agents)
        agent = agents.get(row['reviewer'])
        require(
            not agent or (agent['stage'], agent['role']) == (row['stage'], row['role']),
            f'{row["reviewer"]} voted outside its role for {record_key(row)}',
        )
        grouped[record_key(row), row['stage']].append(row)
    totals, exclusions, duplicates = Counter(), Counter(), {}
    full_attempts = 0
    for key, row in records.items():
        screen = grouped[key, 'screen']
        full = grouped[key, 'full']
        require(not (screen and key in listed), f'{key} is on the reading list and starts at full evidence')
        status = title[key] if key in title and not screen else consensus(screen, key)
        stage = 'screen'
        if key in listed or status[0] == 'advance':
            stage = 'full'
            if full:
                full_attempts += 1
                require(
                    not screen
                    or min(r['decided_on'] for r in full) >= max(r['decided_on'] for r in screen),
                    f'Full review predates screening for {key}',
                )
            status = consensus(full, key)
            # Only the original first round deferred conventional vaccine records. Once that
            # extension is released, a reopened record in either round needs new readings.
            if status[0] == 'unreviewed' and groups.get(key) == LATER and not d['snapshot'].get('assessment_version'):
                status = ('later', '', '', '')
        else:
            require(not full, f'Full review without resolved advancement for {key}')
        decision, reason, target_db, target_id = status
        row.update(
            group=groups.get(key) or '',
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
    advanced = sum(v for status, v in totals.items() if status.startswith('full_'))
    screen_excluded = totals['screen_exclude']
    full_excluded = totals['full_exclude']
    unavailable = totals['full_unavailable']
    unclear = totals['full_unclear']
    later = totals['full_later']
    # A full-evidence vote (including unavailable) is the first recorded retrieval attempt.
    flow['stages'] = dict(
        identified=n,
        listed=len(listed),
        screening_pending=n - advanced - screen_excluded,
        screening_resolved=advanced - len(listed) + screen_excluded,
        screening_excluded=screen_excluded,
        advanced=advanced,
        later=later,
        awaiting_first_attempt=advanced - full_attempts - later,
        full_attempt_recorded=full_attempts,
        full_review_pending=full_attempts - unavailable - unclear - full_excluded - included,
        unavailable=unavailable,
        unclear=unclear,
        full_excluded=full_excluded,
        included=included,
        duplicates_among_exclusions=len(duplicates),
    )
    # Count outstanding readings separately from records and third-person adjudications.
    flow['workload'] = {
        stage: dict(
            readings=2 * totals[stage + '_unreviewed'] + totals[stage + '_one_review'],
            disagreements=totals[stage + '_conflict'],
        )
        for stage in OPTIONS
    }
    stages = flow['stages']
    require(
        min(stages.values()) >= 0
        and excluded == screen_excluded + full_excluded
        and flow['pending']
        == sum(
            stages[key]
            for key in (
                'screening_pending',
                'later',
                'awaiting_first_attempt',
                'full_review_pending',
                'unavailable',
                'unclear',
            )
        ),
        'Review flow does not reconcile',
    )
    return list(records.values()), flow


def batch_rows(records, batch):
    """Partition the full sorted queue before filtering by stage, status or reviewer."""
    if batch is None:
        return records
    require(isinstance(batch, str) and re.fullmatch('[1-9][0-9]*/[1-9][0-9]*', batch),
            'Use --batch I/N, for example 1/40')
    i, n = map(int, batch.split('/'))
    require(1 <= i <= n <= len(records), 'Batch number or count outside the queue')
    return sorted(records, key=record_key)[i - 1::n]


def open_records(d):
    """Records at full evidence that still need a vote in this round."""
    waiting = ('unreviewed', 'one_review', 'conflict')
    return {record_key(r) for r in reconcile(d)[0] if r['stage'] == 'full' and r['status'] in waiting}


def worksheet(d, reviewer, stage=None, role='reviewer', *, batch=None, record=None):
    require(human_code(reviewer), 'Use an uppercase human reviewer code')
    focused = bool(d.get('focus_reading'))
    stage = stage or ('full' if focused else 'screen')
    require(stage in OPTIONS and role in ROLES, 'Invalid stage or role')
    require(not batch or not record, 'Choose one record or a batch')
    title_exception = focused and stage == 'screen' and record is not None and d.get('title_screen')
    require(
        stage == 'full' or not focused or title_exception,
        'Listed reports start at full evidence. Use --stage full or name one title exclusion with --record',
    )
    if title_exception:
        from title_screen import outcomes

        require(outcomes(d).get(record, ('',))[0] == 'exclude', 'Choose an excluded title')

    seen = {record_key(r) for r in d['decisions'] if r['stage'] == stage and r['reviewer'] == reviewer}
    records, _ = reconcile(d)
    if focused and not d.get('title_screen'):
        from shortlist import active_keys

        frame = {record_key(r): r for r in records}
        records = [frame[k] for k in active_keys(d)]
    if record is not None:
        records = [r for r in records if record_key(r) == record]
        require(len(records) == 1, 'Unknown or unavailable record')
        if title_exception and not any(
            record_key(v) == record and v['stage'] == 'screen' for v in d['decisions']
        ):
            # Blank only this assignment. Keep the historical result and the ledger unchanged.
            records = [dict(records[0], status='unreviewed')]
    allowed = ['conflict'] if role == 'adjudicator' else ['unreviewed', 'one_review']
    for r in batch_rows(records, batch):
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


def attach_material(rows, cache):
    for row in rows:
        key = record_key(row)
        require(key in cache, f'The local material has no text for {key[0]} {key[1]}')
        yield {**row, **{k: cache[key][k] for k in CONTEXT}}


def as_csv(fields, rows):
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({k: '|'.join(v) if isinstance(v, list) else v for k, v in row.items()})
    return buf.getvalue()


def reopen(d, key, stage, reviewer, reason, as_of):
    """Retire affected votes in a proposed change. Leave the source ledger intact."""
    votes = d['decisions']
    reconcile(d, votes, as_of=as_of)
    require(
        stage in OPTIONS and any(record_key(r) == key and r['stage'] == stage for r in votes),
        'No votes for this record and stage',
    )
    require(
        human_code(reviewer) or reviewer in {r['code'] for r in d.get('reviewers') or ()},
        'Invalid responsible reviewer code',
    )
    require(
        reason.strip() == reason
        and reason
        and reason[0] not in '=+-@'
        and not any(ch in reason for ch in '\r\n\x00'),
        'Give the reason for reopening',
    )
    # Any vote anchored to the target now needs reconsideration, including
    # minority votes on records that never reached agreement about duplication.
    affected = {key: stage}
    changed = True
    while changed:
        changed = False
        for r in votes:
            if (
                r['reason'] != 'duplicate'
                or (r['duplicate_database'], r['duplicate_identifier']) not in affected
            ):
                continue
            other = record_key(r)
            prior = affected.get(other)
            if prior is None or (prior == 'full' and r['stage'] == 'screen'):
                affected[other] = r['stage']
                changed = True
    retired, retained = [], []
    for vote in votes:
        first = affected.get(record_key(vote))
        remove = first == 'screen' or (first == 'full' and vote['stage'] == 'full')
        (retired if remove else retained).append(vote)
    _, flow = reconcile(d, retained, as_of=as_of)
    event = dict(
        edition=d['snapshot']['version'],
        database=key[0],
        identifier=key[1],
        stage=stage,
        responsible_code=reviewer,
        reason=reason,
        reopened_on=as_of.isoformat(),
        previous_ledger_sha256=sha256(as_csv(FIELDS, votes).encode()).hexdigest(),
        affected=[dict(database=k[0], identifier=k[1], stage=s) for k, s in sorted(affected.items())],
        retired_votes=len(retired),
        review_status=flow,
    )
    people = sum(bool(human_code(v['reviewer'])) for v in retired)
    event['other_reads_after_reopening'] = d['snapshot'].get('other_reads', 0) + people
    return retained, retired, event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    export = commands.add_parser('export', help='Write a focused independent worksheet')
    export.add_argument('output', type=Path)
    export.add_argument('--reviewer', required=True)
    export.add_argument('--record', nargs=2, metavar=('DATABASE', 'IDENTIFIER'),
                        help='Select one pending record or revisit one AI title exclusion with --stage screen')
    export.add_argument('--batch', metavar='I/N', help='One of N fixed batches of shortlisted reports (e.g. 1/2)')
    export.add_argument('--material', type=Path, help='Local cache prepared by materials.py')
    export.add_argument('--stage', choices=OPTIONS, help='Listed reports start at full, the default here')
    export.add_argument('--role', choices=ROLES, default='reviewer')
    merge = commands.add_parser('merge', help='Validate new worksheets against the current decisions')
    merge.add_argument('output', type=Path)
    merge.add_argument('inputs', nargs='+', type=Path)
    reopen_cmd = commands.add_parser(
        'reopen', help='Stage retained votes, retired votes and an audit event'
    )
    reopen_cmd.add_argument('output', type=Path, help='New local directory')
    reopen_cmd.add_argument('database')
    reopen_cmd.add_argument('identifier')
    reopen_cmd.add_argument('--stage', choices=OPTIONS, required=True)
    reopen_cmd.add_argument('--reviewer', required=True)
    reopen_cmd.add_argument('--reason', required=True)
    args = parser.parse_args()
    try:
        d = catalog()
        if args.command == 'reopen':
            from materials import private

            retained, retired, event = reopen(
                d,
                (args.database, args.identifier),
                args.stage,
                args.reviewer,
                args.reason,
                utc_day(),
            )
            folder = private(args.output)
            require(not folder.exists(), 'Choose a new output folder')
            folder.mkdir(parents=True, exist_ok=False)
            (folder / 'decisions.csv').write_text(as_csv(FIELDS, retained), encoding='utf-8')
            (folder / 'retired.csv').write_text(as_csv(FIELDS, retired), encoding='utf-8')
            (folder / 'reopen.json').write_text(
                json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8'
            )
            print(f'Staged {len(retired)} retired votes. Published decisions unchanged.')
            return
        from materials import private

        args.output = private(args.output)
        require(not args.output.exists(), 'Choose a new output file')
        fields = FIELDS
        if args.command == 'export':
            record = tuple(args.record) if args.record else None
            rows = list(worksheet(d, args.reviewer, args.stage, args.role, batch=args.batch, record=record))
            require(not record or rows, 'Record does not need this reading or reviewer')

            if args.material:
                from materials import read_cache

                rows = list(attach_material(rows, read_cache(args.material, d, complete=False)))
                fields += CONTEXT
            else:
                fields += ('edition',)
                rows = [dict(row, edition=d['snapshot']['version']) for row in rows]
        else:
            votes = [
                v
                for path in args.inputs
                for v in read_decisions(path, worksheet=True, edition=d['snapshot']['version'])
            ]
            require(votes, 'No completed decisions were supplied')
            from shortlist import check_budget

            rows = d['decisions'] + votes
            check_budget(d, rows)
            _, flow = reconcile(d, rows, as_of=utc_day())
            stages, left = flow['stages'], flow['workload']['full']
            print(
                f'New decisions: {len(votes)}. All reports after this merge: included {stages["included"]}, '
                f'excluded {stages["full_excluded"]}, '
                f'unclear or unavailable {stages["unclear"] + stages["unavailable"]}. '
                f'Still needed: first or second readings {left["readings"]}, third readings {left["disagreements"]}.'
            )
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open('x', encoding='utf-8', newline='') as f:
            f.write(as_csv(fields, rows))
        print(f'Wrote {len(rows)} rows to {args.output}. Reviewed tables unchanged.')
    except (ValueError, OSError) as err:
        parser.error(str(err))


if __name__ == '__main__':
    main()
