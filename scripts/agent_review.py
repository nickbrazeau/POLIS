#!/usr/bin/env python3
"""Assign records to AI reviewers, check their answers against the evidence and settle the votes.

Evidence, answers and quotations stay in .work/. Only decisions, facts and section names become public.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

from catalog import ROOT, require
from materials import private
from screening import FIELDS as VOTE
from screening import REASONS

INSTRUCTIONS = ROOT / 'docs/agent-review-instructions.md'
SEED = 'POLIS-agent-review-v1'
DECISIONS = ('include', 'exclude', 'unavailable', 'unclear')
INFECTION = ('infection', 'vaccine_then_infection')
CHOICES = {
    'decision': DECISIONS,
    'reason': ('', *REASONS),
    'pathway': (*INFECTION, 'vaccine', 'none', 'unclear'),
    'virus': ('', 'H1N1', 'H3N2', 'H1N1_and_H3N2', 'other_A', 'A_unknown', 'B', 'A_and_B', 'unclear'),
    'wild_type': ('', 'stated', 'weakened', 'not_stated'),
    'vaccine': ('', 'seasonal_inactivated', 'seasonal_live', 'pandemic_or_avian', 'other_candidate', 'several'),
    'assignment': ('randomized', 'not_randomized', 'single_group', 'not_stated'),
    'repeated': ('yes', 'no', 'not_stated'),
    'profile_repeated': ('', 'yes', 'single', 'not_stated'),
    'data_access': ('open', 'controlled', 'on_request', 'none', 'not_stated'),
}
PROFILES = (
    'transcriptome',
    'single_cell',
    'repertoire',
    'epigenome',
    'proteome',
    'metabolome',
    'cytometry',
    'antibody_array',
)
MEASURES = (*PROFILES, 'antibody', 'cytokines', 'cells', 'clinical', 'other_host')
SPECIMENS = tuple('blood serum_or_plasma cells nasal lower_airway tissue urine stool none other'.split())
NUMBERS = ('exposed', 'measured', 'visits')
WORDS = {'strain': 12, 'times': 16, 'parent': 20, 'why': 40}
LISTS = ('measures', 'specimens', 'registrations', 'accessions', 'evidence')
TEXTS = ('key', 'duplicate_of', *WORDS)
FIELDS = {*CHOICES, *NUMBERS, *LISTS, *TEXTS}
READERS, THIRD = (('AI-E1', 'AI-R1'), ('AI-E2', 'AI-R2')), 'AI-J1'
# The public tables rest on these facts. A third agent settles them when the two readers of an included record differ.
FACTS = (
    'pathway',
    'virus',
    'vaccine',
    'assignment',
    'exposed',
    'measured',
    'visits',
    'profile_repeated',
    'data_access',
)
NAMED = ('measures', 'specimens', 'registrations', 'accessions')


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def plain(text):
    """Compare words only. Typography, spacing and case differ between a source and a quotation."""
    text = unicodedata.normalize('NFKD', text).casefold()
    return ' '.join(re.findall(r'[a-z0-9]+', text))


def read_file(path):
    """Header, title and numbered passages of one evidence file."""
    text = Path(path).read_text(encoding='utf-8')
    head, _, body = text.partition('\n\n')
    title = next(line[7:] for line in head.splitlines() if line.startswith('Title: '))
    found = {'title': ('Title', title), 'header': ('Header', head)}
    for part in re.split(r'\n\n(?=\[P\d+\] )', body.strip()):
        match = re.match(r'\[(P\d+)\] (.*?): (.*)', part, re.S)
        if match:
            found[match[1]] = (match[2], match[3])
    return found


def problems(row, passages):
    """Everything in one answer that does not follow the form, contradicts itself or cannot be found."""
    if not isinstance(row, dict):
        return ['The answer is not an object']
    if set(row) != FIELDS:
        return [f'Fields missing: {sorted(FIELDS - set(row))}. Unknown: {sorted(set(row) - FIELDS)}']
    out = [f'{k} cannot be {row[k]!r}' for k, allowed in CHOICES.items() if row[k] not in allowed]
    out += [f'{k} must be text' for k in TEXTS if not isinstance(row[k], str)]
    out += [f'{k} must be a whole number' for k in NUMBERS if type(row[k]) is not int or row[k] < 0]
    out += [f'{k} must be a list' for k in LISTS if not isinstance(row[k], list)]
    if out:
        return out
    out += [f'{k} is longer than {n} words' for k, n in WORDS.items() if len(row[k].split()) > n]
    for key, allowed in (('measures', MEASURES), ('specimens', SPECIMENS)):
        if not set(row[key]) <= set(allowed):
            out.append(f'Unknown {key}: {sorted(set(row[key]) - set(allowed))}')
    decision, reason, path = row['decision'], row['reason'], row['pathway']
    if (decision == 'exclude') != bool(reason):
        out.append('Give a reason for an exclusion and none for any other decision')
    if (reason == 'duplicate') != bool(row['duplicate_of']):
        out.append('duplicate_of belongs to the reason duplicate')
    if (path in INFECTION) != bool(row['virus']) or (path in INFECTION) != bool(row['wild_type']):
        out.append('virus and wild_type belong to a deliberate infection')
    if path in ('vaccine', 'vaccine_then_infection') and not row['vaccine']:
        out.append('Name the type of vaccine')
    if path in ('infection', 'none') and row['vaccine']:
        out.append('This pathway has no vaccine')
    if bool(set(row['measures']) & set(PROFILES)) != bool(row['profile_repeated']):
        out.append('profile_repeated belongs to the first eight measures')
    if decision == 'include':
        if path in ('none', 'unclear') or row['repeated'] != 'yes' or not row['measures']:
            out.append('An inclusion needs an assigned exposure and a repeated host response')
        if path == 'infection' and row['virus'] in ('B', 'other_A'):
            out.append('An infection with this virus does not qualify')
        if path == 'infection' and row['wild_type'] == 'weakened':
            out.append('A weakened virus given to people is a vaccine')
    if row['measured'] and row['exposed'] and row['measured'] > row['exposed']:
        out.append('measured is larger than exposed')
    if row['visits'] == 1 and row['repeated'] == 'yes':
        out.append('A repeated response needs at least two visits')
    short = len(passages) == 2 and len(passages['title'][1].split()) < 4
    need = 2 if decision == 'include' else 0 if short and decision == 'unavailable' else 1
    if len(row['evidence']) < need or len(row['evidence']) > 4:
        out.append(f'Give {max(need, 1)} to 4 quotations')
    for item in row['evidence']:
        if not isinstance(item, dict) or set(item) != {'passage', 'quote'}:
            out.append('Each quotation needs passage and quote')
            continue
        name, quote = str(item['passage']), str(item['quote'])
        if name not in passages:
            out.append(f'No passage {name}')
        elif not 4 <= len(quote.split()) <= 25 or not plain(quote):
            out.append(f'Quote 4 to 25 words from {name}')
        elif f' {plain(quote)} ' not in f' {plain(passages[name][1])} ':
            where = [k for k, v in passages.items() if plain(quote) in plain(v[1])]
            out.append(f'Not found in {name}: {quote!r}' + (f'. It stands in {where[0]}' if where else ''))
    source = plain(' '.join(v[1] for v in passages.values()))
    own = plain(row['why']).split()
    if not own:
        out.append('Say why in your own words')
    if any(' '.join(own[i : i + 9]) in source for i in range(len(own) - 8)):
        out.append('why repeats nine or more words from the file. Use your own words')
    return out


def answers(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    rows = data['records'] if isinstance(data, dict) else data
    require(isinstance(rows, list), 'Give a list of records')
    return rows


def check(path, evidence, expected):
    """All problems in one answer file, by record."""
    rows = answers(path)
    keys = [r.get('key') if isinstance(r, dict) else None for r in rows]
    found = {}
    if sorted(map(str, keys)) != sorted(expected):
        found['batch'] = [f'Expected exactly these keys: {sorted(expected)}']
    for row in rows:
        key = row.get('key') if isinstance(row, dict) else None
        if key in expected:
            bad = problems(row, read_file(evidence / f'{key}.txt'))
            if bad:
                found[key] = bad
    return found


def assign(sizes, reader, records=12, characters=120000):
    """A fixed order for each reader, so that the two never see the same batch. A long file fills a batch sooner."""
    batches, room = [], 0
    for key in sorted(sizes, key=lambda k: digest([SEED, reader, k])):
        if not batches or len(batches[-1]) == records or sizes[key] > room:
            batches.append([])
            room = characters
        batches[-1].append(key)
        room -= sizes[key]
    return batches


def outcome(row):
    return row['decision'], row['reason'], plain(row['duplicate_of'])


def same(a, b):
    """Order, case and typography do not count as a difference."""
    if isinstance(a, list):
        return {plain(str(x)) for x in a} == {plain(str(x)) for x in b}
    return plain(str(a)) == plain(str(b))


def differing(a, b):
    return [f for f in (*FACTS, 'wild_type', *NAMED) if not same(a[f], b[f])]


def open_points(a, b):
    """What a third agent has to settle. Facts matter only for a record that both include."""
    if outcome(a) != outcome(b):
        return ['decision']
    return differing(a, b) if a['decision'] == 'include' else []


def case(key, a, b):
    """Both answers without names. Their order follows from their content, so it reveals no reader."""
    return dict(key=key, settle=open_points(a, b), answers=sorted((a, b), key=lambda r: digest([SEED, 'case', r])))


def copy_of(text, queue):
    """The queue record that an answer names as the retained copy, or nothing."""
    words = {w.strip('.,;:()').casefold() for w in text.split()}
    found = [k for k in queue if k[1].casefold() in words]
    named = [k for k in found if k[0].casefold() in text.casefold()]
    matches = named or found
    return matches[0] if len(matches) == 1 else None


def section(name, passage):
    """Public pointer to a passage: its heading and number. Never its text."""
    name = ' '.join(re.sub(r'<[^>]*>|[\[\]()|]', ' ', name).split()).lstrip('=+-@ ')
    if len(name) > 70:
        name = name[:70].rsplit(' ', 1)[0] + ' …'
    return f'{name} ({passage})' if re.fullmatch(r'P\d+', passage) else name


def locator(row, passages, level):
    parts = [
        section(passages[e['passage']][0], e['passage'])
        for e in row['evidence']
    ]
    return '; '.join(dict.fromkeys(parts)) or f'Whole file, {level}'


def ballot(row, code, role, record, passages, written, queue):
    """One public vote. It carries no quotation."""
    other = copy_of(row['duplicate_of'], queue) if row['reason'] == 'duplicate' else None
    require(row['reason'] != 'duplicate' or other, f'{row["key"]} names a copy outside the queue: {row["duplicate_of"]}')
    return dict(
        zip(
            VOTE,
            (
                record['database'],
                record['identifier'],
                'full',
                role,
                code,
                row['decision'],
                row['reason'],
                *(other or ('', '')),
                queue[record_key(record)]['url'],
                locator(row, passages, record['basis']),
                written.date().isoformat(),
            ),
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    plan = commands.add_parser('assign', help='Write the batches for one reader')
    plan.add_argument('evidence', type=Path)
    plan.add_argument('folder', type=Path)
    plan.add_argument('--reader', required=True)
    plan.add_argument('--records', type=int, default=12, help='Most records in one batch')
    test = commands.add_parser('check', help='Check one answer file against the evidence')
    test.add_argument('evidence', type=Path)
    test.add_argument('batch', type=Path, help='batch-NNN.json. The answer is answer-NNN.json beside it')
    args = parser.parse_args()
    evidence = private(args.evidence)
    if args.command == 'assign':
        folder = private(args.folder) / args.reader
        folder.mkdir(parents=True, exist_ok=False)
        sizes = {p.stem: p.stat().st_size for p in evidence.glob('*.txt')}
        batches = assign(sizes, args.reader, args.records)
        for number, keys in enumerate(batches, 1):
            (folder / f'batch-{number:03d}.json').write_text(json.dumps(keys, indent=1), encoding='utf-8')
        print(f'{len(batches)} batches for {args.reader}')
        return 0
    batch = private(args.batch)
    try:
        found = check(batch.with_name(batch.name.replace('batch', 'answer')), evidence, json.loads(batch.read_text()))
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    for key, bad in found.items():
        print(key, *bad, sep='\n  - ')
    print(f'{len(found)} records with problems' if found else 'No problems found')
    return int(bool(found))


if __name__ == '__main__':
    raise SystemExit(main())
