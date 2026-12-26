"""Check support for each eligibility criterion independently of the archived decision."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import re

import agent_review as a
from catalog import DATA, ROOT, indexed, require
import recheck_report as prior
import record_index as ri
import registry_audit as trials
from render import GENERATED, fmt, table
from review_results import KEY, read, split, subset
import screening as s

BASE = DATA / 'review/history/2026-12-26.12/confirmation'
QUESTIONS = ('exposure', 'repeat', 'contribution')
CODES = {'exposure': 'IBVOU', 'repeat': 'YNU', 'contribution': 'DPU'}
EXPOSURES = {'I': 'infection', 'B': 'vaccine_then_infection', 'V': 'vaccine', 'O': 'other', 'U': 'unclear'}
FILES = (
    *KEY,
    'sha256',
    'characters',
    'lines',
    'raw_sha256',
    'retrieved_utc',
    'linked_pmid',
    'linked_sha256',
    'linked_utc',
    'raw_passages',
)
POINTERS = (*KEY, 'line', 'origin', 'pointer', 'section')
HEADER = (
    *KEY,
    'reviewer',
    'position',
    'sha256',
    'submitted_utc',
    *QUESTIONS,
    *(x + '_lines' for x in QUESTIONS),
)
RESULT = (
    *KEY,
    'url',
    'study_ids',
    'selection',
    'archived_pathway',
    'first',
    'second',
    'settled',
    'exposure',
    'repeat',
    'contribution',
    'numeric_outcomes',
    'confirmation',
    'exposure_support',
    'repeat_support',
    'contribution_support',
    'reason',
)
PEOPLE = ('code', 'provider', 'model', 'seat', 'block', 'instructions', 'first_used')
PRIMARY = 'filtered review'
FURTHER = 'missing extraction'
DEPOSIT = 'unclear deposit'
LABELS = {
    'exposure': 'Assigned exposure',
    'repeat': 'Repeated host observation',
    'contribution': 'Direct evidence',
}


def selection(d):
    keys = {}
    for r in d['assessments']:
        key = s.record_key(r)
        if (
            r['outcome'] == 'include'
            and r['archived_extraction'] in ('agreed', 'adjudicated')
            and r['eligibility_check'] in ('', 'supported')
        ):
            keys[key] = PRIMARY
    for r in d['rechecks']:
        if r['result'] == 'include':
            keys.setdefault(s.record_key(r), FURTHER)
    outcomes = {s.record_key(r): r['outcome'] for r in d['assessments']}
    for r in d['host_sources']:
        if r['retained'] and outcomes.get(('GEO DataSets', r['accession'])) == 'unclear':
            keys['GEO DataSets', r['accession']] = DEPOSIT
    require(
        Counter(keys.values()) == {PRIMARY: 754, FURTHER: 2, DEPOSIT: 4}, 'Changed confirmation population'
    )
    return keys


def order(keys, seat):
    return sorted(keys, key=lambda k: a.digest(['POLIS-confirm-1', str(seat), *k]))


def assignments(keys):
    positions = {}
    for seat in [1, 2]:
        for n, key in enumerate(order(keys, seat)):
            block, n = divmod(n, 190)
            positions[key, seat] = (f'AI-Q{(seat - 1) * 4 + block + 1}', str(n + 1))
    return positions


def register(folder):
    plan = json.loads((folder / 'plan.json').read_text(encoding='utf-8'))
    require(
        plan['protocol'] == 'docs/confirmation.md'
        and plan['sha256'] == sha256((ROOT / plan['protocol']).read_bytes()).hexdigest()
        and (plan['primary'], plan['diagnostic'], plan['per_block']) == (754, 6, 190),
        'Confirmation rules changed',
    )
    require(
        plan['inputs']
        == {name: sha256((folder / name).read_bytes()).hexdigest() for name in ('lines.csv', 'packets.csv')},
        'Confirmation files changed',
    )
    people = indexed(read(folder / 'reviewers.csv', PEOPLE), 'code')
    require(set(people) == {f'AI-Q{i}' for i in range(1, 10)}, 'Incomplete confirmation register')
    for i in range(1, 10):
        row = people[f'AI-Q{i}']
        seat, block = divmod(i - 1, 4)
        require(
            row['provider']
            and row['model']
            and row['instructions'] == plan['protocol']
            and row['first_used'] == '2026-12-26'
            and (row['seat'], row['block'])
            == ((str(seat + 1), str(block + 1)) if i < 9 else ('adjudication', '')),
            'Incorrect confirmation reviewer',
        )
    return plan


def evidence(d, files, pointers, raw_checks, registry, selected=None):
    selected = selection(d) if selected is None else selected
    historical = {s.record_key(r): r for r in d['assessment_files']}
    extra = {s.record_key(r): r for r in raw_checks}
    links = {
        r['accession']: r['report_pmid']
        for r in d['host_sources']
        if r['technical_status'] in ('linked', 'held')
    }
    items = {s.record_key(r): r for r in files}
    require(
        len(files) == len(items) and items.keys() == selected.keys(),
        'Missing, extra or repeated confirmation file',
    )
    positions = defaultdict(list)
    for r in pointers:
        k = s.record_key(r)
        require(
            k in items and r['line'] == str(len(positions[k]) + 1) and r['origin'] in ('item', 'linked'),
            f'Invalid line at {k}',
        )
        positions[k].append(r)
    for k, item in items.items():
        new = selected[k] == FURTHER
        original = extra[k] if new else historical[k]
        n = positions[k]
        require(
            re.fullmatch('0|[1-9][0-9]*', item['raw_passages'])
            and (new or item['raw_passages'] == original['passages']),
            'Initial source length changed',
        )
        require(
            item['raw_sha256'] == original['raw_sha256' if new else 'sha256']
            and item['retrieved_utc'] == original['retrieved_utc']
            and item['lines'] == str(len(n))
            and n
            and int(item['characters']) > len(n)
            and re.fullmatch('[a-f0-9]{64}', item['sha256']),
            f'Changed confirmation input {k}',
        )
        pmid = links.get(k[1], '') if k[0] in ('GEO DataSets', 'ArrayExpress') else ''
        linked = historical['PubMed', pmid] if pmid else {}
        require(
            (item['linked_pmid'], item['linked_sha256'], item['linked_utc'])
            == (pmid, linked.get('sha256', ''), linked.get('retrieved_utc', ''))
            and bool(pmid) == any(x['origin'] == 'linked' for x in n)
            and sum(x['pointer'] == 'sheet' for x in n) == int(bool(pmid)),
            f'Incorrect linked source for {k}',
        )
        reg = registry.get(k[1]) if k[0] == 'ClinicalTrials.gov' else None
        require(sum(x['pointer'] == 'results0' for x in n) == int(bool(reg)), 'Missing results summary')
        for r in n:
            locator = r['pointer']
            name = r['section']
            if r['origin'] == 'linked':
                require(
                    pmid and name in ('Title', 'Record', 'Article', 'Abstract'), 'Unrelated linked source'
                )
            if locator == 'title':
                valid = name == 'Title'
            elif locator == 'sheet':
                valid = pmid and name == 'Label audit' and r['origin'] == 'item'
            elif locator == 'header':
                valid = name in ('Registry', 'Deposit', 'Record')
            elif re.fullmatch('results(0|[1-9][0-9]*)', locator):
                valid = reg and name == 'Results table' and int(locator[7:]) <= int(reg['outcomes'])
            else:
                limit = linked.get('passages') if r['origin'] == 'linked' else item['raw_passages']
                valid = (
                    name in ('Record', 'Study design', 'Abstract', 'Article', 'Sample fields')
                    and re.fullmatch('P[1-9][0-9]*', locator)
                    and int(locator[1:]) <= int(limit)
                )
            require(valid, f'Untraceable evidence pointer {k} {locator}')
    return items


def validate_vote(row, form, fields, source_time):
    require(row['sha256'] == form['sha256'], 'Reading digest differs')
    when = datetime.fromisoformat(row['submitted_utc'])
    require(
        when.tzinfo == timezone.utc and when.date().isoformat() == '2026-12-26' and when >= source_time,
        'Invalid confirmation reading time',
    )
    for f in QUESTIONS:
        names = split(row[f + '_lines'])
        if f in fields:
            require(
                len(row[f]) == 1
                and row[f] in CODES[f]
                and 1 <= len(names) <= 4
                and len(set(names)) == len(names)
                and all(re.fullmatch('[1-9][0-9]*', x) and int(x) <= int(form['lines']) for x in names),
                f'Invalid confirmation conclusion or location for {f}',
            )
        else:
            require(not row[f] and not names, 'Adjudicator changed an agreed answer')
    return when


def reconcile(d, files, votes, registry):
    frame = selection(d)
    require(frame.keys() == files.keys(), 'Confirmation inputs differ')
    queue = s.candidates(d)
    earlier = {s.record_key(r): r for r in d['assessments']}
    assigned = assignments(frame)
    readings = defaultdict(list)
    for v in votes:
        readings[s.record_key(v)].append(v)
    require(readings.keys() == frame.keys(), 'Missing or extra confirmations')
    differences = []
    out = []
    for k in sorted(frame):
        items = sorted(readings[k], key=lambda v: v['reviewer'])
        require(
            len(items) in (2, 3)
            and all((r['reviewer'], r['position']) == assigned[k, i] for i, r in enumerate(items[:2], 1)),
            f'Incorrect confirmation seats for {k}',
        )
        left, right = items[:2]
        record = files[k]
        reg = registry.get(k[1]) if k[0] == 'ClinicalTrials.gov' else None
        latest = max(
            datetime.fromisoformat(x)
            for x in (record['retrieved_utc'], record['linked_utc'], reg['retrieved_utc'] if reg else '')
            if x
        )
        times = [validate_vote(x, record, QUESTIONS, latest) for x in (left, right)]
        delta = [q for q in QUESTIONS if left[q] != right[q]]
        require(bool(delta) == (len(items) == 3), f'Incorrect confirmation adjudication coverage {k}')
        if delta:
            judge = items[-1]
            require(judge['reviewer'] == 'AI-Q9', 'Incorrect confirmation adjudicator')
            validate_vote(judge, record, delta, max(times))
            differences.append((k, judge))
        values = {}
        for q in QUESTIONS:
            chosen = items[2:] if q in delta else items[:2]
            values[q] = chosen[0][q]
            values[q + '_support'] = ' / '.join(x['reviewer'] + ' ' + x[q + '_lines'] for x in chosen)
        original = earlier.get(k, {})
        pathway = original.get('pathway', '')
        reasons = []
        if values['exposure'] == 'O':
            reasons.append('outside exposure rules')
        elif values['exposure'] == 'U':
            reasons.append('assignment unclear')
        elif pathway and EXPOSURES[values['exposure']] != pathway:
            reasons.append('different pathway')
        if values['repeat'] != 'Y':
            reasons.append('no host repeats' if values['repeat'] == 'N' else 'repeats unclear')
        if values['contribution'] != 'D':
            reasons.append('indirect or planned' if values['contribution'] == 'P' else 'contribution unclear')
        if reg and not int(reg['with_measurements']):
            reasons.append('no numeric trial outcomes')
        if frame[k] == PRIMARY and original['retained_fields'] != 'yes':
            reasons.append('earlier fields withdrawn')
        result = 'set aside' if reasons else 'supported'
        out.append(
            dict(
                **subset(record, KEY),
                url=queue[k]['url'],
                study_ids=original.get('study_ids', []),
                selection=frame[k],
                archived_pathway=pathway,
                first=''.join(left[f] for f in QUESTIONS),
                second=''.join(right[f] for f in QUESTIONS),
                settled=delta,
                **values,
                numeric_outcomes=reg['with_measurements'] if reg else '',
                confirmation=result,
                reason=reasons,
            )
        )
    for n, (_, judge) in enumerate(
        sorted(differences, key=lambda t: a.digest(['confirm-resolution-1', prior.filename(t[0])])), 1
    ):
        require(judge['position'] == str(n), 'An anonymous adjudication case is out of sequence')
    return out


def published(d, folder=BASE, history=None):
    register(folder)
    history = history or folder.parent.parent
    registry = indexed(
        read(history / trials.BASE.parent.name / trials.BASE.name / 'index.csv', trials.INDEX), 'identifier'
    )
    prior_checks = read(history / prior.BASE.parent.name / prior.BASE.name / 'files.csv', prior.FILES)
    items = evidence(
        d, read(folder / 'packets.csv', FILES), read(folder / 'lines.csv', POINTERS), prior_checks, registry
    )
    return reconcile(d, items, read(folder / 'readings.csv', HEADER), registry)


HOST = (
    'accession',
    'report_pmid',
    'source_group',
    'study_ids',
    'report_check',
    'deposit_check',
    'report_primary',
    'deposit_primary',
    'both',
    'consistent',
    'confirmed',
    'groups',
    'complete',
    'shared_material',
    'common_readers',
    'parent_status',
    'trial_checks',
)
LOCAL = ('sample_key', 'accession', 'confirmed', 'complete')


def annotate(rows, checks):
    current = {s.record_key(r): r for r in checks}
    result = []
    for r in rows:
        test = current.get(s.record_key(r), {})
        supported = (
            r['retained_fields'] == 'yes'
            and test.get('selection') == PRIMARY
            and test.get('confirmation') == 'supported'
        )
        result.append(
            {
                **r,
                'confirmation': test.get('confirmation', ''),
                'confirmation_reasons': test.get('reason', []),
                'confirmed_fields': 'yes' if supported else 'no',
            }
        )
    return result


def paired_context(d, row, report, deposit, lookup, readings):
    """Describe dependencies in the report and deposit comparison."""
    def cited_readers(item):
        check = readings.get(s.record_key(item), {})
        text = ' '.join(check.get(k + '_support', '') for k in QUESTIONS)
        return set(re.findall(r'AI-Q[0-9]+', text))

    common = sorted(cited_readers(report) & cited_readers(deposit))
    shared = row['technical_status'] in ('linked', 'held') and s.record_key(deposit) in readings
    parents = []
    for pid in row['study_ids']:
        fields = {f['field']: f['conclusion'] for f in d['field_checks'] + d['host_fields']
                  if f['polis_id']==pid and f['kind']=='record'}
        labels = [fields[k] for k in ('report_identity', 'arm_and_scope') if k in fields]
        parents.append(pid + ' ' + (', '.join(labels) if labels else 'report group only'))
    trials = []
    for trial in sorted(set(ri.registration_ids(report)) | set(ri.registration_ids(deposit))):
        registration = lookup.get(('ClinicalTrials.gov',trial),{})
        status = registration.get('confirmation') or 'outside comparison'
        reasons = ', '.join(registration.get('confirmation_reasons', []))
        trials.append(trial+' '+status+(' ('+reasons+')' if reasons else ''))
    return dict(shared_material='linked report in deposit review' if shared else '',
                common_readers=common, parent_status=parents, trial_checks=trials)


def source_checks(d):
    """Keep diagnostic deposits outside the principal comparison even if supported."""
    readings = {s.record_key(r): r for r in d['confirmation']}
    lookup = {s.record_key(r): r for r in d['assessments']}
    rows = []
    for r in d['host_sources']:
        acc = r['accession']
        source = lookup[
            'GEO DataSets'
            if acc.startswith('GSE')
            else 'ArrayExpress'
            if acc.startswith('E-MTAB-')
            else 'FlowRepository',
            acc,
        ]
        report = lookup['PubMed', r['report_pmid']]
        both = (
            report['confirmed_fields'] == source['confirmed_fields'] == 'yes'
            and report['pathway'] == source['pathway']
        )
        rows.append(
            dict(
                **subset(r, HOST[:4]),
                report_check=report['confirmation'],
                deposit_check=source['confirmation'],
                report_primary=report['confirmed_fields'],
                deposit_primary=source['confirmed_fields'],
                both='yes' if both else 'no',
                consistent=r['consistent'],
                confirmed=r['consistent'] if both else 0,
                groups=r['consistent_groups'] if both else [],
                complete=r['complete'] if both else 0,
                **paired_context(d, r, report, source, lookup, readings),
            )
        )
    return rows


def sample_flags(flags, rows):
    """Join only on the existing private selection table. Require exact source-level totals."""
    sources = indexed(rows, 'accession')
    indexed(flags, 'sample_key')
    totals = defaultdict(Counter)
    result = []
    for r in flags:
        acc = r['accession']
        require(
            r['sample_key'].startswith(acc + ':')
            and all(type(r[f]) is bool for f in ('complete', 'consistent'))
            and r['complete'] <= r['consistent'],
            'Invalid comparison sample',
        )
        include = sources[acc]['both'] == 'yes'
        selected = dict(confirmed=include and r['consistent'], complete=include and r['complete'])
        totals[acc].update(dict(consistent=r['consistent'], **selected))
        result.append(dict(**subset(r, LOCAL[:2]), **selected))
    require(
        all(
            totals[acc][f] == r[f]
            for acc, r in sources.items()
            for f in ('consistent', 'confirmed', 'complete')
        ),
        'Private comparison differs from aggregate source totals',
    )
    return result


def findings(rows, hosts):
    main = [r for r in rows if r['selection'] == PRIMARY]
    extra = [r for r in rows if r['selection'] != PRIMARY]
    supported = [r for r in main if r['confirmation'] == 'supported']
    matched = sum(not r['settled'] for r in rows)
    disputed = Counter(q for r in rows for q in r['settled'])
    reasons = Counter(x for r in main for x in r['reason'])
    base = '../data/review/history/2026-12-26.12/confirmation'
    pathways = {
        'infection': 'Controlled infection',
        'vaccine_then_infection': 'Vaccination then controlled infection',
        'vaccine': 'Assigned vaccination alone',
        '': 'Earlier fields unavailable',
    }
    counts = []
    for k, label in pathways.items():
        initial = [r for r in main if r['archived_pathway'] == k]
        if initial:
            n = sum(r['confirmation'] == 'supported' for r in initial)
            counts.append([label, len(initial), n, len(initial) - n])
    counts.append(['All pathways', len(main), len(supported), len(main) - len(supported)])

    def samples(key, group=None):
        return fmt(sum(h[key] for h in hosts if group is None or h['source_group'] == group))

    sources = sum(h['confirmed'] > 0 for h in hosts)
    active = [h for h in hosts if h['consistent']]
    content = [
        GENERATED + '# Which records support all three eligibility criteria?',
        '[Use the narrower comparison](confirmed-records.csv) · [Check participant counts](denominator-checks.md) · '
        '[Check every decision](confirmation.csv) · '
        '[Review the rules](../docs/confirmation.md) · [Return to the original findings](review-findings.md)',
        f'**{len(supported)} of {len(main)} records** support the same exposure pathway as in the [earlier filtered review](rechecks.md), repeated host observations in the same people and a direct contribution. '
        'The first two rows below cover controlled infection. Each count refers to source records. A paper, a deposit and a trial registration can describe the same people.',
        table(['Earlier pathway', 'Rechecked', 'Supported', 'Set aside'], counts),
        'These are separate AI readings of selected evidence. No person verified the decisions. '
        'Use this post hoc comparison for descriptive summaries. It does not establish completeness, consent for reuse, accurate participant counts or low risk of bias. '
        'Additional records can qualify on closer inspection. The original screening decisions remain available.',
        '## Why records were set aside',
        table(['Reason', 'Records'], [[k.capitalize(), v] for k, v in reasons.most_common()]),
        'A record may have several reasons. Unclear assignment includes papers that establish paired sampling but leave open how vaccination was chosen. '
        'An explicit observational or natural exposure fails the rule. Other uncertainties reflect limits of the selected text. '
        'If two eligible pathways differ, the source needs another check. For a trial registration the [results table](trial-results.md) must also contain at least one numeric outcome. A number alone cannot establish repeat measurements.',
        '## How the decisions were made',
        f'Eight separate AI sessions read two shuffled copies in blocks of 190 records. Both readers agreed on every code for **{matched} of {len(rows)}** records. '
        f'A ninth session settled **{sum(disputed.values())} differences in {len(rows) - matched} records** after reading the evidence and then the anonymous opinions. Earlier agreements were locked. '
        'The denominator includes six additional checks shown below.',
        table(
            ['Criterion', 'Matching codes', 'Differences', 'Agreement'],
            [
                [LABELS[q], len(rows) - disputed[q], disputed[q], f'{1 - disputed[q] / len(rows):.1%}']
                for q in QUESTIONS
            ],
        ),
        'The readers used the same model and the same evidence selections. They can share systematic errors. Agreement is not an estimate of accuracy. '
        'The confirmation files use short numbered selections from the earlier records, plus a label summary and the named report for 14 deposits. '
        'Selection favored explicit study design, repeat observations and original host data. A limit of 14 ranked selections per source applied after fixed header fields. '
        'The approximate text budgets were 2,350 characters per item and 1,500 for each linked paper. Some source fields were omitted for length, privacy or technical content. '
        'Three files had no readable text after selection. A missing passage is insufficient evidence for confirmation.',
        f'The [plan]({base}/plan.json) records the rule and input digests. Check the [agent register]({base}/reviewers.csv), '
        f'[individual readings]({base}/readings.csv), [file hashes]({base}/packets.csv) and [passage references]({base}/lines.csv). '
        'Each support field identifies the agreeing readers or the adjudicator and the relevant lines. The first and second columns of codes always follow the order exposure, repeat, contribution. '
        'The rules define each code. Raw text and individual sample labels stay private. A hash checks an existing copy and cannot reconstruct the text.',
        '## Additional cases outside the comparison',
        table(
            ['Record', 'Reason for check', 'Exposure', 'Repeated', 'Contribution', 'Result'],
            [
                [
                    f'[{r["identifier"]}]({r["url"]})',
                    r['selection'],
                    r['exposure'],
                    r['repeat'],
                    r['contribution'],
                    ', '.join(r['reason']) or 'Supported in this check',
                ]
                for r in extra
            ],
        ),
        'A possible missed title and an earlier inclusion without usable fields had further readings. Four deposits with unclear eligibility were checked with their linked papers. '
        'Even a favorable result in this table cannot change a decision, supply missing extracted fields or promote a diagnostic case into the comparison.',
        '## Link to the expression file',
        f'The [source comparison](host-sources.md) identified {samples("consistent")} sample rows with support for identity, repeated observations, assay provenance and reporting consistency. '
        f'Also requiring agreement on the pathway between the report and deposit decisions leaves **{samples("confirmed")} rows from {sources} series**. '
        f'Of these, {samples("confirmed", "Challenge")} are in the controlled infection group and {samples("confirmed", "Vaccine")} in the vaccination-only group. '
        'These decisions share evidence. The deposit reviews include the named paper, and a reader can assess both. '
        'Agreement therefore cannot independently confirm the population or the link. '
        f'Requiring support for selection and access as well leaves {samples("complete")} rows.',
        table(
            ['Series with paired support', 'Parent record and group', 'Registration checks', 'Shared readers cited'],
            [[h['accession'], '. '.join(h['parent_status']), '. '.join(h['trial_checks']) or 'No linked trial',
              ', '.join(h['common_readers']) or 'None identified'] for h in active if h['confirmed']],
        ),
        'A report group can contain more than one trial. The registry can omit the repeat measurements reported in a paper. '
        'A positive row count does not resolve those uncertainties. Shared readers are those named in the evidence pointers for both decisions.',
        table(
            ['Series', 'Report', 'Report check', 'Deposit check', 'Before', 'After', 'Groups retained'],
            [
                [
                    h['accession'],
                    h['report_pmid'],
                    h['report_check'] or 'Outside scope',
                    h['deposit_check'] or 'Outside scope',
                    fmt(h['consistent']),
                    fmt(h['confirmed']),
                    ', '.join(h['groups']) or '—',
                ]
                for h in active
            ],
        ),
        'The [complete comparison by source](host-confirmation.csv) includes series with no usable sample rows. '
        'Use the `confirmed` flag in the private `confirm-selection.csv` with the [local build](../docs/host-data-protocol.md). '
        'Sample rows include repeated visits and sometimes several cell fractions. A row count cannot establish a participant total or a right to share a file.',
    ]
    return '\n\n'.join(content) + '\n'


def products(d):
    if 'confirmation' not in d:
        return {}
    checks = d['confirmation']
    records = d['assessments']
    hosts = d['host_confirmation']
    require(records == annotate(records, checks) and hosts == source_checks(d), 'Stale confirmation results')
    return {
        'catalog/confirmation.csv': s.as_csv(RESULT, checks),
        'catalog/confirmed-records.csv': s.as_csv(
            ri.OUT, (r for r in records if r['confirmed_fields'] == 'yes')
        ),
        'catalog/host-confirmation.csv': s.as_csv(HOST, hosts),
        'catalog/confirmation.md': findings(checks, hosts),
    }
