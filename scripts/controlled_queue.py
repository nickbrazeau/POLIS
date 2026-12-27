"""Prioritize a finite citation queue for masked review of clinical reporting.

Only the frozen metadata indicators and older seed links are used here. They
can place a record in front of the readers. They cannot qualify a report.
"""

from __future__ import annotations
from collections import Counter, defaultdict
from hashlib import sha256

import controlled_capture as capture
from controlled_screen import FEATURES, priority, linked_seeds
from catalog import require

ROUTES = {
    'infection signal',
    'linked design',
    'volunteers',
    'linked follow-up',
    'paired host',
    'vaccination follow-up',
}
# Check the less specific strata without treating small audits as estimates of recall.
CHECK = {
    'secondary': 48,
    'nonhuman signal': 40,
    'other influenza': 100,
    'other subject': 75,
    'title only': 50,
    'vaccination signal': 50,
    'notice': 25,
}
SALT = 'POLIS-controlled-1'
SHORT_SIZE = 360


def ordering(block, seat, key):
    return sha256('|'.join((SALT, block, seat, key)).encode()).hexdigest()


def flag_string(f):
    return '|'.join(x for x in FEATURES if x in f)


def route(features, related, year, match):
    f = set(features)
    label = priority(f, related)
    if label == 'no text':
        return label, 'unavailable'
    if label == 'explicit clinical':
        return label, 'full reading'
    if label in ROUTES:
        return label, 'priority'
    if match in ('confirmed pair', 'bibliographic correction', 'bibliographic link', 'registered redirect'):
        return label, 'identifier check'
    if 'specific' in f or {'title_design', 'influenza'} <= f and 'only_animal_index' not in f:
        return label, 'design check'
    if 'vaccine' not in f and 'influenza' in f and 'people' in f:
        if 'host' in f and ('repeat' in f or 'trial' in f or {'title_human', 'infect_title'} <= f):
            return label, 'host follow-up'
        if year and year.isdigit() and int(year) < 1990 and 'abstract' not in f:
            return label, 'historical'
    if 'respiratory' in f and 'volunteer' in f and 'design' in f and 'nonhuman' not in f:
        return label, 'related terms'
    require(label in CHECK, 'Unaccounted queue stratum')
    return label, 'metadata only'


def routing(metadata, *, queue=None, links=None):
    queue = capture.origin('citation-queue') if queue is None else queue
    links = linked_seeds() if links is None else links
    require(
        len(metadata) == len(queue) and [m['target'] for m in metadata] == [r['target'] for r in queue],
        'Changed citation queue or metadata order',
    )
    audit = defaultdict(list)
    rows = []
    for m in metadata:
        target = m['target']
        flags = set(m['flags'].split('|')) if m['flags'] else set()
        require(flag_string(flags) == m['flags'], 'Unknown or duplicated screen signal')
        seeds = len(links.get(target, ()))
        label, action = route(flags, bool(seeds), m['year'], m['match'])
        row = dict(target=target, screen=label, prior_clinical_seeds=str(seeds), selection=action)
        if action == 'metadata only':
            audit[label].append(row)
        rows.append(row)
    for label, cases in audit.items():
        for row in sorted(cases, key=lambda r: ordering('audit', label, r['target']))[: CHECK[label]]:
            row['selection'] = 'audit'
    return rows


def groups(rows):
    """Do not reveal prior screening votes, other nominations or risk ranks to the readers."""
    pool = sorted(
        (
            r['target']
            for r in rows
            if r['selection'] not in ('metadata only', 'unavailable', 'full reading')
        ),
        key=lambda k: ordering('triage', 'key', k),
    )
    return {target: (f'routing{1 + i // SHORT_SIZE:02d}', f'Q{i + 1:04d}') for i, target in enumerate(pool)}


def counts(rows):
    return Counter(r['selection'] for r in rows)
