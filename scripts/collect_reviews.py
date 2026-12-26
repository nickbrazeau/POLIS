#!/usr/bin/env python3
"""Validate private evidence and independent forms and stage the public, quotation-free review files."""

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

import agent_review as a
from catalog import catalog, require
from materials import private
import review_results as result
import screening as screen


def checked_evidence(folder):
    with (folder / 'index.csv').open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    for meta in rows:
        key = screen.record_key(meta)
        token = re.sub('[^A-Za-z0-9]+', '-', ' '.join(key)).strip('-').lower()
        require(meta['file'] == token + '.txt', f'Incorrect evidence name for {key}')
        path = folder / meta['file']
        raw = path.read_bytes()
        require(sha256(raw).hexdigest() == meta['sha256'], f'Changed evidence for {key}')
        source = raw.decode('utf-8')
        head = source.partition('\n\n')[0]
        require(
            head.startswith('RECORD ' + ' '.join(key) + '\n')
            and '\nEvidence level: ' + meta['basis'] in head
            and len(source) == int(meta['characters']),
            f'Incorrect evidence index at {key}',
        )
        passages = a.read_file(path)
        require(
            set(passages) == {'header', 'title', *(f'P{i + 1}' for i in range(int(meta['passages'])))}
            and meta['shown'] == meta['passages'],
            f'Passages do not match the index at {key}',
        )
        yield token, meta, passages


def time_of(path):
    # The private source format records submission by the saved file timestamp.
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)


def original_seats(folder, tokens, queue):
    """Preserve each valid submission, even when its outcome is unexpected."""
    originals = {k: {} for k in tokens}
    for codes in a.READERS:
        code = codes[0]
        seat = folder / code
        stopped_file = seat / 'stopped.json'
        stops = json.loads(stopped_file.read_text(encoding='utf-8')) if stopped_file.exists() else {}
        require(
            set(stops) <= set(tokens) and set(stops.values()) <= {'safeguard', 'no answer'},
            'Invalid stop history',
        )
        for batch in sorted(seat.glob('batch-*.json')):
            assigned = json.loads(batch.read_text(encoding='utf-8'))
            answer = batch.with_name(batch.name.replace('batch-', 'answer-'))
            entries = a.answers(answer) if answer.exists() else []
            responses = {r['key']: r for r in entries}
            require(
                len(entries) == len(responses)
                and responses.keys() <= set(assigned)
                and not set(stops).intersection(responses),
                f'Invalid answer membership at {batch.name}',
            )
            for token in assigned:
                require(token in tokens and code not in originals[token], f'Wrong assignment {token} {code}')
                if token not in responses:
                    item = (stops.get(token, 'interrupted'), None, None)
                else:
                    row = responses[token]
                    bad = a.problems(row, tokens[token][1])
                    if row['reason'] == 'duplicate' and not a.copy_of(row['duplicate_of'], queue):
                        bad.append('Missing or ambiguous duplicate')
                    item = ('recheck', None, None) if bad else ('retained', row, time_of(answer))
                originals[token][code] = item
    require(all(len(v) == 2 for v in originals.values()), 'Incomplete original assignments')
    return originals


def bundles(original, continuation, queue):
    seen = set()
    for wave in ('wave0', 'wave1', 'wave2', 'vaccine-other', 'vaccine-articles'):
        first = wave.startswith('wave')
        folder = original / wave / 'evidence' if first else continuation / wave
        if not folder.is_dir() and not first:
            continue
        provided = list(checked_evidence(folder))
        tokens = {k: (meta, text) for k, meta, text in provided}
        require(len(tokens) == len(provided) and not seen.intersection(tokens), 'Duplicate evidence file')
        seen.update(tokens)
        seats = original_seats(folder.parent, tokens, queue) if first else {}
        for k, (meta, text) in tokens.items():
            require(
                queue.get(screen.record_key(meta), {}).get('stage') == 'full',
                f'Evidence not assigned to full review at {k}',
            )
            previous = seats[k] if first else {c[0]: ('second round', None, None) for c in a.READERS}
            yield k, meta, text, previous


def pointer(row, passages, level):
    """Publish bounded source locations. Arbitrary section headings can contain unpublished detail."""
    parts = []
    for proof in row['evidence']:
        part = proof['passage']
        if part in ('title', 'header'):
            parts.append(part.title())
            continue
        require(re.fullmatch('P[1-9][0-9]*', part), 'Unexpected evidence passage')
        label = passages[part][0].lower()
        name = next(
            (
                v
                for token, v in (
                    ('abstract', 'Abstract'),
                    ('table', 'Table'),
                    ('figure', 'Figure'),
                    ('data avail', 'Data'),
                    ('methods', 'Methods'),
                    ('results', 'Results'),
                    ('discussion', 'Discussion'),
                    ('conclusion', 'Conclusions'),
                    ('summary', 'Summary'),
                )
                if token in label
            ),
            'Registry'
            if level == 'registry record'
            else 'Repository'
            if level == 'repository record'
            else 'Text',
        )
        parts.append(f'{name} ({part})')
    return '; '.join(dict.fromkeys(parts)) or f'Whole file, {level}'


def identifiers(field, values, evidence):
    out = set()
    for value in values:
        text = re.sub('^EudraCT +', '', str(value).strip(), flags=re.I)
        text = text.lower() if text.startswith('10.') else text.upper()
        if result.PATTERNS[field].fullmatch(text) and re.search(
            r'(?<![a-z0-9])' + re.escape(text) + r'(?![a-z0-9])', evidence, re.I
        ):
            out.add(text)
    return sorted(out)


def public_facts(row, passages):
    if row['decision'] != 'include':
        return result.empty_facts()
    body = '\n'.join(' '.join(v) for v in passages.values())
    facts = {}
    for field in result.FACTS:
        value = row[field]
        if field in result.PATTERNS:
            value = identifiers(field, value, body)
        if field in a.NAMED:
            value = '|'.join(sorted(set(value)))
        facts[field] = str(value or '')
    return facts


def later_vote(continuation, role, token, passages):
    path = continuation / role / 'votes' / (token + '.json')
    if not path.is_file():
        return None
    row = json.loads(path.read_text(encoding='utf-8'))
    require(row['key'] == token and not a.problems(row, passages), f'Invalid reading {token} by {role}')
    return row, time_of(path)


def usable(token, meta, passages, seats, continuation, queue, cautions):
    codes, answers, times = [], [], []
    for seat in a.READERS:
        gap, row, written = seats[seat[0]]
        replacement = later_vote(continuation, seat[1][3:], token, passages)
        if gap == 'retained':
            require(not replacement, f'Unexpected replacement {token}')
            code = seat[0]
        else:
            if replacement is None:
                return None
            row, written = replacement
            code = seat[1]
        codes.append(code)
        answers.append(row)
        times.append(written)
    points = a.open_points(*answers)
    judgement = later_vote(continuation, 'J1', token, passages)
    if points:
        if judgement is None:
            return None
        case = continuation / 'J1/cases' / (token + '.json')
        require(
            json.loads(case.read_text(encoding='utf-8')) == a.case(token, *answers),
            f'Adjudication based on stale answers at {token}',
        )
        codes.append(a.THIRD)
        answers.append(judgement[0])
        times.append(judgement[1])
    else:
        require(not judgement, f'Unnecessary adjudication at {token}')
    public = []
    for i, (code, answer, stamp) in enumerate(zip(codes, answers, times)):
        role = 'reviewer' if i < 2 else 'adjudicator'
        task = 'reading' if i < 2 else 'eligibility' if points == ['decision'] else 'extraction'
        ballot = a.ballot(answer, code, role, meta, passages, stamp, queue)
        ballot['locator'] = pointer(answer, passages, meta['basis'])
        public.append({**ballot, 'task': task, **public_facts(answer, passages)})
    extra = [k for k in result.PATTERNS if k in points and public[0][k] == public[1][k]]
    header = passages['header'][1]
    article = re.search(r'^Full text: (PMC[0-9]+)\b', header, re.M)
    basis = meta['basis']
    if basis == 'full text':
        basis = 'article excerpts' if '\nPassages shown:' in header else 'article text'
    linked = any(re.match(r'^(?:GSE|E-MTAB-|NCT)\d+\b', heading) for heading, _ in passages.values())
    file = {
        **result.subset(meta, (*result.KEY, 'passages', 'characters', 'sha256', 'retrieved_utc')),
        'level': basis,
        'article_id': article[1] if article else '',
        'linked_material': 'yes' if linked else 'no',
        'round': '2' if seats['AI-E1'][0] == 'second round' else '1',
        'seat_1': seats['AI-E1'][0],
        'seat_2': seats['AI-E2'][0],
        'settle': '|'.join(points),
        'other_id_differences': '|'.join(extra),
        'caution': 'yes' if token in cautions else 'no',
    }
    return file, public


def collect(d, original, continuation, *, partial=False):
    queue = {screen.record_key(r): r for r in screen.reconcile(d, [])[0]}
    flag_file = continuation / 'J1/flags.txt'
    cautions = {x.split()[0] for x in flag_file.read_text(encoding='utf-8').splitlines() if x.strip()}
    files, votes, assigned = [], [], set()
    for token, meta, passages, seats in bundles(original, continuation, queue):
        assigned.add(token)
        item = usable(token, meta, passages, seats, continuation, queue, cautions)
        if item:
            files.append(item[0])
            votes.extend(item[1])
        elif not partial:
            raise ValueError(f'Missing review at {token}')
    require(cautions <= assigned, 'Unassigned caution')
    if not partial:
        for role in ('R1', 'R2', 'J1'):
            require(
                {p.stem for p in (continuation / role / 'votes').glob('*.json')} <= assigned,
                f'Unexpected {role} answer',
            )
    return files, votes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original', type=Path)
    parser.add_argument('continuation', type=Path)
    parser.add_argument('output', type=Path, help='New, private staging directory')
    parser.add_argument(
        '--partial', action='store_true', help='Validate complete cases only. Do not stage a release.'
    )
    args = parser.parse_args()
    d = catalog()
    files, votes = collect(d, private(args.original), private(args.continuation), partial=args.partial)
    ballots, rows = result.reconcile(d, files, votes, partial=args.partial)
    print(len(files), 'complete records,', len(votes), 'readings,', len(ballots), 'eligibility votes')
    print('Outcomes', dict(Counter(r['outcome'] for r in rows)))
    print('Extraction', dict(Counter(r['extraction'] for r in rows if r['extraction'])))
    if not args.partial:
        folder = private(args.output)
        folder.mkdir(parents=True, exist_ok=False)
        for name, fields, values in [
            ('files', result.FILE, files),
            ('readings', result.ENTRY, votes),
            ('decisions', screen.FIELDS, ballots),
            ('assessments', result.RESULT, rows),
        ]:
            p = folder / (name + '.csv')
            p.write_text(screen.as_csv(fields, values), encoding='utf-8')
            require(result.read(p, fields) == values, f'Changed values in {name}')


if __name__ == '__main__':
    main()
