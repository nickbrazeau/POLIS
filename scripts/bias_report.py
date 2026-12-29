"""Publish the result-specific assessments separately from the earlier search benchmark."""

from __future__ import annotations

from collections import Counter
import csv
from html import escape
import io

import bias_review as review
from catalog import ROOT, indexed, plain_cell, require
from render import GENERATED, table
from screening import as_csv

SUPPLEMENT = 'https://ars.els-cdn.com/content/image/1-s2.0-S2211124725010836-mmc1.pdf#page=10'
ARCHIVE = '../' + review.BASE.relative_to(ROOT).as_posix() + '/'
PANELS = {
    'infection': 'Original infection panel',
    'sequential': 'Sequential panel',
    'shortlist only': 'Additional shortlist',
    'candidate': 'Later candidate',
    'named report': 'Named report',
    'sequential check': 'Other sequential check',
    'prior check': 'Earlier boundary case',
}
GRADES = [*review.RISK]
TOOLS = 'https://www.nhlbi.nih.gov/health-topics/study-quality-assessment-tools'


# Keep the archived grades, ballots and contributor denominator. The later file check
# supersedes a factual claim about complete visits, not the adjudicators' historical votes.
BASELINE_NOTE = (
    '28 December data check. Davenport Table 1 and the matching blood arrays show 101 of 102 '
    'classifications, with one missing baseline. All 17 people have repeats and 16 have six results.'
)
WINDOW_NOTES = {
    'period': 'The window includes two planned references and four later visits. One baseline is missing in Table 1.',
    'missing': BASELINE_NOTE + ' Reassess the archived low missing-data concern before use.',
}


def decision_note(key, original):
    if key == 'J047':
        return BASELINE_NOTE + ' The earlier conclusion about complete coverage is superseded. Archived reasoning follows. ' + original
    return original


def publication(pmid):
    return f'https://pubmed.ncbi.nlm.nih.gov/{pmid}/'


def report(data, key):
    t = data['targets'][key]
    r = data['current'][key]
    s, info, context = data['sources'][key], data['scope'][key], data['context'][key]
    z = r['decision']
    level = review.overall(z)
    return dict(
        item=key,
        pmid=t['pmid'],
        doi=t['doi'],
        citation=t['citation'],
        study_ids=context['applicable_ids'],
        panel=t['panel'],
        shortlist=t['shortlist'],
        result_code=info['exposure'],
        result_exposure=review.EXPOSURE[info['exposure']],
        target_group=info['target_group'],
        parent_design=info['parent_design'],
        study_context=info['study_context'],
        other_groups=info['other_groups'],
        outcome=t['outcome'],
        population=t['population'],
        window=t['window'],
        arm_reason=info['reason'],
        overall_code=level,
        overall=review.RISK[level],
        priority=review.priority(z, s, context),
        repeat=z['repeat'],
        repeat_evidence=review.REPEAT[z['repeat']],
        repeat_people=z['people'],
        repeat_reason=BASELINE_NOTE if key == 'J047' else z['repeat_reason'],
        repeat_lines=z['repeat_lines'],
        **{k: z[k] for k in review.DOMAINS},
        form=review.FORM[t['tool']],
        responses=z['items'],
        review_set=r['batch'],
        clarified_item=data['clarifications'].get(key, {}).get('resolution', {}).get('question', ''),
        registries=t['registries'],
        overlap=context['overlap'],
        verification=(
            'Check why these six visits were selected and reassess the missing baseline. Count the reused group once.'
            if key == 'J047' else context['verification']
        ),
        source_level=s['level'],
        notice_or_interests=data['interests'][key]['disclosure'],
        earlier_accounting_repeat=context['accounting_repeat'],
        earlier_accounting_people=context['earlier_count'],
        publication_url=publication(t['pmid']),
        source_url=s['url'],
    )


def locators(data, key, lines):
    evidence = data['all_evidence'][key]
    labels = []
    for i in review.refs(lines, len(evidence)):
        r = evidence[i - 1]
        require(r['line'] == str(i), 'Mismatched line reference')
        labels.append(f'{i} {r["source"]} · {r["locator"]}')
    return ' | '.join(labels)


def domain_rows(data, key):
    case = data['current'][key]
    z = case['decision']
    for k, choice in zip(review.DOMAINS, z['sources'][1:]):
        yield dict(
            item=key,
            pmid=data['targets'][key]['pmid'],
            review_set=case['batch'],
            domain=k,
            **{review.READERS[i]: case['opinions'][role][k] for i, role in enumerate('ABC')},
            resolved=z[k],
            judgment=review.RISK[z[k]],
            retained=choice,
            reason=WINDOW_NOTES.get(k, z[k + '_reason']) if key == 'J047' else z[k + '_reason'],
            lines=z[k + '_lines'],
            locators=locators(data, key, z[k + '_lines']),
            source_url=data['sources'][key]['url'],
        )


def checklist(data, key):
    case = data['current'][key]
    t = data['targets'][key]
    raw = data['batches'][case['batch']]['resolutions'][key]
    correction = data['clarifications'].get(key, {})
    for i, question in enumerate(review.QUESTIONS[t['tool']], 1):
        val = case['decision']['items'][i - 1]
        recheck = correction if correction and correction['resolution']['question'] == str(i) else {}
        yield dict(
            item=key,
            pmid=t['pmid'],
            review_set=case['batch'],
            tool=t['tool'],
            question=i,
            label=question,
            **{review.READERS[j]: case['opinions'][role]['items'][i - 1] for j, role in enumerate('ABC')},
            full_round=raw['items'][i - 1],
            **{'check_' + role: recheck[role]['answer'] if recheck else '' for role in review.READERS},
            resolved=val,
            answer=review.ANSWER[val],
            targeted_reason=recheck['resolution']['reason'] if recheck else '',
            targeted_lines=recheck['resolution']['lines'] if recheck else '',
        )


def adjudications(data):
    for idx, batch in data['batches'].items():
        for key, raw in batch['resolutions'].items():
            v = batch['votes'][key]
            first, second, third = (v[role] for role in 'ABC')
            a, b, r = (review.item_values(x) for x in (first, second, raw))
            to_resolve = review.compare(first, second)
            changed = [k for k in a if a[k] == b[k] and r[k] != a[k]]
            yield dict(
                item=key,
                pmid=data['targets'][key]['pmid'],
                review_set=idx,
                used_full_round='yes' if data['current'][key]['batch'] == idx else 'no',
                first=review.overall(first),
                second=review.overall(second),
                preliminary=review.overall(third),
                resolved_overall=review.overall(raw),
                disagreements='|'.join(to_resolve),
                agreement_revised='|'.join(changed),
                changed_from_preliminary='|'.join(review.compare(third, raw)),
                selection_codes=raw['sources'],
                reason=decision_note(key, raw['decision']),
                decision_lines=raw['decision_lines'],
                decision_locators=locators(data, key, raw['decision_lines']),
                later_item_check=data['clarifications'][key]['resolution']['reason']
                if key in data['clarifications'] and idx > 3
                else '',
            )


def updates(data):
    for key, case in data['current'].items():
        if case['batch'] <= 3:
            continue
        initial = data['first'][key]
        first = initial['decision']
        full = data['batches'][case['batch']]['resolutions'][key]
        current = case['decision']
        yield dict(
            item=key,
            pmid=data['targets'][key]['pmid'],
            initial_set=initial['batch'],
            expanded_set=case['batch'],
            prior_sets='|'.join(
                str(i) for i, x in data['batches'].items() if i != case['batch'] and key in x['resolutions']
            ),
            initial_overall=review.overall(first),
            expanded_overall=review.overall(full),
            initial_repeat=first['repeat'],
            expanded_repeat=full['repeat'],
            initial_people=first['people'],
            expanded_people=full['people'],
            full_round_changes='|'.join(review.compare(first, full)),
            clarification_changes='|'.join(review.compare(full, current)),
            initial_form=first['items'],
            expanded_form=full['items'],
            current_form=current['items'],
            initial_reason=first['decision'],
            expanded_reason=full['decision'],
            final_note=data['clarifications'].get(key, {}).get('resolution', {}).get('reason', ''),
        )


def group_rows(data):
    for k, row in data['scope'].items():
        t = data['targets'][k]
        yield dict(
            item=k,
            pmid=t['pmid'],
            panel=t['panel'],
            study_ids=data['context'][k]['applicable_ids'],
            outcome=t['outcome'],
            population=t['population'],
            window=t['window'],
            **{role: q['exposure'] for role, q in data['group_votes'][k].items()},
            result_code=row['exposure'],
            result_exposure=review.EXPOSURE[row['exposure']],
            **{
                field: row[field]
                for field in (
                    'parent_design',
                    'study_context',
                    'target_group',
                    'other_groups',
                    'reason',
                    'lines',
                )
            },
            locators=locators(data, k, row['lines']),
            source_url=data['sources'][k]['url'],
        )


def evidence_rows(data):
    """Locators and short coordinator notes only. No packet text or participant values."""
    notes = {
        (r['item'], r['line']): r['note']
        for x in ('notes.csv', 'expanded/notes.csv')
        for r in review.table(review.BASE / x)
    }
    note = data['additional_note']
    notes[note['item'], str(note['line'])] = note['note']
    for k, evidence in data['all_evidence'].items():
        for line in evidence:
            entry = data['supplement_notes'].get((k, line['line']), {})
            source = entry.get('url', data['sources'][k]['url'])
            extra = entry.get('note', notes.get((k, line['line']), ''))
            if line['source'] == 'Disclosure':
                extra = data['interests'][k]['disclosure']
            if line['source'] == 'Linked report':
                source = data['sources'][note['source']]['url']
            if line['source'] == 'Registry':
                code = line['locator'].split()[0]
                source = data['registries'][code]['url']
            yield dict(**line, pmid=data['targets'][k]['pmid'], context=extra, source_url=source)


def export(rows):
    result = list(rows)
    require(result, 'No appraisal records')
    for row in result:
        for k, value in row.items():
            plain_cell(str(value), k, 'appraisal export')
    return as_csv(list(result[0]), result)


def sample_fields(data):
    for p in data['biosamples']:
        yield dict(
            accession=p['accession'],
            assay=p['assay'],
            url=p['url'],
            records=p['records'],
            placebo_labels=p['treatment'].get('placebo', ''),
            vaccine_labels=p['treatment'].get('vaccine', ''),
            baseline_labels=p['visits'].get('D-1', ''),
            day_28_labels=p['visits'].get('D28', ''),
            load_term_hits=p['load_terms'],
            verified_numeric_visit_link='no',
            annotation_fields='|'.join(p['attributes']),
            linked_at=p['linked_at'],
            linked_sha256=p['linked_sha256'],
            response_hashes='|'.join(r['sha256'] for r in p['responses']),
        )


def clinical_summary(rows):
    """Keep the earlier appraisal immutable and use the same update for CSV, HTML and JSON."""
    out = [dict(r) for r in rows]
    for row in out:
        if row['accession'] == 'GSE73072':
            row.update(
                verified_numeric_visit_link='yes',
                report_evidence=(
                    'Nine DEE2 numeric titers in two clinical tables have a matching person, day and '
                    'reported hour in the nasal archive and the identical GSE52428 blood arrays.'
                ),
                record='Huang 2011, Woods 2013, Liu 2016 and Sobel Leonard 2016',
                locator='Huang S2A, Sobel Leonard Table 1 and specimen descriptions, GSE52428 time point',
                support='https://pmc.ncbi.nlm.nih.gov/articles/PMC5126380/#T1',
            )
            row['caution'] = (
                'DEE2 only. The later review linked all 17 people and 355 RNA samples. '
                'Of 118 scheduled follow-up pairs, 33 have numeric titers. A companion table gives '
                'log10(TCID50/mL) for 12. Nine have matching reported hours. No common timestamp was verified.'
            )
        elif row['accession'] in {'GSE253685', 'GSE253686'}:
            pbmc = row['accession'] == 'GSE253685'
            row.update(
                verified_numeric_visit_link='yes',
                measure='Nasomucosal qPCR by study day',
                report_evidence='Supplement S1 gives four clinical entries per person. S16 repeats 60 visits for Figure 3.',
                locator='S1 Sheet1 AD–AG, S16 Figure 3 sheets and Figure S6 caption on page 8',
                support='https://www.ebi.ac.uk/biostudies/literature/studies/S-EPMC12375958',
                caution=(
                    ('266 same-day PBMC matches, 257 strict. Day 5 has no S1 value. ' if pbmc else
                     '284 same-day nasal matches, all strict. ')
                    + 'Count shared visits once. The reported scale is GAPDH-normalized 40 − ΔCt. Zero codes and the tested denominator remain unresolved.'
                ),
            )
        elif row['accession'] == 'GSE299820':
            row['caution'] = (
                'All 755 bulk columns map to submitted records. No subject and visit key was verified. '
                'The 44 single-cell records are separate. Older code comments are excluded.'
            )
    return out


def tables(data):
    cases = list(data['targets'])
    return {
        'risk-of-bias': [report(data, k) for k in cases],
        'bias-domains': [r for k in cases for r in domain_rows(data, k)],
        'bias-items': [r for k in cases for r in checklist(data, k)],
        'bias-adjudications': list(adjudications(data)),
        'bias-updates': list(updates(data)),
        'bias-evidence': list(evidence_rows(data)),
        'result-groups': list(group_rows(data)),
        'viral-load': clinical_summary(data['availability']),
        'flu010-annotations': list(sample_fields(data)),
    }


def name(row):
    author, _, year = row['citation'].rsplit(' ', 2)
    return author + ' ' + year


def md_reference(row):
    return f'[{name(row)}]({row["publication_url"]}) · [{row["item"]}](risk-of-bias.html#{row["item"]})'


def md_report(data, stats, rows):
    reports = indexed(rows, 'item')
    a, b, c, p, x = (stats[k] for k in ('infection', 'sequential', 'shortlist', 'primary', 'other'))
    now = stats['result_groups']['I']
    body = [
        GENERATED + '# Risk of bias in longitudinal host measurements',
        f'**Edition {stats["edition"]}** · [Interactive report](risk-of-bias.html) · [All outcomes](risk-of-bias.csv) · [Group decisions](result-groups.csv) · [Viral load](viral-load.md) · [Protocol](../docs/bias-protocol.md)',
        '**No assessed result met the low-risk criteria.** Two AI readers and a separate AI adjudicator assessed one specific result per report. No person has verified these judgments. The question concerns the reliability of a descriptive series or change within a group. A rating applies only to that outcome, population and window.',
        '## Which results to verify first',
        '**[28 December verification shortlist](quality-lock.md).** Davenport Table 1 and the local RNA records show 101 of 102 results. The original assessment assumed complete visits. Its missing-data judgment needs review.',
        'The original priorities had direct or paired observations, a supported number of contributors, article evidence and low concerns for group, period and missing data. All three have some concerns overall. A secondary analysis uses the same cohort as another paper.',
        table(
            ['Report', 'Selected measurement', 'Repeat contributors', 'What still needs checking'],
            [
                [
                    md_reference(reports[k]),
                    reports[k]['outcome'],
                    reports[k]['repeat_people'],
                    reports[k]['verification'],
                ]
                for k in p['leads']
            ],
        ),
        'For host gene expression, Davenport reuses the Huang cohort as external validation. Count that cohort once. Gentile relies on a publisher article reading recorded in notes without an archived article hash. Lillie describes a vaccinated group with a pre-challenge reference. Its specific T-cell result does not establish a vaccine effect.',
        '## Original selections and later evidence',
        table(
            [
                'Selection',
                'Reports',
                'Low',
                'Some concerns',
                'High',
                'Indeterminate',
                'Outside target',
                'With repeat count',
            ],
            [
                [label, g['reports'], *[g['risk'][k] for k in GRADES], g['counted']]
                for label, g in [
                    ('Original infection panel', a),
                    ('Sequential panel', b),
                    ('Earlier reporting shortlist', c),
                    ('Distinct reports in these selections', p),
                    ('Separate checks', x),
                    ('Current infection-only results across all selections', now),
                ]
            ],
        ),
        'Park belongs to both the original infection panel and the three-report shortlist. The latter also includes Muller and Shetty. Their supported repeat counts are useful for checking the reporting of specific measurements. Each has some concerns about bias. The six additional checks include the named molecular report, the later Potter candidate, three other sequential reports and one boundary case with no eligible result.',
        f'The earlier [benchmark](controlled-benchmark.md) stays fixed. Of the {a["reports"]} reports it grouped under infection, {stats["historical_infection_only"]["reports"]} retain that designation for the selected outcome. [Walters 2025](risk-of-bias.html#J013) includes both vaccination groups. Adding the two other shortlist reports and the named FLU010 result gives {now["reports"]} infection-only results across the full review. This is a classification by result, with overlapping cohorts. It does not create a new search denominator.',
        '## FLU010 and the single-cell analysis',
        '[Thistlethwaite 2025, PMID 40966076](https://www.sciencedirect.com/science/article/pii/S2211124725010836#fig1) reports ten placebo participants in the main single-cell comparison, seven with high and three with low cumulative viral load. The text describes four vaccinated comparators separately. We follow the Figure 1 legend because the text switches the panel letters for RNA and accessibility.',
        f'**Individual follow-up is documented. The exact paired count is unresolved.** The figure reports 20 samples from ten people. [Table S1]({SUPPLEMENT}) lists 21 single-cell RNA samples from 12 placebo contributors after quality checks. Ten pairs and two more contributors would require at least 22 samples if the populations were the same. The [code](https://doi.org/10.5281/zenodo.16618571) suggests that the summary and the paired analysis may apply different filters. We could not reconcile their membership. A [fresh review]({ARCHIVE}supplement/set6/resolutions.csv) found indeterminate risk for this change, primarily because losses cannot be assessed.',
        '[The parent trial](https://clinicaltrials.gov/study/NCT03883113?tab=results) included vaccination and placebo. [Monitoring](risk-of-bias.html#J050), the [primary single-cell result](risk-of-bias.html#C174) and [whole-blood records](viral-load.md) have different denominators. A [parent correction](https://www.sciencedirect.com/science/article/pii/S2666524725000023) mentions the appendix and an author name in the affiliations. It does not specify a revision to participant counts. The appendix versions were not compared. Earlier cautions on parent counts remain in force.',
        '## All reviewed outcomes',
        'Repeat contributors are people with at least two observations of this measure. A dash means the exact count remains unverified or the outcome is outside scope. Such counts cannot establish complete visits, confirmed infection or independent cohorts.',
    ]
    for title, group in [
        ('Original infection panel', a),
        ('Sequential panel', b),
        (
            'Other reports from the reporting shortlist',
            {'members': [k for k in c['members'] if k not in a['members']]},
        ),
        ('Separate checks', x),
    ]:
        body.extend(
            [
                '### ' + title,
                table(
                    [
                        'Paper',
                        'Selected result',
                        'Exposure for this result',
                        'People',
                        'Overall',
                        'Next check',
                    ],
                    [
                        [
                            md_reference(r),
                            r['outcome'],
                            r['result_exposure'],
                            r['repeat_people'] or '—',
                            r['overall'],
                            r['priority'],
                        ]
                        for r in [reports[k] for k in group['members']]
                    ],
                ),
            ]
        )
    agreement = stats['agreement']['current']
    body.extend(
        [
            '## How to audit a result',
            f'The [NHLBI forms]({TOOLS}) guided appraisal. The case series form covers descriptive profiles. The before–after form covers within-group changes. All questions were answered. Six local domains determine the overall rating, with a serious threat taking precedence over unresolved information, then some concerns, then low risk. No scores were summed. These adaptations lack external validation. This review cannot assess vaccine efficacy or substitute for an effect-specific RoB 2 assessment.',
            f'On the current full readings of {p["reports"]} distinct requested reports, the first two readers agreed on {agreement["overall_same"]} overall ratings, {agreement["domain_same"]}/{agreement["domain_total"]} domain judgments and {agreement["checklist_same"]}/{agreement["checklist_total"]} questions. They agreed on a positive count for {agreement["positive_count_same"]} of {agreement["any_positive_count"]} reports where either supplied one. Shared models, excerpts and coordinator notes allow correlated errors.',
            f'Additional evidence prompted full new readings of {stats["reassessed"]} of {stats["total"]} reports. The FLU010 single-cell result was reassessed twice. The overall judgments changed for {stats["revised_overall"]} reports. Two later item checks clarified the enrollment sequence for Park and corrected the serum follow-up denominator for Gould. Neither changed an overall rating. See the [audit trail](../docs/bias-audit.md) and [reviewer instructions](../docs/bias-reading.md).',
            '[Domain reasons](bias-domains.csv) · [Form answers](bias-items.csv) · [Adjudications](bias-adjudications.csv) · [Reassessments](bias-updates.csv) · [Evidence locators](bias-evidence.csv) · [Exposure decisions](result-groups.csv) · [Linked sources]('
            + ARCHIVE
            + 'sources-linked.csv) · [Registration timeline]('
            + ARCHIVE
            + 'registries.csv)',
        ]
    )
    return '\n\n'.join(body) + '\n'


def md_viral(data, rows):
    n = sum(r['host_rows'] > 0 for r in rows)
    count = sum(r['host_rows'] for r in rows)
    check = data['annotation_check']
    ox = check['oxford']
    return (
        '\n\n'.join(
            [
                GENERATED + '# Viral load and the omics studies',
                '**27 December 2026** · [Source checks](viral-load.csv) · [Expression coverage](host-collection.csv) · [Result-level review](risk-of-bias.html) · [Study evidence](evidence.md)',
                f'**Two cohorts have linked clinical series.** Among {count:,} controlled-group RNA rows from {n} series, 617 belong to Walters participants and 355 to Duke DEE2 participants with verified clinical data. Some RNA visits lack a corresponding measurement. No common specimen collection time was verified. The expression file is unchanged.',
                '[Search all records and resources](linkage.html) · [Record ledger](linkage-records.csv) · [Release ledger](linkage-series.csv) · [Coverage](linkage-summary.json) · [How the links were checked](../docs/linkage.md)',
                '## Verified links',
                '**Walters 2025.** [Supplement S1](https://www.ebi.ac.uk/biostudies/literature/studies/S-EPMC12375958) provides 296 participant-days across 74 people. It links to 550 RNA samples by participant and study day. The [strict set](walters-days.csv) covers all 296 days with 257 PBMC and 284 nasal samples. Count each visit once. The 67 day-5 PBMC samples are linked to the participant only.',
                'The [article](https://pmc.ncbi.nlm.nih.gov/articles/PMC12375958/#F3) reports GAPDH-normalized 40 − ΔCt. Two entries exceed 40 in both S1 and S16. Retain the original scale. The [measurement review](../docs/linkage.md#walters-qpcr-scale-and-zeros) found 168 numeric zeros with no documented reason. The [J013 appraisal](risk-of-bias.html#J013) concerns serum proteins in a mixed cohort, a different outcome.',
                '**Duke DEE2.** [Huang Table S2A](https://doi.org/10.1371/journal.pgen.1002234.s020) has ten labeled day columns from −2 to 7. It gives 34 numeric titers, 85 upper limits and 51 nondetections. Of 119 follow-up results, 118 have a scheduled RNA draw. There are 33 numeric pairs across 13 people and 85 upper limits. A further numeric result lacks a matching draw. The 34 reference pairs are separate.',
                '[Sobel Leonard Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC5126380/#T1) explicitly reports log₁₀ TCID₅₀/mL for 12 of the 33 numeric pairs, involving seven people. This scale is inferred for the other 21. [Nine pairs across six people](../docs/linkage.md#duke-titer-units-and-collection-times) share a reported hour. [Liu Figure 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/#Fig2) supplies nominal schedules only. No elapsed interval is verified.',
                'The [overlapping releases](../docs/linkage.md) share original array files. Count DEE2 once, including [Davenport’s validation series](risk-of-bias.html#J047). No other Duke cohort inherited the clinical table. The original Huang outcome received [some concerns](risk-of-bias.html#J069) in the separate result appraisal. That judgment does not validate this pairing rule.',
                '**Live vaccine in The Gambia.** In [GSE159884](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE159884), 82 baseline nasal RNA samples have [later shedding measurements](https://pmc.ncbi.nlm.nih.gov/articles/PMC8714852/) for three components on days 2 and 7. The private table keeps 284 above-floor amounts, 207 floor codes and one below-floor result held for review. The [correction](https://pmc.ncbi.nlm.nih.gov/articles/PMC8861827/) concerns Figure 3B. The linkage uses the authors’ table. This single-time RNA resource is outside the longitudinal collection.',
                '## Where a key or source is missing',
                '**FLU010.** [Thistlethwaite et al.](https://www.sciencedirect.com/science/article/pii/S2211124725010836#fig1) summarize serial PCR measurements as area under the curve, a measure of cumulative burden. The paper distinguishes low, moderate and high viral load. A category summarizes the course over time. It gives no amount at the day-28 host visit.',
                f'The [main single-cell comparison](risk-of-bias.html#C174) describes seven high and three low placebo recipients, and four vaccinated comparators separately. [Tables S1 and S2]({SUPPLEMENT}) give broader totals for single-cell RNA after quality checks. They count 12 placebo contributors with 21 samples and six vaccinated contributors with 11 samples. The paired count is unresolved. The tables give group totals only.',
                'The [clinical release](https://doi.org/10.5061/dryad.rr4xgxdgt) lists `admb.xlsx`, a microbiology workbook. The [version 9 directory](https://datadryad.org/api/v2/versions/333988/files) and documentation were accessible. The workbook requires authorized download. The [authors’ analysis archive](https://doi.org/10.5281/zenodo.16618571) refers to separate metadata and cumulative burden files. It lacks the required mapping inputs.',
                'Ten placebo archive labels have one single-cell RNA record at each time. This agrees with the figure count but does not establish analysis membership. Six historical comments correspond to 12 sample aliases in a secondary list. These comments cannot verify current burden classes or daily values. Library and sample labels are unsafe to interchange. [See the reconciliation](../docs/linkage.md#flu010).',
                '**Earlier NIH study.** [Walters 2019](https://pmc.ncbi.nlm.nih.gov/articles/PMC6520452/) reports detection and duration. These alone do not quantify load.',
                f'**Oxford.** The GEO flag describes [any shedding](https://pmc.ncbi.nlm.nih.gov/articles/PMC4281383/#Fig1) over follow-up. There are {ox["positive"]} positive and {ox["negative"]} negative annotations across 88 submitted samples, of which 86 are retained. These counts describe sample labels. The [daily clinical table](https://pmc.ncbi.nlm.nih.gov/articles/PMC3369564/#CIS327TB1) uses volunteer numbers. The expression labels are letters. No documented translation was verified. A positive flag gives no amount or date.',
                '## FLU010 sample annotations',
                'We checked four linked BioSample releases. The single-cell deposits have treatment and time labels. We found no explicit field for viral load or its three categories in any of the four. A dash means that an attribute was unavailable. Counts refer to submitted records and can exceed the numbers passing quality checks.',
                table(
                    [
                        'Project',
                        'Assay',
                        'Submitted records',
                        'Placebo labels',
                        'Vaccine labels',
                        'Baseline labels',
                        'Day 28 labels',
                    ],
                    [
                        [
                            f'[{t["accession"]}]({t["url"]})',
                            t['assay'],
                            t['records'],
                            *[
                                t[field] or '—'
                                for field in (
                                    'placebo_labels',
                                    'vaccine_labels',
                                    'baseline_labels',
                                    'day_28_labels',
                                )
                            ],
                        ]
                        for t in sample_fields(data)
                    ],
                ),
                f'The bulk project mirrors GSE299820. The methods report 289 samples. [Tables S1 and S2]({SUPPLEMENT}) give 289 placebo and 410 vaccine samples. The 699 in these tables and 755 deposited records cannot be reconciled without further documentation. These releases must not be added together. [Field audit](flu010-annotations.csv) · [Source fingerprints]({ARCHIVE}supplement/metadata.json) · [Audit method](../docs/bias-audit.md)',
                '## Controlled sources in the host inventory',
                f'These {len(rows)} accessions link to {len({r["inventory_pmid"] for r in rows})} named papers in the [source inventory](host-sources.csv). Some draw on the same participants. Rows in the local file include earlier observations and repeated visits. Zero means that the accession contributed no expression rows to that file. This table retains the earlier controlled inventory. The [full screen](linkage.html) also covers vaccination and additional reports.',
                table(
                    [
                        'Source and host rows',
                        'Evidence in the literature',
                        'Sample annotation',
                        'Interpretation',
                    ],
                    [
                        [
                            f'[{r["accession"]}]({r["deposit_url"]}) · {r["host_rows"]:,}',
                            f'[{r["record"]}]({r["source"]}) · {r["report_evidence"]} {r["locator"]} · [Related source]({r["support"]})',
                            r['annotation'],
                            r['caution'],
                        ]
                        for r in rows
                    ],
                ),
                '## What was verified',
                'The coordinator checked the local host observation fields, the structured sample characteristics or factor columns of nine source sheets, and selected publication supplements. The whole-blood FLU010 check uses the earlier GEO field audit. The current flow cytometry deposit was unconfirmed. A second AI reviewer compared the inventory, source claims and linkage limits. That comparison applied to the earlier targeted metadata audit. The subsequent [linkage check](../docs/linkage.md) used separate programmatic verification. No person has checked either review.',
                'A numerical time series, a peak, cumulative area, shedding duration, PCR positivity and infection category answer different questions. Preserve method, specimen, scale, time basis, missingness and detection limits. Do not infer absent shedding from a missing value or match by row order. Any use requires a documented clinical-to-assay key and appropriate permissions. No participant values appear in the public catalog.',
                '[Field names and hashes]('
                + ARCHIVE
                + 'annotations.csv) · [Companion checks]('
                + ARCHIVE
                + 'annotation-check.json) · [Earlier GEO fields](../data/review/geo_fields.csv) · [Collection schema](../docs/host-collection.md) · [Scope and limits](../docs/bias-audit.md)',
            ]
        )
        + '\n'
    )


def anchor(href, text):
    return f'<a href="{escape(href)}">{escape(text)}</a>'


def badge(code):
    return f'<span class="level grade-{code}">{review.RISK[code]}</span>'


def overview(stats):
    groups = [
        ('Original infection panel', stats['infection']),
        ('Sequential panel', stats['sequential']),
        ('Earlier reporting shortlist', stats['shortlist']),
        ('Separate checks', stats['other']),
    ]
    out = []
    for name_, row in groups:
        grades = row['risk']
        text = ' · '.join(f'{review.RISK[c]} {grades[c]}' for c in GRADES if grades[c])
        bar = ''.join(
            f'<span class="grade-{c}" style="flex:{grades[c]}">{grades[c]}</span>'
            for c in GRADES
            if grades[c]
        )
        out.append(
            f'<div class="bar-row"><b>{name_} <small>({row["reports"]})</small></b>'
            f'<div class="strip" aria-hidden="true">{bar}</div><span class="bar-key">{text}</span></div>'
        )
    return ''.join(out)


def details(data, r):
    e = escape
    k = r['item']
    case = data['current'][k]
    z = case['decision']
    letters = case['opinions']
    groups = data['scope'][k]
    items = list(checklist(data, k))
    domains = []
    for domain in domain_rows(data, k):
        part = domain['domain']
        domains.append(
            f'<li><div><b>{review.LABEL[part]}</b>{badge(domain["resolved"])}</div>'
            f'<p>{e(domain["reason"])}</p><small>Evidence {e(domain["lines"])}</small></li>'
        )
    qrows = ''.join(
        f'<tr><th scope="row">{q["question"]}. {e(q["label"])}</th><td>{q["first"]}</td>'
        f'<td>{q["second"]}</td><td>{q["preliminary"]}</td><td>{e(q["answer"])}</td></tr>'
        for q in items
    )
    recheck = data['clarifications'].get(k, {}).get('resolution')
    correction = (
        (
            f'<p class="correction"><b>Updated answer to question {recheck["question"]}.</b> '
            + e(recheck['reason'])
            + ' Evidence '
            + e(recheck['lines'])
            + '.</p>'
        )
        if recheck
        else ''
    )
    refs = [
        f'<li>{anchor(r["source_url"], r["source_level"])} · {anchor(r["publication_url"], "PMID " + r["pmid"])}</li>'
    ]
    for code in r['registries'].split('|'):
        if not code:
            continue
        reg = data['registries'][code.rstrip('?')]
        refs.append(
            '<li>'
            + anchor(reg['url'], reg['registry'])
            + (' · possible match' if code.endswith('?') else '')
            + f' · Started {reg["started"] or "unknown"} · First posted {reg["first_posted"] or "unknown"}. '
            + e(reg['interpretation'])
            + '</li>'
        )
    for src in data['linked']:
        if src['item'] == k:
            refs.append('<li>' + anchor(src['url'], src['locator']) + ' · ' + e(src['role']) + '</li>')
    evidence = set()
    for field in ('repeat', 'decision', *review.DOMAINS):
        evidence.update(map(int, z[field + '_lines'].split(',')))
    evidence.update(map(int, groups['lines'].split(',')))
    if recheck:
        evidence.update(map(int, recheck['lines'].split(',')))
    sources = [data['all_evidence'][k][n - 1] for n in sorted(evidence)]
    trail = ''.join(f'<li value="{a["line"]}">{e(a["source"])} · {e(a["locator"])}</li>' for a in sources)
    assn = ' · '.join(x for x in [r['parent_design'], r['study_context']] if x)
    ids = r['study_ids'].split('|') if r['study_ids'] else []
    link = ' · '.join(anchor('index.html#' + a, a) for a in ids)
    who = e(r['citation']) + ' · ' + e(k) + ' · PMID ' + r['pmid']
    people = (
        f'{r["repeat_people"]} repeat contributors'
        if r['repeat_people']
        else ('Outside target' if r['repeat'] == 'X' else 'Repeat count unresolved')
    )
    group = 'Core' if k in data['primary'] else 'Separate'
    ps = ' '.join([r['panel'].replace(' ', '_'), group, 'shortlist' if r['shortlist'] == 'yes' else ''])
    diff = ', '.join(review.compare(letters['A'], letters['B'])) or 'None'
    diagnosis = ' · '.join(review.RISK[review.overall(letters[key])] for key in 'AB')
    section = 'supplement/' if case['batch'] == 6 else 'expanded/' if case['batch'] > 3 else ''
    full_path = ARCHIVE + section + f'set{case["batch"]}/'
    tags = [
        k,
        r['pmid'],
        r['doi'],
        r['study_ids'],
        name(r),
        r['citation'],
        r['window'],
        r['population'],
        r['outcome'],
        assn,
        r['result_exposure'],
        r['target_group'],
        r['registries'],
        r['other_groups'],
    ]
    panel = PANELS[r['panel']] + (' · Earlier shortlist' if r['shortlist'] == 'yes' else '')
    main_note = ''
    if k == 'C174':
        main_note = f'<p class="correction"><b>FLU010.</b> Figure 1 reports ten placebo recipients and 20 samples. Four vaccinated comparators are described separately. <a href="{SUPPLEMENT}">Table S1</a> lists 12 placebo contributors and 21 single-cell RNA samples. The exact number of pairs is unresolved. This review uses the assay labels in the legend. <a href="#viral-load">Check viral-load evidence</a>.</p>'
    elif k == 'J013':
        main_note = '<p class="correction"><b>Group correction.</b> This paper remains in the frozen 19-report benchmark. The selected serum analysis includes both vaccination groups.</p>'
    elif k == 'J047':
        main_note = '<p class="correction"><b>28 December correction.</b> <a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC4281383/#Tab1">Table 1</a> has one missing baseline. The archived grade predates this check. Count the Huang cohort once and keep the Oxford derivation data separate.</p>'
    status = ' '.join(
        f'<span title="{review.LABEL[domain]} · {review.RISK[z[domain]]}" class="grade-{z[domain]}">{z[domain]}</span>'
        for domain in review.DOMAINS
    )
    return f"""
    <article data-panel="{e(ps)}" data-exposure="{r['result_code']}" data-grade="{r['overall_code']}"
      data-priority="{e(r['priority'])}" data-search="{e(' '.join(tags))}">
    <a id="{k}"></a>
    <details class="case">
      <summary>
        <span><span class="author">{e(name(r))}</span><small>{k} · PMID {r['pmid']}</small></span>
        <span><b>{e(r['outcome'])}</b><small>{e(r['result_exposure'])} · {people}</small></span>
        <span>{badge(r['overall_code'])}<small>{e(r['priority'])}</small></span>
        <span class="dots" aria-hidden="true">{status}</span>
      </summary>
      <div class="report-body">
        <div class="case-links"><b>{who}</b>{link}{anchor('#' + k, 'Link to result')}{anchor(r['publication_url'], 'PubMed')}</div>
        <p class="eyebrow">{e(panel)}</p>
        {main_note}
        <div class="pair"><div><h3>Who contributed</h3><p><strong>{e(r['population'])}</strong> · {e(r['window'])}.</p>
          <p>{e(r['repeat_reason'])} <small>Evidence {e(r['repeat_lines'])}</small></p></div>
          <div><h3>Group and parent study</h3><p><strong>{e(assn)}</strong></p><p>{e(r['arm_reason'])} <small>Evidence {e(groups['lines'])}</small></p></div>
        </div>
        <p><b>Overlap.</b> {e(r['overlap'])}</p><p><b>Verify.</b> {e(r['verification'])}</p>
        <h3>Six domains</h3><ul class="domains">{''.join(domains)}</ul>
        <details class="inner"><summary>{e(r['form'])} · {len(items)} appraisal questions</summary>
          <p>A and B are the two initial answers. C is the adjudicator’s independent answer. The last column includes targeted checks.</p>
          <table><thead><tr><th>Question</th><th>A</th><th>B</th><th>C</th><th>Current</th></tr></thead><tbody>{qrows}</tbody></table>
          <p class="key">Y Yes · N No · R Not reported · D Cannot determine · A Not applicable</p>{correction}</details>
        <details class="inner"><summary>Adjudication and original readings</summary>
          <p>Full set {case['batch']} · First two ratings in order · {e(diagnosis)}.</p>
          <p>Initial disagreements · {e(diff)}.</p>
          <p>{e(decision_note(k, z['decision']))}</p><p class="key">Evidence {e(z['decision_lines'])}</p>{correction}
          <p>{anchor(full_path + 'votes.csv', 'Locked readings')} · {anchor(full_path + 'resolutions.csv', 'Full decision')}
          {' · ' + anchor('bias-updates.csv', 'Earlier assessment') if case['batch'] > 3 else ''}
          {' · ' + anchor(ARCHIVE + 'clarification/resolutions.csv', 'Later form check') if recheck else ''}</p></details>
        <details class="inner"><summary>Article, registrations, interests and evidence</summary>
          <p><b>Disclosures.</b> {e(r['notice_or_interests'])}</p><ul>{''.join(refs)}</ul>
          <p>These numbers refer to the local reading packet. Use the section and paragraph locators to check the article. See the <a href="bias-evidence.csv">locator index</a>.</p>
          <ol class="trail">{trail}</ol></details>
      </div>
    </details></article>"""


def html(data, stats, reports):
    rows = indexed(reports, 'item')
    template = (ROOT / 'templates/risk-of-bias.html').read_text(encoding='utf-8')

    def options(mapping):
        return ''.join(f'<option value="{escape(k)}">{escape(v)}</option>' for k, v in mapping.items())

    values = {
        'LICENSE': (ROOT / 'LICENSES/MIT.txt').read_text(encoding='utf-8'),
        'EDITION': stats['edition'],
        'CHART': overview(stats),
        'ASSAYS': ''.join(
            '<li><div><b>'
            + anchor(r['deposit_url'], r['accession'])
            + '</b> · '
            + escape(r['label'])
            + '<small>'
            + format(r['host_rows'], ',')
            + ' host rows</small></div><div>'
            + anchor(r['source'], r['record'])
            + ' · '
            + escape(r['report_evidence'])
            + '<small>'
            + escape(r['locator'])
            + ' · '
            + anchor(r['support'], 'Related source')
            + '</small></div>'
            + '<div><b>'
            + escape(r['annotation'])
            + '</b><p>'
            + escape(r['caution'])
            + '</p></div></li>'
            for r in clinical_summary(data['availability'])
        ),
        'CORE': str(stats['primary']['reports']),
        'TOTAL': str(stats['total']),
        'EXPOSURES': options(review.EXPOSURE),
        'GRADES': options(review.RISK),
        'ACTIONS': options(
            {
                k: k
                for k in [
                    'Verify first',
                    'Verify once',
                    'Check limitations',
                    'Resolve uncertainty',
                    'Set aside',
                    'Outside target',
                ]
            }
        ),
        'REPORTS': ''.join(details(data, r) for r in rows.values()),
    }
    for k, v in values.items():
        key = '@@' + k + '@@'
        require(template.count(key) == 1, 'Invalid review page token ' + key)
        template = template.replace(key, v)
    return '\n'.join(line.rstrip() for line in template.split('\n'))


def products(d, controlled):
    """Consume live controlled IDs and host-source entries, never a generated file on disk."""
    prior = indexed(
        list(csv.DictReader(io.StringIO(controlled['catalog/controlled-decisions.csv']))), 'item'
    )
    data = review.replay(prior)
    stats = review.summary(data)
    require(
        d['snapshot'].get('bias_version') == stats['edition']
        and d['controlled_review']['edition'] == stats['earlier'],
        'Review edition mismatch',
    )
    data['availability'] = review.availability(data, d['host_sources'], d['host_collection'])
    results = tables(data)
    reports = results['risk-of-bias']
    out = {f'catalog/{name}.csv': export(rows) for name, rows in results.items()}
    out['catalog/risk-of-bias.md'] = md_report(data, stats, reports)
    out['catalog/risk-of-bias.html'] = html(data, stats, reports)
    out['catalog/viral-load.md'] = md_viral(data, results['viral-load'])

    def embedded(rows):
        return [
            dict(row, study_ids=list(filter(None, row['study_ids'].split('|'))))
            if isinstance(row['study_ids'], str)
            else dict(row)
            for row in rows
        ]

    stats.update(
        reports=embedded(reports),
        viral_load=embedded(results['viral-load']),
        flu010_annotations=results['flu010-annotations'],
        domain_judgments=len(results['bias-domains']),
        checklist_answers=len(results['bias-items']),
        rounds=len(results['bias-adjudications']),
        grade_counts=dict(Counter(r['overall'] for r in reports)),
    )
    return out, stats
