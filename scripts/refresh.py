#!/usr/bin/env python3
"""Rerun the public searches into a NEW directory. Never edit the reviewed tables."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

from catalog import catalog, read_table, indexed, require
from recheck_searches import check_grouping, search, NCBI, TRIALS, EBI, DATACITE, ENTREZ

ENDPOINT = {
    **{name: NCBI + 'esearch.fcgi?db=' + code for name, code in ENTREZ.items()},
    'ClinicalTrials.gov': TRIALS,
    'ArrayExpress': EBI + 'biostudies/api/v1/ArrayExpress/search',
    'PRIDE': EBI + 'pride/ws/archive/v2/search/projects',
    'DataCite': DATACITE,
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def digest(items):
    """Canonical digest of an ordered JSON array, encoded as UTF-8 without whitespace."""
    return sha256(
        json.dumps(list(items), ensure_ascii=False, separators=(',', ':')).encode()
    ).hexdigest()


def signature(q, ids):
    return {
        'database': q['database'],
        'endpoint': ENDPOINT[q['database']],
        'purpose': q['purpose'],
        'query_sha256': digest([q['database'], q['query']]),
        'hits': len(ids),
        'identifiers_sha256': digest(sorted(ids)),
    }


def write_csv(path, names, rows):
    with path.open('x', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=names, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def flatten(hits):
    return {(h['database'], h['identifier']): set(h['query_ids']) for h in hits}


def strategy_changes(before, after, old_run, new_run):
    old = indexed(before, 'query_id')
    new = indexed(after, 'query_id')
    for key in sorted(set(old) | set(new)):
        if key not in new:
            change = 'removed'
        elif key not in old:
            change = 'added'
        elif any(new[key][k] != old[key][k] for k in ('database', 'query', 'purpose')):
            change = 'edited'
        elif old_run and old_run['queries'][key].get('translation') != new_run['queries'][key].get(
            'translation'
        ):
            change = 'translation changed'
        else:
            continue
        yield dict(
            query_id=key,
            change=change,
            old_query=old.get(key, {}).get('query'),
            new_query=new.get(key, {}).get('query'),
        )


def capture(queries, previous, destination, *, fetch=None, clock=now, baseline=None, old_run=None):
    """Fail closed on incomplete searches. A failed run cannot produce replacement tables."""
    indexed(queries, 'query_id')
    require(bool(queries), 'Empty query list')
    for q in queries:
        require(
            set(q) == {'query_id', 'database', 'query', 'hits', 'purpose'}
            and q['database'] in ENDPOINT
            and q['query']
            and q['purpose'],
            'Invalid query table',
        )
        try:
            check_grouping(q['query'])
        except ValueError as error:
            raise ValueError(f"{q['query_id']}: {error}") from error
    destination.mkdir(parents=True, exist_ok=False)
    run = {'started_utc': clock(), 'queries': {}, 'complete': False}
    old = flatten(previous)
    fresh = defaultdict(list)
    counts = []
    failed = []
    for q in queries:
        qid = q['query_id']
        start = clock()
        try:
            details = {}
            ids = search(q, details) if fetch is None else fetch(q)
            require(
                isinstance(ids, set)
                and all(
                    isinstance(k, str)
                    and k.strip()
                    and k == k.strip()
                    and not any(c in k for c in '\r\n|')
                    for k in ids
                ),
                'Invalid identifier set',
            )
            run['queries'][qid] = {
                **signature(q, ids),
                **details,
                'started_utc': start,
                'finished_utc': clock(),
            }
            counts.append({**q, 'hits': len(ids)})
            for key in ids:
                fresh[q['database'], key].append(qid)
            print(qid, q['database'], len(ids), flush=True)
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as error:
            failed.append(qid)
            run['queries'][qid] = {
                'started_utc': start,
                'finished_utc': clock(),
                'error': type(error).__name__,
            }
            print(f'{qid} failed ({error})', file=sys.stderr, flush=True)
    run.update(complete=not failed, finished_utc=clock())
    (destination / 'run.json').write_text(
        json.dumps(run, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    if failed:
        print('Incomplete search. No replacement tables. Retry into a new directory.', file=sys.stderr)
        return 2
    write_csv(destination / 'queries.csv', list(queries[0]), counts)
    hits = [dict(database=db, identifier=k, query_ids='|'.join(fresh[db, k])) for db, k in sorted(fresh)]
    write_csv(destination / 'hits.csv', ['database', 'identifier', 'query_ids'], hits)
    changes = []
    for pair in sorted(old.keys() | fresh.keys()):
        before = old.get(pair, set())
        after = set(fresh.get(pair, []))
        if before == after:
            continue
        label = 'added' if not before else 'removed' if not after else 'query membership changed'
        changes.append(
            dict(
                database=pair[0],
                identifier=pair[1],
                change=label,
                old_query_ids='|'.join(sorted(before)),
                new_query_ids='|'.join(sorted(after)),
            )
        )
    write_csv(
        destination / 'changes.csv',
        ['database', 'identifier', 'change', 'old_query_ids', 'new_query_ids'],
        changes,
    )
    edits = list(strategy_changes(queries if baseline is None else baseline, queries, old_run, run))
    write_csv(
        destination / 'strategy_changes.csv', ['query_id', 'change', 'old_query', 'new_query'], edits
    )
    print(
        f'{len(hits)} identifiers within databases. {len(changes)} record changes and '
        f'{len(edits)} search changes. Review before promotion.'
    )
    return int(bool(changes or edits))


def main():
    from active_search import load

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        'destination', type=Path, help='Use a new working directory outside the release files'
    )
    parser.add_argument(
        '--queries',
        type=Path,
        help='Optional edited query table for a protocol amendment',
    )
    parser.add_argument(
        '--original', action='store_true', help='Use the archived 46-query screening baseline'
    )
    args = parser.parse_args()
    try:
        baseline = catalog() if args.original else load()
        return capture(
            read_table(args.queries) if args.queries else baseline['queries'],
            baseline['hits'],
            args.destination,
            baseline=baseline['queries'],
            old_run=baseline['search_run'],
        )
    except (OSError, ValueError) as err:
        parser.error(str(err))


if __name__ == '__main__':
    raise SystemExit(main())
