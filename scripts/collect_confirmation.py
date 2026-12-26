"""Make a text-free archive of the confirmation readings from original private files."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

import agent_review as agent
from catalog import ROOT, catalog, require
import confirmation as c
from materials import private
import recheck_report as prior
from review_results import read, subset
import screening as s


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def comparison(pair):
    x, y = pair
    fields = [k for k in c.QUESTIONS if x[k] != y[k]]
    if not fields:
        return None
    opinions = [' '.join(v[k] + v[k + '_lines'].replace('|', ',') for k in c.QUESTIONS) for v in pair]
    return {
        'fields': fields,
        'opinions': sorted(opinions, key=lambda text: agent.digest(['confirm-resolution-1', text])),
    }


def vote(path, source, order, reviewer, fields, questions=c.QUESTIONS):
    form = json.loads(path.read_text(encoding='utf-8'))
    require(
        set(form) == {'file', 'number', 'sha256', 'judgments', 'submitted'}
        and form['number'] == order
        and form['file'] == source['file']
        and form['sha256'] == source['sha256']
        and list(form['judgments']) == list(fields),
        'Mismatched confirmation form',
    )
    row = dict(
        **subset(source, c.KEY),
        reviewer=reviewer,
        position=str(order),
        sha256=form['sha256'],
        submitted_utc=form['submitted'],
    )
    for f in questions:
        value = form['judgments'].get(f, {})
        if f in fields:
            require(
                set(value) == {'code', 'lines'}
                and isinstance(value['code'], str)
                and isinstance(value['lines'], list)
                and all(type(x) is int for x in value['lines']),
                'Invalid form evidence',
            )
        row[f] = value.get('code', '')
        row[f + '_lines'] = '|'.join(map(str, value.get('lines', [])))
    return row


def numeric_flags(source, lines):
    """Check every numeric-status annotation shown to the readers against the separate archive."""
    registry = {r['identifier']: r for r in read(c.trials.BASE / 'index.csv', c.trials.INDEX)}
    for line in lines:
        if line['section'] != 'Results table':
            continue
        key = s.record_key(line)
        r = registry[key[1]]
        file = source / 'texts' / prior.filename(key)
        value = file.read_text(encoding='utf-8').splitlines()[int(line['line']) - 1]
        ordinal = line['pointer'][7:]
        if ordinal == '0':
            tag = f'Posted outcomes in current record: {r["outcomes"]}. With at least one numeric measurement: {r["with_measurements"]}.'
        else:
            presence = (
                'numeric result' if ordinal in c.split(r['measured_positions']) else 'no numeric result'
            )
            tag = f'Outcome {ordinal} has {presence}:'
        require(value.startswith(f'{line["line"]} Results table {tag}'), 'Changed registry summary')


def check_inputs(d, source, frame):
    current = read(source / 'packets.csv', (*c.KEY, 'file', *c.FILES[2:-1]))
    lines = read(source / 'lines.csv', c.POINTERS)
    numeric_flags(source, lines)
    packets = {}
    earlier = {s.record_key(r): r for r in d['assessment_files']}
    for row in current:
        k = s.record_key(row)
        require(k in frame and k not in packets and row['file'] == prior.filename(k), 'Unexpected packet')
        path = source / 'texts' / row['file']
        text = path.read_text(encoding='utf-8')
        numbered = text.splitlines()
        require(
            digest(path) == row['sha256']
            and str(len(text)) == row['characters']
            and str(len(numbered)) == row['lines']
            and all(line.startswith(f'{n} ') for n, line in enumerate(numbered, 1)),
            'Changed packet text',
        )
        if frame[k] == c.FURTHER:
            directory = source.parent / 'follow' / ('recheck' if k in earlier else 'fetch')
            with (directory / 'index.csv').open(encoding='utf-8', newline='') as stream:
                (original,) = [r for r in csv.DictReader(stream) if s.record_key(r) == k]
            require(
                original['file'] == row['file']
                and digest(directory / row['file']) == row['raw_sha256'] == original['sha256']
                and row['retrieved_utc'] == original['retrieved_utc'],
                'New source changed',
            )
        else:
            original = earlier[k]
        row['raw_passages'] = original['passages']
        packets[k] = row
    require(
        packets.keys() == frame.keys() and len({r['file'] for r in current}) == len(current),
        'Missing or repeated packet',
    )
    return current, lines, packets


def collect(d, source, folder, counts=False):
    if counts:
        import denominators as stage
    else:
        stage = c
    frame = stage.selection(d)
    current, lines, packets = check_inputs(d, source, frame)
    seats = 3 if counts else 9
    prefix = 'N' if counts else 'Q'
    size = 418 if counts else 190
    resolution = stage.RESOLUTION if counts else 'confirm-resolution-1'
    roster = []
    expected = stage.assignments(frame)
    ballots = []
    pairs = {k: [] for k in frame}
    protocol = 'docs/denominator-review.md' if counts else 'docs/confirmation.md'
    for i in range(1, seats + 1):
        group = source / f'{prefix}{i}'
        name = f'AI-{prefix}{i}'
        seat, block = divmod(i - 1, 1 if counts else 4)
        roster.append(
            dict(
                code=name,
                seat='adjudication' if i == seats else str(seat + 1),
                block='' if i == seats else str(block + 1),
                provider='OpenAI',
                model='gpt-6.3-astra',
                instructions=protocol,
                first_used='2026-12-26',
            )
        )
        if i == seats:
            compare = stage.comparison if counts else comparison
            cases = {k: x for k, pair in pairs.items() if (x := compare(pair))}
            ordered = sorted(cases, key=lambda k: agent.digest([resolution, prior.filename(k)]))
        else:
            ordered = sorted(
                (k for k in frame if expected[k, seat + 1][0] == name),
                key=lambda k: int(expected[k, seat + 1][1]),
            )
        names = (group / 'files.txt').read_text(encoding='utf-8').splitlines()
        require(names == [prior.filename(k) for k in ordered], 'Incorrect assignment file')
        ids = {Path(n).with_suffix('.json').name for n in names}
        for part in ['votes', 'cases'] if i == seats else ['votes']:
            require(ids == {p.name for p in (group / part).glob('*.json')}, 'Missing or extra ' + part)
        for j, k in enumerate(ordered, 1):
            filename = Path(prior.filename(k)).with_suffix('.json')
            if i == seats:
                require(
                    json.loads((group / 'cases' / filename).read_text(encoding='utf-8')) == cases[k],
                    'Incorrect anonymous pair',
                )
            answer = vote(
                group / 'votes' / filename,
                packets[k],
                j,
                name,
                cases[k]['fields'] if i == seats else stage.QUESTIONS,
                stage.QUESTIONS,
            )
            ballots.append(answer)
            if i < seats:
                pairs[k].append(answer)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    for file, header, rows in [
        ('packets', c.FILES, [subset(r, c.FILES) for r in current]),
        ('lines', c.POINTERS, lines),
        ('reviewers', c.PEOPLE, roster),
        ('readings', stage.HEADER, ballots),
    ]:
        (folder / (file + '.csv')).write_text(s.as_csv(header, rows), encoding='utf-8')
    plan = dict(
        protocol=protocol,
        sha256=digest(ROOT / protocol),
        primary=358 if counts else 754,
        diagnostic=60 if counts else 6,
        per_block=size,
        inputs={key: digest(folder / key) for key in ['packets.csv', 'lines.csv']},
    )
    (folder / 'plan.json').write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')
    results = stage.published(d, folder, history=c.BASE.parent.parent)
    print('Recorded', len(ballots), 'readings for', len(results), 'source records')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--counts', action='store_true', help='Validate the participant count audit')
    args = parser.parse_args()
    collect(catalog(), private(args.source), private(args.out), args.counts)
