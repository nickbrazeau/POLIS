"""Public outputs for the paired search test. Generate every count from the two fixed panels."""

from collections import Counter, defaultdict

import active_search as active
import benchmark as b
from catalog import require
import expanded_coverage as coverage
from reference_coverage import PATHS, cell, eligibility_table, estimate, ratio, strata, truth
from render import GENERATED, table
import search_diagnostics
from screening import as_csv

HISTORY = '../data/review/history/' + active.BASE.name
OMISSIONS = (
    'source_ids',
    'url',
    'era',
    'listed',
    'unique',
    'remaining',
    'indexed',
    'original_discovery',
    'expanded_discovery',
    'original_combined',
    'expanded_combined',
)
CLAUSES = (
    'panel',
    'report_id',
    'pmid',
    'title',
    'design',
    'timing',
    'vp1',
    'vp1_without_timing',
    'vp2',
    'topic',
    'trial',
    'response',
    'animal_only',
    'vt1',
    'vt2',
    'combined',
)


def source_effects(sources, rows):
    """Count a source once even if more than one reviewer independently selected it."""
    ids = defaultdict(list)
    for s in sources:
        ids[s['url']].append(s['source_id'])
    for url, labels in sorted(ids.items(), key=lambda x: min(x[1])):
        names = set(labels)
        for era in ('All', *b.ERAS):
            group = [r for r in rows if era == 'All' or r['era'] == era]
            listed = [r for r in group if names.intersection(r['sources'].split('|'))]
            left = [r for r in group if not set(r['sources'].split('|')) <= names]
            indexed = [r for r in left if r['indexed'] == 'yes']
            yield dict(
                source_ids=sorted(labels),
                url=url,
                era=era,
                listed=len(listed),
                unique=len(group) - len(left),
                remaining=len(left),
                indexed=len(indexed),
                original_discovery=sum(r['original_discovery'] == 'yes' for r in indexed),
                expanded_discovery=sum(r['discovery'] == 'yes' for r in indexed),
                original_combined=sum(r['original_combined'] == 'yes' for r in left),
                expanded_combined=sum(r['combined'] == 'yes' for r in left),
            )


def diagnostics(checked):
    sets = search_diagnostics.verify()
    for panel, key in [('known', 'known_rows'), ('fresh', 'rows')]:
        for r in checked[key]:
            if r['pathway'] != PATHS['V'] or r['indexed'] != 'yes':
                continue
            pmid = r['pmid']
            require(pmid in sets['control'], 'Missing control for vaccination diagnosis')
            yield dict(
                panel=panel,
                report_id=r['report_id'],
                pmid=pmid,
                combined=r['combined'],
                **{field: truth(pmid in values) for field, values in sets.items() if field != 'control'},
            )


def summary(checked):
    """Small public view for the offline browser, front page and summary."""
    current, records, ledger = checked['current'], checked['rows'], checked['ledger']
    combined = [r for r in checked['metrics'] if r['measure'] == 'combined']
    fresh = {r['group']: r for r in combined if r['panel'] == 'fresh'}
    pubmed = Counter(r['ledger'] for r in ledger if r['database'] == 'PubMed')
    found = [r for r in records if r['combined'] == 'yes']
    return dict(
        edition=active.BASE.name,
        queries=current['queries'],
        hits=len(ledger),
        pmids=sum(pubmed.values()),
        main_pubmed=pubmed['main'],
        additional_pubmed=pubmed['additional'],
        known=next(r for r in combined if r['panel'] == 'known' and r['group'] == 'All'),
        fresh=fresh['All'],
        pathways=[fresh[p] for p in PATHS.values() if p in fresh],
        eras=[fresh[k] for k in b.ERAS],
        reviewed=len(checked['fresh']['panel']),
        unclear=Counter(checked['fresh']['excluded'].values())['unclear'],
        screening=dict(Counter(r['screening_status'] for r in found)),
        follow_up=[r for r in records if r['follow_up']],
    )


def comparison_table(metrics, measure):
    def value(m, field):
        n = m['denominator']
        if not n:
            return '—'
        prefix = 'original_' if field == 'original' else ''
        lo, hi = (float(m[prefix + k + '_95_pct']) for k in ('lower', 'upper'))
        return f'{cell(m[field], n)} · {lo:.1f}–{hi:.1f}%'

    rows = []
    for m in metrics:
        if m['panel'] != 'fresh' or m['measure'] != measure:
            continue
        goal = str(m['goal_pct']) + '%' if m['goal_pct'] else '—'
        rows.append([m['group'], value(m, 'original'), value(m, 'expanded'), goal, m['result'] or '—'])
    return table(
        ['Group', 'Original · 95% limits', 'Expanded · 95% limits', 'Target', 'Expanded result'], rows
    )


def sample_table(data):
    rows = []
    for label, n, _, excluded, unclear, eligible in eligibility_table(data):
        target = 100 if label == 'Overall' else 25
        abstracts = sum(
            data['files'][r['report_id']]['material'] == 'abstract'
            for r in data['panel']
            if label == 'Overall' or b.era(r['year']) == label
        )
        rows.append(
            [
                label,
                n,
                n - abstracts,
                excluded,
                unclear,
                eligible,
                target,
                'Reached' if eligible >= target else 'Short by ' + str(target - eligible),
            ]
        )
    return table(
        ['Era', 'Read', 'No abstract excerpt', 'Excluded', 'Unclear', 'Eligible', 'Goal', 'Sample size'],
        rows,
    )


def selection_by_frame(data):
    """Separate what the source reviewer sought from what the paper actually supported."""
    rows = []
    for label, frames in [
        ('Infection', 'I'),
        ('Sequential', 'B'),
        ('Either infection list', 'IB'),
        ('Vaccination', 'V'),
    ]:
        codes = {
            r['report_id'] for r in data['occurrences'] if r['report_id'] and r['source_id'][0] in frames
        }
        votes = [r for r in data['panel'] if r['report_id'] in codes]
        prior = sum(data['articles'][key]['development'] == 'yes' for key in codes)
        status = Counter(r['resolution'] or r['vote_a'] for r in votes)
        calls = Counter(r['reason'][0] for r in votes if (r['resolution'] or r['vote_a']) == 'eligible')
        rows.append(
            [
                label,
                len(codes),
                prior,
                len(votes),
                status['exclude'],
                status['unclear'],
                calls['I'],
                calls['B'],
                calls['V'],
                calls['Y'],
            ]
        )
    return table(
        [
            'Source frame',
            'Identified',
            'Prior',
            'Read',
            'Excluded',
            'Unclear',
            'Infection',
            'Sequential',
            'Vaccination',
            'Pathway unclear',
        ],
        rows,
    )


def route_counts(group):
    extra = [r for r in group if r['change'] == 'added']
    ct = Counter(tuple(sorted(set(r['query_ids']) & {'vt1', 'vt2'})) for r in extra)
    require(not ct[()], 'Unattributed additional retrieval')
    return [ct['vt1',], ct['vt2',], ct['vt1', 'vt2'], len(extra)]


def reading_table(rows):
    lines = []
    for label, group in strata(rows):
        if label in b.ERAS:
            continue
        found = [r for r in group if r['combined'] == 'yes']
        status = Counter(r['screening_status'] for r in found)
        lines.append(
            [
                label,
                len(group),
                len(found),
                *[status[k] for k in ('positive', 'unclear', 'unavailable', 'negative')],
                sum(status[k] for k in ('pending', 'reused', 'absent')),
            ]
        )
    return table(
        ['Pathway', 'Eligible', 'Retrieved', 'Positive', 'Unclear', 'Unavailable', 'Excluded', 'Other'],
        lines,
    )


def clause_table(checks):
    labels = [
        ('title', 'Both original title requirements'),
        ('design', 'Original design requirement'),
        ('timing', 'Original timing requirement'),
        ('vp1', 'Original trial search (vp1)'),
        ('vp1_without_timing', 'Original trial search with timing removed'),
        ('vp2', 'Original profiling search (vp2)'),
        ('topic', 'Expanded vaccination topic'),
        ('trial', 'Expanded trial terms'),
        ('response', 'Expanded response terms'),
        ('animal_only', 'Excluded by the animal-only filter'),
        ('vt1', 'Expanded trial search (vt1)'),
        ('vt2', 'Expanded response search (vt2)'),
    ]
    groups = [[r for r in checks if r['panel'] == panel] for panel in ('known', 'fresh')]
    groups.append([r for r in groups[1] if r['combined'] == 'no'])
    return table(
        ['Requirement or search', 'Known vaccination', 'Fresh vaccination', 'Fresh vaccination misses'],
        [[name, *[ratio(g, key) for g in groups]] for key, name in labels],
    )


def omission_table(effects):
    relevant = [x for x in effects if x['era'] == 'All' and x['unique']]
    relevant.sort(key=lambda x: (-x['unique'], x['source_ids']))
    return table(
        ['Source omitted', 'Eligible listed', 'Only here', 'Original combined', 'Expanded combined'],
        [
            [
                f'[{", ".join(x["source_ids"])}]({x["url"]})',
                x['listed'],
                x['unique'],
                cell(x['original_combined'], x['remaining']),
                cell(x['expanded_combined'], x['remaining']),
            ]
            for x in relevant
        ],
    )


def report(checked, effects, checks):
    view = summary(checked)
    workload = search_diagnostics.workload(checked['current'])
    new, known, panel = checked['rows'], checked['known_rows'], checked['fresh']
    stats, overlap, metrics = view['fresh'], checked['overlap'], checked['metrics']
    n, a, z = stats['denominator'], stats['original'], stats['expanded']
    target = (95 * n + 99) // 100
    found = [r for r in new if r['combined'] == 'yes']
    missed = [r for r in new if r['combined'] == 'no']
    matches = sum(r['in_frame'] == 'yes' for r in overlap)
    paired = sum(r['vote_a'] == r['vote_b'] == 'eligible' for r in panel['eligible'])
    agreed = {r['report_id'] for r in panel['eligible'] if r['vote_a'] == r['vote_b'] == 'eligible'}
    cases = [r for r in new if r['report_id'] in agreed]
    codes = Counter(r['reviewer'] for r in panel['votes'])
    different = sum(r['vote_a'] != r['vote_b'] for r in panel['panel'])
    unique = len({r['url'] for r in panel['sources']})
    resolved = len(panel['articles'])
    occurrences = panel['occurrences']
    unresolved = sum(not r['report_id'] for r in occurrences)
    old = sum(r['development'] == 'yes' for r in panel['articles'].values())
    primary = view['screening']
    extra = [r for r in found if 'additional pair' in r['screening_stage']]
    reasons = Counter(k for r in extra if r['screening_status'] == 'unclear' for k in r['screening_reason'])
    old_panel_reuse = sum(r['screening_status'] == 'reused' and r['combined'] == 'yes' for r in known)
    known_misses = [r for r in known if r['combined'] == 'no']
    family = next(
        m for m in metrics if m['measure'] == 'families' and m['panel'] == 'fresh' and m['group'] == 'All'
    )
    same = [r for r in overlap if r['same_additional_packet'] == 'yes']
    identical = sum(r['screening_decision'] == [r['benchmark_decision']] for r in same)
    changed = [r for r in overlap if r['same_additional_packet'] == 'no']
    agree = sum(r['screening_decision'] == [r['benchmark_decision']] for r in changed)
    groups = [r for r in effects if r['era'] == 'All' and r['unique'] and r['remaining']]
    values = [100 * r['expanded_combined'] / r['remaining'] for r in groups]
    vaccination = [r for r in checks if r['panel'] == 'fresh']
    neither = [r for r in vaccination if r['vt1'] == r['vt2'] == 'no']
    both = [r for r in vaccination if r['vt1'] == r['vt2'] == 'yes']
    skip = [r for r in new if r['follow_up'] and r['combined'] == 'yes']
    return (
        '\n\n'.join(
            [
                GENERATED + '# How many eligible reports did the wider search find?',
                f'**{z} of {n} ({100 * z / n:.1f}%)** on a new external panel, up from **{a} of {n} ({100 * a / n:.1f}%)** '
                f'on the same reports with the original search. The two added searches contributed {z - a} reports. '
                f'The original matches were retained. The 95% combined goal required {target} reports, a shortfall of {target - z}. '
                f'All {len(missed)} misses involved assigned vaccination.',
                '**26 December 2026 UTC** · [Locked plan](../docs/expanded-test.md) · [Selection and limitations](../docs/expanded-sources.md) · '
                '[Reproduce](../docs/search-validation.md) · [Every eligible report](benchmark-fresh.csv) · '
                '[Misses](benchmark-misses.csv) · [Screening follow-up](benchmark-follow-up.csv)',
                '## Did each pathway meet the goal?',
                'Combined retrieval counts an eligible publication once if a PubMed query or a prespecified auxiliary route found it. '
                'Individual lookups, imported bibliographies and the checks performed below after scoring earn no credit. '
                'Goals apply to the expanded estimates. An empty group is untested.',
                comparison_table(metrics, 'combined'),
                'Only three eligible reports concerned controlled infection alone and one concerned vaccination followed by controlled infection. '
                'Retrieval of all four leaves substantial uncertainty. The assigned vaccination group dominates the overall figure. '
                'The middle era fell below its 90% goal. These are point estimates on purposefully selected lists. '
                'The two-sided exact 95% binomial limits show the effect of small denominators. '
                'Related reports and source selection limit their interpretation as population intervals.',
                f'The original routes represented **{family["original"]} of {family["denominator"]}** provisional study families. '
                f'The expanded routes represented **{family["expanded"]} of {family["denominator"]}**. Any retrieved report represents its family. '
                'Partial linkage can split one study or join distinct studies. '
                '[All measures and reference intervals by group](benchmark-strata.csv)',
                '## Which search routes made the difference?',
                'Discovery covers general and vaccine queries. All PubMed also includes targeted follow-up. Both measures use only confirmed indexed reports. '
                'Every eligible report in the new panel had a PMID. Combined retrieval uses the entire eligible set regardless of indexing.',
                table(
                    ['Routes', 'Original', 'Expanded'],
                    [
                        [label, ratio(new, 'original_' + field), ratio(new, field)]
                        for label, field in [
                            ('Discovery', 'discovery'),
                            ('All PubMed', 'all_pubmed'),
                            ('Combined', 'combined'),
                        ]
                    ],
                ),
                '### Discovery alone, by group',
                comparison_table(metrics, 'discovery'),
                f'The two wider searches are routine discovery routes. They contributed distinct reports even after accounting for overlap. '
                f'The auxiliary routes matched {sum(bool(r["supplementary"]) for r in new)} fresh eligible publications. '
                f'Of these, {sum(r["original_combined"] == "yes" and r["original_all_pubmed"] == "no" for r in new)} added to the original PubMed total '
                f'and {sum(r["combined"] == "yes" and r["all_pubmed"] == "no" for r in new)} added to the expanded PubMed total.',
                table(
                    ['New combined matches', 'vt1 only', 'vt2 only', 'Both', 'Total'],
                    [
                        [label, *route_counts(group)]
                        for label, group in [('Fresh panel', new), ('Known panel', known)]
                    ],
                ),
                f'The [current {len(view["queries"])} searches]({HISTORY}/search/queries.csv) returned {view["hits"]:,} distinct database identifiers. '
                f'All {view["pmids"]:,} direct PubMed hits have a screening record, {view["main_pubmed"]:,} in the main ledger and '
                f'{view["additional_pubmed"]:,} in the additional ledger. '
                f'The [first run]({HISTORY}/search/run.json) and [repeat]({HISTORY}/search/replication.json) agree on memberships and translations. '
                '[Trace each identifier to its screening record](search-screening.csv). The original review totals stay separate.',
                '## Why did the vaccination searches miss reports?',
                'After scoring, we tested each clause on the already identified PubMed records for assigned vaccination. '
                'The original trial search imposed a timing vocabulary requirement. Removing that requirement greatly increased retrieval. '
                'The broader searches accept either trial language or selected response language. Authors can describe an eligible study without either.',
                clause_table(checks),
                f'The two added queries overlapped on {len(both)} fresh vaccination reports. Of {len(neither)} that matched neither, '
                f'{sum(r["combined"] == "yes" for r in neither)} came through other routes. '
                'Every remaining miss matched the topic and passed the animal-only filter. None matched either additional set of terms. '
                'These are PubMed matching results. They do not imply the underlying studies lacked follow-up. '
                f'[Individual clause matches](benchmark-clauses.csv) · [Restricted lookups]({HISTORY}/diagnostics/clauses.json)',
                '## Which reports still need attention?',
                table(
                    ['Report', 'Year', 'Pathway', 'Source list', 'PMID'],
                    [
                        [
                            r['report_id'],
                            r['year'],
                            r['pathway'],
                            ', '.join(r['sources'].split('|')),
                            f'[{r["pmid"] or "DOI"}]({r["url"]})',
                        ]
                        for r in missed
                    ],
                ),
                f'All {len(missed)} misses were absent from both screening ledgers. A further {len(skip)} retrieved reports lacked a positive decision. '
                'The [follow-up list](benchmark-follow-up.csv) distinguishes the two problems. Check the publication and its study links before revising any record. '
                'The test itself makes no changes to eligibility, publication holds, study IDs or participant counts.',
                reading_table(new),
                f'Of {z} retrieved reports, {primary.get("positive", 0)} had a main inclusion or additional eligibility decision. '
                f'The additional screen left {reasons["A"]} unclear about assignment or exposure, {reasons["R"]} about repeated observations and '
                f'{reasons["U"]} with insufficient evidence. The main review recorded {primary.get("unavailable", 0)} unavailable and '
                f'{primary.get("negative", 0)} excluded. M0503 has a scope disagreement about eligible influenza. '
                'The original decisions stand pending reconciliation. A positive screen alone does not confer confirmation or clearance for reuse.',
                f'The [overlap check](benchmark-screening.csv) covers all {len(panel["panel"])} fresh packets. '
                f'{matches} publications had previous screening records. Neither initial benchmark reader saw their decisions. '
                f'Across the additional screen and the fresh review, decisions agreed on {identical} of {len(same)} identical packets '
                f'and {agree} of {len(changed)} reports with different packet hashes. '
                'The same model family and overlapping source evidence limit independence. This comparison cannot establish screening sensitivity.',
                '## How was the new reference set assembled?',
                f'Three AI reviewers independently selected {len(panel["sources"])} lists from {unique} source URLs. '
                f'Of {len(occurrences):,} citation occurrences, {unresolved} lacked a verified identity. '
                f'Grouping the remainder yielded {resolved} publications. We removed {old} with prior exposure or a linked family before sampling. '
                'Every remaining publication fit within the planned limits. No lists were refilled after reading.',
                sample_table(panel),
                f'Of {len(panel["panel"])} pairs of masked AI readings, {different} differed on eligibility. '
                f'A third AI reviewer resolved all {codes["AI-Q3"]} differences in eligibility, reason or pathway. '
                f'Both initial reviewers supported {paired} eligible reports. Expanded coverage among these alone was {estimate(cases, "combined")}. '
                'Reports with unclear evidence remain outside the denominator. Older records more often lacked usable abstracts. '
                'No person verified the decisions. The coordinator knew the earlier review.',
                f'[Source lists]({HISTORY}/validation/sources.csv) · [Assignments]({HISTORY}/validation/assignment.json) · '
                f'[Readings]({HISTORY}/validation/readings.csv) · [Decisions]({HISTORY}/validation/panel.csv) · [Freeze]({HISTORY}/validation/freeze.json)',
                '### Why are the two infection groups so small?',
                'The infection lists overlapped heavily with prior work. Many remaining citations were background papers or lacked '
                'evidence of assignment and observed follow-up. Source lists describe where a publication was found. '
                'The last four columns show what the independent readers judged eligible. Rows overlap. '
                'The combined infection row counts each publication once across both sets of lists.',
                selection_by_frame(panel),
                '## Does one bibliography explain the result?',
                f'When we omit the eligible reports unique to each source in turn, expanded combined retrieval ranges from '
                f'{min(values):.1f}% to {max(values):.1f}%. Shared reports stay in the comparison. Two lists from the same URL count together. '
                'The table shows sources whose omission changes the denominator. '
                '[All sources and eras, without replacements](benchmark-source-effects.csv)',
                omission_table(effects),
                '## What happened to the original 73 reports?',
                f'The [published result](reference-coverage.md) remains **{ratio(known, "original_combined")}**. '
                f'Rerunning the expanded strategy on those same reports yielded **{ratio(known, "combined")}**. '
                f'It covered {ratio([r for r in known if r["indexed"] == "yes"], "combined")} indexed reports. '
                f'The [remaining report from {known_misses[0]["year"]}]({known_misses[0]["url"]}) lacks a confirmed PMID. '
                'It entered the additional ledger through the old bibliography, which earns no retrieval credit. '
                f'The earlier screen reused first-panel decisions for {old_panel_reuse} recovered publications. '
                'We used the original gaps to develop the wider search. Replaying these examples measures recovery only. '
                '[Known report trace](benchmark-known.csv)',
                '## How to use these results',
                f'Two [count-only PubMed checks]({HISTORY}/diagnostics/workload.json) found {workload["topic"]:,} records '
                f'with the vaccination topic and the existing animal-only exclusion. Of those, {workload["shared"]:,} overlapped '
                f'the routine PubMed searches. Removing both vocabulary requirements would add **{workload["additional"]:,} records** '
                'to the search workload. The checks returned no publication lists and contributed no retrieval credit.',
                'Retain both discovery routes and the same eligibility standard. Prioritize the scope disagreement and the unavailable sequential report in the follow-up list. '
                'Consider systematic citation tracing alongside the workload of a broader topic search. '
                'Any revision informed by the misses needs a new panel that excludes both prior source pools. '
                'More independent infection and sequential reports are needed before drawing a pathway-wide conclusion.',
                f'[Original strategy on fresh reports]({HISTORY}/evaluation/fresh-original.json) · '
                f'[Expanded strategy on fresh reports]({HISTORY}/evaluation/fresh-expanded.json) · '
                f'[Expanded strategy on known reports]({HISTORY}/evaluation/known-expanded.json)',
            ]
        )
        + '\n'
    )


def products(checked):
    rows = checked['rows']
    effects = list(source_effects(checked['fresh']['sources'], rows))
    checks = list(diagnostics(checked))
    return {
        'catalog/expanded-benchmark.md': report(checked, effects, checks),
        'catalog/benchmark-known.csv': as_csv(coverage.FIELDS, checked['known_rows']),
        'catalog/benchmark-fresh.csv': as_csv(coverage.FIELDS, rows),
        'catalog/benchmark-misses.csv': as_csv(coverage.FIELDS, [r for r in rows if r['combined'] == 'no']),
        'catalog/benchmark-follow-up.csv': as_csv(coverage.FIELDS, summary(checked)['follow_up']),
        'catalog/benchmark-strata.csv': as_csv(coverage.GROUPS, checked['metrics']),
        'catalog/benchmark-clauses.csv': as_csv(CLAUSES, checks),
        'catalog/benchmark-source-effects.csv': as_csv(OMISSIONS, effects),
        'catalog/benchmark-screening.csv': as_csv(coverage.OVERLAP, checked['overlap']),
        'catalog/search-screening.csv': as_csv(coverage.ROUTING, checked['ledger']),
    }
