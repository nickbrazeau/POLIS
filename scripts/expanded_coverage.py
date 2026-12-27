"""Score a locked fresh panel and rerun the known reports against the routine search."""

import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import active_search as active
import benchmark as b
from catalog import catalog, indexed, require
import expanded_review as sample
from materials import private
import reference_coverage as previous
import screening
import supplementary_records
import supplementary_review

PUBLISHED = active.BASE / 'evaluation'
RUNS = ('known-expanded', 'fresh-original', 'fresh-expanded')
ROUTING = ('database', 'identifier', 'query_ids', 'ledger', 'screening_key', 'stage', 'decision')
FIELDS = (
    'report_id',
    'family',
    'year',
    'era',
    'pathway',
    'sources',
    'pmid',
    'doi',
    'url',
    'indexed',
    'original_discovery',
    'original_all_pubmed',
    'original_combined',
    'discovery',
    'all_pubmed',
    'combined',
    'change',
    'query_ids',
    'supplementary',
    'occurrences',
    'in_frame',
    'screening_keys',
    'screening_stage',
    'screening_decision',
    'screening_reason',
    'screening_status',
    'positive_screen',
    'follow_up',
)
GROUPS = (
    'panel',
    'group',
    'measure',
    'denominator',
    'original',
    'expanded',
    'original_pct',
    'expanded_pct',
    'original_lower_95_pct',
    'original_upper_95_pct',
    'lower_95_pct',
    'upper_95_pct',
    'goal_pct',
    'result',
)
OVERLAP = (
    'report_id',
    'family_id',
    'year',
    'pmid',
    'doi',
    'benchmark_decision',
    'benchmark_code',
    'in_frame',
    'screening_keys',
    'screening_stage',
    'screening_decision',
    'screening_reason',
    'screening_status',
    'positive_screen',
    'same_additional_packet',
)


def score(capture, panel, events, edition):
    """A cross-comparison keeps the actual strategy digest and the actual fixed panel digest."""
    plan = panel['plan']
    run = capture['search_run']
    require(
        run['finished_utc'][:10] == plan['index_cutoff']
        and capture['snapshot']['scope_version'] == plan['scope_version'],
        'Scoring on a different date or scope',
    )
    result = b.evaluate(
        capture,
        panel['eligible'],
        events,
        set(plan['supplementary_methods']),
        date.fromisoformat(plan['index_cutoff']),
    )
    require(result['routes_complete'], 'Auxiliary occurrence list is incomplete')
    result.update(
        edition=edition,
        reference_digest=panel['lock']['reference_digest'],
        strategy_sha256=b.strategy_hash(capture['queries']),
        excluded=panel['excluded'],
        event_digest=sha256(screening.as_csv(b.EVENTS, events).encode()).hexdigest(),
        search_digest=sha256(json.dumps(run, sort_keys=True).encode()).hexdigest(),
    )
    return result


def comparisons(d, queue):
    # No matching against the new bibliography until both external freezes verify.
    fresh = sample.verify()
    known, baseline, events, _ = previous.replay(d, queue)
    current = active.load()
    active.verify_transition(d, current)
    b.check_strategy(fresh['plan'], current['queries'])
    require(
        fresh['plan']['supplementary_methods'] == known['plan']['supplementary_methods'],
        'Auxiliary routes changed between tests',
    )
    runs = {
        'known-expanded': score(current, known, events, active.BASE.name),
        'fresh-original': score(d, fresh, events, active.BASE.name),
        'fresh-expanded': score(current, fresh, events, active.BASE.name),
    }
    require(
        all(r['event_digest'] == baseline['event_digest'] for r in runs.values()),
        'Supplementary retrieval changed',
    )
    return fresh, known, current, baseline, runs, events


def export(folder, d, queue):
    """Write both the cross-comparisons and a standalone replay for the normal scorer."""
    folder = private(folder)
    fresh, _, _, _, runs, events = comparisons(d, queue)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in b.INPUTS:
        (folder / name).write_bytes((active.PANEL / name).read_bytes())
    (folder / 'events.csv').write_text(screening.as_csv(b.EVENTS, events), encoding='utf-8')
    for name, result in runs.items():
        (folder / (name + '.json')).write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
        )
    return fresh['lock']['reference_digest']


def screen_index(d, queue, additional):
    """Exact publication matches only. Preserve each stage and never import the new reference votes."""
    keys = previous.screening_index(d, queue)
    decisions = {screening.record_key(r): (r['stage'], r['status'], r['reason']) for r in queue}
    for row in additional:
        if row['category'] == 'main':
            continue
        key = ('Additional', row['file_id'])
        require(
            key[1] and key not in decisions and row['decision'] in ('eligible', 'exclude', 'unclear'),
            'Missing or repeated additional screening decision',
        )
        stage = 'first panel reused' if row['category'] == 'panel' else 'additional pair'
        if not row['queries']:
            stage += ' (bibliography only)'
        decisions[key] = (stage, row['decision'], row['code'])
        for token in b.identifiers(row):
            keys[token].add(key)
    pmids = defaultdict(set)
    for (namespace, uid), records in keys.items():
        if namespace == 'pmid':
            for key in records:
                pmids[key].add(uid)
    return keys, decisions, pmids


def routing(current, queue, additional):
    """Join every routine hit to its actual decision without counting overlapping routes twice."""
    main = {screening.record_key(r): r for r in queue}
    papers = indexed([r for r in additional if r['pmid']], 'pmid')
    for hit in current['hits']:
        db, uid = screening.record_key(hit)
        broad = {q for q in hit['query_ids'] if q in ('vt1', 'vt2')}
        if broad:
            require(
                db == 'PubMed' and uid in papers and set(papers[uid]['queries']) == broad,
                'Broader search differs from the additional screen',
            )
        if (db, uid) in main:
            row = main[db, uid]
            yield dict(**hit, ledger='main', screening_key=uid, stage=row['stage'], decision=row['status'])
        else:
            require(
                broad and papers[uid]['category'] in ('pair', 'panel') and papers[uid]['decision'],
                'Active search hit missing from both review ledgers',
            )
            row = papers[uid]
            yield dict(
                **hit,
                ledger='additional',
                screening_key=row['file_id'],
                stage=row['category'],
                decision=row['decision'],
            )


def match_screen(tokens, screens):
    keys, decisions, pmids = screens
    seen = sorted(set().union(*(keys.get(key, set()) for key in tokens)))
    linked = {value for field, value in tokens if field == 'pmid'}
    linked.update(uid for key in seen for uid in pmids.get(key, ()))
    require(len(linked) <= 1, 'Conflicting PMIDs in screening for a single publication')
    stages = [decisions[key][0] for key in seen]
    raw = [decisions[key][1] for key in seen]
    outcomes = [value for stage, value in zip(stages, raw) if not stage.startswith('first panel reused')]
    if not seen:
        status = 'absent'
    elif not outcomes:
        status = 'reused'
    elif any(value in ('include', 'eligible') for value in outcomes):
        status = 'positive'
    elif all(value == 'exclude' for value in outcomes):
        status = 'negative'
    elif 'unclear' in outcomes:
        status = 'unclear'
    elif 'unavailable' in outcomes:
        status = 'unavailable'
    else:
        status = 'pending'
    return dict(
        in_frame=previous.truth(bool(seen)),
        screening_keys=[' '.join(k) for k in seen],
        screening_stage=stages,
        screening_decision=raw,
        screening_reason=[decisions[key][2] for key in seen],
        screening_status=status,
        positive_screen={'positive': 'yes', 'negative': 'no'}.get(status, ''),
    )


def screening_overlap(fresh, screens):
    """After locking, identify previous reviews of all selected papers, including unclear reports."""
    packets = {
        r['report_id']: r['passage_sha256']
        for r in b.rows(supplementary_records.BASE / 'files.csv', supplementary_records.FILES)
    }
    for r in fresh['panel']:
        seen = match_screen(b.identifiers(r), screens)
        require(
            not any(
                stage.startswith('first panel reused') or 'bibliography only' in stage
                for stage in seen['screening_stage']
            ),
            'Earlier reference material linked to a fresh publication',
        )
        digests = [
            packets[key.removeprefix('Additional ')]
            for key in seen['screening_keys']
            if key.startswith('Additional ')
        ]
        key = r['report_id']
        yield dict(
            report_id=key,
            family_id=r['family_id'],
            year=r['year'],
            pmid=r['pmid'],
            doi=r['doi'],
            benchmark_decision=r['resolution'] or r['vote_a'],
            benchmark_code=r['reason'][0],
            **seen,
            same_additional_packet=previous.truth(fresh['files'][key]['passage_sha256'] in digests)
            if digests
            else '',
        )


def trace(eligible, before, after, events, screens, *, tracing=False):
    """Attribute each change to actual search routes while keeping screening downstream."""
    old = indexed(before['by_report'], 'report_id')
    new = indexed(after['by_report'], 'report_id')
    require(old.keys() == new.keys() == {r['report_id'] for r in eligible}, 'Panel denominator changed')
    routes = defaultdict(set)
    required = {token for row in eligible for token in b.identifiers(row)}
    for event in events:
        for token in b.identifiers(event) & required:
            routes[token].add((event['method'], event['locator']))
    results = []
    for row in eligible:
        key = row['report_id']
        a, z = old[key], new[key]
        tokens = b.identifiers(row)
        provenance = sorted(set().union(*(routes[token] for token in tokens)))
        aux = sorted({method for method, _ in provenance})
        query_ids = [name for name in z['routes'] if name not in b.METHODS]
        if tracing:
            # The two PubMed captures are identical. Only new citation events can add a route.
            changed = set(z['routes']) - set(a['routes'])
            valid = (set(a['routes']) <= set(z['routes']) and changed <= {'backward','forward'}
                     and all(z[k] == a[k] for k in ('discovery','all_pubmed')))
        else:
            valid = set(a['routes']) == set(z['routes']) - {'vt1', 'vt2'}
        require(
            z['family'] == a['family'] == row['family_id']
            and z['indexed'] == a['indexed'] == row['pubmed_indexed']
            and aux == [name for name in z['routes'] if name in b.METHODS]
            and valid
            and z['combined'] == bool(query_ids or aux),
            'Unexplained difference in route, publication or family',
        )
        seen = match_screen(tokens, screens)
        change = 'retained' if a['combined'] else 'added' if z['combined'] else 'missed'
        if not z['combined']:
            action = 'Check missed report' if seen['in_frame'] == 'no' else 'Review route gap'
        elif seen['in_frame'] == 'no':
            action = 'Check screening coverage'
        elif seen['screening_status'] == 'reused':
            action = 'Prior panel decision'
        elif seen['screening_status'] == 'negative':
            action = 'Reconcile eligibility'
        elif seen['screening_status'] != 'positive':
            action = 'Check unresolved evidence'
        else:
            action = ''
        results.append(
            dict(
                report_id=key,
                family=z['family'],
                year=row['year'],
                era=z['era'],
                pathway=previous.PATHS[row['reason'][0]],
                sources=row['frame_source'],
                pmid=row['pmid'],
                doi=row['doi'],
                url=row['evidence_url'],
                indexed=z['indexed'],
                **{'original_' + k: previous.truth(a[k]) for k in ('discovery', 'all_pubmed', 'combined')},
                **{k: previous.truth(z[k]) for k in ('discovery', 'all_pubmed', 'combined')},
                change=change,
                query_ids=query_ids,
                supplementary=aux,
                occurrences=[p for _, p in provenance],
                **seen,
                follow_up=action,
            )
        )
    require(
        {r['report_id'] for r in results if r['change'] == 'missed'} == set(after['misses']),
        'Missed-publication ledger differs from the score',
    )
    return sorted(results, key=lambda x: (x['year'], x['report_id']))


def metrics(panel, rows):
    """Return both sides of each paired comparison, preserving empty strata."""
    for label, group in previous.strata(rows):
        era = label in b.ERAS
        for field in ('discovery', 'all_pubmed', 'combined', 'families'):
            goal = None
            if panel == 'fresh':
                if field == 'combined':
                    goal = 90 if era else 95
                elif field == 'discovery' and not era:
                    goal = 90
            subset = (
                group if field in ('combined', 'families') else [r for r in group if r['indexed'] == 'yes']
            )
            if field == 'families':
                n = len({r['family'] for r in subset})
                old, new = [
                    len({r['family'] for r in subset if r[k] == 'yes'})
                    for k in ('original_combined', 'combined')
                ]
            else:
                n = len(subset)
                old, new = [sum(r[k] == 'yes' for r in subset) for k in ('original_' + field, field)]

            def pct(x):
                return f'{100 * x:.4f}'

            old_lo, old_hi = map(pct, b.interval(old, n)) if n else ('', '')
            lo, hi = map(pct, b.interval(new, n)) if n else ('', '')
            status = 'Untested' if not n else ''
            if goal and n:
                status = 'Reached' if new * 100 >= goal * n else 'Below target'
            yield dict(
                panel=panel,
                group=label,
                measure=field,
                denominator=n,
                original=old,
                expanded=new,
                original_pct=pct(old / n) if n else '',
                expanded_pct=pct(new / n) if n else '',
                original_lower_95_pct=old_lo,
                original_upper_95_pct=old_hi,
                lower_95_pct=lo,
                upper_95_pct=hi,
                goal_pct=goal or '',
                result=status,
            )


def replay(d, queue, additional, folder=PUBLISHED):
    fresh, known, current, original, runs, events = comparisons(d, queue)
    sample.identity_check(fresh['articles'])
    for name in RUNS:
        require(
            previous.matches(active.document(folder / (name + '.json')), runs[name]),
            'Scoring differs from the archived comparison ' + name,
        )
    screens = screen_index(d, queue, additional)
    overlap = list(screening_overlap(fresh, screens))
    ledger = list(routing(current, queue, additional))
    first = trace(known['eligible'], original, runs['known-expanded'], events, screens)
    second = trace(fresh['eligible'], runs['fresh-original'], runs['fresh-expanded'], events, screens)
    stats = [*metrics('known', first), *metrics('fresh', second)]
    return dict(
        fresh=fresh,
        current=current,
        known_rows=first,
        rows=second,
        metrics=stats,
        ledger=ledger,
        overlap=overlap,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--export', type=Path, help='Write comparisons and scorer inputs to a new private folder'
    )
    args = parser.parse_args()
    d = catalog()
    queue = screening.reconcile(d)[0]
    if args.export:
        print('Fresh panel digest', export(args.export, d, queue))
        return
    state = supplementary_records.verify(d, queue)
    additional = supplementary_review.published(d, state)[0]
    checked = replay(d, queue, additional)
    for name, rows in [('Known', checked['known_rows']), ('Fresh', checked['rows'])]:
        print(name, 'combined', previous.ratio(rows, 'combined'), dict(Counter(r['change'] for r in rows)))
    for label, group in previous.strata(checked['rows']):
        print(label, previous.ratio(group, 'combined'))


if __name__ == '__main__':
    main()
