"""Validate the private follow-up evidence, two masked assignments and anonymous adjudications."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import agent_review as a
from catalog import catalog, require
from materials import private, read_cache
import recheck_report as report
from review_results import KEY, read, subset
import screening as s
import title_audit as title

META = (*KEY, 'file', 'basis', 'passages', 'shown', 'characters', 'sha256', 'retrieved_utc')
PRIVATE = ('decision', 'reason', 'why', 'duplicate_of', 'evidence')


def check_file(p, meta, url):
    text = p.read_text(encoding='utf-8')
    require(
        len(text) == int(meta['characters'])
        and sha256(p.read_bytes()).hexdigest() == meta['sha256']
        and text.startswith(f'RECORD {meta["database"]} {meta["identifier"]}\nSource: {url}\n')
        and f'\nEvidence level: {meta["basis"]}\n' in text,
        f'Evidence mismatch for {p.name}',
    )
    passages = a.read_file(p)
    require(
        meta['shown'] == meta['passages']
        and set(passages) == {'header', 'title'} | {f'P{i + 1}' for i in range(int(meta['shown']))},
        f'Missing passage for {p.name}',
    )
    return passages


def check_answer(v, meta, passages):
    require(
        set(v) == {'file', 'sha256', 'stamp', *PRIVATE}
        and v['file'] == meta['file']
        and v['sha256'] == meta['sha256']
        and 1 <= len(v['why'].split()) <= 40
        and 1 <= len(v['evidence']) <= 4
        and bool(v['duplicate_of']) == (v['reason'] == 'duplicate'),
        f'Invalid private form for {meta["file"]}',
    )
    for item in v['evidence']:
        loc = item['passage']
        phrase = a.plain(item['quote'])
        require(
            loc in passages
            and loc != 'header'
            and 4 <= len(item['quote'].split()) <= 25
            and phrase
            and ' ' + phrase + ' ' in ' ' + a.plain(passages[loc][1]) + ' ',
            f'Unverified supporting passage for {meta["file"]}',
        )
    return '|'.join(dict.fromkeys(x['passage'] for x in v['evidence']))


def anonymous(votes):
    return sorted([subset(v, PRIVATE) for v in votes], key=lambda v: a.digest(['follow-eligibility-1', v]))


def records(d, cache, root):
    original = read_cache(
        cache, {**d, 'snapshot': {**d['snapshot'], 'version': d['snapshot']['search_version']}}
    )
    frame = report.selected(d, read(title.BASE / 'readings.csv', title.VOTES))
    queue = s.candidates(d)
    packets = {}
    files = []
    votes = []
    for group, folder, input_file in zip(
        report.GROUPS, ('fetch', 'recheck'), ('packets.csv', 'extra-packets.csv')
    ):
        batch = read(root / input_file, (*META, 'raw_sha256', 'original_utc'))
        indices = read(root / folder / 'index.csv', META)
        raw = {s.record_key(x): x for x in indices}
        require(
            {s.record_key(x) for x in batch}
            == raw.keys()
            == {k for k, x in frame.items() if x['selection'] == group}
            and len(batch) == len(raw) == len(indices),
            'Private manifest coverage differs',
        )
        for r in batch:
            k = s.record_key(r)
            name = report.filename(k)
            url = queue[k]['url']
            require(
                name == r['file'] == raw[k]['file']
                and name not in packets
                and r['raw_sha256'] == raw[k]['sha256']
                and r['retrieved_utc'] == raw[k]['retrieved_utc']
                and r['original_utc'] == original[k]['retrieved_utc'],
                f'Unmatched private source at {k}',
            )
            check_file(root / folder / name, raw[k], url)
            packets[name] = (r, check_file(root / 'texts' / name, r, url))
            files.append(subset(r, report.FILES))
    require({p.name for p in (root / 'texts').glob('*.txt')} == packets.keys(), 'Unexpected text assignment')
    answers = {name: [] for name in packets}
    for code, role in zip(report.CODES, report.ROLES):
        seat = root / code[3:]
        order = (seat / 'files.txt').read_text().splitlines()
        filenames = {Path(x).with_suffix('.json').name for x in order}
        expected = set(packets)
        if role == 'adjudicator':
            expected = {
                name
                for name, pair in answers.items()
                if any(pair[0][k] != pair[1][k] for k in ('decision', 'reason', 'duplicate_of'))
            }
            require(
                {p.name for p in (seat / 'cases').glob('*.json')} == filenames,
                'Missing or extra anonymized case',
            )
        require(
            len(order) == len(expected)
            and set(order) == expected
            and {p.name for p in (seat / 'votes').glob('*.json')} == filenames,
            f'Wrong assignment for {code}',
        )
        for i, name in enumerate(order, 1):
            r, passages = packets[name]
            k = s.record_key(r)
            fn = Path(name).with_suffix('.json')
            v = json.loads((seat / 'votes' / fn).read_text(encoding='utf-8'))
            loc = check_answer(v, r, passages)
            if role == 'adjudicator':
                require(
                    json.loads((seat / 'cases' / fn).read_text(encoding='utf-8')) == anonymous(answers[name]),
                    f'Adjudication inputs changed for {k}',
                )
            answers[name].append(v)
            copy = a.copy_of(v['duplicate_of'], queue) if v['duplicate_of'] else ('', '')
            require(copy and copy != k, f'Missing or ambiguous duplicate for {k}')
            votes.append(
                dict(
                    **subset(r, KEY),
                    reviewer=code,
                    stage='full',
                    role=role,
                    **subset(v, ('decision', 'reason', 'sha256')),
                    duplicate_database=copy[0],
                    duplicate_identifier=copy[1],
                    source_url=queue[k]['url'],
                    locator=loc,
                    decided_on=v['stamp'][:10],
                    submitted_utc=v['stamp'],
                    position=str(i),
                )
            )
    report.reconcile(frame, queue, files, votes, date.fromisoformat(d['snapshot']['reviewed_utc']))
    return sorted(files, key=s.record_key), sorted(votes, key=lambda v: (s.record_key(v), v['reviewer']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('cache', 'folder', 'output'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    out = private(args.output)
    require(not out.exists(), 'Select a new private output folder')
    files, votes = records(catalog(), private(args.cache), private(args.folder))
    out.mkdir(mode=0o700, parents=True)
    for fn, fields, rows in [('files.csv', report.FILES, files), ('readings.csv', report.READINGS, votes)]:
        p = out / fn
        p.write_text(s.as_csv(fields, rows), encoding='utf-8')
        require(read(p, fields) == rows, 'Public reading round trip failed')
    print(f'Validated {len(files)} evidence records and {len(votes)} follow-up readings.')


if __name__ == '__main__':
    main()
