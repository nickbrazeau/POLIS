#!/usr/bin/env python3
"""Publish what the AI agents decided on titles and summaries, and derive each outcome by one fixed rule."""

import argparse
from collections import Counter
from pathlib import Path

import ai_focus as focus
import ai_screen as first
from catalog import DATA, catalog, require
from screening import REASONS, as_csv, record_key

FIELDS = (
    'database',
    'identifier',
    'text',
    'decision_1',
    'reason_1',
    'decision_2',
    'reason_2',
    'exposure_3',
    'record_3',
    'exposure_4',
    'record_4',
    'result',
    'reason',
    'group',
)
# What a record that advances is about. Trials with conventional outcomes only wait for a later round.
GROUPS = {
    'infection_profile': 'Controlled infection, possible host profile',
    'infection_other': 'Controlled infection, conventional outcomes',
    'vaccine_profile': 'Assigned vaccine, possible repeated host profile',
    'unclear': 'Exposure unclear or disputed',
    'no_text': 'No title or summary could be retrieved',
    'vaccine_other': 'Assigned vaccine, conventional outcomes',
}
LATER = 'vaccine_other'
NAMES = {'challenge_profile': 'infection_profile', 'challenge_other': 'infection_other', 'unsettled': 'unclear'}


def rule(row):
    """Exclude only when both agents of one reading rule the record out. Everything else advances."""
    if row['text'] == 'none':
        return 'advance', ''
    exposures = {row['exposure_3'], row['exposure_4']}
    if not any(exposures):
        # Two exclusions without a safeguard were never read again.
        require(row['decision_1'] == row['decision_2'] == 'exclude', 'A record without a second reading')
        return 'exclude', min(row['reason_1'], row['reason_2'], key=REASONS.index)
    if exposures == {'none'}:
        return 'exclude', 'wrong_exposure'
    if row['record_3'] == row['record_4'] == 'review':
        return 'exclude', 'no_primary_evidence'
    return 'advance', ''


def rows(ledger, second):
    """Join both saved readings. Notes stay private because they can echo an abstract."""
    for r in ledger:
        key = record_key(r)
        pair = second.get(key, {})
        row = dict(
            database=key[0],
            identifier=key[1],
            text=r['text'],
            decision_1=r['a_decision'],
            reason_1=r['a_reason'],
            decision_2=r['b_decision'],
            reason_2=r['b_reason'],
            **{f'{public}_{n}': pair.get(c, {}).get(field, '')
               for c, n in (('c', 3), ('d', 4))
               for public, field in (('exposure', 'pathway'), ('record', 'record'))},
        )
        result, reason = rule(row)
        group = ''
        if result == 'advance':
            group = 'no_text' if not pair else focus.group(key[0], list(pair.values()))
            group = NAMES.get(group, group)
            if group == 'later':
                group = LATER if {p['pathway'] for p in pair.values()} == {'vaccine'} else 'unclear'
        yield dict(row, result=result, reason=reason, group=group)


def outcomes(d):
    return {record_key(r): (r['result'], r['reason'] or '', '', '') for r in d.get('title_screen') or []}


def validate(d, queue):
    """Every queued record has one row, and the rule gives the published result."""
    table = d.get('title_screen') or []
    if not table:
        return
    keys = [record_key(r) for r in table]
    require(len(keys) == len(set(keys)) and set(keys) == set(queue), 'Title screen differs from the queue')
    for r in table:
        blank = {k: v or '' for k, v in r.items()}
        require(rule(blank) == (blank['result'], blank['reason']), f'Title screen breaks its rule for {record_key(r)}')
        require((blank['group'] in GROUPS) == (blank['result'] == 'advance'), f'Unknown group for {record_key(r)}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ledger', type=Path, help='Private answers of the first reading')
    parser.add_argument('second', type=Path, help='Private folder of the second reading')
    args = parser.parse_args()
    keys = first.load(args.second / 'keys.json')
    second = {}
    for code in focus.READERS:
        for path in sorted((args.second / f'reader-{code}').glob('answer-*.json')):
            for r in first.load(path)['records']:
                second.setdefault(tuple(keys[r['key']]), {})[code] = focus.answer(r)
    table = sorted(rows(first.read_ledger(args.ledger), second), key=record_key)
    (DATA / 'review/title_screen.csv').write_text(as_csv(FIELDS, table), encoding='utf-8')
    print(len(table), dict(Counter(r['result'] for r in table)), dict(Counter(r['group'] for r in table if r['group'])))


if __name__ == '__main__':
    main()
