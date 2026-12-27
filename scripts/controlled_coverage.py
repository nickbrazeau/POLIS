#!/usr/bin/env python3
"""Replay the locked clinical reporting panel against the three December search captures.

All inputs are public and local. No search terms, retrieval events or eligibility
votes are regenerated. A later journal report is never a match for its preprint.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date

import active_search
import benchmark as bench
from catalog import indexed, require
import citation_coverage as previous
import citation_fetch
import citation_graph as graph
import controlled_capture as cap
import controlled_followup as followup
import controlled_quality as quality
import controlled_register as registry
import controlled_review as cr
from reference_coverage import matches
from reference_review import read_time
from screening import as_csv

SCORES = cr.BASE.parent / 'evaluation'
PUBLISHED = '22fb3a19eb10d02bae524a574e0162fec6c861f465b16229089c2ceaf8f5812b'
POST = '8565e36e20975f8c071ca337404211c87e905a844d7a94bd29e0a3340178292b'
LATER = 'e96f961da09728e03e77749e2e5a06bb1f3d1565e3f4478a352abb2813deeaf1'
ROUTES = ('discovery', 'all_pubmed', 'baseline', 'traced', 'two_seeds')


def reports(d):
    """The unit is one publication. Never silently conflate two identifiers."""
    seen = set()
    for key, item in sorted(d['full'].items()):
        if item['file']['block'] not in ('panel', 'reconcile'):
            continue
        src = d['families']['members'][key]
        tokens = bench.identifiers(src)
        require(src['pmid'] and not tokens & seen, 'Nonunique clinical evaluation report')
        seen.update(tokens)
        yield dict(
            report_id=key,
            year=src['year'],
            family_id=d['families']['records'][key]['family'],
            pmid=src['pmid'],
            doi=src['doi'],
            pubmed_indexed='yes',
        )


def runs(current, network, panel, cutoff):
    require(network.get('published') is True, 'Use only the published graph')
    plan = cr.obj(citation_fetch.PANEL / 'plan.json')
    bench.check_strategy(plan, current['queries'])
    require(plan['index_cutoff'] == cutoff, 'Wrong search date')
    baseline = network['baseline']
    inputs = {}
    hits = {}
    for name, threshold in zip(previous.RUNS, (0, 1, 2)):
        events = (
            baseline if not threshold else baseline + list(graph.link_events(network, min_seeds=threshold))
        )
        checksum = cap.digest(as_csv(bench.EVENTS, events).encode())
        require(
            checksum == cr.obj(previous.PUBLISHED / (name + '.json'))['event_digest'],
            'Different citation event stream ' + name,
        )
        result = bench.evaluate(
            current, panel, events, set(plan['supplementary_methods']), date.fromisoformat(cutoff)
        )
        inputs[name] = dict(events=len(events), sha256=checksum, routes=result['supplementary_status'])
        hits[name] = indexed(result['by_report'], 'report_id')
    return inputs, hits


def historical(panel):
    """Only the publication part of the earlier map is scorable by the publication matcher."""
    known = {r['pmid'] for r in panel}
    prior = {}
    for label, table in (('control', 'controlled-records'), ('explicit', 'explicit-repeats')):
        entries = cap.origin(table)
        records = indexed([r for r in entries if r['database'] == 'PubMed'], 'identifier')
        require(records.keys() <= known, 'An earlier publication was dropped')
        prior[label] = records
    require(prior['explicit'].keys() <= prior['control'].keys(), 'Inconsistent historical subsets')
    return prior


def annotations(d, panel, network, hits, prior):
    targets = previous.token_index(network['candidates'], 'target')
    record = indexed(network['candidates'], 'target')
    linked = defaultdict(lambda: defaultdict(set))
    wanted = {previous.match(r, targets) for r in panel}
    for r in network['links']:
        if r['target'] in wanted:
            linked[r['target']][r['direction']].add(r['seed'])
    for row in panel:
        k, uid = row['report_id'], row['pmid']
        entry = d['full'][k]
        vote = entry['final']
        family = d['families']['records'][k]
        original, after, two = [hits[name][k] for name in previous.RUNS]
        target = previous.match(row, targets)
        links = linked[target]
        back, forward = links['backward'], links['forward']
        seeds = back | forward
        same = {s for s in seeds if d['families']['seeds'][s] == family['family']}
        require(
            len(seeds) == record.get(target, {}).get('seeds', 0)
            and original['combined'] <= two['combined'] <= after['combined']
            and after['combined'] == (original['combined'] or bool(seeds))
            and two['combined'] == (original['combined'] or len(seeds) >= 2)
            and all(original[t] == after[t] == two[t] for t in ('discovery', 'all_pubmed')),
            'Inconsistent trace support for ' + k,
        )
        control = prior['control'].get(uid, {})
        explicit = prior['explicit'].get(uid, {})
        yield dict(
            item=k,
            pmid=uid,
            doi=row['doi'],
            year=row['year'],
            url=quality.paper_url(row),
            nomination=k in d['papers'],
            general=vote['general'],
            repetition=vote['repeat'],
            role=vote['contribution'],
            individual=quality.accepted(vote),
            quality=d['quality'][k]['quality'],
            case=control.get('case_id', ''),
            historical_group=control.get('design', ''),
            earlier_repeat=bool(explicit),
            earlier_count=explicit.get('repeat_count_available') == 'yes',
            **family,
            discovery=original['discovery'],
            all_pubmed=original['all_pubmed'],
            baseline=original['combined'],
            traced=after['combined'],
            two_seeds=two['combined'],
            added=after['combined'] and not original['combined'],
            original_routes=original['routes'],
            traced_routes=after['routes'],
            citation_key=target,
            backward_seeds=len(back),
            forward_seeds=len(forward),
            distinct_seeds=len(seeds),
            linked_family_seeds=len(same),
        )


def strata(rows):
    panel = [r for r in rows if r['nomination'] and r['individual']]
    primary = [r for r in panel if r['general'] == 'I']
    sequential = [r for r in panel if r['general'] == 'B']
    top = [r for r in rows if r['quality'] == 'higher confidence']
    control = [r for r in rows if r['case']]
    repeat = [r for r in control if r['earlier_repeat']]
    return {
        'infection': primary,
        'original': [r for r in primary if r['role'] == 'F'],
        'secondary': [r for r in primary if r['role'] == 'S'],
        'not_starting_publication': [r for r in primary if not r['seed']],
        'outside_starting_families': [r for r in primary if not r['seed_family']],
        'independent': [r for r in primary if r['overlap'] == 'no prior link'],
        'sequential': sequential,
        'sequential_independent': [r for r in sequential if r['overlap'] == 'no prior link'],
        'higher_confidence_panel': [r for r in top if r['nomination']],
        'higher_confidence': top,
        'earlier_control': control,
        'earlier_repeat': repeat,
        'earlier_infection_repeat': [r for r in repeat if r['historical_group'] == 'I'],
        'earlier_sequential_repeat': [r for r in repeat if r['historical_group'] == 'B'],
        'earlier_count': [r for r in repeat if r['earlier_count']],
    }


def paired(group):
    def picked(predicate):
        return [r['item'] for r in group if predicate(r)]

    return dict(
        status='observed' if group else 'untested',
        members=picked(lambda _: True),
        families=len({r['family'] for r in group}),
        starting_publications=sum(r['seed'] for r in group),
        starting_families=sum(r['seed_family'] for r in group),
        previously_exposed=sum(r['prior_publication'] for r in group),
        retained=picked(lambda r: r['baseline'] and r['traced']),
        added=picked(lambda r: r['traced'] and not r['baseline']),
        missed=picked(lambda r: not r['traced']),
        lost=picked(lambda r: r['baseline'] and not r['traced']),
        **{route: bench.estimate([r[route] for r in group]) for route in ROUTES},
    )


def evaluate(d, current, network):
    """Search decisions on the fixed panel only. Queue discoveries cannot change the test."""
    panel = list(reports(d))
    prior = historical(panel)
    inputs, hits = runs(current, network, panel, d['plan']['cutoff'])
    rows = list(annotations(d, panel, network, hits, prior))
    groups = strata(rows)
    require(
        {r['item'] for r in groups['higher_confidence']} == set(d['plan']['higher_confidence']),
        'Missing high confidence publication',
    )
    extension = [r['item'] for r in d['extension'] if r['item'] and r['exposure'] == 'no prior link']
    return dict(
        assessment=cr.ASSESSMENT,
        cutoff=d['plan']['cutoff'],
        strategy=bench.strategy_hash(current['queries']),
        inputs=inputs,
        strata={k: paired(group) for k, group in groups.items()},
        exploration=dict(
            pool=len(d['extension']),
            read=sum(bool(r['item']) for r in d['extension']),
            unlinked=extension,
            qualifying=[k for k in extension if quality.accepted(d['full'][k]['final'])],
        ),
        reports=rows,
    )


def later_versions(d, score, network, folder=cr.BASE):
    """Verify the publication links *after* matching and leave the original queries and misses untouched."""
    p = folder / 'versions'
    cr.signed(p / 'postscore.json', POST)
    cr.signed(p / 'freeze.json', LATER)
    lock = cr.obj(p / 'postscore.json')
    cr.signed(p / 'assignment.json', lock['assignment'])
    cr.signed(p / 'updates.csv', lock['updates'])
    require(
        lock['assessment'] == score['assessment']
        and read_time(d['plan']['utc'])
        < read_time(lock['utc'])
        <= read_time(cr.obj(p / 'assignment.json')['utc']),
        'Wrong version review order',
    )
    holds = {
        r['pmid']: r['related'] for r in cr.rows(folder / 'quality/notices.csv') if r['scope'] == 'version'
    }
    reads = cr.check_block('versions', folder)
    updates = indexed(cr.rows(p / 'updates.csv'), 'pmid')
    require(
        set(holds.values()) == updates.keys() == {r['file']['pmid'] for r in reads.values()},
        'Incomplete post-score version checks',
    )
    candidates = {r['pmid']: r for r in network['candidates'] if r['pmid'] in updates}
    prior = indexed(score['reports'], 'pmid')
    registered = {t: r['family_id'] for r in d['families']['register'] for t in bench.identifiers(r)}
    for k, v in reads.items():
        src, vote = v['file'], v['final']
        uid = src['pmid']
        check, r = updates[uid], candidates[uid]
        old = prior[check['prior_pmid']]
        require(
            holds[old['pmid']] == uid
            and check['prior_doi'] == old['doi']
            and check['doi'] == src['doi'] == r['doi']
            and all(registered[i] == old['family'] for i in bench.identifiers(src))
            and all(
                cr.SHA.fullmatch(check[x]) for x in ('pubmed_update', 'pubmed_original', 'crossref_update')
            )
            and int(check['support']) == r['seeds']
            and check['original_route'] == r['retrieval'],
            'Unverified publication correspondence',
        )
        yield dict(
            item=k,
            original=old['item'],
            **check,
            general=vote['general'],
            repetition=vote['repeat'],
            contribution=vote['contribution'],
            accounting=vote['flow'],
            count=vote['participants'],
            prior_found=quality.yes(old['traced']),
            direction=previous.direction(r['backward'], r['forward']),
            url=quality.paper_url(src),
            original_url=old['url'],
            score_changed='no',
        )


def replay(current, network, folder=SCORES):
    data = quality.load()
    registry.starting_publications(network)
    registry.future_register(data['families'])
    score = evaluate(data, current, network)
    cr.signed(folder / 'result.json', PUBLISHED)
    require(matches(cr.obj(folder / 'result.json'), score), 'Controlled infection replay differs')
    versions = list(later_versions(data, score, network))
    return dict(data=data, score=score, versions=versions, followup=followup.load(data, PUBLISHED))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--check', action='store_true', required=True, help='Verify the published scores offline'
    )
    parser.parse_args()
    reviewed = replay(active_search.load(), graph.independently())
    for name, summary in reviewed['score']['strata'].items():
        print(
            name,
            summary['status'],
            summary['traced']['found'],
            '/',
            len(summary['members']),
            'added',
            len(summary['added']),
            'missed',
            len(summary['missed']),
        )


if __name__ == '__main__':
    main()
