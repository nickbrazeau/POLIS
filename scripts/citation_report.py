"""Publish a paired, third-panel search evaluation without changing any screening decisions."""

from collections import Counter, defaultdict
import json

import benchmark as b
from catalog import ROOT, require
import citation_coverage as coverage
import citation_fetch as fetch
import citation_graph as graph
import citation_review as review
import expanded_coverage as previous
import expanded_report
from reference_coverage import PATHS, cell, limits, strata
from render import GENERATED, table
from screening import as_csv

HISTORY = '../data/review/history/' + fetch.BASE.name
VIEWS = {
    'fresh': 'All eligible reports',
    'outside seed families': 'Outside identified seed families',
    'not screened': 'Absent from earlier screening',
    'two seeds': 'Require two distinct seeds',
}
EXTRA = 'Omit reports listed by a seed publication'
ROUTES = (
    'group',
    'eligible',
    'indexed',
    'general',
    'vaccine',
    'both_discovery',
    'any_discovery',
    'targeted',
    'pubmed',
    'baseline',
    'traced',
    'two_seeds',
)
DIRECTIONS = (
    'group',
    'eligible',
    'backward_only',
    'forward_only',
    'both_directions',
    'icite_only',
    'europe_only',
    'both_services',
    'unlinked',
)
FRAMES = {
    'I': 'Controlled infection',
    'B': 'Vaccination then infection',
    'V': 'Vaccination',
    'H': 'Early vaccination',
}


def route_counts(rows):
    for group, part in strata(rows):
        indexed = [r for r in part if r['indexed'] == 'yes']
        yield dict(
            group=group,
            eligible=len(part),
            indexed=len(indexed),
            general=sum(r['general'] == 'yes' for r in indexed),
            vaccine=sum(r['vaccine'] == 'yes' for r in indexed),
            both_discovery=sum(r['general'] == r['vaccine'] == 'yes' for r in indexed),
            any_discovery=sum(r['discovery'] == 'yes' for r in indexed),
            targeted=sum(r['targeted'] == 'yes' for r in indexed),
            pubmed=sum(r['all_pubmed'] == 'yes' for r in indexed),
            baseline=sum(r['original_combined'] == 'yes' for r in part),
            traced=sum(r['combined'] == 'yes' for r in part),
            two_seeds=sum(r['two_seed_combined'] == 'yes' for r in part),
        )


def direction_counts(rows):
    for group, part in [
        ('All', rows),
        *[(k, [r for r in rows if r['change'] == k]) for k in ('retained', 'added', 'missed')],
    ]:
        counts = Counter(r['direction'] for r in part)
        services = Counter(tuple(r['providers']) for r in part)
        require(
            counts['none'] == services[()] and all(set(k) <= graph.PROVIDERS.keys() for k in services),
            'Unknown citation service',
        )
        yield dict(
            group=group,
            eligible=len(part),
            backward_only=counts['backward'],
            forward_only=counts['forward'],
            both_directions=counts['both'],
            icite_only=services[('iCite',)],
            europe_only=services[('Europe PMC',)],
            both_services=sum(v for k, v in services.items() if len(k) == 2),
            unlinked=counts['none'],
        )


def seed_sources(checked):
    listed = [s for s in checked['source_results'] if s['seed']]
    # Include every label for a source, restricting the historical frame to its own period.
    codes = {k for s in listed for k in s['omitted_with']}
    outside = [
        r
        for r in checked['rows']
        if not any(
            key in codes and (not key.startswith('H') or r['era'] == b.ERAS[0])
            for key in r['sources'].split('|')
        )
    ]
    return listed, outside


def duplicate_check(data):
    """Sensitivity only. One repeated list supplies an identifier at a position that the other lacks."""
    pos = {r['origin']: r for r in data['occurrences']}
    first, second = pos['V0036'], pos['H0281']
    require(
        data['source_groups'][first['source_id']] == data['source_groups'][second['source_id']]
        and all('6_CR36' in x['locator'] for x in (first, second))
        and first['report_id']
        and not second['report_id'],
        'Unexpected duplicated citation',
    )
    hypothetical = [
        dict(r, report_id=first['report_id']) if r is second else r for r in data['occurrences']
    ]
    attrs, _ = review.draw(data['articles'], hypothetical)
    selected = {k for k, r in attrs.items() if r['selected'] == 'yes'}
    dropped = sorted(data['files'].keys() - selected)
    require(
        selected <= data['files'].keys() and len(dropped) == 1 and dropped[0] in data['excluded'],
        'Cross-list position changes the eligible sample',
    )
    return first['report_id'], dropped[0], len(selected)


def summary(checked):
    """Small enough for the self-contained browser. The full review queue has its own download."""
    data = checked['panel']
    rows = checked['rows']
    network = checked['network']
    combined = [m for m in checked['metrics'] if m['measure'] == 'combined']
    fresh = {m['group']: m for m in combined if m['panel'] == 'fresh'}
    status = Counter(r['screening_status'] for r in rows)
    return dict(
        edition=review.EDITION,
        archive=fetch.BASE.name,
        reference_digest=data['lock']['reference_digest'],
        reviewed=len(data['files']),
        unclear=Counter(data['excluded'].values())['unclear'],
        seeds=network['meta']['seeds'],
        workload=network['workload'],
        fresh=fresh['All'],
        eras=[fresh[k] for k in b.ERAS],
        pathways=[fresh[p] for p in PATHS.values() if p in fresh],
        checks=[m for m in combined if m['panel'] != 'fresh' and m['group'] == 'All'],
        screening=dict(status),
        rows=rows,
    )


def score(m, key):
    n = m['denominator']
    if not n:
        return '—'
    prefix = 'original_' if key == 'original' else ''
    lo, hi = (float(m[prefix + k + '_95_pct']) for k in ('lower', 'upper'))
    return f'{cell(m[key], n)} · {lo:.1f}–{hi:.1f}%'


def comparison(metrics, measure):
    lines = []
    for m in metrics:
        if m['panel'] != 'fresh' or m['measure'] != measure:
            continue
        goal = f'{m["goal_pct"]}%' if m['goal_pct'] else '—'
        gain = m['expanded'] - m['original']
        lines.append(
            [
                m['group'],
                score(m, 'original'),
                score(m, 'expanded'),
                f'+{gain}' if m['denominator'] else '—',
                goal,
                m['result'] or '—',
            ]
        )
    return table(['Group', 'Baseline · 95%', 'With tracing · 95%', 'Added', 'Goal', 'Result'], lines)


def checks(checked, outside):
    lines = []
    for m in checked['metrics']:
        if m['group'] == 'All' and m['measure'] == 'combined':
            lines.append(
                [
                    VIEWS[m['panel']],
                    score(m, 'original'),
                    score(m, 'expanded'),
                    m['expanded'] - m['original'],
                ]
            )
    extra = next(
        m
        for m in previous.metrics('exploratory', outside)
        if m['group'] == 'All' and m['measure'] == 'combined'
    )
    lines.append(
        [
            EXTRA + ' (exploratory)',
            score(extra, 'original'),
            score(extra, 'expanded'),
            extra['expanded'] - extra['original'],
        ]
    )
    return table(['Analysis', 'Baseline · 95%', 'With tracing · 95%', 'Added'], lines)


def selection(data):
    matched = {r['report_id']: r for r in data['panel']}
    lines = []
    for frame, label in FRAMES.items():
        relevant = [r for r in data['occurrences'] if r['source_id'][0] == frame]
        eligible_ids = {
            r['report_id']
            for r in relevant
            if r['report_id'] and (frame != 'H' or int(data['articles'][r['report_id']]['year']) < 1990)
        }
        prior = sum(data['articles'][k]['development'] == 'yes' for k in eligible_ids)
        assigned = [matched[k] for k in matched.keys() & eligible_ids]
        votes = Counter(data['excluded'].get(r['report_id'], r['reason'][0]) for r in assigned)
        lines.append(
            [
                label,
                len(relevant),
                len(eligible_ids),
                prior,
                len(assigned),
                votes['exclude'],
                votes['unclear'],
                votes['I'],
                votes['B'],
                votes['V'],
                votes['Y'],
            ]
        )
    return table(
        [
            'Source frame',
            'Entries',
            'In period with ID',
            'Prior',
            'Read',
            'Excluded',
            'Unclear',
            'I',
            'B',
            'V',
            'Other eligible',
        ],
        lines,
    )


def route_table(routes):
    return table(
        ['Group', 'Indexed', 'General', 'Vaccination', 'Overlap', 'Either', 'Targeted', 'All PubMed'],
        [
            [
                r[k]
                for k in (
                    'group',
                    'indexed',
                    'general',
                    'vaccine',
                    'both_discovery',
                    'any_discovery',
                    'targeted',
                    'pubmed',
                )
            ]
            for r in routes
        ],
    )


def direction_table(directions):
    labels = {'All': 'All', 'retained': 'Already found', 'added': 'Added', 'missed': 'Missed'}
    return table(
        [
            'Reports',
            'N',
            'Backward only',
            'Forward only',
            'Both ways',
            'iCite only',
            'Europe PMC only',
            'Both indexes',
            'No link',
        ],
        [[labels[r['group']], *[r[k] for k in DIRECTIONS[1:]]] for r in directions],
    )


def actions(rows):
    if not rows:
        return 'None.'
    return table(
        ['Report', 'Year', 'Pathway', 'Sources', 'Direction', 'Distinct seeds', 'Earlier screen'],
        [
            [
                f'[{r["report_id"]}]({r["url"]})',
                r['year'],
                r['pathway'],
                r['sources'].replace('|', ', '),
                r['direction'],
                r['distinct_seeds'],
                r['screening_status'],
            ]
            for r in rows
        ],
    )


def work_table(work):
    keys = [
        ('All distinct linked records', 'targets'),
        ('Also in the 12 PubMed queries', 'prior_pubmed'),
        ('Also in auxiliary routes only', 'auxiliary_only'),
        ('New to the combined search', 'citation_only'),
        ('Already in a screening ledger', 'assessed'),
        ('Absent from screening', 'queue'),
        ('Both new and absent from screening', 'new_queue'),
    ]
    return table(
        ['Linked records', 'Any link', 'At least two seeds'],
        [[label, *(f'{work[plan][key]:,}' for plan in ('all', 'two_seeds'))] for label, key in keys],
    )


def old_table(rows):
    result = []
    for name in ['first', 'second']:
        subset = [r for r in rows if r['panel'] == name]
        result.append(
            [
                name.capitalize(),
                len(subset),
                sum(r['change'] == 'added' for r in subset),
                sum(r['distinct_seeds'] >= 2 for r in subset),
            ]
        )
    return table(
        [
            'Earlier panel',
            'Misses with 48 + auxiliary',
            'Recovered with tracing',
            'With at least two seeds',
        ],
        result,
    )


def omission_table(effects):
    items = sorted(
        (r for r in effects if r['era'] == 'All' and r['unique']),
        key=lambda r: (-r['unique'], r['source_ids']),
    )
    return table(
        ['Omit together', 'Eligible listed', 'Exclusive', 'Baseline left', 'With tracing left'],
        [
            [
                ', '.join(r['source_ids']),
                r['listed'],
                r['unique'],
                cell(r['original_combined'], r['remaining']),
                cell(r['expanded_combined'], r['remaining']),
            ]
            for r in items
        ],
    )


def screen_comparison(checked):
    """Post-score crosswalk. An external panel can reveal two earlier keys for one paper.

    Never merge endpoints or transfer decisions into the prespecified graph from this join.
    """
    pending = [r for r in checked['network']['candidates'] if r['screening_status'] == 'absent']
    lookup = coverage.token_index(pending, 'target')
    for row in checked['overlap']:
        matches = sorted({lookup[t] for t in b.identifiers(row) if t in lookup})
        require(
            not matches or row['screening_status'] == 'absent', 'Queued identifier has an earlier decision'
        )
        previous_positive = row['screening_status'] == 'positive'
        eligible = row['benchmark_decision'] == 'eligible'
        if previous_positive and not eligible:
            action = 'Check previous positive'
        elif eligible and not previous_positive:
            action = 'Check benchmark eligible'
        else:
            action = ''
        yield dict(**row, queue_targets=matches, review_action=action)


def report(checked, view, routes, directions, screening):
    data = checked['panel']
    network = checked['network']
    work = network['workload']
    meta = network['meta']
    rows = checked['rows']
    listed, outside = seed_sources(checked)
    added = [r for r in rows if r['change'] == 'added']
    missed = [r for r in rows if r['change'] == 'missed']
    held = Counter(r['identity'] for r in data['occurrences'])
    counts = Counter(r['material'] for r in data['files'].values())
    supplements = [r for r in data['files'].values() if r['additional_source']]
    late = {r['report_id'] for r in supplements if r['additional_utc'][:10] > data['plan']['index_cutoff']}
    early = data['plan']['index_cutoff']
    screen = view['screening']
    original = view['fresh']['original']
    traced = view['fresh']['expanded']
    n = len(rows)
    duplicate, dropped, size = duplicate_check(data)
    seed_papers = {s['seed'] for s in listed}
    disagreement = sum(r['reviewer'] == 'AI-T3' for r in data['votes'])
    relevant = Counter(r['pathway'] for r in rows)
    tally = Counter(r['seed'] for r in rows)
    families = Counter(r['seed_family'] for r in rows)
    outside_family = next(m for m in view['checks'] if m['panel'] == 'outside seed families')
    citations = sum(r['distinct_seeds'] > 0 for r in rows)
    stricter = sum(r['distinct_seeds'] >= 2 for r in rows)
    positives = Counter(r['benchmark_decision'] for r in screening if r['screening_status'] == 'positive')
    prior_screen = sum(r['in_frame'] == 'yes' for r in screening)
    queued = [r for r in screening if r['queue_targets']]
    queue_ids = {k for r in queued for k in r['queue_targets']}
    historical_overlap = sum(
        int(r['rank_h'] or '0') > 350 and r['selected'] == 'yes' for r in data['articles'].values()
    )
    baselines = Counter(r['screening_status'] for r in network['candidates'])
    missing = Counter(r['status'] for r in network['coverage'])
    scorable = sum(any(network['targets'][r['target']]) for r in network['links'])
    known_rows = checked['diagnostic']
    same = sum(
        r['same_additional_packet'] == 'yes' and r['benchmark_decision'] == 'eligible'
        for r in checked['overlap']
    )
    groups = len(set(data['source_groups'].values()))
    extra_conflicts = len(network['prior_conflicts'])
    paths = ' · '.join(f'{relevant[PATHS[k]]} {PATHS[k].lower()}' for k in ('V', 'B', 'I'))
    two = work['two_seeds']
    all_ = work['all']
    return (
        '\n\n'.join(
            [
                GENERATED + '# What did citation tracing add?',
                f'**{cell(original, n)} → {cell(traced, n)}.** The 48 searches and existing supplementary routes missed '
                f'{len(added) + len(missed)} eligible reports in a third external sample. One citation step recovered '
                f'{len(added)}. All the gains were vaccination reports published before 1990. '
                f'Outside identified seed families, combined coverage rose from {outside_family["original"]}/{families["no"]} '
                f'to {outside_family["expanded"]}/{families["no"]}.',
                f'**Limits of this result** · {paths}. No eligible report tested controlled infection alone. '
                f'The sample fell short of 100 eligible reports. The exact reference interval for combined retrieval '
                f'after tracing is {limits(traced, n)}. Its lower endpoint is below the 95% goal. '
                'The design cannot establish completeness of the literature or the accuracy of AI screening.',
                '[Eligibility and comparison plan](../docs/citation-test.md) · [How to replay](../docs/search-validation.md#replay-the-citation-comparison) · '
                '[All eligible reports](citation-results.csv) · [Added](citation-added.csv) · [Screening follow-up](citation-follow-up.csv) · '
                '[Explore the queue](citation-queue.html) · [Download queue](citation-queue.csv)',
                '## Paired retrieval on the same reports',
                f'The baseline uses the [same 48 searches](../data/review/history/2026-12-26.29/search/queries.csv) '
                f'and {len(network["baseline"]):,} prior supplementary occurrences, including earlier limited citation checks. '
                f'The new search adds the references of each of {meta["seeds"]:,} starting publications and the papers citing them. '
                'A starting publication earns no automatic credit. Only captured records with a PMID or unambiguous DOI count.',
                comparison(checked['metrics'], 'combined'),
                'Each interval is a two-sided exact 95% binomial reference interval. Goals refer to point estimates. '
                'Papers share studies, sources and search routes. The intervals cannot correct for those dependencies, '
                'missing evidence or nonrandom selection of bibliographies. Each gain is counted once. '
                'Both arms retain all baseline results by construction.',
                '### Newly recovered reports',
                actions(added),
                f'**Remaining misses** · {len(missed)}. [Miss register](citation-misses.csv)'
                + (('\n\n' + actions(missed)) if missed else ' contains the field names only.'),
                direction_table(directions),
                f'**Tracing alone** linked {citations}/{n} reports. Requiring two seeds linked {stricter}/{n}. '
                f'The baseline was the only route to {n - citations} reports. '
                'Backward means a reference of a starting publication. Forward means a report citing one. '
                'A linked report can occur in both directions or both indexes. Backward tracing alone and forward tracing alone '
                'each added two reports. One was common to both. Each index returned all three gains. '
                '[Direction and index counts](citation-directions.csv) · [Links and positions](citation-links.csv)',
                '### How much depended on the starting publications?',
                checks(checked, outside),
                f'{tally["yes"]} of {n} eligible reports were themselves starting publications. '
                f'The family analysis also set aside {families["yes"] - tally["yes"]} linked report. '
                'It follows named registrations, publication identifiers, source blocks and existing POLIS links through '
                'sampled and unsampled reports. Unknown overlap can remain. '
                f'{len(seed_papers)} distinct starting publications also served as bibliographies under {len(listed)} labels. '
                f'The last row removes every eligible report listed by any of them ({n - len(outside)}), even if listed elsewhere. '
                '[Family evidence](citation-seed-families.csv) · [Source identities](citation-sources.csv)',
                '### Families reached',
                comparison(checked['metrics'], 'families'),
                'A family counts once if either route located at least one eligible member in that group. '
                'A shared identifier can join several studies. Different families may still share participants.',
                '### Discovery, follow-up and indexing',
                route_table(routes),
                'General and vaccination searches overlap. Targeted queries can also retrieve discovery matches. '
                'Only reports with a confirmed PubMed index entry contribute to discovery or all-PubMed estimates. '
                'Citation links and supplementary routes affect combined coverage only.',
                comparison(checked['metrics'], 'discovery'),
                'The unchanged discovery strategy has a 90% overall and pathway goal. '
                '[All route counts](citation-routes.csv) and [paired estimates with exact limits](citation-strata.csv) '
                'include all PubMed queries and the prespecified sensitivity analyses. In the data, original means the '
                '48-query baseline and expanded means the arm with tracing.',
                '## Screening at the time of this benchmark',
                f'**{all_["queue"]:,} linked identifiers lack an earlier screening decision.** '
                f'Of these, {all_["new_queue"]:,} are new to combined retrieval and {all_["queue"] - all_["new_queue"]:,} '
                'already had a supplementary retrieval route. The later [controlled infection review](controlled-quality.md) records their disposition. '
                f'After scoring, {len(queued)} benchmark reports matched {len(queue_ids)} queue identifiers. '
                'Two had separate PubMed and DOI entries. Both [pairs](citation-screening.csv) were confirmed in the later review.',
                work_table(work),
                f'**Citation support.** There were {two["queue"]:,} queue entries supported by at least two distinct '
                f'starting publications. The [later screen](controlled-screening.csv) retained the other {all_["queue"] - two["queue"]:,} too. '
                'Repeated references to one seed across indexes and directions still count as one seed. '
                'Added to the baseline, the narrower rule kept all three gains on this panel but missed some earlier examples.',
                '[Filter and download the queue](citation-queue.html) · [Full queue CSV](citation-queue.csv) · '
                '[All linked candidates including earlier decisions](citation-candidates.csv)',
                f'Among linked records already in the ledgers, {baselines["positive"]:,} had a positive decision, '
                f'{baselines["negative"]:,} a negative decision, {baselines["unclear"]:,} remained unclear, '
                f'{baselines["unavailable"]:,} lacked evidence and {baselines["reused"]:,} reused a first-panel decision.',
                '### Earlier screening of the eligible reports',
                expanded_report.reading_table(rows),
                f'Of the {n} eligible reports, {screen.get("positive", 0)} already had a positive decision, '
                f'{screen.get("unclear", 0)} were unclear, {screen.get("unavailable", 0)} had insufficient material and '
                f'{screen.get("absent", 0)} were absent from both screening ledgers. '
                f'The [follow-up list](citation-follow-up.csv) flags {sum(bool(r["follow_up"]) for r in rows)} reports. '
                f'{same} eligible reports used the same evidence packet as an earlier additional screen. '
                f'Across all {len(screening):,} reports, {prior_screen} were already in the screening ledgers. '
                f'Among earlier positive decisions, {positives["unclear"]} were unclear and {positives["exclude"]} excluded on the benchmark. '
                'See [all readings against earlier screening](citation-screening.csv) for both directions of disagreement. '
                'No benchmark reading changes a review decision.',
                '### Earlier misses revisited',
                old_table(known_rows),
                f'Of {len(known_rows)} previously missed reports, unrestricted tracing reached '
                f'{sum(r["change"] == "added" for r in known_rows)} and requiring two seeds reached '
                f'{sum(r["distinct_seeds"] >= 2 for r in known_rows)}. These are diagnostics on known reports. '
                'The [first](reference-coverage.md) and [second](expanded-benchmark.md) results stay frozen. '
                '[Inspect earlier misses](citation-prior-misses.csv)',
                '## How the third panel was selected',
                f'Four AI selectors independently chose {len(data["sources"])} source lists. They used bibliographies, study lists, '
                'proceedings and historical issues. These often contain background work. Each selector was unaware of the other '
                'current lists and had a register of earlier sources to avoid. No human reviewed those choices or the decisions.',
                f'Of {len(data["occurrences"]):,} citation positions, {held["resolved"]:,} resolved to {len(data["articles"]):,} distinct publications. '
                f'{held["unresolved identifier"]} lacked a usable identifier, {held["conflicting identifiers"]} had conflicting identifiers '
                f'and {held["unconfirmed identifier"]} could not be confirmed. Prior development families removed '
                f'{sum(r["development"] == "yes" for r in data["articles"].values())} publications before ranking. '
                'The draw used fixed hash ranks within frame and period. Each of the first three frames allowed up to 250 per period. '
                'The fourth allowed up to 350 before 1990. Reports appearing in multiple frames counted once in the union.',
                selection(data),
                f'Rows overlap. In addition to the historical cap of 350, {historical_overlap} historical reports entered through other frames. '
                'I means controlled infection, B vaccination followed by controlled infection and V vaccination alone. '
                'The source frame describes what the selector sought. The pathway comes from the independent readings.',
                expanded_report.sample_table(data),
                f'Two AI reviewers independently read {len(data["files"]):,} files in different masked orders. '
                f'The third settled all {disagreement} coding differences, including {sum(bool(r["resolution"]) for r in data["panel"])} '
                f'eligibility differences. The register contains {len(data["votes"]):,} readings. '
                f'{counts["abstract"]} files had abstract evidence, {counts["title"]} title evidence and {counts["type"]} only a type label. '
                f'{len(supplements)} included supplementary abstract evidence. For {len(late)} it arrived after {early}, '
                f'before assignment. {sum(r["report_id"] in late for r in rows)} of these contributed to the eligible denominator. '
                'Only the dated search and citation captures earned retrieval credit. Incomplete evidence left '
                f'{view["unclear"]} reports unclear. These do not enter the denominator.',
                f'**Duplicate position audit.** Two selectors used the same 52-entry bibliography. V0036 supplied a DOI for '
                f'position 36 ({duplicate}). H0281 lacked that identifier. Carrying the DOI across lists would have reduced '
                f'the union to {size:,} by displacing {dropped} at the historical cutoff. Both were unclear. '
                'The locked sample stands. This discrepancy changes no eligible report.',
                f'[Source boundaries]({HISTORY}/validation/sources.csv) · [Every occurrence]({HISTORY}/validation/occurrences.csv) · '
                f'[All ranks]({HISTORY}/validation/articles.csv) · [Assignment]({HISTORY}/validation/assignment.json) · '
                f'[Readings]({HISTORY}/validation/readings.csv) · [Freeze]({HISTORY}/validation/freeze.json)',
                '### Omitting one source group',
                f'We grouped aliases and overlapping journal volumes together, leaving {groups} groups. '
                'Each row removes only eligible reports exclusive to that group. No replacement draw was made. '
                'Only groups with exclusive reports are shown. [All groups by era](citation-source-effects.csv)',
                omission_table(checked['effects']),
                '## Capture and identity checks',
                f'The first capture and repeat each issued {meta["first_requests"]:,} citation requests. '
                f'{meta["different_raw_responses"]} response digests differed. '
                f'There were {len(meta["changes"])} changes in ordered link lists or response status. '
                f'The first capture yielded {work["occurrences"]:,} raw positions, {work["directed_links"]:,} distinct '
                f'seed–direction–target links and {scorable:,} links with a scorable identifier.',
                f'iCite omitted {len({s["seed"] for s in network["coverage"] if s["status"] == "absent"})} starting publication '
                f'and returned {missing["null"]} null lists. Europe PMC lacked a MED lookup entry for '
                f'{len({s["seed"] for s in network["coverage"] if s["status"] in ("unconfirmed seed", "links without MED metadata")})} '
                'starting publications. Links returned for these publications require independent identity evidence. '
                f'{missing["unconfirmed seed"]} empty lists had unconfirmed coverage. A missing list cannot establish absence of citations.',
                f'{work["gaps"].get("self-link", 0)} self-links and {work["gaps"].get("no identifier", 0):,} entries without an identifier '
                f'earned no credit. One external-only identifier remains in the queue without PMID or DOI credit. '
                f'The graph withheld {work["withheld_dois"]} ambiguous DOIs. Independent review found {extra_conflicts} further '
                'DOI conflict against the prior publication register. Withholding that metadata alias retained the exact PMID '
                'and left every estimate, match and workload count unchanged. '
                f'[Correction receipt]({HISTORY}/evaluation/identity-recheck.json) · [Conflicts](citation-conflicts.csv)',
                f'[Starting set]({HISTORY}/tracing/seeds.csv) · [Endpoint coverage](citation-seeds.csv) · '
                f'[Unresolved positions](citation-unresolved.csv) · [Repeat comparison]({HISTORY}/tracing/comparison.json) · '
                f'[Pre-match workload]({HISTORY}/tracing/workload.json) · [Reproduction instructions](../docs/search-validation.md#replay-the-citation-comparison)',
            ]
        )
        + '\n'
    )


def queue_page(network, disposition, version):
    """Publish a stand-alone queue ordered exactly like the screening CSV."""
    edges = defaultdict(lambda: defaultdict(list))
    for link in network['links']:
        edges[link['target']][link['direction']].append(link['seed'])
    rows = []
    for r in network['candidates']:
        if r['screening_status'] != 'absent':
            continue
        by_direction = edges[r['target']]
        back, forward = (sorted(by_direction[k], key=int) for k in ('backward', 'forward'))
        require(
            r['retrieval'] in ('auxiliary only', 'citation only')
            and not r['screening_keys']
            and len(set(back + forward)) == r['seeds']
            and (len(back), len(forward)) == (r['backward'], r['forward']),
            'Unexpected direction, status or support in the unassessed queue',
        )
        rows.append(
            [
                r['target'],
                r['pmid'],
                r['doi'],
                r['url'],
                r['seeds'],
                back,
                forward,
                r['icite'],
                r['europe_pmc'],
                r['retrieval'],
            ]
        )
    by_key = {r['target']:r for r in disposition}
    require(len(by_key) == len(disposition) == len(rows) and by_key.keys()=={r[0] for r in rows},
            'Controlled follow-up must cover every original queue key')
    overlay=[]
    for row in rows:
        r=by_key[row[0]]
        overlay.append([r['stage'],r['reading'] or r['triage'],r['basis'] if r['reading'] else '',
                        r['repeat'] in ('D','P'),r['identity'],r['assessment'],r['decision']])
    raw = json.dumps(dict(fields=graph.CANDIDATES, records=rows, review=overlay),
                     ensure_ascii=False, separators=(',', ':'))
    raw = raw.replace('&', r'\u0026').replace('<', r'\u003c').replace('>', r'\u003e')
    html = (ROOT / 'templates/citation-queue.html').read_text(encoding='utf-8')
    license = (ROOT / 'LICENSES/MIT.txt').read_text(encoding='utf-8')
    return (
        html.replace('@@LICENSE@@', license).replace('@@VERSION@@', review.EDITION)
        .replace('@@REVIEW_VERSION@@',version).replace('@@DATA@@', raw)
    )


def products(checked, disposition, version):
    rows = checked['rows']
    screening = list(screen_comparison(checked))
    routes = list(route_counts(rows))
    directions = list(direction_counts(rows))
    ledger = {
        'results': (coverage.FIELDS, rows),
        'added': (coverage.FIELDS, [r for r in rows if r['change'] == 'added']),
        'misses': (coverage.FIELDS, [r for r in rows if r['change'] == 'missed']),
        'follow-up': (coverage.FIELDS, [r for r in rows if r['follow_up']]),
        'strata': (previous.GROUPS, checked['metrics']),
        'source-effects': (expanded_report.OMISSIONS, checked['effects']),
        'sources': (coverage.SOURCES, checked['source_results']),
        'seed-families': (coverage.SUPPORT, checked['support']),
        'prior-misses': (coverage.DIAGNOSTIC, checked['diagnostic']),
        'screening': ((*previous.OVERLAP, 'queue_targets', 'review_action'), screening),
        'routes': (ROUTES, routes),
        'directions': (DIRECTIONS, directions),
    }
    outputs = graph.products(checked['network'])
    outputs['catalog/citation-queue.html'] = queue_page(checked['network'], disposition, version)
    outputs.update({'catalog/citation-' + name + '.csv': as_csv(*value) for name, value in ledger.items()})
    outputs['catalog/citation-benchmark.md'] = report(
        checked, summary(checked), routes, directions, screening
    )
    return outputs
