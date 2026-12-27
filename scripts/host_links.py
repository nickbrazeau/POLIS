"""Bind the host inventory to the independent report and deposit decisions, with explicit counting units."""

from collections import Counter, defaultdict
from datetime import date
import re

from assessment import DOMAINS, FIELDS
from catalog import DATA, archive_cutoff, indexed, require
import field_audit as audit
import host_data as host
from record_index import FOCUS
from render import GENERATED, fmt, table
from review_results import read, split
from screening import as_csv, record_key

BASE = DATA / 'review/history/2026-12-26.10/host-links'
READERS = ('AI-B1', 'AI-B2', 'AI-B3')
BASIS = ('identity', 'longitudinal_coverage', 'assay_provenance')
STEPS = {
    'retained': 'Local expression file',
    'strict_samples': 'Reference and two later visits, without label conflicts or replicates',
    'eligible': 'Also eligible report and deposit with retained fields',
    'attributed': 'Also one group per sample and support for identity, repeated measures and assay',
    'consistent': 'Also support for agreement between sources',
    'complete': 'Also support for selection and access provenance',
}
LINKS = ('attributed', 'consistent', 'complete')
SOURCES = (
    'accession',
    'url',
    'study_ids',
    'report_pmid',
    'report_url',
    'source_group',
    'report_pathway',
    'report_wild_type',
    'report_decision',
    'deposit_decision',
    'report_retained',
    'deposit_retained',
    'technical_status',
    'sheet_rows',
    'selected',
    *STEPS,
    'attributed_groups',
    'consistent_groups',
    'complete_groups',
    'analysis',
    'redistribution',
    'terms_url',
    'note',
)
PAIR = (*audit.PAIR_OUT, 'report_pmid', 'report_url', 'assessment_edition', 'consistency_sources', 'named_pair')
LOCAL = ('sample_key', 'accession', 'strict_samples', 'eligible', *LINKS)


def check_new_groups(d, folder=BASE):
    """The two additional groups use the same fields and domain codes as the original inventory."""
    as_of = archive_cutoff(d['snapshot'], BASE)
    people = indexed(read(folder / 'reviewers.csv', audit.REVIEWERS), 'code')
    require(set(people) == set(READERS), 'Unexpected new source reviewer')
    for i, code in enumerate(READERS):
        p = people[code]
        require(
            p['role'] == ('adjudicator' if i == 2 else 'reader')
            and p['stage'] == 'appraisal'
            and p['provider']
            and p['model']
            and p['instructions'] == 'docs/host-source-check.md'
            and date.fromisoformat(p['first_used']) <= as_of,
            'Incomplete additional reviewer register',
        )
    listings = {FOCUS[r['pmid']]: r for r in d['reading_list'] if r['pmid'] in FOCUS}
    packets = indexed(read(folder / 'packets.csv', audit.PACKETS), 'polis_id')
    require(set(listings) == set(packets) == set(FOCUS.values()), 'Missing later study packet')
    papers = {r['identifier']: r for r in d['assessments'] if r['database'] == 'PubMed'}
    points = defaultdict(dict)
    for p in read(folder / 'pointers.csv', audit.POINTERS):
        key = p['polis_id']
        require(
            key in packets and p['line'] == f'L{len(points[key]) + 1}' and p['section'],
            'Invalid packet pointer',
        )
        q = listings[key]
        ref = papers[q['pmid']]
        urls = {
            'PMID' + q['pmid']: {
                q['report_url'],
                f'https://pmc.ncbi.nlm.nih.gov/articles/{ref["article_id"]}/',
            },
            q['trial']: {q['trial_url']},
            q['accession']: {q['source_url']},
        }
        require(p['url'] in urls.get(p['source_key'], set()), 'Source pointer outside the listed group')
        points[key][p['line']] = p
    expected = []
    for pid, q in sorted(listings.items()):
        r = packets[pid]
        require(
            re.fullmatch('[0-9a-f]{64}', r['sha256'])
            and int(r['characters']) > len(points[pid])
            and r['lines'] == str(len(points[pid]))
            and list(dict.fromkeys(p['source_key'] for p in points[pid].values()))
            == split(r['sources'])
            == ['PMID' + q['pmid'], q['trial'], q['accession']],
            'Invalid additional source packet',
        )
        expected.extend((pid, 'record', pid, x) for x in FIELDS)
        expected.extend((pid, 'link', q['accession'], x) for x in DOMAINS)
    answers = defaultdict(dict)
    for v in read(folder / 'votes.csv', audit.VOTES):
        k = tuple(v[x] for x in audit.KEY)
        require(k in expected and v['reviewer'] not in answers[k], 'Unexpected or repeated later appraisal')
        audit.validate(v, people, points[k[0]], as_of)
        answers[k][v['reviewer']] = v
    require(answers.keys() == set(expected), 'Missing later appraisal')
    return [audit.adjudicate(k, answers[k], points[k[0]], READERS) for k in expected]


def source_pairs(d, extra):
    old = {(r['polis_id'], r['accession']): r for r in d['appraisals']}
    added = defaultdict(dict)
    for v in extra:
        if v['kind'] == 'link':
            added[v['polis_id'], v['entity']][v['field']] = v
    require(not old.keys() & added.keys(), 'Duplicate appraisal of existing link')
    rows = []
    consistency = {
        (v['polis_id'], v['entity']): split(v['sources']) for v in [*d['field_checks'], *extra]
        if v['kind'] == 'link' and v['field'] == 'reporting_consistency'
    }
    for q in d['reading_list']:
        for acc, url in [(q['accession'], q['source_url']), (q['companion'], q['companion_url'])]:
            if not acc:
                continue
            for pid in q['companion_ids'] if acc == q['companion'] else q['study_ids']:
                key = (pid, acc)
                if key in added:
                    fields = added[key]
                    require(fields.keys() == set(DOMAINS), 'Missing domain for new group')
                    r = dict(
                        polis_id=pid,
                        accession=acc,
                        role='Shortlist series',
                        access='Open',
                        **{k: v['conclusion'] for k, v in fields.items()},
                        disagreements=sum(bool(v['adjudicator']) for v in fields.values()),
                        url=url,
                    )
                    edition = BASE.parent.name
                else:
                    require(
                        key in old and old[key]['url'] == url, f'Unreviewed pairing or changed URL for {key}'
                    )
                    r = old[key]
                    edition = audit.BASE.parent.name
                rows.append(
                    {
                        **r,
                        'report_pmid': q['pmid'],
                        'report_url': q['report_url'],
                        'assessment_edition': edition,
                        'consistency_sources': consistency[key],
                        'named_pair': 'yes' if {acc, 'PMID' + q['pmid']} <= set(consistency[key]) else 'no',
                    }
                )
    require(len(rows) == len({(r['polis_id'], r['accession']) for r in rows}), 'Duplicated source group')
    return rows


def allowed(row, stage):
    domains = {'attributed': BASIS, 'consistent': (*BASIS, 'reporting_consistency'), 'complete': DOMAINS}
    if stage in ('consistent', 'complete'):
        # Support from a companion archive alone cannot establish what the named report says.
        has_pair = {row['accession'], 'PMID' + row['report_pmid']} <= set(row['consistency_sources'])
        require(row['named_pair'] == ('yes' if has_pair else 'no'), 'Inconsistent comparison sources')
        if not has_pair:
            return False
    return all(row[k] == 'supported' for k in domains[stage])


def label_counts(acc, ids, qc, pilot):
    """Allocate only explicit subsets. Never assign a record to one of several possible parents."""
    if acc == 'GSE73072':
        totals = {p['polis_id']: int(p['samples']) for p in pilot if p['accession'] == acc}
        require(
            set(totals) == set(ids)
            and sum(totals.values()) == int(qc['retained']) == int(qc['strict_samples']),
            'Need per-group counts for a changed Duke subset',
        )
        return totals
    return {ids[0]: int(qc['strict_samples'])} if len(ids) == 1 else {}


def decision(r):
    return r['outcome'] if r['active'] == 'yes' else 'superseded'


def combine(d, pairs, technical):
    lookup = {record_key(r): r for r in d['assessments']}
    rights = indexed(d['access'], 'accession')
    qc = indexed(technical, 'accession')
    listings = host.selection_tables(d)[1]
    out = []
    by_acc = defaultdict(dict)
    for pair in pairs:
        key = pair['accession']
        pid = pair['polis_id']
        require(
            key in listings and pid not in by_acc[key] and pair['report_pmid'] == listings[key]['pmid'],
            'Unexpected host pairing',
        )
        by_acc[key][pid] = pair
    require(by_acc.keys() == listings.keys() and qc.keys() == host.SPECS.keys(), 'Incomplete source coverage')
    for acc, listing in listings.items():
        ids = listing['study_ids']
        require(by_acc[acc].keys() == set(ids), 'Assignments differ from release groups')
        assay = qc.get(acc)
        pmid = listing['pmid']
        paper = lookup['PubMed', pmid]
        db = (
            'GEO DataSets'
            if acc.startswith('GSE')
            else 'ArrayExpress'
            if acc.startswith('E-MTAB')
            else 'FlowRepository'
        )
        source = lookup[db, acc]
        require(
            set(ids) <= set(paper['study_ids'])
            and set(ids) <= set(source['study_ids'])
            and all(r['url'] == source['url'] for r in by_acc[acc].values()),
            'Group disagrees with reviewed records',
        )
        for r in (source, paper):
            require(
                r['retained_fields'] != 'yes' or decision(r) == 'include',
                'Ineligible source has retained fields',
            )
        ok = source['retained_fields'] == paper['retained_fields'] == 'yes'
        strict = int(assay['strict_samples']) if assay else 0
        broad = label_counts(acc, ids, assay, d['pilot']) if assay and ok else {}
        r = rights.get(acc, {})
        record = dict(
            accession=acc,
            url=source['url'],
            study_ids=ids,
            report_pmid=pmid,
            report_url=paper['url'],
            source_group=listing['exposure'],
            report_pathway=paper['pathway'],
            report_wild_type=paper['wild_type'],
            report_decision=decision(paper),
            deposit_decision=decision(source),
            report_retained=paper['retained_fields'],
            deposit_retained=source['retained_fields'],
            technical_status=assay['status'] if assay else 'no sample key',
            sheet_rows=int(assay['sheet_rows']) if assay else '',
            selected=int(assay['selected']) if assay else '',
            retained=int(assay['retained']) if assay else 0,
            strict_samples=strict,
            eligible=strict if ok else 0,
            analysis=r.get('analysis') or 'Undetermined',
            redistribution=r.get('redistribution') or 'Undetermined',
            terms_url=r.get('terms_url') or 'https://www.ncbi.nlm.nih.gov/home/about/policies/#data',
            note=assay['note'] if assay else 'No confirmed mapping to people and visits.',
        )
        for stage in LINKS:
            valid = [pid for pid, n in broad.items() if n > 0 and allowed(by_acc[acc][pid], stage)]
            record[stage + '_groups'] = valid
            record[stage] = sum(broad[pid] for pid in valid)
        counts = [record[k] for k in STEPS]
        require(counts == sorted(counts, reverse=True), 'Invalid cumulative source weights')
        out.append(record)
    return out


def published(d, folder=BASE, raw=host.FROZEN):
    fields = check_new_groups(d, folder)
    pairs = source_pairs(d, fields)
    sources = combine(d, pairs, host.check_published(d, raw)[0])
    return fields, pairs, sources


def sample_flags(samples, sources):
    """Private sample-level flags. Reconcile all levels to the independent aggregate table."""
    by_acc = indexed(sources, 'accession')
    audit = defaultdict(Counter)
    out = []
    indexed(samples, 'sample_key')
    for row in samples:
        acc = row['accession']
        src = by_acc[acc]
        links = split(row['catalog_links'])
        require(
            row['report_pmid'] == src['report_pmid']
            and row['pathway'] == src['source_group']
            and row['sample_key'].startswith(acc + ':')
            and type(row['strict']) is bool
            and (
                (acc == 'GSE73072' and len(links) == 1 and links[0] in src['study_ids'])
                or (acc != 'GSE73072' and links == src['study_ids'])
            ),
            'Unexpected sample source',
        )
        flag = row['strict']
        eligible = flag and src['report_retained'] == src['deposit_retained'] == 'yes'
        counts = dict(retained=True, strict_samples=flag, eligible=eligible)
        counts.update(
            {stage: eligible and len(links) == 1 and links[0] in src[stage + '_groups'] for stage in LINKS}
        )
        audit[acc].update(counts)
        out.append(
            dict(
                sample_key=row['sample_key'],
                accession=acc,
                **{k: v for k, v in counts.items() if k != 'retained'},
            )
        )
    require(
        all(audit[acc][k] == r[k] for acc, r in by_acc.items() for k in STEPS),
        'Sample flags differ from aggregate checks',
    )
    return out


def aggregate(sources):
    """Keep sample counts distinct from series, report, study, label and participant counts."""

    def values(k, group):
        items = [r for r in sources if group is None or r['source_group'] == group]
        return [fmt(sum(r[k] for r in items)), sum(r[k] > 0 for r in items)]

    return [
        [label, *values(k, 'Challenge'), *values(k, 'Vaccine'), *values(k, None)]
        for k, label in STEPS.items()
    ]


def findings(sources, pairs, fields):
    hist = '../data/review/history/2026-12-26.10/host-links'
    columns = [
        'Cumulative condition',
        'Infection rows',
        'Series',
        'Vaccine-only rows',
        'Series',
        'All rows',
        'Series',
    ]
    total = sum(r['retained'] for r in sources)
    core = sum(r['consistent'] for r in sources)
    n = sum(r['consistent'] > 0 for r in sources)
    rows = [
        GENERATED + '# Which expression records have a matching study and deposit?',
        '[Further confirmation of both sources](confirmation.md) · [Source counts](host-sources.csv) · [Evidence for each pairing](host-appraisals.csv) · [Additional fields](host-fields.csv) · [Rules](../docs/host-source-check.md) · [Reproduce the file](../docs/host-data-protocol.md)',
        f'Of **{fmt(total)} sample rows** in the local file, **{fmt(core)} from {n} series** meet the stricter visit rule and have supporting evidence for identity, repeated measurements, assay provenance and reporting consistency. '
        'These are sample rows. Multiple samples can come from one person or several cell fractions. No count of distinct participants follows from this table.',
        'AI agents reviewed the evidence. No human has verified the judgments. The restrictions are a post hoc comparison. '
        'The infection column includes studies in which vaccination preceded controlled infection. Vaccine-only means that vaccination itself was the assigned intervention.',
        table(columns, aggregate(sources)),
        'Each row adds one restriction. Series counts include only sources contributing at least one sample at that step. '
        'Uncertain selection or terms can prevent a conclusion even when an assay is well documented. '
        'Technical inclusion, an open listing and an affirmative access appraisal cannot grant permission to analyze or redistribute data.',
        '## Where the counts change',
        table(
            [
                'Source',
                'Report',
                'Deposit decision',
                'File',
                'Strict',
                'Both eligible',
                'Group supported',
                'Consistent',
                'Groups in last column',
            ],
            [
                [
                    f'[{r["accession"]}]({r["url"]})',
                    f'[{r["report_pmid"]}]({r["report_url"]})',
                    r['deposit_decision'],
                    *[fmt(r[k]) for k in list(STEPS)[:-1]],
                    ', '.join(r['consistent_groups']) or '—',
                ]
                for r in sources
            ],
        ),
        'The [Duke subset counts](../data/review/pilot.csv) split GSE73072 by the recorded group label. '
        'Only P0001 and P0002 have support for reporting consistency in the original checks. GSE118223 has two proposed parents and no per-sample assignment to either one. '
        'The source table counts every sample at most once per step. Do not multiply the sample counts by the number of candidate parents.',
        'The consistency step requires source references to both the listed paper and the deposit. '
        'For GSE90732 the original positive judgment cites the deposit and a companion collection. '
        'Those sources do not directly compare the named paper with the deposit. Its 90 rows leave the comparison at this step. '
        'E-MTAB-13041 lists both P0008 and P0012 as candidates. Neither is assigned by sample.',
        'For GSE118223, GSE253685, GSE253686 and GSE175551, the associated paper was eligible but the separate deposit reading was unclear. '
        'GSE61754 has uncertain identity in the study pairing. GSE230494 has only two visits. A missing match or a stricter filter does not make a study ineligible.',
        '## Two later groups',
        f'Two agents independently checked {len(fields)} questions for P0101 and P0102. A third agent settled {sum(bool(r["adjudicator"]) for r in fields)} difference. '
        f'Follow the [readings]({hist}/votes.csv) through the [source locations]({hist}/pointers.csv), [input digests]({hist}/packets.csv) and [agent register]({hist}/reviewers.csv). '
        'These questions supplement the [original study and release appraisals](appraisals.md).',
        table(
            ['Group', 'Series', *[audit.LABELS[k] for k in DOMAINS]],
            [
                [r['polis_id'], r['accession'], *[r[k] for k in DOMAINS]]
                for r in pairs
                if r['assessment_edition'] == BASE.parent.name
            ],
        ),
        'For **P0101**, [GSE102012](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE102012) identifies an array on GPL13158. '
        'The [trial outcomes](https://clinicaltrials.gov/study/NCT01910519) also describe a microarray. '
        'The [report](https://pmc.ncbi.nlm.nih.gov/articles/PMC8316438/) describes RNA sequencing for the 50-person analysis. '
        'The local file preserves the deposited array scale. Both additional readers marked reporting consistency as conflicting. '
        'The report describes more than one study, and its overall count cannot be assigned to this series.',
        'For **P0102**, [GSE217770](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE217770) links to [the report](https://pmc.ncbi.nlm.nih.gov/articles/PMC9741632/). '
        'The sample check sets aside all seven visits of a label with a mismatched column. The two readers differed on possible participant overlap. '
        'The adjudicator found possible overlap. Neither possible overlap nor a matched sample count is an individual crosswalk.',
        '## Why some sources have no sample rows',
        'The [E-MTAB-13041 file list](https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-13041) contains a count matrix, an investigation description and a sample sheet. '
        'The 146 matrix columns have no exact match to source, assay or extract names. The [related analysis repository](https://github.com/ah2426/h3n2-challenge) describes a separate input available on request. A count of 146 on both sides is insufficient to link them.',
        'The [GSE299820 metadata audit](../docs/metadata-audit.md) found no person and visit pairs in the checked fields. '
        'The [clinical companion](https://datadryad.org/dataset/doi:10.5061/dryad.rr4xgxdgt) lists 13 workbooks and a README. Its published file descriptions do not establish a sample-to-column correspondence. '
        'The [cytometry report](https://pmc.ncbi.nlm.nih.gov/articles/PMC7598057/) cites [FR-FCM-Z2NZ](https://flowrepository.org/id/FR-FCM-Z2NZ). '
        'A fresh direct metadata request on 26 December timed out. Current access and mapping remain unverified.',
        'Use the private `selection.csv` file to select rows by sample key. The local build checks every group and source total against the public table. '
        '`consistent` indicates the four supported domains above. `complete` additionally requires support for selection and access. No stage establishes a right to reuse data.',
    ]
    return '\n\n'.join(rows) + '\n'


def products(d):
    if 'host_sources' not in d:
        return {}
    sources, pairs, fields = d['host_sources'], d['host_appraisals'], d['host_fields']
    return {
        'catalog/host-sources.csv': as_csv(SOURCES, sources),
        'catalog/host-appraisals.csv': as_csv(PAIR, pairs),
        'catalog/host-fields.csv': as_csv(audit.FIELDS_OUT, fields),
        'catalog/host-sources.md': findings(sources, pairs, fields),
    }
