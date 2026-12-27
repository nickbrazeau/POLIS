"""Replay the external bibliography selection, assignment and eligibility checks before scoring."""

from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
import re

import benchmark as b
from catalog import DATA, ROOT, indexed, public_url, read_table, require
import reference_sources as sources

BASE = DATA / 'review/history/2026-12-26.18/reference'
PREREQUISITES = ('docs/reference-test.md', 'docs/reference-reading.md')
SOURCES = ('source_id', 'url', 'section', 'reason', 'method', 'total', 'unresolved')
OCCURRENCES = (
    'origin',
    'source_id',
    'locator',
    'reported_pmid',
    'reported_doi',
    'reported_year',
    'study_block',
    'report_id',
    'identity',
)
EVIDENCE = (
    'pmid',
    'doi',
    'registries',
    'provider',
    'evidence_url',
    'captured_utc',
    'response_sha256',
    'alias_check',
    'alias_url',
    'alias_sha256',
)
EARLIER = (*EVIDENCE, 'exposure')
ARTICLES = (
    'report_id',
    'year',
    *EVIDENCE,
    'selected_fields_sha256',
    'rank_a',
    'rank_b',
    'selected',
    'family_id',
)
FILES = (
    'report_id',
    'material',
    'line_count',
    'passage_sha256',
    'additional_source',
    'additional_utc',
    'additional_sha256',
)
POINTERS = ('report_id', 'line', 'locator')
READINGS = ('report_id', 'reviewer', 'position', 'sha256', 'code', 'lines', 'repeat_lines', 'submitted_utc')
LABELS = {
    'I': 'Controlled infection with observed repeats',
    'B': 'Assigned vaccination and subsequent controlled infection with observed repeats',
    'V': 'Assigned vaccination with observed repeats',
    'Y': 'Eligible but pathway unresolved',
    'P': 'No original eligible evidence',
    'N': 'Nonhuman or laboratory work only',
    'X': 'Outside eligible exposure scope',
    'O': 'No study-assigned exposure',
    'L': 'No qualifying repeated host observation',
    'A': 'Assignment or exposure unclear',
    'R': 'Observed same-person repetition unclear',
    'U': 'Insufficient evidence or uncertain contribution',
}
SAMPLE_FILES = (
    'articles.csv',
    'earlier.csv',
    'files.csv',
    'lines.csv',
    'occurrences.csv',
    'sources.csv',
    'development.csv',
    'plan.json',
)
REDIRECTS = {'10.1001/jama.210.8.1438': '10.1001/jama.1969.03160340046009'}


def decision(code):
    require(code in LABELS, 'Unknown bibliography decision')
    if code in 'IBVY':
        return 'eligible'
    return 'unclear' if code in 'ARU' else 'exclude'


def order(codes, reader):
    return sorted(codes, key=lambda k: sources.digest(['POLIS-reference-review', reader, k]))


def read_time(stamp):
    time = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
    require(time.tzinfo is not None and time.utcoffset().total_seconds() == 0, 'UTC evidence time required')
    return time


def pointers(value, total):
    lines = value.split('|')
    require(
        1 <= len(lines) <= 4
        and len(lines) == len(set(lines))
        and all(x.isdecimal() and str(int(x)) == x and 1 <= int(x) <= total for x in lines),
        'Invalid evidence line',
    )


def evidence_locations(lines):
    locations = defaultdict(dict)
    for row in lines:
        locations[row['report_id']][row['line']] = row['locator']
    return locations


def check_positive(row, locations):
    # The two claims may share a line. An index label or an availability note supports neither.
    for field in ('lines', 'repeat_lines'):
        evidence = [locations.get(k, '') for k in row[field].split('|')]
        require(
            any('sentence' in location or (field == 'lines' and location == 'Title') for location in evidence),
            'Positive reading lacks substantive evidence for ' + field,
        )


def reconcile(articles, occurrences, files, readings, assigned, *, readers=('L1', 'L2', 'L3')):
    """Masking and chronology can be checked. A digest alone cannot prove independence."""
    selected = {k for k, v in articles.items() if v['selected'] == 'yes'}
    require(selected == files.keys() and selected, 'Incorrect reading set')
    origins = defaultdict(set)
    for r in occurrences:
        origins[r['report_id']].add(r['source_id'])
    require(len(set(readers)) == len(readers) == 3, 'Two readers and a distinct adjudicator required')
    first, second, third = ('AI-' + tag for tag in readers)
    positions = {
        (k, 'AI-' + who): str(i) for who in readers[:2] for i, k in enumerate(order(selected, who), 1)
    }
    seen = defaultdict(dict)
    for r in readings:
        key, reviewer = r['report_id'], r['reviewer']
        require(
            key in selected and reviewer in (first, second, third) and reviewer not in seen[key],
            'Unknown or repeated bibliography reading',
        )
        item = files[key]
        require(
            item['passage_sha256'] == r['sha256'] and read_time(r['submitted_utc']) >= assigned,
            'Wrong reading time or evidence digest',
        )
        count = int(item['line_count'])
        pointers(r['lines'], count)
        if decision(r['code']) == 'eligible':
            pointers(r['repeat_lines'], count)
            require(
                item['material'] in ('title', 'abstract'), 'Publication type cannot establish eligibility'
            )
        else:
            require(not r['repeat_lines'], 'Unexpected repeat evidence')
        if reviewer != third:
            require(
                positions[key, reviewer] == r['position'] and r['code'] != 'Y', 'Invalid reader assignment'
            )
        seen[key][reviewer] = r
    differences = []
    for key in sorted(selected):
        votes = seen[key]
        require({first, second} <= votes.keys(), 'Incomplete bibliography reading pair')
        a, c = votes[first], votes[second]
        dispute = a['code'] != c['code']
        require((third in votes) == dispute, 'Wrong adjudication coverage')
        if dispute:
            differences.append(key)
            judge = votes[third]
            require(
                read_time(judge['submitted_utc']) >= max(read_time(v['submitted_utc']) for v in (a, c)),
                'Premature bibliography adjudication',
            )
            if decision(a['code']) == decision(c['code']):
                require(decision(judge['code']) == decision(a['code']), 'Agreed eligibility changed')
            else:
                require(judge['code'] != 'Y', 'Resolve the disputed eligibility and pathway')
    for i, key in enumerate(order(differences, readers[2]), 1):
        require(seen[key][third]['position'] == str(i), 'Wrong adjudication order')
    result = []
    for key in sorted(selected):
        votes = seen[key]
        article = articles[key]
        a, c = votes[first], votes[second]
        latest = votes.get(third, a)
        x, y = decision(a['code']), decision(c['code'])
        call = latest['code']
        indexed_now = article['provider'] == 'PubMed'
        outcome = dict(
            report_id=key,
            family_id=article['family_id'],
            year=article['year'],
            pmid=article['pmid'],
            doi=article['doi'],
            pubmed_indexed='yes' if indexed_now else 'unknown',
            indexing_evidence=('PubMed metadata' if indexed_now else 'No confirmed PMID')
            + ' on '
            + article['captured_utc'][:10],
            frame_source='|'.join(sorted(origins[key])),
            evidence_url=article['evidence_url'],
            locator=files[key]['material'] + ' in files.csv and lines.csv, ' + key,
            reviewer_a=a['reviewer'],
            vote_a=x,
            reviewer_b=c['reviewer'],
            vote_b=y,
            adjudicator=third if x != y else '',
            resolution=decision(call) if x != y else '',
            reason=call + ' · ' + LABELS[call],
            decided_on=max(v['submitted_utc'][:10] for v in votes.values()),
        )
        result.append(outcome)
    return result


def sha(value):
    return bool(re.fullmatch('[0-9a-f]{64}', value))


def validate_occurrences(reviews, entries, reports, *, source_pattern='[AB]0[1-6]', unresolved=()):
    ids = indexed(reviews, 'source_id')
    require(all(re.fullmatch(source_pattern, k) for k in ids), 'Unexpected bibliography source')
    require({x['source_id'] for x in entries} == ids.keys(), 'Bibliography source coverage')
    require(
        len({(row['source_id'], row['locator']) for row in entries}) == len(entries),
        'Repeated bibliography locator',
    )
    indexed(entries, 'origin')
    for group, r in ids.items():
        items = [v for v in entries if v['source_id'] == group]
        require(
            public_url(r['url'])
            and all(r[k] for k in ('section', 'reason', 'method'))
            and str(len(items)) == r['total']
            and str(sum(not v['report_id'] for v in items)) == r['unresolved'],
            'Section count, missing citations or source provenance changed',
        )
    for row in entries:
        reported = {field: row['reported_' + field] for field in ('pmid', 'doi')}
        tokens = b.identifiers(reported)
        require(
            row['locator']
            and row['origin'][0] == row['source_id'][0]
            and (not row['study_block'] or re.fullmatch('G[0-9]{3}', row['study_block'])
                 or sources.REGISTRY.fullmatch(row['study_block'])),
            'Invalid occurrence or study block',
        )
        if not row['report_id']:
            require((not tokens and row['identity'] == 'unresolved identifier')
                    or (tokens and row['identity'] in unresolved), 'Unaccounted reference')
            continue
        article = reports.get(row['report_id'])
        require(
            article
            and tokens
            and row['identity'] == 'resolved'
            and all(article[k] == (REDIRECTS.get(v, v) if k == 'doi' else v) for k, v in tokens),
            'Incorrect alias or reference assignment',
        )


def verify_material(files, lines, assigned):
    pointers_by_file = defaultdict(list)
    for line in lines:
        group = pointers_by_file[line['report_id']]
        require(
            line['line'] == str(len(group) + 1)
            and re.fullmatch(
                r'Title|Publication type|Availability|(?:Abstract|Additional abstract) sentence [1-9][0-9]*',
                line['locator'],
            ),
            'Invalid reference passage',
        )
        group.append(line['locator'])
    require(pointers_by_file.keys() == files.keys(), 'Missing material')
    for key, row in files.items():
        origins = pointers_by_file[key]
        kind = (
            'abstract'
            if any('sentence' in x for x in origins)
            else ('title' if 'Title' in origins else 'type' if 'Publication type' in origins else 'none')
        )
        extra = any(x.startswith('Additional abstract') for x in origins)
        require(
            kind == row['material'] and sha(row['passage_sha256']) and str(len(origins)) == row['line_count'],
            'Changed reference material',
        )
        if extra:
            require(
                public_url(row['additional_source'])
                and sha(row['additional_sha256'])
                and read_time(row['additional_utc']) <= assigned,
                'Missing supplementary abstract evidence',
            )
        else:
            require(
                not any(row[k] for k in FILES if k.startswith('additional_')), 'Orphaned reference evidence'
            )


def verify_citations(records, assigned):
    for row in records:
        require(
            public_url(row['evidence_url'])
            and sha(row['response_sha256'])
            and read_time(row['captured_utc']) <= assigned
            and row['provider'] in ('PubMed', 'Crossref', 'OpenAlex')
            and bool(row['pmid']) == (row['provider'] == 'PubMed')
            and (
                not row['pmid']
                or row['evidence_url'] == 'https://pubmed.ncbi.nlm.nih.gov/' + row['pmid'] + '/'
            ),
            'Incorrect bibliographic evidence',
        )
        if row['alias_check']:
            require(
                (sha(row['alias_sha256']) or public_url(row['alias_url'])) and row['pmid'] and row['doi'],
                'Missing alias evidence',
            )


def verify_sources(folder, assigned):
    reports = indexed(b.rows(folder / 'articles.csv', ARTICLES), 'report_id')
    prior = b.rows(folder / 'earlier.csv', EARLIER)
    occurrences = b.rows(folder / 'occurrences.csv', OCCURRENCES)
    validate_occurrences(b.rows(folder / 'sources.csv', SOURCES), occurrences, reports)
    verify_citations([*reports.values(), *prior], assigned)
    ranks, draw = sources.sampling_keys(reports, occurrences)
    for key, row in reports.items():
        require(
            sha(row['selected_fields_sha256'])
            and row['selected'] == ('yes' if key in draw else 'no')
            and all(row['rank_' + f.lower()] == str(ranks[key].get(f, '')) for f in ('A', 'B')),
            'Incorrect draw or rank',
        )
    require(
        b.development_identifiers() <= set().union(*(b.identifiers(row) for row in prior)),
        'Missing prior development articles',
    )
    trials = {
        r['identifier']
        for r in read_table(DATA / 'review/registrations.csv')
        if r['relationship'] == 'Linked'
    }
    groups, exposure = sources.families(reports, occurrences, prior, trials)
    require(
        exposure == b.rows(folder / 'development.csv', b.DEVELOPMENT)
        and all(row['family_id'] == groups[k] for k, row in reports.items()),
        'Development family changed',
    )
    return reports, occurrences


def verify(folder=BASE):
    lock = json.loads((folder / 'freeze.json').read_text(encoding='utf-8'))
    start, end = read_time(lock['assigned_utc']), read_time(lock['locked_utc'])
    require(
        start <= end
        and set(lock['instructions']) == set(PREREQUISITES)
        and lock['edition'] == BASE.parent.name
        and lock['approved'] == 'AI review only',
        'Invalid reference lock',
    )
    for file, a in lock['instructions'].items():
        require(
            sha256((ROOT / file).read_bytes()).hexdigest() == a['sha256']
            and read_time(a['recorded_utc']) <= start,
            'Reference test instructions changed',
        )
    require(
        lock['inputs']
        == {
            k: sha256((folder / k).read_bytes()).hexdigest()
            for k in (*SAMPLE_FILES, 'readings.csv', 'panel.csv')
        },
        'Locked inputs changed',
    )
    articles, occurrences = verify_sources(folder, start)
    files = indexed(b.rows(folder / 'files.csv', FILES), 'report_id')
    lines = b.rows(folder / 'lines.csv', POINTERS)
    verify_material(files, lines, start)
    votes = b.rows(folder / 'readings.csv', READINGS)
    require(all(read_time(row['submitted_utc']) <= end for row in votes), 'Late reading after freeze')
    panel = reconcile(articles, occurrences, files, votes, start)
    locations = evidence_locations(lines)
    for row in votes:
        if decision(row['code']) == 'eligible':
            check_positive(row, locations[row['report_id']])
    require(
        panel == b.rows(folder / 'panel.csv', b.PANEL) and b.fingerprint(folder) == lock['reference_digest'],
        'Bibliography decisions do not match the locked panel',
    )
    plan, eligible, excluded = b.check_plan(folder)
    return dict(
        lock=lock,
        plan=plan,
        articles=articles,
        occurrences=occurrences,
        files=files,
        votes=votes,
        panel=panel,
        eligible=eligible,
        excluded=excluded,
    )


if __name__ == '__main__':
    review = verify()
    print('Verified', len(review['panel']), 'bibliography decisions from', len(review['votes']), 'readings.')
    print(
        'Eligible outside prior work',
        len(review['eligible']),
        dict(Counter(b.era(r['year']) for r in review['eligible'])),
    )
    print('Reference digest', review['lock']['reference_digest'])
