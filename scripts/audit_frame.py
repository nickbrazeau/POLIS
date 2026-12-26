"""Reconstruct the December 22 audit inputs without depending on the live catalog."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from catalog import DATA, ROOT, require

COMMIT = '406bf3f863dfcdd108560fbd5dbee00c0628411b'
EDITION = '2026-12-22.2'
HISTORY = DATA / 'review/history' / EDITION
PATH = HISTORY / 'audit-frame.json'
DIGEST = '6415b0de6f636180a2b3f04fe14fbc9c2e0b7fcde5ac0ad0953e06db5b06e72e'
FIELDS = {
    'studies': 'polis_id year subtype modalities source_ids',
    'sources': 'source_id url',
    'releases': 'accession access records repository study_ids',
    'counts': 'claim_id people',
    'overlaps': 'overlap_id',
    'bibliography': 'pmid',
    'geo': 'accession',
    'trials': 'trial_id study_ids',
}


def extract(payload):
    d = json.loads(payload)
    require(d['snapshot']['version'] == EDITION, 'Unexpected source edition')
    data = {
        table: [{k: r[k] for k in fields.split()} for r in d[table]]
        for table, fields in FIELDS.items()
    }
    data['snapshot'] = {k: d['snapshot'][k] for k in ('version', 'reviewed_utc')}
    data['source'] = {
        'commit': COMMIT,
        'product': 'catalog/polis.json',
        'sha256': sha256(payload).hexdigest(),
    }
    return (
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n'
    ).encode()


def frozen(path=PATH):
    payload = path.read_bytes()
    require(sha256(payload).hexdigest() == DIGEST, 'Changed historical audit inputs')
    return json.loads(payload)


# Compare durable identifiers, amounts and relationships independently of revised prose.
IDENTITY = {
    'studies': 'polis_id name year source_ids',
    'counts': 'claim_id study_ids population people basis parent_claim source_ids',
    'sources': 'source_id url',
    'releases': 'accession study_ids repository role access records unit source_ids',
    'registrations': 'polis_id database identifier relationship source_id',
    'requests': 'request_id study_ids source_ids',
    'overlaps': 'overlap_id study_ids source_ids',
    'groups': 'group_id polis_id claim_ids source_ids',
    'historical': 'source_id study_ids',
    'related_reports': 'source_id study_ids',
    'hr_vilage': 'polis_id hr_id accession subjects observations observed_days',
    'hr_mixed': 'accession url',
    'dee_protocols': 'polis_id duke_irb report_people source_ids',
    'pilot': 'polis_id accession samples person_labels distinct_pairs',
    'bibliography': 'pmid doi pmcid',
    'report_aliases': 'source_id pmid pmcid doi',
    'additional': 'database identifier source_id',
    'trials': 'trial_id url',
    'repository_screen': 'database identifier',
    'geo': 'accession',
    'geo_fields': 'accession',
    'collation': 'accession',
    'access': 'accession listed_access listed_records',
    'resource_totals': 'accession records unit',
    'corrections': 'target field source_ids',
    'notices': 'pmid notice_type related_pmid',
}


def identity_rows(data, table, aliases):
    """Apply the lookup to study references, never to numbers in external identifiers."""

    def value(r, key):
        v = r[key]
        if key == 'polis_id':
            return aliases.get(v, v)
        if key == 'study_ids':
            return [aliases.get(x, x) for x in v]
        if key == 'target':
            return '|'.join(aliases.get(x, x) for x in v.split('|'))
        return v

    return {json.dumps([value(r, k) for k in IDENTITY[table].split()]) for r in data[table]}


def prior_rechecks(previous, current):
    """Reconstruct the 23 December review list with precedence for the original note."""
    from screening import record_key
    from vaccine_links import QUERIES, TRIAL

    triage = {record_key(r): r for r in previous['repository_screen']}
    triage.update({(TRIAL, r['trial_id']): r for r in previous['trials']})
    excluded = {k: r for k, r in triage.items() if r['decision'] == 'Screened out'}
    reason = re.compile('vaccin|immuniza|immunisa|LAIV|attenuat', re.I)
    selected = {
        k: 'Prior vaccine note'
        for k, r in excluded.items()
        if reason.search(r.get('note') or r.get('basis'))
    }
    for r in current['hits']:
        key = record_key(r)
        if key in excluded and QUERIES.get(key[0]) in r['query_ids']:
            selected.setdefault(key, 'New vaccine search')
    for k in ('NCT02950688', 'NCT03999554'):
        require((TRIAL, k) in excluded, f'Check prior status of {k}')
        selected.setdefault((TRIAL, k), 'Title or immunogenicity follow-up')
    return selected


def original_labels(current):
    """Undo only independently documented relabelings for the 22–23 December identity comparison."""
    from population_checks import CHANGES, reconcile

    if 'population_checks' not in current:
        return current
    checks = {r['claim_id']: r for r in reconcile(current) if r['finding'] == 'reclassified'}
    require(checks.keys() == CHANGES.keys(), 'Incomplete historical population relabeling')
    counts = [
        dict(r, population=checks[r['claim_id']]['original_population']) if r['claim_id'] in checks else r
        for r in current['counts']
    ]
    return {**current, 'counts': counts}


def check_transition(previous, current):
    from screening import candidates, record_key
    from vaccine_links import CITATIONS

    require(
        previous['snapshot']['version'] == EDITION
        and current['snapshot']['search_version'] == '2026-12-23.1',
        'Compare the two December editions',
    )
    aliases = {x['previous_id']: x['polis_id'] for x in current['legacy_ids']}
    require(
        set(aliases) == {r['polis_id'] for r in previous['studies']},
        'Incomplete previous study lookup',
    )
    comparison = original_labels(current)
    for table in IDENTITY:
        before = identity_rows(previous, table, aliases)
        after = identity_rows(comparison, table, {})
        require(
            len(before) == len(previous[table]) and before <= after,
            f'Check changed or missing {table} identities: {sorted(before - after)[:2]}',
        )
    trials = {r['trial_id']: r['study_ids'] for r in current['trials']}
    for r in previous['trials']:
        require(
            {aliases[x] for x in r['study_ids']} <= set(trials[r['trial_id']]),
            f'Lost trial link {r["trial_id"]}',
        )
    notes = {record_key(r): r['trigger'] for r in current['reassessment']}
    require(
        notes == prior_rechecks(previous, current), 'Reassessment differs from the original triage'
    )
    old, new = set(candidates(previous)), set(candidates(current))
    added = {record_key(r) for r in current['hits']} - {record_key(r) for r in previous['hits']}
    citations = {('PubMed', p) for r in current['vaccine_links'] for f in CITATIONS for p in r[f]}
    require(
        new == old | added | citations and not (old & added), 'Screening change does not reconcile'
    )
    return len(old), len(added), len(new - old - added), len(new)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='Check against an exported catalog/polis.json')
    parser.add_argument(
        '--check-transition',
        action='store_true',
        help='Check December 23 against the published December 22 catalog',
    )
    args = parser.parse_args()
    source = (
        args.source.read_bytes()
        if args.source
        else subprocess.check_output(['git', 'show', COMMIT + ':catalog/polis.json'], cwd=ROOT)
    )
    frozen()
    require(
        extract(source) == PATH.read_bytes(), 'Historical inputs differ from the published product'
    )
    print('Reproduced the audit inputs for', EDITION, 'from', COMMIT)
    if args.check_transition:
        from catalog import catalog

        counts = check_transition(json.loads(source), catalog())
        print('Checked', len(IDENTITY), 'tables and prior triage.')
        print('Queue of %d + %d search additions + %d linked reports = %d records.' % counts)


if __name__ == '__main__':
    main()
