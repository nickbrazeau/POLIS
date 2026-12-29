"""Short reader-facing summary assembled from the same decisions as the detailed exports."""

from collections import Counter
import csv
import io

from catalog import require
from render import GENERATED, benchmark_summary, comparison_totals, table
from screening import record_key


def ids(records):
    return {pid for row in records for pid in row['study_ids']}


def count_details(d, records):
    if not records:
        return []
    denominator = {record_key(r): r for r in d['denominators']}
    evidence = {record_key(r): r for r in d['assessments']}
    rows = []
    for r in sorted(records, key=lambda item: (item['study_ids'], item['case_id'])):
        n = denominator[record_key(r)]
        e = evidence[record_key(r)]
        require(
            n['repeated_result'] == 'reproduced'
            and n['released_measured']
            and n['released_measured'] == e['measured']
            and e['confirmed_fields'] == 'yes'
            and n['study_ids'] == e['study_ids'] == r['study_ids']
            and n['url'] == e['url'] == r['url'],
            'Check released denominator against the selected record',
        )
        rows.append(
            [
                ', '.join(r['study_ids']),
                f'[{r["identifier"]}]({r["url"]})',
                r['both_readers_explicit'],
                n['released_measured'],
                n['count_warning'] or '—',
            ]
        )
    return [
        '### Which records supply a count?',
        'Agreement here means both initial readers saw explicit repetition. A third reading resolved differences. '
        'The [denominator review](denominator-checks.csv) assessed the count separately. '
        'Read each count within its source. Never sum these rows. A dash means the count review lists no additional caution.',
        table(
            ['POLIS ID', 'Source', 'Both readers', 'People measured repeatedly', 'Count or linkage caution'],
            rows,
        ),
    ]


def report(d, recovery_csv):
    status = d['review_status']
    s = status['stages']
    supported = [r for r in d['assessments'] if r['confirmed_fields'] == 'yes']
    paths = Counter(r['pathway'] for r in supported)
    selected = [r for r in d['phase_review'] if r['conservative'] == 'yes']
    explicit = [r for r in d['repeat_review'] if r['conservative_and_explicit'] == 'yes']
    require({r['case_id'] for r in explicit} <= {r['case_id'] for r in selected}, 'Recheck repetition subset')
    counted = [r for r in explicit if r['repeat_count_available'] == 'yes']
    both = [r for r in explicit if r['both_readers_explicit'] == 'yes']
    active = sum(r['current_lead'] == 'yes' for r in d['later_readings'])
    extra = d['additional_publications']
    found, total = comparison_totals()
    misses = list(csv.DictReader(io.StringIO(recovery_csv)))
    require(
        len(misses) == total - found and len({r['report_id'] for r in misses}) == len(misses),
        'Recheck original and later searches',
    )
    recovered = sum(r['found_by_query'] == 'yes' for r in misses)
    expanded = d['expanded_search']
    traced = d['citation_search']
    outside = next(m for m in traced['checks'] if m['panel']=='outside seed families')
    workload = traced['workload']
    known = expanded['known']
    require((known['original'],known['denominator'],known['expanded'])==(found,total,found+recovered),
            'Known-panel retrieval disagrees with the original or recovery ledger')
    h = d['host_collection']
    assessed = h['samples'] - h['paired_not_assessed']
    paired = Counter()
    for source in d['host_confirmation']:
        paired[source['source_group']] += source['confirmed'] or 0
    require(paired['Challenge'] + paired['Vaccine'] == h['paired_support'], 'Recheck paired sample groups')
    version = d['snapshot']['version']
    date = d['search_run']['finished_utc'][:10]
    return (
        '\n\n'.join(
            [
                GENERATED + '# POLIS evidence map at a glance',
                f'**Edition {version}** · Last main search {date} UTC · [Offline catalog](index.html) · '
                '[Evidence by POLIS ID](controlled-index.md) · [Verification](../docs/verification.md)',
                '## Which expression series meet the technical criteria?',
                '**[Eight series](rna-quality.html)** meet the longitudinal criteria. They include three from controlled or sequential exposure and five from vaccination. Of 418 retained records in these series, 406 retain an unflagged reference and two later profiles. The index holds 3,168 observations. Labels can overlap across series and tissues.',
                'Sixteen of the 19 series pass the matrix screen alone. See the [series review](rna-quality.md), [group checks](rna-quality.csv) and [technical criteria](../docs/rna-quality.md). Viral-load availability has no effect on selection.',
                '## Which results should we verify first?',
                '**[Locked shortlist](quality-lock.md)** · [All 31 decisions](quality-lock.csv). Only the Davenport validation result has a matching local RNA series among the three priorities. It reuses Duke DEE2. The table and arrays agree on 101 of 102 observations. Reassess the one missing baseline.',
                'The [outcome-level appraisal](risk-of-bias.md) covers 25 reports from the requested selections and six separate checks. '
                'None met the low-risk criteria. Prioritize [Gentile](risk-of-bias.html#J039) for the IL-10 series, '
                '[Davenport](risk-of-bias.html#J047) for the reused Huang expression series and [Lillie](risk-of-bias.html#J032) for the vaccinated T-cell group. '
                'Each still has some concerns. [Filter all results](risk-of-bias.html) · [Audit guide](../docs/bias-audit.md)',
                'The [FLU010 single-cell result](risk-of-bias.html#C174) describes placebo recipients. Vaccinated comparators are separate. The figure and supplement leave the exact paired count unresolved. '
                'One of the 19 original infection reports, [Walters 2025](risk-of-bias.html#J013), includes both vaccination groups. '
                'The [viral-load audit](viral-load.md) gives the evidence for each controlled resource.',
                '## Ancillary viral measurements',
                'Walters has 296 participant-days for 74 people. All are represented by at least one of [541 strict RNA matches](walters-days.csv). '
                'The [published scale](../docs/linkage.md#walters-qpcr-scale-and-zeros) is GAPDH-normalized 40 − ΔCt. The 168 zeros remain unexplained. In Duke DEE2, '
                '17 people contributed 355 blood RNA samples. Of 118 scheduled follow-up pairs, 33 have a numeric titer and 85 have an upper limit. '
                'A [companion report](../docs/linkage.md#duke-titer-units-and-collection-times) explicitly labels 12 of those numeric titers as log₁₀ TCID₅₀/mL. Nine pairs have matching reported hours. No simultaneous pair was verified. '
                'Outside the collection, GSE159884 links one baseline nasal sample per person to later vaccine shedding in 82 people. '
                '[Search the linkage ledger](linkage.html) · [All records](linkage-records.csv) · [Methods](../docs/linkage.md)',
                '## Which reports have the clearest participant accounting?',
                "**[Three higher-confidence reports](controlled-quality.md)** link repeated observations to a specific study group. "
                "Muller and Shetty have separate public workbooks covering 21 and eight source labels respectively. Park reports 65 contributors for a different measure. "
                "Two independent pairs of AI readers agreed on each number. No counts are pooled. "
                "[Offline guide](controlled-quality.html) · [Study details](controlled-shortlist.csv)",
                f"The [controlled infection benchmark](controlled-benchmark.md) found all "
                f"{d['controlled_review']['original_coded']} infection-only reports coded as original contributions and "
                f"all {d['controlled_review']['secondary_coded']} secondary analyses before citation tracing. "
                "All were previously known. Retrieval of independent reports remains untested. "
                "The [quality review](controlled-quality.md) found no new higher-confidence cohort in the citation queue. "
                "The [conflict ledger](controlled-conflicts.csv) records both decisions and remaining uncertainty.",
                '## What did the earlier controlled infection review find?',
                f'**{len(explicit)} records under {len(ids(explicit))} POLIS IDs** explicitly describe the same host measure in at least some of the same people. '
                f'Both initial readers saw explicit repetition in {len(both)}. '
                f'A repeated-participant count is available for {len(counted)}. This count can span more than one period and may differ from the denominator of the specific comparison.',
                table(
                    ['What the available evidence supports', 'Records', 'POLIS IDs'],
                    [
                        [f'[{label}]({link})', len(rows), len(ids(rows))]
                        for label, link, rows in [
                            (
                                'Conservative selection after controlled infection',
                                'controlled-records.csv',
                                selected,
                            ),
                            ('Individual follow-up or paired comparison', 'explicit-repeats.csv', explicit),
                            (
                                'Explicit repetition and a repeated-participant count',
                                'repeat-evidence.csv',
                                counted,
                            ),
                        ]
                    ],
                ),
                'Each row narrows the one above. A paper, trial entry and deposit can describe the same people. '
                'A provisional ID may identify a single report. The table cannot establish the number of independent studies or participants. '
                '[See the evidence by ID](controlled-index.md) and [compare conflicting readings](../docs/reconciliation.md).',
                *count_details(d, counted),
                '## What did the review cover?',
                '**Eligibility.** We looked for repeated human host measurements in the same participants after controlled seasonal influenza A infection, trial-assigned influenza vaccination or both. '
                'Vaccination alone can qualify. Self-selected vaccination, natural experiments and natural exposure alone fall outside the [protocol](../docs/protocol.md).',
                f'**Methods.** The original main search used {len(d["queries"])} queries and [supplementary routes](../docs/search-validation.md). '
                f'The {len(expanded["queries"])} routine queries now include two wider vaccination searches. '
                'AI agents screened titles and summaries, then read the best available material in pairs with a third agent for differences. '
                'Available material ranged from title or missing-text records to complete articles. '
                f'The review recorded **{d["human_readings"]:,} human readings**. Agreement between agents cannot establish accuracy.',
                f'**Main review.** Of [**{status["records"]:,} records**](screening.csv), {s["advanced"]:,} advanced and {s["full_attempt_recorded"]:,} received a second-stage assessment. '
                f'The ledger shows {status["included"]:,} included, {status["excluded"]:,} excluded and {status["pending"]:,} unresolved or pending. '
                f'Among the latter, {s["unclear"]:,} were unclear and {s["unavailable"]:,} had insufficient material. '
                f'The [later source check](availability.md) lists {active} active leads separately.',
                f'**Stricter assessment.** [**{len(supported):,} records**](confirmed-records.csv) support assignment, repeated observations and a direct contribution. '
                f'These comprise {paths["infection"]} controlled infection, {paths["vaccine_then_infection"]} vaccination followed by controlled infection and {paths["vaccine"]} assigned vaccination alone. '
                'The [period review](phase-review.md) and [within-person assessment](repeat-evidence.md) narrow the infection evidence further.',
                '## What might the search have missed?',
                f'**[Third panel · citation tracing](citation-benchmark.md)** · {benchmark_summary(d)} '
                f'The readers assessed {traced["reviewed"]:,} reports and left {traced["unclear"]} unclear. '
                'All [three gains](citation-added.csv) were vaccination reports published before 1990. '
                'The sample fell short of the goal of 100 eligible reports and contained no controlled infection reports '
                'without prior vaccination. It cannot establish completeness.',
                table(['Pathway','Eligible','48 + supplementary','With tracing'],
                      [[r['group'],r['denominator'],r['original'] if r['denominator'] else '—',r['expanded'] if r['denominator'] else 'Untested'] for r in traced['pathways']]),
                f'Outside identifiable starting-study families the search rose from {outside["original"]}/{outside["denominator"]} '
                f'to {outside["expanded"]}/{outside["denominator"]}. Only {traced["screening"].get("positive",0)} eligible reports '
                'had a prior positive screen. The [follow-up list](citation-follow-up.csv) flags discrepancies without changing earlier decisions.',
                f'The [citation queue](citation-queue.html) contains **{workload["all"]["queue"]:,} identifiers outside earlier screening**. '
                f'Prioritizing the {workload["two_seeds"]["queue"]:,} with at least two distinct starting publications retained all three gains here, '
                'but missed six of 13 [earlier misses](citation-prior-misses.csv). Keep single links for review.',
                f'**[Second panel · wider searches](expanded-benchmark.md)** · The expanded routes found '
                f'{expanded["fresh"]["expanded"]}/{expanded["fresh"]["denominator"]} '
                f'({float(expanded["fresh"]["expanded_pct"]):.1f}%). The original routes found {expanded["fresh"]["original"]}/{expanded["fresh"]["denominator"]}. '
                'No original match was lost. Every [miss](benchmark-misses.csv) involved assigned vaccination. '
                'The small number of eligible infection reports limits interpretation.',
                table(['Pathway','Eligible','Original combined','Expanded combined'],
                      [[r['group'],r['denominator'],r['original'],r['expanded']] for r in expanded['pathways']]),
                f'Of {expanded["fresh"]["expanded"]} retrieved reports, {expanded["screening"].get("positive",0)} '
                'had a positive decision in one of the earlier screening ledgers. The '
                f'[{len(expanded["follow_up"])} reports for follow-up](benchmark-follow-up.csv) include misses and '
                'retrieved reports with unresolved evidence or conflicting decisions. The original votes remain intact.',
                f'The original routes located [**{found} of {total} external reports**](reference-coverage.md) in a frozen retrospective comparison. '
                'The only controlled infection report lacked a confirmed PMID. This panel cannot estimate retrieval for indexed controlled infection studies. '
                f'[Two vaccine searches](reference-recovery.md) retrieved {recovered} of the {len(misses)} known misses after the team saw them. '
                f'Replaying all expanded routes on those known reports gave {known["expanded"]} of {total}. '
                'That diagnostic cannot validate the amended strategy or establish [screening sensitivity](../docs/ai-screening.md).',
                f'The [additional screen](additional-review.md) lists {len(extra):,} provisional reports after publication holds. '
                'They have a different evidence standard. Keep them separate from the main totals and check [publication notices](publication-status.md) before reuse.',
                '## What can be reproduced?',
                f'The [local collection](../docs/host-collection.md) indexes **{h["samples"]:,} sample rows from {h["series"]} series** across {h["union_genes"]:,} human Gene IDs. '
                f'{h["shared_genes"]:,} appear in all series. Units and study time origins differ. '
                f'Of {assessed:,} assessed rows, {h["paired_support"]:,} have paired report and deposit support across the controlled group ({paired["Challenge"]:,}) and vaccination group ({paired["Vaccine"]:,}). '
                f'Among paired rows, **{h["paired_and_both_infection_records"]:,} pass the conservative infection criteria for both sources**. '
                f'Across all assessed rows, {h["six_domains"]:,} pass all six appraisal domains. '
                f'The remaining {h["paired_not_assessed"]:,} rows lack a paired assessment. '
                'The [source register](host-collection.csv) distinguishes absent genes from missing values.',
                'Use this edition to find records and check their provenance. It provides no pooled effect estimate. '
                'Study overlap, use-specific permissions, independent validation and release approval remain open. '
                '[Work packages](../docs/work-packages.md) · [How to reproduce the checks](../docs/update.md) · [Report a correction](../CONTRIBUTING.md)',
            ]
        )
        + '\n'
    )
