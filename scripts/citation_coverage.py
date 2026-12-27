"""Compare the same 48 searches with and without a single citation step after an external freeze."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

import active_search as active
import benchmark as b
from catalog import indexed, require
import citation_fetch as fetch
import citation_graph as graph
import citation_review as review
import expanded_coverage as earlier
import expanded_report
from materials import private
import publication_status
import record_index
import reference_coverage as original
from reference_coverage import truth
from reference_review import read_time
import reference_sources as identity
import screening

PUBLISHED = fetch.BASE / 'evaluation'
RUNS = ('baseline', 'traced', 'two-seeds')
FIELDS = (
    *earlier.FIELDS,
    'general',
    'vaccine',
    'targeted',
    'seed',
    'seed_family',
    'trace_id',
    'backward_seeds',
    'forward_seeds',
    'distinct_seeds',
    'providers',
    'direction',
    'two_seed_combined',
)
SOURCES = ('source_id', 'url', 'source_key', 'seed', 'eligible', 'exclusive', 'omitted_with')
DIAGNOSTIC = (
    'panel',
    'report_id',
    'year',
    'pathway',
    'pmid',
    'doi',
    'url',
    'baseline',
    'traced',
    'distinct_seeds',
    'direction',
    'providers',
    'change',
)
SUPPORT = ('report_id', 'family_id', 'seed', 'seed_family', 'support')
WORKLOAD_DIGEST = 'eed0515e4c5529b39a7b68d95dd646a9f0a51979b3501d2182bcdfaeefefeb0a'
IDENTITY_RECHECK = '70eb184fd474ab1e0c909dbbdfd5380c82c62e9dc75f424a819504fe56ec22f1'


def token_index(items, field):
    result = {}
    for row in items:
        for token in b.identifiers(row):
            require(result.setdefault(token, row[field]) == row[field], 'Ambiguous citation target')
    return result


def match(row, lookup):
    found = {lookup[t] for t in b.identifiers(row) if t in lookup}
    require(len(found) <= 1, 'A report points to conflicting citation records')
    key = next(iter(found), '')
    candidate = key.removeprefix('PMID:')
    require(
        not (row['pmid'] and candidate.isdecimal()) or candidate == row['pmid'],
        'DOI conflicts with an explicit PubMed identifier',
    )
    return key


def starting_links(d, additional, network):
    """Identify previously known publication and study links independently of eligibility on this panel."""
    seeds = {r['pmid'] for r in network['initial'] if r['trace'] == 'yes'}
    tokens = {('pmid', k): k for k in seeds}
    tokens.update({('doi', value): k for k, value in network['seed_dois'].items()})
    blocked = {r['doi'] for r in network['conflicts'] + network['prior_conflicts']}
    keys, _, pmids = network['screens']
    for token, shared in keys.items():
        if token[0] != 'doi' or token[1] in blocked:
            continue
        linked = {p for key in shared for p in pmids.get(key, ()) if p in seeds}
        require(len(linked) <= 1, 'Conflicting starting-publication aliases')
        if linked:
            tokens[token] = next(iter(linked))
    # Link registry mentions, existing POLIS study links and the entire external
    # family. These are conservative exclusions in the second analysis only.
    annotations = defaultdict(set)
    _, registrations = publication_status.expanded_records()
    for pmid, values in registrations.items():
        annotations[pmid].update(values)
    for row in d['assessments']:
        if row['active'] != 'yes' or row['database'] != 'PubMed':
            continue
        annotations[row['identifier']].update(record_index.registration_ids(row))
        annotations[row['identifier']].update(row['study_ids'])
    for r in additional:
        if r['pmid']:
            annotations[r['pmid']].update(r['registries'])
            annotations[r['pmid']].update(r['main_ids'])
            if r['polis_id']:
                annotations[r['pmid']].add(r['polis_id'])
    connected = set().union(*(annotations[k] for k in seeds))
    for item in d['registrations']:
        if item['relationship'] == 'Linked':
            annotations['study ' + item['polis_id']].update([item['polis_id'], item['identifier']])
    return tokens, annotations, connected


def family_support(panel, seed_tokens, annotations, connected):
    """Propagate evidence from unselected papers and named blocks to every paper in that family."""
    groups = defaultdict(set)
    trial_mentions = defaultdict(set)
    # The re-keyed pre-existing components include reports that don't
    # reappear in any of the current bibliographies.
    for r in panel.get('development', ()):
        family = groups[r['family_id']]
        seed = match(r, seed_tokens)
        if seed:
            family.add('seed PMID ' + seed)
        family.update(annotations.get(r['pmid'], ()))
        if r['exposure'].startswith('Prior linked registration '):
            family.add(r['exposure'].removeprefix('Prior linked registration '))
    for item in panel['occurrences']:
        if item['report_id'] and identity.REGISTRY.fullmatch(item['study_block']):
            trial_mentions[item['report_id']].add(item['study_block'])
    exact = {}
    for key, row in panel['articles'].items():
        direct = match(row, seed_tokens)
        exact[key] = direct
        group = row['family_id']
        if direct:
            groups[group].add('seed PMID ' + direct)
        ids = (
            annotations.get(row['pmid'], set())
            | set(filter(None, row['registries'].split('|')))
            | trial_mentions[key]
        )
        groups[group].update(ids)
    # Trial, curated study and source-block membership can form longer chains
    # through unsampled publications. Compute the closure in both directions.
    links = defaultdict(set)
    for related in [*annotations.values(), *groups.values()]:
        if not related:
            continue
        representative = min(related)
        for item in related:
            links[representative].add(item)
            links[item].add(representative)
    marked = set(connected) | {'seed PMID ' + v for v in seed_tokens.values()}
    pending = list(marked)
    while pending:
        for other in links.get(pending.pop(), ()):
            if other not in marked:
                marked.add(other)
                pending.append(other)
    return {
        key: dict(
            report_id=key,
            family_id=r['family_id'],
            seed=truth(exact[key]),
            seed_family=truth(groups[r['family_id']] & marked),
            support=sorted(groups[r['family_id']] & marked),
        )
        for key, r in panel['articles'].items()
    }


def direction(backward, forward):
    return 'both' if backward and forward else 'backward' if backward else 'forward' if forward else 'none'


def annotate(rows, network, context, current, two):
    candidates = indexed(network['candidates'], 'target')
    lookup = token_index(network['candidates'], 'target')
    limited = indexed(two['by_report'], 'report_id')
    purposes = {q['query_id']: q['purpose'] for q in current['queries']}
    links = defaultdict(lambda: defaultdict(set))
    wanted = {match(r, lookup) for r in rows}
    for link in network['links']:
        if link['target'] in wanted:
            links[link['target']][link['direction']].add(link['seed'])
    for source in rows:
        key = source['report_id']
        target = match(source, lookup)
        record = candidates.get(target, {})
        evidence = links[target]
        nums = evidence['backward'] | evidence['forward']
        options = {purposes[q] for q in source['query_ids']}
        providers = [k for k, v in graph.PROVIDERS.items() if record.get(v)]
        before = source['original_combined'] == 'yes'
        require(
            not record or before or record['retrieval'] == 'citation only',
            'Resolve a prior retrieval alias before attributing a new citation hit',
        )
        require(
            not record or record['screening_status'] == 'absent' or source['in_frame'] == 'yes',
            'Citation aliases imply an earlier screening decision',
        )
        require(
            len(nums) == record.get('seeds', 0)
            and (before or bool(nums)) == (source['combined'] == 'yes')
            and (before or len(nums) >= 2) == limited[key]['combined']
            and all(source[k] == truth(limited[key][k]) for k in ('discovery', 'all_pubmed')),
            'Coverage differs from distinct citation support',
        )
        yield dict(
            **source,
            general=truth('discovery' in options),
            vaccine=truth('vaccine discovery' in options),
            targeted=truth('targeted follow-up' in options),
            seed=context[key]['seed'],
            seed_family=context[key]['seed_family'],
            trace_id=target,
            backward_seeds=sorted(evidence['backward'], key=int),
            forward_seeds=sorted(evidence['forward'], key=int),
            distinct_seeds=len(nums),
            providers=providers,
            direction=direction(evidence['backward'], evidence['forward']),
            two_seed_combined=truth(limited[key]['combined']),
        )


def earlier_misses(previous, network):
    """Only previously missed reports. No results are written into the earlier tests."""
    targets = token_index(network['candidates'], 'target')
    papers = indexed(network['candidates'], 'target')
    for name, group in [('first', previous['known_rows']), ('second', previous['rows'])]:
        for row in group:
            if row['combined'] == 'yes':
                continue
            found = papers.get(match(row, targets), {})
            yield dict(
                panel=name,
                **{k: row[k] for k in ('report_id', 'year', 'pathway', 'pmid', 'doi', 'url')},
                baseline='no',
                traced=truth(found),
                distinct_seeds=found.get('seeds', 0),
                direction=direction(found.get('backward'), found.get('forward')),
                providers=[k for k, v in graph.PROVIDERS.items() if found.get(v)],
                change='added' if found else 'missed',
            )


def source_results(panel, rows, seeds):
    urls = {}
    normalized = []
    for source in panel['sources']:
        code = source['source_id']
        sid = panel['source_groups'][code]
        url = urls.setdefault(sid, source['url'])
        normalized.append(dict(source, url=url))
    contributing = []
    for item in rows:
        sources = [
            s for s in item['sources'].split('|') if not (s.startswith('H') and item['era'] != b.ERAS[0])
        ]
        require(sources, 'No in-period source for an eligible report')
        contributing.append(dict(item, sources='|'.join(sources)))
    effects = list(expanded_report.source_effects(normalized, contributing))
    total = {code: r for r in effects if r['era'] == 'All' for code in r['source_ids']}
    details = []
    for r in panel['sources']:
        code = r['source_id']
        summary = total[code]
        details.append(
            dict(
                source_id=code,
                url=r['url'],
                source_key=panel['source_groups'][code],
                seed=match(review.recorded_source(r, panel['identities'][code]), seeds),
                eligible=sum(code in item['sources'].split('|') for item in contributing),
                exclusive=summary['unique'],
                omitted_with=summary['source_ids'],
            )
        )
    return details, effects


def paired_metrics(rows):
    groups = {
        'fresh': rows,
        'outside seed families': [r for r in rows if r['seed_family'] == 'no'],
        'not screened': [r for r in rows if r['in_frame'] == 'no'],
        'two seeds': [dict(r, combined=r['two_seed_combined']) for r in rows],
    }
    return [m for name, subset in groups.items() for m in earlier.metrics(name, subset)]


def check_disputes(panel, network):
    known = {t for row in review.exposure_rows(panel) for t in b.identifiers(row)}
    conflicts = network['conflicts'] + network['prior_conflicts']
    disputed = tuple(
        sorted(
            (r['doi'], tuple(r['pmids']))
            for r in conflicts
            if ('doi', r['doi']) in known or any(('pmid', uid) in known for uid in r['pmids'])
        )
    )
    require(disputed == review.DISPUTES, 'Changed conflicts in the next development register')


def evaluate(d, additional, previous, network):
    """Reconstruct workload first and verify both the sample and decisions before any matching."""
    require(network.get('published') is True, 'A refresh cannot replace the frozen citation capture')
    path = fetch.TRACE / 'workload.json'
    require(
        active.digest(path) == WORKLOAD_DIGEST and active.document(path) == network['workload'],
        'Pre-match citation workload changed',
    )
    panel = review.verify()
    check_disputes(panel, network)
    require(
        read_time(network['stop']) <= read_time(panel['lock']['locked_utc']),
        'Reference panel locked before replication of the trace',
    )
    current = previous['current']
    b.check_strategy(panel['plan'], current['queries'])
    baseline = network['baseline']
    require(len(baseline) == 3925, 'Changed auxiliary evidence')
    added = list(graph.link_events(network))
    both = baseline + added
    restricted = baseline + list(graph.link_events(network, min_seeds=2))
    runs = {
        name: earlier.score(current, panel, events, review.EDITION)
        for name, events in zip(RUNS, (baseline, both, restricted))
    }
    overlap = list(earlier.screening_overlap(panel, network['screens']))
    seed_tokens, labels, connected = starting_links(d, additional, network)
    context = family_support(panel, seed_tokens, labels, connected)
    paired = earlier.trace(
        panel['eligible'], runs['baseline'], runs['traced'], both, network['screens'], tracing=True
    )
    rows = list(annotate(paired, network, context, current, runs['two-seeds']))
    details, effects = source_results(panel, rows, seed_tokens)
    return dict(
        panel=panel,
        network=network,
        runs=runs,
        events=both,
        overlap=overlap,
        rows=rows,
        support=list(context.values()),
        metrics=paired_metrics(rows),
        source_results=details,
        effects=effects,
        diagnostic=list(earlier_misses(previous, network)),
    )


def verify_correction(events, folder):
    """Ensure the independent identity audit changed one alias and no published result."""
    receipt = folder / 'identity-recheck.json'
    require(active.digest(receipt) == IDENTITY_RECHECK, 'Changed citation identity recheck')
    change = active.document(receipt)
    result = folder / 'traced.json'
    score = active.document(result)
    pos = change['event'] - 1
    require(
        active.digest(result) == change['corrected_score_sha256']
        and score['event_digest'] == change['corrected_event_digest']
        and 0 <= pos < len(events)
        and events[pos]['pmid'] == change['pmid']
        and not events[pos]['doi'],
        'Changed post-audit event or result',
    )
    before = list(events)
    before[pos] = dict(before[pos], doi=change['withheld'])
    score['event_digest'] = sha256(screening.as_csv(b.EVENTS, before).encode()).hexdigest()
    raw = json.dumps(score, indent=2, ensure_ascii=False) + '\n'
    require(
        score['event_digest'] == change['unreviewed_event_digest']
        and sha256(raw.encode()).hexdigest() == change['unreviewed_score_sha256'],
        'Identity audit changed more than one alias',
    )


def replay(d, queue, state, additional, previous, folder=PUBLISHED):
    ledger = previous['ledger']
    if not graph.original_votes(d):
        d, queue, state, additional = graph.original_frame()
        ledger = list(earlier.routing(previous['current'], queue, additional))
    network = graph.build(d, queue, state, additional, previous['current'], ledger)
    checked = evaluate(d, additional, previous, network)
    for name, score in checked['runs'].items():
        require(
            original.matches(active.document(folder / (name + '.json')), score),
            'Archived citation benchmark differs from replay ' + name,
        )
    verify_correction(checked['events'], folder)
    return checked


def export(folder):
    """Create an independent input for the standard benchmark CLI and all paired result files."""
    target = private(folder)
    d, queue, state, additional = graph.original_frame()
    previous = earlier.replay(d, queue, additional)
    network = graph.build(d, queue, state, additional, previous['current'], previous['ledger'])
    result = evaluate(d, additional, previous, network)
    target.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in b.INPUTS:
        (target / name).write_bytes((fetch.PANEL / name).read_bytes())
    (target / 'events.csv').write_text(screening.as_csv(b.EVENTS, result['events']), encoding='utf-8')
    for name, score in result['runs'].items():
        (target / (name + '.json')).write_text(
            json.dumps(score, indent=2, ensure_ascii=False) + '\n', encoding='utf-8'
        )
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path, required=True)
    args = parser.parse_args()
    data = export(args.export)
    print('Reference digest', data['panel']['lock']['reference_digest'])
    for name, score in data['runs'].items():
        print(name, score['summary']['overall']['combined'])
