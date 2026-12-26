"""Report the full-evidence review in record units. No implied equivalence between people, papers and releases."""

from collections import Counter, defaultdict
from catalog import require
import record_index as ri
import review_results as review
from render import GENERATED, fmt, table
from screening import as_csv, record_key

STATES = ('include', 'exclude', 'unclear', 'unavailable')
LABELS = ('Included', 'Excluded', 'Unclear', 'Insufficient evidence')
PATHS = {
    'infection': 'Controlled infection',
    'vaccine_then_infection': 'Vaccination followed by infection',
    'vaccine': 'Assigned vaccine',
    '': 'Facts withheld',
}
NEXT = (
    *review.KEY,
    'url',
    'short_title',
    'study_ids',
    'outcome',
    'extraction',
    'level',
    'next_check',
    'sources',
)
RELATIONS = (
    'identifier_type',
    'shared_identifier',
    'database',
    'identifier',
    'url',
    'study_ids',
    'other_records',
    'other_ids',
)


def by_outcome(label, rows):
    counts = Counter(r['outcome'] for r in rows)
    require(set(counts) <= set(STATES), 'Unexpected evidence outcome')
    return [label, fmt(len(rows)), *[fmt(counts[state]) for state in STATES]]


def partitions(rows):
    for n, label in [('1', 'First round'), ('2', 'Vaccine extension')]:
        yield label, [r for r in rows if r['round'] == n]
    yield 'Both rounds', rows


def agreement(label, rows):
    different = sum(r['agreement'] == 'different decision' for r in rows)
    details = sum(r['agreement'] == 'different reason or copy' for r in rows)
    facts = sum(r['adjudication'] == 'extraction' for r in rows)
    require(
        different + details == sum(r['adjudication'] == 'eligibility' for r in rows),
        'Eligibility arbitration count',
    )
    return [
        label,
        fmt(len(rows)),
        fmt(len(rows) - different - details),
        fmt(different),
        fmt(details),
        fmt(facts),
    ]


def field_summary(rows):
    for k, label in PATHS.items():
        group = [r for r in rows if r['pathway'] == k]
        if not group:
            continue
        yield [
            label,
            fmt(len(group)),
            *[
                fmt(sum(bool(r[name]) if value is None else r[name] == value for r in group)) if k else '—'
                for name, value in [
                    ('exposed', None),
                    ('measured', None),
                    ('visits', None),
                    ('profile_repeated', 'yes'),
                    ('data_access', 'open'),
                    ('registrations', None),
                    ('accessions', None),
                ]
            ],
        ]


def follow_up(rows):
    """An invitation to verify evidence, never an inferred new reason for exclusion."""
    for r in rows:
        if r['active'] != 'yes':
            message = 'Use the active voting ledger. Previous extracted fields are withdrawn.'
        elif r['extraction'] in ('withheld', 'inconsistent'):
            message = 'Check repeated observations in the same population and inspect the third opinion before using any extracted fact.'
        elif r['outcome'] == 'unavailable':
            message = 'Find an accessible primary report, alternate identifier or archived source. Log access and version.'
        elif r['outcome'] == 'unclear':
            message = {
                'registry record': 'Locate posted results or a linked report. Distinguish planned from observed visits.',
                'repository record': 'Check the study report, assignment and sample-to-visit key.',
                'title only': 'Obtain the abstract or full report and verify the exposure and repeated host measurements.',
            }.get(
                r['level'],
                'Check the primary report for assignment and repeated host outcomes in a separable human group.',
            )
        else:
            continue
        yield {**review.subset(r, [n for n in NEXT if n != 'next_check']), 'next_check': message}


def connected(rows):
    """Direct identifier assertions only. Do not close the graph transitively."""
    groups = defaultdict(list)
    for r in rows:
        if r['active'] == 'yes' and r['outcome'] == 'include':
            for token in sorted(set(ri.tokens(r))):
                groups[token].append(r)
    for token, parts in sorted(groups.items()):
        if len(parts) < 2:
            continue
        kind = 'registration' if review.REG.fullmatch(token) else 'resource'
        for row in parts:
            others = [r for r in parts if record_key(r) != record_key(row)]
            beyond = sorted({pid for x in others for pid in x['study_ids']} - set(row['study_ids']))
            yield dict(
                identifier_type=kind,
                shared_identifier=token,
                **review.subset(row, (*review.KEY, 'url', 'study_ids')),
                other_records=[x['database'] + ' ' + x['identifier'] for x in others],
                other_ids=beyond,
            )


def findings(d):
    rows = d['assessments']
    files = d['assessment_files']
    active = [r for r in rows if r['active'] == 'yes']
    included = [r for r in active if r['outcome'] == 'include']
    routes = Counter(x['extraction'] for x in included)
    bases = Counter(x['level'] for x in rows)
    gap = {record_key(x): x for x in files}
    gaps = Counter(x[seat] for x in files for seat in ('seat_1', 'seat_2'))
    identifiers = d['record_index']
    dir_link = f'../data/review/history/{review.EDITION}/assessments'
    sources = Counter(r['database'] for r in rows)
    body = [
        GENERATED + '# What the full-evidence review found',
        '[All assessments](assessments.csv) · [Open questions](follow-up.csv) · [Later evidence](availability.md) · [Every POLIS ID](all-records.csv) · [Shared identifiers](shared-identifiers.csv) · [Registry result tables](trial-results.md) · [Selection flow](review-progress.md)',
        f'**Each of the {fmt(len(rows))} advanced records received two AI readings. No person checked the decisions.** '
        f'Their work covers {fmt(sources["PubMed"])} PubMed records, {fmt(sources["ClinicalTrials.gov"])} ClinicalTrials.gov records and '
        f'{fmt(len(rows) - sources["PubMed"] - sources["ClinicalTrials.gov"])} other reports, registrations and deposits. '
        'Multiple records can describe one study or the same individuals. The review does not estimate the number of distinct human participants.',
        table(
            ['Assignment', 'Records', *LABELS],
            [by_outcome(label, group) for label, group in partitions(rows)],
        ),
        f'The table preserves the historical decisions. **{fmt(len(rows) - len(active))}** have since changed or been reopened. '
        'Use the [active queue](screening.csv) for current decisions. Unclear means the eligibility evidence was ambiguous. '
        'Insufficient evidence means the available material could not settle the question. Both remain open, even when their readings are complete.',
        '## Which evidence should I start with?',
        'Use the [narrower comparison](confirmation.md) for descriptive summaries and check the [people counted](denominator-checks.md). '
        'The [earlier eligibility check](rechecks.md) '
        'sets aside disputed and unresolved inclusions and keeps every previously withheld extraction out. '
        'The tables on this page describe the earlier review so that the original votes and their consequences remain visible.',
        'The [challenge-first list](shortlist.md) connects reports to sample sheets and access routes. '
        'Check the [pairing assessments](appraisals.md) before attributing a series to a particular group. '
        'For the local expression matrix, consult the [technical checks](../docs/host-data-protocol.md). '
        'No person-level data or expression values are distributed here.',
        f'Of **{fmt(len(included))} active included records**, the readers agreed on the published fields in {fmt(routes["agreed"])}. '
        f'A third reviewer contributed to {fmt(routes["adjudicated"])} extractions. '
        f'**{fmt(routes["withheld"] + routes["inconsistent"])}** have no released extraction because the third opinion raised a concern or the combined fields could not be reconciled. '
        'A fact check alone cannot undo two matching eligibility votes. The [follow-up table](follow-up.csv) identifies these exceptions.',
        table(
            [
                'Exposure',
                'Records',
                'Exposed count',
                'Repeated count',
                'Visits reported',
                'Repeated profile',
                'Open stated',
                'Trial ID',
                'Resource ID',
            ],
            list(field_summary(included)),
        ),
        'Every number in this table counts records. Only independently reproduced population counts are visible here. '
        '“Repeated count” means that the retained record gives a denominator for the people measured repeatedly. '
        '“Repeated profile” requires an explicit finding for a multi-feature host assay. “Open stated” is the reviewer reading of the available material. '
        'It is separate from the [access ledger](../data/review/access.csv) and confers no reuse rights.',
        '## What did reviewers have to read?',
        table(
            ['Best available material', 'Records', *LABELS],
            [
                by_outcome(level.title(), [r for r in rows if r['level'] == level])
                for level in review.LEVELS
                if bases[level]
            ],
        ),
        f'Open article text was available for {fmt(bases["article text"] + bases["article excerpts"])} records. '
        f'The reading file contained selected passages for {fmt(bases["article excerpts"])} of them. '
        '“Article text” denotes the extracted text, which can omit figures, tables and supplements. '
        'A full-evidence decision means a decision on the best available file. It does not imply access to a complete paper. '
        f'{fmt(sum(r["linked_material"] == "yes" for r in rows))} files also contained linked trial or repository material.',
        '## How often did the first two readers disagree?',
        table(
            [
                'Assignment',
                'Records',
                'Same decision and reason',
                'Different decision',
                'Reason or duplicate target differed',
                'Facts alone differed',
            ],
            [agreement(label, group) for label, group in partitions(rows)],
        ),
        'The final column is a subset of matching decision and reason pairs. '
        'Differences over a reason or duplicate target still require eligibility adjudication. '
        'A shared mistake is possible even when both readers agree.',
        table(
            ['Reader 1 and reader 2', *LABELS],
            [
                [
                    LABELS[i],
                    *[fmt(sum(r['decision_1'] == a and r['decision_2'] == b for r in rows)) for b in STATES],
                ]
                for i, a in enumerate(STATES)
            ],
        ),
        '## What happened to the interrupted submissions?',
        f'The interrupted first round left 1,116 submitted answers. {fmt(gaps["retained"])} passed the evidence and format checks. '
        f'{fmt(gaps["recheck"])} required replacement. Replacement agents also filled the {fmt(gaps["safeguard"])} gaps after a provider safeguard, '
        f'{fmt(gaps["no answer"])} missing answers and {fmt(gaps["interrupted"])} seats without a submission. '
        'A stop or missing answer never counted as a vote. The second round used two fresh readings per record.',
        table(
            ['Initial reader history', 'Records', *LABELS],
            [
                by_outcome(
                    'At least one ' + label,
                    [r for r in rows if g in (gap[record_key(r)]['seat_1'], gap[record_key(r)]['seat_2'])],
                )
                for g, label in [
                    ('safeguard', 'safeguard gap'),
                    ('no answer', 'missing response'),
                    ('recheck', 'invalid submission'),
                    ('interrupted', 'unstarted reading'),
                ]
            ],
        ),
        'A single record can have two different kinds of gap. These rows overlap. '
        'The adjudicator revisited the natural-exposure distinction for [NCT07814495](https://clinicaltrials.gov/study/NCT07814495) during self-check. '
        'An initial unclear judgment changed to a wrong-exposure exclusion before finalization. '
        'Nine additional self-check edits clarified descriptions or shortened private supporting excerpts. '
        'They changed no decisions or designated facts.',
        '## What does an identifier mean?',
        f'The [record index](record-index.csv) preserves the {fmt(len(d["studies"]))} initial catalog entries. '
        f'It adds two explicitly linked report groups and {fmt(sum(x["type"] == ri.ADDED for x in identifiers))} single-record entries. '
        'An ID provides an evidence address. It cannot establish that a cohort is distinct. A citation can link more than one ID.',
        '<a id="P0101"></a>\n**P0101** links the H5N1 group of [PMID 34174187](https://pmc.ncbi.nlm.nih.gov/articles/PMC8316438/) to '
        '[NCT01910519](https://clinicaltrials.gov/study/NCT01910519) and [GSE102012](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE102012). '
        'The paper also describes a different trial. Keep the release denominator separate from the paper total.',
        '<a id="P0102"></a>\n**P0102** links [PMID 36496417](https://www.nature.com/articles/s41541-022-00583-w) to '
        '[NCT03300050](https://clinicaltrials.gov/study/NCT03300050) and [GSE217770](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE217770).',
        'The [direct identifier comparisons](shared-identifiers.csv) retain records that state the same trial registration or deposit identifier. '
        'Look for an explicit arm, episode and participant crosswalk before combining them. '
        'The [relationship table](relationships.csv) retains the original manual mappings. Check the locator in each assessment. '
        'For example, NCT01971255 has a link to P0015 and a conflicting attribution to P0016. '
        'PMC6810285 has a provisional link to P0043. Neither conflict nor provisional status confirms common participants.',
        'A registration marked separate, conflicting or related stays in the locator and citation history. '
        'It cannot add an affirmative study link or pass that link to a paper. NCT03999554 belongs with P0100. '
        'Its separate reference in P0043 is preserved as counterevidence. The [publication links](publication-links.csv) '
        'list explicit deposit and registry citations in their original direction. These edges never merge study IDs.',
        'Two papers need special care with denominators. [PMID 231094](https://pubmed.ncbi.nlm.nih.gov/231094/) '
        'describes 31 people in one group and 22 in another. C072 and C106 retain these distinct claims. '
        'The [P0101 report](https://pubmed.ncbi.nlm.nih.gov/34174187/) covers two trials. '
        'Current assessment tables suppress the two combined totals and keep additional P0101 paper references '
        'outside the trial group. The underlying source readings remain in the archive. '
        'Other counts in the assessment table are report-level and may reflect different groups. Never sum them across papers.',
        '## Reproduce the decisions',
        f'Start with the [file index]({dir_link}/files.csv), [all readings]({dir_link}/readings.csv), '
        f'[citation metadata]({dir_link}/citations.csv) and [ID assignments]({dir_link}/records.csv). '
        'Join by database and identifier. The [review ledger](../data/review/decisions.csv) excludes extraction-only opinions. '
        'The public replay checks role, chronology, coverage, contradictions, source pointers and agreement. The exact excerpts and reasons written in free text stay private. '
        '[Reading instructions](../docs/agent-review-instructions.md) · [Continuation rules](../docs/review-continuation.md) · [Second round](../docs/review-extension.md) · [Field definitions](../docs/data-dictionary.md)',
    ]
    return '\n\n'.join(body) + '\n'


def products(d):
    if 'assessments' not in d:
        return {}
    rows = d['assessments']
    return {
        'catalog/assessments.csv': as_csv(ri.OUT, rows),
        'catalog/record-index.csv': as_csv(ri.INDEX, d['record_index']),
        'catalog/follow-up.csv': as_csv(NEXT, follow_up(rows)),
        'catalog/shared-identifiers.csv': as_csv(RELATIONS, connected(rows)),
        'catalog/publication-links.csv': as_csv(ri.EDGES, ri.publication_links(d, rows)),
        'catalog/review-findings.md': findings(d),
    }
