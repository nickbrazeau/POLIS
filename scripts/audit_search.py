#!/usr/bin/env python3
"""Reproduce the December amendments and score the public development list offline."""

from collections import Counter
import csv
from datetime import datetime
import json
import sys

from catalog import DATA, indexed, read_table, require, validate_run
from recheck_searches import check_grouping
from refresh import flatten

HISTORY = DATA / 'review/history'
ORIGINAL = HISTORY / '2026-12-22.1'
AMENDMENT = HISTORY / '2026-12-22.2'
GROUPED = {'pm5', 'pm6', 'ct12', 'dc2', 'dc7', 'dc11'}


def apply_changes(previous, changes):
    """Refuse to replay a delta over the wrong search, including on membership-only edits."""
    current = dict(previous)
    seen = set()
    for row in changes:
        pair = (row['database'], row['identifier'])
        require(pair not in seen, 'Duplicate search change')
        seen.add(pair)
        before = set(row['old_query_ids'].split('|')) if row['old_query_ids'] else set()
        after = set(row['new_query_ids'].split('|')) if row['new_query_ids'] else set()
        expected = 'added' if not before else 'removed' if not after else 'query membership changed'
        require(
            before != after and row['change'] == expected and current.get(pair, set()) == before,
            'Search history does not match the input',
        )
        if after:
            current[pair] = after
        else:
            del current[pair]
    return current


def verify_history():
    original = read_table(ORIGINAL / 'queries.csv')
    prior_hits = read_table(ORIGINAL / 'hits.csv')
    base = json.loads((ORIGINAL / 'run.json').read_text())
    snapshot = json.loads((ORIGINAL / 'snapshot.json').read_text())
    validate_run(
        dict(queries=original, hits=prior_hits, snapshot=snapshot, search_run=base), historical=True
    )
    old = flatten(prior_hits)
    after = apply_changes(old, read_table(ORIGINAL / 'to-2026-12-22.2.csv'))
    edits = indexed(read_table(ORIGINAL / 'strategy-to-2026-12-22.2.csv'), 'query_id')
    require(set(edits) == GROUPED, 'Unexpected strategy differences')
    updated = []
    for query in original:
        qid = query['query_id']
        text = query['query']
        if qid in GROUPED:
            edit = edits[qid]
            require(
                edit['change'] == 'edited' and edit['old_query'] == text, 'Incorrect strategy parent'
            )
            new = edit['new_query']
            strip_groups = str.maketrans('', '', '()')
            require(
                text.translate(strip_groups) == new.translate(strip_groups),
                'Amendment changed search vocabulary',
            )
            try:
                check_grouping(text)
            except ValueError:
                pass
            else:
                raise ValueError(f'{qid} no longer exposes the baseline grouping ambiguity')
            text = new
        check_grouping(text)
        updated.append({**query, 'query': text, 'hits': sum(qid in q for q in after.values())})
    replay = json.loads((AMENDMENT / 'replication.json').read_text())
    hits = [
        dict(database=db, identifier=key, query_ids=sorted(qids))
        for (db, key), qids in sorted(after.items())
    ]
    validate_run(dict(queries=updated, hits=hits, snapshot=snapshot, search_run=replay))
    first_capture = AMENDMENT / 'run.json'
    if not first_capture.is_file():
        first_capture = DATA / 'review/run.json'
    first = json.loads(first_capture.read_text())
    require(base['finished_utc'] <= first['started_utc'], 'Reversed run dates')
    validate_run(dict(queries=updated, hits=hits, snapshot=snapshot, search_run=first))
    compare_runs(first, replay)
    return (original, old), (updated, after)


def compare_runs(first, replay):
    """A no-change repeat must match every recorded query field except timestamps."""
    for item in (first, replay):
        require(item['complete'] is True, 'Incomplete replication')
    require(
        datetime.fromisoformat(first['finished_utc'].replace('Z', '+00:00'))
        <= datetime.fromisoformat(replay['started_utc'].replace('Z', '+00:00')),
        'Replication must follow the initial capture',
    )
    require(set(first['queries']) == set(replay['queries']), 'Query sets differ')
    for qid, q in first['queries'].items():

        def signature(record):
            return {k: v for k, v in record.items() if k not in ('started_utc', 'finished_utc')}

        require(signature(q) == signature(replay['queries'][qid]), f'{qid} replication differs')


def verify_vaccine_search(previous):
    """Replay the scope amendment separately from the original validation experiment."""
    directory = DATA / 'review'
    version = '2026-12-23.1'
    history = HISTORY / version
    parent_queries, parent_hits = previous
    changes = read_table(AMENDMENT / ('to-' + version + '.csv'))
    strategy = read_table(AMENDMENT / ('strategy-to-' + version + '.csv'))
    edits = indexed(strategy, 'query_id')
    additions = {'vp1': 'PubMed', 'vp2': 'PubMed', 'vg1': 'GEO DataSets', 'vc1': 'ClinicalTrials.gov'}
    previous_ids = set(indexed(parent_queries, 'query_id'))
    require(set(edits) == set(additions) and not previous_ids.intersection(edits),
            'Unexpected change to the vaccine search')
    terms = list(parent_queries)
    for qid, db in additions.items():
        delta = edits[qid]
        require(delta['change'] == 'added' and not delta['old_query'] and delta['new_query'],
                f'{qid} incorrect vaccine strategy')
        terms.append(dict(query_id=qid, database=db, purpose='vaccine discovery', query=delta['new_query']))
    after = apply_changes(parent_hits, changes)
    counts = Counter(q for values in after.values() for q in values)
    queries = [{**r, 'hits': counts[r['query_id']]} for r in terms]
    databases = {r['query_id']: r['database'] for r in queries}
    hits = []
    for (db, key), qids in sorted(after.items()):
        require(all(databases.get(qid) == db for qid in qids), 'Wrong database in search history')
        hits.append(dict(database=db, identifier=key, query_ids=sorted(qids)))

    # On a future update the prior run moves into history. Its queries and hits
    # can still be reconstructed from the dated changes, independent of the new search.
    snapshot = json.loads((directory / 'snapshot.json').read_text())
    if snapshot.get('search_version', snapshot['version']) == version:
        require(indexed(queries, 'query_id') == indexed(read_table(directory / 'queries.csv'), 'query_id'),
                'Vaccine strategies differ from the active edition')
        require(after == flatten(read_table(directory / 'hits.csv')), 'Vaccine search changes disagree')
        current = json.loads((directory / 'run.json').read_text())
    else:
        current = None
    first = json.loads((history / 'run.json').read_text())
    replay = json.loads((history / 'replication.json').read_text())
    for run in (first, replay):
        validate_run(dict(queries=queries, hits=hits, snapshot={'reviewed_utc': version[:10]}, search_run=run))
    compare_runs(first, replay)
    if current is not None:
        validate_run(dict(queries=queries, hits=hits, snapshot=snapshot, search_run=current))
        if current != first:
            compare_runs(replay, current)
    return queries, after


def coverage(queries, hits, items):
    """Measure known-item retrieval only. No eligibility or sensitivity estimate."""
    discovery = {
        r['query_id'] for r in queries if r['database'] == 'PubMed' and r['purpose'] == 'discovery'
    }
    results = Counter()
    for row in indexed(items, 'pmid').values():
        year = row['year']
        era = 'before 1990' if year < 1990 else '1990–2009' if year < 2010 else '2010 onward'
        routes = hits.get(('PubMed', row['pmid']), set())
        for label in (era, 'overall'):
            results[label, 'n'] += 1
            results[label, 'discovery'] += int(bool(routes & discovery))
            results[label, 'any'] += int(bool(routes))
    return [
        (era, results[era, 'n'], results[era, 'discovery'], results[era, 'any'])
        for era in ('before 1990', '1990–2009', '2010 onward', 'overall')
    ]


def main():
    before, after = verify_history()
    queries, current = verify_vaccine_search(after)
    print('Reproduced vaccine amendment and replication.', len(queries), 'queries and',
          len(current), 'identifiers.', file=sys.stderr)
    items = read_table(AMENDMENT / 'development-items.csv')
    output = csv.writer(sys.stdout, lineterminator='\n')
    output.writerow(['strategy', 'publication_era', 'development_pmids', 'discovery', 'all_pubmed'])
    for name, version in [('initial', before), ('grouped', after)]:
        for record in coverage(*version, items):
            output.writerow([name, *record])
    print('Development list only. No eligibility or independent recall estimate.', file=sys.stderr)


if __name__ == '__main__':
    main()
