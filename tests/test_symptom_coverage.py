"""Replay the aggregate workbook audit without the public workbook or any original rows."""

from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import symptom_coverage as w


def grid():
    cells = {'C3': 'Participant identifier', 'D3': 'Symptoms'}
    merges = []
    for col, day in zip('EFGHIJKL', range(1, 9)):
        cells[f'{col}3'] = f'Study day {day}'
    for n in range(8):
        first = 4 + 9 * n
        cells[f'C{first}'] = f'synthetic-{n}'
        merges.append(f'C{first}:C{first + 7}')
        for j in range(8):
            cells[f'D{first + j}'] = f'category-{j}'
            for col in 'EFGHIJKL':
                cells[f'{col}{first + j}'] = 0
    return cells, merges


def fake_workbook(cells, merges, formula=False):
    output = BytesIO()
    with ZipFile(output, 'w') as z:
        strings = []
        elements = []
        for key, value in cells.items():
            if isinstance(value, str):
                elements.append(f'<c r="{key}" t="s"><v>{len(strings)}</v></c>')
                strings.append(f'<si><t>{value}</t></si>')
            else:
                f = '<f>0</f>' if formula else ''
                elements.append(f'<c r="{key}">{f}<v>{value}</v></c>')
        z.writestr('xl/sharedStrings.xml', '<sst>' + ''.join(strings) + '</sst>')
        z.writestr(
            'xl/worksheets/sheet1.xml',
            '<worksheet><sheetData><row>'
            + ''.join(elements)
            + '</row></sheetData><mergeCells>'
            + ''.join(f'<mergeCell ref="{m}"/>' for m in merges)
            + '</mergeCells></worksheet>',
        )
    return output.getvalue()


def records():
    files = [dict(w.BOOK)] + [dict(id=i, name=str(i), download_url=str(i)) for i in range(4)]
    article = dict(
        id=25954900,
        doi=w.ITEM_V,
        version=3,
        url=w.URLS['current.json'],
        files=files,
        is_public=True,
        is_confidential=False,
        is_embargoed=False,
        license=dict(value=None, name=None, url=None),
    )
    dc = lambda doi, alias: dict(
        data=dict(
            attributes=dict(
                doi=doi,
                state='findable',
                relatedIdentifiers=[dict(relationType='IsIdenticalTo', relatedIdentifier=alias)],
                rightsList=[
                    dict(
                        rightsIdentifier='cc-by-4.0',
                        rightsIdentifierScheme='SPDX',
                        rightsUri='https://creativecommons.org/licenses/by/4.0/legalcode',
                    )
                ],
            )
        )
    )
    return {
        'current.json': deepcopy(article),
        'article.json': article,
        'parent.json': dict(id=7265209, version=1, doi=w.PARENT_V, articles_count=1),
        'collection.json': [dict(id=25954900, doi=w.ITEM_V, url=w.URLS['current.json'])],
        'dc-c.7265209.v1.json': dc(w.PARENT_V, w.PARENT),
        'dc-25954900.v3.json': dc(w.ITEM_V, w.ITEM),
    }


class Structure(unittest.TestCase):
    def test_synthetic_grid_including_zero(self):
        cells, merges = grid()
        data = fake_workbook(cells, merges)
        values = w.coverage(*w.read_grid(data))
        self.assertEqual(values, w.published()['coverage'])
        self.assertNotIn('synthetic', json.dumps(values))
        self.assertEqual(values['numeric_cells'], 512)
        with self.assertRaisesRegex(ValueError, 'formula'):
            w.read_grid(fake_workbook(cells, merges, True))

    def test_incomplete_ambiguous_or_nonfinite(self):
        cells, merges = grid()
        for change in [
            {'C13': 'synthetic-0 '},
            {'C4': ''},
            {'C5': 'new'},
            {'E3': 'Study day 2'},
            {'D6': cells['D4']},
            {'D13': 'another'},
            {'D4': cells['D5'], 'D5': cells['D4']},
            {'G17': True},
            {'F4': None},
            {'L74': float('nan')},
            {'J9': float('inf')},
            {'E12': 4},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                w.coverage({**cells, **change}, merges)
        del cells['E4']
        with self.assertRaises(ValueError):
            w.coverage(cells, merges)
        with self.assertRaisesRegex(ValueError, 'blocks'):
            w.coverage(cells, merges[1:])

    def test_drift_blocks_download(self):
        data = records()
        fetch = lambda key, url: json.dumps(data[key]).encode()
        self.assertEqual(w.check_metadata({k: fetch(k, None) for k in data}), w.published()['metadata'])
        for name, change in [
            ('current.json', dict(version=4)),
            ('article.json', dict(is_embargoed=True)),
            ('article.json', dict(is_public=False)),
            ('article.json', dict(is_confidential=True)),
            ('article.json', dict(license={})),
            ('parent.json', dict(articles_count=2)),
        ]:
            data = records()
            data[name].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                w.observation(fetch)
        for key in ('dc-c.7265209.v1.json', 'dc-25954900.v3.json'):
            for change in [dict(relatedIdentifiers=[]), dict(rightsList=[]), dict(doi=w.PARENT)]:
                data = records()
                data[key]['data']['attributes'].update(change)
                with self.subTest(change=change), self.assertRaises(ValueError):
                    w.observation(fetch)
        data = records()
        data['collection.json'][0]['doi'] = 'unrelated'
        with self.assertRaisesRegex(ValueError, 'member'):
            w.observation(fetch)
        data = records()
        data['article.json']['files'][1] = dict(w.BOOK)
        with self.assertRaisesRegex(ValueError, 'identification'):
            w.observation(fetch)

    def test_verify_before_parsing_and_counter_drift(self):
        data = records()
        with patch.object(w, 'read_grid', side_effect=AssertionError('read before check')):
            with self.assertRaisesRegex(ValueError, 'reviewed version'):
                w.observation(lambda k, url: b'wrong' if k == w.SHEET else json.dumps(data[k]).encode())
        frozen = w.published()
        current = deepcopy(frozen)
        current['inputs']['article.json']['sha256'] = '0' * 64
        w.compare(frozen, current)
        with self.assertRaisesRegex(ValueError, 'original digests'):
            w.compare(frozen, current, exact=True)
        current['inputs'][w.SHEET]['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'provenance'):
            w.compare(frozen, current)

    def test_only_aggregate_counts_permitted(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for keys, value in [
                (('coverage', 'days'), 7),
                (('coverage', 'days'), 8.0),
                (('metadata', 'checked_files'), 2),
                (('coverage', 'scores'), [1, 2]),
                (('inputs', w.SHEET, 'sha256'), 'a' * 64),
                (('inputs', 'parent.json', 'url'), 'file://private'),
                (('author',), 'x'),
            ]:
                copy = w.published()
                row = copy
                for k in keys[:-1]:
                    row = row[k]
                row[keys[-1]] = value
                (folder / 'verification.json').write_text(json.dumps(copy))
                with self.subTest(keys=keys), self.assertRaises(ValueError):
                    w.published(folder)

    def test_scope_and_population(self):
        d = json.loads((ROOT / 'catalog/polis.json').read_text(encoding='utf-8'))
        self.assertEqual(
            w.products(d)['catalog/symptom-coverage.md'],
            (ROOT / 'catalog/symptom-coverage.md').read_text(encoding='utf-8'),
        )
        for source, key, id, change in [
            ('counts', 'claim_id', 'C045', dict(people=80)),
            ('releases', 'accession', w.ITEM, dict(source_ids=[])),
            ('registrations', 'identifier', 'NCT05332899', dict(relationship='Unknown')),
            ('population_checks', 'claim_id', 'C045', dict(people='80')),
            ('population_checks', 'claim_id', 'C045', dict(notice_effect='unresolved')),
            ('trials', 'trial_id', 'NCT05332899', dict(enrollment_type='ACTUAL')),
            ('host_inventory', 'accession', w.ITEM, dict(retained=8)),
            ('host_inventory', 'accession', w.PARENT, dict(study_ids=['P9999'])),
            ('repeat_review', 'case_id', 'H0124', dict(result='D')),
            ('repeat_review', 'case_id', 'H0107', dict(study_ids=['P0001'])),
            ('population_checks', 'claim_id', 'C045', dict(source_url='https://example.invalid/')),
        ]:
            rows = [dict(r, **change) if r[key] == id else r for r in d[source]]
            with self.subTest(source=source), self.assertRaises(ValueError):
                w.products(dict(d, **{source: rows}))


if __name__ == '__main__':
    unittest.main()
