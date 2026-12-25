#!/usr/bin/env python3
"""Prepare and compare a separate practice round. Never exports formal votes."""

import argparse
from collections import Counter
import csv
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import random

from catalog import catalog, require
from materials import private, read_cache
from screening import CONTEXT, as_csv, candidates, outcome, record_key, validate_vote

SEED = 'POLIS-2026-12-22.2-calibration-v1'
COLUMNS = (
    'practice_only',
    'round_id',
    'database',
    'identifier',
    'source_url',
    'reviewer',
    'decision',
    'reason',
    'duplicate_database',
    'duplicate_identifier',
    'locator',
    'decided_on',
    *CONTEXT,
)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def select(d, seed=SEED):
    """One probability sample, then four disjoint purposive groups from the remainder."""
    frame = candidates(d)

    def ranked(keys, name):
        return sorted(keys, key=lambda x: digest([seed, name, *x]))

    pilot = {key: 'random' for key in ranked(frame, 'random')[:50]}
    used = set(pilot)
    ambiguous = {
        s['polis_id'] for s in d['studies'] if s['disposition'] in ('Watch', 'Combined', 'Candidate')
    }
    evidence = {
        ('PubMed', ref[4:])
        for s in d['studies']
        for ref in s['source_ids']
        if ref.startswith('PMID') and s['polis_id'] in ambiguous
    }
    mapped = {
        ('PubMed', ref[4:])
        for s in d['studies']
        if s['disposition'] == 'Documented'
        for ref in s['source_ids']
        if ref.startswith('PMID')
    }
    registry = {key for key in frame if key[0] in ('ClinicalTrials.gov', 'EudraCT', 'CTIS', 'ISRCTN')}
    archive = {
        (r['database'], r['identifier'])
        for r in d['repository_screen']
        if r['decision'] in ('Alias', 'Catalogued', 'Unresolved')
    }
    for name, pool, count in [
        ('scope', evidence, 15),
        ('documented', mapped, 15),
        ('registry', registry, 10),
        ('archive', archive, 10),
    ]:
        selected = ranked((pool & frame.keys()) - used, name)[:count]
        require(len(selected) == count, f'Insufficient calibration candidates for {name}')
        pilot.update({key: 'enriched' for key in selected})
        used.update(selected)
    require(len(pilot) == 100, 'Calibration frame must contain 100 different records')
    return {key: pilot[key] for key in ranked(pilot, 'blinded-order')}


def prepare(d, cache, seed=SEED):
    sample = select(d, seed)
    token = digest([d['snapshot']['version'], seed, [(k, cache[k]) for k in sample]])
    return [{**cache[key], 'practice_only': 'YES', 'round_id': token} for key in sample]


def read_votes(path, template, records, as_of):
    expected = {record_key(r): r for r in template}
    votes = {}
    with private(path).open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        require(tuple(reader.fieldnames or ()) == COLUMNS, 'Practice header required')
        for r in reader:
            require(None not in r and None not in r.values(), 'Invalid practice worksheet row')
            key = record_key(r)
            require(key in expected and key not in votes, 'Unknown or repeated practice record')
            require(
                all(r[field] == value for field, value in expected[key].items()),
                'Practice material or round changed',
            )
            row = {
                field: v
                for field, v in r.items()
                if field not in (*CONTEXT, 'practice_only', 'round_id')
            }
            row.update(stage='screen', role='reviewer')
            validate_vote(row, records, as_of)
            votes[key] = row
    require(votes.keys() == expected.keys(), 'Practice round is incomplete')
    names = {r['reviewer'] for r in votes.values()}
    require(len(names) == 1, 'A practice sheet needs exactly one reviewer code')
    return names.pop(), votes


def rates(pairs):
    table = Counter(pairs)
    pp, pn, np, nn = (table[cell] for cell in ((1, 1), (1, 0), (0, 1), (0, 0)))
    n = len(pairs)
    require(n > 0 and n == pp + pn + np + nn, 'Expected binary paired decisions')
    agreement = (pp + nn) / n
    expected = ((pp + pn) * (pp + np) + (np + nn) * (pn + nn)) / n**2
    return {
        'agreement': agreement,
        'positive_agreement': 2 * pp / (2 * pp + pn + np) if pp + pn + np else None,
        'negative_agreement': 2 * nn / (2 * nn + pn + np) if nn + pn + np else None,
        'kappa': (agreement - expected) / (1 - expected) if expected < 1 else None,
    }


def summarize(pairs, seed=SEED, repetitions=2000):
    """Paired, record-level percentile bootstrap conditional on this stratum."""
    require(repetitions > 0, 'Missing bootstrap samples')
    rng = random.Random(seed)
    estimates = rates(pairs)
    draws = [rates(rng.choices(pairs, k=len(pairs))) for _ in range(repetitions)]
    results = {}
    for field, value in estimates.items():
        values = sorted(v[field] for v in draws if v[field] is not None)
        # Suppress the interval if too many resamples are undefined.
        interval = (
            [values[int(p * (len(values) - 1))] for p in (0.025, 0.975)]
            if len(values) >= 0.95 * repetitions
            else None
        )
        results[field] = dict(
            estimate=value, bootstrap_95=interval, undefined_draws=repetitions - len(values)
        )
    table = Counter(pairs)
    return dict(
        n=len(pairs),
        advance_advance=table[1, 1],
        advance_exclude=table[1, 0],
        exclude_advance=table[0, 1],
        exclude_exclude=table[0, 0],
        metrics=results,
    )


def compare(d, cache, a, b, seed=SEED):
    template = prepare(d, cache, seed)
    sample, records = select(d, seed), candidates(d)
    first, x = read_votes(a, template, records, date.today())
    second, y = read_votes(b, template, records, date.today())
    require(first != second, 'Two independent reviewer codes required')
    result = {'practice_only': True, 'reviewers': [first, second], 'round_id': template[0]['round_id']}
    for group in ('random', 'enriched'):
        rows = [(x[k], y[k]) for k in sample if sample[k] == group]
        values = [(int(a['decision'] == 'advance'), int(b['decision'] == 'advance')) for a, b in rows]
        result[group] = summarize(values, seed + group)
        result[group]['discrepancies'] = [
            dict(
                database=a['database'], identifier=a['identifier'], first=outcome(a), second=outcome(b)
            )
            for a, b in rows
            if outcome(a) != outcome(b)
        ]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'compare'))
    parser.add_argument('cache', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('sheets', nargs='*', type=Path)
    parser.add_argument('--seed', default=SEED)
    args = parser.parse_args()
    try:
        require(
            len(args.sheets) == (0 if args.action == 'prepare' else 2),
            'Use two sheets only for comparison',
        )
        d = catalog()
        require(not d.get('focus_reading') or args.action != 'prepare',
                'The historical practice set exceeds this round’s budget. Use screening.py export.')
        cache = read_cache(args.cache, d)
        if args.action == 'prepare':
            result = as_csv(COLUMNS, prepare(d, cache, args.seed))
        else:
            result = (
                json.dumps(compare(d, cache, *args.sheets, args.seed), indent=2, ensure_ascii=False)
                + '\n'
            )
        path = private(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf-8', newline='') as f:
            f.write(result)
        print('Practice material written locally. No formal decisions changed.')
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
