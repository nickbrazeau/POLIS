"""Compare the two dated availability captures without replacing the original rankings."""

from collections import Counter, defaultdict
import json

import availability_sources as sources
from benchmark import rows
from catalog import require
from reference_review import read_time

BASE = sources.BASE.parent.parent / '2026-12-26.28/replay'


def compare(original, repeated, before, after, discovery):
    """Reconcile every request, changed position, retained citation and selected input."""
    require(original.keys() == repeated.keys(), 'Different request list in repeat')
    last = max(read_time(x['retrieved_utc']) for x in original.values())
    changed = set()
    for name, response in repeated.items():
        old = original[name]
        require(
            response['started_utc'] and read_time(response['started_utc']) >= last, 'Invalid repeat order'
        )
        last = read_time(response['retrieved_utc'])
        require(old['request_sha256'] == response['request_sha256'], 'Changed request in repeat')
        require(old['code'] == response['code'], 'Changed availability in repeat')
        if old['sha256'] != response['sha256']:
            require(name.startswith('rank-'), 'Changed input outside title search')
            changed.add(name)
        else:
            require(old['bytes'] == response['bytes'], 'Inconsistent repeat byte count')
    selected = {x['document'] for x in discovery if x['document']}
    require(selected <= original.keys() - changed, 'Selected source changed in repeat')

    def group(records):
        groups = defaultdict(list)
        for item in records:
            groups[item['pmid']].append(item)
        return groups

    def by_doi(group):
        entries = {r['doi']: tuple(r[k] for k in (*sources.FIELDS, 'abstract')) for r in group}
        require(len(group) == len(entries), 'Duplicate DOI within one lookup')
        return entries

    initial, second = group(before), group(after)
    require(initial.keys() == second.keys(), 'Different titles in repeat')
    changes = []
    for pmid, first in initial.items():
        new = second[pmid]
        require(len(first) == len(new), 'Different number of repeat candidates')
        old_fields, new_fields = by_doi(first), by_doi(new)
        require(
            all(old_fields[k] == new_fields[k] for k in old_fields.keys() & new_fields.keys()),
            'Candidate metadata changed in repeat',
        )
        if first == new:
            continue
        require('rank-' + pmid + '.json' in changed, 'Different candidates in unchanged response')
        require(all(r['source'] == 'Title search' for r in first + new), 'Changed direct DOI match')
        positions = [i for i, (a, b) in enumerate(zip(first, new), 1) if a['doi'] != b['doi']]
        replaced = Counter(r['doi'] for r in first) - Counter(r['doi'] for r in new)
        changes.append(
            dict(
                pmid=pmid,
                changed_positions=positions,
                substitutions=sum(replaced.values()),
                maximum_matches=max(sources.scores(r) for r in first + new),
            )
        )
    return dict(
        first=sources.BASE.parent.name,
        requests=len(original),
        changed_files=sorted(changed),
        discovery_sha256=sources.sha(sources.BASE / 'discovery.csv'),
        repeated_sha256={k: repeated[k]['sha256'] for k in sorted(selected)},
        changes=changes,
    )


def replay(d, discovery, matches, folder=BASE, raw=None):
    """Offline public checks and optional raw response verification for the second run."""
    calls = sources.requests(folder)
    candidates = rows(folder / 'matches.csv', sources.MATCH)
    sources.lookup(d, calls, published=(discovery, candidates))
    if raw:
        require(sources.lookup(d, calls, raw) == (discovery, candidates), 'Different local repeat capture')
    result = compare(sources.requests(), calls, matches, candidates, discovery)
    result['register_sha256'] = {
        name: sources.sha(folder / name) for name in ('responses.csv', 'matches.csv')
    }
    require(result == json.loads((folder / 'comparison.json').read_bytes()), 'Changed repeat comparison')
    return result


def findings(replay):
    changes = replay['changes']
    ranks = sum(len(x['changed_positions']) for x in changes)
    sets = sum(bool(x['substitutions']) for x in changes)
    maximum = max((x['maximum_matches'] for x in changes), default=0)
    folder = '../data/review/history/' + BASE.parent.name + '/replay'
    return (
        f'We repeated [all {replay["requests"]} requests]({folder}/responses.csv) on 26 December. '
        f'The strict comparison flagged {ranks} changed positions in {len(changes)} Crossref title searches. '
        f'In {sets} searches the candidate list changed membership. The other {len(changes) - sets} returned the same DOIs in a different order. '
        f'No candidate in those searches matched more than {maximum} of six fields in either run. '
        f'All accepted matches and document choices were identical. The {len(replay["repeated_sha256"])} selected responses matched byte for byte. '
        f'Compare the [second rankings]({folder}/matches.csv) and the [differences by PMID]({folder}/comparison.json). '
        'Both captures were on the same day. This comparison does not measure search coverage.'
    )
