"""Replay a separate title and summary check, without altering the original selection."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import calibration as ca
from catalog import DATA, ROOT, catalog, require
from materials import private, read_cache
from render import GENERATED, fmt, table
from review_results import KEY, read, subset
import screening as s

PLAN = DATA / 'review/history/2026-12-26.5/title-audit-plan.json'
BASE = DATA / 'review/history/2026-12-26.8/title'
INDEX = ('position', *KEY, 'digest', 'text')
ANSWERS = ('position', 'answer', 'locator')
VOTES = (*KEY, 'digest', 'text', 'position_1', 'answer_1', 'locator_1', 'position_2', 'answer_2', 'locator_2')
OUT = (
    *KEY,
    'url',
    'stratum',
    'original',
    'original_reason',
    'original_group',
    'archived_outcome',
    'archived_evidence',
    'evidence',
    'answer_1',
    'locator_1',
    'answer_2',
    'locator_2',
    'signal',
    'follow_up',
)
CODES = {
    'N': 'Nonhuman or laboratory only',
    'E': 'No study-assigned exposure',
    'I': 'Outside influenza scope',
    'L': 'No repeated host data',
    'R': 'No primary evidence',
    'P': 'Plausible',
    'U': 'Unsure',
}
MATERIAL = {'both': 'title and summary', 'title': 'title only', 'summary': 'summary only', 'none': 'none'}
SIGNALS = ('possible', 'uncertainty only', 'both exclude')
STRATA = {'random': 'Random', 'enriched': 'Enriched'}
STATISTICS = {
    'agreement': 'Overall agreement',
    'positive_agreement': 'Positive agreement',
    'negative_agreement': 'Negative agreement',
    'kappa': 'Cohen’s kappa',
}


def sha(content):
    return sha256(content).hexdigest()


def plan():
    p = json.loads(PLAN.read_text(encoding='utf-8'))
    require(
        p['instructions'] == 'docs/title-audit.md'
        and sha((ROOT / p['instructions']).read_bytes()) == p['sha256'],
        'Title audit instructions changed',
    )
    require(
        (p['records'], p['practice_size'], p['first_sample'], p['bootstrap'], p['seed'])
        == (3969, 100, 50, 2000, ca.SEED)
        and set(p['agents']) == {'AI-S1', 'AI-S2'},
        'Invalid audit plan',
    )
    return p


def assignment(sample, frame, n):
    return [*sample, *sorted(set(frame) - sample.keys(), key=lambda k: ca.digest([ca.SEED, 'S' + n, *k]))]


def check(code, locator, available):
    require(code in CODES and available in MATERIAL, 'Unknown title signal or material')
    if available == 'none':
        require((code, locator) == ('U', 'X'), 'Missing title and summary must stay uncertain')
    else:
        require(
            locator in {'title': {'T'}, 'summary': {'S'}, 'both': {'T', 'S', 'B'}}[available],
            'Unavailable title locator',
        )


def stage(d, source, folder):
    """Bind every private position to the frozen input before retaining a public code."""
    p = plan()
    old = {**d, 'snapshot': {**d['snapshot'], 'version': p['frame']}}
    cache = read_cache(source, old)
    sample = ca.select(old)
    practice = ca.prepare(old, cache)
    require(p['practice_id'] == practice[0]['round_id'], 'Original practice material changed')
    with source.with_name('practice.csv').open(encoding='utf-8-sig', newline='') as f:
        prior = list(csv.DictReader(f))
    require(
        len(prior) == len(sample)
        and all(
            s.record_key(r) == s.record_key(q)
            and all(r[k] == q[k] for k in (*s.CONTEXT, 'round_id', 'practice_only'))
            for r, q in zip(prior, practice)
        ),
        'Practice ordering or wording changed',
    )
    joined = {}
    for n in ('1', '2'):
        seat = folder / ('S' + n)
        pair = p['agents']['AI-S' + n]
        batch = (seat / 'batch.json').read_bytes()
        index = folder / ('S' + n + '.csv')
        require(
            sha(batch) == pair['material_sha256'] and sha(index.read_bytes()) == pair['index_sha256'],
            'Assignment changed',
        )
        reading = json.loads(batch)
        keys = assignment(sample, cache, n)
        labels = read(index, INDEX)
        answers = read(seat / 'answers.csv', ANSWERS)
        require(
            len(reading) == len(keys) == len(answers) == len(labels) == p['records'], 'Incomplete assignments'
        )
        for i, (k, item, pos, v) in enumerate(zip(keys, reading, labels, answers), 1):
            row = cache[k]
            digest = sha(json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode())
            material = (
                'both'
                if item['title'] and item['summary']
                else 'title'
                if item['title']
                else 'summary'
                if item['summary']
                else 'none'
            )
            require(
                item == dict(db=k[0], title=row['title'], summary=row['summary'])
                and v['position'] == pos['position'] == str(i)
                and k == s.record_key(pos)
                and (pos['digest'], pos['text']) == (digest, material),
                f'Wrong title assignment S{n} position {i}',
            )
            check(v['answer'], v['locator'], pos['text'])
            index_row = subset(pos, (*KEY, 'digest', 'text'))
            answer = joined.setdefault(k, index_row.copy())
            require(subset(answer, index_row) == index_row, 'Title readers saw different material')
            answer.update({field + '_' + n: v[field] for field in ANSWERS})
    return [joined[k] for k in sorted(joined)]


def compare(d, votes):
    p = plan()
    sample = ca.select(d)
    frame = {s.record_key(r): r for r in d['title_screen']}
    keys = s.candidates(d)
    pair = {s.record_key(r): r for r in votes}
    reviewed = {s.record_key(r): r for r in d['assessments']}
    require(
        reviewed.keys() == {k for k, r in frame.items() if r['result'] == 'advance'},
        'Missing or extra formal outcomes',
    )
    require(
        len(votes) == len(pair) == p['records'] and pair.keys() == frame.keys() == keys.keys(),
        'Incomplete or duplicate audit rows',
    )
    require(
        d['snapshot']['search_version'] == p['frame']
        and len(sample) == p['practice_size']
        and Counter(sample.values()) == {'random': 50, 'enriched': 50},
        'Title frame or practice sample differs',
    )
    for n in ('1', '2'):
        index = []
        for i, k in enumerate(assignment(sample, frame, n), 1):
            row = pair[k]
            where = row['position_' + n]
            check(row['answer_' + n], row['locator_' + n], row['text'])
            require(
                where == str(i)
                and MATERIAL[row['text']] == frame[k]['text']
                and re.fullmatch('[a-f0-9]{64}', row['digest']),
                f'Wrong title audit assignment S{n} at {k}',
            )
            index.append(dict(position=where, **subset(row, INDEX[1:])))
        require(
            sha(s.as_csv(INDEX, index).encode()) == p['agents']['AI-S' + n]['index_sha256'],
            'Source digest or assignment changed',
        )
    rows = []
    for k in sorted(frame):
        row = pair[k]
        prior = frame[k]
        answers = {row['answer_1'], row['answer_2']}
        flag = SIGNALS[0] if 'P' in answers else SIGNALS[1] if 'U' in answers else SIGNALS[2]
        follow = prior['result'] == 'exclude' and flag != SIGNALS[2]
        rows.append(
            dict(
                **subset(row, KEY),
                url=keys[k]['url'],
                stratum=sample.get(k, ''),
                original=prior['result'],
                original_reason=prior['reason'] or '',
                original_group=prior['group'] or '',
                archived_outcome=reviewed.get(k, {}).get('outcome', ''),
                archived_evidence=reviewed.get(k, {}).get('level', ''),
                evidence=prior['text'],
                **subset(row, ['answer_1', 'locator_1', 'answer_2', 'locator_2']),
                signal=flag,
                follow_up='yes' if follow else 'no',
            )
        )
    summary = {}
    for group in STRATA:
        pairs = [
            tuple(int(pair[k]['answer_' + n] in ('P', 'U')) for n in ('1', '2'))
            for k in sample
            if sample[k] == group
        ]
        summary[group] = ca.summarize(pairs, ca.SEED + group, p['bootstrap'])
    return rows, summary


def number(value):
    return '' if value is None else f'{value:.3f}'


def findings(rows, summary):
    def counts(phase):
        subset = [r for r in rows if r['original'] == phase]
        return [fmt(len(subset)), *[fmt(sum(r['signal'] == x for r in subset)) for x in SIGNALS]]

    matrix = Counter((r['answer_1'], r['answer_2']) for r in rows)
    readings = [Counter(r['answer_' + n] for r in rows) for n in ('1', '2')]
    signals = Counter(r['signal'] for r in rows if r['follow_up'] == 'yes')
    practice = []
    metrics = []
    for group, name in STRATA.items():
        g = summary[group]
        practice.append(
            [
                name,
                *[
                    g[k]
                    for k in ['n', 'advance_advance', 'advance_exclude', 'exclude_advance', 'exclude_exclude']
                ],
            ]
        )
        for key, label in STATISTICS.items():
            stat = g['metrics'][key]
            ci = stat['bootstrap_95']
            metrics.append(
                [
                    name,
                    label,
                    number(stat['estimate']),
                    ' to '.join(map(number, ci)) if ci else '',
                    stat['undefined_draws'],
                    'Review discrepancies'
                    if key == 'kappa' and stat['estimate'] is not None and stat['estimate'] < 0.70
                    else '',
                ]
            )
    status = Counter((r['signal'], r['archived_outcome']) for r in rows if r['original'] == 'advance')
    details = [r for r in rows if r['stratum'] and r['answer_1'] != r['answer_2']]
    paragraphs = [
        GENERATED + '# Independent AI check of the title decisions',
        '[All paired readings](title-audit.csv) · [Flags among exclusions](title-flags.csv) · [Original decisions](../data/review/title_screen.csv) · [Instructions](../docs/title-audit.md) · [Frozen assignment](../data/review/history/2026-12-26.5/title-audit-plan.json)',
        f'Two separate AI agents read the same frozen material for all {fmt(len(rows))} records. '
        'Neither received the earlier votes. The first screen used Anthropic models. Both new readers used OpenAI Codex. '
        'The original review remains unchanged. No human validated the answers.',
        table(
            ['Original decision', 'Records', 'Either sees potential', 'Uncertainty only', 'Both exclude'],
            [['Excluded', *counts('exclude')], ['Advanced', *counts('advance')]],
        ),
        f'The check flagged **{signals["possible"]} previously excluded records** as plausible and '
        f'**{signals["uncertainty only"]} more** through uncertainty alone. '
        'The [follow-up plan](../docs/follow-title.md) covers both groups. Read the [separate eligibility findings](rechecks.md) before using these signals. '
        'All original advances received two separate full-evidence readings regardless of the new title signals.',
        '## How the new signals compare with the archived review',
        table(
            ['Signal among original advances', 'Included', 'Excluded', 'Unclear', 'Insufficient evidence'],
            [
                [
                    name.capitalize(),
                    *[
                        fmt(status[name, outcome])
                        for outcome in ('include', 'exclude', 'unclear', 'unavailable')
                    ],
                ]
                for name in SIGNALS
            ],
        ),
        f'The [reverse comparison](title-conflicts.csv) identifies {status["both exclude", "include"]} inclusions that both new title readers would have excluded. '
        'The evidence files can contain material missing from the original titles and summaries. Treat these cases as flags for a closer check. '
        'The full-evidence columns refer to the frozen review. Replacements appear in the [current queue](screening.csv).',
        '## Practice sample',
        'The first 100 identifiers reproduced the original practice material. Fifty were selected from the full frame by seeded ordering. '
        'Fifty more came from disjoint groups enriched for scope questions, documented studies, trials and archives. '
        'Both agents saw those 100 in the same order, without assignment strata. The rest appeared in separate seeded orders. '
        'The role of this exercise is retrospective quality assessment. It took place after formal screening.',
        table(
            ['Sample', 'N', 'Both advance', 'Only S1 advances', 'Only S2 advances', 'Both exclude'], practice
        ),
        table(['Sample', 'Measure', 'Estimate', '95% interval', 'Undefined draws', 'Flag'], metrics),
        'P and U both advance in the binary comparison. Positive agreement is twice the both-advance count divided by all advance votes. '
        'Negative agreement uses the corresponding exclusion counts. The [analysis](../scripts/calibration.py) draws 2,000 paired record resamples within each sample, '
        'with the frozen seed and sample name. Blank estimates are undefined. Intervals are suppressed if more than 5% of draws are undefined. '
        'A kappa below 0.70 prompts review of differences. The two samples have different compositions and are kept separate.',
        '### Differences in the practice sample',
        table(
            ['Sample', 'Record', 'S1', 'S2', 'Original title decision', 'Full evidence'],
            [
                [
                    STRATA[r['stratum']],
                    f'[{r["database"]} {r["identifier"]}]({r["url"]})',
                    r['answer_1'],
                    r['answer_2'],
                    r['original'],
                    r['archived_outcome'] or '—',
                ]
                for r in details
            ],
        ),
        'For the DataCite record the readers differed on possible repeated host measures. The earlier full-evidence adjudicator excluded it for lack of repeated host data. '
        'For the PubMed citation both readers excluded it. They differed on whether to cite exposure or population. '
        'The interval of 1.000 to 1.000 in the enriched group describes the defined bootstrap draws conditional on these 50 records. '
        'Rare exclusions and 89 undefined kappa draws limit interpretation. It gives no guarantee of agreement on new records.',
        '## All readings',
        table(
            ['Code', 'Reason', 'S1', 'S2'], [[k, v, *[fmt(c[k]) for c in readings]] for k, v in CODES.items()]
        ),
        table(['S1 by S2', *CODES], [[x, *[fmt(matrix[x, y]) for y in CODES]] for x in CODES]),
        'T means title, S summary, B both and X no text. An absent title and summary always receives UX. '
        'The [reading record](../data/review/history/2026-12-26.8/title/readings.csv) shows both assignment positions and material digests. '
        'The [practice results](title-agreement.json) retain unrounded values. All identifiers with different codes are available in the [disagreement table](title-differences.csv).',
        'These comparisons describe consistency. They cannot estimate recall, specificity, precision or the number of missed studies. '
        'Incomplete text, selection of the source frame and errors common to both readers remain possible.',
    ]
    return '\n\n'.join(paragraphs) + '\n'


def products(d):
    if not d.get('title_screen'):
        return {}
    rows, summary = compare(d, read(BASE / 'readings.csv', VOTES))
    return {
        'catalog/title-audit.csv': s.as_csv(OUT, rows),
        'catalog/title-flags.csv': s.as_csv(OUT, (r for r in rows if r['follow_up'] == 'yes')),
        'catalog/title-conflicts.csv': s.as_csv(
            OUT, (r for r in rows if r['archived_outcome'] == 'include' and r['signal'] == 'both exclude')
        ),
        'catalog/title-differences.csv': s.as_csv(OUT, (r for r in rows if r['answer_1'] != r['answer_2'])),
        'catalog/title-agreement.json': json.dumps(summary, indent=2, sort_keys=True) + '\n',
        'catalog/title-audit.md': findings(rows, summary),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('materials', type=Path)
    parser.add_argument('folder', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    d = catalog()
    rows = stage(d, private(args.materials), private(args.folder))
    compare(d, rows)
    with private(args.output).open('x', encoding='utf-8', newline='') as f:
        f.write(s.as_csv(VOTES, rows))
    print('Validated both assignments for', len(rows), 'records.')


if __name__ == '__main__':
    main()
