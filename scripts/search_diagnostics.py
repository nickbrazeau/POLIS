"""Check published search clauses on already scored vaccination reports. Never a discovery route."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import active_search as active
from catalog import require
import expanded_review
from materials import private
import reference_review
import recheck_searches
import supplementary_search as broad

BASE = active.BASE / 'diagnostics'
BATCH = 40


def clauses(queries):
    """Decompose the exact archived expressions, keeping both full queries as controls."""
    terms = {row['query_id']: row['query'] for row in queries}
    original = terms['vp1'].removesuffix(' ' + broad.PERSON)
    influenza, vaccine, design, timing = original.split(' AND ')
    title = influenza + ' AND ' + vaccine
    require(terms['vp2'].startswith(title + ' AND '), 'Review the vaccine title clauses')
    items = dict(
        control='',
        title=title,
        design=design,
        timing=timing,
        vp1_without_timing=title + ' AND ' + design + ' ' + broad.PERSON,
        topic=broad.VACCINE,
        trial=terms['vt1'].removeprefix(broad.VACCINE + ' AND ').removesuffix(' ' + broad.PERSON),
        response=terms['vt2'].removeprefix(broad.VACCINE + ' AND ').removesuffix(' ' + broad.PERSON),
        animal_only=broad.PERSON.removeprefix('NOT '),
    )
    items.update((key, terms[key]) for key in ('vp1', 'vp2', 'vt1', 'vt2'))
    return items


def identifiers():
    ids = []
    for sample in (reference_review.verify(), expanded_review.verify()):
        ids.extend(
            r['pmid']
            for r in sample['eligible']
            if r['reason'].startswith('V') and r['pubmed_indexed'] == 'yes'
        )
    require(ids and all(ids) and len(set(ids)) == len(ids), 'Missing or shared vaccine benchmark PMID')
    return sorted(ids, key=int)


def query(group, part):
    term = '(' + ' OR '.join(k + '[pmid]' for k in group) + ')'
    return term + (' AND (' + part + ')' if part else '')


def collect(folder):
    """Each query is explicitly restricted to known PMIDs and runs after the fresh panel is locked."""
    folder = private(folder)
    ids = identifiers()
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    log = dict(endpoint=broad.ENDPOINT, started_utc=broad.now(), batch_size=BATCH, results={})
    for label, part in clauses(active.definitions()).items():
        results = log['results'][label] = []
        for start in range(0, len(ids), BATCH):
            term = query(ids[start : start + BATCH], part)
            metadata = {}
            found = recheck_searches.ncbi('pubmed', term, metadata, allow_empty_diagnostic=True)
            results.append(
                dict(term=term, **metadata, pmids=sorted(found, key=int), finished_utc=broad.now())
            )
        print(label, sum(len(x['pmids']) for x in results), flush=True)
    log.update(finished_utc=broad.now())
    (folder / 'clauses.json').write_text(
        json.dumps(log, indent=2, ensure_ascii=False) + '\n', encoding='utf-8'
    )
    return verify(folder)


def verify(folder=BASE):
    ids = identifiers()
    data = active.load()
    items = clauses(data['queries'])
    lock = active.document(active.PANEL / 'freeze.json')
    log = active.document(folder / 'clauses.json')
    time = reference_review.read_time(log['started_utc'])
    end = reference_review.read_time(log['finished_utc'])
    require(
        reference_review.read_time(lock['locked_utc']) <= time <= end
        and log['endpoint'] == broad.ENDPOINT
        and log['batch_size'] == BATCH
        and log['results'].keys() == items.keys(),
        'Invalid post-scoring diagnostic',
    )
    sets = {}
    groups = [ids[start : start + BATCH] for start in range(0, len(ids), BATCH)]
    for label, part in items.items():
        results = log['results'][label]
        require(len(results) == len(groups), 'Incomplete diagnostic groups')
        sets[label] = set()
        for group, row in zip(groups, results):
            finish = reference_review.read_time(row['finished_utc'])
            found = row['pmids']
            require(
                time <= finish <= end
                and row['term'] == query(group, part)
                and row['translation']
                and set(found) <= set(group)
                and found == sorted(set(found), key=int),
                'Changed diagnostic query, chronology or identifiers',
            )
            if 'empty_message' in row:
                require(
                    not found and row['empty_message'] == 'No items found.', 'Wrong empty result message'
                )
            time = finish
            sets[label].update(found)
    require(sets['control'] == set(ids), 'Diagnostic missed control identifiers')
    for label in ('vp1', 'vp2', 'vt1', 'vt2'):
        captured = {r['identifier'] for r in data['hits'] if label in r['query_ids']}
        require(captured & set(ids) == sets[label], 'Diagnostic differs from search for ' + label)
    require(
        sets['vp1_without_timing'] == (sets['title'] & sets['design']) - sets['animal_only']
        and sets['vp1'] == sets['vp1_without_timing'] & sets['timing']
        and sets['vt1'] == (sets['topic'] & sets['trial']) - sets['animal_only']
        and sets['vt2'] == (sets['topic'] & sets['response']) - sets['animal_only'],
        'Search clauses do not reproduce full query memberships',
    )
    return sets


def workload_terms(queries):
    """Rebuild the four post-score count requests. No identifier lists enter these queries."""
    union = ' OR '.join('(' + q['query'] + ')' for q in queries if q['database'] == 'PubMed')
    current = '(' + union + ')'
    topic = '(' + broad.VACCINE + ' ' + broad.PERSON + ')'
    return dict(
        current=current, topic=topic, shared=current + ' AND ' + topic, additional=topic + ' NOT ' + current
    )


def workload(current, folder=BASE):
    """Validate the two count-only runs without using them as evidence of capture."""
    record = active.document(folder / 'workload.json')
    terms = workload_terms(current['queries'])
    require(
        record['endpoint'] == broad.ENDPOINT
        and record['method'] == 'POST'
        and record['retmax'] == 0
        and len(record['checks']) == 2,
        'Expected two count-only workload checks',
    )
    start = reference_review.read_time(active.document(active.PANEL / 'freeze.json')['locked_utc'])
    first, repeat = record['checks']
    for check in (first, repeat):
        require(check.keys() == terms.keys(), 'Incomplete workload check')
        for label, term in terms.items():
            item = check[label]
            require(
                type(item['count']) is int
                and item['count'] >= 0
                and item['query_sha256'] == sha256(term.encode()).hexdigest()
                and reference_review.sha(item['response_sha256'])
                and reference_review.sha(item['translation_sha256'])
                and start <= reference_review.read_time(item['finished_utc'])
                and all(item[k] == first[label][k] for k in ('count', 'translation_sha256')),
                'Changed or invalid workload check',
            )
    counts = {k: r['count'] for k, r in first.items()}
    require(
        max(r['finished_utc'] for r in first.values()) <= min(r['finished_utc'] for r in repeat.values())
        and counts['current'] == sum(h['database'] == 'PubMed' for h in current['hits'])
        and counts['shared'] <= counts['current']
        and counts['topic'] == counts['shared'] + counts['additional'],
        'Unreconciled workload',
    )
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--collect', type=Path, help='Run a live, restricted check into a new private folder'
    )
    parser.add_argument(
        '--workload-terms', action='store_true', help='Print expressions for count-only POSTs'
    )
    args = parser.parse_args()
    if args.workload_terms:
        print(json.dumps(workload_terms(active.load()['queries']), indent=2))
        return
    checks = collect(args.collect) if args.collect else verify()
    if not args.collect:
        print('Verified count-only workload', workload(active.load()))
    print(
        'Verified against the four original and expanded vaccination queries.',
        len(checks['control']),
        'reports.',
    )


if __name__ == '__main__':
    main()
