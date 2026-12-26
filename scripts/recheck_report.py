"""Replay the two post hoc eligibility checks without amending the primary vote ledger."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import re

import agent_review as a
from catalog import DATA, ROOT, require
import record_index as ri
from render import GENERATED, fmt, table
from review_results import KEY, read, subset
import screening as s
import title_audit as titles

BASE = DATA / 'review/history/2026-12-26.9/checks'
PEOPLE = ('code', 'provider', 'model', 'role', 'stage', 'instructions', 'additional', 'first_used')
FILES = (*KEY, 'basis', 'passages', 'characters', 'sha256', 'retrieved_utc', 'raw_sha256', 'original_utc')
READINGS = (*s.FIELDS, 'submitted_utc', 'position', 'sha256')
CODES = ('AI-F1', 'AI-F2', 'AI-F3')
ROLES = ('reviewer', 'reviewer', 'adjudicator')
GROUPS = ('title exclusion', 'original inclusion')
HOLD = ('withheld', 'inconsistent')
RESULT = (
    *KEY,
    'url',
    'study_ids',
    'selection',
    'previous_reason',
    'signal',
    'previous_fields',
    'basis',
    'decision_1',
    'reason_1',
    'decision_2',
    'reason_2',
    'adjudicated',
    'result',
    'reason',
    'duplicate_database',
    'duplicate_identifier',
    'action',
    'sources',
)
ACTIONS = {
    GROUPS[0]: {
        'include': 'possible miss',
        'exclude': 'retain exclusion',
        'unclear': 'open lead',
        'unavailable': 'open lead',
    },
    GROUPS[1]: {
        'include': 'supported',
        'exclude': 'disputed inclusion',
        'unclear': 'unresolved inclusion',
        'unavailable': 'unresolved inclusion',
    },
}


def selected(d, votes):
    original = {s.record_key(row): row for row in d['title_screen']}
    first = {s.record_key(row): row for row in d['assessments']}
    answers = {s.record_key(row): row for row in votes}
    require(original.keys() == answers.keys() and len(answers) == len(votes), 'Title check frame differs')
    result = {}
    for k, r in original.items():
        flags = {answers[k]['answer_1'], answers[k]['answer_2']}
        signal = (
            titles.SIGNALS[0] if 'P' in flags else titles.SIGNALS[1] if 'U' in flags else titles.SIGNALS[2]
        )
        prev = first.get(k, {})
        fields = prev.get('archived_extraction', prev.get('extraction', ''))
        if r['result'] == 'exclude' and signal != titles.SIGNALS[2]:
            group = GROUPS[0]
        elif prev.get('outcome') == 'include' and (fields in HOLD or signal == titles.SIGNALS[2]):
            group = GROUPS[1]
        else:
            continue
        result[k] = dict(
            selection=group,
            previous_reason=r['reason'] or '',
            signal=signal,
            previous_fields=fields,
            study_ids=prev.get('study_ids', []),
        )
    return result


def check_seats(folder):
    rows = read(folder / 'reviewers.csv', PEOPLE)
    require(len(rows) == 3, 'Missing follow-up reviewer')
    for row, code, role in zip(rows, CODES, ROLES):
        require(
            (row['code'], row['role'], row['stage']) == (code, role, 'eligibility check')
            and row['provider']
            and row['model']
            and row['first_used'] == '2026-12-26'
            and (row['instructions'], row['additional']) == ('docs/follow-title.md', 'docs/record-recheck.md')
            and all((ROOT / row[f]).is_file() for f in ('instructions', 'additional')),
            'Invalid follow-up reviewer',
        )


def filename(key):
    return re.sub(r'[^A-Za-z0-9]+', '-', ' '.join(key)).strip('-').lower() + '.txt'


def assignments(frame, code):
    # Two independently shuffled blocks, followed in a separate session by anonymous differences.
    seq = []
    for group in GROUPS:
        block = (k for k, r in frame.items() if r['selection'] == group)
        seq.extend(sorted(block, key=lambda k: a.digest(['POLIS-audit-1', code[3:], filename(k)])))
    return {key: str(i) for i, key in enumerate(seq, 1)}


def timestamp(value, as_of):
    stamp = datetime.fromisoformat(value)
    require(
        stamp.tzinfo == timezone.utc and stamp.date() <= as_of, 'Follow-up time outside the reviewed period'
    )
    return stamp


def reconcile(frame, records, files, votes, as_of):
    inputs = {s.record_key(x): x for x in files}
    by_record = defaultdict(list)
    for v in votes:
        by_record[s.record_key(v)].append(v)
    require(
        len(files) == len(inputs) == len(frame) and inputs.keys() == by_record.keys() == frame.keys(),
        'Follow-up records, evidence or assignments differ',
    )
    order = {c: assignments(frame, c) for c in CODES[:2]}
    positions = set()
    judged = 0
    out = []
    for k, meta in sorted(frame.items()):
        r = inputs[k]
        readings = sorted(by_record[k], key=lambda x: x['reviewer'])
        n = len(readings)
        require(
            n in (2, 3)
            and tuple(x['reviewer'] for x in readings) == CODES[:n]
            and tuple(x['role'] for x in readings) == ROLES[:n],
            f'Invalid follow-up seats for {k}',
        )
        require(
            r['basis'] in ('title only', 'repository record', 'article excerpts', 'web page', 'abstract')
            and all(re.fullmatch('[0-9a-f]{64}', r[x]) for x in ('sha256', 'raw_sha256'))
            and all(re.fullmatch('[1-9][0-9]*', r[x]) for x in ('characters', 'passages'))
            and int(r['characters']) > int(r['passages']),
            f'Invalid follow-up evidence for {k}',
        )
        retrieved = timestamp(r['retrieved_utc'], as_of)
        require(timestamp(r['original_utc'], as_of) <= retrieved, 'Original cache postdates follow-up')
        for v in readings:
            code = v['reviewer']
            s.validate_vote(subset(v, s.FIELDS), records, as_of, CODES)
            submitted = timestamp(v['submitted_utc'], as_of)
            require(
                v['stage'] == 'full'
                and v['source_url'] == records[k]['url']
                and submitted >= retrieved
                and submitted.date().isoformat() == v['decided_on'] == '2026-12-26'
                and v['sha256'] == r['sha256'],
                f'Follow-up source or time differs for {k}',
            )
            locs = v['locator'].split('|')
            require(
                1 <= len(locs) <= 4
                and len(set(locs)) == len(locs)
                and all(
                    x == 'title' or (re.fullmatch('P[1-9][0-9]*', x) and int(x[1:]) <= int(r['passages']))
                    for x in locs
                ),
                f'Invalid follow-up locator for {k}',
            )
            if code == CODES[2]:
                require(
                    re.fullmatch('[1-9][0-9]*', v['position'])
                    and submitted >= max(timestamp(x['submitted_utc'], as_of) for x in readings[:2]),
                    f'Follow-up adjudication out of sequence for {k}',
                )
                positions.add(int(v['position']))
                judged += 1
            else:
                require(order[code][k] == v['position'], f'Wrong follow-up assignment for {k}')
        decision, reason, db, identity = s.consensus(readings, k)
        require(decision in a.DECISIONS, f'Missing follow-up adjudication for {k}')
        out.append(
            dict(
                **subset(r, KEY),
                url=records[k]['url'],
                **meta,
                basis=r['basis'],
                decision_1=readings[0]['decision'],
                reason_1=readings[0]['reason'],
                decision_2=readings[1]['decision'],
                reason_2=readings[1]['reason'],
                adjudicated='yes' if n == 3 else 'no',
                result=decision,
                reason=reason,
                duplicate_database=db,
                duplicate_identifier=identity,
                action=ACTIONS[meta['selection']][decision],
                sources=' / '.join(x['reviewer'] + ' ' + x['locator'] for x in readings),
            )
        )
    require(positions == set(range(1, judged + 1)), 'Missing or duplicated adjudication position')
    return out


def published(d, folder=BASE, title_folder=titles.BASE):
    check_seats(folder)
    frame = selected(d, read(title_folder / 'readings.csv', titles.VOTES))
    as_of = datetime.fromisoformat(d['snapshot']['reviewed_utc']).date()
    return reconcile(
        frame,
        s.candidates(d),
        read(folder / 'files.csv', FILES),
        read(folder / 'readings.csv', READINGS),
        as_of,
    )


def annotate(rows, checks):
    lookup = {s.record_key(r): r['action'] for r in checks if r['selection'] == GROUPS[1]}
    out = []
    for r in rows:
        check = lookup.get(s.record_key(r), '')
        available = (
            r['outcome'] == 'include'
            and r['active'] == 'yes'
            and r['extraction'] in ('agreed', 'adjudicated')
            and check in ('', 'supported')
        )
        out.append({**r, 'eligibility_check': check, 'retained_fields': 'yes' if available else 'no'})
    return out


def findings(checks, rows):
    excluded = [r for r in checks if r['selection'] == GROUPS[0]]
    included = [r for r in checks if r['selection'] == GROUPS[1]]
    reasons = Counter(r['reason'] == r['previous_reason'] for r in excluded if r['result'] == 'exclude')
    states = ('include', 'exclude', 'unclear', 'unavailable')

    def counts(label, group):
        c = Counter(r['result'] for r in group)
        return [label, len(group), *[c[key] for key in states]]

    decision = sum(r['decision_1'] != r['decision_2'] for r in checks)
    differences = sum(r['adjudicated'] == 'yes' for r in checks)
    total = sum(r['outcome'] == 'include' for r in rows)
    held = sum(r['result'] != 'include' for r in included)
    unconfirmed = sum(r['result'] == 'include' and r['previous_fields'] in HOLD for r in included)
    baseline = total - held
    suggested = sum(r['result'] == 'include' for r in excluded)
    live = [r for r in rows if r['retained_fields'] == 'yes']
    c = Counter(r['pathway'] for r in live)
    path = '../data/review/history/2026-12-26.9/checks'
    summary = [
        GENERATED + '# Rechecking disputed eligibility',
        '[All follow-up decisions](rechecks.csv) · [Filtered record fields](retained-records.csv) · [Original assessments](assessments.csv) · [Title check](title-audit.md)',
        'For descriptive summaries use the subsequent [independent confirmation](confirmation.md). '
        f'**{fmt(len(live))} records have fields after this initial check.** '
        f'The initial filter preserves records later suspended by a [publication notice](publication-status.md) '
        f'(currently {sum(r.get("notice_effect") == "suspend" for r in live)}). '
        f'The initial records cover {c["infection"]} controlled infection records, {c["vaccine_then_infection"]} vaccination followed by infection and {c["vaccine"]} assigned vaccine alone. '
        'The same study can contribute several records. The screen does not establish permission to reuse data or comparability of measurements.',
        '## What changed in the analysis set?',
        f'The [original decisions](screening.csv) included **{fmt(total)}** records. The additional readers disputed '
        f'{sum(r["result"] == "exclude" for r in included)} and could not confirm {sum(r["result"] in ("unclear", "unavailable") for r in included)} others. '
        f'Setting aside all {held} leaves **{fmt(baseline)}** original inclusions. Of those, {unconfirmed} still lacked reliable extracted fields. '
        f'That leaves **{fmt(baseline - unconfirmed)}** records with fields in the frozen comparison. The current export also drops any superseded decisions. '
        'It does not introduce new votes or restore withheld fields.',
        f'The check found {suggested} possible missed inclusion among previous title exclusions. Counting this lead would give {fmt(baseline + suggested)} records under the same eligibility filter. '
        'This lead remains separate pending a documented amendment and extraction. Unclear and insufficient cases also remain visible. '
        'These counts show the effect of different handling rules. They cannot estimate recall or the false-positive rate.',
        '## Which records were checked?',
        'Two AI agents reread every flagged title exclusion, every inclusion with withheld or inconsistent fields, and every inclusion that both additional title readers would have excluded. '
        'Each reason was defined in the [follow-up procedure](../docs/follow-title.md) or the [included-record check](../docs/record-recheck.md). '
        'The second group was chosen after the original results were known. No human reviewed the decisions.',
        table(
            [
                'Previous decision and reason for checking',
                'Checked',
                'Include',
                'Exclude',
                'Unclear',
                'Insufficient evidence',
            ],
            [
                counts(
                    'Title exclusion, at least one possible',
                    [r for r in excluded if r['signal'] == titles.SIGNALS[0]],
                ),
                counts(
                    'Title exclusion, uncertainty only',
                    [r for r in excluded if r['signal'] == titles.SIGNALS[1]],
                ),
                counts('All flagged title exclusions', excluded),
                counts(
                    'Inclusion, fields withheld only',
                    [r for r in included if r['signal'] != titles.SIGNALS[2]],
                ),
                counts(
                    'Inclusion, both title readers excluded only',
                    [r for r in included if r['previous_fields'] not in HOLD],
                ),
                counts(
                    'Inclusion, both reasons',
                    [
                        r
                        for r in included
                        if r['signal'] == titles.SIGNALS[2] and r['previous_fields'] in HOLD
                    ],
                ),
                counts('All flagged inclusions', included),
            ],
        ),
        f'Of the {sum(reasons.values())} title exclusions sustained, {reasons[True]} kept the same exclusion reason and {reasons[False]} changed reason. '
        '“Uncertainty only” means neither title reader marked the record plausible and at least one was unsure. '
        '“Insufficient evidence” means the supplied material could not support an assessment. An unclear record had ambiguous evidence.',
        '## Records that crossed the eligibility boundary',
        table(
            ['Record', 'Original decision', 'Follow-up', 'Finding'],
            [
                [
                    f'[{r["database"]} {r["identifier"]}]({r["url"]})',
                    r['selection'],
                    r['result'],
                    r['reason'].replace('_', ' ') or r['action'],
                ]
                for r in checks
                if r['action'] in ('disputed inclusion', 'possible miss')
            ],
        ),
        'The [paired vaccine trial samples](https://pmc.ncbi.nlm.nih.gov/articles/PMC5362038/) warrant separate extraction. '
        'The [workplace vaccination study](https://pmc.ncbi.nlm.nih.gov/articles/PMC8685392/) grouped staff by voluntary uptake. '
        'The [secondary report](https://pubmed.ncbi.nlm.nih.gov/27707932/) did not report the repeated host outcomes of its parent study. '
        'Each decision applies to that report alone.',
        '## Evidence and agreement',
        table(
            ['Additional source', 'Title exclusions', 'Original inclusions'],
            [
                [basis, *[sum(r['basis'] == basis for r in group) for group in (excluded, included)]]
                for basis in sorted({r['basis'] for r in checks})
            ],
        ),
        f'AI-F1 and AI-F2 gave matching decisions, reasons and duplicate targets on **{len(checks) - differences} of {len(checks)}** records. '
        f'They differed on the decision for {decision} and on the reason or duplicate target for {differences - decision}. '
        f'AI-F3 reviewed all {differences} differences with the evidence and both opinions stripped of reviewer names. '
        'These were separate sessions of the same model. The texts and the kinds of errors can overlap.',
        f'The [reviewers]({path}/reviewers.csv), [evidence file digests]({path}/files.csv) and [all readings]({path}/readings.csv) support replay. '
        'Source type describes the new retrieval. Original summaries and bibliographic metadata were also supplied when available. '
        'A title-only retrieval may therefore have an older summary. The passage numbers refer to the private reading file. Source text and short verification excerpts stay private.',
    ]
    return '\n\n'.join(summary) + '\n'


def products(d):
    if 'rechecks' not in d:
        return {}
    records = d['assessments']
    checks = d['rechecks']
    require(
        records == annotate(records, checks), 'Current field retention differs from the additional checks'
    )
    return {
        'catalog/rechecks.csv': s.as_csv(RESULT, checks),
        'catalog/retained-records.csv': s.as_csv(
            ri.OUT, (r for r in records if r['retained_fields'] == 'yes')
        ),
        'catalog/rechecks.md': findings(checks, records),
    }
