"""Check explicit population counts separately from record eligibility and study-level claims."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import re

import agent_review as agent
from catalog import DATA, ROOT, require, indexed
import confirmation as c
import record_index as ri
import review_results as review
from review_results import read, subset, split, KEY
import screening as s
from render import GENERATED, table

BASE = DATA / 'review/history/2026-12-26.14/denominators'
QUESTIONS = ('group', 'received', 'repeated')
RESOLUTION = 'POLIS-counts-resolution-1'
HEADER = (
    *KEY,
    'reviewer',
    'position',
    'sha256',
    'submitted_utc',
    *QUESTIONS,
    *(k + '_lines' for k in QUESTIONS),
)
OUT = (
    *KEY,
    'url',
    'study_ids',
    'selection',
    'pathway',
    'group_check',
    'number_scope',
    'first',
    'second',
    'differences',
    'adjudicated',
    *QUESTIONS,
    'group_support',
    'received_support',
    'repeated_support',
    'received_result',
    'repeated_result',
    'released_exposed',
    'released_measured',
    *ri.CONTEXT,
)
PRIMARY = 'supported records'
FURTHER = 'additional controlled infection'
DIAG = 'other diagnostic'
COPIED = {'exposed': 'received', 'measured': 'repeated'}
RETAINED = 'reproduced'
SAME = 'same pathway'
DIFFERENT = 'different pathway'
MULTIPLE = 'multiple study IDs'
REGISTRATIONS = 'multiple registration IDs'
DEPOSIT = 'deposit coverage unverified'
REPORT = 'single report or registration link'
OUTSIDE = 'outside comparison'


def group_check(pathway, group):
    if group in ('M', 'U', 'O'):
        return {'M': 'mixed population', 'U': 'unclear population', 'O': 'outside design'}[group]
    return SAME if c.EXPOSURES[group] == pathway else DIFFERENT


def number_scope(record, group_result):
    """Limit the current export. Preserve all earlier admissions and numeric answers for replay."""
    if record.get('active') != 'yes':
        return 'earlier decision withdrawn'
    if record.get('count_note') and record['identifier'] in ri.MIXED:
        return 'mixed study totals'
    if record.get('confirmed_fields') != 'yes':
        return OUTSIDE
    if group_result != SAME:
        return group_result
    if not record['study_ids']:
        return 'no study ID'
    if len(record['study_ids']) != 1:
        return MULTIPLE
    if len(split(record['registrations'])) > 1:
        return REGISTRATIONS
    if record.get('registration_check') == ri.CONFLICT:
        return ri.CONFLICT
    if record['database'] not in ('PubMed', 'ClinicalTrials.gov'):
        return DEPOSIT
    return REPORT


def verify_numeric_anchors(votes, pointers):
    """Every total needs an item-level citation. Releasing it also requires more than a title."""
    direct = defaultdict(set)
    for row in pointers:
        if row['origin'] != 'item' or row['pointer'] == 'sheet' or row['section'] == 'Label audit':
            continue
        if row['section'] == 'Title' and row['database'] in ('PubMed', 'ClinicalTrials.gov'):
            continue
        direct[s.record_key(row)].add(row['line'])
    for vote in votes:
        for question in COPIED.values():
            if vote[question] not in ('', 'U'):
                require(
                    direct[s.record_key(vote)].intersection(split(vote[question + '_lines'])),
                    'Numeric claim needs an item-level citation',
                )


def original_pathways(d, history=None):
    """Recover historical selection triggers without restoring any withdrawn fields."""
    records = d['assessments']
    if any(r['active'] != 'yes' for r in records):
        folder = (history or BASE.parent.parent) / review.EDITION / review.FOLDER.name
        _, records = review.reconcile(d, d['assessment_files'], read(folder / 'readings.csv', review.ENTRY))
    return {s.record_key(r): r['pathway'] for r in records}


def frame(d, history=None):
    """Recreate the selection at edition .12 even if a primary decision has since been withdrawn."""
    original = original_pathways(d, history)
    population = {}
    for r in d['confirmation']:
        key = s.record_key(r)
        pathway = original.get(key, '')
        if r['selection'] != c.PRIMARY:
            population[key] = DIAG
        elif not set(r['reason']) - {'earlier fields withdrawn'} and c.EXPOSURES[r['exposure']] == pathway:
            population[key] = PRIMARY
        elif pathway in ('infection', 'vaccine_then_infection'):
            population[key] = FURTHER
    require(
        Counter(population.values()) == {PRIMARY: 358, FURTHER: 54, DIAG: 6}, 'Changed denominator selection'
    )
    return population


def selection(d, history=None):
    original = c.selection(d)
    return {k: original[k] for k in frame(d, history)}


def assignments(keys):
    result = {}
    for seat in (1, 2):
        for n, k in enumerate(
            sorted(keys, key=lambda key: agent.digest(['POLIS-counts-1', str(seat), *key])), 1
        ):
            result[k, seat] = ('AI-N' + str(seat), str(n))
    return result


def comparison(pair):
    left, right = pair
    fields = [f for f in QUESTIONS if left[f] != right[f]]
    if not fields:
        return None
    opinions = [' '.join(r[f] + '@' + r[f + '_lines'].replace('|', ',') for f in QUESTIONS) for r in pair]
    return dict(
        fields=list(QUESTIONS) if 'group' in fields else fields,
        opinions=sorted(opinions, key=lambda text: agent.digest([RESOLUTION, text])),
    )


def register(folder):
    plan = json.loads((folder / 'plan.json').read_text(encoding='utf-8'))
    require(
        plan['protocol'] == 'docs/denominator-review.md'
        and plan['sha256'] == sha256((ROOT / plan['protocol']).read_bytes()).hexdigest()
        and (plan['primary'], plan['diagnostic'], plan['per_block']) == (358, 60, 418)
        and plan['inputs']
        == {name: sha256((folder / name).read_bytes()).hexdigest() for name in ('packets.csv', 'lines.csv')},
        'Denominator plan or inputs changed',
    )
    roster = indexed(read(folder / 'reviewers.csv', c.PEOPLE), 'code')
    require(set(roster) == {'AI-N1', 'AI-N2', 'AI-N3'}, 'Missing denominator reviewer')
    for i, role, block in [(1, '1', '1'), (2, '2', '1'), (3, 'adjudication', '')]:
        row = roster[f'AI-N{i}']
        require(
            row['seat'] == role
            and row['block'] == block
            and row['provider']
            and row['model']
            and row['first_used'] == '2026-12-26'
            and row['instructions'] == plan['protocol'],
            'Incorrect denominator reviewer role',
        )


def check_answer(row):
    group = row['group']
    x, y = row['received'], row['repeated']
    require(
        group in ('I', 'B', 'V') or (group in ('M', 'O', 'U') and x == y == 'U'),
        'Mixed or unconfirmed group with population totals',
    )
    require('U' in (x, y) or int(x) >= int(y), 'Incompatible denominators')


def validate(row, fields, item, first):
    require(item['sha256'] == row['sha256'], 'Denominator file digest differs')
    when = datetime.fromisoformat(row['submitted_utc'])
    require(
        when.tzinfo == timezone.utc and when.date().isoformat() == '2026-12-26' and when >= first,
        'Invalid count reading time',
    )
    for f in QUESTIONS:
        anchors = split(row[f + '_lines'])
        if f not in fields:
            require(not row[f] and not anchors, 'Resolution changes agreed field')
            continue
        pattern = '[IBVMOU]' if f == 'group' else r'U|[1-9][0-9]{0,6}'
        require(
            re.fullmatch(pattern, row[f])
            and 1 <= len(anchors) <= 4
            and len(set(anchors)) == len(anchors)
            and all(re.fullmatch('[1-9][0-9]*', v) and int(v) <= int(item['lines']) for v in anchors),
            'Invalid denominator answer or locator',
        )
    if 'group' in fields:
        check_answer(row)
    return when


def field_decision(original, answer, field, stage):
    """A count can only survive when earlier released for this same group and now reproduced."""
    old = original.get(field, '')
    scope = answer['number_scope']
    if scope in ('mixed study totals', 'earlier decision withdrawn'):
        return scope, ''
    if stage != PRIMARY or original.get('confirmed_fields') != 'yes':
        return OUTSIDE, ''
    if answer['group_check'] != SAME:
        return ('group differs or unclear' if old else 'no earlier count'), ''
    new = answer[COPIED[field]]
    if not old:
        return ('new lead' if new != 'U' else 'no earlier count'), ''
    if new == 'U':
        return 'count unclear', ''
    if new != old:
        return 'different count', ''
    if scope != REPORT:
        return scope, ''
    if field == 'exposed' and original.get('analysis_claims'):
        return 'analysis subset', ''
    return RETAINED, old


def reconcile(d, items, votes, registry, history=None, *, pointers=None):
    scope = frame(d, history)
    if pointers is None:
        pointers = read(
            (history or BASE.parent.parent) / BASE.parent.name / BASE.name / 'lines.csv', c.POINTERS
        )
    votes = list(votes)
    verify_numeric_anchors(votes, pointers)
    require(items.keys() == scope.keys(), 'Incorrect count evidence coverage')
    expected = assignments(scope)
    by_key = defaultdict(list)
    for row in votes:
        by_key[s.record_key(row)].append(row)
    require(by_key.keys() == scope.keys(), 'Missing or extra count readings')
    original = {s.record_key(r): r for r in d['assessments']}
    pathways = {k: r['pathway'] for k, r in original.items()}
    if 'denominators' in d or any(r['active'] != 'yes' for r in original.values()):
        # A second replay starts with the unfiltered readings, including counts now withheld.
        folder = (history or BASE.parent.parent) / review.EDITION / review.FOLDER.name
        _, initial = review.reconcile(d, d['assessment_files'], read(folder / 'readings.csv', review.ENTRY))
        for record in initial:
            key = s.record_key(record)
            existing = original[key]
            pathways[key] = record['pathway']
            if existing['active'] == 'yes' and not existing['count_note']:
                original[key] = {**existing, **subset(record, COPIED)}
    refs = {s.record_key(r): r for r in d['confirmation']}
    disagreements = []
    result = []
    for k in sorted(scope):
        answers = sorted(by_key[k], key=lambda r: r['reviewer'])
        require(
            len(answers) in (2, 3)
            and all((r['reviewer'], r['position']) == expected[k, i] for i, r in enumerate(answers[:2], 1)),
            f'Incorrect count reviewers at {k}',
        )
        packet = items[k]
        times = [packet['retrieved_utc'], packet['linked_utc']]
        if k[0] == 'ClinicalTrials.gov':
            times.append(registry[k[1]]['retrieved_utc'])
        available = max(datetime.fromisoformat(x) for x in times if x)
        first, second = answers[:2]
        stamps = [validate(v, QUESTIONS, packet, available) for v in answers[:2]]
        differences = [f for f in QUESTIONS if first[f] != second[f]]
        dispute = comparison(answers[:2])
        require(bool(dispute) == (len(answers) == 3), f'Wrong count arbitration coverage at {k}')
        fields = dispute['fields'] if dispute else []
        if dispute:
            judge = answers[2]
            require(judge['reviewer'] == 'AI-N3', 'Wrong count adjudicator')
            validate(judge, fields, packet, max(stamps))
            disagreements.append((k, judge))
        values = {}
        for f in QUESTIONS:
            use = answers[2:] if f in fields else answers[:2]
            values[f] = use[0][f]
            values[f + '_support'] = ' / '.join(r['reviewer'] + ' ' + r[f + '_lines'] for r in use)
        check_answer(values)
        current = original.get(k, {})
        pathway = pathways.get(k, '')
        values['group_check'] = group_check(pathway, values['group']) if scope[k] == PRIMARY else OUTSIDE
        values['number_scope'] = number_scope(current, values['group_check']) if current else OUTSIDE
        for field, name in COPIED.items():
            values[name + '_result'], values['released_' + field] = field_decision(
                current, values, field, scope[k]
            )
        result.append(
            dict(
                **subset(refs[k], (*KEY, 'url', 'study_ids')),
                selection=scope[k],
                pathway=pathway,
                first=' '.join(first[f] for f in QUESTIONS),
                second=' '.join(second[f] for f in QUESTIONS),
                differences=differences,
                adjudicated=fields,
                **{name: current.get(name, [] if name in ('linked_registrations', 'shared_registrations', 'analysis_claims') else '') for name in ri.CONTEXT},
                **values,
            )
        )
    ordered = sorted(disagreements, key=lambda t: agent.digest([RESOLUTION, c.prior.filename(t[0])]))
    require(
        all(v['position'] == str(i) for i, (_, v) in enumerate(ordered, 1)), 'Incorrect count case number'
    )
    return result


def published(d, folder=BASE, history=None):
    register(folder)
    history = history or folder.parent.parent
    registry = indexed(
        read(history / c.trials.BASE.parent.name / c.trials.BASE.name / 'index.csv', c.trials.INDEX),
        'identifier',
    )
    earlier = read(history / c.prior.BASE.parent.name / c.prior.BASE.name / 'files.csv', c.prior.FILES)
    records = read(folder / 'packets.csv', c.FILES)
    positions = read(folder / 'lines.csv', c.POINTERS)
    items = c.evidence(d, records, positions, earlier, registry, selected=selection(d, history))
    votes = read(folder / 'readings.csv', HEADER)
    return reconcile(d, items, votes, registry, history, pointers=positions)


def annotate(rows, audit):
    checks = {s.record_key(r): r for r in audit}
    result = []
    for row in rows:
        check = checks.get(s.record_key(row), {})
        updated = dict(row)
        for key in ('group_check', 'number_scope'):
            updated[key] = check.get(key, '')
        for field, name in COPIED.items():
            status = check.get(name + '_result', '')
            updated[name + '_check'] = status
            if status == RETAINED:
                value = check['released_' + field]
                require(
                    value
                    and row[field] == value == check[name]
                    and row['confirmed_fields'] == 'yes'
                    and row['active'] == 'yes'
                    and row['pathway'] == c.EXPOSURES.get(check['group'])
                    and check['study_ids'] == row['study_ids']
                    and check['group_check'] == SAME
                    and check['number_scope'] == number_scope(row, SAME) == REPORT
                    and (field != 'exposed' or not row['analysis_claims'])
                    and subset(row, ri.CONTEXT) == subset(check, ri.CONTEXT),
                    'Population audit cannot add a value or use a different group',
                )
            else:
                # Out-of-comparison values can be inspected in the immutable older readings.
                updated[field] = ''
        result.append(updated)
    return result


def findings(rows):
    primary = [r for r in rows if r['selection'] == PRIMARY]
    by_field = Counter(x for r in rows for x in r['differences'])
    changed = sum(bool(r['differences']) for r in rows)
    with_counts = sum(bool(r['released_exposed'] or r['released_measured']) for r in primary)
    both = sum(bool(r['released_exposed'] and r['released_measured']) for r in primary)
    numeric = [r for r in primary if r['released_exposed'] or r['released_measured']]
    results = {f: Counter(r[f + '_result'] for r in primary) for f in ('received', 'repeated')}
    groups = {
        'infection': 'Controlled infection',
        'vaccine_then_infection': 'Vaccination then controlled infection',
        'vaccine': 'Assigned vaccination alone',
    }

    def totals(group, subset):
        return [
            group,
            len(subset),
            sum(bool(r['released_exposed']) for r in subset),
            sum(bool(r['released_measured']) for r in subset),
            sum(bool(r['released_exposed'] and r['released_measured']) for r in subset),
        ]

    require(all(r['pathway'] in groups for r in primary), 'Missing earlier pathway in the comparison')
    groups_checked = Counter(r['group_check'] for r in primary)
    difference = [r for r in primary if r['group_check'] == DIFFERENT]
    base = '../data/review/history/2026-12-26.14/denominators'
    lines = [
        GENERATED + '# How many records state the number of people measured repeatedly?',
        '[Reported counts and check results](denominator-checks.csv) · [Supported records](confirmed-records.csv) · '
        '[Rules](../docs/denominator-review.md) · [Earlier population claims](population-checks.md)',
        f'Of the **{len(primary)} records** in the [narrower comparison](confirmation.md), **{results["repeated"][RETAINED]}** '
        f'have a reproduced count of people with repeated observations. **{with_counts}** have at least one reproduced '
        f'population count and **{both}** have both. These figures count records. The same people may appear in several records.',
        table(
            [
                'Earlier pathway',
                'Records',
                'With received count',
                'With repeated count',
                'With both counts',
            ],
            [totals(label, [r for r in primary if r['pathway'] == key]) for key, label in groups.items()]
            + [totals('Overall', primary)],
        ),
        'Each count column shows the number of records with the indicated field. Received requires an explicit count of people '
        'who received the qualifying intervention. Repeated requires an explicit count in the same group with linked measurements '
        'at two or more times. Blank means no number was released. Never substitute enrollment, samples, visits, people with an outcome '
        'or the number completing follow-up.',
        '## Did the later reading support the same group?',
        f'Of {len(primary)} previously supported records, {groups_checked[SAME]} describe the same pathway in the later reading, '
        f'{groups_checked["mixed population"]} combine groups, {groups_checked["unclear population"]} leave the population unclear '
        f'and {len(difference)} indicate another pathway. These judgments use excerpts selected to check counts. '
        'They identify ambiguity even when no count was previously available. The original eligibility decision stays in the record.',
        table(
            ['Record with a different pathway', 'Earlier pathway', 'Later reading'],
            [
                [
                    f'[{r["database"]} {r["identifier"]}]({r["url"]})',
                    groups[r['pathway']],
                    groups[c.EXPOSURES[r['group']]],
                ]
                for r in difference
            ],
        ),
        '## How scope limits the current export',
        'After an independent AI review of the count audit, POLIS limited participant counts to reports and trial registrations '
        'with one linked POLIS ID, at most one retained registration and the same pathway. A second identifier can refer to '
        'the same trial. POLIS withholds the count until the identifiers are reconciled. A single ID can be provisional.',
        'The deposit records retain their original readings in this audit. A study total cannot establish who appears in the deposited '
        'measurements. For instance, GSE74975 and GSE230494 have different [study units](../data/counts.csv) and '
        '[sample label totals](../data/review/sample_sheets.csv). Never substitute one for the other. '
        'PMID 28595644 has two study links and distinct trial and profiling totals. See the [scope record](../docs/count-scope.md).',
        f'Of the {len(numeric)} records with at least one released count, '
        f'{sum(r["id_scope"]=="provisional record" for r in numeric)} have a provisional ID for one record and '
        f'{sum(bool(r["shared_registrations"]) for r in numeric)} cite a registration shared with other included records. '
        'The two groups can overlap. Check `id_scope`, `shared_registrations` and `count_warning` before comparing numbers. '
        'One connected trial can have several report-specific populations.',
        'POLIS also withholds receipt totals that coincide with an analysis subset without matching exposure evidence in the '
        'typed claims. A disjoint registration prevents release of both counts. [See the source checks](../docs/count-scope.md#checks-against-earlier-claims).',
        '## What happened to the earlier counts?',
        table(
            ['Outcome', 'Received', 'Repeated'],
            [
                [reason[:1].upper() + reason[1:], results['received'][reason], results['repeated'][reason]]
                for reason in sorted(set(results['received']) | set(results['repeated']))
            ],
        ),
        'A value requires the same pathway and exact reproduction of the earlier number. A new lead is a number offered for '
        'an initially empty field. It remains outside the export. The group-specific checks for P0092 and P0101 take precedence '
        'over agreement on a mixed total. A lack of support in the selected text does not demonstrate that a reported value was wrong.',
        'The earlier readings remain in the [structured archive](../data/review/history/2026-12-26.6/assessments/readings.csv). '
        'The current assessment and filtered exports leave counts outside the supported set blank. '
        'The [separately typed population claims](population-checks.md) distinguish study and group counts from counts in this '
        'record-level audit. None of these tables provides a pooled denominator.',
        '## Reading process',
        f'Two separate AI sessions read {len(rows)} files in different orders. These include all {len(primary)} supported records, '
        '54 additional controlled infection or sequential records from the earlier filter and six diagnostic cases. '
        f'A third session read {changed} cases with differences. When the group differed, all three fields were reconsidered. '
        'When only the numbers differed, agreed answers remained fixed.',
        table(
            [
                'Independent question',
                'Matching answers',
                'Both unclear (U)',
                'Matching numbers',
                'Differences',
            ],
            [
                [
                    label,
                    len(rows) - by_field[q],
                    sum(r['first'].split()[i] == r['second'].split()[i] == 'U' for r in rows),
                    '—'
                    if not i
                    else sum(r['first'].split()[i] == r['second'].split()[i] != 'U' for r in rows),
                    by_field[q],
                ]
                for i, (q, label) in enumerate(
                    [
                        ('group', 'Exposure and group'),
                        ('received', 'Number who received'),
                        ('repeated', 'Number repeatedly measured'),
                    ]
                )
            ],
        ),
        'Agreement includes shared uncertainty. The readers used the same model and selected evidence. '
        'These readings can share errors. They were conducted after the eligibility review, without human checking. '
        'The two additional sets stay separate. Their counts do not affect the eligibility flow or add records to the comparison.',
        'Selections favored aggregate population and repeated-measure statements. Files used fixed header information, up to 23 '
        'ranked selections per source and approximate character budgets of 4,100 for the record and 1,800 for an accompanying report. '
        'Missing evidence in the selected sections can reduce confirmation. A paper cannot supply the participant count of a deposit.',
        f'Check the [input digests]({base}/plan.json), [record files]({base}/packets.csv), [numbered references]({base}/lines.csv), '
        f'[agent register]({base}/reviewers.csv) and [individual judgments]({base}/readings.csv). The columns received and repeated '
        'in the audit table describe the new opinions. Only the released columns reproduce the retained counts. U means unclear. '
        'M denotes combined groups and O denotes a design outside the stated scope. I, B and V indicate controlled infection, both '
        'interventions in sequence and assigned vaccination alone.',
    ]
    return '\n\n'.join(lines) + '\n'


def products(d):
    if 'denominators' not in d:
        return {}
    rows = d['denominators']
    require(d['assessments'] == annotate(d['assessments'], rows), 'Stale population check')
    return {
        'catalog/denominator-checks.csv': s.as_csv(OUT, rows),
        'catalog/denominator-checks.md': findings(rows),
    }
