"""Verify the outcome-specific appraisals, without private packets or a network.

Integrity checks reproduce membership, all paired comparisons, the adjudicator's
choices, and application of the declared rules. They cannot validate clinical
interpretation or replace consultation of the cited sources.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
import re
from functools import lru_cache

from catalog import DATA, ROOT, indexed, plain_cell, public_url, require
from controlled_capture import digest, rows
from controlled_review import BASE as EARLIER, SHA, hash_file, obj, signed
from reference_review import read_time

BASE = DATA / 'review/history/2026-12-27.3/bias'
EDITION = BASE.parent.name
SUPPLEMENT_PLAN = '977621f9bdb19c38b097b617eca10577f3142e534a8fb8dccf9f92cbb3a96f63'
SUPPLEMENT_FINAL = 'a0aa95f8440c6f90ddf851844847439da0658533fc1d98e36b18131575256cf7'
PLAN = '716d7eb4bad1bde6f0a03f3b1600c1ab0f43d97037c9c5c42536beb1326d054a'
DOMAINS = ('selection', 'period', 'missing', 'measurement', 'analysis', 'reporting')
LABEL = dict(
    zip(DOMAINS, ('Selection', 'Group and period', 'Missing data', 'Measurement', 'Analysis', 'Reporting'))
)
RISK = {
    'L': 'Low risk',
    'C': 'Some concerns',
    'H': 'High risk',
    'U': 'Indeterminate',
    'X': 'No eligible result',
}
REPEAT = {
    'D': 'Direct follow-up',
    'P': 'Paired analysis',
    'G': 'Group only',
    'U': 'Unclear',
    'X': 'Outside target',
}
ANSWER = {'Y': 'Yes', 'N': 'No', 'R': 'Not reported', 'D': 'Cannot determine', 'A': 'Not applicable'}
FORM = {'S': 'Case series', 'B': 'Before–after'}
QUESTIONS = {
    'S': (
        'Clear objective',
        'Defined population and case criteria',
        'Consecutive entry',
        'Comparable participants',
        'Assigned event described',
        'Valid, reliable and consistent outcome',
        'Adequate observation period',
        'Statistical methods described',
        'Results described adequately',
    ),
    'B': (
        'Clear objective',
        'Prespecified eligibility',
        'Representative of eligible population',
        'All eligible participants included',
        'Sample size justified for this result',
        'Consistent, described event',
        'Prespecified, valid and consistent outcome',
        'Assessor masking',
        'Limited, accounted loss to follow-up',
        'Change analysis and test',
        'Repeated observations on both sides',
        'Group-level delivery accounted for',
    ),
}
READERS = ('first', 'second', 'preliminary')
EXPOSURE = {
    'I': 'Infection only',
    'V': 'Vaccination then infection',
    'S': 'Both arms, reported separately',
    'M': 'Mixed or pooled arms',
    'U': 'Unresolved result',
}
SCOPE_FILES = (
    'plan.json',
    'expanded/plan.json',
    'interpretation.csv',
    'sources-linked.csv',
    'groups/final.json',
    'clarification/final.json',
    'scope.csv',
    'viral-load.csv',
    'annotations.csv',
    'annotation-check.json',
)
EXTRA = {
    'M051': 'candidate',
    'C174': 'named report',
    'C182': 'sequential check',
    'C200': 'sequential check',
    'C220': 'sequential check',
    'C009': 'prior check',
}
ORDER = ('H', 'U', 'C', 'L')
VOTE_FIELDS = [
    'item',
    'role',
    'position',
    'repeat',
    'people',
    'items',
    'repeat_lines',
    'repeat_reason',
    *(key + suffix for key in DOMAINS for suffix in ('', '_lines', '_reason')),
]


def table(path, header=None):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        names = reader.fieldnames
        require(
            names and len(set(names)) == len(names) and (header is None or names == header),
            f'Invalid appraisal columns in {path.name}',
        )
        data = list(reader)
    require(data, 'Empty appraisal file')
    for n, r in enumerate(data, 2):
        require(None not in r and None not in r.values(), 'Invalid appraisal row length')
        for key, t in r.items():
            require(t == t.strip(), f'Invalid whitespace in {path.name} row {n}')
            plain_cell(t, key, f'{path.name} row {n}')
    return data


def overall(r):
    """Ordered gates, never a sum of checklist items."""
    values = {r[k] for k in DOMAINS}
    require(r['repeat'] in REPEAT and values <= RISK.keys(), 'Unknown appraisal code')
    if r['repeat'] == 'X':
        require(values == {'X'}, 'Ineligible results must be set aside throughout')
        return 'X'
    require('X' not in values, 'Incomplete eligible assessment')
    if r['repeat'] in ('G', 'U'):
        require(r['missing'] in ('H', 'U'), 'Repetition gap hidden')
    return next(code for code in ORDER if code in values)


def item_values(r):
    return {
        'repeat': r['repeat'],
        'people': r['people'],
        **{f'Q{i}': v for i, v in enumerate(r['items'], 1)},
        **{k: r[k] for k in DOMAINS},
    }


def compare(a, b):
    x, y = item_values(a), item_values(b)
    require(x.keys() == y.keys(), 'Mismatched appraisal forms')
    return [k for k in x if x[k] != y[k]]


def refs(text, n):
    require(
        re.fullmatch(r'[1-9]\d*(,[1-9]\d*)*', text) and max(map(int, text.split(','))) <= n,
        'Invalid appraisal line reference',
    )
    return list(dict.fromkeys(int(x) for x in text.split(',')))


def vote(r, target, n):
    size = len(QUESTIONS[target['tool']])
    require(
        r['item'] == target['item'] and len(r['items']) == size and set(r['items']) <= ANSWER.keys(),
        'Invalid form or item answer',
    )
    require((r['items'] == 'A' * size) == (r['repeat'] == 'X'), 'Wrong exclusions on form')
    require(
        not r['people'] or (r['repeat'] in ('D', 'P') and re.fullmatch(r'[1-9]\d*', r['people'])),
        'Unsupported count',
    )
    for k in ('repeat', *DOMAINS):
        refs(r[k + '_lines'], n)
        require(24 <= len(r[k + '_reason']) <= 425, 'Missing or truncated appraisal reason')
    return overall(r)


def verify_assignment(folder, groups, sources):
    given = table(folder / 'assignments.csv', ['reader', 'position', 'item', 'packet_sha256'])
    expected = []
    for idx, group in groups.items():
        for code in 'ABC':
            role = code + str(idx)
            order = sorted(group, key=lambda k: digest(('POLIS appraisal • ' + role + ' • ' + k).encode()))
            for pos, k in enumerate(order, 1):
                expected.append(
                    dict(
                        reader=role, position=f'{pos:02}', item=k, packet_sha256=sources[k]['packet_sha256']
                    )
                )
    require(given == expected, 'Different masked reading assignments')
    return {(r['reader'], r['item']): r['position'] for r in given}


def check_resolution(r, choices, target, n):
    require(r['role'] == 'resolution' and r['position'] == choices['C']['position'], 'Wrong adjudicator')
    vote(r, target, n)
    refs(r['decision_lines'], n)
    require(
        60 <= len(r['decision']) <= 1800 and re.fullmatch('[ABC*]{7}', r['sources']),
        'Missing reasons or resolution',
    )
    for k, choice in zip(('repeat', *DOMAINS), r['sources']):
        if choice == '*':
            continue
        fields = (k, k + '_lines', k + '_reason') + (('people',) if k == 'repeat' else ())
        require(all(r[f] == choices[choice][f] for f in fields), 'Selected reading and decision disagree')


def verify_set(path, idx, group, targets, sources, positions, plan):
    folder = path / f'set{idx}'
    start = folder / 'initial.json'
    info = obj(start)
    result = obj(folder / 'final.json')
    signed(folder / 'votes.csv', info['ballots'])
    signed(start, result['initial'])
    signed(folder / 'resolutions.csv', result['resolutions'])
    require(
        info['plan'] == hash_file(path / 'plan.json')
        and read_time(plan['created_utc']) <= read_time(info['utc']) <= read_time(result['utc']),
        'Reading or resolution predates its inputs',
    )
    require(
        set(info['submissions']) == {role + str(idx) for role in 'ABC'}
        and len(set(info['submissions'].values())) == 3
        and all(SHA.fullmatch(v) for v in info['submissions'].values()),
        'Missing independent submissions',
    )
    independent = table(folder / 'votes.csv', VOTE_FIELDS)
    resolved = indexed(
        table(folder / 'resolutions.csv', VOTE_FIELDS + ['sources', 'decision_lines', 'decision']), 'item'
    )
    require(len(independent) == 3 * len(group) and set(resolved) == set(group), 'Incomplete appraisal set')
    by_report = defaultdict(dict)
    for r in independent:
        k = r['item']
        require(k in resolved and r['role'] in READERS, 'Unexpected reading')
        role = 'ABC'[READERS.index(r['role'])]
        require(
            role not in by_report[k] and r['position'] == positions[role + str(idx), k],
            'Masked reader mismatch',
        )
        vote(r, targets[k], int(sources[k]['lines']))
        by_report[k][role] = r
    for k, r in resolved.items():
        check_resolution(r, by_report[k], targets[k], int(sources[k]['lines']))
    return dict(by_report), resolved


@lru_cache(maxsize=None)
def prior_files(block):
    require(block in ('proof', 'extra', 'followup', 'checks', 'reconcile'), 'Invalid report source')
    return indexed(rows(EARLIER / block / 'files.csv'), 'item')


def inputs():
    signed(BASE / 'plan.json', PLAN)
    plan = obj(BASE / 'plan.json')
    for file, sha in plan['inputs'].items():
        signed(ROOT / file, sha)
    scores = obj(EARLIER.parent / 'evaluation/result.json')['strata']
    a, b, c = [scores[key]['members'] for key in ('infection', 'sequential', 'higher_confidence')]
    primary = list(dict.fromkeys(a + b + c))
    targets = indexed(table(BASE / 'targets.csv'), 'item')
    sources = indexed(table(BASE / 'sources.csv'), 'item')
    disclosures = indexed(table(BASE / 'interests.csv'), 'item')
    regs = indexed(table(BASE / 'registries.csv'), 'registry')
    require(
        list(targets) == primary + list(EXTRA) and set(sources) == set(targets) == set(disclosures),
        'Results differ from frozen scope',
    )
    require(len({x['pmid'] for x in targets.values()}) == len(targets), 'Duplicate publication')
    require(
        set(regs) == {z.rstrip('?') for x in targets.values() for z in x['registries'].split('|') if z},
        'Registry links incomplete',
    )
    for key, t in targets.items():
        grp = (
            'infection'
            if key in a
            else 'sequential'
            if key in b
            else 'shortlist only'
            if key in c
            else EXTRA[key]
        )
        require(
            t['panel'] == grp and t['shortlist'] == ('yes' if key in c else 'no') and t['tool'] in FORM,
            'Appraisal stratum or instrument mismatch',
        )
        f = sources[key]
        original = prior_files(f['block'])[f['previous']]
        require(
            t['pmid'] == f['pmid'] == original['pmid']
            and t['doi'] == original['doi']
            and f['prior_packet_sha256'] == original['sha256']
            and public_url(f['url']),
            'Unsupported paper identity',
        )
        require(
            f['article_sha256'] == original['article_sha256'] and SHA.fullmatch(f['packet_sha256']),
            'Source mismatch',
        )
    notes = {(r['item'], r['line']): r for r in table(BASE / 'notes.csv')}
    evidence = defaultdict(list)
    for r in table(BASE / 'evidence.csv'):
        k = r['item']
        require(
            k in targets
            and r['line'] == str(len(evidence[k]) + 1)
            and SHA.fullmatch(r['sha256'])
            and r['locator'],
            'Invalid reporting evidence',
        )
        if r['source'] == 'Source note':
            record = notes.pop((k, r['line']), {})
            require(
                record
                and record['locator'] == r['locator']
                and digest(record['note'].encode()) == r['sha256'],
                'Different public source note',
            )
        if r['source'] == 'Disclosure':
            require(
                digest(disclosures[k]['disclosure'].encode()) == r['sha256'],
                'Disclosure differs from packet',
            )
        evidence[k].append(r)
    require(
        not notes and all(len(evidence[k]) == int(s['lines']) for k, s in sources.items()),
        'Missing reporting evidence',
    )
    groups = {1: a[:10], 2: a[10:], 3: list(targets)[19:]}
    positions = verify_assignment(BASE, groups, sources)
    return dict(
        plan=plan,
        primary=primary,
        infection=a,
        sequential=b,
        shortlist=c,
        targets=targets,
        sources=sources,
        groups=groups,
        positions=positions,
        registries=regs,
        interests=disclosures,
        evidence=dict(evidence),
    )


ADDENDUM = '691c36f0d172c32efe71c4377920f826d35d6a35f1c132ca88f432853392d6be'
# This content digest covers both rounds and the contextual crosswalk.
FREEZE = '1c7de5ae9b870bae4f42eee4f618d7bb85a77aa13f17b9231848683df759b006'


def verify_expansion(data):
    folder = BASE / 'expanded'
    signed(folder / 'plan.json', ADDENDUM)
    plan = obj(folder / 'plan.json')
    for file, sha in plan['inputs'].items():
        signed(ROOT / file, sha)
    groups = {int(i): keys for i, keys in plan['groups'].items()}
    sources = indexed(table(folder / 'sources.csv'), 'item')
    require(
        set(groups) == {4, 5}
        and list(sources) == groups[4] + groups[5]
        and sources.keys() <= data['sources'].keys(),
        'Wrong reassessment groups',
    )
    require(
        all(
            read_time(obj(BASE / f'set{i}/initial.json')['utc']) <= read_time(plan['created_utc'])
            for i in range(1, 4)
        ),
        'Uncommitted first readings',
    )
    positions = verify_assignment(folder, groups, sources)
    evidence = {k: list(v) for k, v in data['evidence'].items()}
    for line in table(folder / 'notes.csv'):
        k = line['item']
        require(
            k in sources
            and line['line'] == str(len(evidence[k]) + 1)
            and line['sha256'] == digest(line['note'].encode())
            and line['locator'],
            'Invalid additional evidence',
        )
        evidence[k].append(
            dict(
                item=k,
                source='Supplement',
                line=line['line'],
                locator=line['locator'],
                sha256=line['sha256'],
            )
        )
    for k, row in sources.items():
        old = data['sources'][k]
        require(
            row['original'] == old['packet_sha256']
            and row['packet_sha256'] != row['original']
            and int(old['lines']) < int(row['lines']) == len(evidence[k]),
            'Appraisal evidence did not expand',
        )
    return dict(
        root=folder, plan=plan, groups=groups, sources=sources, positions=positions, evidence=evidence
    )


def priority(r, source, context):
    """Prioritize verification, never weight studies by a checklist total."""
    level = overall(r)
    if level == 'X':
        return 'Outside target'
    if level == 'H':
        return 'Set aside'
    if level == 'U':
        return 'Resolve uncertainty'
    if (
        r['repeat'] in ('D', 'P')
        and r['people']
        and (source['article_sha256'] or source['level'] == 'publisher full report')
        and r['period'] == 'L'
        and r['missing'] == 'L'
        and context['group_status'] in ('clear', 'reuse')
    ):
        return 'Verify once' if context['group_status'] == 'reuse' else 'Verify first'
    return 'Check limitations'


def check_context(data, prior=None):
    context = indexed(table(BASE / 'interpretation.csv'), 'item')
    require(list(context) == list(data['targets']), 'Missing study context')
    for k, row in context.items():
        target = data['targets'][k]
        require(
            row['group_status'] in ('clear', 'mixed', 'limited', 'reuse', 'outside')
            and set(row['applicable_ids'].split('|')) <= set(target['families'].split('|'))
            and len(row['verification']) >= 48
            and len(row['overlap']) >= 36,
            'Missing evidence caveat',
        )
        if prior is not None:
            z = prior[k]
            accounting = prior['W006'] if k == 'C182' else z
            require(
                (
                    target['pmid'],
                    target['doi'],
                    row['earlier_repeat'],
                    row['accounting_repeat'],
                    row['earlier_count'],
                    row['prior_role'],
                )
                == (
                    z['pmid'],
                    z['doi'],
                    z['repeat'],
                    accounting['verified_repeat'],
                    accounting['verified_count'],
                    z['contribution'],
                ),
                'Wrong earlier decision',
            )
    return context


def replay(prior=None):
    data = inputs()
    data['context'] = check_context(data, prior)
    extra = verify_expansion(data)
    data['all_evidence'] = extra['evidence']
    initial, latest = {}, {}
    batch = {}
    for order, frame in enumerate([dict(data, root=BASE), extra]):
        for idx, group in frame['groups'].items():
            votes, resolved = verify_set(
                frame['root'],
                idx,
                group,
                data['targets'],
                frame['sources'],
                frame['positions'],
                frame['plan'],
            )
            batch[idx] = dict(votes=votes, resolutions=resolved)
            for k in group:
                current = dict(batch=idx, opinions=votes[k], decision=resolved[k])
                if order == 0:
                    initial[k] = current
                latest[k] = current
    require(set(initial) == set(latest) == set(data['targets']), 'Incomplete appraisal history')
    data.update(first=initial, current=latest, batches=batch)
    return finalize(data, extra)


def finalize(data, extra):
    batch = data['batches']
    latest = data['current']
    signed(BASE / 'freeze.json', FREEZE)
    lock = obj(BASE / 'freeze.json')
    expected = {BASE / name for name in SCOPE_FILES}
    for idx in batch:
        p = (BASE if idx <= 3 else BASE / 'expanded') / f'set{idx}/final.json'
        expected.add(p)
        require(read_time(obj(p)['utc']) <= read_time(lock['utc']), 'Late adjudication')
    require(
        lock['hashes'] == {p.relative_to(BASE).as_posix(): hash_file(p) for p in expected},
        'Modified appraisal history',
    )
    extra_sources = table(BASE / 'sources-linked.csv')
    for r in extra_sources:
        require(
            r['item'] in latest and public_url(r['url']) and r['locator'] and r['role'],
            'Invalid external appraisal source',
        )
    data['clarifications'] = check_clarifications(data, extra, lock)
    data['linked'] = extra_sources
    data['scope'], data['group_votes'] = check_groups(data, extra, lock)
    data['annotation_check'] = obj(BASE / 'annotation-check.json')
    require(read_time(data['annotation_check']['utc']) <= read_time(lock['utc']), 'Late annotation review')
    apply_supplement(data, extra, lock)
    return data


def assay_metadata(metadata, end):
    """Cross-check the aggregate BioSample review. Never treat records as participants."""
    now = read_time(metadata['utc'])
    require(now <= end, 'Late BioSample metadata')
    for key in ('supplement', 'code'):
        item = metadata[key]
        require(
            public_url(item['url'])
            and SHA.fullmatch(item['sha256'])
            and item['bytes'] > 0
            and read_time(item['utc']) <= now,
            'Missing provenance for supplement',
        )
    projects = metadata['projects']
    require(
        [(p['accession'], p['records']) for p in projects]
        == [('PRJNA1273890', 44), ('PRJNA1276501', 39), ('PRJNA1300956', 24), ('PRJNA1276569', 755)],
        'Wrong FLU010 deposit totals',
    )
    for p in projects:
        n = p['records']
        linked = read_time(p['linked_at'])
        require(
            linked <= now
            and SHA.fullmatch(p['linked_sha256'])
            and p['url'] == 'https://www.ncbi.nlm.nih.gov/bioproject/' + p['accession']
            and p['assay']
            and p['load_terms'] == 0
            and len(p['responses']) == (n + 149) // 150
            and all(
                linked <= read_time(log['utc']) <= now and SHA.fullmatch(log['sha256']) and log['bytes'] > 0
                for log in p['responses']
            ),
            'Invalid BioSample source record',
        )
        require(
            p['attributes'] and all(0 < count <= n for count in p['attributes'].values()),
            'Invalid BioSample fields',
        )
        for field, categories, allowed in [
            ('treatment', p['treatment'], {'placebo', 'vaccine'}),
            ('Time_Point', p['visits'], {'D-1', 'D28'}),
        ]:
            require(
                set(categories) <= allowed
                and sum(categories.values()) == p['attributes'].get(field, 0)
                and all(count > 0 for count in categories.values()),
                'Inconsistent BioSample annotations',
            )
    return projects


def apply_supplement(data, extra, lock):
    """One additional complete reading after finding the FLU010 supplement. Preserve every earlier set."""
    folder = BASE / 'supplement'
    signed(folder / 'plan.json', SUPPLEMENT_PLAN)
    signed(folder / 'set6/final.json', SUPPLEMENT_FINAL)
    plan = obj(folder / 'plan.json')
    for file, sha in plan['inputs'].items():
        signed(ROOT / file, sha)
    created = read_time(plan['created_utc'])
    key = 'C174'
    require(
        read_time(lock['utc']) <= created
        and plan['groups'] == {'6': [key]}
        and plan['version'] == EDITION
        and data['current'][key]['batch'] == 5
        and data['scope'][key]['exposure'] == 'I',
        'Unexpected scope or sequence of supplement',
    )
    metadata = obj(folder / 'metadata.json')
    data['biosamples'] = assay_metadata(metadata, created)
    sources = indexed(table(folder / 'sources.csv'), 'item')
    positions = verify_assignment(folder, {6: [key]}, sources)
    evidence = data['all_evidence'][key]
    notes = table(folder / 'notes.csv')
    for r in notes:
        require(
            r['item'] == key
            and r['line'] == str(len(evidence) + 1)
            and r['locator']
            and public_url(r['url'])
            and r['sha256'] == digest(r['note'].encode()),
            'Missing or altered supplement evidence',
        )
        evidence.append({f: r[f] for f in ('item', 'line', 'source', 'locator', 'sha256')})
    old = extra['sources'][key]
    require(
        list(sources) == [key]
        and sources[key]['original'] == old['packet_sha256']
        and sources[key]['packet_sha256'] != old['packet_sha256']
        and int(old['lines']) < int(sources[key]['lines']) == len(evidence)
        and notes[0]['url'].split('#')[0] == metadata['supplement']['url'],
        'Incorrect supplement source',
    )
    votes, resolved = verify_set(folder, 6, [key], data['targets'], sources, positions, plan)
    data['batches'][6] = dict(votes=votes, resolutions=resolved)
    data['current'][key] = dict(batch=6, opinions=votes[key], decision=resolved[key])
    data['supplement_notes'] = {(key, r['line']): r for r in notes}
    data['linked'].extend(
        dict(item=key, url=r['url'], locator=r['locator'], role=r['note'])
        for r in notes
        if r['source'] not in ('Parent correction', 'Main article')
    )

    require(
        not resolved[key]['people'] and resolved[key]['repeat'] == 'D', 'Unresolved pairs counted as known'
    )
    data['context'][key] = dict(
        data['context'][key],
        verification='Reconcile Figure 1 and Table S1 with the paired sample list, including any exclusions by viral load. Check bulk counts separately.',
    )
    data['scope'][key] = dict(
        data['scope'][key],
        other_groups='Four vaccinated comparators appear separately in the text. Table S2 reports six vaccinated single-cell RNA contributors overall.',
        reason='The primary Figure 1C comparison uses placebo recipients. The broader molecular study includes both arms. Tables S1 and S2 distinguish the arms but leave the number of paired contributors unresolved.',
        lines='8,10,19,20,26',
    )


def agreement(cases):
    """Raw counts among original first and second readers. No pooling across repeated rounds."""
    total = sum(len(case['decision']['items']) for case in cases.values())
    m = Counter()
    for case in cases.values():
        a, b = (case['opinions'][reader] for reader in 'AB')
        diff = compare(a, b)
        m['reports'] += 1
        m['overall_same'] += overall(a) == overall(b)
        m['repeat_same'] += 'repeat' not in diff
        m['count_same'] += 'people' not in diff
        m['positive_count_same'] += bool(a['people']) and a['people'] == b['people']
        m['any_positive_count'] += bool(a['people'] or b['people'])
        m['domain_same'] += sum(k not in diff for k in DOMAINS)
        m['domain_total'] += len(DOMAINS)
        m['reports_differing'] += bool(diff)
        m['checklist_same'] += len(a['items']) - sum(k.startswith('Q') for k in diff)
    return dict(m, checklist_total=total)


def summary(data):
    def group(members):
        decisions = [data['current'][k]['decision'] for k in members]
        status = Counter(overall(r) for r in decisions)
        leads = [
            k
            for k, r in zip(members, decisions)
            if priority(r, data['sources'][k], data['context'][k]) in ('Verify first', 'Verify once')
        ]
        return dict(
            members=members,
            reports=len(members),
            risk={grade: status[grade] for grade in RISK},
            observed=sum(r['repeat'] in ('D', 'P') for r in decisions),
            counted=sum(bool(r['people']) for r in decisions),
            leads=leads,
        )

    strata = {name: group(data[name]) for name in ('infection', 'sequential', 'shortlist', 'primary')}
    reps = [k for k in data['targets'] if data['current'][k]['batch'] > 3]
    return dict(
        edition=EDITION,
        earlier=EARLIER.parent.name,
        **strata,
        other=group(list(EXTRA)),
        all_results=group(list(data['targets'])),
        result_groups={
            code: group([k for k, r in data['scope'].items() if r['exposure'] == code]) for code in EXPOSURE
        },
        historical_infection_only=group(
            [k for k in data['infection'] if data['scope'][k]['exposure'] == 'I']
        ),
        overrides=[
            k
            for k, row in data['scope'].items()
            if row['exposure'] not in {v['exposure'] for v in data['group_votes'][k].values()}
        ],
        total=len(data['targets']),
        reassessed=len(reps),
        revised_overall=sum(
            overall(data['current'][k]['decision']) != overall(data['first'][k]['decision']) for k in reps
        ),
        agreement={
            name: agreement({k: stage[k] for k in data['primary']})
            for name, stage in [('initial', data['first']), ('current', data['current'])]
        },
    )


def check_groups(data, extra, lock):
    """Check the extra, independently ordered readings about allocation in the selected analysis."""
    folder = BASE / 'groups'
    final = obj(folder / 'final.json')
    initial = obj(folder / 'initial.json')
    signed(folder / 'initial.json', final['initial'])
    signed(folder / 'votes.csv', initial['votes'])
    signed(folder / 'resolutions.csv', final['resolutions'])
    require(
        read_time(extra['plan']['created_utc'])
        <= read_time(initial['utc'])
        <= read_time(final['utc'])
        <= read_time(lock['utc']),
        'Group review out of order',
    )
    files = initial['submissions']
    require(
        set(files) == set('ABC')
        and len(set(files.values())) == 3
        and all(SHA.fullmatch(i) for i in files.values()),
        'Incomplete group ballots',
    )
    source = {**data['sources'], **extra['sources']}
    members = list(data['targets'])
    contexts = indexed(table(BASE / 'scope.csv'), 'item')
    result = indexed(table(folder / 'resolutions.csv'), 'item')
    require(members == list(result) == list(contexts), 'Missing reviewed groups')
    readings = defaultdict(dict)
    positions = defaultdict(list)

    def check(r):
        k = r['item']
        require(
            k in contexts and r['exposure'] in EXPOSURE and 35 <= len(r['reason']) <= 420,
            'Invalid exposure judgment',
        )
        refs(r['lines'], int(source[k]['lines']))

    for r in table(folder / 'votes.csv'):
        check(r)
        k, role = r['item'], r['role']
        require(
            role in READERS
            and role not in readings[k]
            and r['position'] == f'{len(positions[role]) + 1:02}'
            and r['packet_sha256'] == source[k]['packet_sha256'],
            'Incomplete or mismatched group reading',
        )
        readings[k][role] = r
        positions[role].append(k)
    require(
        len({tuple(v) for v in positions.values()}) == 3, 'Group readers did not receive distinct orders'
    )
    for k, r in result.items():
        check(r)
        require(
            set(readings[k]) == set(READERS)
            and contexts[k]['parent_design']
            and contexts[k]['target_group'],
            'Missing arm context',
        )
        if data['current'][k]['decision']['repeat'] == 'X':
            require(r['exposure'] == 'U', 'Outside target assigned to an active group')
        r.update(contexts[k])
    return result, dict(readings)


def availability(data, sources, collection):
    """Match the annotation audit to the controlled host inventory, including held datasets."""
    import host_collection
    import host_data

    checks = data['annotation_check']
    require(
        (checks['rows'], checks['genes']) == (collection['samples'], collection['union_genes'])
        and sorted(host_collection.FIELDS) == checks['observation_fields']
        and checks['verified_quantitative_links'] == 0,
        'Host file scope changed',
    )
    require(
        len(checks['files']) == 7
        and all(
            public_url(f['url']) and SHA.fullmatch(f['sha256']) and f['bytes'] > 0 for f in checks['files']
        ),
        'Missing companion file evidence',
    )
    files = indexed(checks['files'], 'label')
    require(
        files['Muller, additional file 2']['sha256'] == files['Muller, Figshare copy']['sha256'],
        'Different metadata workbooks',
    )
    selected = indexed([s for s in sources if s['source_group'] == 'Challenge'], 'accession')
    input_files = {(f['directory'], f['file']): f for f in rows(host_data.FROZEN / 'files.csv')}
    annotations = indexed(table(BASE / 'annotations.csv'), 'accession')
    geo = indexed(rows(DATA / 'review/geo_fields.csv'), 'accession')
    reports = indexed(table(BASE / 'viral-load.csv'), 'accession')
    require(
        set(reports) == set(selected)
        and set(annotations)
        == {a for a, r in selected.items() if r['technical_status'] != 'no sample key'},
        'Incomplete controlled annotation coverage',
    )
    output = []
    for a, r in reports.items():
        s = selected[a]
        require(
            public_url(r['source'])
            and public_url(r['support'])
            and r['locator']
            and r['annotation']
            and r['caution'],
            'Missing source for viral load',
        )
        row = annotations.get(a)
        if row:
            require(
                input_files[a, row['file']]['sha256'] == row['sha256'] and row['fields'],
                'Source sheet has changed',
            )
            if a in geo:
                require(geo[a]['characteristic_names'] == row['fields'], 'Source characteristics differ')
        if a == 'GSE61754':
            require(
                sum(checks['oxford'].values()) == int(geo[a]['samples'])
                and 'viral shedding' in row['fields'].split('|')
                and r['annotation'] == 'Binary shedding',
                'Incorrect classification of shedding',
            )
        output.append(
            dict(
                **r,
                study_ids=s['study_ids'],
                deposit_url=s['url'],
                inventory_pmid=s['report_pmid'],
                host_rows=s['retained'],
                technical_status=s['technical_status'],
                annotation_source=row['file'] if row else '',
                annotation_sha256=row['sha256'] if row else '',
                verified_numeric_visit_link='no',
            )
        )
    require(
        sum(r['host_rows'] for r in output) == collection['rows_by_group']['controlled infection group'],
        'Host row mismatch',
    )
    return output


def check_clarifications(data, extra, lock):
    """Apply two bounded form rechecks after packet review, retaining both earlier decisions."""
    folder = BASE / 'clarification'
    initial = obj(folder / 'initial.json')
    final = obj(folder / 'final.json')
    earlier = extra['root'] / 'set4/final.json'
    signed(earlier, initial['earlier'])
    signed(folder / 'initial.json', final['initial'])
    signed(folder / 'votes.csv', initial['votes'])
    signed(folder / 'resolutions.csv', final['resolutions'])
    require(
        read_time(obj(earlier)['utc'])
        <= read_time(initial['utc'])
        <= read_time(final['utc'])
        <= read_time(lock['utc']),
        'Clarification order incorrect',
    )
    require(
        set(initial['submissions']) == set('abc')
        and all(SHA.fullmatch(x) for x in initial['submissions'].values())
        and len(set(initial['submissions'].values())) == 3,
        'Missing independent item review',
    )
    keys = initial['questions']
    n = initial['added']
    evidence = data['all_evidence']
    require(
        keys == {'J036': 4, 'J048': 9}
        and n['item'] == 'J036'
        and n['source'] == 'J017'
        and n['line'] == len(evidence[n['item']]) + 1
        and digest(n['note'].encode()) == n['sha256'],
        'Invalid linked enrollment note',
    )
    refs(n['evidence'], len(evidence[n['source']]))
    evidence[n['item']].append(
        dict(
            item=n['item'],
            source='Linked report',
            line=str(n['line']),
            locator=n['locator'],
            sha256=n['sha256'],
        )
    )
    data['additional_note'] = n
    rows_in = table(folder / 'votes.csv')
    resolution = table(folder / 'resolutions.csv')
    require(
        all(q['role'] in READERS for q in rows_in) and all(q['role'] == 'resolution' for q in resolution),
        'Incorrect recheck roles',
    )
    checks = defaultdict(dict)
    for r in rows_in + resolution:
        k, role = r['item'], r['role']
        require(
            k in keys
            and r['question'] == str(keys[k])
            and r['answer'] in ANSWER
            and role not in checks[k]
            and 80 <= len(r['reason']) <= 650
            and SHA.fullmatch(r['packet_sha256']),
            'Invalid item clarification',
        )
        refs(r['lines'], len(evidence[k]))
        checks[k][role] = r
    require(set(checks) == set(keys), 'Incomplete item reviews')
    for k, entries in checks.items():
        require(
            set(entries) == set(READERS) | {'resolution'}
            and len({r['packet_sha256'] for r in entries.values()}) == 1,
            'Inconsistent item packets',
        )
        require(
            (entries['resolution']['packet_sha256'] == extra['sources'][k]['packet_sha256'])
            == (k != n['item']),
            'Unexpected item review evidence',
        )
        require(
            data['targets'][k]['tool'] == 'B' and data['current'][k]['batch'] == 4, 'Unrelated item recheck'
        )
        # Never mutate the full-round ballot, including before/after comparisons.
        case = data['current'][k]
        raw = case['decision']
        items = list(raw['items'])
        items[keys[k] - 1] = entries['resolution']['answer']
        data['current'][k] = dict(case, decision=dict(raw, items=''.join(items)))
    return dict(checks)
