"""Present aggregate RNA review data without participant or specimen identifiers."""

from html import escape
from string import Template

from catalog import ROOT
from render import GENERATED, table
from rna_quality import COHORT, VERSION, WALTERS


def frac(r, k='screened'):
    return f'{r[k]:,}/{r["trajectories"]:,}'


def hours(r):
    if r['first_h'] == '':
        return '—'
    return f'{r["first_h"]:g} and {r["second_h"]:g} h'


def pair_label(r):
    if r['tier'] == 'Relative only':
        return f'{frac(r, "ratio_repeats")} relative histories'
    if r['tier'] == 'Two visits':
        return f'{frac(r, "paired")} usable pairs'
    if r['tier'] == 'Timing unclear':
        return 'Unanchored visits'
    return f'{frac(r)} records · {frac(r, "balanced")} at {hours(r)}'


def item(s, rows):
    e = escape
    nn = s['trajectories']
    title = e(s['name'])
    if s['priority_units']:
        ratio = f'{100 * s["screened"] / nn:.4f}'
        end = (
            f'<span class="track" aria-hidden="true"><span style="width:{ratio}%"></span></span>'
            f'<span class="number">{frac(s)}</span>'
        )
    else:
        decision = (
            s['decisions'] if s['units'] == 1 else ('By schedule' if '|' in s['decisions'] else 'Review')
        )
        end = f'<b>{e(decision)}</b>'
    parts = []
    for u in rows:
        visit = pair_label(u)
        more = '' if s['priority_units'] else ' · ' + e(u['reason'])
        parts.append(f'<div class="row2"><strong>{e(u["stratum"])}</strong><span>{visit}{more}</span></div>')
    return f"""<details class="series" id="{s['accession']}">
<summary><b>{title}</b><span class="meta">{e(s['accession'])}</span>{end}</summary>
<div class="fold">
<p><a href="{e(s['url'])}" target="_blank" rel="noopener noreferrer">{e(s['accession'])}</a> · {e(s['assay'])} · {s['genes']:,} genes · {s['flagged']:,}/{s['samples']:,} sample warnings</p>
<p>{e(s['caution'])}</p>
<p><b>Source preparation.</b> {e(s['preparation'])} {e(s['reported_check'])}</p>
{''.join(parts)}
</div></details>"""


def dashboard(rows, series, q):
    p = q['priority']
    metrics = [
        (q['all']['series'], 'Series reviewed'),
        (q['matrix_pass']['series'], 'Pass matrix checks'),
        (p['series'], 'Longitudinal priorities'),
        (f'{p["screened_rows"]:,}', 'Selected samples'),
    ]

    def render(s):
        return item(s, [r for r in rows if r['accession'] == s['accession']])

    blocks = []
    for i, stream in enumerate(COHORT):
        rs = [s for s in series if s['stream'] == stream and s['priority_units']]
        total = q['streams'][stream]['priority']
        label = 'Controlled or sequential exposure' if i == 0 else stream
        blocks.append(f"""<section class="block {'vax' if i else 'control'}">
<div class="listhead"><h2>{label}</h2><span class="meta">{frac(total)} records · {total['screened_rows']:,} samples</span></div>
{''.join(render(s) for s in rs)}</section>""")
    other = [s for s in series if not s['priority_units']]
    low, mid, high = q['sensitivity']
    raw = (ROOT / 'templates/rna-quality.html').read_text(encoding='utf-8')
    return Template(raw).substitute(
        edition=VERSION,
        blocks=''.join(blocks),
        held=len(other),
        others=''.join(map(render, other)),
        records=f'{p["screened"]} of {p["trajectories"]}',
        metrics=''.join(f'<div><dt>{name}</dt><dd>{num}</dd></div>' for num, name in metrics),
        sensitivity=f'Changing only the repeat cutoff gives {low["series"]} series at 80%, {mid["series"]} at 90% and {high["series"]} at 95%. At 95%, Imperial falls just below the cutoff.',
        history=f'Of {p["trajectories"]} records in priority series, {p["direct"]} qualify before flags, {p["screened"]} qualify after flags and {p["balanced"]} retain the shared visits. Only {p["clean_histories"]} qualify with no warning anywhere in the retained history.',
        walters=WALTERS,
    )


def report(rows, series, q):
    totals = q['all']
    p = q['priority']
    m = q['matrix_pass']
    genes = q['genes'][1]
    body = [
        GENERATED + '# Transcriptomic quality and longitudinal coverage',
        f'**Locked {VERSION}** · [Dashboard](rna-quality.html) · [By series](rna-series.csv) · [By cohort and specimen](rna-quality.csv) · [Totals](rna-summary.json) · [Methods](../docs/rna-quality.md)',
        f'**{m["series"]} of {totals["series"]} series pass the matrix screen. {p["series"]} also meet the longitudinal criteria.** '
        f'The source collection contains {totals["samples"]:,} processed host expression profiles. The priority index retains {p["screened_rows"]:,} observations in {p["units"]} groups. '
        'The review uses measurement content, identity and visit information alone. Viral measurements are ancillary.',
        'A record follows one local label within a cohort, schedule and specimen. Fraction-specific records can share a person, and series may share participants or reports. All denominators start after the [original sample exclusions](../docs/host-collection.md).',
        '## Technical priorities',
    ]
    for i, stream in enumerate(COHORT):
        selected = [r for r in rows if r['tier'] == 'Priority' and r['stream'] == stream]
        total = q['streams'][stream]['priority']
        body.extend(
            [
                '### ' + ('Controlled infection or sequential exposure' if i == 0 else stream),
                f'**{frac(total)} records qualify.** {total["screened_rows"]:,} observations remain from {total["samples"]:,}. A common pair of follow-ups within each group is available for {frac(total, "balanced")}.',
                table(
                    [
                        'Series and group',
                        'Profiles',
                        'Flagged',
                        'Before flags',
                        'After flags',
                        'Shared visits',
                        'Nominal pair',
                        'Index rows',
                    ],
                    [
                        [
                            f'[{r["accession"]}]({r["url"]}) · {r["stratum"]}',
                            r['samples'],
                            r['flagged'],
                            frac(r, 'direct'),
                            frac(r),
                            frac(r, 'balanced'),
                            hours(r),
                            r['screened_rows'],
                        ]
                        for r in selected
                    ],
                ),
                '\n'.join(
                    f'- **{s["name"]}** · {s["caution"]}'
                    for s in series
                    if s['priority_units'] and s['stream'] == stream
                ),
            ]
        )
    body.extend(
        [
            '## What the screen establishes',
            f'Each of the {p["cells"]:,} mapped cells within the selected series’ own panels is observed. The series share {genes["shared"]:,} of {genes["union"]:,} measured gene identifiers. Source scales, preprocessing, time origins and tissues differ. Gene overlap does not establish comparability.',
            f'Before warnings, {frac(p, "direct")} records have a reference and two later visits. After warnings, {frac(p)} retain that minimum and {frac(p, "balanced")} retain the most widely shared pair. {p["timed_screened"]} of the qualifying records have a timed reference. Oxford supplies the other {p["screened"] - p["timed_screened"]} with an explicit untimed reference.',
            f'Only {frac(p, "clean_histories")} qualify without a single warning across their entire retained history. For Duke DEE5, 7 of 21 profiles at nominal hour 50 trigger a warning. A shared time trend can look unusual against the group median. Inspect all profiles and repeat the analysis with and without flagged samples. No profiles were deleted.',
            'A separate [source audit](../docs/rna-quality.md#source-reported-processing) found one explicit array batch field. In GSE107990, withholding the six records spanning more than one batch still leaves 158 of 172 qualifying and 153 of 172 with shared visits. No threshold or frozen selection was changed.',
            '## Sensitivity to the required repeat coverage',
            'All other criteria stay fixed. Each series counts once if at least one of its groups passes. Shared coverage still has to reach 80% within a group.',
            table(
                ['Required', 'Series', 'Groups', 'Records', 'Sample rows', 'Difference from 90%'],
                [
                    [
                        str(r['threshold']) + '%',
                        r['series'],
                        r['units'],
                        frac(r),
                        f'{r["screened_rows"]:,}',
                        (
                            'Add ' + ', '.join(r['added'])
                            if r['added']
                            else 'Remove ' + ', '.join(r['lost'])
                            if r['lost']
                            else 'Locked'
                        ),
                    ]
                    for r in q['sensitivity']
                ],
            ),
            '## Other series and groups',
            'A two-visit design can support paired questions. An unanchored series can contain high-quality expression measurements. Relative measurements can describe change but cannot supply a measured baseline distribution.',
            table(
                ['Series and group', 'Matrix', 'Use', 'Why', 'Coverage'],
                [
                    [
                        f'[{r["accession"]}]({r["url"]}) · {r["stratum"]}',
                        r['matrix'],
                        r['tier'],
                        r['reason'],
                        pair_label(r),
                    ]
                    for r in rows
                    if r['tier'] != 'Priority'
                ],
            ),
            f'Both Walters series use a personal reference fixed at 1. All {q["unity_signals"]:,} recorded native probe values at {totals["ratio_anchors"]} retained references equaled 1. The [published method]({WALTERS}) confirms relative normalization. These baselines cannot be used to estimate baseline expression differences.',
            'The [source inventory](host-inventory.csv) also records releases outside the retained collection. For example, [FLU010](../docs/linkage.md#flu010) lacks a verified subject and visit key for bulk RNA. Such releases were outside this screen.',
            '## Limits and accountability',
            'AI review of processed expression only. The working cutoffs are retrospective. A warning may reflect biology or processing. Raw-read quality, array images, laboratory handling, power, trial assignment, independence and reuse rights remain separate. The [prior result appraisal](quality-lock.md) and [clinical linkage](../docs/linkage.md) did not enter selection. No human adjudication has taken place.',
            f'[Fixed evidence](../data/review/history/{VERSION}/rna/freeze.json) · [Working plan and clarifications](../data/review/history/{VERSION}/rna/design.json) · [Collection](../docs/host-collection.md)',
        ]
    )
    return '\n\n'.join(body) + '\n'
