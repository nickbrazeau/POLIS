#!/usr/bin/env python3
"""Collect or verify the supplementary PubMed bibliographies. No activation of new screening decisions."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

import benchmark as b
from catalog import DATA, ROOT, require
from materials import private
from recheck_searches import NCBI, PUBMED_LIMIT, request
from screening import as_csv

PLAN = ROOT / 'docs/supplementary-screen.md'
PLANNED = '2026-12-26T05:36:17Z'
DIGEST = '2d146676dd6b5151531a962397abb07dd77fc3a7a76361c49fbc9c79d63b4b4e'
VACCINE = '("Influenza Vaccines"[MeSH Terms] OR ((influenza[tiab] OR flu[tiab]) AND (vaccin*[tiab] OR immuniz*[tiab] OR immunis*[tiab])))'
PERSON = 'NOT (animals[mh] NOT humans[mh])'
TERMS = {
    'vt1': f'{VACCINE} AND (clinical trial[pt] OR randomized controlled trial[pt] OR controlled clinical trial[pt] OR random*[tiab] OR trial[tiab] OR trials[tiab] OR placebo[tiab] OR interventional[tiab]) {PERSON}',
    'vt2': f'{VACCINE} AND (immunogenic*[tiab] OR seroconver*[tiab] OR prevaccin*[tiab] OR pre-vaccination[tiab] OR postvaccin*[tiab] OR post-vaccination[tiab] OR baseline[tiab]) {PERSON}',
}
RECORDS = ('pmid', 'queries')
ENDPOINT = NCBI + 'esearch.fcgi'
LIMIT = PUBMED_LIMIT


def hash_ids(ids):
    return sha256(('\n'.join(sorted(ids, key=int)) + '\n').encode()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def validate_query(result, ids):
    require(
        not result.get('ERROR')
        and not result.get('errorlist')
        and not any(result.get('warninglist', {}).values()),
        'Review PubMed parsing issues before use',
    )
    require(
        result.get('querytranslation') and 0 < int(result['count']) <= LIMIT,
        'Review query translation or size',
    )
    require(
        int(result.get('retstart', -1)) == 0
        and len(ids) == len(set(ids)) == int(result['count'])
        and all(re.fullmatch('[1-9][0-9]*', v) for v in ids),
        'Invalid, truncated or duplicated PubMed identifiers',
    )


def collect(target, fetch=request):
    target = private(target)
    require(sha256(PLAN.read_bytes()).hexdigest() == DIGEST, 'Changed supplementary plan')
    target.mkdir(parents=True, exist_ok=False, mode=0o700)
    log = dict(
        plan_sha256=DIGEST,
        planned_utc=PLANNED,
        started_utc=now(),
        endpoint=ENDPOINT,
        retmax=LIMIT,
        queries={},
    )
    hits = defaultdict(list)
    for name, term in TERMS.items():
        start = now()
        output = fetch(
            ENDPOINT,
            dict(db='pubmed', term=term, retmax=LIMIT, retmode='json', tool='polis-public-bibliography'),
        )
        result = output['esearchresult']
        ids = result['idlist']
        validate_query(result, ids)
        log['queries'][name] = dict(
            term=term,
            translation=result['querytranslation'],
            reported=int(result['count']),
            sha256=hash_ids(ids),
            started_utc=start,
            finished_utc=now(),
        )
        for uid in ids:
            hits[uid].append(name)
    log.update(finished_utc=now(), distinct=len(hits))
    (target / 'pmids.csv').write_text(
        as_csv(RECORDS, (dict(pmid=uid, queries=hits[uid]) for uid in sorted(hits, key=int))),
        encoding='utf-8',
    )
    (target / 'run.json').write_text(json.dumps(log, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return verify(target)


def timestamp(x):
    v = datetime.fromisoformat(x.replace('Z', '+00:00'))
    require(x.endswith('Z') and v.tzinfo is not None, 'Expected UTC search time')
    return v


def verify(folder):
    log = json.loads((folder / 'run.json').read_text(encoding='utf-8'))
    require(
        log['endpoint'] == ENDPOINT
        and log['retmax'] == LIMIT
        and log['plan_sha256'] == sha256(PLAN.read_bytes()).hexdigest() == DIGEST
        and log['planned_utc'] == PLANNED
        and timestamp(PLANNED) <= timestamp(log['started_utc'])
        and log['queries'].keys() == TERMS.keys(),
        'Unexpected supplementary search provenance',
    )
    hits = b.rows(folder / 'pmids.csv', RECORDS)
    require(
        len(hits) == len({x['pmid'] for x in hits}) == log['distinct']
        and [r['pmid'] for r in hits] == sorted((r['pmid'] for r in hits), key=int),
        'Repeated, missing or unordered publications',
    )
    grouped = defaultdict(set)
    for record in hits:
        keys = record['queries'].split('|')
        require(
            keys == sorted(set(keys)) and set(keys) <= TERMS.keys(), 'Unknown or repeated supplementary route'
        )
        for name in keys:
            grouped[name].add(record['pmid'])
    previous = timestamp(log['started_utc'])
    for name, term in TERMS.items():
        item = log['queries'][name]
        validate_query(
            dict(querytranslation=item['translation'], count=item['reported'], retstart=0), grouped[name]
        )
        require(
            term == item['term'] and item['sha256'] == hash_ids(grouped[name]), 'Query or membership changed'
        )
        require(
            previous
            <= timestamp(item['started_utc'])
            <= timestamp(item['finished_utc'])
            <= timestamp(log['finished_utc']),
            'Inconsistent supplementary search dates',
        )
        previous = timestamp(item['finished_utc'])
    return log, {x['pmid']: x['queries'].split('|') for x in hits}


ARCHIVE = DATA / 'review/history/2026-12-26.19/supplemental'
RECOVERY = ('report_id', 'year', 'pathway', 'pmid', 'doi', 'url', 'vt1', 'vt2', 'found_by_query', 'sources')


def paired(folder=ARCHIVE):
    first, hits = verify(folder / 'first')
    second, again = verify(folder / 'repeat')
    require(timestamp(first['finished_utc']) <= timestamp(second['started_utc']), 'Expected a later capture')
    require(hits == again, 'Revise the recovery analysis for discordant captures')
    for name in TERMS:
        require(
            first['queries'][name]['translation'] == second['queries'][name]['translation'],
            'Changed query translation',
        )
    return first, second, hits


def recovery(missed, hits):
    rows = []
    for x in missed:
        require(x['combined'] == 'no', 'Only earlier misses belong in the diagnostic')
        keys = hits.get(x['pmid'], []) if x['pmid'] else []
        rows.append(
            {
                **{
                    field: x[field]
                    for field in ('report_id', 'year', 'pathway', 'pmid', 'doi', 'url', 'sources')
                },
                **{q: 'yes' if q in keys else 'no' for q in TERMS},
                'found_by_query': 'yes' if keys else 'no',
            }
        )
    return rows


def products(missed):
    from render import GENERATED, table

    first, second, hits = paired()
    rows = recovery(missed, hits)
    any_hit = sum(r['found_by_query'] == 'yes' for r in rows)
    base = '../data/review/history/2026-12-26.19/supplemental'
    route_table = []
    for label, q, r in [
        ('vt1 only', True, False),
        ('vt2 only', False, True),
        ('Both', True, True),
        ('Neither', False, False),
    ]:
        count = sum(('vt1' in names, 'vt2' in names) == (q, r) for names in hits.values()) if q or r else '—'
        matched = sum((row['vt1'] == 'yes', row['vt2'] == 'yes') == (q, r) for row in rows)
        route_table.append([label, count, matched])
    summary = [
        GENERATED + '# Follow-up after the external comparison',
        '[Original results](reference-coverage.md) · [Each earlier miss](reference-recovery.csv) · [Additional screen plan](../docs/supplementary-screen.md)',
        f'**Two searches designed after the comparison retrieved {any_hit} of {len(missed)} known misses by PMID.** The team already knew these reports. This diagnostic cannot validate the revised searches. The original result stays unchanged.',
        'Both queries concern vaccination. The remaining controlled infection reference has no confirmed PubMed identifier. No denominator here estimates coverage of controlled infection studies.',
        table(['Search', 'PMIDs in the search union', 'Earlier misses in category'], route_table),
        'The first search requires trial-related terms. The second requires terms related to immune response or timing. Both can retrieve papers outside scope. An identifier can occur in both searches. Neither search uses the earlier bibliography as a list of identifiers.',
        table(
            ['Publication search', 'First', 'Repeat', 'Identifier changes', 'Translation changes'],
            [[q, first['queries'][q]['reported'], second['queries'][q]['reported'], 0, 0] for q in TERMS],
        ),
        f'The two runs returned the same {len(hits):,} unique PMIDs. Each query fit within the PubMed retrieval limit. '
        f'The [first capture]({base}/first/run.json) and [second capture]({base}/repeat/run.json) retain full terms, translations, times and digests. '
        f'Compare [first membership]({base}/first/pmids.csv) with [repeat membership]({base}/repeat/pmids.csv).',
        f'Separately, importing the full [external source lists](../docs/reference-sources.md) brings all {len(missed)} earlier misses into consideration by construction. The repeat search and the imported lists cannot be counted as additional independent discoveries. Retrieval alone establishes neither eligibility nor public data availability.',
    ]
    return {
        'catalog/reference-recovery.md': '\n\n'.join(summary) + '\n',
        'catalog/reference-recovery.csv': as_csv(RECOVERY, rows),
    }


def compare(current, previous):
    """Report every changed route, even when the overall number of publications stays fixed."""
    result, ids = current
    other, earlier = previous
    differences = {}
    for name in TERMS:
        latest = {pmid for pmid in ids if name in ids[pmid]}
        before = {pmid for pmid in earlier if name in earlier[pmid]}
        differences[name] = dict(
            added=sorted(latest - before, key=int),
            removed=sorted(before - latest, key=int),
            translation=result['queries'][name]['translation'] != other['queries'][name]['translation'],
        )
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--compare', type=Path)
    args = parser.parse_args()
    result, ids = verify(args.folder) if args.verify else collect(args.folder)
    print(
        result['started_utc'],
        result['finished_utc'],
        [(q, r['reported']) for q, r in result['queries'].items()],
        len(ids),
        'unique',
    )
    if args.compare:
        changes = compare((result, ids), verify(args.compare))
        for name, values in changes.items():
            print(
                name,
                len(values['added']),
                'added',
                len(values['removed']),
                'removed',
                int(values['translation']),
                'translation changes',
            )
        if any(any(row.values()) for row in changes.values()):
            print('Review the changed searches before promotion.')
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
