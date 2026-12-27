"""Reader-facing evidence and retrieval results. All tables also have a local CSV."""

from __future__ import annotations

from collections import Counter
from html import escape

from catalog import ROOT, require
import controlled_outputs as out
from controlled_review import BASE, rows
from render import GENERATED, table

H = out.REVIEW
KEYS = {
    'infection': 'Infection only, both reporting roles',
    'original': 'Coded original',
    'secondary': 'Coded secondary',
    'not_starting_publication': 'Outside starting publications',
    'outside_starting_families': 'Outside starting families',
    'independent': 'No prior link',
    'sequential': 'Vaccination then infection',
    'sequential_independent': 'Sequential with no prior link',
    'higher_confidence_panel': 'Higher confidence in panel',
    'higher_confidence': 'Higher confidence across all readings',
    'earlier_control': 'Conservative selection',
    'earlier_repeat': 'Explicit repetition',
    'earlier_infection_repeat': 'Infection only with repetition',
    'earlier_sequential_repeat': 'Sequential with repetition',
    'earlier_count': 'Explicit repetition plus earlier count',
}
# Explanations refer to the selected measure only. Trial-wide totals would have a different scope.
DETAILS = {
    'J036': (
        'Host profiles',
        'The article describes both observations for all 65 members of the reported group.',
        'One reported percentage has an unclear denominator. The registration was first posted after the listed start.',
    ),
    'C094': (
        'Symptom reports',
        'All 21 members of the discovery group contributed repeated reports.',
        'Daily summaries used selected entries, and one report was changed. The separate validation group is excluded. The registry entry first appeared after primary completion.',
    ),
    'C071': (
        'Symptom reports',
        'Each of the eight participants in this report contributed repeated entries.',
        'The trial was still recruiting at capture. Eight describes this report only. A correction addressed an affiliation.',
    ),
}


def studies(tables):
    # Lead with directly inspectable summaries, without ranking study validity by cohort size.
    for r in sorted(tables['shortlist'], key=lambda x: not x['workbook_sha256']):
        measure, strength, caution = DETAILS[r['item']]
        yield dict(
            **r,
            label=r['first_author'].split()[0] + ' et al.',
            observation=measure,
            strength=strength,
            limit=caution,
        )


def citation(r):
    return f'[{r["label"]} ({r["year"]})]({r["url"]}) · {r["polis_id"]}'


def quality_report(tables, stats):
    papers = list(studies(tables))
    repeated = stats['reused']
    candidates = stats['candidates']
    n = stats['resolution']
    return (
        '\n\n'.join(
            [
                GENERATED + '# Controlled infection · evidence for repeated measurements',
                f'**Edition {out.EDITION}** · [Offline reading guide](controlled-quality.html) · [Three reports](controlled-shortlist.csv) · [Search benchmark](controlled-benchmark.md) · [Audit guide](../docs/controlled-audit.md)',
                'The [later outcome review](risk-of-bias.html) found some concerns for each of these three measurements. Use the [group decisions](result-groups.csv) to distinguish active vaccination, placebo and mixed groups.',
                '**Start with these three reports for participant accounting.** Each identifies a group of people who actually supplied the same host measure more than once during the relevant period. Two separate pairs of AI reviewers agreed on each number. Additional checks linked that group to a study registration and examined losses, reuse and publication notices. No person has verified the judgments.',
                table(
                    [
                        'Report and POLIS ID',
                        'Observation',
                        'Repeat contributors',
                        'Linked study',
                        'First posted',
                    ],
                    [
                        [
                            citation(r),
                            r['observation'],
                            r['repeat_contributors'],
                            f'[{r["registry"]}]({r["registry_url"]})',
                            r['posting'],
                        ]
                        for r in papers
                    ],
                ),
                'Use each number only for the indicated observation and group. Do not add these numbers or use them as enrollment, infection counts or complete data for other measures. The selection concerns reporting quality. Clinical validity, generalizability and permission to reuse data require separate assessment.',
                *[
                    f'**{citation(r)}.** {r["strength"]} {r["limit"]} [Article]({r["article_url"]})'
                    + (f' · [Correction]({r["notice_url"]})' if r['notice_url'] else '')
                    + f' · [First reading {r["item"]}]({H}{r["reading"]}/votes.csv) · [Verification {r["check"]}]({H}proof/votes.csv)'
                    for r in papers
                ],
                'Only Park came from the 71 nominated publications. Muller and Shetty came from the separate check of earlier material. The three reports correspond to different registrations. That alone cannot establish disjoint participant groups.',
                '## What the public files corroborate',
                '**Start with Muller and Shetty when you need to check repeated entries.** Both have a public symptom workbook that can be inspected separately from the article. Park has clear reporting of the group, with no matched file for this observation in the material checked.',
                table(
                    ['Report', 'Separate file check', 'Reporting limits'],
                    [
                        [f'[{r["label"]}]({r["comparison_url"]})', r['file_check'], r['reporting_limit']]
                        for r in papers
                    ],
                ),
                'Workbook labels do not verify individual identities. Filled cells can include summaries or amended values. All three earlier assessments left selection and missingness uncertain. No linked file establishes complete follow-up across the wider trial.',
                f'[File checks and limitations](../data/review/history/{out.EDITION}/context/reporting.json) · [Earlier assessments](../data/review/history/{out.EDITION}/context/appraisals.csv) · [Workbook verification](../docs/controlled-audit.md#independent-checks-of-public-files) · [Shetty workbook](symptom-coverage.md)',
                '## Why the shortlist is small',
                'Ten readings initially appeared to account for a complete group in both review rounds. Nine retained the same count. Independent inspection confirmed the full group for five. Two of those five used previously reported observations. Three original reports passed every check.',
                table(
                    ['Reporting question', 'Why it affects selection'],
                    [
                        [
                            'Did the same people supply the same measure?',
                            'A schedule, equal totals at two visits or a group trajectory cannot establish this. One nominated paper, J007, lost individual support on verification.',
                        ],
                        [
                            'Is the group identifiable?',
                            'J029 reported 18 repeat contributors in one group and 16 people in a narrower analysis. Neither count could be assigned to a single registered study.',
                        ],
                        [
                            'Who was omitted?',
                            'C051 reported 24 completing follow-up. That did not establish 24 repeated diaries. J037 changed from 64 to a subgroup of four on verification.',
                        ],
                        [
                            'Are these new observations?',
                            'The counted group in J047 was used for validation. E56-057 described a previously released series. Both are withheld from the shortlist.',
                        ],
                    ],
                ),
                f'[Check every reading](controlled-decisions.csv) · [Count decisions]({H}quality/context.csv) · [Study attribution]({H}quality/attribution.csv) · [Publication notices]({H}quality/notices.csv) · [Later clarifications]({H}followup/clarity.csv)',
                '## What the citation queue contributed',
                f'Of {stats["queue"]:,} identifiers, {stats["metadata"]["abstract"]:,} had abstract metadata, {stats["metadata"]["title"]:,} had titles without abstracts and {stats["metadata"]["missing"]} remained unmatched. The metadata check set priorities. It made no final exclusions.',
                table(
                    ['Last stage reached', 'Identifiers', 'Interpretation'],
                    [
                        [
                            'Metadata only',
                            f'{stats["stages"]["metadata only"]:,}',
                            'No paired eligibility decision',
                        ],
                        [
                            'Paired preliminary reading',
                            f'{stats["stages"]["paired screen"]:,}',
                            'Neither reader recommended detailed assessment',
                        ],
                        [
                            'Detailed paired review',
                            f'{stats["detailed"]:,}',
                            'Includes all escalations and direct clinical referrals',
                        ],
                        [
                            'No matching material',
                            str(stats['stages']['unavailable']),
                            'Retained as unresolved',
                        ],
                    ],
                ),
                f'Two AI readers screened {stats["routing"]:,} identifiers, including an audit of {stats["audit"]} lower-priority records. They escalated {stats["routing_escalated"]}, including all {stats["route_differences"]} preliminary disagreements. Another {stats["detailed"] - stats["routing_escalated"]} went directly to detailed review. A third reader settled {stats["detailed_thirds"]} detailed disagreements.',
                f'Of {stats["updated"]["eligible"]} general screening positives, two were vaccination only. Six initial readings and three [later checks](controlled-follow-up.csv) flagged **{candidates} reports** for the controlled question. {repeated} were secondary analyses. One pooled two groups without separate influenza reporting. One sequential study supported a paired comparison in controls only. None qualified as a new higher-confidence study.',
                table(
                    ['Publication', 'When identified', 'Citation support', 'Why held out'],
                    [
                        [
                            f'[{r["pmid"]}]({r["url"]}) · {r["item"]}',
                            r['stage'],
                            r['seeds'],
                            r['explanation'],
                        ]
                        for r in tables['candidates']
                    ],
                ),
                'Citation support counts distinct starting publications. It carries no weight in the quality judgment. Two of the seven secondary reports had only one starting publication. The initial and later reviews overlap, as can source cohorts.',
                '[Inspect the full queue](citation-queue.html) · [All dispositions](controlled-screening.csv) · [Nine reports](controlled-candidates.csv) · [Two later journal versions](controlled-versions.csv)',
                '## How disagreements were settled',
                f'All **{stats["conflicts"]}** earlier conflicts received a decision or a documented reason to withhold it. Under the broader protocol, including vaccination, {n["eligible"]} qualified, {n["exclude"]} were excluded and {n["unclear"]} lacked enough evidence. An uncertain reading stays open.',
                conflict_table(tables['conflicts']),
                'For controlled infection specifically, nine supported individual repetition, 145 were outside scope and 59 had insufficient evidence. These answers use a different question from general eligibility. They do not change the original 771 inclusions or earlier benchmark scores.',
                f'Both suspected pairs of separate PubMed and DOI entries were confirmed. Among 32 disputed DOIs, 13 identified one publication among the candidates, 12 were shared, five linked duplicate database entries and two associations were rejected. Keeping each original identifier gives {stats["distinct"]:,} provisional publication keys after nine duplicate pairs. This is not a count of studies.',
                f'[Conflict ledger](controlled-conflicts.csv) · [Identifier rulings]({H}identities.csv) · [Aliases and unresolved keys]({H}aliases.csv) · [Frozen decisions]({H}assessment.json)',
                '## What this changes',
                'Use these three records first for participant accounting. Use the [earlier evidence by POLIS ID](controlled-index.md) for context. That selection used different evidence and included registry and repository records. Muller contributes a newly attributed count for P0006 only. P0020 belongs to the external validation comparison. No historical decision or count was overwritten.',
            ]
        )
        + '\n'
    )


def conflict_table(conflicts):
    def row(title, group):
        counts = Counter(r['decision'] for r in group)
        return [
            title,
            len(group),
            counts['eligible'],
            counts['exclude'],
            counts['unclear'],
            sum(r['controlled'] == 'explicit individual repetition' for r in group),
        ]

    return table(
        ['Earlier comparison', 'Cases', 'Eligible', 'Excluded', 'Unclear', 'Explicit infection follow-up'],
        [
            row(label, [r for r in conflicts if r['scope'] == k])
            for k, label in [
                ('additional', 'Additional review'),
                ('second', 'Second panel'),
                ('third', 'Third panel'),
            ]
        ]
        + [row('Total', conflicts)],
    )


def ratio(metric):
    return f'{metric["found"]}/{metric["denominator"]}' if metric['denominator'] else 'Untested'


def interval(metric):
    if not metric['denominator']:
        return '—'
    a, b = metric['binomial_95']
    return f'{a * 100:.1f}–{b * 100:.1f}%'


def metric_table(stats, keys):
    def one(key):
        s = stats[key]
        return [
            KEYS[key],
            ratio(s['discovery']),
            ratio(s['baseline']),
            ratio(s['traced']),
            ratio(s['two_seeds']),
            len(s['added']) if s['members'] else '—',
            interval(s['traced']),
        ]

    return table(
        [
            'Report group',
            'Discovery',
            'Before tracing',
            'After tracing',
            'Two seeds',
            'Added',
            '95% interval',
        ],
        [one(key) for key in keys],
    )


def benchmark_report(review, stats):
    score = review['score']
    groups = score['strata']
    primary = groups['infection']
    diagnostics = score['exploration']
    nomination_count = sum(int(r['records']) for r in rows(BASE / 'selectors.csv'))
    order = list(KEYS)
    require(order == list(groups), 'Unreported clinical benchmark group')
    return (
        '\n\n'.join(
            [
                GENERATED + '# Can the search find controlled infection reports?',
                f'**Search cutoff {score["cutoff"]} UTC** · [Quality shortlist](controlled-quality.md) · [Fixed plan](../docs/controlled-test.md) · [Per publication](controlled-benchmark.csv) · [All estimates](controlled-coverage.csv)',
                f'**Discovery found {ratio(groups["original"]["discovery"])} infection-only reports coded as original contributions.** It also found {ratio(groups["secondary"]["discovery"])} secondary analyses. The frozen panel thus scored {ratio(primary["discovery"])}. Citation tracing added {stats["added"]}. Every report was already known. We could not measure retrieval of previously unseen studies.',
                'The comparison below uses the original classifications. In the [later assessment](risk-of-bias.md), one of the 19 infection reports contains a mixed serum analysis. The later result groups cannot be used as a new validation panel.',
                '## Test on nominated publications',
                f'Three AI selectors submitted {nomination_count} nominations covering {stats["nominated"]} distinct publications. Independent AI readers assessed each one. A third reader settled nine disagreements before matching. No human reviewed the decisions. Reports with vaccination alone cannot enter the controlled infection denominator.',
                metric_table(groups, ['original', 'secondary', 'infection', *order[3:10]]),
                f'The [initial plan](../docs/controlled-test.md#review-before-matching) called for original participant evidence. The [assessment frozen before matching]({H}assessment.json) interpreted this to include direct analyses of existing participants. The narrower result for reports coded as original contributions is shown separately. The verification readers confirmed repetition for all 16. A contribution code does not establish a new cohort. J047 used a previously reported validation group. The four sequential reports establish repetition specifically during the infection period.',
                f'Both original readers supported repetition in {stats["first_agreement"]} of the 19. The separate accounting round confirmed individual repetition in {stats["verified"]}. J007 had group evidence only on reassessment. The search found all of those {stats["verified"]}. Only one of the 19 met every higher-confidence criterion. Two other higher-confidence publications came from earlier material and are shown solely as checks.',
                '## Why the independent result is untested',
                f'{primary["starting_publications"]} of 19 were themselves starting publications. All 19 shared a documented link to a starting family and all were in earlier development material. They fell into **{primary["families"]} linked groups**. These conservative groups can connect several studies. They do not count independent cohorts.',
                f'Citations alone reached {stats["any_citation"]} of the 19. {stats["different_group"]} had at least one citation link whose source was outside the documented group or had no known link. Every one was already present in discovery. **Zero added hits** concerns the incremental value of this one step on this panel.',
                f'A [separate exploratory check](../docs/controlled-extension.md) used 39 completed registry entries and 11 Europe PMC records. The union contained {diagnostics["pool"]} publications, of which 31 already appeared in development material. Of the {diagnostics["read"]} assessed in pairs, four lacked a prior link and fell outside scope. The remaining report concerned vaccination alone and was linked to an existing family. The [selection ledger](controlled-extension.csv) shows why this check added no independent report.',
                '**The 95% combined retrieval goal remains untested for independent controlled infection reports.** The 100-report planning reference was not reached. The table gives two-sided exact binomial reference intervals for combined retrieval after tracing. These assume independent, representative observations. Purposive nominations, linked reports, common indexing and incomplete text mean the intervals cannot establish general sensitivity.',
                '## Positive controls from the earlier evidence map',
                'The earlier [conservative selection](controlled-records.csv) contained 55 records. Only 45 were PubMed publications. Of 24 with explicit repetition, 21 were PubMed publications. The other records were registry entries or deposits outside the publication matcher. Historical eligibility stays fixed here. Six of the 21 lack support under the newer panel reading rules.',
                metric_table(groups, order[10:]),
                'In the 45-report historical comparison, discovery missed J063 and C002. The existing search already covered [J063](https://pubmed.ncbi.nlm.nih.gov/8810602/) through pm7 and an earlier backward reference. This accounts for the change from 43 to 44 reports before the new citation step.',
                'The only remaining miss was the [preprint](https://pubmed.ncbi.nlm.nih.gov/37425926/) C002, previously H0128. One forward citation found its [later journal report](https://pubmed.ncbi.nlm.nih.gov/41593234/). Requiring two starting publications loses that link. The journal report also describes 18 repeat contributors, with incomplete accounting for losses. The paired readers withheld it from the shortlist. PubMed update links and Crossref support publication correspondence. The preprint still counts as missed. P0591 and P0013 remain separate catalog entries.',
                'A second [publication pair](controlled-versions.csv) was already visible via PubMed. These checks came after scoring. They do not merge study identities or supply retroactive retrieval credit.',
                '## Reproduction',
                'The baseline uses the 48 frozen queries, including targeted follow-up, and the existing supplementary methods. Discovery omits the targeted queries. The other runs add one citation step or restrict that step to at least two distinct starting publications. The coverage table gives found and missed IDs for each route. Its final four columns compare the baseline with full tracing. No baseline report was lost.',
                f'[Frozen scores](../data/review/history/{out.EDITION}/evaluation/result.json) · [Review and replay](../docs/controlled-audit.md) · [Nominations]({H}nominations.csv) · [Earlier broad benchmark](citation-benchmark.md)',
            ]
        )
        + '\n'
    )


def card(record):
    item = {k: escape(v) for k, v in record.items() if isinstance(v, str)}
    notice = f' · <a href="{item["notice_url"]}">Correction</a>' if item['notice_url'] else ''
    return f"""<article id="{item['polis_id']}">
<div class="identity"><b>{item['polis_id']}</b><span>{item['journal']} · {item['year']}</span></div>
<h3><a href="{item['url']}">{item['label']}</a></h3>
<p class="measure">{item['observation']}</p>
<div class="metric"><strong>{item['repeat_contributors']}</strong><span>people with repeated observations</span></div>
<p>{item['strength']}</p>
<p class="limit">{item['limit']}</p>
<p class="file-evidence"><strong>{'Workbook check' if item['workbook_sha256'] else 'Article evidence'}</strong> {item['file_check']}</p>
<div class="links"><a href="{item['article_url']}">Article</a><a href="{item['registry_url']}">{item['registry']}</a></div>
<details><summary>Check the evidence</summary>
<p>{item['attribution']}</p>
<p>{item['reporting_limit']}</p>
<p><a href="{item['comparison_url']}">{'Workbook source' if item['workbook_sha256'] else 'Related series'}</a> · <a href="../docs/controlled-audit.md#independent-checks-of-public-files">Review notes</a></p>
<p>Listed start {item['study_start']}. First posted {item['first_posted']}. Status at capture was {item['registry_status'].lower()}.{notice}</p>
<p><a href="{H}{item['reading']}/lines.csv">{item['item']} evidence</a> · lines {item['count_lines'].replace('|', ', ')}<br>
<a href="{H}proof/lines.csv">{item['check']} verification</a> · lines {item['checked_count_lines'].replace('|', ', ')}</p></details>
</article>"""


def chart(groups):
    labels = [
        ('original', 'Coded original'),
        ('secondary', 'Secondary analyses'),
        ('sequential', 'Vaccination then infection'),
        ('higher_confidence', 'Higher confidence'),
        ('earlier_repeat', 'Earlier explicit repeats'),
        ('earlier_control', 'Earlier broader selection'),
    ]
    for key, label in labels:
        s = groups[key]
        count = s['traced']['found']
        n = s['traced']['denominator']
        visual = '<i></i>' * count + '<i class="gap"></i>' * (n - count)
        yield (
            f'<div class="track"><span>{label}</span><div class="bar" aria-hidden="true">{visual}</div>'
            f'<strong>{count}/{n}</strong><small>{len(s["added"])} added</small></div>'
        )


def resolution_rows(records):
    for key, label in [
        ('additional', 'Additional review'),
        ('second', 'Second panel'),
        ('third', 'Third panel'),
        ('', 'All'),
    ]:
        case = [r for r in records if not key or r['scope'] == key]
        n = Counter(r['decision'] for r in case)
        yield (
            f'<tr><th scope="row">{label}</th><td>{n["eligible"]}</td>'
            f'<td>{n["exclude"]}</td><td>{n["unclear"]}</td><td>{len(case)}</td></tr>'
        )


def reading_guide(tables, stats, groups):
    html = (ROOT / 'templates/controlled-quality.html').read_text(encoding='utf-8')
    for tag, value in {
        'LICENSE': (ROOT / 'LICENSES/MIT.txt').read_text(encoding='utf-8'),
        'ARCHIVE': H,
        'EDITION': out.EDITION,
        'CARDS': '\n'.join(card(r) for r in studies(tables)),
        'CHART': '\n'.join(chart(groups)),
        'CONFLICT_ROWS': '\n'.join(resolution_rows(tables['conflicts'])),
        'QUEUE': stats['queue'],
        'ROUTING': stats['routing'],
        'DIRECT': stats['detailed'] - stats['routing_escalated'],
        'ESCALATIONS': stats['routing_escalated'],
        'DETAIL': stats['detailed'],
        'CONFLICTS': stats['conflicts'],
    }.items():
        html = html.replace('@@' + tag + '@@', f'{value:,}' if isinstance(value, int) else value)
    require('@@' not in html, 'Incomplete reading guide')
    return html


def products(review):
    tables, stats = out.assemble(review)
    outputs = {
        'catalog/controlled-' + name + '.csv': out.export(records) for name, records in tables.items()
    }
    outputs['catalog/controlled-quality.md'] = quality_report(tables, stats)
    outputs['catalog/controlled-quality.html'] = reading_guide(tables, stats, review['score']['strata'])
    outputs['catalog/controlled-benchmark.md'] = benchmark_report(review, stats)
    return outputs, stats, tables['screening']
