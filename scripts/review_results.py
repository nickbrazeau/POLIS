#!/usr/bin/env python3
"""Recompute agreements, adjudications and released facts from the public structured reading ledger."""

from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timezone
from pathlib import Path
import re

import agent_review as a
from catalog import DATA, plain_cell, require
import screening as screen
from title_screen import LATER


# This is a historical reading of one title frame. It survives later reopenings of the active decisions.
EDITION = '2026-12-26.6'
FOLDER = DATA / 'review/history' / EDITION / 'assessments'
KEY = ('database', 'identifier')
FACTS = (*a.FACTS, 'wild_type', *a.NAMED)
GAPS = ('retained', 'interrupted', 'safeguard', 'no answer', 'recheck', 'second round')
FILE = (
    *KEY,
    'round',
    'level',
    'article_id',
    'linked_material',
    'passages',
    'characters',
    'sha256',
    'retrieved_utc',
    'seat_1',
    'seat_2',
    'settle',
    'other_id_differences',
    'caution',
)
ENTRY = (*screen.FIELDS, 'task', *FACTS)
RESULT = (
    *KEY,
    'url',
    'round',
    'level',
    'article_id',
    'linked_material',
    'seat_1',
    'seat_2',
    'decision_1',
    'decision_2',
    'agreement',
    'settle',
    'adjudication',
    'outcome',
    'reason',
    'duplicate_database',
    'duplicate_identifier',
    'active',
    'extraction',
    *FACTS,
    'sources',
)
LEVELS = (
    'article text',
    'article excerpts',
    'abstract',
    'registry record',
    'repository record',
    'web page',
    'title and summary',
    'title only',
    'no text',
)
REG = re.compile(
    r'(?:NCT[0-9]{8}|ISRCTN[0-9]{8}|ACTRN[0-9]{14}|CTR[0-9]{8}|[12][0-9]{3}-[0-9]{6}-[0-9]{2}(?:-[0-9]{2})?)'
)
# Publish series/study-level identifiers only. Do not export sequences, samples, free text or personal codes.
ACC = re.compile(
    r'(?:(?:GSE|PRJN[AE]|PRJDB|SRP|ERP|DRP|SDY|EGAD|EGAS|PXD|MSV|E-MTAB-|E-GEOD-)[0-9]+|'
    r'10\.(?:5281/zenodo\.|6084/m9\.figshare\.(?:c\.)?)[0-9]+(?:_d[0-9]+)?(?:\.v[0-9]+)?|'
    r'10\.5061/dryad\.[a-z0-9]+)'
)
PATTERNS = {'registrations': REG, 'accessions': ACC}
POINTER = re.compile(
    r'(?:(?:Header|Title|(?:Abstract|Methods|Results|Discussion|Conclusions|Data|Table|Figure|Summary|Record|Text|Registry|Repository|Article) \(P[1-9][0-9]*\))(?:; |$))+|Whole file, (?:no text|title only)'
)


def read(path: Path, fields):
    with path.open(encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        require(tuple(reader.fieldnames or ()) == fields, f'{path.name} incorrect header')
        rows = list(reader)
    for n, r in enumerate(rows, 2):
        where = f'{path.name} row {n}'
        require(None not in r and None not in r.values(), f'{where} ragged row')
        for key, value in r.items():
            require(value == value.strip() and not re.search(r'[\x00-\x1f]', value), f'{where} invalid cell')
            plain_cell(value, key, where)
    return rows


def split(value):
    return value.split('|') if value else []


def subset(row, fields):
    return {k: row[k] for k in fields}


def empty_facts():
    return dict.fromkeys(FACTS, '')


def check_facts(row):
    """Only category codes, positive reported counts and bounded identifier lists are public."""
    if row['decision'] != 'include':
        require(not any(row[k] for k in FACTS), 'Unexpected extraction on a non-inclusion')
        return
    for k in FACTS:
        v = row[k]
        if k in a.NUMBERS:
            require(not v or re.fullmatch('[1-9][0-9]{0,8}', v), f'Invalid reported {k}')
        elif k in a.NAMED:
            parts = split(v)
            require(parts == sorted(set(parts)), f'Unsorted or repeated {k}')
            if k in PATTERNS:
                require(all(PATTERNS[k].fullmatch(t) for t in parts), f'Invalid {k} identifier')
            else:
                require(
                    set(parts) <= set(a.MEASURES if k == 'measures' else a.SPECIMENS), f'Invalid {k} code'
                )
        else:
            require(v in a.CHOICES[k], f'Invalid extraction value for {k}')
    path = row['pathway']
    require(
        path in (*a.INFECTION, 'vaccine') and row['measures'] and row['visits'] != '1', 'Invalid inclusion'
    )
    require(
        (path in a.INFECTION) == bool(row['virus'])
        and (path in a.INFECTION) == bool(row['wild_type'])
        and (path != 'infection') == bool(row['vaccine']),
        'Exposure and extraction disagree',
    )
    if path == 'infection':
        require(
            row['virus'] not in ('B', 'other_A') and row['wild_type'] != 'weakened', 'Out-of-scope infection'
        )
    if row['measured'] and row['exposed']:
        require(int(row['measured']) <= int(row['exposed']), 'More measured than exposed')
    require(
        bool(set(split(row['measures'])) & set(a.PROFILES)) == bool(row['profile_repeated']),
        'Profile codes disagree',
    )


def expected_points(first, second, extra):
    if screen.outcome(first) != screen.outcome(second):
        require(not extra, 'Only an eligibility disagreement is settled here')
        return ['decision']
    if first['decision'] != 'include':
        require(not extra, 'Unexpected comparison on a non-inclusion')
        return []
    require(set(extra) <= set(PATTERNS) and len(extra) == len(set(extra)), 'Invalid withheld identifier flag')
    require(all(first[k] == second[k] for k in extra), 'Already visible identifier discrepancy')
    return [k for k in FACTS if first[k] != second[k] or k in extra]


def check_file(item, record, as_of):
    key = screen.record_key(item)
    expected = '2' if record['group'] == LATER else '1'
    require(
        item['round'] == expected and item['level'] in LEVELS and item['linked_material'] in ('yes', 'no'),
        f'Incorrect review frame at {key}',
    )
    if item['level'] in ('article text', 'article excerpts'):
        require(re.fullmatch('PMC[1-9][0-9]*', item['article_id']), f'Invalid article identifier at {key}')
    else:
        require(not item['article_id'], f'Article without text at {key}')
    require(
        re.fullmatch('[a-f0-9]{64}', item['sha256'])
        and item['characters'].isdigit()
        and int(item['characters']) > 0
        and item['passages'].isdigit(),
        f'Invalid evidence metadata at {key}',
    )
    stamp = datetime.fromisoformat(item['retrieved_utc'])
    require(stamp.tzinfo == timezone.utc and stamp.date() <= as_of, f'Invalid UTC evidence date at {key}')
    require(item['caution'] in ('yes', 'no'), f'Unknown review flag at {key}')
    for seat in ('seat_1', 'seat_2'):
        require(
            item[seat] in GAPS and (item[seat] == 'second round') == (expected == '2'),
            f'Incorrect seat history at {key}',
        )
    return stamp.date()


def reconcile_one(item, votes, record, agents, as_of):
    """An extraction opinion cannot overturn two equal eligibility votes."""
    key = screen.record_key(item)
    retrieved = check_file(item, record, as_of)
    require(
        len(votes) in (2, 3) and len({r['reviewer'] for r in votes}) == len(votes), f'Bad vote count at {key}'
    )
    left, right = votes[:2]
    codes = [a.READERS[i][int(item[f'seat_{i + 1}'] != 'retained')] for i in range(2)]
    require([left['reviewer'], right['reviewer']] == codes, f'Inconsistent reviewer history at {key}')
    points = expected_points(left, right, split(item['other_id_differences']))
    require(
        points == split(item['settle']) and bool(points) == (len(votes) == 3),
        f'Adjudication does not match the two answers at {key}',
    )
    eligibility = points == ['decision']
    task = 'eligibility' if eligibility else 'extraction' if points else ''
    for i, r in enumerate(votes):
        require(
            screen.record_key(r) == key
            and r['stage'] == 'full'
            and r['source_url'] == record['url']
            and r['role'] == ('reviewer' if i < 2 else 'adjudicator')
            and r['task'] == ('reading' if i < 2 else task)
            and (i < 2 or r['reviewer'] == a.THIRD),
            f'Incorrect role or source at {key}',
        )
        profile = agents.get(r['reviewer'])
        require(
            profile
            and profile['role'] == r['role']
            and profile['stage'] == 'full'
            and profile['first_used']
            and retrieved <= date.fromisoformat(r['decided_on']) <= as_of
            and profile['first_used'] <= r['decided_on'],
            f'Invalid reviewer or chronology at {key}',
        )
        require(
            POINTER.fullmatch(r['locator'])
            and all(int(n) <= int(item['passages']) for n in re.findall(r'\(P([0-9]+)\)', r['locator'])),
            f'Invalid passage reference at {key}',
        )
        check_facts(r)
    if points:
        require(
            votes[2]['decided_on'] >= max(r['decided_on'] for r in votes[:2]),
            f'Adjudication precedes a reader at {key}',
        )
    ballots = [subset(r, screen.FIELDS) for r in (votes if eligibility else votes[:2])]
    outcome, reason, db, identifier = screen.consensus(ballots, key)
    caution = item['caution'] == 'yes'
    require(not caution or bool(points), f'Flag without third reading at {key}')
    extract = ''
    facts = empty_facts()
    if outcome == 'include':
        if caution or votes[-1]['decision'] != 'include':
            extract = 'withheld'
        else:
            # Preserve all agreed values. A decision disagreement requires an independently complete extraction.
            facts = subset(votes[-1] if eligibility else left, FACTS)
            if task == 'extraction':
                facts.update(subset(votes[-1], points))
            try:
                check_facts({'decision': 'include', **facts})
            except ValueError:
                # A composite of internally consistent answers can be inconsistent. Do not invent a repair.
                facts = empty_facts()
                extract = 'inconsistent'
            else:
                extract = 'adjudicated' if points else 'agreed'
    result = {
        **subset(item, (*KEY, 'round', 'level', 'article_id', 'linked_material', 'settle')),
        'url': record['url'],
        'seat_1': codes[0],
        'seat_2': codes[1],
        'decision_1': left['decision'],
        'decision_2': right['decision'],
        'agreement': 'different decision'
        if left['decision'] != right['decision']
        else 'different reason or copy'
        if eligibility
        else 'same outcome',
        'adjudication': task,
        'outcome': outcome,
        'reason': reason,
        'duplicate_database': db,
        'duplicate_identifier': identifier,
        'active': 'yes',
        'extraction': extract,
        **facts,
        'sources': ' | '.join(r['reviewer'] + ' ' + r['locator'] for r in votes),
    }
    return ballots, result


def reconcile(d, files, entries, *, partial=False):
    """Replay the archived two-seat review. The active ledger may later replace individual decisions."""
    frame = {screen.record_key(r): r for r in screen.reconcile(d, [])[0] if r['stage'] == 'full'}
    assigned = [screen.record_key(r) for r in files]
    require(
        len(set(assigned)) == len(assigned)
        and set(assigned) <= frame.keys()
        and (partial or set(assigned) == frame.keys()),
        'Expected one evidence record per advanced title',
    )
    grouped = defaultdict(list)
    agents = {r['code']: r for r in d['reviewers']}
    for v in entries:
        grouped[screen.record_key(v)].append(v)
    require(
        set(assigned) == grouped.keys(), 'Readings and evidence records do not cover the same identifiers'
    )
    as_of = date.fromisoformat(d['snapshot']['reviewed_utc'])
    ballots, rows = [], []
    records = screen.candidates(d)
    for item in sorted(files, key=screen.record_key):
        key = screen.record_key(item)
        for entry in grouped[key]:
            screen.validate_vote(subset(entry, screen.FIELDS), records, as_of, agents)
        decisions, result = reconcile_one(item, grouped[key], frame[key], agents, as_of)
        ballots.extend(decisions)
        rows.append(result)
    screen.reconcile(d, ballots)
    return ballots, rows


def current_rows(rows, original, active):
    """Keep historical outcomes auditable. Withdraw facts when a vote is removed or superseded."""

    def grouped(votes):
        out = defaultdict(Counter)
        for r in votes:
            out[screen.record_key(r)][tuple(r[k] for k in screen.FIELDS)] += 1
        return out

    old, live = grouped(original), grouped(active)
    results = []
    for row in rows:
        key = screen.record_key(row)
        if live[key] != old[key]:
            row = {**row, 'active': 'no', 'extraction': 'superseded', **empty_facts()}
        results.append(row)
    return results


def published(d, folder=FOLDER):
    files = read(folder / 'files.csv', FILE)
    votes = read(folder / 'readings.csv', ENTRY)
    original, rows = reconcile(d, files, votes)
    # Reopening is allowed, but changing a historical AI vote in place is not.
    allowed = {tuple(v[k] for k in screen.FIELDS) for v in original}
    for v in d['decisions']:
        if not screen.human_code(v['reviewer']):
            require(tuple(v[k] for k in screen.FIELDS) in allowed, 'Unrecognized or altered agent vote')
    # Preserve original field status for the frozen eligibility diagnostic before redacting reopened rows.
    rows = [{**r, 'archived_extraction': r['extraction']} for r in rows]
    return current_rows(rows, original, d['decisions']), files
