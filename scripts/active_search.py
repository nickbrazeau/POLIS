"""Default search for updates. The original screening ledger keeps its own 46-query history."""

from collections import Counter
from hashlib import sha256
import json
import re

from audit_search import compare_runs
import benchmark
from catalog import DATA, ROOT, indexed, read_table, require, validate_run
from refresh import flatten
import supplementary_search

BASE = DATA / 'review/history/2026-12-26.29'
SEARCH = BASE / 'search'
PANEL = BASE / 'validation'
LOCK = 'e37fbe7526a72ed4af47b20ebac408b368712420913715b73af2fa099e96dc9b'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def document(path):
    return json.loads(path.read_text(encoding='utf-8'))


def verify_plan():
    """Verify definitions and instructions before opening any hits."""
    path = PANEL / 'strategy-lock.json'
    require(digest(path) == LOCK, 'Changed expanded search lock')
    lock = document(path)
    for name, expected in lock['inputs'].items():
        require(digest(ROOT / name) == expected, f'Changed input to expanded search plan: {name}')
    plan = document(PANEL / 'plan.json')
    require(plan['strategy_sha256'] == lock['strategy_sha256'], 'Conflicting strategy digests')
    return lock, plan


def definitions():
    """No hit counts, panel identifiers or screening outcomes are used to choose terms."""
    queries = read_table(DATA / 'review/queries.csv')
    for key, term in supplementary_search.TERMS.items():
        queries.append(
            dict(query_id=key, database='PubMed', query=term, hits=0, purpose='vaccine discovery')
        )
    benchmark.check_strategy(verify_plan()[1], queries)
    return queries


def validate_membership(queries, hits):
    by_id = indexed(queries, 'query_id')
    require(len(flatten(hits)) == len(hits), 'Repeated database identifier in expanded search')
    counts = Counter()
    for item in hits:
        db, uid, routes = item['database'], item['identifier'], item['query_ids']
        require(
            uid
            and (db != 'PubMed' or re.fullmatch('[1-9][0-9]*', uid))
            and routes
            and len(routes) == len(set(routes))
            and all(q in by_id and by_id[q]['database'] == db for q in routes),
            'Missing, repeated or misassigned expanded search route',
        )
        counts.update(routes)
    require(all(counts[k] == q['hits'] for k, q in by_id.items()), 'Expanded search count mismatch')


def load(folder=SEARCH):
    """Verify both complete captures against one lossless table of per-query memberships."""
    lock, plan = verify_plan()
    queries = read_table(
        folder / 'queries.csv', columns=['query_id', 'database', 'query', 'hits', 'purpose']
    )
    benchmark.check_strategy(plan, queries)
    benchmark.check_strategy(plan, definitions())
    hits = read_table(folder / 'hits.csv', columns=['database', 'identifier', 'query_ids'])
    validate_membership(queries, hits)
    snapshot = document(DATA / 'review/snapshot.json')
    first, repeat = (document(folder / name) for name in ('run.json', 'replication.json'))
    for run in (first, repeat):
        require(
            lock['planned_utc'] <= run['started_utc']
            and run['finished_utc'][:10] == plan['index_cutoff']
            and plan['scope_version'] == snapshot['scope_version'],
            'Expanded search does not match the locked date or scope',
        )
        validate_run(dict(queries=queries, hits=hits, snapshot=snapshot, search_run=run))
    compare_runs(first, repeat)
    return dict(queries=queries, hits=hits, search_run=first, snapshot=snapshot)


def verify_transition(original, active):
    """Prove the new default keeps every old route and adds the full broader screen."""
    expected = flatten(original['hits'])
    first, _, additions = supplementary_search.paired()
    for pmid, query_ids in additions.items():
        expected.setdefault(('PubMed', pmid), set()).update(query_ids)
    require(expected == flatten(active['hits']), 'Expanded search has different records or memberships')
    for manifest in (original['search_run'], first):
        for name, route in manifest['queries'].items():
            require(
                route.get('translation') == active['search_run']['queries'][name].get('translation'),
                f'Changed search translation for {name}',
            )
