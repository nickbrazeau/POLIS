#!/usr/bin/env python3
"""Run one fault per disposable tree. No Git operations, network requests or changes to source inputs."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from catalog import BASE, ROOT, catalog, require
from fault_cases import SEED, code_cases, controls, current_case, data_cases, formatting_cases, sampled_cases
from screening import FIELDS, as_csv

FILES = (
    '.gitattributes',
    '.gitignore',
    'README.md',
    'CHANGELOG.md',
    'CONTRIBUTING.md',
    'CITATION.cff',
    'Makefile',
    'LICENSE.md',
)
FOLDERS = ('docs', 'catalog', 'scripts', 'templates', 'tests', 'data', 'LICENSES')
KEYS = {
    'studies': 'polis_id',
    'counts': 'claim_id',
    'releases': 'accession',
    'overlaps': 'overlap_id',
    'queries': 'query_id',
    'bibliography': 'pmid',
    'historical': 'source_id',
    'geo': 'accession',
    'hr_vilage': 'polis_id',
    'hits': 'identifier',
    'trials': 'trial_id',
    'sources': 'source_id',
    'requests': 'request_id',
    'collation': 'accession',
    'dee_protocols': 'polis_id',
    'repository_screen': 'identifier',
}
HEADER = ('code', 'group', 'category', 'target', 'key', 'change', 'result', 'evidence')
DRIVER = """
import sys
sys.path.insert(0,'scripts')
from catalog import catalog
from build import products,write
try:
    d=catalog()
except ValueError as e:
    print(str(e))
    sys.exit(3)
write(products(d))
"""


def sandbox(src, dest):
    dest.mkdir()
    for name in FILES:
        shutil.copyfile(src / name, dest / name)
    for folder in FOLDERS:
        shutil.copytree(
            src / folder,
            dest / folder,
            ignore=shutil.ignore_patterns(
                '__pycache__', '.DS_Store', '.work', '*.pyc', '.ruff_cache', '*.log'
            ),
        )


def inject(root, case):
    """Use only a newly created private fixture tree, including when called from tests."""
    root = root.resolve()
    require(
        root != ROOT and (root / '.fixture').is_file() and not (root / '.git').exists(),
        'Refuse changes outside a disposable test fixture',
    )
    table = case.file
    if case.code == 'Z0':
        return
    if case.group == 'code':
        path = root / table
        source = path.read_text(encoding='utf-8')
        require(source.count(case.selector) == 1, 'Code site was changed or retired')
        path.write_text(source.replace(case.selector, case.change, 1), encoding='utf-8')
        return
    if table == 'snapshot':
        path = root / 'data/review/snapshot.json'
        obj = json.loads(path.read_text(encoding='utf-8'))
        require(obj[case.selector] != case.change, 'Equivalent edit')
        obj[case.selector] = case.change
        path.write_text(json.dumps(obj) + '\n', encoding='utf-8')
        return
    if table == 'all citations':
        # Deliberately coherent substitution across the original tables and new evidence links.
        changed = 0
        for path in sorted([*(root / 'data').glob('*.csv'), *(root / 'data/review').glob('*.csv')]):
            if path.name in ('hits.csv', 'queries.csv'):
                continue
            old = path.read_text(encoding='utf-8')
            if case.selector in old:
                changed += 1
                path.write_text(old.replace(case.selector, case.change), encoding='utf-8')
        require(changed >= 3, 'Citation no longer occurs in the target tables')
        return
    folder = root / ('data' if table in BASE else 'data/review')
    path = folder / (table + '.csv')
    with path.open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        records = list(reader)
        fields = reader.fieldnames
    before = as_csv(fields, records)
    if table == 'decisions':
        require(tuple(fields) == FIELDS, 'Decision schema changed')
        records.append(
            dict(
                database='PubMed',
                identifier='26801061',
                stage='screen',
                role='reviewer',
                reviewer='ZZ',
                decision='advance',
                reason='',
                duplicate_database='',
                duplicate_identifier='',
                source_url='https://pubmed.ncbi.nlm.nih.gov/26801061/',
                locator=case.change['locator'],
                decided_on='2026-12-22',
            )
        )
    elif case.change == 'reverse':
        records.reverse()
    else:
        found = [r for r in records if r[KEYS[table]] == case.selector]
        require(len(found) == 1, 'No unique target in current edition')
        row = found[0]
        if case.change == 'delete':
            records.remove(row)
        elif case.change == 'duplicate':
            new_id = max(int(r['polis_id'][1:]) for r in records) + 1
            records.append(dict(row, polis_id=f'P{new_id:04d}'))
        else:
            for field, replacement in case.change.items():
                initial = row[field]
                if isinstance(replacement, tuple):
                    replacement = initial.replace(*replacement)
                elif replacement == 'drop Repertoire':
                    replacement = '|'.join(x for x in initial.split('|') if x != 'Repertoire')
                elif replacement == 'drop last day':
                    replacement = initial.rsplit(',', 1)[0]
                elif replacement == 'append punctuation':
                    replacement = initial + ' (clarification).'
                row[field] = replacement
    after = as_csv(fields, records)
    require(before != after, 'Equivalent edit')
    path.write_text(after, encoding='utf-8')


def command(path, args):
    env = {
        k: v
        for k, v in os.environ.items()
        if k in ('HOME', 'PATH', 'LANG', 'TMPDIR', 'LC_ALL', 'SYSTEMROOT')
    }
    return subprocess.run(
        [sys.executable, '-B', *args],
        cwd=path,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=150,
    )


def run_one(source, case, suite, browser=False, channel='chrome'):
    key = case.code if case.group == 'code' else case.selector
    edit = (
        'single code change'
        if case.group == 'code'
        else json.dumps(case.change, sort_keys=True, ensure_ascii=False)
    )

    def result(kind, reason):
        return dict(
            zip(HEADER, (case.code, case.group, case.category, case.file, key, edit, kind, reason))
        )

    if case.code == 'K3':
        return result('retired', 'DataCite now uses cursors')
    with tempfile.TemporaryDirectory(prefix='polis-case-') as tmp:
        path = Path(tmp) / 'catalog-check'
        try:
            sandbox(source, path)
            (path / '.fixture').touch()
            inject(path, case)
        except (ValueError, KeyError, OSError) as e:
            return result('fixture failure', str(e)[:140])
        try:
            validation = command(path, ['-c', DRIVER])
            if validation.returncode == 3:
                return result('validation', validation.stdout.strip().splitlines()[-1][:140])
            if validation.returncode:
                return result('crash', validation.stdout.strip().splitlines()[-1][:140])
            if suite:
                check = command(path, ['-m', 'unittest', 'discover', '-s', 'tests'])
                if check.returncode:
                    failures = re.findall(r'^FAIL: (\S+)', check.stdout, re.M)
                    errors = re.findall(r'^ERROR: (\S+)', check.stdout, re.M)
                    if failures and not errors:
                        return result('test', ', '.join(sorted(set(failures)))[:190])
                    return result(
                        'test error', ', '.join(sorted(set(errors)))[:170] or 'test process failed'
                    )
                if browser and (case.code == 'Z0' or case.category == 'browser'):
                    run = command(
                        path, ['tests/browser_check.py', '--sentinels-only', '--channel', channel]
                    )
                    if run.returncode:
                        last = run.stdout.strip().splitlines()[-1] if run.stdout.strip() else ''
                        if last in (
                            'AssertionError: HTML text escaping',
                            'AssertionError: CSV text escaping',
                        ):
                            return result('browser', last)
                        return result(
                            'infrastructure', 'Browser check unavailable or failed unexpectedly'
                        )
            return result('accepted' if case.group == 'control' else 'survived', '')
        except (subprocess.TimeoutExpired, OSError) as e:
            return result('infrastructure', type(e).__name__)


def cases(d, seed):
    result = [*controls(), *data_cases(), *sampled_cases(d, seed), *formatting_cases(), *code_cases()]
    require(len(result) == len({c.code for c in result}), 'Repeated experiment ID')
    return [current_case(d, c) for c in result]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--seed', default=SEED)
    parser.add_argument('--jobs', type=int, default=2, choices=range(1, 7))
    level = parser.add_mutually_exclusive_group()
    level.add_argument('--validation-only', action='store_true')
    level.add_argument(
        '--browser', action='store_true', help='Include offline browser sentinels for JS changes'
    )
    parser.add_argument('--channel', default='chrome', choices=('chrome', 'chromium'))
    parser.add_argument('--only', nargs='+', help='Subset of case IDs to repeat, plus clean control')
    args = parser.parse_args()
    experiments = cases(catalog(), args.seed)
    if args.only:
        selected = set(args.only) | {'Z0'}
        experiments = [c for c in experiments if c.code in selected]
        require(set(c.code for c in experiments) == selected, 'Unknown case')
    require(not args.output.exists(), 'Use a fresh report path')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='polis-audit-') as tmp:
        source = Path(tmp) / 'clean'
        sandbox(ROOT, source)

        def run(case):
            return run_one(source, case, not args.validation_only, args.browser, args.channel)

        control = run(experiments[0])
        require(control['result'] == 'accepted', f'Clean control failed {control}')
        output = [control]
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for row in pool.map(run, experiments[1:]):
                output.append(row)
                if len(output) % 20 == 0:
                    print('Completed', len(output), 'of', len(experiments), flush=True)
    with args.output.open('x', encoding='utf-8', newline='') as f:
        f.write(as_csv(HEADER, output))
    for group in sorted({r['group'] for r in output}):
        print(group, dict(Counter(r['result'] for r in output if r['group'] == group)))
    return int(
        any(
            (r['group'] == 'control' and r['result'] != 'accepted')
            or r['result'] in ('crash', 'test error', 'fixture failure', 'infrastructure')
            for r in output
        )
    )


if __name__ == '__main__':
    raise SystemExit(main())
