#!/usr/bin/env python3
"""Prepare and compare independent, local field checks. Never promote evidence automatically."""

import argparse
import csv
from datetime import date
from pathlib import Path
import re

from catalog import catalog, indexed, public_url, require
from materials import private
from screening import as_csv, utc_day

DOMAINS = (
    'identity',
    'longitudinal_coverage',
    'selection_missingness',
    'assay_provenance',
    'reporting_consistency',
    'access_provenance',
)
FIELDS = (
    'report_identity',
    'arm_and_scope',
    'enrolment_and_dates',
    'repeated_host_measures',
    'visits_and_missingness',
    'measurement_units',
    'available_data_and_terms',
    'overlap',
)
INSTRUCTIONS = {
    'arm_and_scope': (
        'Identify the intervention and assignment evidence per arm. Separate controlled infection, '
        'trial-assigned vaccination, both in sequence, and natural or observational exposure.'
    ),
    'repeated_host_measures': (
        'Locate observed host measurements in the same people across distinct visits. '
        'For a vaccination response, verify an observation after assignment and receipt of vaccine.'
    ),
}
PROMPT = ('edition', 'kind', 'record_ids', 'entity', 'field', 'question_context', 'source_hint')
ANSWER = (
    'reviewer',
    'finding',
    'value',
    'unit',
    'population',
    'basis',
    'evidence_url',
    'source_version',
    'locator',
    'contrary_url',
    'contrary_locator',
    'rationale',
    'assessed_on',
)
HEADER = PROMPT + ANSWER
FINDINGS = {'reported', 'unclear', 'unavailable', 'inapplicable'}
APPRAISAL = {'supported', 'uncertain', 'conflicting', 'unavailable'}


def prompts(d):
    """Inventory checks only. Give population prompts but withhold counts, judgments and permissions."""
    version = d['snapshot']['version']
    sources = indexed(d['sources'], 'source_id')

    def task(kind, ids, entity, field, url, context=''):
        return dict(zip(PROMPT, (version, kind, '|'.join(ids), entity, field, context, url)))

    for r in d['counts']:
        url = sources[r['locator_source'] or r['source_ids'][0]]['url']
        yield task(
            'count',
            r['study_ids'],
            r['claim_id'],
            'people',
            url,
            r['population'] + ' · ' + (r['locator'] or 'Locate in public source'),
        )
    for r in d['studies']:
        for field in FIELDS:
            yield task(
                'record', [r['polis_id']], r['polis_id'], field, sources[r['source_ids'][0]]['url'],
                INSTRUCTIONS.get(field, ''),
            )
    for g in d['groups']:
        for field in ('arm_and_scope', 'population_and_episode', 'longitudinal_host_evidence'):
            yield task(
                'group',
                [g['polis_id']],
                g['group_id'],
                field,
                sources[g['source_ids'][0]]['url'],
                g['label'],
            )
    for r in d['releases']:
        for pid in r['study_ids']:
            for field in DOMAINS:
                yield task('link', [pid], r['accession'], field, r['url'])


def task_key(row):
    return tuple(row[name] for name in PROMPT)


def validate_response(row, as_of):
    require(
        all(
            isinstance(v, str)
            and v.strip() == v
            and not v.startswith(('=', '+', '-', '@'))
            and not any(c in v for c in '\n\r\x00')
            for v in row.values()
        ),
        'Malformed or unsafe assessment',
    )
    require(re.fullmatch('[A-Z][A-Z0-9_-]{1,19}', row['reviewer']), 'Invalid assessment code')
    stamp = date.fromisoformat(row['assessed_on'])
    require(stamp.isoformat() == row['assessed_on'] and stamp <= as_of, 'Invalid assessment date')
    require(
        public_url(row['evidence_url'])
        and row['source_version']
        and row['locator']
        and row['rationale'],
        'A versioned public evidence locator and explanation are required',
    )
    if row['contrary_url'] or row['contrary_locator'] or row['finding'] == 'conflicting':
        require(
            public_url(row['contrary_url']) and row['contrary_locator'], 'Cite the conflicting evidence'
        )
    link = row['kind'] == 'link'
    require(row['finding'] in (APPRAISAL if link else FINDINGS), 'Inapplicable finding code')
    if row['finding'] == 'reported':
        require(row['value'], 'A reported field needs a value')
        if row['kind'] == 'count':
            require(
                re.fullmatch(r'0|[1-9][0-9]*', row['value'])
                and row['unit'] == 'people'
                and row['population']
                and row['basis'] in ('Planned', 'Observed'),
                'A person count needs a nonnegative integer, unit, population and basis',
            )
    else:
        require(
            not any(row[k] for k in ('value', 'population', 'unit', 'basis')),
            'Do not impute values for unavailable, disputed or appraisal fields',
        )
    if row['kind'] != 'count':
        require(
            not any(row[k] for k in ('population', 'unit', 'basis')),
            'Population fields apply to counts',
        )


def read_assessments(path, tasks, as_of):
    answers = {}
    seen = set()
    with private(path).open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        require(tuple(reader.fieldnames or ()) == HEADER, 'Invalid assessment header')
        for row in reader:
            require(None not in row and None not in row.values(), 'Malformed assessment row')
            key = task_key(row)
            require(key in tasks and key not in seen, 'Unexpected, stale or repeated task')
            seen.add(key)
            if not any(row[field] for field in ANSWER if field != 'reviewer'):
                continue
            validate_response(row, as_of)
            answers[key] = row
    names = {row['reviewer'] for row in answers.values()}
    require(len(names) == 1, 'Each assessment file requires one distinct reviewer with completed work')
    return names.pop(), answers


def compare(d, paths, as_of):
    tasks = {task_key(p): p for p in prompts(d)}
    require(len(paths) in (2, 3), 'Supply two independent files and optionally one adjudication')
    names, answers = zip(*(read_assessments(p, tasks, as_of) for p in paths))
    require(len(set(names)) == len(names), 'Independent reviewer codes required')
    a, b = answers[:2]
    judges = answers[2] if len(names) == 3 else {}
    output = []
    for k, prompt in tasks.items():
        x, y, z = a.get(k), b.get(k), judges.get(k)
        mismatches = []
        selected = None
        if x and y:
            # Equivalence requires the same evidence, unit, basis and locator.
            # Narrative differences remain available for manual inspection.
            mismatches = [
                f for f in ANSWER if f not in ('reviewer', 'assessed_on', 'rationale') and x[f] != y[f]
            ]
            if mismatches:
                state = 'conflict'
            else:
                state = 'matched'
                selected = x
        else:
            state = 'one_review' if x or y else 'unreviewed'
        if z:
            require(
                state == 'conflict' and z['assessed_on'] >= max(x['assessed_on'], y['assessed_on']),
                'Adjudication needs two earlier, discordant assessments',
            )
            selected = z
            state = 'adjudicated'
        output.append(
            {
                **prompt,
                'status': state,
                'first': x['reviewer'] if x else '',
                'second': y['reviewer'] if y else '',
                'adjudicator': z['reviewer'] if z else '',
                'differences': '|'.join(mismatches),
                'paired_finding': selected['finding'] if selected else '',
                'paired_value': selected['value'] if selected else '',
            }
        )
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'compare'))
    parser.add_argument('output', type=Path)
    parser.add_argument('inputs', type=Path, nargs='*')
    args = parser.parse_args()
    try:
        d = catalog()
        if args.action == 'prepare':
            require(not args.inputs, 'No responses are needed to prepare worksheets')
            rows = list(prompts(d))
            fields = HEADER
        else:
            rows = compare(d, args.inputs, utc_day())
            fields = tuple(rows[0])
        dest = private(args.output)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('x', encoding='utf-8', newline='') as f:
            f.write(as_csv(fields, rows))
        print(f'Wrote {len(rows)} local checks. No public claims or decisions changed.')
    except (ValueError, OSError) as err:
        parser.error(str(err))


if __name__ == '__main__':
    main()
