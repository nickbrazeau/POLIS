#!/usr/bin/env python3
"""Prepare, combine and audit an AI first reading of the queue. Never writes a reviewer vote."""

import argparse
from collections import Counter
import csv
from datetime import date, timedelta
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
import io
import json
from math import comb
import os
from pathlib import Path
import re
import subprocess
import tempfile

from catalog import ROOT, catalog, require
from materials import private, read_cache
from screening import (
    CONTEXT,
    FIELDS,
    as_csv,
    attach_material,
    candidates,
    read_decisions,
    record_key,
    validate_vote,
    worksheet,
)

INSTRUCTIONS = ROOT / 'docs/ai-screening-instructions.md'
PUBLIC = ROOT / 'data/review/history'
SEED = 'POLIS-ai-first-reading-v1'
SIZE = 25
# Each reader gets the same instructions and one extra sentence. Different models and stances
# make a shared mistake less likely. They do not make the readers independent.
READERS = {
    'a': 'Apply the instructions as written.',
    'b': 'Before you decide on a record, ask what would have to be true for it to describe an '
    'eligible study and whether the text rules that out. Choose exclude only when it does.',
}
DECISIONS = ('advance', 'exclude', 'unsure')
AI_REASONS = (
    'nonhuman',
    'wrong_exposure',
    'wrong_influenza',
    'no_longitudinal_host_data',
    'no_primary_evidence',
)
ROUTES = ('advance', 'exclude', 'human')
ANSWER = ('decision', 'reason', 'lead', 'note')
FLAGS = ('short', 'exposure', 'linked')
LEDGER = ('database', 'identifier', 'text', *FLAGS, *(f'{r}_{f}' for r in READERS for f in ANSWER), 'route')
GROUPS = ('human', 'exclusion_sample', 'advance_sample')
COMPLETE = 'title and summary'
TEXTS = (COMPLETE, 'title only', 'summary only', 'none')
RECALL = Fraction(95, 100)
ALPHA = Fraction(5, 100)
# Planning values for the size of the audit. They affect its power, never its validity.
TOLERATED = 2
PLANNING_SHARE = Fraction(7, 10)
ADVANCE_SAMPLE = 100
STEP = 25
# Safeguards. Two exclusions never set a record aside when its summary is shorter than this, or when a
# reader excluded it for its exposure and the text names one of the two exposures the protocol accepts.
SHORT = 200
VACCINE = re.compile(
    r'vaccin|immuni[sz]|immunogenic|adjuvant|booster|\b(?:shots?|jabs?)\b|\bflu[ -]?vax\b|'
    r'\b(?:mono|bi|tri|quadri|tetra|multi)valent\b|live[ -]attenuated|cold[ -]adapted|split[ -]viri|virosom|'
    r'\b(?:FluMist|Fluzone|Flublok|Fluad|Flucelvax|Afluria|Fluarix|FluLaval|Fluenz|Vaxigrip|Influvac|Fluvirin|'
    r'Fluvax|Agrippal|Agriflu|Begrivac|Inflexal|Mutagrip|Intanza|Optaflu|Fluviral|Fluval|Grippol|Nasovac|'
    r'Pandemrix|Arepanrix|Focetria|Celvapan|Panvax|Humenza|Panenza|Prepandrix|Adjupanrix|Foclivia|Aflunov|'
    r'Audenz|Supemtek|Efluelda|NanoFlu)\b|'
    r'\bmRNA-\d|\bMVA-NP|\bFLU-v\b|\bM-001\b|'
    r'(?-i:\b(?:[a-z]{1,3}|HD-|SD-)?(?:IIV|LAIV|RIV|TIV|QIV|MIV)(?:\d[a-z]?|[a-z]|-HD)?\b)',
    re.I,
)
CHALLENGE = re.compile(
    r'challeng|inoculat|instill|quarantin|'
    r'experimental(?:ly)?[ -](?:\w+[ -]){0,3}(?:infect|induc|influenza)|'
    r'\binduced (?:\w+ ){0,2}infection|'
    r'controlled (?:\w+ ){0,3}infect|'
    r'deliberate(?:ly)? (?:\w+ ){0,2}(?:infect|expos)|'
    r'volunteers? (?:\w+ ){0,3}(?:infected|exposed|inoculated)|'
    r'volunteer (?:infection|exposure)|'
    r'human (?:\w+ ){0,2}(?:infection|exposure) (?:model|stud|trial)|'
    r'wild[ -]type (?:\w+ ){0,3}(?:virus|influenza)|'
    r'(?-i:\bCHIMs?\b)',
    re.I,
)
CODE = '[A-Z][A-Z0-9_-]{1,19}'


def named(readers):
    """Planned human readers, each named once. A code beginning with AI would read as an AI answer."""
    return (
        isinstance(readers, list)
        and readers
        and len(set(readers)) == len(readers)
        and all(isinstance(r, str) and re.fullmatch(CODE, r) and not r.startswith('AI') for r in readers)
    )


STATUS = {
    None: 'First reading complete. Human reading and audit pending. No AI answer is a reviewer vote.',
    'reading': 'First reading complete. Human reading under way and audit pending. No AI answer is a reviewer vote.',
    'sealed': 'First reading complete. Human decisions sealed and not yet counted. No AI answer is a reviewer vote.',
    True: 'Audit complete. The recall criterion was met.',
    False: 'Audit complete. The recall criterion was not met. No AI exclusion stands without a human reading.',
}


def status(run):
    """Where the reading stands, as the marks in its own record give it."""
    if run['audit'] is not None:
        return STATUS[bool(run['audit']['criterion_met'])]
    if run['sealed'] is not None:
        return STATUS['sealed']
    return STATUS['reading' if run['audit_plan']['worksheets'] else None]


def digest(value):
    text = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return sha256(text.encode('utf-8')).hexdigest()


def file_digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def replace(*files):
    """Write each file whole or not at all, with the same bytes on every platform.

    Every draft is written before the first file is replaced, and no draft is left behind. Only a
    failure between two replacements can leave some files new and some old."""
    drafts = []
    try:
        for path, text in files:
            path.parent.mkdir(parents=True, exist_ok=True)
            draft = path.with_name(path.name + '.tmp')
            drafts.append((draft, path))
            draft.write_bytes(text.encode('utf-8'))
        for draft, path in drafts:
            os.replace(draft, path)
    finally:
        for draft, _ in drafts:
            draft.unlink(missing_ok=True)


def as_json(value):
    return json.dumps(value, indent=1, ensure_ascii=False) + '\n'


def save(path, value):
    replace((path, as_json(value)))


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def state(folder, name):
    path = folder / name
    return load(path) if path.is_file() else None


def text_basis(row):
    """What a reader can see. A missing part is never evidence about eligibility."""
    if row['title'] and row['summary']:
        return COMPLETE
    if row['title']:
        return 'title only'
    return 'summary only' if row['summary'] else 'none'


def text_flags(row):
    """Properties of the retrieved text that keep two exclusions from setting a record aside."""
    text = f'{row["title"]} {row["summary"]}'
    return dict(
        short='yes' if text_basis(row) == COMPLETE and len(row['summary']) < SHORT else '',
        exposure='yes' if VACCINE.search(text) or CHALLENGE.search(text) else '',
    )


def framed(cache, subset=None):
    return sorted(cache if subset is None else [k for k in cache if k in subset])


def text_digest(cache, frame):
    return digest([[*k, cache[k]['title'], cache[k]['summary']] for k in frame])


def batches(cache, reader, seed=SEED, size=SIZE, subset=None):
    """Order records differently for each reader so no record keeps the same neighbours."""
    require(reader in READERS and size > 0, 'Unknown reader or batch size')
    keys = [k for k, row in cache.items() if text_basis(row) != 'none']
    if subset is not None:
        keys = [k for k in keys if k in subset]
    keys.sort(key=lambda k: digest([seed, reader, *k]))
    return [keys[i : i + size] for i in range(0, len(keys), size)]


def prepare(d, cache, folder, *, seed=SEED, size=SIZE, subset=None):
    """Write neutral batches for both readers and a private map from batch keys to records."""
    frame = framed(cache, subset)
    require(frame, 'No records to read')
    labels = {}
    counts = {}
    for reader in READERS:
        groups = batches(cache, reader, seed, size, subset)
        counts[reader] = [len(g) for g in groups]
        for number, members in enumerate(groups, 1):
            records = []
            for position, key in enumerate(members, 1):
                label = f'{reader}{number:03d}-{position:02d}'
                labels[label] = list(key)
                row = cache[key]
                records.append(
                    dict(
                        key=label,
                        database=key[0],
                        text=text_basis(row),
                        title=row['title'],
                        summary=row['summary'],
                    )
                )
            save(folder / f'reader-{reader}' / f'batch-{number:03d}.json', dict(records=records))
    plan = dict(
        edition=d['snapshot']['version'],
        seed=seed,
        batch_size=size,
        records=len(frame),
        not_sent=[list(k) for k in frame if text_basis(cache[k]) == 'none'],
        batches=counts,
        instructions_sha256=file_digest(INSTRUCTIONS),
        stances_sha256=digest(READERS),
        frame_sha256=digest(frame),
        text_sha256=text_digest(cache, frame),
    )
    save(folder / 'keys.json', labels)
    save(folder / 'plan.json', plan)
    return plan


def clean_note(value):
    """Keep a reader's note as one line of plain text that is safe in a spreadsheet."""
    note = ' '.join(''.join(c if c.isprintable() else ' ' for c in str(value)).split())
    note = re.sub(r'[<>]', ' ', note).replace('](', '] (')
    note = ' '.join(note.split())
    if len(note) > 300:
        note = note[:299].rstrip() + '…'
    return "'" + note if note.startswith(('=', '+', '-', '@')) else note


def read_answer(data, expected):
    """Accept a complete answer for one batch or raise. Partial batches are read again."""
    rows = data.get('decisions') if isinstance(data, dict) else None
    require(isinstance(rows, list), 'No decisions returned')
    answer = {}
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get('key'), str), 'Malformed decision')
        key = row['key']
        require(key in expected and key not in answer, f'Unknown or repeated key {key}')
        decision = row.get('decision')
        require(decision in DECISIONS, f'Invalid decision for {key}')
        reason = row.get('reason') or ''
        if decision == 'exclude':
            require(reason in AI_REASONS, f'Exclusion without an allowed reason for {key}')
        else:
            reason = ''
        note = clean_note(row.get('note') or '')
        require(note, f'Missing note for {key}')
        lead = row.get('lead') is True and reason == 'no_primary_evidence'
        answer[key] = dict(decision=decision, reason=reason, lead='yes' if lead else '', note=note)
    require(answer.keys() == set(expected), 'Batch answer is incomplete')
    return answer


def collect(folder):
    """Check every saved batch answer. Return the answers and the batches still to read."""
    plan, labels = load(folder / 'plan.json'), load(folder / 'keys.json')
    require(plan['instructions_sha256'] == file_digest(INSTRUCTIONS), 'Instructions changed after preparation')
    require(plan['stances_sha256'] == digest(READERS), 'Reader stances changed after preparation')
    answers, pending = {}, []
    for reader, sizes in plan['batches'].items():
        for number, size in enumerate(sizes, 1):
            name = f'{reader}{number:03d}'
            expected = [k for k in labels if k.startswith(name + '-')]
            require(len(expected) == size, f'Key map differs from plan for batch {name}')
            path = folder / f'reader-{reader}' / f'answer-{number:03d}.json'
            try:
                answers.update(read_answer(load(path), expected))
            except (OSError, ValueError) as error:
                pending.append(f'{name} · {error}')
    return plan, labels, answers, pending


def safeguard(row):
    """Why two exclusions do not set this record aside. Empty when no safeguard applies."""
    if row['text'] != COMPLETE:
        return 'incomplete text'
    if row['short'] == 'yes':
        return 'short summary'
    if row['linked'] == 'yes':
        return 'catalog link'
    if row['exposure'] == 'yes' and 'wrong_exposure' in (row['a_reason'], row['b_reason']):
        return 'exposure named in the text'
    return ''


def route(row):
    """A person is skipped only when both readers agree, and after two exclusions only when no safeguard applies."""
    a, b = row['a_decision'], row['b_decision']
    if a == b == 'advance':
        return 'advance'
    if a == b == 'exclude' and not safeguard(row):
        return 'exclude'
    return 'human'


def combine(cache, plan, labels, answers, subset=None, linked=()):
    by_record = {}
    for label, key in labels.items():
        by_record.setdefault(tuple(key), {})[label[0]] = answers[label]
    frame = framed(cache, subset)
    require(digest(frame) == plan['frame_sha256'], 'Queue differs from the prepared frame')
    require(
        text_digest(cache, frame) == plan['text_sha256'], 'The text differs from the text the AI readers were sent'
    )
    rows = []
    for key in frame:
        text = text_basis(cache[key])
        read = by_record.get(key, {})
        require(set(read) == (set() if text == 'none' else set(READERS)), f'Incomplete readings for {key}')
        row = dict(
            database=key[0],
            identifier=key[1],
            text=text,
            **text_flags(cache[key]),
            linked='yes' if key in linked else '',
        )
        for reader in READERS:
            for field in ANSWER:
                row[f'{reader}_{field}'] = read.get(reader, {}).get(field, '')
        row['route'] = route(row)
        rows.append(row)
    return rows


def kappa(pairs):
    """Cohen's kappa for two readers over any number of categories."""
    n = len(pairs)
    if not n:
        return None
    left, right = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    observed = sum(a == b for a, b in pairs) / n
    expected = sum(left[c] * right[c] for c in left) / n**2
    return (observed - expected) / (1 - expected) if expected < 1 else None


TOTALS = (
    'records',
    'read_by_both',
    'not_sent',
    'by_route',
    'by_text',
    'agreement',
    'exclusion_same_reason',
    'exclusion_reasons',
    'exclusion_no_primary_evidence',
    'review_leads',
)


def summarize(rows):
    """Totals published before the human reading. Tables by reader, cause or source wait for the audit."""
    read = [r for r in rows if r['a_decision']]
    pairs = [(r['a_decision'], r['b_decision']) for r in read]
    excluded = [r for r in rows if r['route'] == 'exclude']
    return dict(
        records=len(rows),
        read_by_both=len(read),
        not_sent=len(rows) - len(read),
        by_route={k: sum(r['route'] == k for r in rows) for k in ROUTES},
        by_text=dict(sorted(Counter(r['text'] for r in rows).items())),
        agreement=round(sum(a == b for a, b in pairs) / len(pairs), 4) if pairs else None,
        exclusion_same_reason=sum(r['a_reason'] == r['b_reason'] for r in excluded),
        exclusion_reasons={
            x: dict(sorted(Counter(r[f'{x}_reason'] for r in excluded).items())) for x in READERS
        },
        exclusion_no_primary_evidence=sum(
            'no_primary_evidence' in (r['a_reason'], r['b_reason']) for r in excluded
        ),
        review_leads=sum(bool(r['a_lead'] or r['b_lead']) for r in rows),
    )


def cause(row):
    """Why a person reads a record."""
    pair = {row['a_decision'], row['b_decision']}
    if pair == {''}:
        return 'no text'
    if pair == {'exclude'}:
        return 'both exclude, ' + safeguard(row)
    if pair == {'unsure'}:
        return 'both unsure'
    return ' and '.join(sorted(pair))


def detail(rows):
    """Counts that would tell a reader how likely a kind of record is to have been excluded.

    They stay in the private folder and are published with the answer table. Kappa is one of them.
    With the public totals it would bound how many records in the human group both readers excluded."""
    read = [r for r in rows if r['a_decision']]
    table = Counter((r['a_decision'], r['b_decision']) for r in read)
    value = kappa([(r['a_decision'], r['b_decision']) for r in read])

    def split(field):
        counts = Counter((r[field], r['route']) for r in rows)
        return {value: {k: counts[value, k] for k in ROUTES} for value in sorted({r[field] for r in rows})}

    return dict(
        kappa=round(value, 4) if value is not None else None,
        by_reader={x: {k: sum(r[f'{x}_decision'] == k for r in read) for k in DECISIONS} for x in READERS},
        reader_table={f'{a}|{b}': table[a, b] for a in DECISIONS for b in DECISIONS},
        human_by_cause=dict(sorted(Counter(cause(r) for r in rows if r['route'] == 'human').items())),
        route_by_database=split('database'),
        route_by_text=split('text'),
        linked_by_route={k: sum(r['route'] == k and r['linked'] == 'yes' for r in rows) for k in ROUTES},
    )


def known_records(d):
    """Queue records that preliminary curation ties to a catalog entry.

    Two exclusions never set one aside. Their routes are a development check, never validation."""
    documented = {s['polis_id'] for s in d['studies'] if s['disposition'] == 'Documented'}
    return {k: 'documented' if v & documented else 'other' for k, v in sorted(linked_studies(d).items())}


def linked_studies(d):
    """Direct inventory links used by title screening. Citations do not prove study identity."""
    frame = candidates(d)
    cited, linked = {}, {}

    def link(key, studies):
        if key in frame and studies:
            linked.setdefault(key, set()).update(studies)

    for study in d['studies']:
        for ref in study['source_ids']:
            cited.setdefault(ref, set()).add(study['polis_id'])
    for ref, studies in cited.items():
        if ref.startswith('PMID'):
            link(('PubMed', ref[4:]), studies)
        elif ref.startswith('NCT'):
            link(('ClinicalTrials.gov', ref), studies)
    for trial in d['trials']:
        link(('ClinicalTrials.gov', trial['trial_id']), trial['study_ids'])
    releases = {r['accession']: r['study_ids'] for r in d['releases']}
    for release in d['releases']:
        database, key = release['repository'], release['accession']
        if key.startswith('10.'):
            key = key.lower()
            database = 'DataCite' if ('DataCite', key) in frame else 'DOI'
        elif database == 'GEO':
            database = 'GEO DataSets'
        link((database, key), release['study_ids'])
    for row in d['repository_screen']:
        if row['decision'] in ('Catalogued', 'Alias'):
            link((row['database'], row['identifier']), releases[row['accession']])
    for row in d['additional']:
        link((row['database'], row['identifier']), cited.get(row['source_id'], ()))
    return linked


def check_flags(d, rows, cache=None):
    """The safeguards in the answer table must be the ones this software and this catalog give.

    The software and the catalog can change after the answers are combined, so the table is compared
    with both until the first worksheet is written. From then on the table is fixed, and a link the
    catalog makes later changes no route. The two properties of the text are checked where the text
    is at hand."""
    require(
        {record_key(r) for r in rows if r['linked'] == 'yes'} == set(known_records(d)),
        'The catalog links in the answer table differ from the catalog. Combine the answers again',
    )
    for row in rows if cache is not None else ():
        source = cache[record_key(row)]
        flags = text_flags(source)
        require(
            row['text'] == text_basis(source) and all(row[flag] == flags[flag] for flag in flags),
            'The answer table was combined under other safeguards. Combine the answers again',
        )


def check_frame(d, rows):
    """The answer table holds every queue record once, in key order, and no other record.

    The order of the samples follows from the rows as they stand, so the rows have one order."""
    require(
        [record_key(r) for r in rows] == sorted(candidates(d)),
        'The answer table does not hold every queue record exactly once, in key order',
    )


def tail(k, total, marked, drawn):
    """P(X <= k) when drawing without replacement. Exact, as a fraction."""
    require(0 <= marked <= total and 0 <= drawn <= total, 'Invalid sampling frame')
    ways = sum(comb(marked, i) * comb(total - marked, drawn - i) for i in range(0, min(k, drawn) + 1))
    return Fraction(ways, comb(total, drawn))


def upper_count(total, drawn, found, alpha):
    """Largest number of marked records in the frame still compatible with so few being found."""
    require(0 <= found <= drawn <= total and 0 < alpha < 1, 'Invalid audit sample')
    low, high = found, total - (drawn - found)
    while low < high:
        middle = (low + high + 1) // 2
        if tail(found, total, middle, drawn) > alpha:
            low = middle
        else:
            high = middle - 1
    return low


def lower_count(total, drawn, found, alpha):
    """Smallest number of marked records in the frame still compatible with so many being found."""
    require(0 <= found <= drawn <= total and 0 < alpha < 1, 'Invalid audit sample')
    low, high = found, total - (drawn - found)
    while low < high:
        middle = (low + high) // 2
        if found == 0 or 1 - tail(found - 1, total, middle, drawn) > alpha:
            high = middle
        else:
            low = middle + 1
    return low


def recall_bound(human_advanced, advance_low, found, missed_high):
    """Share of advance-worthy records kept, at its lowest plausible value."""
    kept = human_advanced + advance_low + found
    total = human_advanced + advance_low + missed_high
    return Fraction(kept, total) if total else None


def limits(human, exclusion, advance):
    """Limits and the criterion from the counts of a completed reading.

    `exclusion` and `advance` each give the frame, the number read and the number a person advanced."""
    frame, drawn, found = exclusion
    pool, checked, kept = advance
    require(human >= 0, 'Invalid audit count')
    missed_high = upper_count(frame, drawn, found, ALPHA / 2)
    advance_low = lower_count(pool, checked, kept, ALPHA / 2)
    bound = recall_bound(human, advance_low, found, missed_high)
    missed = Fraction(found * frame, drawn) if drawn else Fraction(0)
    worthy = Fraction(kept * pool, checked) if checked else Fraction(0)
    total = human + worthy + missed
    return dict(
        upper_bound_in_frame=missed_high,
        lower_bound_in_frame=advance_low,
        recall_estimate=round(float((human + worthy + found) / total), 4) if total else None,
        recall_lower_bound=round(float(bound), 4) if bound is not None else None,
        criterion_met=bound is not None and bound >= RECALL,
    )


@lru_cache(maxsize=None)
def planned_size(frame, advanced):
    """Smallest step of the exclusion sample that passes with the tolerated number of false exclusions.

    Planning treats the planning share of the advanced records as known and counts nobody from the
    human group. It sets the size of the sample and plays no part in the check."""
    planning = int(PLANNING_SHARE * advanced)
    for size in range(STEP, frame + 1, STEP):
        found = min(TOLERATED, size)
        bound = recall_bound(0, planning, found, upper_count(frame, size, found, ALPHA / 2))
        if bound is not None and bound >= RECALL:
            return size
    return frame


def order_seed(rows):
    """The private value that orders both samples. It follows from every cell of the answer table.

    Nobody can work it out without the table, and nobody can change it without changing a cell: an
    answer, a safeguard flag or a catalog link. The flags follow from the software and the links from
    the catalog, so a change to either also gives another order."""
    return digest([SEED, 'audit order', [[r[c] for c in LEDGER] for r in rows]])


def drawn_samples(rows, exclusion_sample=None):
    """Fix both samples from the frozen ledger before any person reads a record.

    Each sample is the start of a fixed order, so a larger exclusion sample contains the planned one.
    The order follows from the whole answer table, which stays private until the audit. Without the
    table a worksheet cannot show which group a record is in. With it anyone can draw the samples again."""
    groups = {k: [record_key(r) for r in rows if r['route'] == k] for k in ROUTES}
    frame, advanced = len(groups['exclude']), len(groups['advance'])
    planned = drawn = planned_size(frame, advanced)
    if exclusion_sample is not None:
        require(
            isinstance(exclusion_sample, int) and planned <= exclusion_sample <= frame,
            f'The exclusion sample can only grow, from {planned} up to all {frame} records set aside',
        )
        drawn = exclusion_sample
    seed = order_seed(rows)
    order = lambda keys, name: sorted(keys, key=lambda k: digest([seed, name, *k]))
    return dict(
        seed=seed,
        ledger_sha256=ledger_digest(rows),
        recall_target=float(RECALL),
        confidence=float(1 - ALPHA),
        tolerated_false_exclusions=TOLERATED,
        planning_advance_share=float(PLANNING_SHARE),
        exclusion_frame=frame,
        advance_frame=advanced,
        planned_exclusion_sample=planned,
        human=[list(k) for k in sorted(groups['human'])],
        exclusion_sample=[list(k) for k in order(groups['exclude'], 'exclude')[:drawn]],
        advance_sample=[list(k) for k in order(groups['advance'], 'advance')[: min(advanced, ADVANCE_SAMPLE)]],
    )


def samples_digest(samples):
    """Commits to the private order and to all three groups. It cannot be tested without the answer table."""
    return digest({k: samples[k] for k in ('seed', *GROUPS)})


def selected(samples):
    keys = [tuple(k) for name in GROUPS for k in samples[name]]
    require(len(keys) == len(set(keys)), 'A record appears in two audit groups')
    return set(keys)


def audit_sheet(d, cache, samples, reviewer):
    """One sheet mixing all three groups in key order. It never shows an AI answer."""
    chosen = selected(samples)
    # The audit belongs to a first reading without a reading list, so every sampled record starts at the screen.
    rows = [r for r in worksheet(dict(d, focus_reading=None), reviewer) if record_key(r) in chosen]
    return list(attach_material(rows, cache))


def enter(votes, vote, frame, chosen, readers, as_of, since=None):
    """Add one returned decision. Only a planned reader's decision on a selected record counts."""
    day = vote.get('decided_on') if isinstance(vote, dict) else None
    require(
        not is_day(day) or day <= as_of.isoformat(),
        f'A decision is dated {day}, which is after {as_of.isoformat()}. A decision cannot be dated ahead of '
        'the day it is checked or sealed. Dates are local days',
    )
    validate_vote(vote, frame, as_of)
    require(
        vote['stage'] == 'screen' and vote['role'] == 'reviewer', 'The audit uses first-stage reviewer decisions'
    )
    reader, key = vote['reviewer'], record_key(vote)
    require(reader in readers, f'{reader} is not a planned reader')
    require(key in chosen, f'{key} is not on the audit worksheet')
    if vote['reason'] == 'duplicate':
        # The record kept must be one the same person decides. Off the sheet it may be a record the AI
        # readers set aside, which nobody would read.
        require(
            (vote['duplicate_database'], vote['duplicate_identifier']) in chosen,
            f'{key} is marked as a duplicate of a record that is not on the worksheet. Decide it on its own '
            'text, as if the other record were not in the queue, and name the other record in the locator',
        )
    if since is not None:
        require(reader in since, f'No worksheet was written for {reader}')
        require(
            vote['decided_on'] >= since[reader],
            f'A decision by {reader} is dated {vote["decided_on"]}, before the worksheet was written on '
            f'{since[reader]}',
        )
    require(reader not in votes.setdefault(key, {}), f'Repeated decision for {key}')
    votes[key][reader] = vote


def returned(d, samples, sheets, as_of, readers, since=None):
    """Decisions from the planned readers' returned sheets, by record and reader.

    Decisions already in the public ledger are not used. `since` gives the day each reader's first
    worksheet was written. A returned decision cannot be older."""
    require(named(readers), 'Name each planned reader once')
    frame, chosen, votes = candidates(d), selected(samples), {}
    for path in sheets:
        for vote in read_decisions(path, worksheet=True, edition=d['snapshot']['version']):
            enter(votes, vote, frame, chosen, readers, as_of, since)
    check_duplicates(votes)
    return votes


def check_duplicates(votes):
    """The record a reader names as kept is decided on its own and is never a duplicate in turn."""
    for reader in sorted({name for cast in votes.values() for name in cast}):
        kept = {
            key: (cast[reader]['duplicate_database'], cast[reader]['duplicate_identifier'])
            for key, cast in votes.items()
            if reader in cast and cast[reader]['reason'] == 'duplicate'
        }
        require(
            not set(kept) & set(kept.values()),
            f'{reader} names a record as kept that is itself marked as a duplicate. Name the record that is kept',
        )


def readings_text(votes):
    """The audited decisions as published, one row for each record and reader."""
    return as_csv(FIELDS, [votes[key][reader] for key in sorted(votes) for reader in sorted(votes[key])])


def read_readings(text, frame, chosen, readers, as_of, since=None):
    """The sealed decisions, held to the same rules as a returned sheet."""
    reader = csv.DictReader(io.StringIO(text, newline=''))
    require(tuple(reader.fieldnames or ()) == FIELDS, 'Unexpected header in the published decisions')
    votes = {}
    for row in reader:
        require(None not in row and None not in row.values(), 'Malformed row in the published decisions')
        enter(votes, row, frame, chosen, readers, as_of, since)
    check_duplicates(votes)
    return votes


def undecided(samples, readers, votes):
    """Rows each planned reader has still to decide. One number for each reader and nothing by group,
    because a record's group is its AI answer."""
    chosen = selected(samples)
    return {reader: sum(reader not in votes.get(k, {}) for k in chosen) for reader in sorted(readers)}


def tally(rows, samples, advanced):
    """Counts, limits and the criterion for a completed reading.

    `advanced` holds the selected records that at least one planned reader advanced."""
    groups = {name: [tuple(k) for k in samples[name]] for name in GROUPS}
    linked = {record_key(r) for r in rows if r['linked'] == 'yes'}
    # Rows a reader can recognise as ones that two exclusions cannot set aside.
    shielded = linked | {record_key(r) for r in rows if r['text'] != COMPLETE or r['short'] == 'yes'}

    def count(name, outside=()):
        return sum(k in advanced for k in groups[name] if k not in outside)

    n_human, n_missed, n_kept = (count(name) for name in GROUPS)
    missed = (samples['exclusion_frame'], len(groups['exclusion_sample']), n_missed)
    checked = len(groups['advance_sample'])
    main = limits(n_human, missed, (samples['advance_frame'], checked, n_kept))

    def without(outside):
        """The same limit with one kind of record left out of the two counts that make it easier to meet.

        Part of a random sample is a random sample of that part, so the lower limit stays exact."""
        frame = sum(r['route'] == 'advance' and record_key(r) not in outside for r in rows)
        read = sum(k not in outside for k in groups['advance_sample'])
        human, kept = count('human', outside), count('advance_sample', outside)
        other = limits(human, missed, (frame, read, kept))
        return dict(
            human_advanced=human,
            advance_frame=frame,
            advance_read=read,
            advance_advanced=kept,
            lower_bound_in_frame=other['lower_bound_in_frame'],
            recall_lower_bound=other['recall_lower_bound'],
        )

    return dict(
        human_route=dict(read=len(groups['human']), advanced=n_human),
        exclusion_audit=dict(
            frame=missed[0],
            read=missed[1],
            false_exclusions=n_missed,
            upper_bound_in_frame=main['upper_bound_in_frame'],
        ),
        advance_check=dict(
            frame=samples['advance_frame'],
            read=checked,
            advanced=n_kept,
            lower_bound_in_frame=main['lower_bound_in_frame'],
        ),
        recall_estimate=main['recall_estimate'],
        recall_lower_bound=main['recall_lower_bound'],
        recall_target=float(RECALL),
        criterion_met=main['criterion_met'],
        # The records the catalog already knew were visible while the instructions were written.
        without_catalog_links=without(linked),
        # These rows can never count against the AI readers, and a person can tell which they are.
        without_protected_records=without(shielded),
    )


def advanced_by(votes):
    """Records that at least one reader advanced."""
    return {key for key, cast in votes.items() if any(v['decision'] == 'advance' for v in cast.values())}


def audit_report(edition, rows, samples, readers, votes, run_on):
    """The audit these decisions give. It is the same for anyone who holds the same tables.

    Decisions that leave a row open give no audit, only the rows still undecided for each reader."""
    head = dict(
        edition=edition,
        ledger_sha256=samples['ledger_sha256'],
        samples_sha256=samples_digest(samples),
        reviewers=sorted(readers),
    )
    left = {k: v for k, v in undecided(samples, readers, votes).items() if v}
    if left:
        return dict(head, complete=False, undecided=left)
    return dict(
        head,
        complete=True,
        run_on=run_on,
        readings_sha256=sha256(readings_text(votes).encode('utf-8')).hexdigest(),
        **tally(rows, samples, advanced_by(votes)),
    )


def write_ledger(path, rows):
    with path.open('x', encoding='utf-8', newline='') as handle:
        handle.write(as_csv(LEDGER, rows))


def check_rows(rows):
    for row in rows:
        require(
            None not in row
            and None not in row.values()
            and row['route'] in ROUTES
            and all(row[flag] in ('', 'yes') for flag in FLAGS),
            'Malformed ledger row',
        )
        require(row['route'] == route(row), 'Ledger route differs from the rule')
    return rows


def read_ledger(path):
    with path.open(encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        require(tuple(reader.fieldnames or ()) == LEDGER, 'Unexpected ledger header')
        return check_rows(list(reader))


def ledger_digest(rows):
    return digest([[r[c] for c in LEDGER] for r in rows])


def public_ledger(rows, samples):
    """The answer table as published, with a column marking the sampled records."""
    marks = {tuple(k): name for name in GROUPS[1:] for k in samples[name]}
    return as_csv(LEDGER + ('audit_group',), [dict(r, audit_group=marks.get(record_key(r), '')) for r in rows])


def strings(value):
    """Every key, text and number in a nested record, as text."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
        yield str(value)


def joined(text, longest):
    """Neighbouring words of each line run together, so that GSE 12345 and GSE-12345 also give gse12345.

    Words are neighbours when at most three characters that are neither letters nor digits stand
    between them. Nothing longer than the longest identifier is kept."""
    forms = set()
    for line in text.split('\n'):
        words = [(m.group(), m.start(), m.end()) for m in re.finditer('[a-z0-9]+', line)]
        for first in range(len(words)):
            form, end = '', words[first][1]
            for at in range(first, len(words)):
                word, start, stop = words[at]
                if start - end > 3 or len(form) + len(word) > longest:
                    break
                form, end = form + word, stop
                forms.add(form)
    return forms


def named_record(frame, run):
    """A queue identifier that some text or number in the record holds, or an empty text.

    An identifier counts in any letter case when it stands as a whole word. One made of letters and
    digits also counts when its parts stand together or up to three characters apart: with its own
    punctuation, with other punctuation, with spaces or with none, and with or without the zeros
    that lead its numbers. So GSE 12345, E GEOD 12345 and NCT 1234567 each name a record. A number also counts as any whole run of digits,
    so that PMID12345678 names its record, and so does the number of an identifier made of letters and
    six or more digits when it stands alone. Reader codes are read like any other text, so a code
    cannot be an identifier. Digests are left out. Identifiers shorter than six characters are left
    out too. They are a few old numbers and short names that ordinary counts and words can equal.
    The check reads names and numbers. It does not see a number written with separators, or a number
    that stands without its letters when it has fewer than six digits or has lost its leading zeros.
    It cannot see an answer written in other words."""
    text = re.sub('(?<![a-z0-9])[a-f0-9]{64}(?![a-z0-9])', ' ', '\n'.join(strings(run)).lower())
    words, numbers = set(re.findall('[a-z0-9]+', text)), set(re.findall('[0-9]+', text))
    forms = joined(text, max((len(re.sub('[^a-z0-9]', '', k[1].lower())) for k in frame), default=0))
    for _, identifier in sorted(frame):
        name = identifier.lower()
        if len(name) < 6:
            continue
        number = re.fullmatch('[a-z]*([0-9]{6,})', name)
        if re.search('[a-z]', name) and re.search('[0-9]', name):
            parts = re.findall('[a-z]+|[0-9]+', name)
            found = bool({''.join(parts), ''.join(p.lstrip('0') or '0' for p in parts)} & forms)
        elif name.isalnum():
            found = name in words
        else:
            found = name in text and bool(re.search(rf'(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])', text))
        if found or (number and number.group(1) in numbers):
            return identifier
    return ''


TABLES = (
    'kappa',
    'by_reader',
    'reader_table',
    'human_by_cause',
    'route_by_database',
    'route_by_text',
    'linked_by_route',
)
PLAN = (
    'recall_target',
    'confidence',
    'tolerated_false_exclusions',
    'planning_advance_share',
    'planned_exclusion_sample',
    'exclusion_sample',
    'advance_sample',
    'worksheet_records',
    'readers',
    'worksheets',
)
PLAN_COUNTS = (
    'tolerated_false_exclusions',
    'planned_exclusion_sample',
    'exclusion_sample',
    'advance_sample',
    'worksheet_records',
)
INPUTS = ('instructions', 'instructions_sha256', 'stances', 'stances_sha256', 'frame_sha256', 'text_sha256')
BATCHING = ('seed', 'size', 'batches')
# What the person who ran the readers may add to the record. Anything else is refused.
DETAILS = (
    'run_date_utc',
    'started_utc',
    'finished_utc',
    'combined_utc',
    'provider',
    'tool',
    'orchestrator',
    'models',
    'settings',
    'wrapper',
    'answer_format',
    'sessions',
    'development',
)
AFTER = {'results_after_audit', 'withheld'}
RECORD = {
    'edition',
    'status',
    'inputs',
    'batching',
    'results',
    'ledger_sha256',
    'samples_sha256',
    'withheld_sha256',
    'audit_plan',
    'sealed',
    'audit',
    'instructions_text',
} | AFTER


def validate_run(d, run, ledger=None, readings=None):
    """Check the public record of a reading against the edition, the software and the frozen instructions.

    `ledger` and `readings` are the texts of the public answer table and of the sealed decisions when
    they are about to be written."""
    try:
        check_run(d, run, ledger, readings)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f'The AI reading record lacks a field: {error}') from None


def whole(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def is_day(value):
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def worksheet_dates(run):
    """The day each reader's worksheet was written, from the marks in the public record."""
    return {x['reviewer']: x['written_on'] for x in run['audit_plan']['worksheets']}


def check_marks(run):
    """The marks that fix the reading: one for each worksheet written and one for the sealed decisions."""
    plan, sealed = run['audit_plan'], run['sealed']
    sheets = plan['worksheets']
    # No worksheet is older than the AI reading. A local day can trail the UTC day by one.
    first = (date.fromisoformat(run['run_date_utc']) - timedelta(days=1)).isoformat()
    require(
        isinstance(sheets, list)
        and all(
            isinstance(x, dict)
            and set(x) == {'reviewer', 'written_on'}
            and is_day(x['written_on'])
            and x['written_on'] >= first
            for x in sheets
        )
        and [x['reviewer'] for x in sheets] == sorted({x['reviewer'] for x in sheets} & set(plan['readers'])),
        'A worksheet mark is malformed, repeated, dated before the AI reading or names a reader who is not planned',
    )
    if sealed is None:
        require(run['audit'] is None, 'An audit needs sealed decisions')
        return
    require(
        isinstance(sealed, dict)
        and set(sealed) == {'readings_sha256', 'reviewers', 'sealed_on'}
        and isinstance(sealed['readings_sha256'], str)
        and re.fullmatch('[a-f0-9]{64}', sealed['readings_sha256'])
        and sealed['reviewers'] == sorted(plan['readers']) == [x['reviewer'] for x in sheets]
        and is_day(sealed['sealed_on'])
        and all(x['written_on'] <= sealed['sealed_on'] for x in sheets),
        'The seal is malformed or does not cover a worksheet for every planned reader',
    )


def check_run(d, run, ledger, readings):
    require(run['edition'] == d['snapshot']['version'], 'AI reading belongs to another edition')
    results, plan, routes = run['results'], run['audit_plan'], run['results']['by_route']
    inputs, batching = run['inputs'], run['batching']
    frame = candidates(d)
    require(results['records'] == len(frame), 'AI reading does not cover the queue')
    require(inputs['frame_sha256'] == digest(sorted(frame)), 'AI reading used another queue')
    require(set(results) == set(TOTALS), 'Before the audit the record gives these totals and no other table')
    require(
        set(run) <= RECORD | set(DETAILS)
        and set(plan) == set(PLAN)
        and set(inputs) == set(INPUTS)
        and set(batching) == set(BATCHING),
        'The record holds a field the software does not write',
    )
    require(tuple(routes) == ROUTES and sum(routes.values()) == results['records'], 'AI routes do not reconcile')
    require(
        results['read_by_both'] + results['not_sent'] == results['records']
        and set(results['by_text']) <= set(TEXTS)
        and sum(results['by_text'].values()) == results['records']
        and results['by_text'].get('none', 0) == results['not_sent'],
        'AI readings do not reconcile',
    )
    require(set(results['exclusion_reasons']) == set(READERS), 'AI exclusion reasons do not reconcile')
    for reader in READERS:
        reasons = results['exclusion_reasons'][reader]
        require(
            set(reasons) <= set(AI_REASONS) and sum(reasons.values()) == routes['exclude'],
            'AI exclusion reasons do not reconcile',
        )
    require(
        0 <= results['exclusion_same_reason'] <= routes['exclude']
        and 0 <= results['exclusion_no_primary_evidence'] <= routes['exclude']
        and 0 <= results['review_leads'] <= results['records'],
        'AI exclusion reasons do not reconcile',
    )
    require(
        isinstance(results['agreement'], float) and 0 <= results['agreement'] <= 1,
        'Reader agreement is not a share between 0 and 1',
    )
    # A count is a whole number and a table has the keys the software gives it. Nothing else fits in one.
    require(
        set(batching['batches']) == set(READERS) and isinstance(batching['seed'], str),
        'The record of the batches differs from the software',
    )
    counts = [
        *(results[k] for k in TOTALS if k not in ('by_route', 'by_text', 'agreement', 'exclusion_reasons')),
        *routes.values(),
        *results['by_text'].values(),
        *(v for reader in READERS for v in results['exclusion_reasons'][reader].values()),
        *batching['batches'].values(),
        batching['size'],
        *(plan[k] for k in PLAN_COUNTS),
    ]
    require(all(whole(v) for v in counts), 'A count in the record is not a whole number')
    require(
        is_day(run['run_date_utc']) and run['models'].keys() == READERS.keys(),
        'Run details are incomplete',
    )
    # The marks are dated against the reading, so the reading is dated against the edition it read.
    require(
        run['run_date_utc'] >= str(d['snapshot']['reviewed_utc'])[:10],
        'The AI reading is dated before the edition it read',
    )
    require(
        inputs['instructions'] == INSTRUCTIONS.relative_to(ROOT).as_posix()
        and inputs['instructions_sha256'] == file_digest(INSTRUCTIONS),
        'The instructions changed after the AI reading',
    )
    require(
        inputs['stances'] == READERS and inputs['stances_sha256'] == digest(READERS),
        'The reader stances changed after the AI reading',
    )
    require(
        sha256(run['instructions_text'].encode('utf-8')).hexdigest() == inputs['instructions_sha256'],
        'The archived instructions differ from their digest',
    )
    require(
        (plan['recall_target'], plan['confidence'], plan['tolerated_false_exclusions'], plan['planning_advance_share'])
        == (float(RECALL), float(1 - ALPHA), TOLERATED, float(PLANNING_SHARE)),
        'The criterion or the planning values differ from the software',
    )
    require(
        plan['worksheet_records'] == routes['human'] + plan['exclusion_sample'] + plan['advance_sample'],
        'Audit worksheet does not reconcile',
    )
    require(
        plan['planned_exclusion_sample'] == planned_size(routes['exclude'], routes['advance'])
        and plan['planned_exclusion_sample'] <= plan['exclusion_sample'] <= routes['exclude']
        and plan['advance_sample'] == min(routes['advance'], ADVANCE_SAMPLE),
        'Audit sample differs from the plan or exceeds its frame',
    )
    readers = plan['readers']
    require(named(readers), 'Name the planned human readers once each, with codes that do not begin with AI')
    for name, value in [(k, run[k]) for k in ('ledger_sha256', 'samples_sha256', 'withheld_sha256')] + [
        ('text_sha256', inputs['text_sha256'])
    ]:
        require(isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value), f'Missing {name}')
    result, sealed = run['audit'], run['sealed']
    require(run['status'] == status(run), 'Status differs from the marks and the audit in the record')
    check_marks(run)
    folder = run_path(run['edition']).parent
    if ledger is None and (folder / 'ledger.csv').is_file():
        ledger = (folder / 'ledger.csv').read_bytes().decode('utf-8')
    if readings is None and (folder / 'readings.csv').is_file():
        readings = (folder / 'readings.csv').read_bytes().decode('utf-8')
    require(
        (ledger is None) == (readings is None) == (result is None),
        'The answer table and the decisions are published with the audit and never before. '
        'If a publication was interrupted, delete both files and publish again',
    )
    allowed = {'run.json'} if result is None else {'run.json', 'ledger.csv', 'readings.csv'}
    beside = {p.name for p in folder.iterdir() if p.name != '.DS_Store'} if folder.is_dir() else set()
    require(beside <= allowed, 'Another file sits beside the public record')
    if result is None:
        require(not AFTER & set(run), 'Published before the audit')
        require(
            not set(TABLES) & set(strings(run)), 'Before the audit the record gives these totals and no other table'
        )
        match = named_record(frame, run)
        require(
            not match,
            f'The record names a queue record before the audit, or holds a number equal to its identifier: {match}',
        )
        return
    reader = csv.DictReader(io.StringIO(ledger, newline=''))
    require(tuple(reader.fieldnames or ()) == LEDGER + ('audit_group',), 'Unexpected public ledger header')
    rows = list(reader)
    plain = check_rows([{c: r[c] for c in LEDGER} for r in rows if None not in r])
    require(
        len(plain) == len(rows) and ledger_digest(plain) == run['ledger_sha256'],
        'The public answer table differs from its digest',
    )
    check_frame(d, plain)
    require(
        summarize(plain) == results and detail(plain) == run['results_after_audit'],
        'Counts differ from the public answer table',
    )
    samples = drawn_samples(plain, plan['exclusion_sample'])
    require(
        samples_digest(samples) == run['samples_sha256'] and ledger == public_ledger(plain, samples),
        'The samples differ from the ones the answer table gives',
    )
    # Everything in the audit follows from the published answers and the decisions sealed before the count.
    require(
        sha256(readings.encode('utf-8')).hexdigest() == sealed['readings_sha256'],
        'The published decisions are not the sealed ones',
    )
    require(
        is_day(result['run_on']) and sealed['sealed_on'] <= result['run_on'],
        'The audit has no valid date or is dated before the seal',
    )
    votes = read_readings(
        readings, frame, selected(samples), readers, date.fromisoformat(sealed['sealed_on']), worksheet_dates(run)
    )
    require(
        result == audit_report(run['edition'], plain, samples, readers, votes, result['run_on'])
        and readings == readings_text(votes),
        'The audit differs from the published decisions',
    )
    require(digest(run['withheld']) == run['withheld_sha256'], 'The details held back differ from their digest')


def held_back(samples, details):
    """Run details that would tell a reader how likely a kind of record is to have been excluded.

    They are published with the answer table and their digest is public from the start. The salt
    follows from the private order of the samples, so the digest cannot be searched for the counts."""
    later = details.get('after_audit', {})
    require(isinstance(later, dict) and 'salt' not in later, 'Give the details held back as named values')
    return dict(later, salt=digest([samples['seed'], 'held back']))


def public_run(plan, rows, samples, details, readers):
    """The public record holds counts and digests. Record-level answers stay private until the audit."""
    require(
        isinstance(details, dict) and set(details) <= {*DETAILS, 'after_audit'},
        'Run details hold a field the record does not take',
    )
    return dict(
        edition=plan['edition'],
        status=STATUS[None],
        **{k: v for k, v in details.items() if k != 'after_audit'},
        inputs=dict(
            instructions=INSTRUCTIONS.relative_to(ROOT).as_posix(),
            instructions_sha256=plan['instructions_sha256'],
            stances=READERS,
            stances_sha256=plan['stances_sha256'],
            frame_sha256=plan['frame_sha256'],
            text_sha256=plan['text_sha256'],
        ),
        batching=dict(seed=plan['seed'], size=plan['batch_size'], batches={k: len(v) for k, v in plan['batches'].items()}),
        results=summarize(rows),
        # The samples follow from the answer table alone. Its digest is public now, and once the table
        # is published anyone can draw the samples again.
        ledger_sha256=samples['ledger_sha256'],
        samples_sha256=samples_digest(samples),
        withheld_sha256=digest(held_back(samples, details)),
        audit_plan=dict(
            recall_target=samples['recall_target'],
            confidence=samples['confidence'],
            tolerated_false_exclusions=samples['tolerated_false_exclusions'],
            planning_advance_share=samples['planning_advance_share'],
            planned_exclusion_sample=samples['planned_exclusion_sample'],
            exclusion_sample=len(samples['exclusion_sample']),
            advance_sample=len(samples['advance_sample']),
            worksheet_records=len(selected(samples)),
            readers=list(readers),
            # One mark for each worksheet written. The first one fixes the samples and the readers.
            worksheets=[],
        ),
        # The digest of the human decisions, set before anything is counted.
        sealed=None,
        audit=None,
        # The exact text each reader was given, kept with the run so a later version cannot replace it.
        instructions_text=INSTRUCTIONS.read_text(encoding='utf-8'),
    )


def run_path(edition):
    return PUBLIC / edition / 'ai-screening' / 'run.json'


def same_edition(d, plan):
    """A reading is recorded, read and published in a checkout of the edition it read."""
    require(
        plan['edition'] == d['snapshot']['version'],
        f'This reading belongs to edition {plan["edition"]} and the catalog is at {d["snapshot"]["version"]}. '
        'Run the command in a checkout of the edition that was read',
    )


def standing(path):
    """The public record as it stands, or an empty one when none has been written."""
    if not path.is_file():
        return {}
    try:
        run = load(path)
    except ValueError:
        run = None
    require(
        isinstance(run, dict) and run,
        'The public record is empty or malformed. Restore it from the history of the repository',
    )
    return run


def committed(root=ROOT):
    """Whether the working tree is the last commit, file for file. None when git cannot tell.

    Every step a person's reading rests on starts from a committed state, so the history of the
    public record shows the order of events. The check covers the page, the instructions, every
    script and every table the catalog is built from. It compares what each file holds with the last
    commit and does not rely on the file times git remembers. Line endings that .gitattributes tells
    git to normalise are the exception: a file that differs from the commit only in those counts as
    committed. The check reads the commit itself and no object put in its place, and a warning from
    git about the working tree counts as no answer. It reads the local repository only. It sees no
    path that .gitignore names, compiled Python among them, and cannot see whether a commit was
    pushed."""
    settings = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}

    def git(*args, index=None):
        names = settings if index is None else dict(settings, GIT_INDEX_FILE=str(index))
        # A replacement ref can put another tree in the place of the one a commit names. None is followed.
        return subprocess.run(
            ['git', '--no-replace-objects', *args], cwd=root, capture_output=True, text=True, env=names
        )

    try:
        top = git('rev-parse', '--show-toplevel')
        # The repository asked must be this one, not one that holds it or one the environment names.
        if top.returncode or not os.path.samefile(top.stdout.strip(), root):
            return None
        if git('rev-parse', '--verify', '--quiet', 'HEAD').returncode:
            return False
        files, staged = git('ls-files', '-v'), git('diff-index', '--cached', '--quiet', 'HEAD')
        home = git('rev-parse', '--absolute-git-dir')
        if home.returncode:
            return None
        # An index read afresh from the last commit holds no file times and no flags, so git has to
        # read every tracked file to compare it. It is kept in git's own folder, which no check on the
        # working tree sees, and the index of the repository itself is left alone.
        with tempfile.TemporaryDirectory(dir=home.stdout.strip()) as scratch:
            fresh = Path(scratch) / 'index'
            read = git('read-tree', '--no-sparse-checkout', 'HEAD', index=fresh)
            changed = git('status', '--porcelain', '--untracked-files=all', index=fresh)
    except OSError:
        return None
    if files.returncode or read.returncode or changed.returncode or staged.returncode not in (0, 1):
        return None
    # git warns and goes on when it cannot list a folder, and then reports nothing for the files in it.
    if changed.stderr.strip():
        return None
    # git does not look at a file it is told to assume unchanged or to skip. Left in place, such a
    # flag would hide the next change from the person who commits it, so the file counts as changed.
    hidden = any(line[:1].islower() or line[:1] == 'S' for line in files.stdout.splitlines())
    return not hidden and not staged.returncode and not changed.stdout.strip()


def record(d, folder, details, readers):
    """Write the public record. Once it marks a worksheet, only the run details can still be corrected."""
    plan, rows, samples = load(folder / 'plan.json'), read_ledger(folder / 'ledger.csv'), load(folder / 'samples.json')
    same_edition(d, plan)
    require(plan['records'] == len(candidates(d)), 'Record only a reading of the whole queue')
    check_frame(d, rows)
    require(
        samples == drawn_samples(rows, len(samples['exclusion_sample'])),
        'The samples differ from the ones this ledger gives',
    )
    path = run_path(plan['edition'])
    old = standing(path)
    require(not old.get('audit') and not path.with_name('ledger.csv').exists(), 'The audit is already published')
    marks, seal_mark = old.get('audit_plan', {}).get('worksheets') or [], old.get('sealed')
    fixed = bool(marks or seal_mark)
    require(
        not old or old.get('ledger_sha256') == samples['ledger_sha256'],
        'The public record belongs to another answer table. '
        + ('It marks a worksheet and is fixed' if fixed else 'Delete it before recording this one'),
    )
    run = public_run(plan, rows, samples, details, readers)
    if fixed:
        run['audit_plan']['worksheets'], run['sealed'] = marks, seal_mark
        run['status'] = status(run)
        require(
            all(run[k] == old.get(k) for k in run if k not in DETAILS),
            'A worksheet has been written. The samples, the readers and the details held back are fixed',
        )
    else:
        # Until a person reads, the links in the table must be the ones the catalog gives now.
        check_flags(d, rows)
    validate_run(d, run)
    require(samples['seed'] not in '\n'.join(strings(run)), 'The record holds the private order of the samples')
    replace((folder / 'withheld.json', as_json(held_back(samples, details))), (path, as_json(run)))
    return run


def recorded(d, folder):
    """The public record, checked against the private plan and samples it must commit to."""
    plan, samples = load(folder / 'plan.json'), load(folder / 'samples.json')
    same_edition(d, plan)
    path = run_path(plan['edition'])
    require(path.is_file(), 'Record the reading before a worksheet or an audit')
    run = standing(path)
    require(
        all(run['inputs'][k] == plan[k] for k in INPUTS if k.endswith('_sha256')),
        'The plan in this folder differs from the public record',
    )
    require(
        isinstance(samples, dict) and {'seed', 'ledger_sha256', *GROUPS} <= set(samples),
        'The samples file in this folder is incomplete',
    )
    require(
        (run['ledger_sha256'], run['samples_sha256']) == (samples['ledger_sha256'], samples_digest(samples)),
        'The samples in this folder differ from the public record. '
        + (
            'The record marks a worksheet and is fixed'
            if run['audit_plan']['worksheets']
            else 'Run record again before a worksheet is written'
        ),
    )
    return run, samples


def frozen(d, folder):
    """The public record with the private table and samples it commits to, each checked against the others."""
    run, samples = recorded(d, folder)
    rows = read_ledger(folder / 'ledger.csv')
    check_frame(d, rows)
    require(
        samples == drawn_samples(rows, len(samples['exclusion_sample'])),
        'The samples differ from the ones this ledger gives',
    )
    return run, rows, samples


def issue(d, cache, folder, reviewer, output, today):
    """Write one blinded sheet for a planned reader and mark it in the public record.

    The first mark fixes the samples, the readers and the details held back. A sheet written again
    for the same reader is the same sheet, and the mark keeps its first date."""
    run, rows, samples = frozen(d, folder)
    plan, marks = load(folder / 'plan.json'), run['audit_plan']['worksheets']
    require(run['audit'] is None, 'The audit is published')
    require(run['sealed'] is None, 'The human decisions are sealed. No worksheet is written after that')
    require(
        reviewer in run['audit_plan']['readers'], f'{reviewer} is not a planned reader. Name the readers with record'
    )
    require(
        text_digest(cache, framed(cache)) == plan['text_sha256'],
        'The text differs from the text the AI readers were sent',
    )
    if not marks:
        # The last check before a person reads. The table and its safeguards must follow from the
        # software, the catalog and the text as they now stand. After this the table is fixed.
        check_flags(d, rows, cache)
    require(not output.exists(), f'{output.name} already exists')
    sheet = audit_sheet(d, cache, samples, reviewer)
    require(
        {record_key(r) for r in sheet} == selected(samples),
        'The decision ledger already closes some of these records or holds a decision by this reader. '
        'Write the worksheet before any first-stage decision is published',
    )
    text = as_csv(FIELDS + CONTEXT, sheet)
    if any(x['reviewer'] == reviewer for x in marks):
        replace((output, text))
        return sheet
    marks = sorted([*marks, dict(reviewer=reviewer, written_on=today.isoformat())], key=lambda x: x['reviewer'])
    run = dict(run, audit_plan=dict(run['audit_plan'], worksheets=marks))
    run['status'] = status(run)
    validate_run(d, run)
    # Both files are written as drafts before either is put in place, and the mark is placed first.
    # A sheet never exists without its mark. A mark without a sheet is mended by writing the sheet again.
    replace((run_path(run['edition']), as_json(run)), (output, text))
    return sheet


def enlarge(d, folder, size):
    """Extend the exclusion sample. Refused once the public record marks a worksheet."""
    plan, rows, samples = load(folder / 'plan.json'), read_ledger(folder / 'ledger.csv'), load(folder / 'samples.json')
    same_edition(d, plan)
    require(ledger_digest(rows) == samples['ledger_sha256'], 'Ledger changed after sampling')
    path = run_path(plan['edition'])
    run = standing(path)
    require(
        not (run.get('audit_plan', {}).get('worksheets') or run.get('sealed') or run.get('audit')),
        'A worksheet has been written. The samples are fixed',
    )
    require(
        not any(v['stage'] == 'screen' for v in d['decisions']),
        'A first-stage decision is already published. The samples are fixed',
    )
    larger = drawn_samples(rows, size)
    require(
        larger['exclusion_sample'][: len(samples['exclusion_sample'])] == samples['exclusion_sample']
        and all(larger[name] == samples[name] for name in ('human', 'advance_sample')),
        'The larger sample does not contain the present one',
    )
    save(folder / 'samples.json', larger)
    return samples, larger


def progress(d, folder, sheets, today):
    """Rows each planned reader has still to decide. It counts no decision and shows no group."""
    run, samples = recorded(d, folder)
    require(run['audit'] is None, 'The audit is published')
    require(run['sealed'] is None, 'The human decisions are sealed')
    readers = run['audit_plan']['readers']
    return undecided(samples, readers, returned(d, samples, sheets, today, readers, worksheet_dates(run)))


def seal(d, folder, sheets, today):
    """Fix the returned decisions before anything is counted.

    The decisions are kept in the run folder and their digest goes into the public record. Nothing
    is counted here. Publication counts the sealed decisions and no others. Sealing the same
    decisions again restores a lost copy and changes nothing."""
    run, rows, samples = frozen(d, folder)
    require(run['audit'] is None, 'The audit is published')
    readers = run['audit_plan']['readers']
    votes = returned(d, samples, sheets, today, readers, worksheet_dates(run))
    left = {k: v for k, v in undecided(samples, readers, votes).items() if v}
    require(not left, f'Rows still undecided: {left}. Decisions are sealed only when every row is decided')
    text = readings_text(votes)
    mark = dict(
        readings_sha256=sha256(text.encode('utf-8')).hexdigest(), reviewers=sorted(readers), sealed_on=today.isoformat()
    )
    if run['sealed'] is not None:
        require(
            run['sealed']['readings_sha256'] == mark['readings_sha256'],
            'Other decisions are already sealed. The seal is set once',
        )
        replace((folder / 'readings.csv', text))
        return run
    run = dict(run, sealed=mark)
    run['status'] = status(run)
    validate_run(d, run)
    replace((folder / 'readings.csv', text), (run_path(run['edition']), as_json(run)))
    return run


def publish(d, folder, today):
    """Count the sealed decisions and release the answer table, the decisions and the audit together.

    The audit is computed here for the first time, from the decisions whose digest the public record
    already holds. It cannot be undone."""
    run, rows, samples = frozen(d, folder)
    require(run['audit'] is None, 'The audit is already published')
    sealed, plan = run['sealed'], run['audit_plan']
    require(sealed is not None, 'Seal the decisions before the audit is published')
    kept = folder / 'readings.csv'
    readings = kept.read_bytes().decode('utf-8') if kept.is_file() else ''
    require(
        sha256(readings.encode('utf-8')).hexdigest() == sealed['readings_sha256'],
        'The decisions in the run folder are not the sealed ones. Seal the same sheets again to restore them',
    )
    votes = read_readings(
        readings,
        candidates(d),
        selected(samples),
        plan['readers'],
        date.fromisoformat(sealed['sealed_on']),
        worksheet_dates(run),
    )
    result = audit_report(run['edition'], rows, samples, plan['readers'], votes, today.isoformat())
    require(result['complete'], 'The sealed decisions leave a row undecided')
    try:
        withheld = state(folder, 'withheld.json')
    except ValueError:
        withheld = None
    require(
        withheld is not None and digest(withheld) == run['withheld_sha256'],
        'The details held back are missing from the run folder or differ from their digest. '
        'Run record again with the same readers and the details file used before the first worksheet',
    )
    run = dict(run, audit=result, results_after_audit=detail(rows), withheld=withheld)
    run['status'] = status(run)
    text, path = public_ledger(rows, samples), run_path(run['edition'])
    # The audit is computed again from the decisions before anything is released.
    validate_run(d, run, text, readings)
    files = ((path.with_name('ledger.csv'), text), (path.with_name('readings.csv'), readings))
    require(
        all(not p.exists() or p.read_bytes().decode('utf-8') == t for p, t in files),
        'Another answer table or other decisions are already published',
    )
    # The record is replaced last. Until then it still says that the decisions are sealed and not counted.
    replace(*files, (path, as_json(run)))
    return run


def read_subset(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return {(r['database'], r['identifier']) for r in csv.DictReader(handle)}


GUARDED = ('worksheet', 'seal', 'publish')
NEXT = 'Run scripts/build.py, then commit and push. A mark protects only once others can see it.'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    make = commands.add_parser('prepare', help='Write neutral batches for both AI readers')
    make.add_argument('material', type=Path)
    make.add_argument('folder', type=Path)
    make.add_argument('--subset', type=Path, help='CSV of database and identifier for a trial run')
    join = commands.add_parser('combine', help='Check saved answers, write the private ledger and fix the audit samples')
    join.add_argument('material', type=Path)
    join.add_argument('folder', type=Path)
    join.add_argument('--subset', type=Path)
    grow = commands.add_parser('enlarge', help='Enlarge the exclusion sample before a worksheet is written')
    grow.add_argument('folder', type=Path)
    grow.add_argument('size', type=int, help='Records to draw from those both readers excluded')
    note = commands.add_parser('record', help='Write the public record of a completed AI reading')
    note.add_argument('folder', type=Path)
    note.add_argument('details', type=Path, help='JSON with the date, tool, models and prompt wrapper')
    note.add_argument('--readers', nargs='+', required=True, help='Codes of the people who will read the worksheet')
    sheet = commands.add_parser('worksheet', help='Write one blinded sheet for a planned reader and mark it in the record')
    sheet.add_argument('material', type=Path)
    sheet.add_argument('folder', type=Path)
    sheet.add_argument('output', type=Path)
    sheet.add_argument('--reviewer', required=True)
    count = commands.add_parser('progress', help='Count the rows that returned sheets leave undecided. Counts nothing else')
    count.add_argument('folder', type=Path)
    count.add_argument('sheets', nargs='+', type=Path)
    fix = commands.add_parser('seal', help='Fix the returned decisions in the public record before anything is counted')
    fix.add_argument('folder', type=Path)
    fix.add_argument('sheets', nargs='+', type=Path)
    release = commands.add_parser('publish', help='Count the sealed decisions and release the ledger, the decisions and the audit')
    release.add_argument('folder', type=Path)
    args = parser.parse_args()
    try:
        d = catalog()
        require(not d.get('focus_reading') or args.command in ('prepare', 'combine'),
                'The earlier audit plan has been retired. Use screening.py for the current reading list.')
        folder = private(args.folder)
        if args.command in GUARDED:
            held = committed()
            require(
                held is not None,
                'Git could not confirm that the repository is committed. Run this step in a git checkout of '
                'the repository, and clear any warning that git status prints there',
            )
            require(
                held,
                'Commit every change in the repository before this step. Each step starts from a committed '
                'state, so the public history shows the order of events. A file that git is told to assume '
                'unchanged or to skip counts as changed',
            )
        if args.command in ('prepare', 'combine', 'worksheet'):
            cache = read_cache(args.material, d)
        subset = read_subset(args.subset) if getattr(args, 'subset', None) else None
        if args.command == 'prepare':
            require(not folder.exists(), 'Choose a new local folder')
            plan = prepare(d, cache, folder, subset=subset)
            print(
                f'{plan["records"]} records, {len(plan["not_sent"])} without text. '
                f'Batches {({k: len(v) for k, v in plan["batches"].items()})}.'
            )
        elif args.command == 'combine':
            plan, labels, answers, pending = collect(folder)
            if pending:
                print('\n'.join(pending))
                parser.error(f'{len(pending)} batches still need a complete answer')
            rows = combine(cache, plan, labels, answers, subset, set(known_records(d)))
            write_ledger(folder / 'ledger.csv', rows)
            samples = drawn_samples(rows)
            save(folder / 'samples.json', samples)
            summary = summarize(rows)
            save(folder / 'summary.json', dict(results=summary, detail=detail(rows)))
            print(json.dumps(summary['by_route']), f'Audit sheet {len(selected(samples))} records.')
        elif args.command == 'enlarge':
            before, after = enlarge(d, folder, args.size)
            print(
                f'Exclusion sample {len(before["exclusion_sample"])} to {len(after["exclusion_sample"])}. '
                f'Audit sheet {len(selected(after))} records. Run record again before writing a worksheet.'
            )
        elif args.command == 'record':
            run = record(d, folder, load(args.details), args.readers)
            print(
                f'Recorded {run["results"]["by_route"]} for readers {run["audit_plan"]["readers"]}, '
                'with counts and digests only.'
            )
        elif args.command == 'worksheet':
            output = private(args.output)
            rows = issue(d, cache, folder, args.reviewer, output, date.today())
            print(f'Wrote {len(rows)} rows to {output}. No AI answer is shown. The record marks the worksheet. {NEXT}')
        elif args.command == 'progress':
            left = {k: v for k, v in progress(d, folder, args.sheets, date.today()).items() if v}
            if left:
                print(f'Rows still undecided: {left}. Nothing is counted before the decisions are sealed.')
            else:
                print('Every row is decided and nothing has been counted. Seal the decisions with the seal command.')
        elif args.command == 'seal':
            run = seal(d, folder, args.sheets, date.today())
            print(
                f'Sealed the decisions of {run["sealed"]["reviewers"]} on {run["sealed"]["sealed_on"]}. '
                f'Nothing has been counted. {NEXT} Then publish.'
            )
        else:
            run = publish(d, folder, date.today())
            print(f'{run["status"]} Lowest plausible share kept {run["audit"]["recall_lower_bound"]}. {NEXT}')
    except (ValueError, OSError, KeyError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
