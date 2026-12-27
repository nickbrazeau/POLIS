"""Reproduce the masked decisions before performing any retrieval match.

There is no source text in this archive. Numbered locators, input fingerprints,
independent readings and resolutions can be verified offline. Clinical judgments
still require reading the reports. An empty field does not imply a negative.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
import json
import re

import benchmark
from catalog import DATA, ROOT, public_url, require, indexed
from controlled_capture import digest, locked_input, rows
from controlled_queue import ordering
from reference_review import read_time

BASE = DATA / 'review/history/2026-12-27.2/controlled'
PLAN = 'd639a9fa03be31d9f9bb8273624f91eea06bf76dfc1cf53eafd603f4f96ce803'
NOMINATIONS = '79d61f9b798f0d7cfa075b593a682e0e6a8d0cd3ad82421c5db9393a738b1ca1'
PANEL = '4800b904de27763899be9492d99462d11f628013f9d1092b1388f2ab00461f81'
EXTENSION = 'df79932a7281233f505b2597696be431ff05638d66d8c9e8ae7d3f5e98461b42'
ROUTING = tuple(f'routing{i:02d}' for i in range(1, 10))
BATCHES = ('clinical', 'review12', 'review34', 'review56', 'review78', 'review9')
FULL = ('panel', 'reconcile', 'checks', *BATCHES)
FIELDS = ('general', 'repeat', 'contribution', 'flow', 'participants')
READER = {'first': 'R1', 'second': 'R2', 'preliminary': 'R3', 'resolution': 'R3'}
VALID = {'general': 'IBVPNXOLARU', 'repeat': 'DPGMTUX', 'contribution': 'FSUX', 'flow': 'CPUX'}
KINDS = {'article', 'abstract', 'archive article', 'archive abstract'}
SHA = re.compile('[0-9a-f]{64}')


def hash_file(path):
    return digest(path.read_bytes())


def obj(path):
    return json.loads(path.read_text(encoding='utf-8'))


def signed(path, expected):
    require(path.is_file() and hash_file(path) == expected, 'Different frozen input ' + path.name)


def check_plan(folder=BASE):
    signed(folder / 'plan.json', PLAN)
    signed(folder / 'nominations.json', NOMINATIONS)
    signed(folder / 'panel/freeze.json', PANEL)
    plan = obj(folder / 'plan.json')
    nominations = obj(folder / 'nominations.json')
    for name, dg in plan['inputs'].items():
        p = locked_input(name)
        if name == 'scripts/benchmark.py':
            # Only the future exposure guard may change after the lock.
            # Reconstruct the exact original imports and historical family reservation.
            original = (
                p.read_bytes()
                .replace(
                    b'from controlled_register import next_development, reserved_families',
                    b'from citation_review import next_development',
                )
                .replace(
                    b'reserved.update(reserved_families(required))',
                    b"reserved.update(r['family_id'] for r in required)",
                )
                .replace(
                    b'from controlled_register import next_development',
                    b'from citation_review import next_development',
                )
            )
            require(digest(original) == dg, 'Benchmark implementation changed since plan')
        else:
            signed(p, dg)
    for name, dg in nominations['inputs'].items():
        signed(folder / name, dg)
    signed(ROOT / 'docs/controlled-reading.md', nominations['instructions'])
    cutoff = date.fromisoformat(plan['cutoff'])
    assert_time = read_time(plan['locked_utc'])
    require(
        cutoff < assert_time.date() and assert_time <= read_time(nominations['utc']),
        'Invalid nomination timing',
    )
    papers = indexed(rows(folder / 'reports.csv'), 'report')
    seen = set()
    for r in papers.values():
        tokens = benchmark.identifiers(r)
        require(
            tokens and not seen & tokens and r['pmid'] and date.fromisoformat(r['published']) <= cutoff,
            'Duplicate or late nomination',
        )
        for source in ('pubmed', 'medline'):
            require(
                SHA.fullmatch(r[source + '_sha256'])
                and assert_time <= read_time(r[source + '_utc']) <= read_time(nominations['utc']),
                'Invalid publication verification',
            )
        seen.update(tokens)
    frames = indexed(rows(folder / 'selectors.csv'), 'frame')
    require(list(frames) == plan['selector_frames'], 'Changed selector frames')
    counts = defaultdict(set)
    for row in rows(folder / 'nominations.csv'):
        k, t = row['frame'], row['report']
        require(
            k in frames
            and t in papers
            and t not in counts[k]
            and int(row['position']) == len(counts[k]) + 1
            and benchmark.identifiers(row) == benchmark.identifiers(papers[t])
            and public_url(row['source_url'])
            and SHA.fullmatch(row['reason_sha256']),
            'Invalid nomination link',
        )
        counts[k].add(t)
    require(
        set().union(*counts.values()) == set(papers)
        and all(
            0 < len(counts[k]) == int(r['records']) <= plan['max_per_frame'] for k, r in frames.items()
        ),
        'Incomplete source frames',
    )
    return papers


def pointers(text, lines, *, optional=False):
    if optional and not text:
        return set()
    require(re.fullmatch(r'[1-9]\d*(\|[1-9]\d*)*', text), 'Missing or malformed support')
    nums = text.split('|')
    require(sorted(set(nums), key=int) == nums and set(nums) <= lines.keys(), 'Invalid support lines')
    return {lines[n]['kind'] for n in nums}


def validate_vote(vote, lines, simple=False):
    if simple:
        require(vote['triage'] in ('K', 'U', 'X'), 'Invalid preliminary code')
        pointers(vote['lines'], lines)
        return
    for k, choices in VALID.items():
        require(len(vote[k]) == 1 and vote[k] in choices, 'Invalid ' + k + ' code')
    kinds = {k: pointers(vote[k + '_lines'], lines, optional=k == 'flow') for k in VALID}
    if vote['general'] in 'IBV':
        require(vote['contribution'] in 'FS' and kinds['general'] & KINDS, 'Unsubstantiated eligibility')
    explicit = vote['repeat'] in 'DP'
    if explicit:
        require(vote['general'] in 'IB' and kinds['repeat'] & KINDS, 'Unsubstantiated repetition')
    require((vote['repeat'] == 'X') == (vote['flow'] == 'X'), 'Incorrect infection-period scope')
    if vote['flow'] in 'CP':
        require(
            explicit and re.fullmatch('[1-9][0-9]{0,6}', vote['participants']) and kinds['flow'] & KINDS,
            'Unsubstantiated repeat count',
        )
    else:
        require(not vote['participants'] and not kinds['flow'], 'Unexpected count')


def outcome(v):
    return tuple(v[k] for k in (('triage',) if 'triage' in v else FIELDS))


def check_evidence(files, locators):
    evidence = defaultdict(dict)
    for r in locators:
        k, n = r['item'], r['line']
        require(
            k in files
            and r['block'] == files[k]['block']
            and str(len(evidence[k]) + 1) == n
            and SHA.fullmatch(r['sha256'])
            and r['locator'],
            'Missing or duplicate evidence pointer',
        )
        evidence[k][n] = r
    require(evidence.keys() == files.keys(), 'Evidence coverage mismatch')
    for k, f in files.items():
        what = Counter(row['kind'] for row in evidence[k].values())
        require(
            SHA.fullmatch(f['sha256'])
            and int(f['lines']) == len(evidence[k])
            and int(f['abstract_lines']) == what['abstract'] + what['archive abstract']
            and int(f['article_lines']) == what['article']
            and int(f['archived_article_lines']) == what['archive article'],
            'Wrong evidence totals',
        )
        if what['article']:
            require(
                SHA.fullmatch(f['article_sha256'])
                and public_url(f['article_url'])
                and f['article_status'] in ('article', 'publisher article'),
                'Unverified article identity',
            )
        if what['archive article'] or what['archive abstract']:
            require(f['archived'] and SHA.fullmatch(f['archived_sha256']), 'Missing prior material')
    return evidence


def check_block(block, folder=BASE):
    place = folder / block
    assign = obj(place / 'assignment.json')
    lock = obj(place / 'freeze.json')
    short = block in ROUTING
    signed(place / 'assignment.json', lock['assignment'])
    signed(place / 'votes.csv', lock['votes'])
    signed(place / 'files.csv', assign['files'])
    signed(place / 'lines.csv', assign['lines'])
    signed(ROOT / 'docs/controlled-reading.md', assign['instructions'])
    signed(ROOT / 'scripts/controlled_material.py', assign['source'])
    if block == 'panel':
        signed(place / 'freeze.json', PANEL)
    for name in ('clarifications', 'disagreements', 'priorities'):
        path = place / (name + '.csv')
        if path.exists() or isinstance(lock.get(name), str):
            signed(path, lock[name])
    start, stop = read_time(assign['utc']), read_time(lock['utc'])
    require(
        read_time(obj(folder / 'nominations.json')['utc']) <= start <= stop
        and assign['base'] == NOMINATIONS
        and assign['block'] == block
        and lock['escalate'] is short,
        'Invalid review freeze',
    )
    files = indexed(rows(place / 'files.csv'), 'item')
    require(
        len(files) == lock['items'] and all(r['block'] == block for r in files.values()),
        'Invalid assignment',
    )
    evidence = check_evidence(files, rows(place / 'lines.csv'))
    items = defaultdict(dict)
    orders = defaultdict(list)
    for v in rows(place / 'votes.csv'):
        k, role = v['item'], v['role']
        require(
            k in files
            and role not in items[k]
            and role in READER
            and READER[role] == v['reader']
            and v['sha256'] == files[k]['sha256']
            and int(v['position']) == len(orders[role]) + 1
            and start <= read_time(v['submitted']) <= stop,
            'Invalid ballot position or identity',
        )
        validate_vote(v, evidence[k], short)
        orders[role].append(k)
        items[k][role] = v
    require(items.keys() == files.keys(), 'Incomplete readings')
    for role, order in orders.items():
        seat = READER[role]
        require(order == sorted(order, key=lambda k: ordering(block, seat, k)), 'Changed masked order')
        if seat in ('R1', 'R2'):
            require(
                digest(''.join(k + '\n' for k in order).encode()) == assign['order'][seat],
                'Order does not match assignment',
            )
    extra = set()
    if block == 'reconcile':
        for note in rows(place / 'clarifications.csv'):
            r = orders['first' if note['reader'] == 'R1' else 'second']
            require(r[int(note['position']) - 1] == note['item'], 'Clarification has wrong key')
            pointers(note['repeat_lines'], evidence[note['item']])
            extra.add(note['item'])
    result = {}
    differing = 0
    for k, f in files.items():
        v = items[k]
        require({'first', 'second'} <= v.keys(), 'Missing independent reading')
        a, b = v['first'], v['second']
        mismatch = outcome(a) != outcome(b)
        differing += int(mismatch)
        third = not short and (mismatch or k in extra)
        require(
            set(v) == (set(READER) if third else {'first', 'second'}), 'Unsettled or spurious adjudication'
        )
        if third:
            require(
                max(read_time(r['submitted']) for r in (a, b))
                <= read_time(v['preliminary']['submitted'])
                <= read_time(v['resolution']['submitted']),
                'Third reader timing',
            )
        result[k] = {
            'file': f,
            'lines': evidence[k],
            'votes': v,
            'different': mismatch,
            'final': None if short else v.get('resolution', a),
        }
    require(
        len(orders['resolution']) == lock['third']
        and (block == 'reconcile' or differing == lock['disagreements']),
        'Invalid adjudication accounting',
    )
    return result


ASSESSMENT = '4a64ea52b4ca9b2221c804e7012f13dd886e894c601f2c5e8dd872ffc0d4a5e5'


def check_assessment(folder=BASE):
    """The later publication check and scores are downstream of this immutable boundary."""
    signed(folder / 'assessment.json', ASSESSMENT)
    plan = obj(folder / 'assessment.json')
    require(plan['plan'] == PLAN and plan['cutoff'] == '2026-12-26', 'Wrong controlled assessment')
    for name, sha in plan['files'].items():
        signed(folder / name, sha)
    for name, sha in plan['inputs'].items():
        signed(locked_input(name), sha)
    for block in (*FULL, *ROUTING, 'proof', 'extra'):
        require(
            read_time(obj(folder / block / 'freeze.json')['utc']) <= read_time(plan['utc']),
            'Assessment preceded a reading',
        )
    return plan
