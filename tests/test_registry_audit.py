"""Trial outcome availability is different from eligibility and the presence of posted headings."""

from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog
import registry_audit as trials


def measure(x):
    return {'classes': [{'categories': [{'measurements': [{'value': x}]}]}]}


class RegistryAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        cls.rows = trials.read(trials.BASE / 'index.csv', trials.INDEX)

    def test_requires_measurement_not_just_a_flag_or_denominator(self):
        for present in ['0', 0, '-0.2', ' 3.4 ', '1,000.07', '+1.2E-3', '.006']:
            self.assertTrue(trials.has_measurement(measure(present)))
        for missing in [
            {},
            {'reportingStatus': 'POSTED', 'denoms': [{'value': '7'}]},
            *[measure(x) for x in ['', 'NA', '-', '1,0', '<2', '12%', 'See note 1', None]],
        ]:
            self.assertFalse(trials.has_measurement(missing))

    def test_reviewed_frame_and_gaps(self):
        output = trials.reconcile(self.d, self.rows)
        self.assertEqual(
            Counter(x['finding'] for x in output),
            {'numeric result': 121, 'no results posted': 109, 'no measurement values': 2},
        )
        self.assertEqual(
            {x['identifier']: x['decision'] for x in output if x['finding'] == 'no measurement values'},
            {'NCT02653495': 'include', 'NCT02415166': 'unclear'},
        )
        self.assertTrue(all(x['has_results'] == 'yes' for x in output if x['decision'] == 'include'))
        changed = [{**r, 'retrieved_utc': '2099-08-01T00:00:00+00:00'} for r in self.rows]
        self.assertFalse(trials.differences(self.rows, changed))
        with self.assertRaises(ValueError):
            trials.reconcile(self.d, changed)
        fresh = [{**self.rows[0], 'sha256': '0' * 64}, *self.rows[1:]]
        self.assertEqual(trials.differences(self.rows, fresh), [self.rows[0]['identifier']])

    def test_rejects_incoherent_counts_or_missing_identity(self):
        for change in (
            {'identifier': 'absent'},
            {'has_results': 'maybe'},
            {'measured_positions': '1'},
            {'with_measurements': '-1'},
            {'posted': '2'},
            {'last_update': '2099-12-25'},
        ):
            with self.assertRaises(ValueError):
                trials.reconcile(self.d, [{**self.rows[0], **change}, *self.rows[1:]])
        for rows in [self.rows[1:], self.rows + [self.rows[0]]]:
            with self.assertRaises(ValueError):
                trials.reconcile(self.d, rows)

    def test_capture_checks_complete_response_and_does_not_export_observations(self):
        record = {
            'hasResults': True,
            'protocolSection': {
                'identificationModule': {'nctId': 'NCT00000001'},
                'statusModule': {'lastUpdatePostDateStruct': {'date': '2024-01-06'}},
            },
            'resultsSection': {
                'outcomeMeasuresModule': {
                    'outcomeMeasures': [
                        {**measure('900.9997'), 'title': 'Secret text', 'reportingStatus': 'POSTED'}
                    ]
                }
            },
        }
        data = {'studies': [record], 'totalCount': 1}
        get = lambda response: list(trials.capture(['NCT00000001'], fetch=lambda base, params: response))
        rows = get(data)
        self.assertEqual(rows[0]['measured_positions'], '1')
        self.assertNotIn('900.9997', str(rows))
        self.assertNotIn('Secret text', str(rows))
        for invalid in (
            {**data, 'totalCount': 2},
            {**data, 'studies': [record, record]},
            {**data, 'nextPageToken': 'another'},
        ):
            with self.assertRaises(ValueError):
                get(invalid)
