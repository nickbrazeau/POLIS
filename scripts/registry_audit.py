"""Verify whether advanced ClinicalTrials.gov results tables contain numeric measurements.

This is a schema and completeness check. Neither outcome values nor intervention details are exported.
"""

import argparse
from collections import Counter
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from catalog import DATA, archive_cutoff, catalog, require
from materials import private
from recheck_searches import TRIALS, request
from render import GENERATED, table
from review_results import read
from screening import as_csv

BASE = DATA / 'review/history/2026-12-26.11/registries'
FIELDS = 'NCTId,HasResults,LastUpdatePostDate,OutcomeMeasuresModule'
INDEX = (
    'identifier',
    'last_update',
    'has_results',
    'outcomes',
    'posted',
    'with_measurements',
    'measured_positions',
    'started_utc',
    'retrieved_utc',
    'sha256',
)
REPORT = (*INDEX, 'url', 'decision', 'assessment_status', 'finding')
NUMBER = re.compile(r'[+-]?(?:(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')


def has_measurement(outcome):
    """Only the measurement value in a results class counts. Headers and group denominators do not."""
    return any(
        NUMBER.fullmatch(str(x.get('value', '')).strip())
        for group in outcome.get('classes', [])
        for label in group.get('categories', [])
        for x in label.get('measurements', [])
    )


def canonical(d):
    return json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def summarize(k, d):
    payload = d['data']
    protocol = payload['protocolSection']
    require(
        protocol['identificationModule']['nctId'] == k and type(payload['hasResults']) is bool,
        'Invalid registry payload',
    )
    outcomes = payload.get('resultsSection', {}).get('outcomeMeasuresModule', {}).get('outcomeMeasures', [])
    measured = [str(i) for i, r in enumerate(outcomes, 1) if has_measurement(r)]
    return dict(
        identifier=k,
        last_update=protocol['statusModule']['lastUpdatePostDateStruct']['date'],
        has_results='yes' if payload['hasResults'] else 'no',
        outcomes=str(len(outcomes)),
        posted=str(sum(r.get('reportingStatus') == 'POSTED' for r in outcomes)),
        with_measurements=str(len(measured)),
        measured_positions='|'.join(measured),
        started_utc=d['started_utc'],
        retrieved_utc=d['retrieved_utc'],
        sha256=sha256(canonical(payload)).hexdigest(),
    )


def registry_records(d):
    return {r['identifier']: r for r in d['assessments'] if r['database'] == 'ClinicalTrials.gov'}


def reconcile(d, rows):
    records = registry_records(d)
    require(
        [r['identifier'] for r in rows] == sorted(records), 'Registry check differs from reviewed records'
    )
    as_of = archive_cutoff(d['snapshot'], BASE)
    out = []
    for r in rows:
        key = r['identifier']
        a = records[key]
        start, end = (datetime.fromisoformat(r[x]) for x in ('started_utc', 'retrieved_utc'))
        require(
            start.tzinfo == end.tzinfo == timezone.utc
            and start <= end
            and date.fromisoformat(r['last_update']) <= end.date() <= as_of
            and re.fullmatch('[0-9a-f]{64}', r['sha256']),
            f'Invalid trial capture at {key}',
        )
        require(
            all(re.fullmatch('0|[1-9][0-9]*', r[c]) for c in ('outcomes', 'posted', 'with_measurements')),
            f'Invalid result counts for {key}',
        )
        n, present, num = (int(r[x]) for x in ('outcomes', 'posted', 'with_measurements'))
        pos = list(map(int, r['measured_positions'].split('|'))) if r['measured_positions'] else []
        require(
            n >= present >= num >= 0
            and len(pos) == num
            and all(1 <= x <= n for x in pos)
            and r['measured_positions'] == '|'.join(map(str, sorted(set(pos))))
            and r['has_results'] in ('yes', 'no')
            and (not n or r['has_results'] == 'yes'),
            f'Invalid result inventory for {key}',
        )
        status = (
            'numeric result'
            if num
            else 'no measurement values'
            if r['has_results'] == 'yes'
            else 'no results posted'
        )
        out.append(
            {
                **r,
                'url': a['url'],
                'decision': a['outcome'],
                'assessment_status': a['active'],
                'finding': status,
            }
        )
    return out


def capture(keys, fetch=request):
    for idx in range(0, len(keys), 10):
        ids = keys[idx : idx + 10]
        start = datetime.now(timezone.utc).isoformat(timespec='seconds')
        response = fetch(
            TRIALS,
            {
                'format': 'json',
                'fields': FIELDS,
                'filter.ids': ','.join(ids),
                'pageSize': 50,
                'countTotal': 'true',
            },
        )
        end = datetime.now(timezone.utc).isoformat(timespec='seconds')
        batch = {r['protocolSection']['identificationModule']['nctId']: r for r in response['studies']}
        require(
            not response.get('nextPageToken')
            and response['totalCount'] == len(response['studies']) == len(ids)
            and set(ids) == batch.keys(),
            'Incomplete, duplicate or unexpected study response',
        )
        for k in ids:
            yield summarize(k, dict(data=batch[k], started_utc=start, retrieved_utc=end))
        if idx + len(ids) < len(keys):
            time.sleep(0.55)


def differences(saved, current):
    """The whole selected API payload is compared, even when the aggregate totals are unchanged."""

    def stable(row):
        return {k: v for k, v in row.items() if k not in ('started_utc', 'retrieved_utc')}

    prior = {r['identifier']: stable(r) for r in saved}
    fresh = {r['identifier']: stable(r) for r in current}
    require(len(prior) == len(saved) and len(fresh) == len(current), 'Repeated trial')
    return sorted(k for k in prior.keys() | fresh.keys() if prior.get(k) != fresh.get(k))


def page(rows):
    count = Counter((r['decision'], r['finding']) for r in rows)
    gaps = [r for r in rows if r['finding'] == 'no measurement values']
    return (
        '\n\n'.join(
            [
                GENERATED + '# What was posted in the trial results tables?',
                '[All trial checks](trial-results.csv) · [Record assessments](assessments.csv) · [ClinicalTrials.gov API](https://clinicaltrials.gov/data-api/api) · [Reproduction](../docs/update.md)',
                f'On 26 December 2026 POLIS checked the results fields of **{len(rows)} ClinicalTrials.gov records** that had advanced to full review. '
                f'The registry marked {sum(r["has_results"] == "yes" for r in rows)} as having results. '
                f'For {sum(bool(int(r["with_measurements"])) for r in rows)}, at least one outcome table had a numeric measurement. '
                'This is a check on the presence of data. A number can come from a different outcome or a single visit.',
                table(
                    [
                        'Original AI decision',
                        'Numeric result',
                        'Results flag without measurement values',
                        'No results posted',
                    ],
                    [
                        [
                            name,
                            *[
                                count[x, y]
                                for y in ('numeric result', 'no measurement values', 'no results posted')
                            ],
                        ]
                        for x, name in [
                            ('include', 'Included'),
                            ('exclude', 'Excluded'),
                            ('unclear', 'Unclear'),
                            ('unavailable', 'Insufficient evidence'),
                        ]
                    ],
                ),
                '## Results headings without measurement values',
                table(
                    [
                        'Trial',
                        'Original decision',
                        'Outcomes',
                        'Headings marked posted',
                        'With measurement values',
                    ],
                    [
                        [
                            f'[{r["identifier"]}]({r["url"]})',
                            r['decision'],
                            r['outcomes'],
                            r['posted'],
                            r['with_measurements'],
                        ]
                        for r in gaps
                    ],
                ),
                'An outcome heading, a denominator and the submission of results are insufficient on their own. '
                'The comparison retains the original votes and flags missing measurements in the independent confirmation files. '
                'It does not rule out data elsewhere, including another report from the same trial. No person has verified these AI judgments.',
                '## How to reproduce the count',
                'The [capture](../data/review/history/2026-12-26.11/registries/index.csv) uses the [v2 study data structure](https://clinicaltrials.gov/data-api/about-api/study-data-structure). '
                'For each outcome in `resultsSection.outcomeMeasuresModule.outcomeMeasures`, look for a numeric `value` within the measurements of any category in any class. '
                'Zero counts. Blanks, NA, percentages with a suffix, inequalities and strings containing prose do not. The test accepts ordinary decimals, grouped thousands and exponential notation. '
                'The positions identify one-based outcomes in response order. No outcome measurements are exported.',
                f'The [capture program](../scripts/registry_audit.py) requests `{FIELDS}` using `filter.ids` in groups of up to ten. '
                'It checks the total, returned identities and page status. The digest covers the entire study projection as UTF-8 JSON with sorted keys and compact separators. '
                'A changed upstream record requires a dated comparison, even if its outcome count stays fixed.',
            ]
        )
        + '\n'
    )


def products(d):
    rows = reconcile(d, read(BASE / 'index.csv', INDEX))
    return {'catalog/trial-results.csv': as_csv(REPORT, rows), 'catalog/trial-results.md': page(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='Verify a local metadata capture in a private directory')
    parser.add_argument(
        '--out', type=Path, help='Optional new output file. The existing edition is never overwritten.'
    )
    args = parser.parse_args()
    d = catalog()
    keys = sorted(registry_records(d))
    if args.source:
        folder = private(args.source)
        require(
            sorted(p.stem for p in folder.glob('NCT*.json')) == keys, 'Unexpected local registry inventory'
        )
        rows = [summarize(k, json.loads((folder / (k + '.json')).read_text(encoding='utf-8'))) for k in keys]
    else:
        rows = list(capture(keys))
    now = datetime.now(timezone.utc).date().isoformat()
    reconcile({**d, 'snapshot': {**d['snapshot'], 'reviewed_utc': now}}, rows)
    if args.out:
        with private(args.out).open('x', encoding='utf-8') as handle:
            handle.write(as_csv(INDEX, rows))
    mismatches = differences(read(BASE / 'index.csv', INDEX), rows)
    print(f'Checked {len(rows)} trial projections. Changed records: {len(mismatches)}.')
    if mismatches:
        print(' '.join(mismatches))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
