"""Replay a dated retrospective comparison without changing either the search or the panel."""

from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
import math

import benchmark as b
from catalog import DATA, indexed, require, read_table
from render import GENERATED, table
import reference_review as review
import screening as s
import supplement
import supplementary_search

PROBES = DATA / 'review/history/2026-12-26.1/supplement'
ALIASES = DATA / 'review/history/2026-12-23.1/pubmed-aliases.csv'
BASE = DATA / 'review/history/2026-12-26.19/reference-result'
LINKS = {'geo_pmids': 'data_link', 'result_pmids': 'registry_link', 'derived_pmids': 'registry_link'}
ROUTES = {
    'ep-title': 'second_index',
    'ep-text': 'second_index',
    'oa-text': 'second_index',
    'ep-preprint': 'preprint',
    'ep-citations-18230677': 'forward',
    'ep-citations-36219704': 'forward',
    'ep-references-18230677': 'backward',
    'ep-references-36219704': 'backward',
    'cr-recent': 'other_prespecified',
    'cr-register': 'other_prespecified',
    'cr-resource': 'other_prespecified',
    'cr-collection': 'other_prespecified',
    'eu-register': 'other_prespecified',
}


def evidence(d, folder=PROBES):
    """All occurrences with a recorded PMID or DOI. No panel or screening decision is an input."""
    log = json.loads((folder / 'run.json').read_text(encoding='utf-8'))['routes']
    require(log.keys() == ROUTES.keys(), 'Changed supplementary bibliography routes')
    occurrences = supplement.read_rows(folder / 'occurrences.csv', supplement.COLUMNS)
    sources = {k: r['url'] for k, r in s.candidates(d).items()}
    totals = Counter()
    events = []
    for row in occurrences:
        route = row['route']
        totals[route] += 1
        require(str(totals[route]) == row['position'], 'Unordered supplementary identification')
        if not (row['pmid'] or row['doi']):
            continue
        item = log[route]
        status = dict(
            method=ROUTES[route],
            status='record',
            pmid=row['pmid'],
            doi=row['doi'],
            evidence_url=item['endpoint'],
            locator=route + ' position ' + row['position'],
            captured_on=item['finished_utc'][:10],
        )
        require(b.identifiers(status), 'Invalid supplementary identifier')
        events.append(status)
    require(totals == Counter({k: v['captured'] for k, v in log.items()}), 'Incomplete supplementary capture')
    for row in d['vaccine_links']:
        for key, method in LINKS.items():
            for pos, pmid in enumerate(row[key], 1):
                item = dict(
                    method=method,
                    status='record',
                    pmid=pmid,
                    doi='',
                    evidence_url=sources[s.record_key(row)],
                    locator=f'{row["identifier"]} {key} position {pos}',
                    captured_on=row['checked_on'],
                )
                require(b.identifiers(item), 'Invalid publication link')
                events.append(item)
    return events


TABLE = (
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
    'general',
    'vaccine',
    'discovery',
    'targeted',
    'all_pubmed',
    'combined',
    'query_ids',
    'supplementary',
    'occurrences',
    'in_frame',
    'screening_keys',
    'screening_stages',
    'screening_decisions',
    'confirmation',
    'benchmark_result',
)
PATHS = {
    'I': 'Controlled infection',
    'V': 'Assigned vaccination',
    'B': 'Vaccination then infection',
    'Y': 'Pathway unclear',
}


def truth(v):
    return 'yes' if v else 'no'


def screening_index(d, queue):
    """Only exact publication aliases. Do not count a trial that merely mentions the study."""
    entries = defaultdict(set)
    aliases = {r['pmid']: r['doi'].split('|') if r['doi'] else [] for r in read_table(ALIASES)}
    articles = {r['pmcid']: r for r in d['report_aliases'] if r['pmcid']}
    for row in queue:
        db, key = record = s.record_key(row)
        if db == 'PubMed':
            entries['pmid', key].add(record)
            for value in aliases[key]:
                entries['doi', value.lower()].add(record)
        elif db in ('DataCite', 'DOI'):
            entries['doi', key.lower()].add(record)
        elif db == 'PubMed Central' and key in articles:
            for name in ('pmid', 'doi'):
                value = articles[key][name]
                if value:
                    entries[name, value.lower()].add(record)
    return entries


def identification(d, queue, eligible, result, events):
    searched = screening_index(d, queue)
    records = {s.record_key(r): r for r in queue}
    assessed = {s.record_key(r): r for r in d.get('assessments', [])}
    by_report = indexed(result['by_report'], 'report_id')
    purpose = {q['query_id']: q['purpose'] for q in d['queries'] if q['database'] == 'PubMed'}
    pool = defaultdict(set)
    for row in events:
        for token in b.identifiers(row):
            pool[token].add((row['method'], row['locator']))
    output = []
    require(by_report.keys() == {x['report_id'] for x in eligible}, 'Coverage denominator changed')
    for x in eligible:
        report = by_report[x['report_id']]
        tokens = b.identifiers(x)
        seen = sorted(set().union(*(searched[k] for k in tokens)))
        evidence = sorted(set().union(*(pool[k] for k in tokens)))
        extra = sorted({a for a, _ in evidence})
        queries = [q for q in report['routes'] if q in purpose]
        finds = set(purpose[q] for q in queries)
        general = 'discovery' in finds
        vaccine = 'vaccine discovery' in finds
        targeted = 'targeted follow-up' in finds
        match = report['combined']
        require(
            (general or vaccine) == report['discovery']
            and bool(queries) == report['all_pubmed']
            and (bool(queries) or bool(extra)) == match
            and extra == [q for q in report['routes'] if q not in purpose],
            'Coverage route not supported',
        )
        require(not queries or ('PubMed', x['pmid']) in seen, 'PubMed hit missing from screening')
        if ('pmid', x['pmid']) in tokens:
            require(
                all(db != 'PubMed' or key == x['pmid'] for db, key in seen),
                'Ambiguous publication in screening',
            )
        status = (
            'discovery'
            if report['discovery']
            else 'additional targeted'
            if targeted
            else ('supplementary only' if extra else 'missed')
        )
        output.append(
            dict(
                report_id=x['report_id'],
                family=report['family'],
                year=x['year'],
                era=report['era'],
                pathway=PATHS[x['reason'][0]],
                sources=x['frame_source'],
                pmid=x['pmid'],
                doi=x['doi'],
                url=x['evidence_url'],
                indexed=report['indexed'],
                general=truth(general),
                vaccine=truth(vaccine),
                discovery=truth(general or vaccine),
                targeted=truth(targeted),
                all_pubmed=truth(bool(queries)),
                combined=truth(match),
                query_ids=queries,
                supplementary=extra,
                occurrences=[position for _, position in evidence],
                in_frame=truth(bool(seen)),
                screening_keys=[' '.join(key) for key in seen],
                screening_stages=[records[k]['stage'] for k in seen],
                screening_decisions=[records[k]['status'] for k in seen],
                confirmation=[
                    assessed.get(k, {}).get('confirmation') or 'outside confirmation' for k in seen
                ],
                benchmark_result=status,
            )
        )
    return sorted(output, key=lambda row: (row['year'], row['report_id']))


def matches(expected, actual):
    """Exact discrete results. Allow machine-level variation in log-gamma interval calculations."""
    if type(expected) is not type(actual):
        return False
    if isinstance(expected, dict):
        return expected.keys() == actual.keys() and all(matches(expected[k], actual[k]) for k in expected)
    if isinstance(expected, list):
        return len(expected) == len(actual) and all(matches(a, c) for a, c in zip(expected, actual))
    if isinstance(expected, float):
        return (
            math.isfinite(actual)
            and 0.0 <= actual <= 1.0
            and math.isclose(expected, actual, abs_tol=1e-13, rel_tol=1e-13)
        )
    return expected == actual


def replay(d, queue, folder=BASE):
    data = review.verify()
    check = json.loads((folder / 'comparison.json').read_text(encoding='utf-8'))
    controls = data['plan']
    captured = d['search_run']
    b.check_strategy(controls, d['queries'])
    require(
        d['snapshot']['scope_version'] == controls['scope_version']
        and captured['finished_utc'][:10] == controls['index_cutoff'],
        'Search date or scope changed',
    )
    events = evidence(d)
    today = date.fromisoformat(controls['index_cutoff'])
    result = b.evaluate(d, data['eligible'], events, set(controls['supplementary_methods']), today)
    result.update(
        edition=data['lock']['edition'],
        reference_digest=data['lock']['reference_digest'],
        strategy_sha256=controls['strategy_sha256'],
        excluded=data['excluded'],
        event_digest=sha256(s.as_csv(b.EVENTS, events).encode()).hexdigest(),
        search_digest=sha256(json.dumps(captured, sort_keys=True).encode()).hexdigest(),
    )
    require(matches(result, check), 'Comparison differs from the locked panel, search or routes')
    return data, result, events, identification(d, queue, data['eligible'], result, events)


def cell(n, denominator):
    if not denominator:
        return '—'
    return f'{n}/{denominator} ({100 * n / denominator:.1f}%)'


def ratio(rows, field):
    return cell(sum(r[field] == 'yes' for r in rows), len(rows))


def limits(n, total):
    if not total:
        return '—'
    lo, hi = b.interval(n, total)
    return f'{100 * lo:.1f}–{100 * hi:.1f}%'


def estimate(rows, field):
    n = sum(r[field] == 'yes' for r in rows)
    return cell(n, len(rows)) + (' · ' + limits(n, len(rows)) if rows else '')


def strata(rows):
    splits = [('All', rows)]
    splits.extend((era, [r for r in rows if r['era'] == era]) for era in b.ERAS)
    splits.extend(
        (path, [r for r in rows if r['pathway'] == path])
        for path in PATHS.values()
        if path != PATHS['Y'] or any(r['pathway'] == path for r in rows)
    )
    return splits


def coverage(rows):
    summary = []
    for label, group in strata(rows):
        indexed_rows = [r for r in group if r['indexed'] == 'yes']
        summary.append(
            [
                label,
                estimate(indexed_rows, 'discovery'),
                estimate(indexed_rows, 'all_pubmed'),
                estimate(group, 'combined'),
                estimate(group, 'in_frame'),
            ]
        )
    return summary


def source_effects(data, rows):
    """Post-selection diagnostic only. Omit rows found exclusively in one source, without refilling."""
    frames = sorted({r['source_id'] for r in data['occurrences']})
    result = []
    for label in frames:
        listed = sum(label in r['sources'].split('|') for r in rows)
        others = [r for r in rows if r['sources'] != label]
        if not listed:
            continue
        indexed_rows = [r for r in others if r['indexed'] == 'yes']
        result.append(
            [
                label,
                listed,
                len(rows) - len(others),
                ratio(indexed_rows, 'discovery'),
                ratio(others, 'combined'),
                ratio(others, 'in_frame'),
            ]
        )
    return result


def method_yield(rows, events):
    direct = Counter(r['method'] for r in events)
    labels = {
        'second_index': 'Europe PMC and OpenAlex text and title probes',
        'forward': 'Citing papers',
        'backward': 'Cited references',
        'preprint': 'Preprint probe',
        'data_link': 'GEO publication links',
        'registry_link': 'Trial publication links',
        'other_prespecified': 'Other probes with publication identifiers',
    }
    summary = []
    for method, count in sorted(direct.items()):
        relevant = [r for r in rows if method in r['supplementary']]
        extra = [r for r in relevant if r['all_pubmed'] == 'no']
        summary.append(
            [
                labels[method],
                count,
                len(relevant),
                len(extra),
                sum(len(r['supplementary']) == 1 for r in extra),
            ]
        )
    return summary


def eligibility_table(data):
    output = []
    excluded = data['excluded']
    for label in [*b.ERAS, 'Overall']:
        group = [r for r in data['panel'] if label == 'Overall' or b.era(r['year']) == label]
        statuses = Counter(excluded.get(r['report_id'], 'eligible') for r in group)
        output.append(
            [
                label,
                len(group),
                *[statuses[x] for x in ('development family', 'exclude', 'unclear', 'eligible')],
            ]
        )
    return output


def target(label, rows, field, aim):
    n = len(rows)
    k = sum(r[field] == 'yes' for r in rows)
    return [
        label,
        f'{aim}%',
        cell(k, n),
        'No denominator' if not n else ('Reached' if k * 100 >= aim * n else 'Below target'),
    ]


def targets(rows):
    return [
        target('Discovery', [r for r in rows if r['indexed'] == 'yes'], 'discovery', 90),
        target('Combined', rows, 'combined', 95),
        *(target('Combined, ' + era, [r for r in rows if r['era'] == era], 'combined', 90) for era in b.ERAS),
    ]


def export_events(d, folder):
    """Prepare a local replay directory for benchmark.py without altering an existing comparison."""
    from materials import private

    location = private(folder)
    review.verify()
    data = evidence(d)
    location.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in b.INPUTS:
        (location / name).write_bytes((review.BASE / name).read_bytes())
    (location / 'events.csv').write_text(s.as_csv(b.EVENTS, data), encoding='utf-8')
    return len(data)


def report(data, result, events, rows):
    covered = [r for r in rows if r['combined'] == 'yes']
    missed = [r for r in rows if r['combined'] == 'no']
    pubs = [r for r in rows if r['indexed'] == 'yes']
    family = {r['family'] for r in rows}
    hit_families = {r['family'] for r in covered}
    direct = [r for r in rows if r['all_pubmed'] == 'yes']
    frame = [r for r in rows if r['in_frame'] == 'yes']
    new = sum(r['benchmark_result'] == 'supplementary only' for r in rows)
    base = '../data/review/history/2026-12-26.18/reference'
    current = '../data/review/history/2026-12-26.19/reference-result'
    supp = '../data/review/history/2026-12-26.1/supplement'
    qcounts = Counter(q for r in rows for q in r['query_ids'])
    per_method = Counter(r['benchmark_result'] for r in rows)
    exclusive = Counter((r['general'], r['vaccine']) for r in rows)
    return (
        '\n\n'.join(
            [
                GENERATED + '# What the search missed',
                '[Every eligible report and its routes](reference-results.csv) · [All misses](reference-misses.csv) · '
                '[How the panel was selected](../docs/reference-sources.md) · [Reproduce the comparison](../docs/search-validation.md#replay-the-frozen-comparison)',
                f'**The 26 December search and all prespecified supplementary routes together located {ratio(rows, "combined")} '
                'of the eligible external references outside earlier work.** '
                f'{len(missed)} were missed. The comparison set is dominated by vaccine reports. '
                'The only controlled infection report has no confirmed PMID. This exercise cannot measure indexed discovery of controlled infection studies.',
                f'Of {len(pubs)} PubMed-indexed reports, {len(direct)} appeared in the captured PubMed queries. '
                f'{len(frame)} of all {len(rows)} reached the main screening ledger. '
                f'{sum("include" in r["screening_decisions"] for r in frame)} of these received an original inclusion decision. '
                f'The [stricter check](confirmation.md) retained {sum("supported" in r["confirmation"] for r in frame)}. '
                'No eligible comparison report lost from the search is counted as a screening exclusion.',
                '## What was measured',
                f'The [plan](../docs/reference-test.md) predates selection. The coordinator knew the earlier map. '
                f'[The public lock]({base}/freeze.json) records the panel digest before scoring. Two separate AI readers and an adjudicator '
                'used restricted excerpts, often incomplete. Their decisions have no human sign-off. Publication counts can include related reports.',
                table(
                    [
                        'Publication year',
                        'Read',
                        'Earlier work',
                        'Excluded',
                        'Unclear',
                        'Eligible for comparison',
                    ],
                    eligibility_table(data),
                ),
                'Earlier work takes precedence over all other reasons in this table. The exclusion applies to explicit earlier records, aliases and families. '
                'The remaining sample did not meet the goals of 100 overall and 25 in the earliest era. All eligible comparison records had abstract material. '
                'Some genuinely eligible work can be among the unclear reports.',
                '## Coverage by era and pathway',
                'Discovery uses all general and vaccine-specific PubMed discovery terms. All PubMed adds targeted searches. '
                'Both use only reports with confirmed indexing. Combined adds the auxiliary routes and uses all eligible references. '
                'Screening uses actual PMID or DOI membership, regardless of how the record reached the ledger. A dash means no denominator.',
                table(['Group', 'Discovery', 'All PubMed', 'Combined', 'Screening'], coverage(rows)),
                '**Intervals after the dot are exact two-sided 95% binomial reference intervals.** Dependencies, purposive source choice and incomplete indexing violate the assumptions needed to generalize them. '
                'The intervals describe this sample only.',
                f'The search located at least one report for {cell(len(hit_families), len(family))} of the provisional family groups. '
                'Forty-five reports lack a recorded registry identifier. Separate groups need not be independent trials.',
                '## Proposed operating targets',
                table(['Comparison', 'Goal', 'Observed', 'Result'], targets(rows)),
                '## Which routes contributed?',
                f'Among the indexed reports, {exclusive["yes", "no"]} were in general discovery alone, {exclusive["no", "yes"]} in vaccine discovery alone and '
                f'{exclusive["yes", "yes"]} in both. Follow-up identified {per_method["additional targeted"]} additional reports. '
                f'Supplementary identification added {new}. A record may occur in several rows of either table.',
                table(
                    ['[PubMed query](../data/review/queries.csv)', 'Eligible reports found'],
                    [[key, qcounts[key]] for key in [*(f'pm{i}' for i in range(1, 9)), 'vp1', 'vp2']],
                ),
                table(
                    [
                        'Additional route',
                        'Occurrences with identifiers',
                        'Matched reports',
                        'Outside PubMed hits',
                        'Sole route outside PubMed hits',
                    ],
                    method_yield(rows, events),
                ),
                f'The full inputs include [the 26 December probes]({supp}/occurrences.csv) and [retained GEO and registration publication links](../data/review/vaccine_links.csv). '
                f'There are {len(events):,} events with a DOI or PMID. Probe entries without either identifier cannot match this panel, including registry-only entries. '
                'A probe occurrence is a retrieval signal. A separate lookup establishes screening. The full-frame lists, individual locators and dates remain available in the linked records.',
                '## How much does one bibliography matter?',
                'The independent audit noted the concentration in B05 after the panel was frozen. '
                'This additional diagnostic removes only reports unique to the named bibliography, keeping every remaining selection fixed. '
                'The first two columns of counts refer to the original panel. The percentages refer to the remaining reports. '
                'No record was added or replaced.',
                table(
                    [
                        '[Source](' + base + '/sources.csv)',
                        'Contributed',
                        'Removed',
                        'Discovery',
                        'Combined',
                        'Screening',
                    ],
                    source_effects(data, rows),
                ),
                '## Trace every missed report',
                'The links below lead to public publication records. The [missed report export](reference-misses.csv) also retains the publication year, evidence source, '
                'identifiers, exact retrieval flags and screening result. Later follow-up cannot improve this score.',
                table(
                    ['Reference', 'Year', 'Pathway', 'Source list', 'PubMed indexing'],
                    [
                        [
                            f'[{r["report_id"]}]({r["url"]})',
                            r['year'],
                            r['pathway'],
                            r['sources'].replace('|', ', '),
                            r['indexed'],
                        ]
                        for r in missed
                    ],
                ),
                f'[Original comparison output]({current}/comparison.json) · [All decisions]({base}/panel.csv) · '
                f'[Full search log](../data/review/run.json) · [Screening ledger](screening.csv) · [Separate recovery check](reference-recovery.md)',
            ]
        )
        + '\n'
    )


def products(d, queue):
    if not d.get('assessments'):
        return {}
    data, result, events, rows = replay(d, queue)
    missed = [r for r in rows if r['combined'] == 'no']
    require({r['report_id'] for r in missed} == set(result['misses']), 'Changed bibliography misses')
    return {
        **supplementary_search.products(missed),
        'catalog/reference-coverage.md': report(data, result, events, rows),
        'catalog/reference-results.csv': s.as_csv(TABLE, rows),
        'catalog/reference-misses.csv': s.as_csv(TABLE, missed),
    }


def main():
    import argparse
    from pathlib import Path
    from catalog import catalog

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path, help='Create a fresh local input folder for benchmark.py')
    args = parser.parse_args()
    d = catalog()
    if args.export:
        print('Exported', export_events(d, args.export), 'supplementary publication events')
        return
    data, result, events, rows = replay(d, s.reconcile(d)[0])
    print('Verified retrospective external comparison', len(rows), 'reports', len(events), 'events')
    print('Combined', ratio(rows, 'combined'), 'in screening', ratio(rows, 'in_frame'))


if __name__ == '__main__':
    main()
